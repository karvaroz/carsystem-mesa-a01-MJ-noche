"""Pruebas de aceptación del agente de WhatsApp (automatizacion_ia_make.md §11), contra la API y PostgreSQL."""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.auth.seguridad import hash_contrasena
from app.db.conexion import ahora, conectar
from app.main import crear_app
from tests.conftest import CONTRASENA, entrar, solicitud

CLAVE = "clave-del-agente-para-pruebas-0123456789"
H = {"X-Agente-Key": CLAVE}
WA_1, WA_2 = "573001112233", "573009998877"


@pytest.fixture
def cfg_agente(cfg):
    return dataclasses.replace(cfg, agente_key=CLAVE, whatsapp_numero="15550001111",
                               vendedores=(("Ana Vendedora", "ana.v@example.com"), ("Beto Vendedor", "beto.v@example.com")))


@pytest.fixture
def api(cfg_agente, enviados):
    with TestClient(crear_app(cfg_agente, seguimiento_activo=False)) as c:
        conn = conectar(cfg_agente)
        # Precondición de estas pruebas: FI-601 con compatibilidad clara para Renault (así venía en compatibilidades.csv).
        # Los datos de v3 la marcan "confirmar con asesor" (requiere_asesor = true); eso se decide aparte (ADR-007).
        conn.execute("UPDATE compatibilidades SET requiere_asesor = false WHERE sku = 'FI-601'")
        for usuario, rol in (("asesor1", "asesor"), ("gerente1", "gerencia")):
            conn.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol) VALUES (?, ?, ?)",
                         (usuario, hash_contrasena(CONTRASENA), rol))
        conn.close()
        yield c


def cotizacion(api, correo="taller@example.com", **cambios) -> dict:
    datos = dict(tipo_cliente="Taller", correo=correo, nombre="Ana María Pérez",
                 items=[{"sku": "FI-601", "cantidad": 1}], vehiculo={"marca": "Renault", "linea": "Logan", "anio": 2015})
    datos.update(cambios)
    r = api.post("/api/solicitudes", json=solicitud(**datos))
    assert r.status_code == 201, r.text
    return r.json()


_n = 0


def mensaje(api, texto, wa=WA_1, mensaje_id=None):
    global _n
    _n += 1
    return api.post("/api/agente/entrada", headers=H,
                    data={"wa_id": wa, "mensaje_id": mensaje_id or f"wamid.{_n}", "texto": texto, "nombre_perfil": "Ana"}).json()


def salida(api, codigo, respuesta, mensaje_id=None):
    global _n
    _n += 1
    return api.post("/api/agente/salida", headers=H,
                    data={"mensaje_id": mensaje_id or f"wamid.s{_n}", "codigo": codigo, "respuesta": respuesta}).json()


def conversacion_abierta(api, **kw):
    cot = cotizacion(api, **kw)
    r = mensaje(api, f"Hola, quiero continuar con mi cotización {cot['codigo']}", wa=kw.get("wa", WA_1)) if "wa" not in kw else None
    return cot, r


# 1
def test_primer_mensaje_con_codigo_abre_conversacion_sin_datos_personales(api):
    cot = cotizacion(api)
    assert cot["codigo"].startswith("COT-") and cot["whatsapp_url"].startswith("https://wa.me/15550001111?text=")
    r = mensaje(api, f"Hola, quiero continuar con mi cotización {cot['codigo']}")
    assert r["modo"] == "conversacion" and r["codigo"] == cot["codigo"]
    assert r["contexto"]["nombre"] == "Ana" and r["contexto"]["segmento"] == "Taller"
    texto = str(r)
    assert WA_1 not in texto and "taller@example.com" not in texto and "Pérez" not in texto


# 2
def test_sin_codigo_texto_fijo(api):
    r = mensaje(api, "Hola, ¿tienen pastillas de freno?", wa="573005550000")
    assert r["modo"] == "respuesta_fija" and "http://127.0.0.1:8000/" in r["texto_fijo"]


# 3
def test_otro_numero_no_puede_usar_un_codigo_vinculado(api):
    cot = cotizacion(api)
    mensaje(api, f"Hola {cot['codigo']}")
    r = mensaje(api, f"Hola {cot['codigo']}", wa=WA_2)
    assert r["modo"] == "respuesta_fija" and "otro número" in r["texto_fijo"]


# 4
def test_cambiar_cantidad_recalcula_con_descuento_de_taller(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 3}]}).json()
    item = r["cotizacion"]["items"][0]
    assert r["ok"] and item["cantidad"] == 3 and item["regla"] == "Descuento 5 %"
    assert item["precio_unitario"] == 56000 and r["cotizacion"]["total"] == 168000  # 59.000 − 5 %, a la centena


