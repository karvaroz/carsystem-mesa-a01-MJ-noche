"""Flujo completo por las dos ramas (hitos H1, H2 y H3) y casos borde del diseño."""
from app.db.cargar import verificar
from app.db.conexion import conectar
from tests.conftest import entrar, solicitud


def test_h1_carga_inicial(cliente, cfg):
    for tabla, (real, esperado) in verificar(cfg).items():
        assert real == esperado, tabla
    conn = conectar(cfg)
    assert conn.execute("SELECT SUM(saldo) FROM saldo_actual").fetchone()[0] == 127  # stock_fisico (K-5)


def test_catalogo_por_vehiculo(cliente):
    r = cliente.get("/api/catalogo", params={"marca": "Mazda", "linea": "3", "anio": 2016}).json()
    skus = {p["sku"]: p for p in r}
    assert "FR-101" in skus and skus["FR-101"]["requiere_asesor"] is False
    assert skus["EL-401"]["requiere_asesor"] is True  # "Varios modelos"
    assert "existencias" not in skus["FR-101"] and "unidades" not in skus["FR-101"]  # el cliente no ve cantidades
    fuera = cliente.get("/api/catalogo", params={"marca": "Mazda", "linea": "3", "anio": 2010}).json()
    assert "FR-101" not in {p["sku"] for p in fuera}


def test_ficha_completa_sin_datos_internos(cliente):
    f = cliente.get("/api/catalogo/FR-101").json()
    assert f["referencia_fabricante"] == "FT-D1729" and f["especificacion"] and f["garantia_meses"] >= 0
    assert {"marca": "Mazda", "linea": "3"}.items() <= f["compatibilidades"][0].items()
    assert set(f) == {"sku", "producto", "categoria", "precio_cop", "marca_repuesto", "garantia_meses", "disponible",
                      "especificacion", "referencia_fabricante", "fotos", "compatibilidades"}
    assert cliente.get("/api/catalogo/ZZ-999").status_code == 404


def test_vehiculos_para_selectores(cliente):
    v = {m["marca"]: {l["linea"]: l for l in m["lineas"]} for m in cliente.get("/api/catalogo/vehiculos").json()}
    assert set(v) == {"Chevrolet", "Mazda", "Renault"}
    assert v["Mazda"]["3"]["anio_desde"] == 2014 and v["Mazda"]["3"]["anio_hasta"] == 2019
    assert "" not in v["Renault"]  # las filas genéricas (sin línea) no aparecen como opción


def test_h2_respuesta_automatica_con_existencias(cliente, enviados):
    r = cliente.post("/api/solicitudes", json=solicitud())
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["estado"] == "precio_enviado"
    assert cuerpo["precio_total"] == 128000  # particular: precio de lista
    tipos = [t for t, _ in enviados]
    assert tipos == ["respuesta"]
    assert enviados[0][1]["correo"] == "taller@example.com"


def test_taller_recibe_descuento_de_segmento(cliente):
    r = cliente.post("/api/solicitudes", json=solicitud(tipo_cliente="Taller", correo="t2@example.com")).json()
    assert r["precio_total"] == 121600  # 128.000 × 0,95


def test_sin_ley_1581_se_rechaza(cliente):
    r = cliente.post("/api/solicitudes", json=solicitud(acepta_ley_1581=False))
    assert r.status_code == 422
    assert "acepta_ley_1581" in r.json()["error"]["campos"]


def test_correo_invalido_y_campos_extra(cliente):
    assert cliente.post("/api/solicitudes", json=solicitud(correo="no-es-correo")).status_code == 422
    assert cliente.post("/api/solicitudes", json=solicitud(rol="gerencia")).status_code == 422


def test_idempotencia(cliente):
    h = {"Idempotency-Key": "abc-123"}
    a = cliente.post("/api/solicitudes", json=solicitud(), headers=h).json()
    b = cliente.post("/api/solicitudes", json=solicitud(), headers=h).json()
    assert a["id"] == b["id"]


