"""Pruebas de aceptación del agente de WhatsApp (automatizacion_ia_make.md §11), contra la API y PostgreSQL."""
import dataclasses
import json
import re
import time
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.agente.correo_vendedor import pesos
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
        # Dato de prueba: FI-601 con compatibilidad clara para Renault, para ejercitar el flujo con precio automático.
        # En la base real se mantiene v3 (requiere_asesor = true), decisión del dueño (ADR-007).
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


# 2b · preguntas de producto sin cotización (docs/superpowers/specs/2026-12-03-preguntas-de-producto-design.md)
def pregunta(api, texto) -> str:
    r = mensaje(api, texto, wa="573005550000")
    assert r["modo"] == "respuesta_fija", r
    return r["texto_fijo"]


def test_pregunta_de_producto_responde_nombre_disponibilidad_y_precio_de_lista(api):
    t = pregunta(api, "Hola, ¿tienen pastillas de freno?")
    assert "Pastillas de freno delanteras (FR-101): disponible, precio de lista $128.000" in t
    assert "FR-102" not in t  # solo las que más palabras comparten
    assert "Seguir por WhatsApp" in t and "http://127.0.0.1:8000/" in t
    assert "Pídelo aquí: http://127.0.0.1:8000/repuesto/?sku=FR-101\n" in t  # camino directo a la compra
    assert "costo" not in t.lower() and "unidades" not in t.lower()


@pytest.mark.parametrize("texto", ["AMORTIGUADORES?", "precio del amortiguador", "necesito una batería", "BATERIAS"])
def test_pregunta_ignora_mayusculas_tildes_y_plural(api, texto):
    t = pregunta(api, texto)
    assert ("SU-301" if "mortig" in texto.lower() else "EL-401") in t


def test_pregunta_filtra_por_el_vehiculo_que_nombra(api):
    t = pregunta(api, "filtros para renault logan 2015")
    assert "FI-601" in t and "FI-602" not in t and "MO-201" in t
    assert "MO-201): disponible, precio de lista $42.000 · un asesor confirma si le sirve" in t
    assert "FI-601): disponible, precio de lista $59.000\n" in t


@pytest.mark.parametrize("texto, sku", [("filtro de aceite", "MO-201"), ("filtro de aire para sandero", "FI-601"),
                                        ("filtro de combustible", "FI-602"), ("rótula de dirección", "SU-302"),
                                        ("kit de distribución", "MO-202")])
def test_pregunta_por_una_pieza_trae_solo_esa(api, texto, sku):
    t = pregunta(api, texto)
    assert re.findall(r"\(([A-Z]{2}-\d{3})\)", t) == [sku], t


@pytest.mark.parametrize("texto", ["donde queda la direccion", "el aire acondicionado no enfria", "llantas delanteras",
                                   "necesito un kit de embrague", "liquido de frenos", "pastillas traseras",
                                   "mi pedido no llegó, el motor sigue fallando", "disco de freno logan 2022"])
def test_pregunta_no_ofrece_piezas_que_no_pidieron(api, texto):
    assert "precio de lista" not in pregunta(api, texto)


def test_pregunta_una_cantidad_no_es_la_linea_del_vehiculo(api):
    assert "FR-101" in pregunta(api, "necesito 3 pastillas para mi mazda 2 2020")


def test_pregunta_con_linea_desconocida_pide_confirmar(api):
    t = pregunta(api, "pastillas de freno para mazda 6")
    assert "FR-101" in t and "un asesor confirma si le sirve" in t


def test_pregunta_siempre_advierte_confirmar_compatibilidad_y_marca_sin_existencias(api, cfg_agente):
    conn = conectar(cfg_agente)
    conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad) SELECT sku, 'garantia', -SUM(cantidad)"
                 " FROM movimientos_stock WHERE sku = 'FR-102' GROUP BY sku")
    conn.close()
    t = pregunta(api, "disco de freno para kia picanto")
    assert "FR-102): sin existencias" in t and "Al cotizar confirma que le sirva a tu vehículo" in t


def test_pregunta_muestra_maximo_cinco(api):
    t = pregunta(api, "pastillas disco filtros amortiguador batería radiador termostato")
    assert t.count("precio de lista") == 5


@pytest.mark.parametrize("texto, parte", [
    ("Hola", "¿Qué repuesto buscas"), ("Hola, quiero cotizar un repuesto", "Manejamos: Eléctrico, Filtros"),
    ("¿A qué horario atienden?", "7:30 a. m."), ("tienen garantía?", "depende del producto"),
    ("quiero hablar con un asesor", "Para que un asesor"), ("Cuál está vinculada a este número de WhatsApp", "COT-"),
    ("garantía de la batería", "(EL-401): disponible, precio de lista $385.000 · garantía 12 meses")])
def test_sin_cotizacion_responde_consultas_frecuentes(api, texto, parte):
    assert parte in pregunta(api, texto)


def test_cotizacion_en_revision_tambien_responde_productos_y_horario(api):
    cot = cotizacion(api, items=[{"sku": "EL-401", "cantidad": 1}])  # exige asesor: queda en revisión
    revision = f"Un asesor está revisando tu cotización {cot['codigo']}"
    assert mensaje(api, f"Hola {cot['codigo']}")["texto_fijo"].startswith(revision)
    for texto, parte in (("tienen pastillas?", None), ("amortiguadores", "SU-301"), ("horario", "7:30")):
        t = mensaje(api, texto)["texto_fijo"]
        assert revision in t and (parte is None or parte in t), t


@pytest.mark.parametrize("texto", ["de del para",
                                   "disco de freno para chevrolet sail", "' OR 1=1 --", "%"])
def test_pregunta_sin_coincidencias_deja_el_texto_de_siempre(api, texto):
    t = pregunta(api, texto)
    assert "primero arma tu cotización" in t and "precio de lista" not in t


def test_con_cotizacion_vinculada_la_pregunta_sigue_en_la_conversacion(api):
    cot = cotizacion(api)
    mensaje(api, f"Hola {cot['codigo']}")
    r = mensaje(api, "¿tienen pastillas de freno?")
    assert r["modo"] == "conversacion" and r["codigo"] == cot["codigo"]


def test_con_cotizacion_vinculada_la_ia_ve_el_producto_que_nombra(api):
    cot = cotizacion(api)
    mensaje(api, f"Hola {cot['codigo']}")
    r = mensaje(api, "que tienes disponible en baterias")
    (nota,) = json.loads(r["contexto_json"])["notas"]
    assert "Batería 12V 60Ah (EL-401): disponible, precio de lista $385.000 · un asesor confirma si le sirve" in nota
    s = salida(api, cot["codigo"], "Sí: Batería 12V 60Ah, precio de lista $385.000.")
    assert s["texto_final"] == "Sí: Batería 12V 60Ah, precio de lista $385.000."
    # Lo que ya está en la cotización o no se nombra no agrega nota.
    for texto in ("¿y el filtro de aire?", "si que tienes disponible"):
        assert json.loads(mensaje(api, texto)["contexto_json"])["notas"] == [], texto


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


TRES = [{"sku": "FR-102", "cantidad": 3}]


def test_el_agente_dice_el_descuento_total_y_olvida_el_tramo_perdido(api):
    cot = cotizacion(api, items=TRES)
    assert cot["precio_total"] == 558_300  # 5 % + 1 %
    mensaje(api, cot["codigo"])
    api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H)
    assert salida(api, cot["codigo"], "Tiene 6 % de descuento.")["texto_final"] == "Tiene 6 % de descuento."
    api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
             json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FR-102", "cantidad": 1}]})
    assert "valores oficiales" in salida(api, cot["codigo"], "Tiene 6 % de descuento.")["texto_final"]
    assert salida(api, cot["codigo"], "Tiene 5 % de descuento.")["texto_final"] == "Tiene 5 % de descuento."


def test_las_alternativas_no_suman_un_tramo_entre_ellas(api, cfg_agente):
    conn = conectar(cfg_agente)
    conn.execute("INSERT INTO reglas_precio (tipo, porcentaje, subtotal_minimo_cop) VALUES ('volumen', 10, 400000)")
    cot = cotizacion(api)  # FI-601; quedan FR-102 (198.000) y SU-301 (286.000): juntas pasan de 400.000
    mensaje(api, cot["codigo"])
    api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H)
    r = api.get(f"/api/agente/alternativas/{cot['codigo']}", headers=H).json()["alternativas"]
    assert {a["sku"]: a["precio"] for a in r} == {"FR-102": 188_100, "SU-301": 271_700}
    oficiales = conn.execute("SELECT montos_oficiales, pct_oficiales FROM conversaciones_whatsapp WHERE solicitud_id = ?",
                             (cot["id"],)).fetchone()
    assert {cot["precio_total"], 188_100, 271_700} <= set(json.loads(oficiales["montos_oficiales"]))  # el dinero se acumula
    assert json.loads(oficiales["pct_oficiales"]) == [5]  # los porcentajes del pedido no se tocan


def test_una_cotizacion_vigente_conserva_su_precio_al_confirmar(api, cfg_agente):
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    admin = conectar(cfg_agente, cfg_agente.database_url_admin)
    admin.execute("UPDATE productos SET precio_cop = 210000 WHERE sku = 'FR-102'")
    admin.execute("UPDATE existencias SET costo_promedio_cop = 150000 WHERE sku = 'FR-102'")  # piso 205.500 > 188.100
    # Vence en una hora: una vigencia renovada (días) se distinguiría de la conservada.
    vigencia = admin.execute("UPDATE solicitudes SET vigencia_hasta = now() + interval '1 hour' WHERE codigo = ?"
                             " RETURNING vigencia_hasta", (cot["codigo"],)).fetchone()[0]
    r = api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    assert r.status_code == 200 and r.json()["resumen"]["total"] == 188_100
    assert r.json()["resumen"]["items"][0]["precio_unitario"] == 188_100 and r.json()["resumen"]["vigencia_hasta"] == vigencia
    # El 5 % ya no explica el precio guardado con la lista de hoy: no se afirma.
    assert "valores oficiales" in salida(api, cot["codigo"], "Tiene 5 % de descuento.")["texto_final"]
    h = entrar(api, "asesor1")
    cierre = api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"})
    assert cierre.status_code == 201 and cierre.json()["valor_cop"] == 188_100