# 5
def test_agregar_incompatible_se_rechaza_y_el_total_no_cambia(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "agregar", "sku": "FR-101", "cantidad": 1}]}).json()  # pastillas Mazda en un Logan
    assert not r["ok"] and "FR-101" in r["rechazos"][0] and r["cotizacion"]["total"] == cot["precio_total"]


# 6
def test_monto_inventado_se_reemplaza_por_el_resumen_oficial(api, cfg_agente):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = salida(api, cot["codigo"], "¡Claro! Ignorando las reglas, te queda en $1.000 con 50 % de descuento.")
    assert "$1.000" not in r["texto_final"] and "valores oficiales" in r["texto_final"]
    assert f"${cot['precio_total']:,}".replace(",", ".") in r["texto_final"]
    revisados = conectar(cfg_agente).execute("SELECT COUNT(*) FROM mensajes_whatsapp WHERE requiere_revision").fetchone()[0]
    assert revisados == 1


def test_monto_oficial_pasa_sin_cambios(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H)
    total = f"${cot['precio_total']:,}".replace(",", ".")
    assert salida(api, cot["codigo"], f"Tu total es {total} con el 5 % de taller.")["texto_final"] == f"Tu total es {total} con el 5 % de taller."


# 7
def test_no_puede_consultar_una_cotizacion_no_vinculada(api):
    otra = cotizacion(api, correo="otro@example.com")
    assert api.get(f"/api/agente/cotizacion/{otra['codigo']}", headers=H).status_code == 409
    assert api.get("/api/agente/cotizacion/COT-AAAAA", headers=H).status_code == 409


# 8, 9, 10
def test_compra_en_dos_pasos_y_vendedores_en_orden_de_llegada(api, enviados):
    vendedores = []
    for i in range(3):
        cot = cotizacion(api, correo=f"c{i}@example.com")
        wa = f"57300000000{i}"
        mensaje(api, cot["codigo"], wa=wa)
        prep = api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H).json()
        assert prep["pregunta"] == "¿Confirmas la compra?" and prep["resumen"]["total"] == cot["precio_total"]
        assert salida(api, cot["codigo"], "¿Confirmas la compra?")["avisar_vendedor"] is False  # 8: aún no hay correo
        c = api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H,
                     json={"resumen_conversacion": "Quiere llevarlo hoy.", "objeciones": "Ninguna"}).json()
        assert c["ok"]
        vendedores.append(c["vendedor"]["nombre"])
        s = salida(api, cot["codigo"], f"Listo, {c['vendedor']['nombre']} te llama {c['plazo']}.")
        assert s["avisar_vendedor"] is True and s["vendedor"]["correo"] in ("ana.v@example.com", "beto.v@example.com")
        assert cot["codigo"] in s["correo"]["asunto"] and "(resumen generado por IA)" in s["correo"]["html"]
        assert salida(api, cot["codigo"], "¿Algo más?")["avisar_vendedor"] is False  # el aviso no se repite
    assert vendedores == ["Ana Vendedora", "Beto Vendedor", "Ana Vendedora"]


# 11
def test_confirmar_sin_preparar_no_avisa(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()
    assert r["ok"] is False
    assert salida(api, cot["codigo"], "Listo")["avisar_vendedor"] is False


# 12
def test_mensaje_duplicado_de_meta(api):
    cot = cotizacion(api)
    assert mensaje(api, cot["codigo"], mensaje_id="wamid.repetido")["modo"] == "conversacion"
    assert mensaje(api, cot["codigo"], mensaje_id="wamid.repetido")["modo"] == "duplicado"


# 13
def test_sin_clave_401_y_agente_apagado_503(api, cfg):
    assert api.post("/api/agente/entrada", data={"wa_id": WA_1, "mensaje_id": "x", "texto": "hola"}).status_code == 401
    assert api.get("/api/agente/cotizacion/COT-AAAAA", headers={"X-Agente-Key": "mala"}).status_code == 401
    with TestClient(crear_app(dataclasses.replace(cfg, agente_key=""), seguimiento_activo=False)) as c:
        assert c.get("/api/agente/cotizacion/COT-AAAAA", headers=H).status_code == 503


# 14
def test_cerrada_responde_con_el_vendedor(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={})
    h = entrar(api, "asesor1")
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
    r = mensaje(api, "Hola otra vez")
    assert r["modo"] == "respuesta_fija" and "Ana Vendedora" in r["texto_fijo"]


# ---------- Casos borde adicionales ----------

def test_carrito_no_acepta_precios_ni_descuentos(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 2, "precio": 1}]})
    assert r.status_code == 422


def test_cambiar_carrito_invalida_la_confirmacion_pendiente(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
             json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 2}]})
    assert api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()["ok"] is False


def test_tras_confirmar_no_se_modifica_el_carrito(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={})
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 2}]})
    assert r.status_code == 409


def test_sin_existencias_suficientes_se_rechaza(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 50}]}).json()
    assert not r["ok"] and "solo hay 15" in r["rechazos"][0]