def test_h3_rama_sin_existencias_bandeja_confirmar_cerrar(cliente, enviados, cfg):
    # 13 unidades de FR-101 cuando hay 12 → bandeja
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 13}])).json()
    assert r["estado"] == "en_bandeja" and "precio_total" not in r
    assert ("aviso_asesor" in [t for t, _ in enviados])
    h = entrar(cliente, "asesor1")
    bandeja = cliente.get("/api/bandeja").json()
    assert any(s["id"] == r["id"] for s in bandeja)
    assert cliente.post(f"/api/solicitudes/{r['id']}/confirmar", json={}, headers=h).status_code == 422  # sin borrador
    ok = cliente.post(f"/api/solicitudes/{r['id']}/confirmar", json={"borrador": "Hola, tenemos 12 hoy y 1 en 3 días."}, headers=h)
    assert ok.status_code == 200 and ok.json()["precio_total"] == 13 * 125_400  # 13 × 128.000 = 1.664.000: tramo de 2 %; 128.000 × 0,98 = 125.440 → 125.400
    # Ganar con 13 unidades cuando hay 12 → 409, existencias nunca negativas
    assert cliente.post(f"/api/solicitudes/{r['id']}/cierre", json={"resultado": "ganada"}, headers=h).status_code == 409
    perdida = cliente.post(f"/api/solicitudes/{r['id']}/cierre", json={"resultado": "perdida", "motivo": "Sin disponibilidad"}, headers=h)
    assert perdida.status_code == 201


def test_cierre_ganada_descuenta_y_marca_reorden(cliente, cfg):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h,
                     json={"resultado": "ganada", "items_adicionales": [{"sku": "FI-602", "cantidad": 1}]})
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["valor_cop"] == 128000 + 67000
    assert {"sku": "FR-101", "existencias": 11, "stock_minimo": 15} in cuerpo["reorden"]
    conn = conectar(cfg)
    assert conn.execute("SELECT saldo FROM saldo_actual WHERE sku = 'FR-101'").fetchone()[0] == 11
    assert conn.execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'cierre_ganada'").fetchone()[0] == 1
    # No se puede cerrar dos veces
    assert cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"}).status_code == 409


def test_venta_cruzada_con_referencia_inexistente_no_cierra_ni_escribe(cliente, cfg):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    conn = conectar(cfg)
    tablas = ("solicitudes", "solicitud_items", "cierres", "movimientos_stock", "recordatorios", "auditoria")
    leer = lambda: {t: sorted(str(dict(f)) for f in conn.execute(f"SELECT * FROM {t}").fetchall()) for t in tablas}
    antes = leer()
    mala, buena = {"sku": "ZZ-999", "cantidad": 1}, {"sku": "FI-602", "cantidad": 1}
    for items in ([mala], [buena, mala]):
        r = cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada", "items_adicionales": items})
        assert r.status_code == 422, r.text
        assert r.json() == {"error": {"codigo": "VALIDACION", "mensaje": "La referencia ZZ-999 no existe. Revise el SKU."}}
        assert leer() == antes
    # Con la referencia corregida, la misma venta se cierra
    r = cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada", "items_adicionales": [buena]})
    assert r.status_code == 201, r.text


def test_cerrada_no_vuelve_a_la_bandeja_aunque_el_correo_este_pendiente(cliente, monkeypatch):
    from app.integraciones import make
    monkeypatch.setattr(make, "enviar", lambda cfg, tipo, datos: False)  # Make caído → envio_pendiente
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    assert any(x["id"] == s["id"] for x in cliente.get("/api/bandeja").json())
    cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"})
    assert not any(x["id"] == s["id"] for x in cliente.get("/api/bandeja").json())


def test_perdida_exige_motivo_de_la_lista(cliente):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    url = f"/api/solicitudes/{s['id']}/cierre"
    assert cliente.post(url, headers=h, json={"resultado": "perdida"}).status_code == 422
    assert cliente.post(url, headers=h, json={"resultado": "perdida", "motivo": "No registrado"}).status_code == 422
    assert cliente.post(url, headers=h, json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201


def test_vehiculo_sin_compatibilidad_clara_va_a_bandeja(cliente):
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "EL-401", "cantidad": 1}])).json()
    assert r["estado"] == "en_bandeja"
    r2 = cliente.post("/api/solicitudes", json=solicitud(correo="x@example.com", vehiculo=None)).json()
    assert r2["estado"] == "en_bandeja"


def test_fi601_renault_va_a_la_bandeja(cliente):
    """Decisión del dueño (ADR-007): en v3, FI-601 para Renault requiere confirmación de un asesor."""
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FI-601", "cantidad": 1}],
                                                        vehiculo={"marca": "Renault", "linea": "Logan", "anio": 2015})).json()
    assert r["estado"] == "en_bandeja"
