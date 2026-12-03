"""SR-30: encabezados de permisos y aislamiento, y documentación de la API apagada con HTTPS."""
import dataclasses

from fastapi.testclient import TestClient

from app.main import PERMISOS, crear_app


def test_la_api_niega_permisos_del_navegador_y_aisla_la_ventana(cliente):
    r = cliente.get("/api/salud")
    assert r.status_code == 200
    assert r.headers["Permissions-Policy"] == PERMISOS
    assert r.headers["Cross-Origin-Opener-Policy"] == "same-origin"


def test_los_encabezados_tambien_van_en_los_errores(cliente):
    r = cliente.get("/api/auth/yo")
    assert r.status_code == 401
    assert r.headers["Permissions-Policy"] == PERMISOS


def test_sin_https_la_documentacion_sigue_disponible(cliente):
    assert cliente.get("/api/docs").status_code == 200
    assert cliente.get("/openapi.json").status_code == 200


def test_con_https_no_hay_documentacion_ni_esquema(cfg, enviados):
    app = crear_app(dataclasses.replace(cfg, https=True), seguimiento_activo=False)
    with TestClient(app) as c:
        assert c.get("/api/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404
        r = c.get("/api/salud")
        assert r.headers["Strict-Transport-Security"] == "max-age=31536000"
