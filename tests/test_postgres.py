"""Garantías propias de la versión PostgreSQL (ADR-005)."""
import threading
import time

from app.db.cargar import cargar
from app.db.conexion import _a_psycopg, conectar, transaccion


def test_marcadores_y_porcentajes():
    assert _a_psycopg("SELECT ? WHERE a LIKE lower(?) || '%'") == "SELECT %s WHERE a LIKE lower(%s) || '%%'"
    assert _a_psycopg("SELECT '¿qué?' , ?") == "SELECT '¿qué?' , %s"  # ? dentro de un literal no es marcador
    assert _a_psycopg("SELECT 'it''s ?', ?") == "SELECT 'it''s ?', %s"


def test_filas_por_nombre_y_posicion(cfg):
    cargar(cfg)
    r = conectar(cfg).execute("SELECT 7 AS siete, 'x' AS equis").fetchone()
    assert r[0] == 7 and r["equis"] == "x" and dict(r) == {"siete": 7, "equis": "x"}


def test_tablas_con_rls_y_fuera_de_public(cfg):
    cargar(cfg)
    conn = conectar(cfg)
    tablas = conn.execute("SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = ?", (cfg.db_schema,)).fetchall()
    assert len(tablas) >= 20 and all(t["rowsecurity"] for t in tablas)
    assert not conn.execute("SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'usuarios'").fetchone()


def test_auditoria_solo_insercion(cfg):
    cargar(cfg)
    conn = conectar(cfg)
    conn.execute("INSERT INTO auditoria (accion, tabla, creado_en) VALUES ('x', 'y', 'z')")
    for sentencia in ("UPDATE auditoria SET accion = 'w'", "DELETE FROM auditoria"):
        try:
            conn.execute(sentencia)
        except Exception as e:
            assert "solo inserción" in str(e)
        else:
            raise AssertionError(f"{sentencia} debió fallar")


def test_transaccion_inmediata_serializa_escrituras(cfg):
    """Equivalente a BEGIN IMMEDIATE: un segundo cierre espera a que termine el primero."""
    cargar(cfg)
    a, b = conectar(cfg), conectar(cfg)
    orden = []

    def segundo():
        with transaccion(b, inmediata=True):
            orden.append("b")

    with transaccion(a, inmediata=True):
        hilo = threading.Thread(target=segundo)
        hilo.start()
        time.sleep(0.5)
        orden.append("a")
    hilo.join(5)
    assert orden == ["a", "b"]


def test_respaldo_y_restauracion(cfg, tmp_path):
    import dataclasses
    import uuid

    import psycopg
    from psycopg import sql

    from scripts import respaldo

    cargar(cfg)
    copia = respaldo.respaldar(cfg, tmp_path)
    otra = dataclasses.replace(cfg, db_schema=f"prueba_{uuid.uuid4().hex[:12]}")
    try:
        respaldo.restaurar(copia, otra)
        assert respaldo.conteos(otra) == respaldo.conteos(cfg)
        # La identidad continúa después del mayor id restaurado.
        conn = conectar(otra)
        nuevo = conn.execute("INSERT INTO conocimiento (pregunta, respuesta) VALUES ('p', 'r') RETURNING id").fetchone()["id"]
        assert nuevo > conn.execute("SELECT MAX(id) FROM conocimiento WHERE pregunta <> 'p'").fetchone()[0]
        try:
            respaldo.restaurar(copia, otra)  # nunca pisa un esquema con datos sin --reemplazar
        except SystemExit:
            pass
        else:
            raise AssertionError("debió negarse a restaurar sobre datos")
    finally:
        with psycopg.connect(cfg.database_url, autocommit=True) as c:
            c.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(otra.db_schema)))


def test_montos_grandes_no_desbordan(cliente):
    """Precio máximo permitido (50 M) × 50 unidades = 2.500 M: no cabe en INTEGER de 32 bits (revisión F1)."""
    from tests.conftest import entrar, solicitud

    h = entrar(cliente, "gerente1")
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 50_000_000}, headers=h).status_code == 200
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 50}])).json()
    h = entrar(cliente, "asesor1")
    ok = cliente.post(f"/api/solicitudes/{r['id']}/confirmar", json={"borrador": "Precio especial."}, headers=h)
    assert ok.status_code == 200, ok.text
    assert ok.json()["precio_total"] >= 2_147_483_648


def test_tls_por_defecto_fuera_de_la_maquina(monkeypatch, cfg):
    import dataclasses

    import psycopg

    from app.db import conexion

    vistos = []

    def falso(url, **kw):
        vistos.append(kw.get("sslmode"))
        raise OSError

    with monkeypatch.context() as m:  # se deshace antes de que cfg borre su esquema con la conexión real
        m.setattr(psycopg, "connect", falso)
        for url, esperado in (("postgresql://u:p@aws-0-x.pooler.supabase.com:5432/postgres", "require"),
                              ("postgresql://u:p@db.example.com/postgres?sslmode=verify-full", None),
                              ("postgresql://u:p@127.0.0.1:5432/postgres", None)):
            try:
                conexion.conectar(dataclasses.replace(cfg, database_url=url))
            except OSError:
                pass
            assert vistos.pop() == esperado, url


def test_esquema_invalido(monkeypatch):
    import pytest

    from app.config import cargar_config

    monkeypatch.setenv("DB_SCHEMA", "x$$; DROP TABLE y")
    with pytest.raises(ValueError):
        cargar_config()


def test_restauracion_fallida_no_toca_el_esquema(cfg, tmp_path):
    import json

    from scripts import respaldo

    cargar(cfg)
    malo = tmp_path / "malo.json"
    malo.write_text(json.dumps({"tablas": {"productos": [{"sku": "X", "producto": None}]}}), encoding="utf-8")
    antes = respaldo.conteos(cfg)
    try:
        respaldo.restaurar(malo, cfg, reemplazar=True)
    except Exception:
        pass
    else:
        raise AssertionError("debió fallar por NOT NULL")
    assert respaldo.conteos(cfg) == antes


def test_migrar_pasa_dinero_a_bigint_en_tablas_antiguas(cfg):
    cargar(cfg)
    conn = conectar(cfg)
    conn.execute("ALTER TABLE solicitudes ALTER COLUMN valor_cotizado TYPE INTEGER")  # como la primera versión
    from app.db.conexion import crear_esquema

    crear_esquema(conn, cfg.db_schema)
    tipo = conn.execute("SELECT data_type FROM information_schema.columns WHERE table_schema = ?"
                        " AND table_name = 'solicitudes' AND column_name = 'valor_cotizado'", (cfg.db_schema,)).fetchone()[0]
    assert tipo == "bigint"


def test_no_toca_un_esquema_con_otro_modelo(cfg):
    """Supabase tiene un "carsystem" v3 con otro modelo: la aplicación no debe crear ni alterar tablas encima."""
    import pytest
    from psycopg import sql

    from app.db.conexion import crear_esquema

    conn = conectar(cfg)
    conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cfg.db_schema)))
    conn.execute(sql.SQL("CREATE TABLE {}.usuarios (usuario_id bigint PRIMARY KEY, usuario text)").format(sql.Identifier(cfg.db_schema)))
    with pytest.raises(RuntimeError, match="otro modelo"):
        crear_esquema(conn, cfg.db_schema)
    tablas = conn.execute("SELECT count(*) FROM pg_tables WHERE schemaname = ?", (cfg.db_schema,)).fetchone()[0]
    assert tablas == 1  # nada creado