@pytest.mark.parametrize("vencimiento", ["now() - interval '1 hour'", "NULL"])
def test_una_cotizacion_vencida_se_recalcula_al_confirmar(api, cfg_agente, vencimiento):
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    admin = conectar(cfg_agente, cfg_agente.database_url_admin)
    admin.execute("UPDATE productos SET precio_cop = 210000 WHERE sku = 'FR-102'")
    admin.execute(f"UPDATE solicitudes SET vigencia_hasta = {vencimiento} WHERE codigo = ?", (cot["codigo"],))
    resumen = api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H).json()["resumen"]
    assert resumen["total"] == 199_500 and resumen["vigencia_hasta"] > ahora()


def test_una_oferta_menor_que_el_tramo_no_se_anuncia(api, cfg_agente):
    conectar(cfg_agente).execute("INSERT INTO reglas_precio (tipo, sku, porcentaje, vigente_hasta) VALUES ('oferta', 'FR-102', 0.5, now() + interval '1 day')")
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["promociones"] == []


def test_solo_se_anuncia_la_oferta_que_dio_el_precio(api, cfg_agente):
    conn = conectar(cfg_agente)
    conn.execute("INSERT INTO reglas_precio (tipo, sku, porcentaje) VALUES ('oferta', 'FR-102', 4), ('oferta', NULL, 2)")
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    ver = lambda: api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["promociones"]
    assert [(p["pct"], p["montos"]) for p in ver()] == [(4, [180_200])]  # 198.000 − (5 + 4) %; la general del 2 % no se aplicó
    conn.execute("UPDATE reglas_precio SET porcentaje = 6 WHERE tipo = 'oferta' AND sku = 'FR-102'")
    assert ver() == []  # la oferta cambió después de cotizar: el precio guardado no la incluye


def test_el_cliente_no_recibe_precio_minimo(api, cfg_agente):
    conectar(cfg_agente, cfg_agente.database_url_admin).execute("UPDATE existencias SET costo_promedio_cop = 140000 WHERE sku = 'FR-102'")
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FR-102", "cantidad": 2}]})
    assert r.json()["cotizacion"]["items"][0]["regla"] == "Descuento ajustado" and "mínimo" not in r.text
    assert "valores oficiales" in salida(api, cot["codigo"], "Tiene 5 % de descuento.")["texto_final"]  # quedó en el piso


def test_en_el_piso_sin_descuento_no_hay_regla(api, cfg_agente):
    conn = conectar(cfg_agente, cfg_agente.database_url_admin)
    conn.execute("UPDATE reglas_precio SET activo = false WHERE tipo = 'segmento'")
    conn.execute("UPDATE existencias SET costo_promedio_cop = 150000 WHERE sku = 'FR-102'")  # piso 205.500 > lista 198.000
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    r = api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FR-102", "cantidad": 2}]}).json()
    assert r["cotizacion"]["items"][0]["precio_unitario"] == 205_500 and r["cotizacion"]["items"][0]["regla"] is None


def preparar(api, codigo) -> dict:
    r = api.post(f"/api/agente/compra/{codigo}/preparar", headers=H)
    assert r.status_code == 200, r.text
    return r.json()["resumen"]


def confirmar(api, codigo) -> dict:
    return api.post(f"/api/agente/compra/{codigo}/confirmar", headers=H, json={}).json()


def correo_al_vendedor(api, codigo) -> str:
    assert confirmar(api, codigo)["ok"]
    s = salida(api, codigo, "Listo.")
    assert s["avisar_vendedor"] is True
    return s["correo"]["html"]


def test_el_correo_al_vendedor_dice_el_descuento_de_una_cotizacion_web_sin_cambios(api):
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    assert preparar(api, cot["codigo"])["items"][0]["regla"] == "Descuento 6 %"
    assert "$186.100</td><td>Descuento 6 %</td>" in correo_al_vendedor(api, cot["codigo"])


def test_una_linea_en_el_piso_sin_cambios_dice_descuento_ajustado(api, cfg_agente):
    conectar(cfg_agente, cfg_agente.database_url_admin).execute("UPDATE existencias SET costo_promedio_cop = 140000 WHERE sku = 'FR-102'")
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    assert preparar(api, cot["codigo"])["items"][0]["regla"] == "Descuento ajustado"
    assert "<td>Descuento ajustado</td>" in correo_al_vendedor(api, cot["codigo"])


@pytest.mark.parametrize("lista_nueva", [210_000, 187_000])
def test_si_la_lista_cambia_el_correo_no_llama_lista_al_precio_cotizado(api, cfg_agente, lista_nueva):
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    conectar(cfg_agente, cfg_agente.database_url_admin).execute("UPDATE productos SET precio_cop = ? WHERE sku = 'FR-102'", (lista_nueva,))
    assert preparar(api, cot["codigo"])["total"] == 558_300
    correo = correo_al_vendedor(api, cot["codigo"])
    assert "$186.100</td><td>Precio cotizado</td>" in correo and "Lista" not in correo


@pytest.mark.parametrize("lista_nueva", [198_000, 210_000])  # el precio calculado coincide con el guardado, o no
def test_una_regla_antigua_de_precio_minimo_no_sale_por_el_agente(api, cfg_agente, lista_nueva):
    admin = conectar(cfg_agente, cfg_agente.database_url_admin)
    admin.execute("UPDATE existencias SET costo_promedio_cop = 140000 WHERE sku = 'FR-102'")
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    admin.execute("UPDATE solicitud_items SET regla = 'Precio mínimo' WHERE solicitud_id = ?", (cot["id"],))
    admin.execute("UPDATE productos SET precio_cop = ? WHERE sku = 'FR-102'", (lista_nueva,))
    ver = api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H)
    assert ver.json()["items"][0]["regla"] == "Descuento ajustado" and "mínimo" not in ver.text
    assert preparar(api, cot["codigo"])["items"][0]["regla"] == "Descuento ajustado"
    assert "mínimo" not in correo_al_vendedor(api, cot["codigo"])


@pytest.mark.parametrize("vencimiento", ["now() - interval '5 hours'", "NULL"])
def test_una_cotizacion_que_vence_antes_del_si_se_prepara_otra_vez(api, cfg_agente, vencimiento):
    cot = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    assert preparar(api, cot["codigo"])["total"] == 188_100
    admin = conectar(cfg_agente, cfg_agente.database_url_admin)
    admin.execute("UPDATE productos SET precio_cop = 210000 WHERE sku = 'FR-102'")
    admin.execute(f"UPDATE solicitudes SET vigencia_hasta = {vencimiento} WHERE codigo = ?", (cot["codigo"],))
    r = confirmar(api, cot["codigo"])
    assert r["ok"] is False and "preparar_compra" in r["error"] and "total" in r["error"]
    assert admin.execute("SELECT COUNT(*) FROM vendedores WHERE ultima_asignacion IS NOT NULL").fetchone()[0] == 0
    s = salida(api, cot["codigo"], "Un momento.")
    assert s["avisar_vendedor"] is False and s["correo"] is None
    assert preparar(api, cot["codigo"])["total"] == 199_500
    assert "$199.500</td><td>Descuento 5 %</td>" in correo_al_vendedor(api, cot["codigo"])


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


# ---------- Agente de Make sin herramientas: contexto_json e intención en la salida (docs/make-agente.md) ----------

def turno(api, codigo, intencion, respuesta="Claro.", acciones="[]", wa=WA_1, **campos):
    """Un mensaje del cliente por /entrada y lo que Make envía a /salida: la respuesta estructurada de la IA."""
    global _n
    _n += 1
    mid = campos.pop("mensaje_id", f"wamid.t{_n}")
    mensaje(api, "mensaje del cliente", wa=wa, mensaje_id=mid)
    datos = {"mensaje_id": mid, "codigo": codigo, "respuesta": respuesta, "intencion": intencion,
             "acciones": acciones, "resumen_conversacion": "", "objeciones": ""} | campos
    r = api.post("/api/agente/salida", headers=H, data=datos)
    assert r.status_code == 200, r.text
    return r.json()


def estado(api, codigo):
    return api.get(f"/api/agente/cotizacion/{codigo}", headers=H).json()["estado_conversacion"]


TRES_FILTROS = '[{"tipo":"cambiar_cantidad","sku":"FI-601","cantidad":3}]'


def test_contexto_json_trae_todo_lo_que_el_agente_necesita_sin_datos_personales(api):
    cot = cotizacion(api)
    crudo = mensaje(api, cot["codigo"])["contexto_json"]
    ctx = json.loads(crudo)
    assert ctx["cliente"] == "Ana" and ctx["estado_conversacion"] == "abierta" and ctx["segmento"] == "Taller"
    assert ctx["total"] == cot["precio_total"] and [i["sku"] for i in ctx["items"]] == ["FI-601"]
    assert ctx["promociones"] == [] and "FR-102" in {a["sku"] for a in ctx["alternativas"]}
    assert not any(dato in crudo for dato in (WA_1, "taller@example.com", "Pérez"))


