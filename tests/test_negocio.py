"""Pantallas de gestión: cotización del personal, clientes, campañas y preguntas de la IA (v7)."""
import psycopg
import pytest

from app.db.conexion import conectar
from app.ia import gemini
from tests.conftest import entrar, solicitud


def _equipo(**cambios):
    datos = {"nombre": "Cliente Mostrador", "tipo_cliente": "Particular", "canal": "Mostrador", "items": [{"sku": "FR-101", "cantidad": 1}],
             "vehiculo": {"marca": "Mazda", "linea": "3", "anio": 2016}, "acepta_ley_1581": True}
    return {**datos, **cambios}


def _kpi(cliente):
    return cliente.get("/api/kpi/solicitudes").json()[-1]


# ---------- Cotización del personal ----------

def test_personal_cotiza_a_cliente_nuevo_sin_correo(cliente, enviados):
    h = entrar(cliente, "asesor1")
    r = cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo())
    assert r.status_code == 201, r.text
    assert r.json()["precio_total"] == 128000 and r.json()["correo_enviado"] is False
    assert enviados == []  # sin correo no se llama a Make
    assert _kpi(cliente)["canal"] == "Mostrador"
    # No queda como correo pendiente: nadie puede reintentar un envío sin dirección
    assert cliente.get("/api/bandeja?estado=pendientes").json() == []
    e = cliente.get("/api/auditoria", headers=entrar(cliente, "gerente1")).json()
    assert any(x["accion"] == "registrar_solicitud" and x["usuario"] == "asesor1" for x in e)


def test_personal_cotiza_a_cliente_conocido_con_su_tipo_registrado(cliente, cfg):
    h = entrar(cliente, "asesor1")
    taller = cliente.get("/api/clientes?q=Taller La 80").json()[0]
    r = cliente.post("/api/solicitudes/equipo", headers=h,
                     json=_equipo(cliente_id=taller["id"], tipo_cliente="Particular", canal="WhatsApp")).json()
    assert r["precio_total"] == 121600  # descuento de taller: manda el tipo guardado, no el que llegue
    n = conectar(cfg).execute("SELECT COUNT(*) FROM clientes").fetchone()[0]
    assert n == 12  # no duplicó al cliente


def test_correo_se_agrega_al_cliente_conocido_pero_no_se_reemplaza(cliente, cfg, enviados):
    h = entrar(cliente, "asesor1")
    post = lambda **k: cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(**k))
    assert post(cliente_id="C001", correo="nuevo@example.com").json()["correo_enviado"] is True
    assert post(cliente_id="C001", correo="otro@example.com").status_code == 201
    conn = conectar(cfg)
    assert conn.execute("SELECT correo FROM clientes WHERE cliente_id = 'C001'").fetchone()[0] == "nuevo@example.com"
    assert [d["correo"] for t, d in enviados if t == "respuesta"] == ["nuevo@example.com"] * 2
    assert post(cliente_id="C002", correo="nuevo@example.com").status_code == 409


def test_cliente_nuevo_con_el_correo_de_otro_no_se_registra_a_su_nombre(cliente, cfg):
    cliente.post("/api/solicitudes", json=solicitud(nombre="Ana", correo="dup@example.com"))
    h = entrar(cliente, "asesor1")
    r = cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(nombre="Taller Otro", tipo_cliente="Taller", correo="DUP@example.com"))
    assert r.status_code == 409 and "Ana (C101)" in r.json()["error"]["mensaje"]
    assert conectar(cfg).execute("SELECT COUNT(*) FROM solicitudes").fetchone()[0] == 1


def test_agregar_correo_queda_en_la_auditoria_sin_la_direccion(cliente, cfg):
    cliente.post("/api/solicitudes/equipo", headers=entrar(cliente, "asesor1"), json=_equipo(cliente_id="C001", correo="nuevo@example.com"))
    conn = conectar(cfg)
    assert conn.execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'agregar_correo_cliente' AND registro_id = 'C001'").fetchone()[0] == 1
    assert "nuevo@example.com" not in str(conn.execute("SELECT antes::text, despues::text FROM auditoria").fetchall())


