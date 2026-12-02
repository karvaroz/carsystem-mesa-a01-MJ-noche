"""Líneas base verificadas contra los CSV (T-14) y cálculo de indicadores."""
from datetime import datetime, timezone

from app.api.kpi import horas_habiles
from app.reglas import campanas
from tests.conftest import entrar, solicitud


def _ind(cliente, kpi):
    return next(i for i in cliente.get("/api/kpi").json()["indicadores"] if i["id"] == kpi)


def test_lineas_base(cliente):
    assert _ind(cliente, "KPI-01")["linea_base"] == 4.0
    assert _ind(cliente, "KPI-03")["linea_base"] == 45.8
    assert _ind(cliente, "KPI-04")["linea_base"] == 76.0
    seg = _ind(cliente, "KPI-07")["por_segmento"]
    assert seg["Taller"]["linea_base"] == 48.1 and seg["Particular"]["linea_base"] == 42.9


def test_roas_historico(cliente):
    conn = cliente.app.state.cfg
    from app.db.conexion import conectar
    m = {x["campana_id"]: x for x in campanas.metricas(conectar(conn))}
    assert m["CMP-01"]["roas"] == 0.09 and m["CMP-02"]["roas"] == 1.81
    assert m["CMP-03"]["roas"] is None  # inversión 0 (RD-13)


def test_kpi_actual_se_mueve_tras_cotizar(cliente):
    cliente.post("/api/solicitudes", json=solicitud(origen="Perfil de Google"))
    k1 = _ind(cliente, "KPI-01")
    assert k1["n"] == 1 and k1["valor_actual"] is not None and k1["valor_actual"] < 0.1
    assert _ind(cliente, "KPI-02")["valor_actual"] == 100.0
    assert _ind(cliente, "KPI-04")["valor_actual"] == 100.0


def test_venta_cruzada(cliente):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h,
                 json={"resultado": "ganada", "items_adicionales": [{"sku": "FI-602", "cantidad": 1}]})
    assert _ind(cliente, "KPI-06")["valor_actual"] == 100.0


def test_horas_habiles():
    # Viernes 18:00 Bogotá (23:00 UTC) → lunes 8:00 Bogotá (13:00 UTC): sábado 5,5 h + lunes 0,5 h
    a = datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc)
    b = datetime(2026, 12, 7, 13, 0, tzinfo=timezone.utc)
    assert horas_habiles(a, b) == 6.0


def test_kpi_token(cfg, enviados):
    import dataclasses
    from fastapi.testclient import TestClient
    from app.main import crear_app
    app = crear_app(dataclasses.replace(cfg, kpi_token="t0k3n"), seguimiento_activo=False)
    with TestClient(app) as c:
        assert c.get("/api/kpi").status_code == 401
        assert c.get("/api/kpi", params={"token": "t0k3n"}).status_code == 200


def test_registro_de_accesos_no_guarda_el_token():
    """uvicorn escribe la dirección completa; en AWS ese registro va a CloudWatch."""
    import logging
    import app.main  # noqa: F401  instala el filtro al importar, como hace uvicorn
    reg = logging.getLogger("uvicorn.access")

    def linea(ruta):
        r = reg.makeRecord(reg.name, logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:1", "GET", ruta, "1.1", 200), None)
        filtrado = reg.filter(r)
        assert filtrado
        return (filtrado if isinstance(filtrado, logging.LogRecord) else r).getMessage()

    assert "s3creto" not in linea("/api/kpi?token=s3creto")
    ultima = linea("/api/kpi/solicitudes?a=1&token=s3creto&b=2")
    assert "s3creto" not in ultima and "a=1" in ultima and "b=2" in ultima
    assert "/api/catalogo?marca=Mazda" in linea("/api/catalogo?marca=Mazda")


def test_indicadores_publicos_sin_token_ni_datos_personales(cfg, enviados):
    import dataclasses
    from fastapi.testclient import TestClient
    from app.main import crear_app
    app = crear_app(dataclasses.replace(cfg, kpi_token="t0k3n"), seguimiento_activo=False)
    with TestClient(app) as c:
        r = c.get("/api/kpi/publico")
        assert r.status_code == 200
        d = r.json()
        assert set(d) == {"generado_en", "indicadores", "segmentos", "campanas"}
        assert [i["id"] for i in d["indicadores"]] == ["KPI-01", "KPI-02", "KPI-03", "KPI-04"]
        assert all(set(i) == {"id", "nombre", "linea_base", "valor_actual", "meta", "sentido", "n"} for i in d["indicadores"])
        assert d["segmentos"] == [{"segmento": "Taller", "linea_base": 48.1, "valor_actual": None, "cerradas": 0},
                                  {"segmento": "Particular", "linea_base": 42.9, "valor_actual": None, "cerradas": 0}]
        # El dueño aprobó publicar inversión y ventas por campaña (2026-12-02): es un proyecto educativo.
        cmp2 = next(x for x in d["campanas"] if x["campana_id"] == "CMP-02")
        assert cmp2["inversion_cop"] == 850000 and cmp2["valor_ventas_cop"] == 1539000 and cmp2["roas"] == 1.81
        assert set(cmp2) == {"campana_id", "nombre", "tipo", "inversion_cop", "embudo", "valor_ventas_cop", "roas", "costo_por_venta_cop"}
        # Lo demás sigue cerrado.
        assert c.get("/api/kpi").status_code == 401 and c.get("/api/kpi/solicitudes").status_code == 401


def test_indicadores_publicos_se_calculan_una_vez_por_minuto(cliente, monkeypatch):
    """Endpoint abierto a internet: muchas visitas no deben repetir las consultas a la base."""
    from app.api import kpi
    reloj = [1000.0]
    monkeypatch.setattr(kpi, "_reloj", lambda: reloj[0])
    n = lambda: cliente.get("/api/kpi/publico").json()["indicadores"][0]["n"]
    assert n() == 0
    cliente.post("/api/solicitudes", json=solicitud())
    assert n() == 0
    reloj[0] += 61
    assert n() == 1
