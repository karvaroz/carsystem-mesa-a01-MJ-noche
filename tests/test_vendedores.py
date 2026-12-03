import json
import time
from concurrent.futures import ThreadPoolExecutor

from app.db.conexion import conectar
from tests.conftest import entrar
from tests.test_agente_api import H, api, cfg_agente, cotizacion, mensaje, salida  # noqa: F401 (fixtures)


def comprar(api, **kw) -> dict:
    """Cotización con la compra confirmada por WhatsApp. Le toca a Ana, la primera en turno."""
    cot = cotizacion(api, **kw)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    assert api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()["ok"] is True
    return cot


def en_bandeja(api, sid, estado="abiertas") -> dict:
    return next(s for s in api.get("/api/bandeja", params={"estado": estado}).json() if s["id"] == sid)


def test_gerencia_cambia_el_vendedor_de_una_compra_confirmada(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    ana, beto = api.get("/api/vendedores").json()
    assert en_bandeja(api, cot["id"])["vendedor_id"] == ana["id"]
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto["id"]})
    assert r.status_code == 200 and r.json() == {"id": cot["id"], "vendedor_id": beto["id"]}
    fila = en_bandeja(api, cot["id"])
    assert (fila["vendedor"], fila["vendedor_id"]) == ("Beto Vendedor", beto["id"])
    cambio, = api.get("/api/auditoria", params={"accion": "reasignar_vendedor"}).json()
    assert (cambio["tabla"], cambio["registro_id"], cambio["usuario"]) == ("solicitudes", str(cot["id"]), "gerente1")
    assert (json.loads(cambio["antes"]), json.loads(cambio["despues"])) == ({"vendedor_id": ana["id"]}, {"vendedor_id": beto["id"]})


def test_sin_compra_confirmada_no_se_cambia_el_vendedor(api):
    cot, h = cotizacion(api), entrar(api, "gerente1")
    mensaje(api, cot["codigo"])
    v = api.get("/api/vendedores").json()[0]["id"]
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": v})
    assert r.status_code == 409 and "todavía no confirma" in r.json()["error"]["mensaje"]
    assert en_bandeja(api, cot["id"])["vendedor_id"] is None


def test_una_solicitud_cerrada_no_cambia_de_vendedor(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto})
    assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]


def test_no_se_asigna_un_vendedor_inactivo(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    assert api.patch(f"/api/vendedores/{beto}", headers=h, json={"activo": False}).status_code == 200
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto})
    assert r.status_code == 409 and "inactivo" in r.json()["error"]["mensaje"]
    assert en_bandeja(api, cot["id"])["vendedor"] == "Ana Vendedora"


def cambiar_durante(cfg, api, h, sid, vendedor_id, *cambios):
    """Pide el cambio de vendedor mientras otra conexión tiene `cambios` sin confirmar; los confirma cuando PostgreSQL
    dice que la petición está esperando ese bloqueo (o si terminó sin esperar). Devuelve (esperó, respuesta)."""
    otra = conectar(cfg)
    try:
        otra.execute("BEGIN")
        for consulta, params in cambios:
            otra.execute(consulta, params)
        with ThreadPoolExecutor(1) as hilo:
            pedido = hilo.submit(api.patch, f"/api/solicitudes/{sid}/vendedor", headers=h, json={"vendedor_id": vendedor_id})
            try:
                espero, limite = False, time.monotonic() + 10
                while not (espero or pedido.done()) and time.monotonic() < limite:
                    espero = otra.execute("SELECT 1 FROM pg_locks WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
                                          " LIMIT 1").fetchone() is not None
                    time.sleep(0.01)
            finally:
                otra.execute("COMMIT")  # siempre: si no, el hilo no termina
            return espero, pedido.result(10)
    finally:
        otra.close()


def test_dos_cambios_a_la_vez_dejan_en_la_auditoria_el_vendedor_anterior_real(api, cfg_agente):
    cot, h = comprar(api), entrar(api, "gerente1")
    ana, beto = (v["id"] for v in api.get("/api/vendedores").json())
    # La otra persona pasa la compra de Ana a Beto; esta la devuelve a Ana. Lo anterior a este cambio es Beto.
    espero, r = cambiar_durante(
        cfg_agente, api, h, cot["id"], ana,
        ("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (cot["id"],)),
        ("UPDATE conversaciones_whatsapp SET vendedor_id = ? WHERE solicitud_id = ?", (beto, cot["id"])),
        ("UPDATE solicitudes SET actualizado_en = now() WHERE solicitud_id = ?", (cot["id"],)))
    assert espero and r.status_code == 200, r.text
    cambio, = api.get("/api/auditoria", params={"accion": "reasignar_vendedor"}).json()
    assert (json.loads(cambio["antes"]), json.loads(cambio["despues"])) == ({"vendedor_id": beto}, {"vendedor_id": ana})


def test_un_vendedor_que_se_desactiva_durante_el_cambio_no_se_asigna(api, cfg_agente):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    espero, r = cambiar_durante(cfg_agente, api, h, cot["id"], beto,
                                ("UPDATE vendedores SET activo = false WHERE vendedor_id = ?", (beto,)))
    assert r.status_code == 409 and "inactivo" in r.json()["error"]["mensaje"]
    assert espero and en_bandeja(api, cot["id"])["vendedor"] == "Ana Vendedora"


def test_una_solicitud_perdida_no_cambia_de_vendedor_ni_muestra_la_conversacion(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h,
                    json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201
    for r in (api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto}),
              api.get(f"/api/solicitudes/{cot['id']}/conversacion")):
        assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]