def test_clientes_nuevos_a_la_vez_no_chocan(cliente):
    from concurrent.futures import ThreadPoolExecutor
    h = entrar(cliente, "asesor1")
    with ThreadPoolExecutor(6) as ex:
        r = list(ex.map(lambda i: cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(nombre=f"Cliente {i}")).status_code, range(6)))
    assert r == [201] * 6


def test_el_mismo_correo_a_la_vez_queda_en_un_solo_cliente(cliente, cfg):
    from concurrent.futures import ThreadPoolExecutor
    h = entrar(cliente, "asesor1")
    cuerpos = [_equipo(nombre=f"Cliente {i}", correo="mismo@example.com") for i in range(3)]
    cuerpos += [_equipo(cliente_id=c, correo="mismo@example.com") for c in ("C001", "C002", "C003")]
    with ThreadPoolExecutor(6) as ex:
        r = sorted(ex.map(lambda b: cliente.post("/api/solicitudes/equipo", headers=h, json=b).status_code, cuerpos))
    assert r == [201] + [409] * 5
    assert conectar(cfg).execute("SELECT COUNT(*) FROM clientes WHERE correo = 'mismo@example.com'").fetchone()[0] == 1


def test_campana_en_curso_sin_ventas_no_gasta_la_alerta(cliente, cfg, enviados):
    import dataclasses
    from datetime import date, timedelta
    from app.reglas import campanas
    h, hoy = entrar(cliente, "gerente1"), date.today()
    fechas = lambda a, b: {"fecha_inicio": str(hoy + timedelta(a)), "fecha_fin": str(hoy + timedelta(b))}
    activa = cliente.post("/api/campanas", headers=h, json=CAMPANA | fechas(-5, 5)).json()["id"]
    terminada = cliente.post("/api/campanas", headers=h, json=CAMPANA | fechas(-9, -3)).json()["id"]
    avisadas = campanas.revisar_alertas(conectar(cfg), dataclasses.replace(cfg, roas_umbral=1.0))
    assert activa not in avisadas and terminada in avisadas and "CMP-01" in avisadas


def test_sin_correo_en_bandeja_se_confirma_sin_envio_pendiente(cliente, enviados):
    h = entrar(cliente, "asesor1")
    s = cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(items=[{"sku": "EL-401", "cantidad": 1}])).json()
    assert s["estado"] == "en_bandeja"
    r = cliente.post(f"/api/solicitudes/{s['id']}/confirmar", headers=h, json={"borrador": "Confirmado el borne."})
    assert r.status_code == 200 and r.json()["correo_enviado"] is False
    assert [t for t, _ in enviados] == ["aviso_asesor"]
    assert cliente.get("/api/bandeja?estado=pendientes").json() == []


@pytest.mark.parametrize("cambio", [{"nombre": None}, {"tipo_cliente": None}, {"canal": "Fax"}, {"acepta_ley_1581": False},
                                    {"cliente_id": "C999"}, {"autoriza_seguimiento": True}])
def test_cotizacion_del_personal_invalida(cliente, cambio):
    h = entrar(cliente, "asesor1")
    assert cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(**cambio)).status_code == 422


def test_cotizacion_del_personal_exige_sesion_y_csrf(cliente):
    assert cliente.post("/api/solicitudes/equipo", json=_equipo()).status_code == 401
    entrar(cliente, "asesor1")
    assert cliente.post("/api/solicitudes/equipo", json=_equipo()).status_code == 403
    # La web sigue exigiendo correo y no acepta elegir un cliente
    assert cliente.post("/api/solicitudes", json=solicitud(correo=None)).status_code == 422
    assert cliente.post("/api/solicitudes", json=solicitud(cliente_id="C001")).status_code == 422