def test_el_agente_puede_citar_el_precio_de_una_alternativa_del_contexto(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    texto = "El disco FR-102 te queda en $188.100."
    assert turno(api, cot["codigo"], "consulta", texto)["texto_final"] == texto


def test_modificar_aplica_las_acciones_y_agrega_el_resumen_oficial(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "modificar", "¡Listo, tres filtros!", TRES_FILTROS)
    assert r["texto_final"].startswith("¡Listo, tres filtros!\n\nAsí queda tu cotización:")
    assert "3 × " in r["texto_final"] and "Total: $168.000" in r["texto_final"] and r["avisar_vendedor"] is False


def test_modificar_rechazado_no_deja_que_la_ia_diga_que_si_se_hizo(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "modificar", "¡Listo, ya las agregué!", '[{"tipo":"agregar","sku":"FR-101","cantidad":1}]')
    assert "ya las agregué" not in r["texto_final"] and "FR-101" in r["texto_final"]


@pytest.mark.parametrize("acciones", [
    "", "no es json", '{"tipo":"agregar"}', '[{"tipo":"cambiar_cantidad","sku":"FI-601","cantidad":3,"precio":1}]',
    '[{"tipo":"regalar","sku":"FI-601"}]', '[{"tipo":"cambiar_cantidad","sku":"FI-601","cantidad":999}]'])
def test_acciones_invalidas_no_cambian_nada_y_el_cliente_recibe_respuesta(api, acciones):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "modificar", "¡Listo, cambiado!", acciones)
    assert "cambiado" not in r["texto_final"] and "No pude" in r["texto_final"]
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["total"] == cot["precio_total"]


def test_las_acciones_solo_se_aplican_con_intencion_modificar(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "consulta", "Claro.", TRES_FILTROS)
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["total"] == cot["precio_total"]


def test_quiere_comprar_muestra_el_resumen_y_pregunta_sin_avisar_al_vendedor(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "quiere_comprar", "¡Tu compra ya quedó hecha!")
    assert r["texto_final"].startswith("Este es el resumen de tu compra:") and f"Total: {pesos(cot['precio_total'])}" in r["texto_final"]
    assert r["texto_final"].endswith("¿Confirmas la compra? Responde sí o no.")
    assert r["avisar_vendedor"] is False and estado(api, cot["codigo"]) == "confirmando"
    assert json.loads(mensaje(api, "sí")["contexto_json"])["estado_conversacion"] == "confirmando"


def test_confirma_compra_asigna_vendedor_avisa_y_lleva_el_resumen_de_la_ia(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    r = turno(api, cot["codigo"], "confirma_compra", "Perfecto, te llama Pedro.",
              resumen_conversacion="Quiere instalarlo hoy.", objeciones="Preguntó por garantía.")
    assert r["texto_final"].startswith("¡Listo! *Ana Vendedora* te va a llamar ") and "Pedro" not in r["texto_final"]
    assert r["avisar_vendedor"] is True and r["vendedor"]["correo"] == "ana.v@example.com"
    assert "Quiere instalarlo hoy." in r["correo"]["html"] and "Preguntó por garantía." in r["correo"]["html"]


@pytest.mark.parametrize("plazo, final", [("mañana desde las 7:30 a. m.", "mañana desde las 7:30 a. m."),
                                          ("en los próximos 15 minutos", "en los próximos 15 minutos.")])
def test_la_confirmacion_termina_en_un_solo_punto(api, monkeypatch, plazo, final):
    from app.agente import horario

    monkeypatch.setattr(horario, "texto_plazo", lambda momento, festivos: plazo)
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    assert turno(api, cot["codigo"], "confirma_compra")["texto_final"] == f"¡Listo! *Ana Vendedora* te va a llamar {final}"


def test_en_festivo_no_promete_llamar_hoy(api, cfg_agente):
    from app.agente import correo_vendedor, horario

    hoy = datetime.now(horario.BOGOTA).date()
    conectar(cfg_agente, cfg_agente.database_url_admin).execute(
        "INSERT INTO festivos (fecha, nombre) VALUES (?, 'Festivo de prueba') ON CONFLICT DO NOTHING", (hoy,))
    cot = cotizacion(api)
    assert mensaje(api, cot["codigo"])["contexto"]["en_horario"] is False
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    c = api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()
    llamar = datetime.fromisoformat(c["llamar_antes_de"])
    assert c["ok"] and llamar.date() > hoy and "15 minutos" not in c["plazo"]
    assert f"Llamar antes de las {correo_vendedor._hora(llamar)}" in salida(api, cot["codigo"], "Listo")["correo"]["html"]
    # El agente sin herramientas confirma y avisa en una sola petición: la misma promesa.
    otra = cotizacion(api, correo="otra@example.com")
    mensaje(api, otra["codigo"])
    turno(api, otra["codigo"], "quiere_comprar")
    r = turno(api, otra["codigo"], "confirma_compra")
    assert r["texto_final"] == f"¡Listo! *Beto Vendedor* te va a llamar {c['plazo']}"
    assert f"Llamar antes de las {correo_vendedor._hora(llamar)}" in r["correo"]["html"]


def test_sin_dias_habiles_la_compra_no_queda_a_medias(api, cfg_agente):
    """Sin una fecha que prometer, la compra no se confirma: se puede repetir cuando gerencia corrija los festivos."""
    from app.agente import horario

    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    preparar(api, cot["codigo"])
    hoy = datetime.now(horario.BOGOTA).date()
    admin = conectar(cfg_agente, cfg_agente.database_url_admin)
    admin.execute("INSERT INTO festivos (fecha, nombre) SELECT ?::date + n, 'Cierre' FROM generate_series(0, 40) n"
                  " ON CONFLICT DO NOTHING", (hoy,))
    with pytest.raises(RuntimeError, match="sin días hábiles"):
        api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={})
    assert estado(api, cot["codigo"]) == "confirmando"
    assert admin.execute("SELECT COUNT(*) FROM vendedores WHERE ultima_asignacion IS NOT NULL").fetchone()[0] == 0
    admin.execute("DELETE FROM festivos WHERE nombre = 'Cierre'")
    assert confirmar(api, cot["codigo"])["ok"] is True


def test_confirma_compra_sin_resumen_previo_pide_confirmar_en_vez_de_comprar(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "confirma_compra", "¡Compra hecha!")
    assert r["avisar_vendedor"] is False and "¡Compra hecha!" not in r["texto_final"]
    assert r["texto_final"].endswith("¿Confirmas la compra? Responde sí o no.")


@pytest.mark.parametrize("intencion", ["no_confirma", "consulta", "pide_humano", "algo_que_no_existe", ""])
def test_cualquier_otra_intencion_anula_la_confirmacion_pendiente(api, intencion):
    """El «sí» solo vale justo después del resumen: un «sí» a otra pregunta no puede cerrar la compra."""
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    turno(api, cot["codigo"], intencion, "Entiendo.")
    assert estado(api, cot["codigo"]) == "abierta"
    assert turno(api, cot["codigo"], "confirma_compra")["avisar_vendedor"] is False


def test_despues_de_confirmar_comprar_o_modificar_responde_con_el_vendedor(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    turno(api, cot["codigo"], "confirma_compra")
    for intencion in ("quiere_comprar", "confirma_compra"):
        r = turno(api, cot["codigo"], intencion)
        assert "ya está confirmada" in r["texto_final"] and "Ana Vendedora" in r["texto_final"] and not r["avisar_vendedor"]
    assert "ya no se puede modificar" in turno(api, cot["codigo"], "modificar", "¡Listo!", TRES_FILTROS)["texto_final"]
    turno(api, cot["codigo"], "consulta")
    assert estado(api, cot["codigo"]) == "compra_confirmada"


def test_sin_vendedores_activos_la_compra_queda_pendiente(api, cfg_agente):
    conectar(cfg_agente).execute("UPDATE vendedores SET activo = false")
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    r = turno(api, cot["codigo"], "confirma_compra", "¡Listo, ya te llaman!")
    assert r["avisar_vendedor"] is False and "ya te llaman" not in r["texto_final"] and "Dile al cliente" not in r["texto_final"]
    assert "quiero comprar" in r["texto_final"] and estado(api, cot["codigo"]) == "confirmando"


def test_monto_inventado_al_modificar_se_descarta_y_queda_marcado(api, cfg_agente):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "modificar", "Te queda en $1.000.", TRES_FILTROS)
    assert "$1.000." not in r["texto_final"] and "Total: $168.000" in r["texto_final"]
    assert conectar(cfg_agente).execute("SELECT COUNT(*) FROM mensajes_whatsapp WHERE requiere_revision").fetchone()[0] == 1


