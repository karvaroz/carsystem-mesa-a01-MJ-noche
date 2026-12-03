"""Hallazgos del recorrido de gerencia (2026-12-02): reglas, auditoría, existencias, resultados, historial y contraseñas."""
import dataclasses
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest

from app.db.conexion import ahora, auditar, conectar, transaccion
from app.integraciones import make, seguimiento
from app.reglas import rfm
from tests.conftest import CONTRASENA, entrar, solicitud

SPARK = {"marca": "Chevrolet", "linea": "Spark", "anio": 2015}  # MO-201: compatibilidad por confirmar → bandeja


def en_bandeja(cliente, **cambios):
    datos = {"items": [{"sku": "MO-201", "cantidad": 1}], "vehiculo": SPARK, **cambios}
    r = cliente.post("/api/solicitudes", json=solicitud(**datos)).json()
    assert r["estado"] == "en_bandeja"
    return r["id"]


# --- Reglas de descuento ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("cuerpo, texto", [
    ({"tipo": "oferta", "sku": "ZZ-999", "porcentaje": 1, "vigente_hasta": "2099-01-01"}, "no existe"),
    ({"tipo": "oferta", "sku": "SU-302", "porcentaje": 1}, "hasta qué día"),
    ({"tipo": "segmento", "porcentaje": 1}, "segmento"),
])
def test_regla_invalida_explica_el_error_al_crear_y_al_editar(cliente, cuerpo, texto):
    h = entrar(cliente, "gerente1")
    editable = next(r["id"] for r in cliente.get("/api/reglas-precio", headers=h).json() if r["tipo"] == "segmento")
    for r in (cliente.post("/api/reglas-precio", headers=h, json=cuerpo), cliente.put(f"/api/reglas-precio/{editable}", headers=h, json=cuerpo)):
        assert r.status_code == 422 and texto in r.json()["error"]["mensaje"]


def test_oferta_antigua_sin_fecha_final_se_puede_desactivar(cliente, cfg):
    conectar(cfg).execute("INSERT INTO reglas_precio (tipo, porcentaje) VALUES ('oferta', 1)")
    h = entrar(cliente, "gerente1")
    g = [r for r in cliente.get("/api/reglas-precio", headers=h).json() if r["tipo"] == "oferta"][0]
    cuerpo = {k: g[k] for k in ("tipo", "segmento", "sku", "porcentaje", "vigente_desde", "vigente_hasta")}
    assert cliente.put(f"/api/reglas-precio/{g['id']}", headers=h, json=cuerpo | {"activo": False}).status_code == 200
    assert cliente.put(f"/api/reglas-precio/{g['id']}", headers=h, json=cuerpo | {"activo": True}).status_code == 422


def test_margen_minimo_visible_solo_para_gerencia(cliente):
    assert cliente.get("/api/margen-minimo", headers=entrar(cliente, "gerente1")).json() == {"porcentaje": 36.99, "del_precio_pct": 27.0}
    assert cliente.get("/api/margen-minimo", headers=entrar(cliente, "asesor1")).status_code == 403


# --- Auditoría -------------------------------------------------------------------------------------------------

def test_auditoria_muestra_una_entrada_por_accion(cliente):
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria", headers=h).json()[0]["id"]
    cliente.put("/api/productos/SU-302/precio", headers=h, json={"precio_cop": 99000})
    sid = en_bandeja(cliente)
    cliente.patch(f"/api/solicitudes/{sid}/borrador", headers=h, json={"borrador": "Sí le sirve."})
    cliente.post(f"/api/solicitudes/{sid}/confirmar", headers=h, json={})
    cliente.post(f"/api/solicitudes/{sid}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"})
    entrar(cliente, "gerente1")
    nuevos = [e for e in cliente.get("/api/auditoria", headers=h).json() if e["id"] > ultimo]
    assert [(e["accion"], e["tabla"]) for e in reversed(nuevos)] == [
        ("cambiar_precio", "productos"), ("INSERT", "solicitudes"), ("editar_borrador", "solicitudes"),
        ("confirmar_precio", "solicitudes"), ("cierre_perdida", "solicitudes"), ("login", "sesiones")]
    completos = [e for e in cliente.get("/api/auditoria?detalle=true&limite=200", headers=h).json() if e["id"] > ultimo]
    assert len(completos) > len(nuevos) and {e["id"] for e in nuevos} <= {e["id"] for e in completos}