def test_cotizacion_del_personal_idempotente(cliente):
    h = entrar(cliente, "asesor1") | {"Idempotency-Key": "equipo-1"}
    a, b = (cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo()).json() for _ in range(2))
    assert a["id"] == b["id"]


# ---------- Clientes ----------

def test_clientes_se_buscan_sin_mostrar_el_correo(cliente):
    cliente.post("/api/solicitudes", json=solicitud(correo="privado@example.com"))
    for usuario in ("asesor1", "gerente1"):
        entrar(cliente, usuario)
        r = cliente.get("/api/clientes?q=Taller Prueba")
        assert r.json()[0]["tiene_correo"] == 1 and "privado@example.com" not in r.text
    assert len(cliente.get("/api/clientes").json()) == 13
    assert cliente.get("/api/clientes?q=%25").json() == []  # % es texto, no comodín


def test_gerencia_corrige_un_cliente(cliente, cfg):
    h = entrar(cliente, "gerente1")
    antes = cliente.get("/api/clientes?q=C007").json()[0]
    cuerpo = {"nombre": "Nombre Corregido", "segmento": "Taller", "ciudad": "Bello", "dias_credito": 30}
    assert cliente.put("/api/clientes/C007", headers=h, json=cuerpo).status_code == 200
    c = cliente.get("/api/clientes?q=C007").json()[0]
    assert (c["nombre"], c["segmento"], c["ciudad"], c["condicion_pago"], c["dias_credito"]) == ("Nombre Corregido", "Taller", "Bello", "Crédito", 30)
    assert cliente.put("/api/clientes/C007", headers=h, json={**cuerpo, "dias_credito": 0}).status_code == 200
    assert cliente.get("/api/clientes?q=C007").json()[0]["condicion_pago"] == "Contado"
    # La auditoría es permanente: el nombre no queda en ella
    textos = str(conectar(cfg).execute("SELECT antes::text, despues::text FROM auditoria WHERE accion = 'cambiar_cliente'").fetchall())
    assert "corregido" in textos and "Nombre Corregido" not in textos and antes["nombre"] not in textos
    assert cliente.put("/api/clientes/C999", headers=h, json=cuerpo).status_code == 404


CLIENTE = {"nombre": "Taller Recién Creado", "segmento": "Taller", "ciudad": "Bello", "dias_credito": 30, "correo": "Alta@Example.com",
           "acepta_ley_1581": True}


def test_gerencia_crea_un_cliente_sin_cotizar(cliente, cfg, enviados):
    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/clientes", headers=h, json=CLIENTE)
    assert r.status_code == 201 and r.json() == {"id": "C101"}
    c = cliente.get("/api/clientes?q=C101").json()[0]
    assert (c["nombre"], c["segmento"], c["ciudad"], c["condicion_pago"], c["dias_credito"], c["tiene_correo"]) == (
        "Taller Recién Creado", "Taller", "Bello", "Crédito", 30, 1)
    conn = conectar(cfg)
    f = conn.execute("SELECT correo, autoriza_datos, autoriza_datos_en FROM clientes WHERE cliente_id = 'C101'").fetchone()
    assert f["correo"] == "alta@example.com" and f["autoriza_datos"] and f["autoriza_datos_en"]
    assert conn.execute("SELECT COUNT(*) FROM solicitudes").fetchone()[0] == 0 and enviados == []
    # La auditoría es permanente: ni el nombre ni el correo quedan en ella
    e = [x for x in cliente.get("/api/auditoria").json() if x["accion"] == "crear_cliente"]
    assert [(x["registro_id"], x["usuario"]) for x in e] == [("C101", "gerente1")]
    textos = str(conn.execute("SELECT antes::text, despues::text FROM auditoria").fetchall())
    assert "Recién Creado" not in textos and "alta@example.com" not in textos.lower()
    # Un pedido con el mismo correo usa este cliente; el siguiente nuevo toma otro código
    cliente.post("/api/solicitudes", json=solicitud(correo="alta@example.com"))
    assert conectar(cfg).execute("SELECT cliente_id FROM solicitudes").fetchone()[0] == "C101"
    minimo = {"nombre": "Otra Persona", "segmento": "Particular", "dias_credito": 0, "acepta_ley_1581": True}
    assert cliente.post("/api/clientes", headers=h, json=minimo).json() == {"id": "C102"}
    assert cliente.get("/api/clientes?q=C102").json()[0]["condicion_pago"] == "Contado"