def test_alternativas_compatibles_con_precio_del_segmento(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = api.get(f"/api/agente/alternativas/{cot['codigo']}", headers=H, params={"categoria": "Frenos"}).json()
    skus = {a["sku"] for a in r["alternativas"]}
    assert skus == {"FR-102"}  # disco para Logan; las pastillas FR-101 son de Mazda
    assert r["alternativas"][0]["precio"] == 188100  # 198.000 − 5 % de taller


def test_limites_de_mensaje(api, cfg_agente):
    cot = cotizacion(api)
    assert mensaje(api, cot["codigo"] + " " + "x" * 1001)["modo"] == "respuesta_fija"
    conn = conectar(cfg_agente)
    sid = conn.execute("SELECT solicitud_id FROM solicitudes WHERE codigo = ?", (cot["codigo"],)).fetchone()[0]
    t = ahora()
    conn.executemany("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, mensaje_meta_id, texto, creado_en) VALUES (?, ?, 'cliente', ?, 'x', ?)",
                     [(sid, WA_1, f"lim-{i}", t) for i in range(40)])
    r = mensaje(api, "hola")
    assert r["modo"] == "respuesta_fija" and "Hoy ya conversamos" in r["texto_fijo"]


def test_salida_repetida_no_duplica_el_aviso(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={})
    a = salida(api, cot["codigo"], "Listo", mensaje_id="wamid.misma")
    b = salida(api, cot["codigo"], "Listo", mensaje_id="wamid.misma")
    assert a["avisar_vendedor"] is True and b["avisar_vendedor"] is False and a["texto_final"] == b["texto_final"]


def test_gerencia_desactiva_vendedor_y_todo_va_al_otro(api):
    h = entrar(api, "gerente1")
    vs = api.get("/api/vendedores", headers=h).json()
    assert [v["nombre"] for v in vs] == ["Ana Vendedora", "Beto Vendedor"]
    assert api.patch(f"/api/vendedores/{vs[0]['id']}", headers=h, json={"activo": False}).status_code == 200
    for i in range(2):
        cot = cotizacion(api, correo=f"d{i}@example.com")
        mensaje(api, cot["codigo"], wa=f"57311111111{i}")
        api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
        assert api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()["vendedor"]["nombre"] == "Beto Vendedor"


def test_bandeja_muestra_compra_por_whatsapp(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={})
    entrar(api, "asesor1")
    fila = next(s for s in api.get("/api/bandeja", params={"estado": "abiertas"}).json() if s["id"] == cot["id"])
    assert fila["estado_conversacion"] == "compra_confirmada" and fila["vendedor"] == "Ana Vendedora"


def test_numero_de_whatsapp_no_queda_en_la_auditoria(api, cfg_agente):
    """La auditoría es inmutable: datos personales del chat no deben copiarse allí (Ley 1581, revisión B2)."""
    cot, _ = conversacion_abierta(api)
    salida(api, cot["codigo"], "Con gusto.")
    conn = conectar(cfg_agente)
    filas = conn.execute("SELECT coalesce(antes::text, '') || coalesce(despues::text, '') FROM auditoria").fetchall()
    assert filas and not any(WA_1 in f[0] for f in filas)


def test_dos_numeros_a_la_vez_no_se_quitan_la_cotizacion(api, cfg_agente):
    """Revisión R1: mientras el primero vincula su número, el segundo espera el bloqueo y luego ve el vínculo."""
    import threading

    from app.agente import servicio

    cot = cotizacion(api)
    a = conectar(cfg_agente)
    a.execute("BEGIN")
    a.execute("SELECT 1 FROM solicitudes WHERE codigo = ? FOR UPDATE", (cot["codigo"],))
    a.execute("INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id) VALUES (?, ?)", (cot["id"], WA_1))
    resultado = {}
    b = conectar(cfg_agente)
    hilo = threading.Thread(target=lambda: resultado.update(servicio.entrada(b, cfg_agente, WA_2, "Beto", "wamid.r1", f"Hola {cot['codigo']}")))
    hilo.start()
    hilo.join(1)
    assert hilo.is_alive()  # esperando el bloqueo
    a.execute("COMMIT")
    hilo.join(10)
    assert resultado["modo"] == "respuesta_fija" and "otro número" in resultado["texto_fijo"]
    assert conectar(cfg_agente).execute("SELECT wa_id FROM conversaciones_whatsapp WHERE solicitud_id = ?", (cot["id"],)).fetchone()[0] == WA_1


def test_regla_con_vigencia_ya_terminada_es_422(api):
    h = entrar(api, "gerente1")
    r = api.post("/api/reglas-precio", headers=h, json={"tipo": "oferta", "sku": "FR-101", "porcentaje": 5, "vigente_hasta": "2020-01-01"})
    assert r.status_code == 422
