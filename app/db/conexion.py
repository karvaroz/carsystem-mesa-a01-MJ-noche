"""Acceso a PostgreSQL con psycopg 3 sobre el modelo de datos carsystem v3 (ADR-005, ADR-007).

Solo la API abre la base (R2-05); todas las consultas son parametrizadas (SR-04).
`Conexion` conserva la forma de uso que tiene el resto del código: marcadores `?`, filas accesibles por nombre o
por posición, `executemany` y transacciones explícitas.

Frontera de tipos: v3 guarda boolean, timestamptz, date, time y numeric. Al leer se convierten a los tipos que la
API ya entregaba (0/1, texto ISO 8601 en UTC, float) para no cambiar el contrato JSON ni la interfaz. Al escribir,
las fechas se pasan como texto ISO y los booleanos como bool.
"""
import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.adapt import Loader
from psycopg.conninfo import conninfo_to_dict

from app.config import Config

RAIZ_DB = Path(__file__).resolve().parent.parent.parent / "db"
V3 = [RAIZ_DB / "v3" / "schema.sql", RAIZ_DB / "v3" / "datos.sql", RAIZ_DB / "v3" / "permisos.sql"]
MIGRACIONES = [(n, RAIZ_DB / "migraciones" / f"v{n}.sql") for n in (4, 5, 6, 7, 9)]  # v8 es de la rama de marketing: se agrega al fusionar main
ESQUEMA = "carsystem"  # los archivos de v3 nombran el esquema explícitamente
VERSION = 9
# Clave del bloqueo de escritura global (equivale a BEGIN IMMEDIATE de SQLite).
_BLOQUEO_ESCRITURA = 360_001
_HOSTS_LOCALES = {"", "localhost", "127.0.0.1", "::1"}


def ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _MarcaTiempo(Loader):
    """timestamptz → 'AAAA-MM-DDTHH:MM:SSZ' en UTC, el formato que la aplicación usaba como texto."""

    def load(self, data):
        valor = bytes(data).decode()  # p. ej. '2026-12-01 21:04:39.80+00' (la sesión usa TimeZone=UTC)
        dt = datetime.fromisoformat(valor.replace(" ", "T"))
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Texto(Loader):
    """date y time → texto tal como lo da PostgreSQL ('AAAA-MM-DD', 'HH:MM:SS')."""

    def load(self, data):
        return bytes(data).decode()


class _Numero(Loader):
    def load(self, data):
        return float(bytes(data).decode())


class _Booleano(Loader):
    """boolean → 1/0, como lo entregaba la API."""

    def load(self, data):
        return 1 if bytes(data) == b"t" else 0


def _registrar_tipos(conn: psycopg.Connection) -> None:
    conn.adapters.register_loader("timestamptz", _MarcaTiempo)
    conn.adapters.register_loader("date", _Texto)
    conn.adapters.register_loader("time", _Texto)
    conn.adapters.register_loader("numeric", _Numero)
    conn.adapters.register_loader("bool", _Booleano)
    conn.adapters.register_loader("jsonb", _Texto)  # auditoria.antes/despues: texto JSON, como antes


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
        """SQL sin parámetros, en una sola llamada (protocolo simple de PostgreSQL)."""
        self._conn.execute(script.encode("utf-8"))

    def close(self) -> None:
        self._conn.close()


def conectar(cfg: Config, url: str | None = None) -> Conexion:
    url = url or cfg.database_url
    if not url:
        raise RuntimeError("Falta DATABASE_URL en .env (ver .env.example, ADR-005 y ADR-007).")
    # Una conexión por petición, en modo autocommit; las escrituras de varios pasos usan transaccion().
    # Fuera de la máquina local se exige TLS si la URL no dice otra cosa. "require" cifra pero no verifica el
    # certificado; para verificarlo, ponga sslmode=verify-full y sslrootcert con el CA del proveedor en la URL.
    info = conninfo_to_dict(url)
    host = str(info.get("host") or info.get("hostaddr") or "")
    extra = {}
    # PGSSLMODE del entorno, si existe, manda (puede ser más estricto, p. ej. verify-full).
    if "sslmode" not in info and not os.environ.get("PGSSLMODE") and host not in _HOSTS_LOCALES and not host.startswith("/"):
        extra["sslmode"] = "require"
    conn = psycopg.connect(url, autocommit=True, row_factory=_fila_factory, connect_timeout=10, **extra)
    _registrar_tipos(conn)
    # SET en la sesión y no el parámetro de arranque "options", que el pooler de Supabase puede no reenviar.
    conn.execute(sql.SQL("SET search_path TO {}, pg_temp").format(sql.Identifier(cfg.db_schema)))
    conn.execute("SET TimeZone TO 'UTC'")
    return Conexion(conn)