def test_auditoria_no_esconde_un_cambio_hecho_fuera_de_la_aplicacion(cliente, cfg):
    conectar(cfg).execute("UPDATE productos SET precio_cop = 97000 WHERE sku = 'SU-302'")
    e = cliente.get("/api/auditoria", headers=entrar(cliente, "gerente1")).json()[1]
    assert (e["accion"], e["tabla"], e["registro_id"], e["usuario"]) == ("UPDATE", "productos", "SU-302", None)


def test_auditoria_filtra_en_la_base_por_accion_usuario_y_dia(cliente):
    h = entrar(cliente, "gerente1")
    cliente.put("/api/productos/SU-302/precio", headers=h, json={"precio_cop": 99000})
    ver = lambda q: cliente.get(f"/api/auditoria?{q}", headers=h)
    assert {e["accion"] for e in ver("accion=cambiar_precio").json()} == {"cambiar_precio"}
    assert {e["usuario"] for e in ver("usuario=gerente1").json()} == {"gerente1"}
    assert {e["usuario"] for e in ver("usuario=sistema").json()} == {None}
    assert ver("dia_desde=2099-01-01").json() == [] and ver("dia_hasta=2000-01-01").json() == []
    assert ver("dia_desde=ayer").status_code == 422


# --- Existencias -----------------------------------------------------------------------------------------------

def test_entrada_y_conteo_mueven_el_saldo_con_motivo_y_autor(cliente):
    h = entrar(cliente, "gerente1")
    url = "/api/existencias/SU-302/movimientos"
    assert cliente.post(url, headers=h, json={"tipo": "entrada", "cantidad": 5, "nota": "Factura 123"}).json() == {
        "sku": "SU-302", "antes": 10, "existencias": 15, "diferencia": 5}
    assert cliente.post(url, headers=h, json={"tipo": "conteo", "cantidad": 12, "nota": "Conteo de cierre"}).json()["diferencia"] == -3
    # Segundo conteo del mismo día (v3 admite uno por día): lo corrige; y un conteo igual al saldo no crea movimiento.
    assert cliente.post(url, headers=h, json={"tipo": "conteo", "cantidad": 13, "nota": "Había una atrás"}).json()["diferencia"] == 1
    assert cliente.post(url, headers=h, json={"tipo": "conteo", "cantidad": 13, "nota": "Confirmado"}).json()["diferencia"] == 0
    assert [f["existencias"] for f in cliente.get("/api/existencias", headers=h).json() if f["sku"] == "SU-302"] == [13]
    m = cliente.get(url, headers=h).json()
    assert [(x["tipo"], x["cantidad"], x["usuario"]) for x in m[:3]] == [
        ("ajuste_conteo", 1, "gerente1"), ("ajuste_conteo", -3, "gerente1"), ("entrada", 5, "gerente1")]
    assert m[2]["nota"] == "Factura 123"
    assert cliente.get("/api/auditoria?accion=entrada_stock", headers=h).json()[0]["registro_id"] == "SU-302"


@pytest.mark.parametrize("cuerpo, codigo", [
    ({"tipo": "entrada", "cantidad": 0, "nota": "Factura"}, 422), ({"tipo": "entrada", "cantidad": -1, "nota": "Factura"}, 422),
    ({"tipo": "conteo", "cantidad": 5, "nota": " "}, 422), ({"tipo": "salida_venta", "cantidad": 5, "nota": "Factura"}, 422)])
def test_movimiento_invalido(cliente, cuerpo, codigo):
    h = entrar(cliente, "gerente1")
    assert cliente.post("/api/existencias/SU-302/movimientos", headers=h, json=cuerpo).status_code == codigo


