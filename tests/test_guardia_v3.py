"""Preparación de la base sobre el modelo v3 (ADR-007): v3 se respeta y el modelo anterior de la app se rechaza."""
import psycopg
import pytest

from app.db.conexion import EsquemaIncompatible, conectar, preparar_base, version_esquema


def test_rechaza_el_modelo_anterior_sin_tocar_nada(cfg, base_vacia):
    with psycopg.connect(base_vacia, autocommit=True) as c:
        c.execute("CREATE SCHEMA carsystem")
        c.execute("CREATE TABLE carsystem.usuarios (id integer PRIMARY KEY, usuario text)")
    conn = conectar(cfg, base_vacia)
    with pytest.raises(EsquemaIncompatible, match="usuarios.id"):
        preparar_base(conn)
    with psycopg.connect(base_vacia) as c:
        assert c.execute("SELECT count(*) FROM pg_tables WHERE schemaname = 'carsystem'").fetchone()[0] == 1


def test_sobre_v3_existente_solo_agrega_v4_sin_perder_datos(cfg, base_vacia):
    """Como en Supabase: v3 ya está; preparar_base no lo recrea y conserva sus filas."""
    conn = conectar(cfg, base_vacia)
    preparar_base(conn)
    conn.execute("UPDATE meta SET valor = '3' WHERE clave = 'version_esquema'")
    conn.execute("ALTER TABLE usuarios DROP COLUMN correo")  # como el v3 original
    antes = conn.execute("SELECT count(*) FROM hist_interacciones").fetchone()[0]
    assert preparar_base(conn) is False
    assert version_esquema(conn) == 14
    assert conn.execute("SELECT count(*) FROM hist_interacciones").fetchone()[0] == antes == 204
    assert conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'"
                        " AND table_name = 'usuarios' AND column_name = 'correo'").fetchone()


def test_no_falta_ninguna_migracion():
    """Una versión saltada no se aplicaría nunca en una base que ya pasó de ella: preparar_base solo mira hacia adelante."""
    from app.db.conexion import MIGRACIONES, VERSION
    assert [n for n, _ in MIGRACIONES] == list(range(4, VERSION + 1))


def test_migracion_v4_es_idempotente(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    columnas = conn.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'carsystem'").fetchone()[0]
    assert preparar_base(conn) is False
    assert conn.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema = 'carsystem'").fetchone()[0] == columnas


def test_la_api_no_arranca_con_una_base_sin_migrar(cfg, base_vacia):
    import dataclasses

    from fastapi.testclient import TestClient

    from app.main import crear_app

    with psycopg.connect(base_vacia, autocommit=True) as c:
        c.execute("CREATE SCHEMA carsystem")
    app = crear_app(dataclasses.replace(cfg, database_url=base_vacia), seguimiento_activo=False)
    with pytest.raises(RuntimeError, match="app.db.cargar"):
        with TestClient(app):
            pass