def test_crear_cliente_con_el_correo_de_otro_se_rechaza(cliente):
    h = entrar(cliente, "gerente1")
    cliente.post("/api/clientes", headers=h, json=CLIENTE)
    r = cliente.post("/api/clientes", headers=h, json=CLIENTE | {"nombre": "Otro Taller"})
    assert r.status_code == 409 and "C101" in r.json()["error"]["mensaje"]
    assert len(cliente.get("/api/clientes").json()) == 13


@pytest.mark.parametrize("cambio", [{"acepta_ley_1581": False}, {"correo": "sin-arroba"}, {"nombre": " "}, {"segmento": "Mayorista"},
                                    {"dias_credito": 121}, {"dias_credito": -1}])
def test_crear_cliente_valida_los_datos(cliente, cambio):
    assert cliente.post("/api/clientes", headers=entrar(cliente, "gerente1"), json=CLIENTE | cambio).status_code == 422
    assert len(cliente.get("/api/clientes").json()) == 12


def _correo(cfg, cid):
    return conectar(cfg).execute("SELECT correo FROM clientes WHERE cliente_id = ?", (cid,)).fetchone()[0]


def test_gerencia_corrige_y_quita_el_correo(cliente, cfg):
    h = entrar(cliente, "gerente1")
    cliente.post("/api/clientes", headers=h, json=CLIENTE)
    cuerpo = {k: CLIENTE[k] for k in ("nombre", "segmento", "ciudad", "dias_credito")}
    put = lambda **k: cliente.put("/api/clientes/C101", headers=h, json=cuerpo | k)
    assert put(ciudad="Itagüí").status_code == 200
    assert _correo(cfg, "C101") == "alta@example.com"  # sin el campo, el correo se conserva
    assert put(correo="ALTA@example.com").status_code == 200  # su propio correo no choca consigo mismo
    assert put(correo="Bueno@Example.com").status_code == 200
    assert _correo(cfg, "C101") == "bueno@example.com"
    assert put(correo="sin-arroba").status_code == 422 and put(correo="").status_code == 422
    assert put(correo=None).status_code == 200
    assert _correo(cfg, "C101") is None and cliente.get("/api/clientes?q=C101").json()[0]["tiene_correo"] == 0
    assert put(correo="otra@example.com").status_code == 200
    conn = conectar(cfg)
    e = conn.execute("SELECT antes->>'correo' AS a, despues->>'correo' AS d FROM auditoria WHERE accion = 'cambiar_cliente'"
                     " AND despues->>'correo' IS NOT NULL ORDER BY auditoria_id").fetchall()
    assert [(x["a"], x["d"]) for x in e] == [("registrado", "corregido"), ("registrado", "quitado"), (None, "agregado")]
    textos = str(conn.execute("SELECT antes::text, despues::text FROM auditoria").fetchall()).lower()
    assert "@example.com" not in textos  # queda qué pasó, no la dirección


def test_corregir_con_el_correo_de_otro_se_rechaza_sin_cambiar_nada(cliente, cfg):
    h = entrar(cliente, "gerente1")
    cliente.post("/api/clientes", headers=h, json=CLIENTE)
    antes = cliente.get("/api/clientes?q=C007").json()[0]
    r = cliente.put("/api/clientes/C007", headers=h,
                    json={"nombre": "Cambiado", "segmento": "Taller", "ciudad": None, "dias_credito": 0, "correo": "Alta@example.com"})
    assert r.status_code == 409 and "C101" in r.json()["error"]["mensaje"]
    assert cliente.get("/api/clientes?q=C007").json()[0] == antes and _correo(cfg, "C007") is None