def test_solo_gerencia_mueve_existencias(cliente):
    h = entrar(cliente, "asesor1")
    cuerpo = {"tipo": "entrada", "cantidad": 1, "nota": "Factura"}
    assert cliente.post("/api/existencias/SU-302/movimientos", headers=h, json=cuerpo).status_code == 403
    assert cliente.get("/api/existencias/SU-302/movimientos", headers=h).status_code == 200
    g = entrar(cliente, "gerente1")
    assert cliente.post("/api/existencias/ZZ-999/movimientos", headers=g, json=cuerpo).status_code == 404


# --- Bandeja: contacto, precio antes de enviar, correo real e historial ----------------------------------------

def test_el_asesor_ve_el_contacto_y_quien_escribio_el_borrador(cliente, cfg):
    h = entrar(cliente, "asesor1")
    sid = en_bandeja(cliente, correo="ana@example.com")
    conectar(cfg).execute("UPDATE solicitudes SET borrador_ia = 'Borrador de la IA' WHERE solicitud_id = ?", (sid,))
    ver = lambda: [s for s in cliente.get("/api/bandeja", headers=h).json() if s["id"] == sid][0]
    assert (ver()["correo"], ver()["borrador_editado"]) == ("ana@example.com", 0)
    cliente.patch(f"/api/solicitudes/{sid}/borrador", headers=h, json={"borrador": "Lo escribí yo"})
    assert ver()["borrador_editado"] == 1


def test_el_precio_se_ve_antes_y_no_se_envia_otro_distinto(cliente):
    h = entrar(cliente, "gerente1")
    sid = en_bandeja(cliente, tipo_cliente="Taller")
    p = cliente.get(f"/api/solicitudes/{sid}/precio", headers=h).json()
    assert (p["precio_total"], p["items"][0]["precio_lista"], p["items"][0]["descuento_pct"]) == (39900, 42000, 5)
    cliente.put("/api/productos/MO-201/precio", headers=h, json={"precio_cop": 50000})
    cuerpo = {"borrador": "Sí le sirve.", "total_esperado": p["precio_total"]}
    assert cliente.post(f"/api/solicitudes/{sid}/confirmar", headers=h, json=cuerpo).status_code == 409
    nuevo = cliente.get(f"/api/solicitudes/{sid}/precio", headers=h).json()["precio_total"]  # sigue en la bandeja
    r = cliente.post(f"/api/solicitudes/{sid}/confirmar", headers=h, json=cuerpo | {"total_esperado": nuevo}).json()
    assert (r["precio_total"], r["correo_enviado"]) == (nuevo, True)
    assert cliente.get(f"/api/solicitudes/{sid}/precio", headers=h).status_code == 409


def test_no_se_promete_un_correo_que_no_salio(cliente, monkeypatch):
    enviado = cliente.post("/api/solicitudes", json=solicitud()).json()
    assert enviado["correo_enviado"] is True and "Le enviamos" in enviado["mensaje"]
    monkeypatch.setattr(make, "enviar", lambda *a: False)
    r = cliente.post("/api/solicitudes", json=solicitud(correo="otro@example.com")).json()
    assert r["estado"] == "precio_enviado" and r["correo_enviado"] is False and "enviamos" not in r["mensaje"]
    sid = en_bandeja(cliente, correo="tercero@example.com")
    h = entrar(cliente, "asesor1")
    assert cliente.post(f"/api/solicitudes/{sid}/confirmar", headers=h, json={"borrador": "Sí."}).json()["correo_enviado"] is False


