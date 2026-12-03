"""Análisis de marketing para gerencia (TASK-MKT-03): campañas con umbral, grupos de clientes, margen y reorden."""
import dataclasses
from datetime import date

import pytest

from app.db.conexion import conectar
from app.reglas import marketing
from tests.conftest import entrar, solicitud


def _ver(cliente, **q):
    return cliente.get("/api/marketing", headers=entrar(cliente, "gerente1"), params=q).json()


def _grupos(d):
    return {s["grupo"]: s for s in d["segmentos"]}


def test_reproduce_el_documento_al_30_de_septiembre(cliente):
    g = _grupos(_ver(cliente, corte="2026-09-30"))
    campos = ("clientes", "compras", "valor_cop", "valor_pct", "cotizaciones", "ganadas", "conversion_pct")
    assert [g["Alto valor"][c] for c in campos] == [3, 17, 12_443_000, 45.2, 35, 17, 48.6]
    assert [g["Recurrentes"][c] for c in campos] == [7, 25, 14_836_000, 53.9, 53, 25, 47.2]
    assert [g["Compra única"][c] for c in campos] == [2, 2, 236_000, 0.9, 8, 2, 25.0]
    assert g["Sin compras recientes"]["clientes"] == g["Sin compras"]["clientes"] == 0


def test_los_cinco_grupos_salen_en_orden_y_los_vacios_sin_porcentajes(cliente):
    d = _ver(cliente, corte="2026-09-30")
    assert [s["grupo"] for s in d["segmentos"]] == ["Alto valor", "Recurrentes", "Compra única", "Sin compras recientes", "Sin compras"]
    vacio = _grupos(d)["Sin compras"]
    assert vacio == {"grupo": "Sin compras", "clientes": 0, "compras": 0, "valor_cop": 0, "valor_pct": None,
                     "cotizaciones": 0, "ganadas": 0, "conversion_pct": None}


def test_con_otra_fecha_los_clientes_pasan_a_sin_compras_recientes(cfg):
    d = marketing.resumen(conectar(cfg), cfg, date(2026, 12, 2))
    assert {k: v["clientes"] for k, v in _grupos(d).items() if v["clientes"]} == {"Compra única": 2, "Sin compras recientes": 10}


@pytest.mark.parametrize("compras, valor, dias, esperado", [
    (4, 2_000_001, 15, "Alto valor"), (4, 2_000_000, 15, "Recurrentes"), (4, 3_000_000, 16, "Recurrentes"),
    (2, 1, 30, "Recurrentes"), (2, 1, 31, "Sin compras recientes"), (1, 9_000_000, 1, "Compra única"), (0, 0, None, "Sin compras")])
def test_limites_de_los_grupos(compras, valor, dias, esperado):
    assert marketing.grupo(compras, valor, dias) == esperado


def test_cotizar_y_no_comprar_cuenta_en_la_conversion(cliente):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=entrar(cliente, "asesor1"), json={"resultado": "perdida", "motivo": "Precio"})
    d = _ver(cliente)
    g = _grupos(d)["Sin compras"]
    assert (g["clientes"], g["cotizaciones"], g["ganadas"], g["conversion_pct"]) == (1, 1, 0, 0.0)
    nuevo = next(c for c in d["clientes"] if c["grupo"] == "Sin compras")
    assert (nuevo["compras"], nuevo["valor_cop"], nuevo["dias"]) == (0, 0, None)


def test_la_lista_de_clientes_no_expone_contacto(cliente):
    c = _ver(cliente)["clientes"][0]
    assert set(c) == {"cliente_id", "nombre", "segmento", "compras", "valor_cop", "dias", "grupo"}


def test_campanas_con_umbral_y_costo_maximo(cliente):
    d = _ver(cliente)
    c = {x["campana_id"]: x for x in d["campanas"]}
    assert d["roas_umbral"] == 3.7 and d["margen"] == {"sobre_costo_pct": 36.99, "del_precio_pct": 27.0}
    assert (c["CMP-02"]["estado"], c["CMP-02"]["costo_maximo_venta_cop"]) == ("rojo", 207_765)
    assert c["CMP-03"]["estado"] == "na"
    assert cliente.get("/api/resultados", headers=entrar(cliente, "gerente1")).json()["roas_umbral"] == 3.7


def test_campana_con_inversion_y_sin_ventas(cliente, cfg):
    conectar(cfg, cfg.database_url_admin).execute("UPDATE campanas SET inversion_cop = 100000 WHERE campana_id = 'CMP-06'")
    c = next(x for x in _ver(cliente)["campanas"] if x["campana_id"] == "CMP-06")
    assert (c["roas"], c["estado"], c["costo_maximo_venta_cop"]) == (0, "rojo", None)