def test_sin_correo_no_salen_recordatorios_ni_reintentos(cliente, cfg, enviados):
    from app.integraciones import seguimiento
    h = entrar(cliente, "gerente1")
    a = cliente.post("/api/solicitudes", json=solicitud(correo="uno@example.com")).json()["id"]
    b = cliente.post("/api/solicitudes", json=solicitud(correo="dos@example.com")).json()["id"]
    conn = conectar(cfg)
    conn.execute("UPDATE recordatorios SET programado_para = now() - interval '1 minute'")
    conn.execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ?", (b,))
    cuerpo = {"nombre": "Taller Prueba", "segmento": "Particular", "ciudad": None, "dias_credito": 0}
    for cid in ("C101", "C102"):
        assert cliente.put(f"/api/clientes/{cid}", headers=h, json=cuerpo | {"correo": None}).status_code == 200
    enviados.clear()
    assert seguimiento.ciclo(cfg) == {"recordatorios": 0, "reintentos": 0, "omitido": False} and enviados == []
    assert [s["id"] for s in cliente.get("/api/bandeja?estado=pendientes").json()] == [b]  # sigue a la vista del asesor
    # Al volver a tener correo (por gerencia o por un pedido), los recordatorios se cuentan desde ahora: no salen los dos juntos
    cliente.put("/api/clientes/C101", headers=h, json=cuerpo | {"correo": "bueno@example.com"})
    cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(cliente_id="C102", correo="nuevo@example.com"))
    conn.execute("UPDATE solicitudes SET envio_pendiente = false")
    enviados.clear()
    assert seguimiento.ciclo(cfg)["recordatorios"] == 0 and enviados == []
    conn.execute("UPDATE recordatorios SET programado_para = now() - interval '1 minute' WHERE numero = 1")
    seguimiento.ciclo(cfg)
    assert [(t, d["solicitud_id"], d["numero"], d["correo"]) for t, d in enviados] == [
        ("recordatorio", a, 1, "bueno@example.com"), ("recordatorio", b, 1, "nuevo@example.com")]


def test_quitar_o_corregir_el_correo_durante_un_ciclo_se_respeta(cliente, cfg, enviados, monkeypatch):
    """El ciclo lee la lista una vez y cada envío puede tardar: la dirección se comprueba justo antes de cada uno."""
    from app.integraciones import make, seguimiento
    conn = conectar(cfg)
    ids = [cliente.post("/api/solicitudes", json=solicitud(correo=f"c{i}@example.com")).json()["id"] for i in range(6)]
    conn.execute("UPDATE recordatorios SET programado_para = now() - interval '1 minute' WHERE numero = 1")
    conn.execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ANY(?)", (ids[3:],))
    salidas = []

    def enviar(cfg_, tipo, datos):
        salidas.append((tipo, datos["correo"]))
        if len(salidas) in (1, 3):  # mientras sale el primero de cada tanda, gerencia corrige uno y quita otro
            n = 101 if len(salidas) == 1 else 104
            conn.execute("UPDATE clientes SET correo = ? WHERE cliente_id = ?", (f"corregido{n}@example.com", f"C{n + 1}"))
            conn.execute("UPDATE clientes SET correo = NULL WHERE cliente_id = ?", (f"C{n + 2}",))
        return True
    monkeypatch.setattr(make, "enviar", enviar)
    seguimiento.ciclo(cfg)
    assert salidas == [("recordatorio", "c0@example.com"), ("recordatorio", "corregido101@example.com"),
                       ("respuesta", "c3@example.com"), ("respuesta", "corregido104@example.com")]
    # La que se quedó sin correo sigue pendiente para el asesor
    assert [r[0] for r in conn.execute("SELECT solicitud_id FROM solicitudes WHERE envio_pendiente").fetchall()] == [ids[5]]