def test_historial_de_cerradas_con_busqueda(cliente):
    h = entrar(cliente, "gerente1")
    a = cliente.post("/api/solicitudes", json=solicitud(nombre="Ana Ganada", correo="a@example.com")).json()
    b = en_bandeja(cliente, nombre="Beto 100%", correo="b@example.com")
    cliente.post(f"/api/solicitudes/{a['id']}/cierre", headers=h, json={"resultado": "ganada"})
    cliente.post(f"/api/solicitudes/{b}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"})
    ver = lambda **q: cliente.get("/api/bandeja", headers=h, params={"estado": "cerradas", **q}).json()
    propias = lambda l: [s["id"] for s in l if s["id"] in (a["id"], b)]
    assert propias(ver()) == [b, a["id"]]
    perdida = [s for s in ver() if s["id"] == b][0]
    assert (perdida["motivo_perdida"], perdida["cerrada_por"], perdida["valor_venta"]) == ("Precio", "gerente1", None)
    assert propias(ver(resultado="ganada")) == [a["id"]] and propias(ver(q="ana gan")) == [a["id"]]
    assert propias(ver(q=f"#{b}")) == [b] and propias(ver(q="mo-201")) == [b] and propias(ver(q="100%")) == [b]
    assert ver(q="%") and propias(ver(q="%")) == [b]  # % es texto, no comodín


# --- Resultados y cartera --------------------------------------------------------------------------------------

def test_resultados_suman_historico_y_ventas_nuevas(cliente, cfg):
    h = entrar(cliente, "gerente1")
    antes = cliente.get("/api/resultados", headers=h).json()
    assert [(m["mes"], m["ventas"]) for m in antes["meses"]][0][0] == "2026-07" and {"KPI-03", "KPI-08"} <= {i["id"] for i in antes["indicadores"]}
    r = cliente.post("/api/solicitudes", json=solicitud()).json()
    medio = cliente.get("/api/resultados", headers=h).json()
    assert medio["hoy"]["por_cerrar"] == antes["hoy"]["por_cerrar"] + 1
    cliente.post(f"/api/solicitudes/{r['id']}/cierre", headers=h, json={"resultado": "ganada"})
    despues = cliente.get("/api/resultados", headers=h).json()
    assert sum(m["valor_cop"] for m in despues["meses"]) == sum(m["valor_cop"] for m in antes["meses"]) + r["precio_total"]
    assert cliente.get("/api/resultados", headers=entrar(cliente, "asesor1")).status_code == 403


def test_rfm_cuenta_los_dias_hasta_hoy(cfg):
    filas = {f["cliente_id"]: f for f in rfm.calcular(conectar(cfg), hoy=date(2026, 12, 2))}
    assert (filas["C009"]["ultima_compra"], filas["C009"]["dias_desde_ultima"]) == ("2026-09-29", 64)


def test_rfm_muestra_el_correo_solo_con_autorizacion_de_seguimiento(cliente, cfg):
    h = entrar(cliente, "gerente1")
    for correo, autoriza in (("si@example.com", True), ("no@example.com", False)):
        r = cliente.post("/api/solicitudes", json=solicitud(nombre=correo, correo=correo, autoriza_seguimiento=autoriza)).json()
        cliente.post(f"/api/solicitudes/{r['id']}/cierre", headers=h, json={"resultado": "ganada"})
    ver = lambda: {f["nombre"]: f for f in cliente.get("/api/rfm", headers=h).json()}
    assert (ver()["si@example.com"]["correo"], ver()["no@example.com"]["correo"]) == ("si@example.com", None)
    conectar(cfg).execute("UPDATE solicitudes SET baja_seguimiento_en = ? WHERE autoriza_seguimiento AND cliente_id = ?",
                          (ahora(), ver()["si@example.com"]["cliente_id"]))
    assert ver()["si@example.com"]["correo"] is None


def test_compras_de_un_cliente(cliente):
    h = entrar(cliente, "gerente1")
    c = cliente.get("/api/clientes/C009/compras", headers=h).json()
    assert len(c["compras"]) == 6 and c["compras"][0]["fecha"] == "2026-09-29" and "correo" not in c
    assert cliente.get("/api/clientes/C999/compras", headers=h).status_code == 404
    assert cliente.get("/api/clientes/C009/compras", headers=entrar(cliente, "asesor1")).status_code == 403


# --- Usuarios y contraseña propia ------------------------------------------------------------------------------

