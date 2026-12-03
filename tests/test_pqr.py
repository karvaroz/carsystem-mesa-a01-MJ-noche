import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db.conexion import conectar
from tests.conftest import entrar, solicitud

ALTA = "INSERT INTO pqr (cliente_id, tipo, canal, descripcion, creado_por) VALUES ('C001', 'Queja', 'Teléfono', 'Llegó tarde', ?) RETURNING pqr_id"


def _usuario(conn, nombre="asesor1"):
    return conn.execute("SELECT usuario_id FROM usuarios WHERE usuario = ?", (nombre,)).fetchone()[0]


def test_la_base_exige_un_cierre_completo(cliente, cfg):
    conn = conectar(cfg)
    u = _usuario(conn)
    pid = conn.execute(ALTA, (u,)).fetchone()[0]
    for cambio in ("estado = 'Cerrada'", "estado = 'Cerrada', respuesta = 'Listo'", "cerrada_en = now()"):
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(f"UPDATE pqr SET {cambio} WHERE pqr_id = ?", (pid,))
    conn.execute("UPDATE pqr SET estado = 'Cerrada', respuesta = 'Listo', cerrada_en = now(), cerrada_por = ? WHERE pqr_id = ?", (u, pid))


def test_la_api_no_borra_pqr_ni_toca_el_historico(cliente, cfg):
    conn = conectar(cfg)
    conn.execute(ALTA, (_usuario(conn),))
    for consulta in ("DELETE FROM pqr", "UPDATE hist_pqr SET estado = 'Cerrada'", "DELETE FROM hist_pqr",
                     "INSERT INTO hist_pqr SELECT * FROM hist_pqr LIMIT 1"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(consulta)


# ---------- API ----------

NUEVO = {"cliente_id": None, "nombre": "Persona Nueva", "tipo_cliente": "Particular"}


def _alta(**cambios):
    return {"cliente_id": "C001", "tipo": "Reclamo", "canal": "Teléfono", "descripcion": "Faltó una unidad en la entrega",
            "acepta_ley_1581": True, **cambios}


def _cambio(**cambios):
    return {"tipo": "Reclamo", "sku": None, "descripcion": "Faltó una unidad en la entrega", "responsable": None, **cambios}


def _lista(c, **params):
    r = c.get("/api/pqr", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _fila(c, codigo):
    return next(f for f in _lista(c) if f["codigo"] == codigo)


def _crear(c, h, **cambios):
    r = c.post("/api/pqr", headers=h, json=_alta(**cambios))
    assert r.status_code == 201, r.text
    return r.json()


def _error(r, estado):
    assert r.status_code == estado, r.text
    return r.json()["error"]["mensaje"]


def _hoy():
    return datetime.now(ZoneInfo("America/Bogota")).date()


def _dias(fecha):
    return (_hoy() - date.fromisoformat(fecha)).days


def _clientes(cfg):
    return conectar(cfg).execute("SELECT COUNT(*) FROM clientes").fetchone()[0]


def test_asesor_registra_actualiza_y_cierra(cliente):
    h = entrar(cliente, "asesor1")
    p = _crear(cliente, h)
    assert p["codigo"] == "PQR-1001" and set(p) == {"id", "codigo"}
    ruta = f"/api/pqr/{p['id']}"
    cambio = _cambio(tipo="Garantía", sku="FR-101", descripcion="La unidad llegó rota", responsable="E06")
    r = cliente.patch(ruta, headers=h, json=cambio)
    assert r.status_code == 200 and r.json() == p
    f = _fila(cliente, p["codigo"])
    assert (f["tipo"], f["sku"], f["descripcion"], f["responsable_id"], f["responsable"]) == (
        "Garantía", "FR-101", "La unidad llegó rota", "E06", "Óscar Betancur")
    assert f["producto"] and (f["canal"], f["cliente_id"], f["historica"], f["dias_abierta"]) == ("Teléfono", "C001", 0, 0)
    assert cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": ""}).status_code == 422
    assert _fila(cliente, p["codigo"])["estado"] == "Abierta"
    r = cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": "Se entregó otra unidad"})
    assert r.status_code == 200 and r.json() == p
    for r in (cliente.patch(ruta, headers=h, json=_cambio(descripcion="Otra cosa")),
              cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": "Otra respuesta"})):
        assert _error(r, 409) == "Esta PQR ya está cerrada."
    f = _fila(cliente, p["codigo"])
    assert (f["estado"], f["cerrada_por"], f["dias_abierta"]) == ("Cerrada", "asesor1", None)
    assert (f["respuesta"], f["descripcion"]) == ("Se entregó otra unidad", "La unidad llegó rota") and f["cerrada_en"].endswith("Z")


def test_solo_gerencia_reabre(cliente):
    h = entrar(cliente, "asesor1")
    p = _crear(cliente, h)
    ruta = f"/api/pqr/{p['id']}"
    cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": "Se entregó otra unidad"})
    assert cliente.post(f"{ruta}/reabrir", headers=h).status_code == 403
    assert _fila(cliente, p["codigo"])["estado"] == "Cerrada"
    h = entrar(cliente, "gerente1")
    r = cliente.post(f"{ruta}/reabrir", headers=h)
    assert r.status_code == 200 and r.json() == p
    f = _fila(cliente, p["codigo"])
    assert (f["estado"], f["respuesta"], f["cerrada_en"], f["cerrada_por"], f["dias_abierta"]) == (
        "Abierta", "Se entregó otra unidad", None, None, 0)
    assert _error(cliente.post(f"{ruta}/reabrir", headers=h), 409) == "Esta PQR ya está abierta."


def test_una_historica_abierta_se_continua_una_vez(cliente, cfg):
    historico = lambda: conectar(cfg).execute("SELECT * FROM hist_pqr ORDER BY pqr_id").fetchall()
    antes, h = historico(), entrar(cliente, "asesor1")
    p = _crear(cliente, h, cliente_id="C007", hist_pqr_id="PQR-07")
    nueva = _fila(cliente, p["codigo"])
    assert (nueva["continua_a"], nueva["continua_en"], nueva["fecha"]) == ("PQR-07", None, "2026-09-24")
    assert nueva["dias_abierta"] == _dias("2026-09-24")
    vieja = _fila(cliente, "PQR-07")
    assert (vieja["continua_en"], vieja["dias_abierta"], vieja["estado"], vieja["id"]) == (p["codigo"], None, "Abierta", None)
    assert "PQR-07" in [f["codigo"] for f in _lista(cliente, estado="cerradas")]
    assert [f["codigo"] for f in _lista(cliente, estado="abiertas")] == ["PQR-08", p["codigo"]]
    r = cliente.post("/api/pqr", headers=h, json=_alta(cliente_id="C007", hist_pqr_id="PQR-07"))
    assert _error(r, 409) == f"Esa PQR ya se continuó en {p['codigo']}."
    assert len(antes) == 10 and historico() == antes


def test_dos_continuaciones_a_la_vez_crean_una(cliente, cfg):
    def continuar(usuario):
        c = TestClient(cliente.app)  # sesión propia
        h = entrar(c, usuario)
        return lambda: c.post("/api/pqr", headers=h, json=_alta(cliente_id="C008", hist_pqr_id="PQR-08"))

    pedidos = [continuar("asesor1"), continuar("gerente1")]
    with ThreadPoolExecutor(2) as hilos:
        respuestas = [f.result(30) for f in [hilos.submit(p) for p in pedidos]]
    assert sorted(r.status_code for r in respuestas) == [201, 409]
    creada, = (r.json()["codigo"] for r in respuestas if r.status_code == 201)
    rechazada, = (r for r in respuestas if r.status_code == 409)
    assert _error(rechazada, 409) == f"Esa PQR ya se continuó en {creada}."
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pqr").fetchone()[0] == 1


def pedir_durante(cfg, pedido, *cambios):
    """Hace el pedido mientras otra conexión tiene `cambios` sin confirmar; los confirma cuando PostgreSQL dice que la
    petición está esperando ese bloqueo (o si terminó sin esperar). Devuelve (esperó, respuesta)."""
    otra = conectar(cfg)
    try:
        otra.execute("BEGIN")
        for consulta, params in cambios:
            otra.execute(consulta, params)
        with ThreadPoolExecutor(1) as hilo:
            futuro = hilo.submit(pedido)
            try:
                espero, limite = False, time.monotonic() + 10
                while not (espero or futuro.done()) and time.monotonic() < limite:
                    espero = otra.execute("SELECT 1 FROM pg_locks WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
                                          " LIMIT 1").fetchone() is not None
                    time.sleep(0.01)
            finally:
                otra.execute("COMMIT")  # siempre: si no, el hilo no termina
            return espero, futuro.result(10)
    finally:
        otra.close()


def test_la_base_decide_si_otra_continuacion_llega_primero(cliente, cfg):
    """La otra persona ya insertó, sin confirmar: la comprobación previa no la ve y decide la restricción única."""
    h, u = entrar(cliente, "asesor1"), _usuario(conectar(cfg), "gerente1")
    espero, r = pedir_durante(
        cfg, lambda: cliente.post("/api/pqr", headers=h, json=_alta(cliente_id="C008", hist_pqr_id="PQR-08")),
        ("INSERT INTO pqr (cliente_id, hist_pqr_id, tipo, canal, descripcion, creado_por)"
         " VALUES ('C008', 'PQR-08', 'Petición', 'Instagram', 'La otra persona', ?)", (u,)))
    assert espero and _error(r, 409) == "Esa PQR ya se continuó en PQR-1001."
    assert [f["descripcion"] for f in _lista(cliente) if not f["historica"]] == ["La otra persona"]
    assert conectar(cfg).execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'crear_pqr'").fetchone()[0] == 0


def test_no_se_continua_una_cerrada_ni_de_otro_cliente(cliente, cfg):
    h = entrar(cliente, "asesor1")
    for cid, hist, estado, mensaje in (("C011", "PQR-01", 409, "Esa PQR histórica ya está cerrada."),
                                       ("C001", "PQR-07", 422, "La PQR histórica es de otro cliente."),
                                       ("C001", "PQR-99", 422, "Esa PQR histórica no existe.")):
        assert _error(cliente.post("/api/pqr", headers=h, json=_alta(cliente_id=cid, hist_pqr_id=hist)), estado) == mensaje
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pqr").fetchone()[0] == 0


def test_pqr_de_una_persona_nueva(cliente, cfg):
    h, antes = entrar(cliente, "asesor1"), _clientes(cfg)
    alta = _alta(**NUEVO, correo="Nueva@Example.com")
    for cambio in ({"acepta_ley_1581": False}, {"acepta_ley_1581": None}, {"sku": "ZZ-999"}, {"nombre": None}, {"tipo_cliente": None}):
        assert cliente.post("/api/pqr", headers=h, json=alta | cambio).status_code == 422, cambio
    sin_campo = {k: v for k, v in alta.items() if k != "acepta_ley_1581"}
    r = cliente.post("/api/pqr", headers=h, json=sin_campo)
    assert r.status_code == 422 and "Ley 1581" in r.text
    assert _clientes(cfg) == antes
    p = _crear(cliente, h, **NUEVO, correo="Nueva@Example.com")
    f = _fila(cliente, p["codigo"])
    assert (f["cliente_id"], f["cliente"]) == ("C101", "Persona Nueva") and _clientes(cfg) == antes + 1
    c = conectar(cfg).execute("SELECT segmento, correo, autoriza_datos FROM clientes WHERE cliente_id = 'C101'").fetchone()
    assert dict(c) == {"segmento": "Particular", "correo": "nueva@example.com", "autoriza_datos": 1}
    assert "C101" in _error(cliente.post("/api/pqr", headers=h, json=alta), 409)  # el correo ya es de otra persona
    # Un cliente conocido también autoriza; su nombre, tipo y correo no cambian aunque se envíen.
    ficha = lambda: dict(conectar(cfg).execute("SELECT nombre, segmento, correo, autoriza_datos, autoriza_datos_en FROM clientes"
                                               " WHERE cliente_id = 'C101'").fetchone())
    conectar(cfg).execute("UPDATE clientes SET autoriza_datos = false, autoriza_datos_en = '2026-01-01T00:00:00Z' WHERE cliente_id = 'C101'")
    sin_renovar, conocido = ficha(), _alta(cliente_id="C101", nombre="Otro Nombre", tipo_cliente="Taller", correo="no es un correo")
    r = cliente.post("/api/pqr", headers=h, json=conocido | {"acepta_ley_1581": False})
    assert r.status_code == 422 and "Ley 1581" in r.text
    assert cliente.post("/api/pqr", headers=h, json=conocido | {"sku": "ZZ-999"}).status_code == 422
    assert ficha() == sin_renovar and conectar(cfg).execute("SELECT COUNT(*) FROM pqr").fetchone()[0] == 1
    assert cliente.post("/api/pqr", headers=h, json=conocido).status_code == 201
    renovada = ficha()
    assert renovada.pop("autoriza_datos_en") > "2026-01-01T00:00:00Z" and renovada.pop("autoriza_datos") == 1
    assert renovada == {"nombre": "Persona Nueva", "segmento": "Particular", "correo": "nueva@example.com"}


def test_la_venta_debe_ser_del_mismo_cliente(cliente, cfg):
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    h = entrar(cliente, "asesor1")
    cid = conectar(cfg).execute("SELECT cliente_id FROM solicitudes WHERE solicitud_id = ?", (s["id"],)).fetchone()[0]
    ventas = lambda c: cliente.get("/api/pqr/opciones", params={"cliente_id": c}).json()["ventas"]
    sin_ganar = cliente.post("/api/pqr", headers=h, json=_alta(cliente_id=cid, solicitud_id=s["id"]))
    assert ventas(cid) == [] and _error(sin_ganar, 422) == "Esa venta no es de este cliente."
    assert cliente.post(f"/api/solicitudes/{s['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
    assert ventas(cid) == [{"id": s["id"], "codigo": s["codigo"], "fecha": _hoy().isoformat(), "productos": "FR-101 × 1"}]
    assert ventas("C001") == []
    # Cerrada a las 11:30 p. m. en Bogotá, ya el día siguiente en UTC: la fecha es la de Bogotá.
    noche = datetime(2026, 11, 20, 23, 30, tzinfo=ZoneInfo("America/Bogota"))
    conectar(cfg, cfg.database_url_admin).execute("UPDATE cierres SET creado_en = ? WHERE solicitud_id = ?", (noche, s["id"]))
    assert [v["fecha"] for v in ventas(cid)] == ["2026-11-20"]
    opciones = cliente.get("/api/pqr/opciones").json()
    assert opciones["ventas"] == [] and {"id": "E06", "nombre": "Óscar Betancur"} in opciones["responsables"]
    r = cliente.post("/api/pqr", headers=h, json=_alta(solicitud_id=s["id"]))
    assert _error(r, 422) == "Esa venta no es de este cliente."
    p = _crear(cliente, h, cliente_id=cid, solicitud_id=s["id"])
    f = _fila(cliente, p["codigo"])
    assert (f["solicitud_id"], f["venta"]) == (s["id"], s["codigo"])


def test_la_lista_junta_nuevas_e_historicas_en_orden(cliente):
    h = entrar(cliente, "asesor1")
    filas = _lista(cliente)
    assert len(filas) == 10 and all(f["historica"] == 1 and f["id"] is None for f in filas)
    assert [(f["codigo"], f["dias_abierta"]) for f in filas[:2]] == [("PQR-08", _dias("2026-09-03")), ("PQR-07", _dias("2026-09-24"))]
    # Las cerradas, por fecha de cierre (fecha + dias_resolucion), de la más reciente a la más antigua.
    assert [f["codigo"] for f in filas[2:]] == ["PQR-09", "PQR-06", "PQR-05", "PQR-04", "PQR-10", "PQR-02", "PQR-03", "PQR-01"]
    assert all(f["dias_abierta"] is None for f in filas[2:])
    assert all(f["venta"] is f["cerrada_en"] is f["cerrada_por"] is None for f in filas)
    p = _crear(cliente, h)
    assert [f["codigo"] for f in _lista(cliente)][:4] == ["PQR-08", "PQR-07", p["codigo"], "PQR-09"]
    assert set(_lista(cliente)[2]) == set(filas[0]) == {
        "id", "codigo", "historica", "estado", "tipo", "canal", "cliente_id", "cliente", "solicitud_id", "venta", "sku", "producto",
        "descripcion", "respuesta", "responsable_id", "responsable", "responsable_activo", "fecha", "dias_abierta", "continua_en",
        "continua_a", "cerrada_en", "cerrada_por"}
    cliente.post(f"/api/pqr/{p['id']}/cerrar", headers=h, json={"respuesta": "Se entregó otra unidad"})
    assert [f["codigo"] for f in _lista(cliente)][:4] == ["PQR-08", "PQR-07", p["codigo"], "PQR-09"]  # ahora, la primera cerrada


def test_filtros_y_busqueda(cliente):
    h = entrar(cliente, "asesor1")
    p = _crear(cliente, h, sku="FR-101", descripcion="Pastillas con ruido metálico")
    codigos = lambda **params: {f["codigo"] for f in _lista(cliente, **params)}
    assert codigos(tipo="Garantía") == {"PQR-01", "PQR-07"}
    assert codigos(estado="abiertas") == {"PQR-07", "PQR-08", p["codigo"]}
    assert codigos(estado="cerradas", tipo="Garantía") == {"PQR-01"}
    f = _fila(cliente, p["codigo"])
    assert codigos(q=f["cliente"].upper()) == codigos(q="C001") == {"PQR-04", p["codigo"]}
    assert codigos(q=p["codigo"].lower()) == {p["codigo"]}
    assert codigos(q="fr-101") == {"PQR-10", p["codigo"]} and codigos(q=f["producto"]) >= {"PQR-10", p["codigo"]}
    assert codigos(q="RUIDO MET") == {p["codigo"]}
    assert codigos(q="%") == codigos(q="_") == codigos(q="\\") == set()
    for malo in ({"estado": "otra"}, {"tipo": "Otro"}, {"q": "x" * 81}):
        assert cliente.get("/api/pqr", params=malo).status_code == 422, malo


def test_el_dia_se_cuenta_en_bogota(cliente, cfg):
    h = entrar(cliente, "asesor1")
    p, hoy = _crear(cliente, h), _hoy()
    noche = datetime(hoy.year, hoy.month, hoy.day, 23, 30, tzinfo=ZoneInfo("America/Bogota"))
    assert noche.astimezone(ZoneInfo("UTC")).date() == hoy + timedelta(days=1)
    conectar(cfg, cfg.database_url_admin).execute("UPDATE pqr SET creado_en = ? WHERE pqr_id = ?", (noche, p["id"]))
    f = _fila(cliente, p["codigo"])
    assert (f["fecha"], f["dias_abierta"]) == (hoy.isoformat(), 0)


def test_editar_mientras_otro_cierra(cliente, cfg):
    h = entrar(cliente, "asesor1")
    p, u = _crear(cliente, h), _usuario(conectar(cfg), "gerente1")
    espero, r = pedir_durante(
        cfg, lambda: cliente.patch(f"/api/pqr/{p['id']}", headers=h, json=_cambio(descripcion="Texto que llega tarde")),
        ("UPDATE pqr SET estado = 'Cerrada', respuesta = 'Listo', cerrada_en = now(), cerrada_por = ? WHERE pqr_id = ?", (u, p["id"])))
    assert espero and _error(r, 409) == "Esta PQR ya está cerrada."
    f = _fila(cliente, p["codigo"])
    assert (f["estado"], f["descripcion"], f["cerrada_por"]) == ("Cerrada", "Faltó una unidad en la entrega", "gerente1")


def test_la_auditoria_no_guarda_textos_ni_nombres(cliente, cfg):
    h = entrar(cliente, "gerente1")
    p = _crear(cliente, h, **NUEVO | {"nombre": "Zutanonombre"}, correo="zutanocorreo@example.com", descripcion="Zutanodescripcion")
    ruta = f"/api/pqr/{p['id']}"
    cambio = _cambio(tipo="Queja", descripcion="Zutanocorregida", responsable="E06")
    for _ in range(2):  # la segunda vez no cambia nada: no deja evento
        assert cliente.patch(ruta, headers=h, json=cambio).status_code == 200
    assert cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": "Zutanorespuesta"}).status_code == 200
    assert cliente.post(f"{ruta}/reabrir", headers=h).status_code == 200
    todo = conectar(cfg).execute("SELECT accion, tabla, registro_id, usuario_id, antes, despues FROM auditoria ORDER BY auditoria_id").fetchall()
    texto = json.dumps([dict(f) for f in todo], ensure_ascii=False).lower()
    assert "zutano" not in texto and "betancur" not in texto
    eventos = [(f["accion"], f["registro_id"], json.loads(f["antes"] or "null"), json.loads(f["despues"])) for f in todo if f["tabla"] == "pqr"]
    assert eventos == [
        ("crear_pqr", p["codigo"], None, {"tipo": "Reclamo", "estado": "Abierta", "responsable": None}),
        ("editar_pqr", p["codigo"], {"tipo": "Reclamo", "responsable": None},
         {"tipo": "Queja", "responsable": "E06", "descripcion": "corregida"}),
        ("cerrar_pqr", p["codigo"], {"estado": "Abierta"}, {"estado": "Cerrada"}),
        ("reabrir_pqr", p["codigo"], {"estado": "Cerrada"}, {"estado": "Abierta"})]
    assert [f["registro_id"] for f in todo if f["accion"] == "crear_cliente"] == ["C101"]
    continua = _crear(cliente, h, cliente_id="C007", hist_pqr_id="PQR-07", responsable="E06")
    evento, = cliente.get("/api/auditoria", params={"accion": "crear_pqr", "limite": 1}).json()
    assert evento["registro_id"] == continua["codigo"] and evento["usuario"] == "gerente1"
    assert json.loads(evento["despues"]) == {"tipo": "Reclamo", "estado": "Abierta", "responsable": "E06", "continua_a": "PQR-07"}


def test_los_datos_que_no_existen_se_explican(cliente, cfg):
    h = entrar(cliente, "asesor1")
    for cambio, mensaje in (({"cliente_id": "C999"}, "Ese cliente no existe. Búsquelo de nuevo."), ({"sku": "ZZ-999"}, "Referencia ZZ-999 no existe."),
                            ({"responsable": "E99"}, "Ese responsable no existe."), ({"solicitud_id": 999}, "Esa venta no es de este cliente.")):
        assert _error(cliente.post("/api/pqr", headers=h, json=_alta(**cambio)), 422) == mensaje
    r = cliente.post("/api/pqr", headers=h, json=_alta(cliente_id=None))
    assert r.status_code == 422 and "Elija un cliente o escriba el nombre y el tipo del cliente nuevo." in r.text
    for malo in ({"descripcion": "abc"}, {"descripcion": "x" * 1001}, {"canal": "Fax"}, {"tipo": "Otro"}, {"estado": "Cerrada"}):
        assert cliente.post("/api/pqr", headers=h, json=_alta(**malo)).status_code == 422, malo
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pqr").fetchone()[0] == 0
    ruta = f"/api/pqr/{_crear(cliente, h)['id']}"
    assert _error(cliente.patch(ruta, headers=h, json=_cambio(sku="ZZ-999")), 422) == "Referencia ZZ-999 no existe."
    assert _error(cliente.patch(ruta, headers=h, json=_cambio(responsable="E99")), 422) == "Ese responsable no existe."
    for campo in _cambio():  # los cuatro son obligatorios, aunque valgan null
        assert cliente.patch(ruta, headers=h, json={k: v for k, v in _cambio().items() if k != campo}).status_code == 422, campo
    assert cliente.patch(ruta, headers=h, json=_cambio(cliente_id="C002")).status_code == 422
    h = entrar(cliente, "gerente1")
    for r in (cliente.patch("/api/pqr/999", headers=h, json=_cambio()), cliente.post("/api/pqr/999/reabrir", headers=h),
              cliente.post("/api/pqr/999/cerrar", headers=h, json={"respuesta": "Se entregó"})):
        assert _error(r, 404) == "PQR no encontrada."


def test_un_responsable_inactivo(cliente, cfg):
    h, inactiva = entrar(cliente, "asesor1"), "Esa persona está inactiva: elija otro responsable."
    p, sin = _crear(cliente, h, responsable="E06"), _crear(cliente, h)
    ruta, activo = f"/api/pqr/{p['id']}", lambda codigo: _fila(cliente, codigo)["responsable_activo"]
    assert (activo(p["codigo"]), activo(sin["codigo"])) == (1, None)
    conectar(cfg, cfg.database_url_admin).execute("UPDATE empleados SET activo = false WHERE empleado_id = 'E06'")
    f = _fila(cliente, p["codigo"])
    assert (f["responsable_id"], f["responsable"], f["responsable_activo"]) == ("E06", "Óscar Betancur", 0)
    ofrecidos = {r["id"] for r in cliente.get("/api/pqr/opciones").json()["responsables"]}
    assert len(ofrecidos) == 8 and "E06" not in ofrecidos
    assert _error(cliente.post("/api/pqr", headers=h, json=_alta(responsable="E06")), 422) == inactiva
    assert _error(cliente.patch(f"/api/pqr/{sin['id']}", headers=h, json=_cambio(responsable="E06")), 422) == inactiva
    # Corregir otra cosa conservando a quien ya estaba sí se puede; quitarlo y volver a ponerlo, no.
    assert cliente.patch(ruta, headers=h, json=_cambio(descripcion="Faltaron dos unidades", responsable="E06")).status_code == 200
    f = _fila(cliente, p["codigo"])
    assert (f["descripcion"], f["responsable_id"]) == ("Faltaron dos unidades", "E06")
    assert cliente.patch(ruta, headers=h, json=_cambio(responsable="E02")).status_code == 200 and activo(p["codigo"]) == 1
    assert _error(cliente.patch(ruta, headers=h, json=_cambio(responsable="E06")), 422) == inactiva
    assert _fila(cliente, p["codigo"])["responsable_id"] == "E02"


def test_sin_sesion_y_sin_token(cliente, cfg):
    rutas = [("GET", "/api/pqr", None), ("GET", "/api/pqr/opciones", None), ("POST", "/api/pqr", _alta()),
             ("PATCH", "/api/pqr/1", _cambio()), ("POST", "/api/pqr/1/cerrar", {"respuesta": "Se entregó"}), ("POST", "/api/pqr/1/reabrir", None)]
    for metodo, ruta, cuerpo in rutas:
        assert cliente.request(metodo, ruta, json=cuerpo).status_code == 401, ruta
    entrar(cliente, "gerente1")
    for metodo, ruta, cuerpo in rutas[2:]:
        assert cliente.request(metodo, ruta, json=cuerpo).status_code == 403, ruta
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pqr").fetchone()[0] == 0