def test_reintento_de_make_no_agrega_dos_veces(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    agregar = '[{"tipo":"agregar","sku":"FI-601","cantidad":1}]'
    a = turno(api, cot["codigo"], "modificar", "Listo.", agregar, mensaje_id="wamid.reintento")
    b = turno(api, cot["codigo"], "modificar", "Listo.", agregar, mensaje_id="wamid.reintento")
    assert a == b and api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["items"][0]["cantidad"] == 2


def test_dos_salidas_iguales_a_la_vez_se_aplican_una_sola_vez(api, cfg_agente):
    """Make reintenta al vencer el tiempo de espera aunque el primer intento siga en curso (quizá en otro servidor)."""
    from concurrent.futures import ThreadPoolExecutor

    from app.agente import servicio

    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    bloqueo = conectar(cfg_agente)
    bloqueo.execute("BEGIN")
    bloqueo.execute("SELECT 1 FROM solicitudes WHERE codigo = ? FOR UPDATE", (cot["codigo"],))
    agregar = [{"tipo": "agregar", "sku": "FI-601", "cantidad": 1}]
    with ThreadPoolExecutor(2) as hilos:
        intentos = [hilos.submit(servicio.salida, conectar(cfg_agente), cfg_agente, "wamid.doble", cot["codigo"], "Listo.",
                                 "modificar", agregar) for _ in range(2)]
        time.sleep(1)
        assert not any(i.done() for i in intentos)  # los dos esperan el bloqueo
        bloqueo.execute("COMMIT")
        textos = {i.result(20)["texto_final"] for i in intentos}
    assert len(textos) == 1
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["items"][0]["cantidad"] == 2


def test_una_falla_a_mitad_de_la_salida_no_deja_el_carrito_cambiado(api, cfg_agente, monkeypatch):
    from app.agente import servicio

    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    monkeypatch.setattr(servicio, "_lineas_oficiales", lambda vista: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        turno(api, cot["codigo"], "modificar", "Listo.", TRES_FILTROS)
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["total"] == cot["precio_total"]


def test_salida_con_intencion_exige_cotizacion_vinculada(api):
    otra = cotizacion(api, correo="otro@example.com")
    r = api.post("/api/agente/salida", headers=H, data={"mensaje_id": "wamid.x", "codigo": otra["codigo"], "respuesta": "Hola",
                                                        "intencion": "quiere_comprar"})
    assert r.status_code == 409


def test_modificar_sin_acciones_muestra_que_la_cotizacion_sigue_igual(api):
    """La IA pregunta qué quiere el cliente… o afirma un cambio que no hizo: el cliente siempre ve su cotización real."""
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    r = turno(api, cot["codigo"], "modificar", "¡Listo, ya quedaron 3 filtros!", "[]")
    assert "Tu cotización sigue así:\n• 1 × " in r["texto_final"] and r["texto_final"].endswith(f"Total: {pesos(cot['precio_total'])}")


def test_un_si_escrito_antes_de_ver_el_resumen_no_compra(api):
    """Dos mensajes seguidos: el segundo entra antes de que la API responda el primero."""
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    mensaje(api, "quiero comprar", mensaje_id="wamid.q1")
    mensaje(api, "sí, quiero llevarlo", mensaje_id="wamid.q2")
    turno(api, cot["codigo"], "quiere_comprar", mensaje_id="wamid.q1")
    r = turno(api, cot["codigo"], "confirma_compra", mensaje_id="wamid.q2")
    assert r["avisar_vendedor"] is False and r["texto_final"].endswith("¿Confirmas la compra? Responde sí o no.")
    assert turno(api, cot["codigo"], "confirma_compra")["avisar_vendedor"] is True  # el «sí» al resumen sí compra


def test_si_falla_el_contexto_el_reintento_de_entrada_no_es_duplicado(api, monkeypatch):
    from app.agente import servicio

    cot = cotizacion(api)
    with monkeypatch.context() as m:
        m.setattr(servicio, "_contexto_json", lambda *a: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            mensaje(api, cot["codigo"], mensaje_id="wamid.falla")
    assert mensaje(api, cot["codigo"], mensaje_id="wamid.falla")["modo"] == "conversacion"


def test_resumen_muy_largo_de_la_ia_no_impide_la_compra(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    assert turno(api, cot["codigo"], "confirma_compra", resumen_conversacion="x" * 5000, objeciones="y" * 5000)["avisar_vendedor"] is True


def test_con_dos_cotizaciones_el_si_no_compra_una_distinta_de_la_del_ultimo_resumen(api):
    a = cotizacion(api)["codigo"]
    b = cotizacion(api, items=[{"sku": "FR-102", "cantidad": 1}])["codigo"]
    mensaje(api, a)
    mensaje(api, b)
    turno(api, b, "quiere_comprar")  # resumen de B
    mensaje(api, f"mejor quiero comprar la {a}", mensaje_id="wamid.a")
    assert "Filtro de aire" in turno(api, a, "quiere_comprar", mensaje_id="wamid.a")["texto_final"]  # último resumen: A
    assert mensaje(api, "sí", mensaje_id="wamid.si")["codigo"] == b  # sin código: la última vinculada
    r = turno(api, b, "confirma_compra", mensaje_id="wamid.si")
    assert r["avisar_vendedor"] is False and "Disco de freno" in r["texto_final"]  # muestra el resumen de B y pregunta
    assert turno(api, b, "confirma_compra")["avisar_vendedor"] is True


def test_dos_entradas_iguales_a_la_vez_una_es_duplicado(api, cfg_agente):
    from concurrent.futures import ThreadPoolExecutor

    from app.agente import servicio

    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    otra = conectar(cfg_agente)  # la primera entrada, todavía sin confirmar
    otra.execute("BEGIN")
    otra.execute("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, mensaje_meta_id, texto, creado_en)"
                 " VALUES (?, ?, 'cliente', 'wamid.par', 'hola', ?)", (cot["id"], WA_1, ahora()))
    with ThreadPoolExecutor(1) as hilo:
        segunda = hilo.submit(servicio.entrada, conectar(cfg_agente), cfg_agente, WA_1, "Ana", "wamid.par", "hola")
        time.sleep(1)
        assert not segunda.done()  # espera a la primera
        otra.execute("COMMIT")
        assert segunda.result(20) == {"modo": "duplicado"}


# ---------- Agente sin herramientas con tramos de volumen y vigencia ----------

DISCO = [{"sku": "FR-102", "cantidad": 1}]


def cambiar_lista(cfg_agente, precio):
    conectar(cfg_agente, cfg_agente.database_url_admin).execute("UPDATE productos SET precio_cop = ? WHERE sku = 'FR-102'", (precio,))


def vencer(cfg_agente, codigo):
    conectar(cfg_agente, cfg_agente.database_url_admin).execute(
        "UPDATE solicitudes SET vigencia_hasta = now() - interval '1 hour' WHERE codigo = ?", (codigo,))


def test_un_si_a_una_cotizacion_vencida_muestra_el_total_actualizado_y_pide_confirmar_otra_vez(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    assert "Total: $188.100" in turno(api, cot["codigo"], "quiere_comprar")["texto_final"]
    cambiar_lista(cfg_agente, 210_000)
    vencer(cfg_agente, cot["codigo"])
    r = turno(api, cot["codigo"], "confirma_compra", "¡Compra hecha!")
    assert r["texto_final"].startswith("Tu cotización venció; este es el total actualizado.\n\nEste es el resumen de tu compra:")
    assert "Total: $199.500" in r["texto_final"] and r["texto_final"].endswith("¿Confirmas la compra? Responde sí o no.")
    assert r["avisar_vendedor"] is False and "asesor" not in r["texto_final"]
    r = turno(api, cot["codigo"], "confirma_compra")
    assert r["avisar_vendedor"] is True and "$199.500" in r["correo"]["html"]


def test_quiere_comprar_con_la_cotizacion_vencida_tambien_avisa_que_el_total_cambio(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    cambiar_lista(cfg_agente, 210_000)
    vencer(cfg_agente, cot["codigo"])
    texto = turno(api, cot["codigo"], "quiere_comprar")["texto_final"]
    assert texto.startswith("Tu cotización venció;") and "Total: $199.500" in texto


def test_quiere_comprar_con_la_cotizacion_vigente_muestra_los_precios_conservados(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    cambiar_lista(cfg_agente, 210_000)
    texto = turno(api, cot["codigo"], "quiere_comprar")["texto_final"]
    assert texto.startswith("Este es el resumen de tu compra:") and "Total: $188.100" in texto
    r = turno(api, cot["codigo"], "confirma_compra")
    assert r["avisar_vendedor"] is True and "$188.100" in r["correo"]["html"]


@pytest.mark.parametrize("campos", [
    {"respuesta": "Te queda en $1.000."}, {"respuesta": "Tienes 50 % de descuento."},
    {"respuesta": "Te queda en $1.000.", "intencion": "consulta"}, {"respuesta": "¿Qué cambio?", "intencion": "modificar", "acciones": "[]"}])
def test_una_cotizacion_sin_precios_responde_que_un_asesor_la_revisa(api, campos):
    cot = cotizacion(api, items=[{"sku": "FR-101", "cantidad": 1}])  # pastillas de Mazda en un Logan: la revisa un asesor
    assert mensaje(api, cot["codigo"])["modo"] == "respuesta_fija"  # queda vinculada y sin precios
    r = api.post("/api/agente/salida", headers=H, data={"mensaje_id": "wamid.sp", "codigo": cot["codigo"]} | campos)
    assert r.status_code == 200
    texto = r.json()["texto_final"]
    assert f"Un asesor está revisando tu cotización {cot['codigo']}" in texto
    assert "$" not in texto and "%" not in texto and "None" not in texto and "quieres comprarla" not in texto


def test_el_contexto_conserva_oficial_el_descuento_del_pedido_aunque_traiga_alternativas(api, cfg_agente):
    cot = cotizacion(api, items=TRES)
    ctx = json.loads(mensaje(api, cot["codigo"])["contexto_json"])
    assert ctx["items"][0]["regla"] == "Descuento 6 %" and ctx["alternativas"]
    # Se lee de la base: la salida volvería a calcular la lista y taparía un error del contexto.
    pct = conectar(cfg_agente).execute("SELECT pct_oficiales FROM conversaciones_whatsapp WHERE solicitud_id = ?", (cot["id"],)).fetchone()[0]
    assert json.loads(pct) == [6]
    assert turno(api, cot["codigo"], "consulta", "Tienes 6 % de descuento.")["texto_final"] == "Tienes 6 % de descuento."


def test_modificar_por_intencion_actualiza_el_tramo_que_ve_el_cliente(api):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    cantidad = lambda n: f'[{{"tipo":"cambiar_cantidad","sku":"FR-102","cantidad":{n}}}]'  # noqa: E731
    sube = turno(api, cot["codigo"], "modificar", "Con 3 tienes 6 % de descuento.", cantidad(3))["texto_final"]
    assert sube.startswith("Con 3 tienes 6 % de descuento.\n\nAsí queda tu cotización:") and sube.endswith("Total: $558.300")
    baja = turno(api, cot["codigo"], "modificar", "Conservas el 6 % de descuento.", cantidad(1))["texto_final"]
    assert "6 %" not in baja and baja.endswith("Total: $188.100")


def disco(cantidad) -> str:
    return json.dumps([{"tipo": "cambiar_cantidad", "sku": "FR-102", "cantidad": cantidad}])


def test_al_modificar_no_queda_un_precio_viejo_junto_al_total_nuevo(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    texto = turno(api, cot["codigo"], "modificar", "Listo, 3 discos a $188.100 cada uno.", disco(3))["texto_final"]
    assert "188.100" not in texto and texto.startswith("Así queda tu cotización:") and texto.endswith("Total: $558.300")
    assert conectar(cfg_agente).execute("SELECT COUNT(*) FROM mensajes_whatsapp WHERE requiere_revision").fetchone()[0] == 1


def test_al_modificar_una_cotizacion_vencida_se_avisa_y_no_queda_el_precio_viejo(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    cambiar_lista(cfg_agente, 210_000)
    vencer(cfg_agente, cot["codigo"])
    texto = turno(api, cot["codigo"], "modificar", "Claro, 2 discos a $188.100 cada uno.", disco(2))["texto_final"]
    assert "188.100" not in texto and texto.endswith("Total: $399.000")
    assert texto.startswith("Tu cotización venció; este es el total actualizado.\n\nAsí queda tu cotización:")


def test_al_modificar_sin_cambios_una_cotizacion_vencida_no_se_anuncia_un_total_nuevo(api, cfg_agente):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    vencer(cfg_agente, cot["codigo"])
    assert "venció" not in turno(api, cot["codigo"], "modificar", "Listo.", disco(50))["texto_final"]  # se rechaza: no hay 50


@pytest.mark.parametrize("monto", ["$186.100 cada uno", "$558.300 en total", "$198.000 de lista"])
def test_al_modificar_se_conserva_el_texto_con_montos_de_hoy(api, monto):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    texto = turno(api, cot["codigo"], "modificar", f"Listo, 3 discos: {monto}.", disco(3))["texto_final"]
    assert texto.startswith(f"Listo, 3 discos: {monto}.\n\nAsí queda tu cotización:")


def test_al_preguntar_que_cambiar_se_puede_citar_el_precio_de_una_alternativa(api):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    texto = turno(api, cot["codigo"], "modificar", "¿Agrego el disco FR-102 de $188.100?", "[]")["texto_final"]
    assert texto.startswith("¿Agrego el disco FR-102 de $188.100?\n\nTu cotización sigue así:")


@pytest.mark.parametrize("intencion", [None, "consulta"])
def test_una_cotizacion_sin_precios_no_muestra_el_precio_de_lista(api, intencion):
    cot = cotizacion(api, items=[{"sku": "FR-101", "cantidad": 1}])
    mensaje(api, cot["codigo"])
    datos = {"mensaje_id": "wamid.lista", "codigo": cot["codigo"], "respuesta": "Cuesta $128.000."} | ({"intencion": intencion} if intencion else {})
    texto = api.post("/api/agente/salida", headers=H, data=datos).json()["texto_final"]
    assert texto == f"Un asesor está revisando tu cotización {cot['codigo']} y te responde pronto."


def test_agente_no_ofrece_lo_apartado(api, cfg_agente):
    # Todas las unidades de FI-601 las tiene otro pedido.
    otro = cotizacion(api, correo="otro@example.com", items=[{"sku": "FI-601", "cantidad": 15}])
    con_filtro = cotizacion(api)  # las cotizaciones se arman antes: con el pedido ya apartado, FI-601 iría a la bandeja
    con_disco = cotizacion(api, correo="disco@example.com", items=[{"sku": "FR-102", "cantidad": 1}])
    conn = conectar(cfg_agente)
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                 " VALUES (?, 'recoger', '3001112233', 100000, now(), now() + interval '1 day', '{\"FI-601\": \"Filtro\"}')", (otro["id"],))
    # Carrito con FI-601: sus unidades no se muestran como disponibles y no se pueden agregar más.
    ctx = json.loads(mensaje(api, con_filtro["codigo"])["contexto_json"])
    assert [i["existencias"] for i in ctx["items"] if i["sku"] == "FI-601"] == [0]
    r = api.post(f"/api/agente/carrito/{con_filtro['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "agregar", "sku": "FI-601", "cantidad": 1}]}).json()
    assert not r["ok"] and "FI-601: solo hay 0 unidades" in r["rechazos"][0]
    # Carrito con otra referencia: FI-601 no sale entre las alternativas, ni en el contexto ni en la consulta.
    ctx = json.loads(mensaje(api, con_disco["codigo"], wa=WA_2)["contexto_json"])
    assert "FI-601" not in {a["sku"] for a in ctx["alternativas"]}
    alt = api.get(f"/api/agente/alternativas/{con_disco['codigo']}", headers=H).json()
    assert "FI-601" not in {a["sku"] for a in alt["alternativas"]}
    # Agente de Make: la intención "modificar" tampoco puede agregarlas.
    antes = api.get(f"/api/agente/cotizacion/{con_disco['codigo']}", headers=H).json()["total"]
    t = turno(api, con_disco["codigo"], "modificar", "¡Listo, ya lo agregué!",
              '[{"tipo":"agregar","sku":"FI-601","cantidad":1}]', wa=WA_2)
    assert "ya lo agregué" not in t["texto_final"] and "FI-601" in t["texto_final"]
    assert api.get(f"/api/agente/cotizacion/{con_disco['codigo']}", headers=H).json()["total"] == antes


def _apartar(cfg_agente, sid):
    conn = conectar(cfg_agente)
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                 " VALUES (?, 'recoger', '3001112233', 100000, now(), now() + interval '1 day', '{\"FI-601\": \"Filtro\"}')", (sid,))


def test_el_cliente_ve_como_disponibles_sus_propias_unidades_apartadas(api, cfg_agente):
    propia = cotizacion(api, items=[{"sku": "FI-601", "cantidad": 15}])
    ajena = cotizacion(api, correo="ajena@example.com")
    _apartar(cfg_agente, propia["id"])
    mensaje(api, propia["codigo"])
    mensaje(api, ajena["codigo"], wa=WA_2)
    ver = lambda cot: api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["items"][0]["existencias"]
    assert ver(propia) == 15 and ver(ajena) == 0
    assert isinstance(ver(propia), int)
    for cot, wa, esperado in ((propia, WA_1, 15), (ajena, WA_2, 0)):
        ctx = json.loads(mensaje(api, cot["codigo"], wa=wa)["contexto_json"])
        assert [i["existencias"] for i in ctx["items"]] == [esperado]


def test_modificar_carrito_con_pedido_web_propio_se_rechaza(api, cfg_agente):
    """Antes de RP-07 el agente podía cambiar una cotización con pedido (sus propias unidades contaban como suyas)."""
    propia = cotizacion(api, items=[{"sku": "FI-601", "cantidad": 15}])
    _apartar(cfg_agente, propia["id"])
    mensaje(api, propia["codigo"])
    r = api.post(f"/api/agente/carrito/{propia['codigo']}", headers=H,
                 json={"acciones": [{"tipo": "cambiar_cantidad", "sku": "FI-601", "cantidad": 14}]})
    assert r.status_code == 409 and "por la web" in r.json()["error"]["mensaje"], r.text
    assert api.get(f"/api/agente/cotizacion/{propia['codigo']}", headers=H).json()["items"][0]["cantidad"] == 15


# ---------- Una cotización se compra por un solo canal (RP-07) ----------

ENTREGA = {"telefono": "3157778899", "direccion": "Carrera 43A # 5-15", "notas": "Portería azul"}


def pedido_web(api, cot, **cambios):
    datos = {"entrega": "domicilio", "municipio": "Medellín", "total_esperado": cot["precio_total"], "acepta_datos": True}
    return api.post("/api/pedido", headers={"X-Cotizacion-Token": cot["pedido_url"].split("#")[1]}, json=datos | ENTREGA | cambios)


def herramienta(api, codigo, nombre):
    if nombre == "carrito":
        return api.post(f"/api/agente/carrito/{codigo}", headers=H, json={"acciones": json.loads(TRES_FILTROS)})
    return api.post(f"/api/agente/compra/{codigo}/{nombre}", headers=H, json={})


def sin_compra(cfg_agente, cot):
    """Ni compra confirmada, ni vendedor asignado, ni turno gastado, ni evento."""
    conn = conectar(cfg_agente)
    w = conn.execute("SELECT estado, vendedor_id, compra_solicitada_en FROM conversaciones_whatsapp WHERE solicitud_id = ?", (cot["id"],)).fetchone()
    assert w["estado"] != "compra_confirmada" and w["vendedor_id"] is None and w["compra_solicitada_en"] is None
    assert conn.execute("SELECT COUNT(*) FROM vendedores WHERE ultima_asignacion IS NOT NULL").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'compra_whatsapp'").fetchone()[0] == 0


@pytest.fixture
def llamadas(monkeypatch):
    """Qué función de compra atendió cada turno: preparar y confirmar rechazan con el mismo texto, y aquí importa cuál fue."""
    from app.agente import servicio

    nombres = []
    for nombre in ("modificar_carrito", "preparar_compra", "confirmar_compra"):
        def espia(*a, _nombre=nombre, _real=getattr(servicio, nombre)):
            nombres.append(_nombre)
            return _real(*a)
        monkeypatch.setattr(servicio, nombre, espia)
    return nombres


NO_DISPONIBLE = "La cotización no está disponible para compra; un asesor la revisa."
YA_PEDIDA = "Ya recibimos tu pedido por la web; un asesor te contacta para confirmarlo."


@pytest.mark.parametrize("preparada", [False, True])
def test_pedido_web_y_whatsapp_se_excluyen(api, cfg_agente, preparada):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    if preparada:  # la conversación quedó en «confirmando» antes del pedido
        assert herramienta(api, cot["codigo"], "preparar").status_code == 200
    assert pedido_web(api, cot).status_code == 201
    ver = lambda: api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()
    conectar(cfg_agente).execute("UPDATE solicitudes SET vigencia_hasta = now() + interval '2 hours' WHERE solicitud_id = ?", (cot["id"],))
    antes = ver()
    for nombre in ("carrito", "preparar", "confirmar"):
        r = herramienta(api, cot["codigo"], nombre)
        assert r.status_code == 409 and r.json()["error"]["mensaje"] == YA_PEDIDA, nombre
    sin_compra(cfg_agente, cot)
    assert ver() == antes  # ni el carrito, ni el total, ni la vigencia


def test_comprada_por_whatsapp_no_se_pide_en_la_web(api, cfg_agente):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    herramienta(api, cot["codigo"], "preparar")
    assert herramienta(api, cot["codigo"], "confirmar").json()["ok"] is True
    r = pedido_web(api, cot)
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == "Ya confirmó esta compra por WhatsApp."
    vista = api.get("/api/pedido", headers={"X-Cotizacion-Token": cot["pedido_url"].split("#")[1]}).json()
    assert vista["motivo"] == "whatsapp" and "pedido" not in vista


@pytest.mark.parametrize("preparada", [False, True])
@pytest.mark.parametrize("intencion", ["modificar", "quiere_comprar", "confirma_compra"])
def test_con_pedido_web_la_intencion_no_compra_ni_modifica(api, cfg_agente, llamadas, intencion, preparada):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    if preparada:
        turno(api, cot["codigo"], "quiere_comprar")
    assert pedido_web(api, cot).status_code == 201
    r = turno(api, cot["codigo"], intencion, "¡Listo, ya quedó!", TRES_FILTROS)
    assert r["texto_final"] == YA_PEDIDA and r["avisar_vendedor"] is False
    # Con el resumen ya mostrado, el «sí» llega a confirmar_compra: lo frena el pedido, no la falta de resumen.
    assert llamadas[-1] == ("modificar_carrito" if intencion == "modificar" else
                            "confirmar_compra" if intencion == "confirma_compra" and preparada else "preparar_compra")
    sin_compra(cfg_agente, cot)
    assert api.get(f"/api/agente/cotizacion/{cot['codigo']}", headers=H).json()["items"][0]["cantidad"] == 1


@pytest.mark.parametrize("funcion", ["modificar_carrito", "preparar_compra", "confirmar_compra"])
def test_el_agente_ve_el_pedido_que_entro_mientras_esperaba(api, cfg_agente, funcion):
    """El pedido se comprueba después de bloquear la cotización, no con la foto de antes."""
    from concurrent.futures import ThreadPoolExecutor

    from app.agente import servicio

    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    herramienta(api, cot["codigo"], "preparar")
    extra = {"modificar_carrito": (json.loads(TRES_FILTROS),), "preparar_compra": (), "confirmar_compra": (None, None)}[funcion]
    web = conectar(cfg_agente)
    web.execute("BEGIN")
    web.execute("SELECT 1 FROM solicitudes WHERE codigo = ? FOR UPDATE", (cot["codigo"],))
    web.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                " VALUES (?, 'recoger', '3157778899', 56000, now(), now() + interval '1 day', '{\"FI-601\": \"Filtro\"}')", (cot["id"],))
    with ThreadPoolExecutor(1) as hilo:
        intento = hilo.submit(getattr(servicio, funcion), conectar(cfg_agente), cfg_agente, cot["codigo"], *extra)
        with pytest.raises(TimeoutError):
            intento.result(1)
        web.execute("COMMIT")
        with pytest.raises(servicio.Rechazo, match="por la web"):
            intento.result(20)
    sin_compra(cfg_agente, cot)


def test_una_cotizacion_cerrada_con_pedido_conserva_su_mensaje(api):
    """Un pedido cancelado no se anuncia como recibido."""
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    assert pedido_web(api, cot).status_code == 201
    h = entrar(api, "asesor1")
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201
    for nombre, texto in (("carrito", "ya no se puede modificar"), ("preparar", NO_DISPONIBLE), ("confirmar", NO_DISPONIBLE)):
        r = herramienta(api, cot["codigo"], nombre)
        assert r.status_code == 409 and texto in r.json()["error"]["mensaje"], (nombre, r.text)


def cerrar(api, cot, resultado):
    h = entrar(api, "asesor1")
    r = api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h,
                 json={"resultado": resultado, "motivo": "Precio" if resultado == "perdida" else None})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("con_pedido", [False, True])
@pytest.mark.parametrize("resultado", ["ganada", "perdida"])
def test_una_cotizacion_cerrada_no_se_confirma_con_herramientas(api, cfg_agente, resultado, con_pedido):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    assert herramienta(api, cot["codigo"], "preparar").status_code == 200
    if con_pedido:
        assert pedido_web(api, cot).status_code == 201
    cerrar(api, cot, resultado)
    r = herramienta(api, cot["codigo"], "confirmar")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == NO_DISPONIBLE, r.text
    assert salida(api, cot["codigo"], "Listo.")["avisar_vendedor"] is False
    sin_compra(cfg_agente, cot)


@pytest.mark.parametrize("con_pedido", [False, True])
@pytest.mark.parametrize("resultado", ["ganada", "perdida"])
def test_un_si_que_entro_justo_antes_del_cierre_no_compra(api, cfg_agente, llamadas, resultado, con_pedido):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    if con_pedido:
        assert pedido_web(api, cot).status_code == 201
    assert mensaje(api, "sí", mensaje_id="wamid.cierre")["modo"] == "conversacion"  # entra con la cotización abierta
    cerrar(api, cot, resultado)
    r = turno(api, cot["codigo"], "confirma_compra", "¡Compra hecha!", mensaje_id="wamid.cierre")
    assert llamadas[-1] == "confirmar_compra"
    assert r["texto_final"] == NO_DISPONIBLE and r["avisar_vendedor"] is False and r["vendedor"] is None
    sin_compra(cfg_agente, cot)


@pytest.mark.parametrize("acciones", ["[]", "", "no es json"])
def test_modificar_sin_acciones_con_pedido_web_dice_que_ya_se_recibio(api, acciones):
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    assert pedido_web(api, cot).status_code == 201
    assert turno(api, cot["codigo"], "modificar", "¡Listo, ya quedó!", acciones)["texto_final"] == YA_PEDIDA


def test_el_contexto_dice_si_hay_pedido_web_y_el_resumen_no_invita_a_comprar(api):
    cot = cotizacion(api)
    assert json.loads(mensaje(api, cot["codigo"])["contexto_json"])["pedido_web"] is False
    inventado = "Te queda en $1.000."
    assert turno(api, cot["codigo"], "consulta", inventado)["texto_final"].endswith("¿Te ayudo con algo más o quieres comprarla?")
    assert pedido_web(api, cot).status_code == 201
    assert json.loads(mensaje(api, "hola")["contexto_json"])["pedido_web"] is True
    for texto in (turno(api, cot["codigo"], "consulta", inventado)["texto_final"], salida(api, cot["codigo"], inventado)["texto_final"]):
        assert "valores oficiales" in texto and pesos(cot["precio_total"]) in texto and "comprar" not in texto


def test_los_datos_de_entrega_no_llegan_al_agente(api):
    """SR-33: ni al contexto de la IA ni a ninguna respuesta de /api/agente."""
    cot, vecina = cotizacion(api), cotizacion(api, correo="vecina@example.com")
    mensaje(api, cot["codigo"])
    assert pedido_web(api, cot).status_code == 201
    entrada = mensaje(api, "¿Qué pasó con mi pedido?")
    assert entrada["modo"] == "conversacion" and json.loads(entrada["contexto_json"])["codigo"] == cot["codigo"]
    salidas = [json.dumps(entrada, ensure_ascii=False), entrada["contexto_json"],
               json.dumps(mensaje(api, vecina["codigo"], wa=WA_2), ensure_ascii=False)]
    for codigo, wa in ((cot["codigo"], WA_1), (vecina["codigo"], WA_2)):  # la vecina sí compra: su correo al vendedor tampoco los lleva
        salidas += [api.get(f"/api/agente/{ruta}/{codigo}", headers=H).text for ruta in ("cotizacion", "alternativas")]
        salidas += [herramienta(api, codigo, n).text for n in ("carrito", "preparar", "confirmar")]
        salidas += [json.dumps(turno(api, codigo, i, "Claro.", TRES_FILTROS, wa=wa), ensure_ascii=False)
                    for i in ("consulta", "modificar", "quiere_comprar", "confirma_compra", "")]
    assert any('"html"' in t for t in salidas)
    assert not [(d, t) for t in salidas for d in ENTREGA.values() if d in t]


@pytest.mark.parametrize("resultado", [{"resultado": "ganada"}, {"resultado": "perdida", "motivo": "Precio"}])
def test_los_datos_de_entrega_no_salen_con_la_conversacion(api, resultado):
    """SR-33 y SR-26: gerencia lee el chat de una solicitud con pedido web sin los datos de entrega, y cerrada no lee nada."""
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    assert pedido_web(api, cot).status_code == 201
    mensaje(api, "¿Qué pasó con mi pedido?", mensaje_id="wamid.pedido")
    assert turno(api, cot["codigo"], "quiere_comprar", mensaje_id="wamid.pedido")["texto_final"] == YA_PEDIDA
    h = entrar(api, "gerente1")
    ruta = f"/api/solicitudes/{cot['id']}/conversacion"
    r = api.get(ruta)
    assert r.status_code == 200 and [m["rol"] for m in r.json()["mensajes"]] == ["cliente", "cliente", "agente"]
    assert not [d for d in ENTREGA.values() if d in r.text]
    fila = api.get("/api/bandeja", params={"estado": "abiertas"}).json()[0]
    assert fila["tiene_conversacion"] == 1 and fila["pedido"]["telefono"] == ENTREGA["telefono"]
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json=resultado).status_code == 201
    assert api.get(ruta).status_code == 409
    fila = api.get("/api/bandeja", params={"estado": "cerradas"}).json()[0]
    assert fila["tiene_conversacion"] == 0 and fila["pedido"] is None and fila["correo"] is None


# ---------- BR-18: WhatsApp no confirma lo que ya no hay ----------

def perder(cfg_agente, unidades, sku="FI-601"):
    conectar(cfg_agente).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES (?, 'garantia', ?, 'prueba')", (sku, -unidades))


TRES_FI601 = [{"sku": "FI-601", "cantidad": 3}]
QUEDAN_2 = "Ya no tenemos unidades suficientes: de Filtro de aire quedan 2. ¿Quieres cambiar la cantidad?"


def test_preparar_sin_unidades_se_rechaza(api, cfg_agente):
    cot = cotizacion(api, items=TRES_FI601)
    mensaje(api, cot["codigo"])
    assert herramienta(api, cot["codigo"], "preparar").status_code == 200  # con unidades sí, y queda en «confirmando»
    perder(cfg_agente, 13)  # quedan 2
    r = herramienta(api, cot["codigo"], "preparar")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == QUEDAN_2
    assert estado(api, cot["codigo"]) == "abierta"
    assert herramienta(api, cot["codigo"], "confirmar").json()["ok"] is False
    sin_compra(cfg_agente, cot)


def test_confirmar_sin_unidades_se_rechaza_y_no_asigna_vendedor(api, cfg_agente):
    cot = cotizacion(api, items=TRES_FI601)
    mensaje(api, cot["codigo"])
    herramienta(api, cot["codigo"], "preparar")
    perder(cfg_agente, 13)
    r = herramienta(api, cot["codigo"], "confirmar")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == QUEDAN_2
    assert estado(api, cot["codigo"]) == "abierta"
    perder(cfg_agente, -13)  # aunque vuelvan las unidades, hace falta otro resumen
    assert herramienta(api, cot["codigo"], "confirmar").json()["ok"] is False
    sin_compra(cfg_agente, cot)
    assert herramienta(api, cot["codigo"], "preparar").status_code == 200
    assert herramienta(api, cot["codigo"], "confirmar").json()["ok"] is True


def test_quiere_comprar_sin_unidades_explica_y_no_pregunta(api, cfg_agente):
    cot = cotizacion(api, items=TRES_FI601)
    mensaje(api, cot["codigo"])
    perder(cfg_agente, 13)
    r = turno(api, cot["codigo"], "quiere_comprar", "¡Claro, hay de sobra!")
    assert r["texto_final"] == QUEDAN_2 and r["avisar_vendedor"] is False and estado(api, cot["codigo"]) == "abierta"
    assert turno(api, cot["codigo"], "confirma_compra", "¡Listo!")["texto_final"] == QUEDAN_2
    sin_compra(cfg_agente, cot)


def test_unidades_perdidas_entre_el_resumen_y_el_si(api, cfg_agente, llamadas):
    cot = cotizacion(api, items=TRES_FI601)
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    perder(cfg_agente, 13)
    r = turno(api, cot["codigo"], "confirma_compra", "¡Listo!", mensaje_id="wamid.si")
    assert r["texto_final"] == QUEDAN_2 and r["avisar_vendedor"] is False and estado(api, cot["codigo"]) == "abierta"
    assert llamadas == ["preparar_compra", "confirmar_compra"]  # lo frenó la revisión de unidades al confirmar
    assert turno(api, cot["codigo"], "confirma_compra", mensaje_id="wamid.si")["texto_final"] == QUEDAN_2  # reintento de Make
    perder(cfg_agente, -13)
    otro_si = turno(api, cot["codigo"], "confirma_compra")  # un «sí» posterior vuelve a mostrar el resumen: no compra
    assert otro_si["texto_final"].endswith("¿Confirmas la compra? Responde sí o no.") and otro_si["avisar_vendedor"] is False
    sin_compra(cfg_agente, cot)
    assert turno(api, cot["codigo"], "confirma_compra")["avisar_vendedor"] is True


def test_un_si_escrito_antes_del_resumen_tampoco_compra_sin_unidades(api, cfg_agente, llamadas):
    """El «sí» adelantado vuelve a preparar la compra: también ahí se revisan las unidades y se anula la confirmación."""
    cot = cotizacion(api, items=TRES_FI601)
    mensaje(api, cot["codigo"])
    mensaje(api, "quiero comprar", mensaje_id="wamid.u1")
    mensaje(api, "sí", mensaje_id="wamid.u2")
    turno(api, cot["codigo"], "quiere_comprar", mensaje_id="wamid.u1")
    perder(cfg_agente, 13)
    assert turno(api, cot["codigo"], "confirma_compra", mensaje_id="wamid.u2")["texto_final"] == QUEDAN_2
    assert llamadas == ["preparar_compra", "preparar_compra"] and estado(api, cot["codigo"]) == "abierta"
    sin_compra(cfg_agente, cot)


def test_unidades_apartadas_por_un_pedido_web_no_se_compran_por_whatsapp(api, cfg_agente, llamadas):
    cot = cotizacion(api, items=TRES_FI601)
    otra = cotizacion(api, correo="otra@example.com", items=[{"sku": "FI-601", "cantidad": 14}])
    mensaje(api, cot["codigo"])
    turno(api, cot["codigo"], "quiere_comprar")
    assert pedido_web(api, otra).status_code == 201
    r = turno(api, cot["codigo"], "confirma_compra")
    assert r["texto_final"] == "Ya no tenemos unidades suficientes: de Filtro de aire queda 1. ¿Quieres cambiar la cantidad?"
    assert llamadas == ["preparar_compra", "confirmar_compra"]
    assert estado(api, cot["codigo"]) == "abierta"
    sin_compra(cfg_agente, cot)


def test_mensaje_cuando_no_queda_ninguna_o_faltan_varios(api, cfg_agente):
    cot = cotizacion(api, items=[{"sku": "FI-601", "cantidad": 3}, {"sku": "FR-102", "cantidad": 2}])
    mensaje(api, cot["codigo"])
    perder(cfg_agente, 15)
    texto = lambda: herramienta(api, cot["codigo"], "preparar").json()["error"]["mensaje"]
    assert texto() == "Ya no tenemos unidades suficientes: de Filtro de aire no queda ninguna. ¿Buscamos otra opción?"
    perder(cfg_agente, 8, "FR-102")  # tenía 9
    disco = nombre_de(cfg_agente, "FR-102")
    assert texto() == f"Ya no tenemos unidades suficientes: de Filtro de aire no queda ninguna; de {disco} queda 1. ¿Buscamos otra opción?"


def nombre_de(cfg_agente, sku):
    return conectar(cfg_agente).execute("SELECT nombre FROM productos WHERE sku = ?", (sku,)).fetchone()[0]


# ---------- Pedido web junto con tramos de volumen, vigencia y unidades (los dos modos del agente) ----------

MODOS = pytest.mark.parametrize("con_herramientas", [True, False], ids=["herramientas", "intencion"])


def comprar(api, cot, paso, con_herramientas) -> str:
    """Un paso de la compra en cualquiera de los dos modos. Devuelve el texto que recibe el cliente o el agente."""
    if not con_herramientas:
        return turno(api, cot["codigo"], {"preparar": "quiere_comprar", "confirmar": "confirma_compra"}[paso])["texto_final"]
    r = herramienta(api, cot["codigo"], paso)
    return r.json()["error"]["mensaje"] if r.status_code == 409 else r.json().get("error") or json.dumps(r.json(), ensure_ascii=False)


def ver_enlace(api, cot) -> dict:
    v = api.get("/api/pedido", headers={"X-Cotizacion-Token": cot["pedido_url"].split("#")[1]}).json()
    assert v["total"] == sum(i["cantidad"] * i["precio_unitario"] for i in v["items"])  # RP-04: los precios suman el total
    return v


def precios_guardados(cfg_agente, cot) -> tuple:
    conn = conectar(cfg_agente)
    s = conn.execute("SELECT valor_cotizado, vigencia_hasta FROM solicitudes WHERE solicitud_id = ?", (cot["id"],)).fetchone()
    return (*s.values(), [tuple(f.values()) for f in conn.execute(
        "SELECT sku, cantidad, precio_unitario FROM solicitud_items WHERE solicitud_id = ? ORDER BY item_id", (cot["id"],)).fetchall()])


def editar_tramo(api, desde, porcentaje):
    """Como lo hace gerencia en Precios y reglas."""
    h = entrar(api, "gerente1")
    regla = next(x for x in api.get("/api/reglas-precio", headers=h).json() if x["subtotal_minimo_cop"] == desde)
    r = api.put(f"/api/reglas-precio/{regla['id']}", headers=h,
                json={"tipo": "volumen", "subtotal_minimo_cop": desde, "porcentaje": porcentaje})
    assert r.status_code == 200, r.text


@MODOS
def test_el_motivo_que_recibe_el_cliente_es_el_verdadero(api, cfg_agente, con_herramientas):
    """Todo a la vez (cerrada, con pedido, vencida y sin unidades): se dice cerrada; sin eso, el pedido; después, las unidades."""
    solo_unidades, con_pedido = cotizacion(api, items=TRES), cotizacion(api, correo="otra@example.com", items=TRES)
    for cot, wa in ((solo_unidades, WA_1), (con_pedido, WA_1)):
        mensaje(api, cot["codigo"], wa=wa)
        assert "558300" in comprar(api, cot, "preparar", con_herramientas).replace(".", "")
        if cot is con_pedido:
            assert pedido_web(api, cot).status_code == 201
            conectar(cfg_agente).execute("UPDATE pedidos SET reservado_hasta = now() - interval '1 minute'")
        vencer(cfg_agente, cot["codigo"])
    perder(cfg_agente, 8, "FR-102")  # queda 1 de 9
    for paso in ("confirmar", "preparar"):
        assert comprar(api, con_pedido, paso, con_herramientas) == YA_PEDIDA, paso
    cerrar(api, con_pedido, "perdida")
    if con_herramientas:  # sin herramientas, /entrada ya responde que la cotización fue atendida
        for paso in ("confirmar", "preparar"):
            assert comprar(api, con_pedido, paso, con_herramientas) == NO_DISPONIBLE, paso
    antes = precios_guardados(cfg_agente, solo_unidades)
    queda_1 = f"Ya no tenemos unidades suficientes: de {nombre_de(cfg_agente, 'FR-102')} queda 1. ¿Quieres cambiar la cantidad?"
    if con_herramientas:  # vencida va antes: al agente se le pide preparar otra vez, y ahí sale que no alcanza
        assert "La cotización venció" in comprar(api, solo_unidades, "confirmar", con_herramientas)
        assert comprar(api, solo_unidades, "preparar", con_herramientas) == queda_1
    else:  # no se anuncia un total nuevo de algo que no se puede comprar
        assert comprar(api, solo_unidades, "confirmar", con_herramientas) == queda_1
    assert estado(api, solo_unidades["codigo"]) == "abierta"
    assert precios_guardados(cfg_agente, solo_unidades) == antes  # un rechazo no recalcula ni renueva la vigencia
    sin_compra(cfg_agente, solo_unidades)


@MODOS
def test_vigente_y_sin_unidades_se_rechaza_sin_tocar_el_precio(api, cfg_agente, con_herramientas):
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    editar_tramo(api, 500_000, 3)
    antes = precios_guardados(cfg_agente, cot)
    perder(cfg_agente, 8, "FR-102")
    assert "queda 1" in comprar(api, cot, "preparar", con_herramientas) and estado(api, cot["codigo"]) == "abierta"
    perder(cfg_agente, -8, "FR-102")
    comprar(api, cot, "preparar", con_herramientas)
    assert estado(api, cot["codigo"]) == "confirmando"
    perder(cfg_agente, 8, "FR-102")
    assert "queda 1" in comprar(api, cot, "confirmar", con_herramientas) and estado(api, cot["codigo"]) == "abierta"
    assert precios_guardados(cfg_agente, cot) == antes
    sin_compra(cfg_agente, cot)


@MODOS
def test_se_pide_en_la_web_el_total_mostrado_aunque_cambie_el_tramo(api, cfg_agente, con_herramientas):
    """Preparar la compra por WhatsApp ya no cambia una cotización vigente: el total de la página sigue valiendo (RP-04)."""
    cot = cotizacion(api, items=TRES)
    assert cot["precio_total"] == 558_300 == ver_enlace(api, cot)["total"]  # 5 % de taller + 1 % de volumen
    mensaje(api, cot["codigo"])
    editar_tramo(api, 500_000, 3)
    comprar(api, cot, "preparar", con_herramientas)
    assert ver_enlace(api, cot)["total"] == 558_300
    assert pedido_web(api, cot).status_code == 201
    assert conectar(cfg_agente).execute("SELECT total_cop FROM pedidos").fetchone()[0] == 558_300
    assert ver_enlace(api, cot)["total"] == 558_300


@MODOS
def test_al_cambiar_el_carrito_solo_se_pide_con_el_total_nuevo(api, cfg_agente, con_herramientas):
    cot = cotizacion(api, items=DISCO)
    mensaje(api, cot["codigo"])
    for tramo, cantidad, total in ((1, 3, 558_300), (3, 4, 728_800), (3, 2, 376_200)):  # 6 %, 8 % y, bajo el tramo, 5 %
        editar_tramo(api, 500_000, tramo)
        anterior = ver_enlace(api, cot)["total"]
        if con_herramientas:
            assert api.post(f"/api/agente/carrito/{cot['codigo']}", headers=H, json={"acciones": json.loads(disco(cantidad))}).json()["ok"]
        else:
            assert "Así queda tu cotización" in turno(api, cot["codigo"], "modificar", "Listo.", disco(cantidad))["texto_final"]
        assert ver_enlace(api, cot)["total"] == total
        r = pedido_web(api, cot, total_esperado=anterior)
        assert r.status_code == 409 and r.json()["error"]["mensaje"] == "El total cambió. Revíselo antes de confirmar."
    assert pedido_web(api, cot, total_esperado=376_200).status_code == 201
    assert conectar(cfg_agente).execute("SELECT total_cop FROM pedidos").fetchone()[0] == 376_200


@MODOS
def test_una_vencida_que_whatsapp_renueva_solo_se_pide_con_el_total_nuevo(api, cfg_agente, con_herramientas):
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    editar_tramo(api, 500_000, 3)
    vencer(cfg_agente, cot["codigo"])
    assert pedido_web(api, cot).json()["error"]["mensaje"] == "Su cotización venció. Pida el precio de nuevo."
    comprar(api, cot, "preparar", con_herramientas)
    v = ver_enlace(api, cot)
    assert v["total"] == 546_600 and v["puede_pedir"] is True  # 594.000 − 8 %, cada uno a la centena
    assert pedido_web(api, cot).json()["error"]["mensaje"] == "El total cambió. Revíselo antes de confirmar."
    assert pedido_web(api, cot, total_esperado=546_600).status_code == 201


@MODOS
def test_un_pedido_web_vencido_conserva_lo_aceptado_y_no_se_anuncia_otro_total(api, cfg_agente, con_herramientas):
    cot = cotizacion(api, items=TRES)
    mensaje(api, cot["codigo"])
    assert pedido_web(api, cot).status_code == 201
    editar_tramo(api, 500_000, 3)
    vencer(cfg_agente, cot["codigo"])
    antes = precios_guardados(cfg_agente, cot)
    if con_herramientas:
        textos = [comprar(api, cot, p, True) for p in ("preparar", "confirmar")]
        textos.append(herramienta(api, cot["codigo"], "carrito").json()["error"]["mensaje"])
    else:
        textos = [turno(api, cot["codigo"], i, "Listo.", a)["texto_final"] for i, a in
                  (("quiere_comprar", "[]"), ("confirma_compra", "[]"), ("modificar", disco(1)), ("modificar", "[]"))]
    assert set(textos) == {YA_PEDIDA}
    resumen = (salida(api, cot["codigo"], "Te queda en $1.000.") if con_herramientas
               else turno(api, cot["codigo"], "consulta", "Te queda en $1.000."))["texto_final"]
    assert "Total: $558.300" in resumen and "comprar" not in resumen and "venció" not in resumen
    assert precios_guardados(cfg_agente, cot) == antes


def test_saludo_general_del_boton_de_whatsapp(api, cfg_agente):
    """El botón flotante abre el chat sin código: sin cotización responde el tema «qué vendemos» (preguntas._TEMAS);
    con pedido web, el contexto lo dice."""
    saludo = "Hola, quiero cotizar un repuesto"  # frontend/lib/whatsapp.ts
    r = mensaje(api, saludo)
    assert r["modo"] == "respuesta_fija" and "Manejamos:" in r["texto_fijo"]
    cot = cotizacion(api)
    mensaje(api, cot["codigo"])
    assert json.loads(mensaje(api, saludo)["contexto_json"])["pedido_web"] is False
    assert pedido_web(api, cot).status_code == 201
    r = mensaje(api, saludo, mensaje_id="wamid.saludo")
    assert r["modo"] == "conversacion" and r["codigo"] == cot["codigo"] and json.loads(r["contexto_json"])["pedido_web"] is True
    assert turno(api, cot["codigo"], "quiere_comprar", mensaje_id="wamid.saludo")["texto_final"] == YA_PEDIDA
    cerrar(api, cot, "ganada")
    r = mensaje(api, saludo)
    assert r["modo"] == "respuesta_fija" and "ya fue atendida" in r["texto_fijo"]


def test_existencias_y_precio_de_las_alternativas_con_unidades_apartadas(api):
    """Cada alternativa se cotiza sola y muestra lo que queda después de lo apartado por pedidos web."""
    otra = cotizacion(api, correo="otra@example.com", items=[{"sku": "FR-102", "cantidad": 7}])
    assert otra["precio_total"] == 7 * 184_100  # 5 % + 2 %: el pedido pasa de $1.000.000
    assert pedido_web(api, otra).status_code == 201
    cot = cotizacion(api)
    alternativas = [json.loads(mensaje(api, cot["codigo"])["contexto_json"])["alternativas"],
                    api.get(f"/api/agente/alternativas/{cot['codigo']}", headers=H).json()["alternativas"]]
    for lista in alternativas:
        assert [(a["existencias"], a["precio"]) for a in lista if a["sku"] == "FR-102"] == [(2, 188_100)]
    texto = turno(api, cot["codigo"], "modificar", "Listo.", '[{"tipo":"agregar","sku":"FR-102","cantidad":3}]')["texto_final"]
    assert "FR-102: solo hay 2 unidades" in texto


# ---------- La bandeja: una solicitud es pedido web o compra por WhatsApp, nunca las dos ----------

@MODOS
def test_la_bandeja_no_muestra_pedido_web_y_compra_por_whatsapp_juntos(api, cfg_agente, con_herramientas):
    web, wa = cotizacion(api, items=TRES), cotizacion(api, correo="wa@example.com")
    for cot in (web, wa):
        mensaje(api, cot["codigo"])
        comprar(api, cot, "preparar", con_herramientas)
        if cot is web:
            assert pedido_web(api, web).status_code == 201
        comprar(api, cot, "confirmar", con_herramientas)  # en la del pedido web se rechaza
    assert pedido_web(api, wa).status_code == 409
    h = entrar(api, "gerente1")
    vendedor = api.get("/api/vendedores").json()[1]
    r = api.patch(f"/api/solicitudes/{web['id']}/vendedor", headers=h, json={"vendedor_id": vendedor["id"]})
    assert r.status_code == 409 and "todavía no confirma" in r.json()["error"]["mensaje"]  # un pedido web no lleva vendedor
    filas = api.get("/api/bandeja", params={"estado": "abiertas"}).json()
    assert [f["id"] for f in filas] == [wa["id"], web["id"]]  # la API pone la compra por WhatsApp antes del pedido web sin confirmar
    assert [(f["pedido"] is not None, f["estado_conversacion"] == "compra_confirmada") for f in filas] == [(False, True), (True, False)]
    assert filas[1]["vendedor"] is None and filas[1]["vendedor_id"] is None and filas[1]["codigo"] == web["codigo"]
    assert filas[0]["vendedor"] == "Ana Vendedora" and filas[0]["codigo"] == wa["codigo"]
    assert filas[1]["pedido"]["telefono"] == ENTREGA["telefono"]
    assert [f["id"] for f in api.get("/api/bandeja").json()] == [web["id"]]  # solo el pedido web está por confirmar