def test_cambiar_el_correo_y_registrar_pedidos_a_la_vez_no_se_traba(cliente, cfg):
    from concurrent.futures import ThreadPoolExecutor
    h = entrar(cliente, "gerente1")
    cuerpo = {"nombre": "Cliente Uno", "segmento": "Particular", "ciudad": None, "dias_credito": 0}

    def uno(i):
        if i % 3 == 0:
            return cliente.put("/api/clientes/C001", headers=h, json=cuerpo | {"correo": "x@example.com" if i % 2 else None}).status_code
        if i % 3 == 1:
            return cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(cliente_id="C001", correo="x@example.com")).status_code
        return cliente.post("/api/solicitudes/equipo", headers=h, json=_equipo(nombre=f"Nuevo {i}", correo="x@example.com")).status_code
    with ThreadPoolExecutor(8) as ex:
        r = list(ex.map(uno, range(36)))
    assert set(r) <= {200, 201, 409}
    assert conectar(cfg).execute("SELECT COUNT(*) FROM clientes WHERE correo = 'x@example.com'").fetchone()[0] <= 1


# ---------- Campañas ----------

CAMPANA = {"nombre": "Campaña de prueba", "canal": "Instagram", "tipo": "Pauta", "fecha_inicio": "2026-12-01", "fecha_fin": "2026-12-31",
           "objetivo": "Probar", "inversion_cop": 200000}


def test_campana_nueva_recibe_codigo_y_atribuye_ventas(cliente):
    h = entrar(cliente, "gerente1")
    cid = cliente.post("/api/campanas", headers=h, json=CAMPANA).json()["id"]
    assert cid == "CMP-07"
    s = cliente.post("/api/solicitudes", json=solicitud(campana="WA-CMP07")).json()
    cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada"})
    k = next(i for i in cliente.get("/api/kpi").json()["indicadores"] if i["id"] == "KPI-08")["por_campana"]
    c = next(c for c in k if c["campana_id"] == cid)
    assert c["roas"] == 0.64 and c["costo_por_venta_cop"] == 200000


def test_solo_se_editan_las_campanas_propias(cliente):
    h = entrar(cliente, "gerente1")
    assert cliente.put("/api/campanas/CMP-06", headers=h, json=CAMPANA).status_code == 200
    c = {x["id"]: x for x in cliente.get("/api/campanas").json()}
    assert c["CMP-06"]["inversion_cop"] == 200000 and c["CMP-06"]["editable"] == 1 and c["CMP-01"]["editable"] == 0
    assert cliente.put("/api/campanas/CMP-01", headers=h, json=CAMPANA).status_code == 409  # línea base
    assert cliente.put("/api/campanas/CMP-99", headers=h, json=CAMPANA).status_code == 404
    for malo in ({"fecha_fin": "2026-11-01"}, {"inversion_cop": -1}, {"tipo": "Radio"}, {"alcance": 5}):
        assert cliente.post("/api/campanas", headers=h, json=CAMPANA | malo).status_code == 422


