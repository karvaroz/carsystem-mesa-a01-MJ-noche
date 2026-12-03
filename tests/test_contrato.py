"""El contrato JSON de la API no cambia con el modelo v3 (ADR-007)."""
from tests.conftest import entrar


def test_reglas_de_precio_conservan_fechas_y_se_pueden_reenviar(cliente):
    h = entrar(cliente, "gerente1")
    reglas = cliente.get("/api/reglas-precio", headers=h).json()
    assert reglas and all(r["tipo"] in ("segmento", "oferta", "volumen") for r in reglas)  # el margen mínimo no se edita aquí
    r = next(r for r in reglas if r["tipo"] == "segmento")  # la interfaz de volumen llega con otra tarea
    assert len(r["vigente_desde"]) == 10 and isinstance(r["id"], int)
    # La interfaz reenvía lo que recibió al activar o desactivar una regla.
    cuerpo = {k: r[k] for k in ("tipo", "segmento", "sku", "porcentaje", "vigente_desde", "vigente_hasta")} | {"activo": False}
    assert cliente.put(f"/api/reglas-precio/{r['id']}", headers=h, json=cuerpo).status_code == 200


def test_bandeja_y_usuarios_usan_id_y_banderas_0_1(cliente):
    h = entrar(cliente, "gerente1")
    usuarios = cliente.get("/api/usuarios", headers=h).json()
    assert {"id", "usuario", "activo"} <= set(usuarios[0]) and usuarios[0]["activo"] in (0, 1)
    auditoria = cliente.get("/api/auditoria", headers=h).json()
    assert auditoria and "id" in auditoria[0] and auditoria[0]["creado_en"].endswith("Z")


def test_referencia_repetida_se_suma_en_una_linea(cliente):
    from tests.conftest import solicitud

    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 1}, {"sku": "FR-101", "cantidad": 2}]))
    assert r.status_code == 201, r.text
    assert [(i["sku"], i["cantidad"]) for i in r.json()["items"]] == [("FR-101", 3)]


def test_venta_cruzada_de_una_referencia_ya_cotizada(cliente):
    from tests.conftest import entrar, solicitud

    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h,
                     json={"resultado": "ganada", "items_adicionales": [{"sku": "FR-101", "cantidad": 1}]})
    assert r.status_code == 201, r.text
    assert r.json()["valor_cop"] == 2 * s["items"][0]["precio_unitario"]