@pytest.mark.parametrize("roas, estado", [(3.71, "verde"), (3.7, "amarillo"), (3.69, "rojo"), (None, "na")])
def test_colores_del_roas(roas, estado):
    assert marketing.estado_roas(roas, 3.7) == estado


def test_el_umbral_configurado_manda(cfg):
    assert marketing.umbral_roas(conectar(cfg), dataclasses.replace(cfg, roas_umbral=2.0)) == 2.0


@pytest.mark.parametrize("sobre_costo, umbral", [(36.99, 3.7), (20, 6.0), (0, None)])
def test_el_umbral_sale_del_margen_sin_redondear(cliente, cfg, sobre_costo, umbral):
    """1 ÷ margen del precio. Con margen 0 no hay umbral: el ROAS queda sin color y las dos páginas responden."""
    conectar(cfg, cfg.database_url_admin).execute("UPDATE reglas_precio SET porcentaje = ? WHERE tipo = 'margen_minimo'", (sobre_costo,))
    h = entrar(cliente, "gerente1")
    m, r = cliente.get("/api/marketing", headers=h), cliente.get("/api/resultados", headers=h)
    assert (m.status_code, r.status_code) == (200, 200)
    assert m.json()["roas_umbral"] == r.json()["roas_umbral"] == umbral
    estado = next(c["estado"] for c in m.json()["campanas"] if c["campana_id"] == "CMP-02")
    assert estado == ("na" if umbral is None else "rojo")


@pytest.mark.parametrize("cierre, dia, anterior", [
    ("2026-10-10T04:59:59Z", "2026-10-09", "2026-10-08"), ("2026-10-10T05:00:00Z", "2026-10-10", "2026-10-09")])
def test_el_corte_cuenta_en_el_dia_de_bogota(cliente, cfg, cierre, dia, anterior):
    h = entrar(cliente, "asesor1")
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    assert cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
    conectar(cfg, cfg.database_url_admin).execute("UPDATE cierres SET creado_en = ? WHERE solicitud_id = ?", (cierre, s["id"]))

    def totales(corte):
        g = _ver(cliente, corte=corte)["segmentos"]
        return [sum(x[k] for x in g) for k in ("compras", "cotizaciones", "ganadas")]
    antes = totales("2026-09-30")
    assert totales(anterior) == antes
    assert totales(dia) == [n + 1 for n in antes]


def test_el_punto_de_reorden_no_sube_por_el_redondeo(cliente, cfg):
    """54 unidades × 46 días ÷ 92 son 27 exactos; dividir primero da 27,000000000000004 y pediría una más."""
    admin = conectar(cfg, cfg.database_url_admin)
    admin.execute("UPDATE existencias SET tiempo_reposicion_dias = 46, stock_minimo = 1 WHERE sku = 'FR-101'")
    admin.execute("UPDATE hist_ventas SET cantidad = cantidad + 54 - (SELECT SUM(cantidad) FROM hist_ventas WHERE sku = 'FR-101')"
                  " WHERE venta_id = (SELECT MIN(venta_id) FROM hist_ventas WHERE sku = 'FR-101')")
    assert next(x for x in _ver(cliente)["referencias"] if x["sku"] == "FR-101")["punto_reorden"] == 27 + 1


def test_margen_y_reorden_por_referencia(cliente):
    r = {x["sku"]: x for x in _ver(cliente)["referencias"]}
    assert {s for s, x in r.items() if x["reponer"]} == {"FR-101", "MO-201", "EL-401", "RE-501", "FI-601"}
    b = r["EL-401"]
    assert (b["margen_lista_pct"], b["descuento_maximo_pct"], b["existencias"], b["punto_reorden"]) == (28.05, 1.43, 7, 11)


def test_solo_gerencia_y_corte_valido(cliente):
    assert cliente.get("/api/marketing").status_code == 401
    assert cliente.get("/api/marketing", headers=entrar(cliente, "asesor1")).status_code == 403
    h = entrar(cliente, "gerente1")
    for corte in ("2999-01-01", "ayer", "0", "1700006400", "20260930", "2026-09-30T00:00:00", "2026-02-30", ""):
        assert cliente.get("/api/marketing", headers=h, params={"corte": corte}).status_code == 422, corte


def test_catalogo_e_indicadores_no_ganan_campos(cliente):
    catalogo = cliente.get("/api/catalogo")
    entrar(cliente, "gerente1")
    indicadores = cliente.get("/api/kpi/publico")
    assert catalogo.status_code == indicadores.status_code == 200
    texto = indicadores.text + catalogo.text
    assert not any(x in texto for x in ("costo_promedio", "margen", "costo_maximo", "umbral"))