def test_la_base_protege_las_metricas_del_expediente(cfg, cliente):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conectar(cfg).execute("UPDATE campanas SET alcance = 1 WHERE campana_id = 'CMP-01'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conectar(cfg).execute("DELETE FROM conocimiento")


# ---------- Preguntas de la IA ----------

def test_pregunta_nueva_llega_a_la_ia_y_desactivada_no(cliente, monkeypatch):
    vistas = []
    monkeypatch.setattr(gemini, "sugerir", lambda cfg, texto: vistas.append(texto))
    h = entrar(cliente, "gerente1")
    p = {"pregunta": "¿Instalan los repuestos?", "respuesta": "No. Le recomendamos talleres aliados."}
    pid = cliente.post("/api/conocimiento", headers=h, json=p).json()["id"]
    pedir = lambda correo: cliente.post("/api/solicitudes", json=solicitud(correo=correo, items=[{"sku": "EL-401", "cantidad": 1}]))
    pedir("a@example.com")
    assert "talleres aliados" in vistas[-1]
    assert cliente.put(f"/api/conocimiento/{pid}", headers=h, json=p | {"activo": False}).status_code == 200
    pedir("b@example.com")
    assert "talleres aliados" not in vistas[-1]
    fila = lambda: next(x for x in cliente.get("/api/conocimiento").json() if x["id"] == pid)
    assert fila()["version"] == 1  # activar o desactivar no es una versión nueva del texto
    cliente.put(f"/api/conocimiento/{pid}", headers=h, json=p | {"respuesta": "No instalamos repuestos."})
    assert fila()["version"] == 2


def test_los_csv_propios_no_pierden_texto_por_comas_sin_comillas(cliente, cfg):
    import csv
    for nombre in ("conocimiento", "campanas_propias", "metas", "compatibilidades"):
        with open(cfg.data_dir / f"{nombre}.csv", encoding="utf-8-sig", newline="") as f:
            assert all(None not in r for r in csv.DictReader(f)), nombre
    entrar(cliente, "gerente1")
    assert any(p["respuesta"].endswith("Envigado y Sabaneta.") for p in cliente.get("/api/conocimiento").json())


def test_preguntas_sin_precios_y_con_cupo(cliente, monkeypatch):
    from app.api import negocio
    h = entrar(cliente, "gerente1")
    p = {"pregunta": "¿Cuánto vale el domicilio?", "respuesta": "Vale 8.000 pesos."}
    assert cliente.post("/api/conocimiento", headers=h, json=p).status_code == 422
    for x in cliente.get("/api/conocimiento").json():  # las actuales se pueden volver a guardar
        assert cliente.put(f"/api/conocimiento/{x['id']}", headers=h,
                           json={"pregunta": x["pregunta"], "respuesta": x["respuesta"]}).status_code == 200
    monkeypatch.setattr(negocio, "MAX_ACTIVAS", 3)
    nueva = {"pregunta": "¿Una más?", "respuesta": "Solo si hay cupo."}
    assert cliente.post("/api/conocimiento", headers=h, json=nueva).status_code == 409
    assert cliente.post("/api/conocimiento", headers=h, json=nueva | {"activo": False}).status_code == 201


# ---------- Permisos ----------

@pytest.mark.parametrize("metodo, ruta, cuerpo", [
    ("PUT", "/api/clientes/C001", {"nombre": "Xx", "segmento": "Taller", "dias_credito": 0}),
    ("POST", "/api/clientes", CLIENTE),
    ("GET", "/api/campanas", None), ("POST", "/api/campanas", CAMPANA), ("PUT", "/api/campanas/CMP-06", CAMPANA),
    ("GET", "/api/conocimiento", None), ("POST", "/api/conocimiento", {"pregunta": "¿Prueba?", "respuesta": "Prueba."}),
    ("PUT", "/api/conocimiento/1", {"pregunta": "¿Prueba?", "respuesta": "Prueba."}),
])
def test_solo_gerencia_administra(cliente, metodo, ruta, cuerpo):
    assert cliente.request(metodo, ruta, json=cuerpo).status_code == 401
    h = entrar(cliente, "asesor1")
    assert cliente.request(metodo, ruta, json=cuerpo, headers=h).status_code == 403


def test_clientes_exige_sesion(cliente):
    assert cliente.get("/api/clientes").status_code == 401


def test_cambios_aparecen_una_vez_en_la_auditoria(cliente):
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria").json()[0]["id"]
    cliente.put("/api/campanas/CMP-06", headers=h, json=CAMPANA)
    cliente.post("/api/conocimiento", headers=h, json={"pregunta": "¿Prueba?", "respuesta": "Prueba."})
    e = [x for x in cliente.get("/api/auditoria").json() if x["id"] > ultimo]
    assert [(x["accion"], x["usuario"]) for x in e] == [("crear_pregunta", "gerente1"), ("editar_campana", "gerente1")]
