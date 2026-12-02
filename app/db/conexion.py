"""Acceso a PostgreSQL (Supabase u otro) con psycopg 3 (ADR-005).

Solo la API abre la base (R2-05); todas las consultas son parametrizadas (SR-04).
`Conexion` conserva la forma de uso de sqlite3 que tiene el resto del código: marcadores `?`,
filas accesibles por nombre o por posición, `executemany`, y transacciones explícitas.
"""
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

from app.config import Config

SCHEMA = Path(__file__).with_name("schema.sql")
# Clave del bloqueo de escritura global (equivale a BEGIN IMMEDIATE de SQLite).
_BLOQUEO_ESCRITURA = 360_001
_HOSTS_LOCALES = {"", "localhost", "127.0.0.1", "::1"}
_COLUMNAS_DINERO = [("productos", "precio_cop"), ("existencias", "costo_promedio_cop"), ("campanas", "inversion_cop"),
                    ("campanas", "valor_ventas_con_origen_cop"), ("solicitudes", "valor_cotizado"),
                    ("solicitud_items", "precio_unitario"), ("cierres", "valor_cop"), ("hist_ventas", "valor_cop")]


def ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _a_psycopg(consulta: str) -> str:
    """Convierte los marcadores `?` (fuera de literales) a `%s` y escapa cada `%` literal como `%%`.

    Solo reconoce literales con comilla simple. No use en consultas con `?` comentarios `--` o identificadores
    entre comillas dobles que contengan apóstrofos, literales E'...' o $$...$$, ni los operadores JSON ?, ?| y ?&:
    para eso, arme la consulta con psycopg.sql (Composable), que pasa sin traducir."""
    salida, en_literal = [], False
    for ch in consulta:
        if ch == "'":
            en_literal = not en_literal  # '' dentro de un literal alterna dos veces: queda igual
            salida.append(ch)
        elif ch == "%":
            salida.append("%%")
        elif ch == "?" and not en_literal:
            salida.append("%s")
        else:
            salida.append(ch)
    return "".join(salida)


class Fila(dict):
    """Fila accesible por nombre de columna o por posición, como sqlite3.Row."""

    def __getitem__(self, clave):
        if isinstance(clave, int):
            return list(self.values())[clave]
        return super().__getitem__(clave)


def _fila_factory(cursor):
    nombres = [c.name for c in cursor.description or []]
    return lambda valores: Fila(zip(nombres, valores))


class Conexion:
    def __init__(self, conn: psycopg.Connection):
        self._conn = conn

    def execute(self, consulta, parametros=()):
        if isinstance(consulta, sql.Composable):  # identificadores armados con psycopg.sql: ya vienen en su forma final
            return self._conn.execute(consulta, tuple(parametros) or None)
        return self._conn.execute(_a_psycopg(consulta), tuple(parametros))

    def executemany(self, consulta: str, lista) -> None:
        with self._conn.cursor() as cur:
            cur.executemany(_a_psycopg(consulta), [tuple(p) for p in lista])

    def executescript(self, script: str) -> None:
        """DDL sin parámetros, en una sola llamada (protocolo simple de PostgreSQL)."""
        self._conn.execute(script.encode("utf-8"))

    def close(self) -> None:
        self._conn.close()


def conectar(cfg: Config) -> Conexion:
    if not cfg.database_url:
        raise RuntimeError("Falta DATABASE_URL en .env (ver .env.example y ADR-005).")
    # Una conexión por petición, en modo autocommit; las escrituras de varios pasos usan transaccion().
    # Fuera de la máquina local se exige TLS si la URL no dice otra cosa. "require" cifra pero no verifica el
    # certificado; para verificarlo, ponga sslmode=verify-full y sslrootcert con el CA de Supabase en la URL.
    info = conninfo_to_dict(cfg.database_url)
    host = str(info.get("host") or info.get("hostaddr") or "")
    extra = {}
    # PGSSLMODE del entorno, si existe, manda (puede ser más estricto, p. ej. verify-full).
    if "sslmode" not in info and not os.environ.get("PGSSLMODE") and host not in _HOSTS_LOCALES and not host.startswith("/"):
        extra["sslmode"] = "require"
    conn = psycopg.connect(cfg.database_url, autocommit=True, row_factory=_fila_factory, connect_timeout=10, **extra)
    # SET en la sesión y no el parámetro de arranque "options", que el pooler de Supabase puede no reenviar.
    conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cfg.db_schema)))
    return Conexion(conn)


@contextmanager
def transaccion(conn: Conexion, inmediata: bool = False):
    """Con inmediata=True toma un bloqueo de escritura global al inicio, como BEGIN IMMEDIATE en SQLite:
    evita que dos cierres descuenten las mismas existencias a la vez. Se libera al terminar la transacción."""
    with conn._conn.transaction():
        if inmediata:
            conn.execute("SELECT pg_advisory_xact_lock(?)", (_BLOQUEO_ESCRITURA,))
        yield conn


class EsquemaIncompatible(RuntimeError):
    """El esquema destino pertenece a otro modelo de datos (p. ej. el v3 de Supabase): la app no lo toca."""


# Columnas que delatan el modelo v3 de Supabase en tablas que la app también usa.
_FIRMAS_AJENAS = [("solicitudes", "solicitud_id"), ("productos", "nombre"), ("compatibilidades", "marca_vehiculo")]


