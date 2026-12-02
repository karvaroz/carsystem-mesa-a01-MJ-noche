import dataclasses
import os
import uuid

import psycopg
import pytest
from psycopg import sql
from fastapi.testclient import TestClient

from app.auth.seguridad import hash_contrasena
from app.config import cargar_config
from app.db.conexion import ahora, conectar
from app.integraciones import make
from app.main import crear_app

CONTRASENA = "contrasena-segura-1"


# PostgreSQL local de pruebas, nunca la base desplegada (ADR-005):
#   docker compose --profile pruebas up -d postgres-pruebas
URL_PRUEBAS = os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:pruebas@127.0.0.1:54333/carsystem_pruebas")


@pytest.fixture
def cfg(monkeypatch):
    for var in ("GEMINI_API_KEY", "MAKE_WEBHOOK_URL", "KPI_TOKEN", "ROAS_UMBRAL"):
        monkeypatch.setenv(var, "")
    base = cargar_config()
    esquema = f"prueba_{uuid.uuid4().hex[:12]}"  # una base vacía por prueba, como el archivo temporal de SQLite
    yield dataclasses.replace(base, database_url=URL_PRUEBAS, db_schema=esquema,
                              make_webhook_url="http://make.invalid/hook", gemini_api_key="", kpi_token="",
                              roas_umbral=None, https=False)
    with psycopg.connect(URL_PRUEBAS, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(esquema)))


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
            conn.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol, creado_en, actualizado_en) VALUES (?, ?, ?, ?, ?)",
                         (usuario, hash_contrasena(CONTRASENA), rol, t, t))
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