def test_invitacion_pendiente_hasta_que_hay_contrasena(cliente):
    h = entrar(cliente, "gerente1")
    estado = lambda n: [u["invitacion_pendiente"] for u in cliente.get("/api/usuarios", headers=h).json() if u["usuario"] == n]
    uid = cliente.post("/api/usuarios", headers=h, json={"usuario": "nuevo", "rol": "asesor", "correo": "n@example.com"}).json()["id"]
    assert estado("nuevo") == [1] and estado("asesor1") == [0]
    cliente.patch(f"/api/usuarios/{uid}", headers=h, json={"rol": "gerencia"})
    assert estado("nuevo") == [1]  # cambiar el rol no es fijar una contraseña
    cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "temporal", "contrasena": "una-temporal-larga"})
    assert estado("nuevo") == [0]


def test_cambiar_la_propia_contrasena(cliente, cfg):
    entrar(cliente, "asesor1")  # otra sesión abierta, p. ej. en otro equipo
    h = entrar(cliente, "asesor1")
    cambiar = lambda **d: cliente.post("/api/auth/contrasena", headers=h, json=d)
    assert cambiar(actual="equivocada", nueva="una-clave-nueva-1").status_code == 422
    assert cambiar(actual=CONTRASENA, nueva=CONTRASENA).status_code == 422
    assert cambiar(actual=CONTRASENA, nueva="corta").status_code == 422
    assert cambiar(actual=CONTRASENA, nueva="una-clave-nueva-1").status_code == 200
    assert cliente.get("/api/auth/yo").status_code == 200  # esta sesión sigue
    conn = conectar(cfg)
    assert conn.execute("SELECT COUNT(*) FROM sesiones s JOIN usuarios u ON u.usuario_id = s.usuario_id WHERE u.usuario = 'asesor1'").fetchone()[0] == 1
    assert "hash_contrasena" not in str(conn.execute("SELECT antes::text, despues::text FROM auditoria").fetchall())
    entra = lambda c: cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": c}).status_code
    assert (entra(CONTRASENA), entra("una-clave-nueva-1")) == (401, 200)


def test_contrasena_propia_con_limite_de_intentos_y_csrf(cliente):
    h = entrar(cliente, "asesor1")
    datos = {"actual": "equivocada", "nueva": "una-clave-nueva-1"}
    assert cliente.post("/api/auth/contrasena", json=datos).status_code == 403
    codigos = [cliente.post("/api/auth/contrasena", headers=h, json=datos).status_code for _ in range(6)]
    assert codigos == [422] * 5 + [429]


# --- Regresiones de la revisión independiente ------------------------------------------------------------------

def _visibles(cliente, h, desde):
    return [(e["accion"], e["tabla"]) for e in cliente.get("/api/auditoria", headers=h).json() if e["id"] > desde]


def test_auditoria_muestra_contrasena_y_borrador_cambiados_por_fuera(cliente, cfg):
    sid = en_bandeja(cliente)
    conn = conectar(cfg)
    conn.execute("UPDATE solicitudes SET borrador_ia = 'De la IA' WHERE solicitud_id = ?", (sid,))  # la IA, sobre vacío: no se muestra
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria?detalle=true", headers=h).json()[0]["id"]
    assert _visibles(cliente, h, 0)[:2] == [("login", "sesiones"), ("INSERT", "solicitudes")]
    conn.execute("UPDATE usuarios SET hash_contrasena = 'otro' WHERE usuario = 'asesor1'")
    conn.execute("UPDATE solicitudes SET borrador_ia = 'Cambiado' WHERE solicitud_id = ?", (sid,))
    assert _visibles(cliente, h, ultimo) == [("UPDATE", "solicitudes"), ("UPDATE", "usuarios")]


def test_auditoria_muestra_un_rol_cambiado_junto_con_el_contador(cliente, cfg):
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria?detalle=true", headers=h).json()[0]["id"]
    conectar(cfg).execute("UPDATE usuarios SET rol = 'gerencia', intentos_fallidos = intentos_fallidos + 1 WHERE usuario = 'asesor1'")
    assert _visibles(cliente, h, ultimo) == [("UPDATE", "usuarios")]


