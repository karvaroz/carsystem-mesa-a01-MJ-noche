"""Líneas base verificadas contra los CSV (T-14) y cálculo de indicadores."""
from datetime import date, datetime, timezone

import pytest

from app.api.kpi import horas_habiles
from app.db.conexion import conectar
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


def _campana(cliente, campana_id):
    return next(c for c in _ind(cliente, "KPI-08")["por_campana"] if c["campana_id"] == campana_id)


@pytest.mark.parametrize("codigo, esperado", [("WA-CMP01", "CMP-01"), ("CMP-01", "CMP-01"), ("wa-cmp-06", "CMP-06"),
                                              ("CMP-99", None), ("otro-enlace", None), ("x" * 500, None)])
def test_enlace_de_campana_nunca_bloquea_la_solicitud(cliente, codigo, esperado):
    """El enlace de la guía (?c=WA-CMP01) se atribuye a CMP-01; uno desconocido se ignora, no impide cotizar."""
    r = cliente.post("/api/solicitudes", json=solicitud(campana=codigo))
    assert r.status_code == 201, r.text
    assert cliente.get("/api/kpi/solicitudes").json()[-1]["campana_id"] == esperado


def test_embudo_por_campana_historico(cliente):
    c = _campana(cliente, "CMP-03")  # reactivar compras de talleres
    assert c["embudo"] == {"contactos": 6, "cotizaciones": 6, "ventas": 4}
    assert c["talleres"] == 3 and c["conversion_pct"] == 66.7 and c["ventas_recuperadas"] == 4
    assert c["costo_por_venta_cop"] is None  # sin inversión
    assert _campana(cliente, "CMP-02")["costo_por_venta_cop"] == 425000
    assert _campana(cliente, "CMP-04")["ventas_recuperadas"] == 0


def test_embudo_por_campana_suma_el_sistema(cliente, cfg):
    vacia = _campana(cliente, "CMP-06")
    assert vacia["conversion_pct"] is None and vacia["talleres"] == 0 and vacia["ventas_recuperadas"] == 0
    h = entrar(cliente, "asesor1")

    def vender():
        s = cliente.post("/api/solicitudes", json=solicitud(tipo_cliente="Taller", campana="WA-CMP06")).json()
        assert cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
        return s["id"]

    primera = vender()
    c = _campana(cliente, "CMP-06")
    assert c["talleres"] == 1 and c["conversion_pct"] == 100.0 and c["ventas_recuperadas"] == 0  # primera compra
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("UPDATE cierres SET creado_en = creado_en - interval '400 days' WHERE solicitud_id = ?", (primera,))
    vender()
    c = _campana(cliente, "CMP-06")
    assert c["talleres"] == 1 and c["embudo"]["ventas"] == 2 and c["ventas_recuperadas"] == 1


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
    assert horas_habiles(a, b, frozenset()) == 6.0


def test_horas_habiles_descuenta_festivos():
    a = datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc)
    b = datetime(2026, 12, 7, 13, 0, tzinfo=timezone.utc)
    assert horas_habiles(a, b, frozenset({date(2026, 12, 5)})) == 0.5
    assert horas_habiles(a, b, frozenset()) == 6.0


def test_el_indicador_usa_los_festivos_de_la_base(cliente, cfg, monkeypatch):
    from app.api import kpi
    for _ in range(2):
        assert cliente.post("/api/solicitudes", json=solicitud()).status_code == 201
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("INSERT INTO festivos (fecha, nombre) VALUES ('2031-01-01', 'Año Nuevo')")
    tabla = {date.fromisoformat(f["fecha"]) for f in conn.execute("SELECT fecha FROM festivos").fetchall()}
    recibidos = []
    monkeypatch.setattr(kpi, "horas_habiles", lambda inicio, fin, festivos: recibidos.append(festivos) or 2.5)
    assert _ind(cliente, "KPI-01")["horas_habiles"] == 2.5
    assert recibidos == [tabla, tabla] and date(2031, 1, 1) in tabla
    assert recibidos[0] is recibidos[1]  # se leen una vez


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


def test_indicadores_solo_los_ve_gerencia(cliente):
    """También con la respuesta ya guardada en memoria: el rol se verifica antes de leerla."""
    def sin_acceso():
        cliente.cookies.clear()
        assert cliente.get("/api/kpi/publico").status_code == 401
        entrar(cliente, "asesor1")
        assert cliente.get("/api/kpi/publico").status_code == 403

    sin_acceso()
    entrar(cliente, "gerente1")
    assert cliente.get("/api/kpi/publico").status_code == 200
    sin_acceso()


def test_indicadores_de_gerencia_sin_datos_personales(cliente):
    import dataclasses
    cliente.app.state.cfg = dataclasses.replace(cliente.app.state.cfg, kpi_token="t0k3n")
    entrar(cliente, "gerente1")
    r = cliente.get("/api/kpi/publico")
    assert r.status_code == 200
    d = r.json()
    assert set(d) == {"generado_en", "indicadores", "segmentos", "campanas", "versiones"}
    assert d["versiones"] == [{"version": v, "enviadas": 0, "conversion": None} for v in ("A", "B")]
    assert [i["id"] for i in d["indicadores"]] == [f"KPI-0{n}" for n in range(1, 7)]
    assert all(set(i) == {"id", "nombre", "linea_base", "valor_actual", "meta", "sentido", "n"} for i in d["indicadores"])
    assert d["segmentos"] == [{"segmento": "Taller", "linea_base": 48.1, "valor_actual": None, "cerradas": 0},
                              {"segmento": "Particular", "linea_base": 42.9, "valor_actual": None, "cerradas": 0}]
    # Inversión y ventas por campaña: las ve gerencia.
    cmp2 = next(x for x in d["campanas"] if x["campana_id"] == "CMP-02")
    assert cmp2["inversion_cop"] == 850000 and cmp2["valor_ventas_cop"] == 1539000 and cmp2["roas"] == 1.81
    assert set(cmp2) == {"campana_id", "nombre", "tipo", "inversion_cop", "embudo", "valor_ventas_cop", "roas",
                         "costo_por_venta_cop", "conversion_pct", "talleres", "ventas_recuperadas"}
    # La sesión no reemplaza el token de Power BI.
    assert cliente.get("/api/kpi").status_code == 401 and cliente.get("/api/kpi/solicitudes").status_code == 401


def test_indicadores_se_calculan_una_vez_por_minuto(cliente, monkeypatch):
    """Muchas visitas no deben repetir las consultas a la base."""
    from app.api import kpi
    reloj = [1000.0]
    monkeypatch.setattr(kpi, "_reloj", lambda: reloj[0])
    entrar(cliente, "gerente1")
    n = lambda: cliente.get("/api/kpi/publico").json()["indicadores"][0]["n"]
    assert n() == 0
    cliente.post("/api/solicitudes", json=solicitud())
    assert n() == 0
    reloj[0] += 61
    assert n() == 1