def verificar_esquema_compatible(conn: Conexion, esquema: str) -> None:
    """Se niega a crear o migrar si el esquema tiene tablas que la app no define o columnas de otro modelo.

    Protege la base `carsystem` v3 de Supabase (35 tablas, PK *_id, triggers propios): sin esto, el arranque
    ejecutaría CREATE TABLE / ALTER TABLE sobre ella y mezclaría dos modelos en el mismo esquema."""
    propias = set(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA.read_text(encoding="utf-8")))
    existentes = {r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = ? AND table_type = 'BASE TABLE'",
        (esquema,)).fetchall()}
    ajenas = sorted(existentes - propias)
    firmas = [f"{t}.{c}" for t, c in _FIRMAS_AJENAS if conn.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = ? AND table_name = ? AND column_name = ?",
        (esquema, t, c)).fetchone()]
    if ajenas or firmas:
        detalle = ", ".join(ajenas[:8] + firmas) + (" …" if len(ajenas) > 8 else "")
        raise EsquemaIncompatible(
            f"El esquema '{esquema}' tiene otro modelo de datos ({detalle}). La aplicación no lo modifica. "
            "Use otro DB_SCHEMA (p. ej. DB_SCHEMA=carsystem_app) o espere la versión adaptada a ese modelo.")


def crear_esquema(conn: Conexion, esquema: str) -> None:
    verificar_esquema_compatible(conn, esquema)  # antes de cualquier DDL
    conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(esquema)))
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    migrar(conn)
    proteger_esquema(conn, esquema)


def migrar(conn: Conexion) -> None:
    """Migraciones aditivas e idempotentes para bases creadas con una versión anterior (sin pérdida de datos)."""
    conn.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS correo TEXT")  # versión 1 → 2: correo del personal
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_usuarios_correo ON usuarios (correo) WHERE correo IS NOT NULL")
    # Dinero en BIGINT también en tablas creadas antes de ese cambio. Solo se altera lo que no lo es: así no se toma
    # un bloqueo exclusivo en cada arranque ni falla si una vista futura usa la columna.
    for tabla, columna in _COLUMNAS_DINERO:
        tipo = conn.execute("SELECT data_type FROM information_schema.columns WHERE table_schema = current_schema()"
                            " AND table_name = ? AND column_name = ?", (tabla, columna)).fetchone()
        if tipo and tipo[0] != "bigint":
            conn.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE BIGINT").format(sql.Identifier(tabla), sql.Identifier(columna)))
    # Versión 2 → 3: agente de WhatsApp (automatizacion_ia_make.md). Columnas nuevas, todas opcionales o con valor por defecto.
    for columna in ("codigo TEXT", "wa_id TEXT", "vendedor_id INTEGER REFERENCES vendedores (id)", "compra_solicitada_en TEXT",
                    "vendedor_avisado_en TEXT", "resumen_ia TEXT", "objeciones_ia TEXT", "cambios_chat TEXT",
                    "montos_oficiales TEXT", "pct_oficiales TEXT",
                    "estado_conversacion TEXT NOT NULL DEFAULT 'sin_whatsapp' CHECK (estado_conversacion IN"
                    " ('sin_whatsapp', 'abierta', 'confirmando', 'compra_confirmada'))"):
        conn.execute(f"ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS {columna}")  # definiciones fijas del código
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_solicitudes_codigo ON solicitudes (codigo) WHERE codigo IS NOT NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_solicitudes_wa ON solicitudes (wa_id) WHERE wa_id IS NOT NULL")
    conn.execute("ALTER TABLE solicitud_items ADD COLUMN IF NOT EXISTS origen TEXT NOT NULL DEFAULT 'web'"
                 " CHECK (origen IN ('web', 'agente'))")
    conn.execute("ALTER TABLE solicitud_items ADD COLUMN IF NOT EXISTS regla TEXT")
    conn.execute("INSERT INTO meta (clave, valor) VALUES ('version_esquema', '3')"
                 " ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor")


def proteger_esquema(conn: Conexion, esquema: str) -> None:
    """Defensa en profundidad frente a la Data API de Supabase: RLS activado sin políticas en cada tabla y sin
    permisos para los roles anon/authenticated (si existen). La API entra como dueña de las tablas y no la afecta RLS."""
    conn.execute(sql.SQL("""
DO $$
DECLARE t record; r text;
BEGIN
  FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = {esq} LOOP
    EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', {esq}, t.tablename);
  END LOOP;
  FOREACH r IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA %I FROM %I', {esq}, r);
      EXECUTE format('REVOKE ALL ON SCHEMA %I FROM %I', {esq}, r);
    END IF;
  END LOOP;
END $$""").format(esq=sql.Literal(esquema)))


def auditar(conn, usuario_id, accion: str, tabla: str, registro_id, antes=None, despues=None) -> None:
    conn.execute(
        "INSERT INTO auditoria (usuario_id, accion, tabla, registro_id, antes, despues, creado_en)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            usuario_id,
            accion,
            tabla,
            None if registro_id is None else str(registro_id),
            None if antes is None else json.dumps(antes, ensure_ascii=False, default=str),
            None if despues is None else json.dumps(despues, ensure_ascii=False, default=str),
            ahora(),
        ),
    )


def fila(row) -> dict | None:
    return None if row is None else dict(row)


def filas(rows) -> list[dict]:
    return [dict(r) for r in rows]