def test_un_evento_no_esconde_cambios_de_otro_registro(cliente, cfg):
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria?detalle=true", headers=h).json()[0]["id"]
    conn = conectar(cfg)
    with transaccion(conn):
        conn.execute("UPDATE productos SET precio_cop = 97000 WHERE sku = 'SU-302'")
        auditar(conn, None, "login", "sesiones", 1)
    assert sorted(_visibles(cliente, h, ultimo)) == [("UPDATE", "productos"), ("login", "sesiones")]


def test_los_accesos_fallidos_no_llenan_la_auditoria(cliente):
    h = entrar(cliente, "gerente1")
    ultimo = cliente.get("/api/auditoria?detalle=true", headers=h).json()[0]["id"]
    for _ in range(2):
        cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": "equivocada"})
    entrar(cliente, "asesor1")
    assert _visibles(cliente, entrar(cliente, "gerente1"), ultimo) == [("login", "sesiones")] * 2


@pytest.mark.parametrize("correo", ["ana?bcc=x@example.com", "ana&cc=x@example.com", "ana%40real.co@example.com", "a,b@example.com", "ana@example.com?bcc=x.co"])
def test_correo_que_alteraria_un_enlace_mailto(cliente, correo):
    assert cliente.post("/api/solicitudes", json=solicitud(correo=correo)).status_code == 422


def test_correos_normales_siguen_valiendo(cliente):
    for correo in ("ana.perez+taller@example.com.co", "o'neil_1@sub.example.com"):
        assert cliente.post("/api/solicitudes", json=solicitud(correo=correo)).status_code in (200, 201)


def test_contrasena_mas_larga_que_bcrypt(cliente):
    h = entrar(cliente, "gerente1")
    for clave in ("a" * 73, "ñ" * 37):
        r = cliente.post("/api/auth/contrasena", headers=h, json={"actual": CONTRASENA, "nueva": clave})
        assert r.status_code == 422 and "72" in r.json()["error"]["campos"]["nueva"]
        assert cliente.post("/api/usuarios", headers=h, json={"usuario": "largo", "rol": "asesor", "contrasena": clave}).status_code == 422
    assert cliente.post("/api/auth/contrasena", headers=h, json={"actual": CONTRASENA, "nueva": "ñ" * 36}).status_code == 200


def test_cambiar_la_contrasena_anula_los_enlaces_enviados(cliente, enviados):
    h = entrar(cliente, "gerente1")
    uid = cliente.post("/api/usuarios", headers=h, json={"usuario": "nuevo", "rol": "asesor", "correo": "n@example.com"}).json()["id"]
    token = enviados[-1][1]["enlace"].split("token=")[1]
    cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "temporal", "contrasena": "una-temporal-larga"})
    assert cliente.post("/api/auth/restablecer", json={"token": token, "contrasena": "otra-clave-segura"}).status_code == 400
    cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "enlace"})
    token = enviados[-1][1]["enlace"].split("token=")[1]
    cliente.post("/api/auth/login", json={"usuario": "nuevo", "contrasena": "una-temporal-larga"})
    hn = {"X-CSRF-Token": cliente.cookies.get("carsystem_csrf")}
    assert cliente.post("/api/auth/contrasena", headers=hn, json={"actual": "una-temporal-larga", "nueva": "mi-clave-propia"}).status_code == 200
    assert cliente.post("/api/auth/restablecer", json={"token": token, "contrasena": "otra-clave-segura"}).status_code == 400


def test_confirmar_espera_el_cierre_de_otra_persona(cliente, cfg, enviados):
    h = entrar(cliente, "asesor1")
    sid = en_bandeja(cliente)
    enviados.clear()
    conn = conectar(cfg)
    with ThreadPoolExecutor(1) as hilo:
        with transaccion(conn, inmediata=True):
            r = hilo.submit(cliente.post, f"/api/solicitudes/{sid}/confirmar", headers=h, json={"borrador": "Sí le sirve."})
            with pytest.raises(TimeoutError):
                r.result(timeout=1)  # espera el bloqueo, no confirma sobre un estado viejo
            conn.execute("UPDATE solicitudes SET estado = 'perdida' WHERE solicitud_id = ?", (sid,))
        assert r.result(timeout=10).status_code == 409
    assert enviados == []