def test_solo_gerencia_administra_vendedores(api):
    cot = comprar(api)
    rutas = [("GET", "/api/vendedores", None), ("PATCH", "/api/vendedores/1", {"activo": False}),
             ("PATCH", f"/api/solicitudes/{cot['id']}/vendedor", {"vendedor_id": 1})]
    for metodo, ruta, cuerpo in rutas:
        assert api.request(metodo, ruta, json=cuerpo).status_code == 401, ruta
    h = entrar(api, "asesor1")
    for metodo, ruta, cuerpo in rutas:
        assert api.request(metodo, ruta, headers=h, json=cuerpo).status_code == 403, ruta


def test_la_bandeja_dice_si_hay_conversacion(api):
    con, sin = comprar(api), cotizacion(api, correo="otro@example.com")
    h = entrar(api, "gerente1")
    assert en_bandeja(api, con["id"])["tiene_conversacion"] == 1
    assert en_bandeja(api, sin["id"])["tiene_conversacion"] == 0
    api.post(f"/api/solicitudes/{con['id']}/cierre", headers=h, json={"resultado": "ganada"})
    assert en_bandeja(api, con["id"], "cerradas")["tiene_conversacion"] == 0


def test_gerencia_lee_la_conversacion_en_orden_y_sin_el_numero(api, cfg_agente):
    cot = cotizacion(api)
    mensaje(api, f"Hola {cot['codigo']} <script>alert(1)</script>")
    salida(api, cot["codigo"], "Te lo dejo en $1.234")  # monto inventado: el sistema lo corrige
    mensaje(api, "Gracias")
    entrar(api, "gerente1")
    r = api.get(f"/api/solicitudes/{cot['id']}/conversacion")
    assert r.status_code == 200 and "573001112233" not in r.text and "wa_id" not in r.text
    d = r.json()
    assert set(d) == {"resumen", "objeciones", "mensajes"}
    assert [(m["rol"], m["corregido"]) for m in d["mensajes"]] == [("cliente", 0), ("agente", 1), ("cliente", 0)]
    assert d["mensajes"][0]["texto"].endswith("<script>alert(1)</script>")  # texto tal cual; lo escapa la interfaz
    assert set(d["mensajes"][0]) == {"id", "rol", "texto", "corregido", "creado_en"}


def test_la_conversacion_trae_los_200_mensajes_mas_recientes(api, cfg_agente):
    cot = cotizacion(api)
    conn = conectar(cfg_agente)
    conn.executemany("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, texto, creado_en) VALUES (?, '573001112233', 'cliente', ?, ?)",
                     [(cot["id"], f"m{i}", "2026-12-03T15:00:00Z") for i in range(205)])  # todos en el mismo segundo
    conn.close()
    entrar(api, "gerente1")
    textos = [m["texto"] for m in api.get(f"/api/solicitudes/{cot['id']}/conversacion").json()["mensajes"]]
    assert textos == [f"m{i}" for i in range(5, 205)]


def test_la_conversacion_solo_se_ve_abierta_y_por_gerencia(api):
    cot, sin = comprar(api), cotizacion(api, correo="otro@example.com")
    ruta = f"/api/solicitudes/{cot['id']}/conversacion"
    assert api.get(ruta).status_code == 401
    entrar(api, "asesor1")
    assert api.get(ruta).status_code == 403
    h = entrar(api, "gerente1")
    assert api.get(f"/api/solicitudes/{sin['id']}/conversacion").json()["mensajes"] == []
    assert api.get("/api/solicitudes/999999/conversacion").status_code == 404
    api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"})
    r = api.get(ruta)
    assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]


def test_la_conversacion_trae_el_resumen_y_las_objeciones_de_la_ia(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    assert api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H,
                    json={"resumen_conversacion": "Quiere el filtro hoy.", "objeciones": "Le pareció caro."}).json()["ok"] is True
    entrar(api, "gerente1")
    d = api.get(f"/api/solicitudes/{cot['id']}/conversacion").json()
    assert (d["resumen"], d["objeciones"]) == ("Quiere el filtro hoy.", "Le pareció caro.")