@contextmanager
def transaccion(conn: Conexion, inmediata: bool = False, usuario_id: int | None = None):
    """Transacción explícita.

    - inmediata=True toma un bloqueo de escritura global al inicio, como BEGIN IMMEDIATE en SQLite: evita que dos
      cierres descuenten las mismas existencias a la vez. Se libera al terminar la transacción.
    - usuario_id queda en carsystem.usuario_id (SET LOCAL): el trigger de auditoría de v3 (fn_auditar) lo registra
      como autor de cada cambio de fila."""
    with conn._conn.transaction():
        if inmediata:
            conn.execute("SELECT pg_advisory_xact_lock(?)", (_BLOQUEO_ESCRITURA,))
        if usuario_id is not None:
            conn.execute("SELECT set_config('carsystem.usuario_id', ?, true)", (str(usuario_id),))
        yield conn


class EsquemaIncompatible(RuntimeError):
    """El esquema destino pertenece a otro modelo de datos: la aplicación no lo toca."""


def verificar_esquema_compatible(conn: Conexion, esquema: str) -> None:
    """Se niega a migrar un esquema con el modelo anterior de la aplicación (llaves "id", productos.producto…),
    creado antes de ADR-007: mezclarlo con v3 dejaría ambos inservibles. Los datos de ese esquema se migran aparte."""
    viejas = [f"{t}.{c}" for t, c in (("usuarios", "id"), ("solicitudes", "id"), ("productos", "producto"))
              if conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = ? AND table_name = ?"
                              " AND column_name = ?", (esquema, t, c)).fetchone()]
    if viejas:
        raise EsquemaIncompatible(
            f"El esquema '{esquema}' tiene el modelo anterior de la aplicación ({', '.join(viejas)}). No se modifica: "
            "use una base nueva o migre esos datos al modelo v3 (ADR-007).")


def version_esquema(conn: Conexion) -> int:
    existe = conn.execute("SELECT 1 FROM information_schema.tables WHERE table_schema = ? AND table_name = 'meta'",
                          (ESQUEMA,)).fetchone()
    if not existe:
        return 0
    fila_ = conn.execute("SELECT valor FROM meta WHERE clave = 'version_esquema'").fetchone()
    return int(fila_[0]) if fila_ else 0


def preparar_base(conn: Conexion, con_datos: bool = True) -> bool:
    """Deja la base en el modelo v3 + migraciones. La ejecuta el dueño de las tablas, nunca la API al arrancar.

    - Base vacía: crea el rol carsystem_api (sin LOGIN) si falta, el esquema v3, sus datos y sus permisos.
    - Siempre: aplica las migraciones (v4, v5…), que son aditivas e idempotentes.
    con_datos=False crea v3 vacío (para restaurar un respaldo). Devuelve True si creó v3 desde cero."""
    verificar_esquema_compatible(conn, ESQUEMA)
    version = version_esquema(conn)
    nueva = version == 0
    with conn._conn.transaction():
        # En una base en uso (Supabase, RDS) no se espera indefinidamente: si una tabla está ocupada, falla y se reintenta.
        conn.execute("SET LOCAL lock_timeout = '5s'")
        if nueva:
            conn.executescript("DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'carsystem_api')"
                               " THEN CREATE ROLE carsystem_api NOLOGIN; END IF; END $$")
            esquema, datos, permisos = (p.read_text(encoding="utf-8") for p in V3)
            conn.executescript(esquema)
            # Los datos de v3 ya traen su auditoría: los triggers no deben volver a registrarlos ni validar el orden
            # de las llaves foráneas circulares (empleados). Solo dentro de esta transacción.
            if con_datos:
                conn.executescript("SET LOCAL session_replication_role = replica;\n" + datos
                                   + "\nSET LOCAL session_replication_role = origin;")
            conn.executescript(permisos)
        for numero, migracion in MIGRACIONES:
            if nueva or version < numero:  # ya aplicada: no se vuelve a tomar ningún bloqueo
                conn.executescript(migracion.read_text(encoding="utf-8"))
    # Los archivos de pg_dump vacían search_path: se restablece para seguir usando esta conexión.
    conn.execute(sql.SQL("SET search_path TO {}, pg_temp").format(sql.Identifier(ESQUEMA)))
    return nueva


def auditar(conn, usuario_id, accion: str, tabla: str, registro_id, antes=None, despues=None) -> None:
    """Eventos sin cambio de fila (inicio de sesión, bloqueo, envío de enlaces). Los cambios de fila de las tablas
    con trigger "auditar" los registra la base (ADR-007)."""
    conn.execute(
        "SELECT registrar_evento(?, ?, ?, ?, ?::jsonb, ?::jsonb)",
        (
            usuario_id,
            accion,
            tabla,
            None if registro_id is None else str(registro_id),
            None if antes is None else json.dumps(antes, ensure_ascii=False, default=str),
            None if despues is None else json.dumps(despues, ensure_ascii=False, default=str),
        ),
    )


def fila(row) -> dict | None:
    return None if row is None else dict(row)


def filas(rows) -> list[dict]:
    return [dict(r) for r in rows]
