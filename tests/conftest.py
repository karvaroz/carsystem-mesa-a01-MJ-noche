import dataclasses
import os
import uuid

import psycopg
import pytest
from psycopg import conninfo, sql
from fastapi.testclient import TestClient

from app.auth.seguridad import hash_contrasena
from app.config import cargar_config
from app.db.cargar import cargar
from app.db.conexion import ahora, conectar
from app.integraciones import make
from app.main import crear_app

CONTRASENA = "contrasena-segura-1"


# PostgreSQL local de pruebas, nunca la base desplegada (ADR-005):
#   docker compose --profile pruebas up -d postgres-pruebas
URL_PRUEBAS = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:pruebas@127.0.0.1:54333/carsystem_pruebas")
PLANTILLA = "carsystem_plantilla_v3"


def _url_base(nombre: str) -> str:
    return conninfo.make_conninfo(URL_PRUEBAS, dbname=nombre)


@pytest.fixture(scope="session")
def plantilla():
    """Una base con v3 + migraciones + datos de la aplicación, preparada una vez por sesión de pruebas.
    Cada prueba recibe una copia propia (CREATE DATABASE … TEMPLATE), como el archivo temporal de SQLite."""
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(PLANTILLA)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(PLANTILLA)))
    base = dataclasses.replace(cargar_config(), database_url=_url_base(PLANTILLA), database_url_admin="", db_schema="carsystem")
    cargar(base)
    # La API corre con el rol de v3, no con el dueño (ADR-007): así las pruebas también verifican sus permisos.
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as admin:
        admin.execute("ALTER ROLE carsystem_api WITH LOGIN PASSWORD 'pruebas_api'")
    yield PLANTILLA


@pytest.fixture
def cfg(monkeypatch, plantilla):
    for var in ("GEMINI_API_KEY", "MAKE_WEBHOOK_URL", "KPI_TOKEN", "ROAS_UMBRAL"):
        monkeypatch.setenv(var, "")
    base = cargar_config()
    nombre = f"prueba_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(sql.Identifier(nombre), sql.Identifier(plantilla)))
    api = conninfo.make_conninfo(_url_base(nombre), user="carsystem_api", password="pruebas_api")
    yield dataclasses.replace(base, database_url=api, database_url_admin=_url_base(nombre), db_schema="carsystem",
                              make_webhook_url="http://make.invalid/hook", gemini_api_key="", kpi_token="",
                              roas_umbral=None, https=False)
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre)))


@pytest.fixture
def base_vacia():
    """Una base sin el esquema carsystem, destino de las restauraciones y de las pruebas de migración."""
    nombre = "vacia_" + uuid.uuid4().hex[:10]
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
    yield _url_base(nombre)
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as c:
        c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre)))


@pytest.fixture
def enviados(monkeypatch):
    """Captura los envíos a Make en lugar de llamar a la red."""
    lista = []

    def falso(cfg, tipo, datos):
        lista.append((tipo, datos))
        return True

    monkeypatch.setattr(make, "enviar", falso)
    return lista


@pytest.fixture
def cliente(cfg, enviados):
    app = crear_app(cfg, seguimiento_activo=False)
    with TestClient(app) as c:
        conn = conectar(cfg)
        t = ahora()
        for usuario, rol in (("asesor1", "asesor"), ("gerente1", "gerencia")):
            conn.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol) VALUES (?, ?, ?)",
                         (usuario, hash_contrasena(CONTRASENA), rol))
        conn.close()
        yield c


def entrar(c: TestClient, usuario: str) -> dict:
    """Inicia sesión y devuelve los encabezados con el token CSRF."""
    r = c.post("/api/auth/login", json={"usuario": usuario, "contrasena": CONTRASENA})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": c.cookies.get("carsystem_csrf")}


def solicitud(**cambios) -> dict:
    datos = {
        "nombre": "Taller Prueba", "correo": "taller@example.com", "tipo_cliente": "Particular", "canal": "Web",
        "items": [{"sku": "FR-101", "cantidad": 1}], "vehiculo": {"marca": "Mazda", "linea": "3", "anio": 2016},
        "mensaje": "Necesito pastillas de freno", "acepta_ley_1581": True, "autoriza_seguimiento": True,
    }
    datos.update(cambios)
    return datos