def test_correo_ya_escrito_a_mano_y_cotizacion_vencida_no_se_reenvian(cliente, cfg, monkeypatch):
    h = entrar(cliente, "asesor1")
    salidas = []
    monkeypatch.setattr(make, "enviar", lambda *a: False)
    a, b, c = (cliente.post("/api/solicitudes", json=solicitud(correo=f"{n}@example.com")).json()["id"] for n in "abc")
    assert cliente.post(f"/api/solicitudes/{a}/correo-manual", headers=h).status_code == 200
    assert cliente.post(f"/api/solicitudes/{a}/correo-manual", headers=h).status_code == 409
    assert a not in [s["id"] for s in cliente.get("/api/bandeja", headers=h).json()]
    conectar(cfg).execute("UPDATE solicitudes SET vigencia_hasta = now() - interval '1 minute' WHERE solicitud_id = ?", (b,))
    monkeypatch.setattr(make, "enviar", lambda _cfg, tipo, d: salidas.append((tipo, d["solicitud_id"])) or True)
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url="https://example.com/hook"))
    assert [i for t, i in salidas if t == "respuesta"] == [c]


def test_tras_escribir_a_mano_los_recordatorios_se_cuentan_desde_ahora(cliente, cfg, monkeypatch):
    h = entrar(cliente, "asesor1")
    monkeypatch.setattr(make, "enviar", lambda *a: False)
    a, b = (cliente.post("/api/solicitudes", json=solicitud(correo=f"{n}@example.com")).json()["id"] for n in "ab")
    conn = conectar(cfg)
    conn.execute("UPDATE recordatorios SET programado_para = now() - interval '1 day'")
    assert cliente.post(f"/api/solicitudes/{a}/correo-manual", headers=h).status_code == 200
    salidas = []
    monkeypatch.setattr(make, "enviar", lambda _cfg, tipo, d: salidas.append((tipo, d["solicitud_id"])) or True)
    con_make = dataclasses.replace(cfg, make_webhook_url="https://example.com/hook")
    seguimiento.ciclo(con_make)
    seguimiento.ciclo(con_make)  # b salió en la pasada anterior: sus recordatorios tampoco están vencidos
    assert salidas == [("respuesta", b)]


def test_el_reenvio_vuelve_a_mirar_antes_de_cada_correo(cliente, cfg, monkeypatch):
    h = entrar(cliente, "asesor1")
    monkeypatch.setattr(make, "enviar", lambda *a: False)
    ids = [cliente.post("/api/solicitudes", json=solicitud(correo=f"{n}@example.com")).json()["id"] for n in "ab"]
    salidas = []

    def enviar(_cfg, tipo, d):
        salidas.append(d["solicitud_id"])
        otra = next(i for i in ids if i != d["solicitud_id"])
        cliente.post(f"/api/solicitudes/{otra}/correo-manual", headers=h)  # el asesor responde la otra en ese momento
        return True
    monkeypatch.setattr(make, "enviar", enviar)
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url="https://example.com/hook"))
    assert len(salidas) == 1


def test_las_cerradas_no_muestran_el_contacto(cliente):
    h = entrar(cliente, "asesor1")
    sid = cliente.post("/api/solicitudes", json=solicitud()).json()["id"]
    cliente.post(f"/api/solicitudes/{sid}/cierre", headers=h, json={"resultado": "ganada"})
    assert [s["correo"] for s in cliente.get("/api/bandeja?estado=cerradas", headers=h).json() if s["id"] == sid] == [None]


def test_datos_imposibles_dan_422(cliente):
    h = entrar(cliente, "gerente1")
    regla = {"tipo": "oferta", "sku": "SU-302", "porcentaje": 5, "vigente_hasta": "2099-02-31"}
    assert cliente.post("/api/reglas-precio", headers=h, json=regla).status_code == 422
    assert cliente.get("/api/bandeja", headers=h, params={"estado": "cerradas", "q": "a\x00b"}).status_code == 422
