"""La app se niega a crear o migrar sobre un esquema de otro modelo (el `carsystem` v3 de Supabase)."""
import dataclasses

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql

from app.db.cargar import cargar
from app.db.conexion import EsquemaIncompatible, conectar, crear_esquema
from app.main import crear_app
from tests.conftest import URL_PRUEBAS


def _esquema_v3(esquema: str) -> None:
    """Fragmento con la forma del v3 de Supabase: tablas propias y PK *_id."""
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as c:
        c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(esquema)))
        c.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(esquema)))
        c.execute("CREATE TABLE empleados (empleado_id text PRIMARY KEY, nombre text NOT NULL)")
        c.execute("CREATE TABLE solicitudes (solicitud_id bigint PRIMARY KEY, creada_en timestamptz NOT NULL DEFAULT now())")
        c.execute("INSERT INTO solicitudes (solicitud_id) VALUES (1)")


def _columnas(esquema: str, tabla: str) -> set[str]:
    with psycopg.connect(URL_PRUEBAS) as c:
        return {r[0] for r in c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = %s"
                                        " AND table_name = %s", (esquema, tabla))}


def test_rechaza_v3_sin_tocar_nada(cfg):
    _esquema_v3(cfg.db_schema)
    conn = conectar(cfg)
    with pytest.raises(EsquemaIncompatible) as e:
        crear_esquema(conn, cfg.db_schema)
    assert "empleados" in str(e.value) and "solicitudes.solicitud_id" in str(e.value) and "DB_SCHEMA" in str(e.value)
    assert _columnas(cfg.db_schema, "solicitudes") == {"solicitud_id", "creada_en"}  # sin ALTER TABLE
    assert _columnas(cfg.db_schema, "meta") == set()  # sin CREATE TABLE


def test_la_app_no_arranca_contra_v3(cfg):
    _esquema_v3(cfg.db_schema)
    with pytest.raises(EsquemaIncompatible):
        cargar(cfg)
    with pytest.raises(EsquemaIncompatible):
        with TestClient(crear_app(cfg, seguimiento_activo=False)):
            pass


def test_la_firma_de_columnas_basta(cfg):
    """Aunque no haya tablas ajenas, una tabla compartida con forma v3 también se rechaza."""
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as c:
        c.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(cfg.db_schema)))
        c.execute(sql.SQL("CREATE TABLE {}.productos (sku text PRIMARY KEY, nombre text)").format(sql.Identifier(cfg.db_schema)))
    with pytest.raises(EsquemaIncompatible, match="productos.nombre"):
        crear_esquema(conectar(cfg), cfg.db_schema)


def test_esquema_propio_sigue_funcionando(cfg):
    assert cargar(cfg) is True       # esquema nuevo: crea y carga
    assert cargar(cfg) is False      # segundo arranque: el guardia acepta su propio esquema
    otro = dataclasses.replace(cfg, db_schema=cfg.db_schema + "_vacio")
    try:
        crear_esquema(conectar(otro), otro.db_schema)  # esquema inexistente: permitido
    finally:
        with psycopg.connect(URL_PRUEBAS, autocommit=True) as c:
            c.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(otro.db_schema)))
