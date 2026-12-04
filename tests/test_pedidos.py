"""Pedido web (docs/design/pedido-web.md): tabla y vista de v14, unidades apartadas y pedido con enlace firmado."""
import dataclasses
import json
import logging
import threading
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth.seguridad import borrar_eventos_vencidos, firmar
from app.db.conexion import _BLOQUEO_ESCRITURA, conectar
from app.integraciones import make, seguimiento
from app.main import crear_app
from tests.conftest import entrar, solicitud
from tests.test_multiproceso import clave_limite, crear_recordatorio_vencido

ENVIAR = make.enviar  # el real: la prueba que usa el cliente lo reemplaza con `enviados`
V14 = Path(__file__).resolve().parents[1] / "db" / "migraciones" / "v14.sql"
CON_2_PCT = 125_400  # FR-101 ($128.000) con el tramo de volumen del 2 %, desde 8 unidades ($1.024.000)


def cotizar(cliente, cantidad=1, correo="taller@example.com", **cambios) -> dict:
    r = cliente.post("/api/solicitudes", json=solicitud(correo=correo, items=[{"sku": "FR-101", "cantidad": cantidad}], **cambios))
    assert r.json()["estado"] == "precio_enviado", r.text
    return r.json()


# Los nombres de los productos de una solicitud, como los guarda pedidos.crear. {} es la columna o el marcador de la solicitud.
NOMBRES = "(SELECT jsonb_object_agg(i.sku, p.nombre) FROM solicitud_items i JOIN productos p ON p.sku = i.sku WHERE i.solicitud_id = {})"


def insertar_pedido(conn, sid, reservado="1 day", confirmado=False):
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                 " SELECT solicitud_id, 'recoger', '3001112233', valor_cotizado, now(), now() + ?::interval, " + NOMBRES.format("solicitudes.solicitud_id") +
                 " FROM solicitudes"
                 " WHERE solicitud_id = ?", (reservado, sid))  # el total que aceptó el cliente es el de su cotización
    if confirmado:
        conn.execute("UPDATE pedidos SET confirmado_en = now(), confirmado_por = (SELECT MIN(usuario_id) FROM usuarios)"
                     " WHERE solicitud_id = ?", (sid,))


def disponible(conn, sku="FR-101") -> tuple:
    f = conn.execute("SELECT saldo, reservado, disponible FROM disponible_actual WHERE sku = ?", (sku,)).fetchone()
    return (f["saldo"], f["reservado"], f["disponible"])


@pytest.mark.parametrize("reservado, confirmado, esperado", [
    ("1 day", False, (12, 5, 7)), ("-1 minute", False, (12, 0, 12)), ("-1 minute", True, (12, 5, 7))])
def test_unidades_apartadas(cliente, cfg, reservado, confirmado, esperado):
    conn = conectar(cfg)
    insertar_pedido(conn, cotizar(cliente, 5)["id"], reservado, confirmado)
    assert disponible(conn) == esperado


def test_cerrar_la_solicitud_libera_la_reserva(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente, 5)["id"]
    insertar_pedido(conn, sid)
    assert disponible(conn) == (12, 5, 7)
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{sid}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h)
    assert r.status_code == 201, r.text
    assert disponible(conn) == (12, 0, 12)


BASE = {"entrega": "recoger", "telefono": "3001112233", "total_cop": 128000, "nombres_productos": '{"FR-101": "Pastillas"}'}


def insertar(conn, sid, **campos):
    """INSERT de un pedido con BASE y los cambios dados; un valor None se manda como NULL."""
    f = {**BASE, **campos}
    columnas = ", ".join(f)
    marcas = ", ".join("?::jsonb" if k == "nombres_productos" else "?" for k in f)
    conn.execute(f"INSERT INTO pedidos (solicitud_id, autoriza_datos_en, reservado_hasta, {columnas})"
                 f" VALUES (?, now(), now(), {marcas})", (sid, *f.values()))


@pytest.mark.parametrize("campos", [
    {"direccion": "Calle 10 # 20-30"}, {"municipio": "Bello"}, {}])
def test_domicilio_exige_municipio_y_direccion(cliente, cfg, campos):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation) as exc:
        insertar(conn, sid, entrega="domicilio", **campos)
    assert exc.value.diag.constraint_name == "pedidos_domicilio_requerido"


@pytest.mark.parametrize("direccion", ["", "   "])
def test_domicilio_no_acepta_direccion_en_blanco(cliente, cfg, direccion):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation) as exc:
        insertar(conn, sid, entrega="domicilio", municipio="Bello", direccion=direccion)
    assert exc.value.diag.constraint_name == "pedidos_domicilio_requerido"


def test_domicilio_completo_y_domicilio_borrado_se_aceptan(cliente, cfg):
    conn = conectar(cfg)
    insertar(conn, cotizar(cliente)["id"], entrega="domicilio", municipio="Bello", direccion="Calle 10 # 20-30")
    sid = cotizar(cliente, correo="otro@example.com")["id"]
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta, datos_borrados_en, nombres_productos)"
                 " VALUES (?, 'domicilio', 128000, now(), now(), now(), '{\"FR-101\": \"Pastillas\"}')", (sid,))


@pytest.mark.parametrize("campos", [
    {"telefono": "2001112233"}, {"telefono": "300111223"}, {"telefono": "3001112233a"}, {"telefono": "6011122"},
    {"municipio": "Rionegro"}, {"entrega": "envio"}, {"nombres_productos": "{}"}, {"nombres_productos": "[]"}, {"nombres_productos": "null"},
    {"nombres_productos": '"x"'}, {"nombres_productos": '["FR-101"]'},
    {"direccion": "x" * 161}, {"notas": "x" * 301}, {"total_cop": 0}, {"total_cop": -5}])
def test_valores_invalidos_se_rechazan(cliente, cfg, campos):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation):
        insertar(conn, sid, **campos)


@pytest.mark.parametrize("campos", [{"telefono": "6041112233"}, {"direccion": "x" * 160}, {"notas": "x" * 300}])
def test_valores_en_el_limite_se_aceptan(cliente, cfg, campos):
    conn = conectar(cfg)
    insertar(conn, cotizar(cliente)["id"], **campos)


def test_pedidos_tiene_rls_activa(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    assert conn.execute("SELECT relrowsecurity FROM pg_class WHERE oid = 'carsystem.pedidos'::regclass").fetchone()[0] == 1
    assert conn.execute("SELECT 1 FROM pg_policies WHERE tablename = 'pedidos' AND policyname = 'api'").fetchone()


def test_marcar_borrado_exige_limpiar_los_cuatro_datos(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    insertar(conn, sid, entrega="domicilio", municipio="Bello", direccion="Calle 10 # 20-30", notas="Timbre roto")
    for limpiar in ("telefono", "municipio", "direccion", "notas"):
        otros = {"telefono": "NULL", "municipio": "NULL", "direccion": "NULL", "notas": "NULL"} | {limpiar: limpiar}
        with pytest.raises(psycopg.errors.CheckViolation) as exc:
            conn.execute("UPDATE pedidos SET datos_borrados_en = now(), " + ", ".join(
                f"{c} = {v}" for c, v in otros.items()) + " WHERE solicitud_id = ?", (sid,))
        assert exc.value.diag.constraint_name == "pedidos_borrado_sin_datos"
    conn.execute("UPDATE pedidos SET datos_borrados_en = now(), telefono = NULL, municipio = NULL, direccion = NULL,"
                 " notas = NULL WHERE solicitud_id = ?", (sid,))


def test_confirmado_en_y_por_van_juntos(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    insertar_pedido(conn, sid)
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE pedidos SET confirmado_en = now() WHERE solicitud_id = ?", (sid,))


def test_la_api_no_puede_borrar_pedidos(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    insertar_pedido(conn, sid)
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM pedidos WHERE solicitud_id = ?", (sid,))


def test_pedidos_no_tiene_trigger_de_auditoria(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    assert conn.execute("SELECT 1 FROM pg_trigger WHERE tgrelid = 'carsystem.pedidos'::regclass AND NOT tgisinternal").fetchone() is None


def test_v14_se_aplica_sobre_una_base_en_v13(cfg):
    from app.db.conexion import preparar_base, version_esquema
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("DROP VIEW disponible_actual")
    conn.execute("DROP TABLE pedidos")
    conn.execute("UPDATE meta SET valor = '13' WHERE clave = 'version_esquema'")
    assert preparar_base(conn) is False
    assert version_esquema(conn) == 14
    assert conn.execute("SELECT count(*) FROM pedidos").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM disponible_actual").fetchone()[0] > 0


def test_v14_se_puede_aplicar_dos_veces(cfg):
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as c:
        c.execute(V14.read_text(encoding="utf-8"))
        c.execute(V14.read_text(encoding="utf-8"))


def test_los_nombres_de_los_productos_son_obligatorios(cliente, cfg):
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.NotNullViolation):
        insertar(conectar(cfg), sid, nombres_productos=None)


def test_telefono_obligatorio_hasta_que_se_borran_los_datos(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                     " VALUES (?, 'recoger', 128000, now(), now(), '{\"FR-101\": \"Pastillas\"}')", (sid,))
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta, datos_borrados_en, nombres_productos)"
                 " VALUES (?, 'recoger', 128000, now(), now(), now(), '{\"FR-101\": \"Pastillas\"}')", (sid,))
    assert conn.execute("SELECT telefono FROM pedidos WHERE solicitud_id = ?", (sid,)).fetchone()["telefono"] is None


# ---------- TASK-PEDIDO-02: las unidades apartadas cuentan donde se ofrece o se vende stock ----------

def cotizar_cantidad(cliente, cantidad, sku="FR-101", correo="taller@example.com"):
    return cliente.post("/api/solicitudes", json=solicitud(correo=correo, items=[{"sku": sku, "cantidad": cantidad}]))


def test_catalogo_no_ofrece_lo_apartado(cliente, cfg):
    assert cliente.get("/api/catalogo/FR-101").json()["disponible"] is True
    insertar_pedido(conectar(cfg), cotizar(cliente, 12)["id"])
    ficha = cliente.get("/api/catalogo/FR-101").json()
    assert ficha["disponible"] is False
    lista = {p["sku"]: p for p in cliente.get("/api/catalogo", params={"q": "pastilla"}).json()}
    assert lista["FR-101"]["disponible"] is False
    assert not {"saldo", "reservado", "existencias", "unidades"} & (set(ficha) | set(lista["FR-101"]))


def test_precio_automatico_descuenta_lo_apartado(cliente, cfg):
    insertar_pedido(conectar(cfg), cotizar(cliente, 5)["id"])
    assert cotizar_cantidad(cliente, 8).json()["estado"] == "en_bandeja"
    assert cotizar_cantidad(cliente, 7).json()["estado"] == "precio_enviado"


def test_venta_de_mostrador_no_usa_lo_apartado(cliente, cfg):
    a = cotizar(cliente, 8)["id"]
    insertar_pedido(conectar(cfg), cotizar(cliente, 5, correo="otro@example.com")["id"])
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{a}/cierre", json={"resultado": "ganada"}, headers=h)
    assert r.status_code == 409, r.text
    assert "No hay existencias suficientes de FR-101 (quedan 12, 5 reservadas para otros pedidos)." == r.json()["error"]["mensaje"]


def test_venta_adicional_en_el_cierre_tampoco_usa_lo_apartado(cliente, cfg):
    a = cotizar(cliente, 1)["id"]
    insertar_pedido(conectar(cfg), cotizar(cliente, 5, correo="otro@example.com")["id"])
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{a}/cierre", headers=h,
                     json={"resultado": "ganada", "items_adicionales": [{"sku": "FR-101", "cantidad": 7}]})
    assert r.status_code == 409 and "5 reservadas" in r.json()["error"]["mensaje"], r.text


def test_cierre_sin_reservas_conserva_el_mensaje(cliente):
    a = cotizar(cliente, 1)["id"]
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{a}/cierre", headers=h,
                     json={"resultado": "ganada", "items_adicionales": [{"sku": "FR-101", "cantidad": 12}]})
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == "No hay existencias suficientes de FR-101 (quedan 12)."


def test_el_pedido_se_cierra_con_sus_propias_unidades(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente, 12)["id"]
    insertar_pedido(conn, sid)
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{sid}/cierre", json={"resultado": "ganada"}, headers=h)
    assert r.status_code == 201, r.text
    assert disponible(conn)[0] == 0


def test_existencias_muestra_reservado(cliente, cfg):
    # FR-102 tiene saldo 9 y mínimo 6: con 4 apartadas queda en 5 disponibles, pero el reorden sigue sobre el saldo.
    h = entrar(cliente, "asesor1")
    fila = lambda: next(r for r in cliente.get("/api/existencias", headers=h).json() if r["sku"] == "FR-102")
    antes = fila()
    assert (antes["existencias"], antes["reservado"], antes["reorden"]) == (9, 0, False)
    conn = conectar(cfg)
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-102", "cantidad": 4}],
                                                        vehiculo={"marca": "Renault", "linea": "Logan", "anio": 2015}))
    assert r.json()["estado"] == "precio_enviado", r.text
    insertar_pedido(conn, r.json()["id"])
    despues = fila()
    assert (despues["existencias"], despues["reservado"], despues["reorden"]) == (9, 4, False)


@pytest.mark.parametrize("reservado, confirmado", [("1 day", False), ("-1 minute", False), ("-1 minute", True)])
def test_reservado_por_otros_coincide_con_la_vista(cliente, cfg, reservado, confirmado):
    from app.reglas.pedidos import disponible_para, reservado_por_otros
    conn = conectar(cfg)
    sid = cotizar(cliente, 5)["id"]
    insertar_pedido(conn, sid, reservado, confirmado)
    en_vista = disponible(conn)[1]
    assert reservado_por_otros(conn, "FR-101", sid + 1000) == en_vista
    assert reservado_por_otros(conn, "FR-101", sid) == 0
    assert disponible_para(conn, "FR-101", sid) == 12
    assert disponible_para(conn, "FR-101", sid + 1000) == 12 - en_vista


def test_disponible_para_no_baja_de_cero_y_reservado_no_se_recorta(cliente, cfg):
    from app.reglas.pedidos import disponible_para, reservado_por_otros
    conn = conectar(cfg)
    insertar_pedido(conn, cotizar(cliente, 5)["id"])
    conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -10, 'prueba')")
    assert reservado_por_otros(conn, "FR-101", 0) == 5
    assert disponible_para(conn, "FR-101", 0) == 0


def agregar_item(conn, sid, sku, cantidad, precio=50000):
    conn.execute("INSERT INTO solicitud_items (solicitud_id, sku, cantidad, precio_unitario) VALUES (?, ?, ?, ?)",
                 (sid, sku, cantidad, precio))


def test_reservado_por_otros_solo_cuenta_el_sku_pedido(cliente, cfg):
    from app.reglas.pedidos import reservado_por_otros
    conn = conectar(cfg)
    sid = cotizar(cliente, 2)["id"]
    agregar_item(conn, sid, "FI-601", 3)
    insertar_pedido(conn, sid)
    assert reservado_por_otros(conn, "FR-101", 0) == 2
    assert reservado_por_otros(conn, "FI-601", 0) == 3
    assert reservado_por_otros(conn, "FR-102", 0) == 0


@pytest.mark.parametrize("resultado, motivo", [("ganada", None), ("perdida", "Precio")])
def test_una_solicitud_cerrada_ya_no_aparta(cliente, cfg, resultado, motivo):
    from app.reglas.pedidos import reservado_por_otros
    conn = conectar(cfg)
    sid = cotizar(cliente, 2)["id"]
    insertar_pedido(conn, sid)
    assert reservado_por_otros(conn, "FR-101", 0) == 2
    h = entrar(cliente, "asesor1")
    r = cliente.post(f"/api/solicitudes/{sid}/cierre", json={"resultado": resultado, "motivo": motivo}, headers=h)
    assert r.status_code == 201, r.text
    assert reservado_por_otros(conn, "FR-101", 0) == 0
    assert disponible(conn)[1] == 0


# ---------- TASK-PEDIDO-03: el cliente confirma su cotización con el enlace firmado ----------

def enlace(r) -> dict:
    return {"X-Cotizacion-Token": r["pedido_url"].split("#")[1]}


def cuerpo(total=128000, **cambios) -> dict:
    return {"entrega": "domicilio", "telefono": "3001112233", "municipio": "Medellín", "direccion": "Calle 10 # 20-30",
            "notas": "Portería", "total_esperado": total, "acepta_datos": True, **cambios}


def pedir(cliente, r, **cambios):
    return cliente.post("/api/pedido", headers=enlace(r), json=cuerpo(**cambios))


def fila_pedido(cfg, sid):
    return conectar(cfg).execute("SELECT * FROM pedidos WHERE solicitud_id = ?", (sid,)).fetchone()


def mensaje_error(r) -> str:
    return r.json()["error"]["mensaje"]


def test_pedido_desde_la_cotizacion(cliente, cfg):
    cot = cotizar(cliente)
    assert cot["pedido_url"].startswith(f"{cfg.app_url}/pedido/#pedido:{cot['id']}.")
    antes = cliente.get("/api/pedido", headers=enlace(cot)).json()
    assert antes == {"codigo": cot["codigo"], "estado": "precio_enviado", "total": 128000, "vigencia_hasta": cot["vigencia_hasta"],
                     "items": [{"sku": "FR-101", "producto": "Pastillas de freno delanteras", "cantidad": 1, "precio_unitario": 128000}],
                     "puede_pedir": True}
    r = pedir(cliente, cot)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["pedido"]["estado"] == "recibido" and d["pedido"]["entrega"] == "domicilio"
    assert set(d["pedido"]) == {"estado", "entrega", "creado_en", "reservado_hasta"}
    assert d["pedido"]["reservado_hasta"] > d["pedido"]["creado_en"]
    assert d["puede_pedir"] is False and d["motivo"] == "ya_pedida" and d["plazo"]
    repetido = pedir(cliente, cot, direccion="Otra calle 99", telefono="3009998877", total=1)
    assert repetido.status_code == 200 and repetido.json()["pedido"] == d["pedido"] and repetido.json()["plazo"]
    p = fila_pedido(cfg, cot["id"])
    assert (p["telefono"], p["municipio"], p["direccion"], p["notas"], p["total_cop"]) == (
        "3001112233", "Medellín", "Calle 10 # 20-30", "Portería", 128000)
    assert disponible(conectar(cfg)) == (12, 1, 11)
    consulta = cliente.get("/api/pedido", headers=enlace(cot)).json()
    assert consulta == {k: v for k, v in d.items() if k != "plazo"}


def test_avisos_del_pedido(cliente, cfg, enviados):
    conectar(cfg).execute("UPDATE usuarios SET correo = 'asesor1@example.com' WHERE usuario = 'asesor1'")
    cot = cotizar(cliente)
    enviados.clear()
    d = pedir(cliente, cot).json()
    pedir(cliente, cot)
    assert sorted(t for t, _ in enviados) == ["aviso_asesor", "pedido"]
    por_tipo = dict(enviados)
    assert por_tipo["pedido"] == {
        "correo": "taller@example.com", "nombre": "Taller Prueba", "solicitud_id": cot["id"], "codigo": cot["codigo"],
        "items": cot["items"], "total": 128000, "entrega": "domicilio", "plazo": d["plazo"], "pedido_url": cot["pedido_url"]}
    assert por_tipo["aviso_asesor"] == {"solicitud_id": cot["id"], "urgencia": None, "motivo": "Pedido web por confirmar",
                                        "destinatarios": ["asesor1@example.com"], "enlace": f"{cfg.app_url}/bandeja/"}
    assert "pedido" in make.TIPOS


def test_sin_correo_solo_se_avisa_al_personal(cliente, enviados):
    h = entrar(cliente, "asesor1")
    r = cliente.post("/api/solicitudes/equipo", headers=h, json=solicitud(correo=None, canal="Mostrador", autoriza_seguimiento=False))
    assert r.status_code == 201 and r.json()["pedido_url"], r.text  # el personal también recibe el enlace
    enviados.clear()
    assert pedir(cliente, r.json()).status_code == 201
    assert [t for t, _ in enviados] == ["aviso_asesor"]


def test_make_caido_no_cambia_la_respuesta(cliente, cfg, monkeypatch):
    cot = cotizar(cliente)
    monkeypatch.setattr(make, "enviar", lambda *a: False)
    assert pedir(cliente, cot).status_code == 201
    assert fila_pedido(cfg, cot["id"]) is not None


def test_make_se_llama_con_el_pedido_guardado_y_sin_bloqueos(cliente, cfg, monkeypatch):
    """Una llamada lenta a Make no debe frenar los cierres ni los demás pedidos."""
    cot = cotizar(cliente)
    visto = []

    def falso(_cfg, tipo, datos):  # se anota y se comprueba después: un fallo aquí dentro no cambia la respuesta
        otra = conectar(cfg)
        try:
            guardado = otra.execute("SELECT COUNT(*) FROM pedidos WHERE solicitud_id = ?", (cot["id"],)).fetchone()[0]
            libre = otra.execute("SELECT pg_try_advisory_lock(?)", (_BLOQUEO_ESCRITURA,)).fetchone()[0]
            visto.append((tipo, guardado, libre))
        finally:
            otra.close()
        return True

    monkeypatch.setattr(make, "enviar", falso)
    assert pedir(cliente, cot).status_code == 201
    assert visto == [("aviso_asesor", 1, 1), ("pedido", 1, 1)]


@pytest.mark.parametrize("donde", ["make", "base"])
def test_un_error_al_avisar_no_le_quita_el_pedido_al_cliente(cliente, cfg, monkeypatch, caplog, donde):
    cot = cotizar(cliente)
    secreto = f"3001112233 Calle 10 Portería {cot['pedido_url']}"

    def falla(*a, **k):
        if donde == "base":
            a[0].close()  # se cae la conexión de la petición
        raise RuntimeError(secreto)

    if donde == "make":
        monkeypatch.setattr(make, "enviar", falla)
    else:
        monkeypatch.setattr(seguimiento, "datos_respuesta", falla)
    r = pedir(cliente, cot)
    assert r.status_code == 201 and r.json()["pedido"]["estado"] == "recibido" and r.json()["plazo"]
    assert fila_pedido(cfg, cot["id"]) is not None
    errores = [x.getMessage() for x in caplog.records if x.levelno >= logging.ERROR]
    assert len(errores) == (2 if donde == "make" else 1)  # un intento por aviso
    assert all(str(cot["id"]) in e and "RuntimeError" in e for e in errores)
    registros = caplog.text + str([x.__dict__ for x in caplog.records])
    assert not [d for d in ("3001112233", "Calle 10", "Portería", enlace(cot)["X-Cotizacion-Token"]) if d in registros]


def test_un_error_antes_de_guardar_si_falla(cliente, cfg, monkeypatch, enviados):
    from app.reglas import pedidos

    cot = cotizar(cliente)
    enviados.clear()
    monkeypatch.setattr(pedidos, "auditar", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        pedir(cliente, cot)
    assert fila_pedido(cfg, cot["id"]) is None and enviados == []


def test_enlace_invalido(cliente, cfg):
    cot = cotizar(cliente)
    bueno = enlace(cot)["X-Cotizacion-Token"]
    valor, _, firma = bueno.rpartition(".")
    otro_final = "0" if firma[-1] != "0" else "1"
    malos = ["", "x", ".", f"{valor}.{firma[:-1]}{otro_final}", f"pedido:{cot['id'] + 1}.{firma}", "pedido:1.ñ".encode("latin-1"),
             bueno[:-3], valor, f"{valor}.", bueno.upper(), firmar(cfg, f"baja:{cot['id']}"), firmar(cfg, "pedido:"),
             firmar(cfg, "pedido:abc"), firmar(cfg, "pedido:999999"), firmar(cfg, f"pedido:{'9' * 30}")]
    for malo in malos:
        for r in (cliente.get("/api/pedido", headers={"X-Cotizacion-Token": malo}),
                  cliente.post("/api/pedido", headers={"X-Cotizacion-Token": malo}, json=cuerpo())):
            assert r.status_code == 404 and mensaje_error(r) == "Este enlace no es válido.", (malo, r.text)
    for r in (cliente.get("/api/pedido"), cliente.post("/api/pedido", json=cuerpo())):
        assert r.status_code == 404 and mensaje_error(r) == "Este enlace no es válido."
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pedidos").fetchone()[0] == 0


def test_token_de_pedido_no_da_de_baja(cliente):
    token = enlace(cotizar(cliente))["X-Cotizacion-Token"]
    assert cliente.post("/api/seguimiento/baja", json={"token": token}).status_code == 400
    assert cliente.post("/api/seguimiento/baja", json={"token": "baja:1.ñ"}).status_code == 400


def test_total_distinto(cliente, cfg):
    cot = cotizar(cliente)
    r = pedir(cliente, cot, total=1)
    assert r.status_code == 409 and mensaje_error(r) == "El total cambió. Revíselo antes de confirmar."
    assert fila_pedido(cfg, cot["id"]) is None


def no_se_puede(cliente, cfg, sid, motivo, texto):
    """Con un enlace válido: el GET explica el motivo, el POST da 409 y no queda pedido."""
    h = {"X-Cotizacion-Token": firmar(cfg, f"pedido:{sid}")}
    vista = cliente.get("/api/pedido", headers=h).json()
    assert vista["puede_pedir"] is False and vista["motivo"] == motivo, vista
    r = cliente.post("/api/pedido", headers=h, json=cuerpo())
    assert r.status_code == 409 and mensaje_error(r) == texto, r.text
    assert fila_pedido(cfg, sid) is None


def test_cotizacion_vencida(cliente, cfg):
    cot = cotizar(cliente)
    conectar(cfg).execute("UPDATE solicitudes SET vigencia_hasta = now() - interval '1 minute' WHERE solicitud_id = ?", (cot["id"],))
    no_se_puede(cliente, cfg, cot["id"], "vencida", "Su cotización venció. Pida el precio de nuevo.")


def test_sin_precio_no_se_pide(cliente, cfg):
    r = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()
    assert r["estado"] == "en_bandeja" and "pedido_url" not in r
    no_se_puede(cliente, cfg, r["id"], "sin_precio", "Un asesor todavía está revisando su solicitud.")


def test_cerrada_no_se_pide(cliente, cfg):
    cot = cotizar(cliente)
    h = entrar(cliente, "asesor1")
    assert cliente.post(f"/api/solicitudes/{cot['id']}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h).status_code == 201
    no_se_puede(cliente, cfg, cot["id"], "cerrada", "Esta cotización ya está cerrada.")


def test_comprada_por_whatsapp_no_se_pide(cliente, cfg):
    cot = cotizar(cliente)
    conectar(cfg).execute("INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id, estado) VALUES (?, '573001112233', 'compra_confirmada')",
                          (cot["id"],))
    no_se_puede(cliente, cfg, cot["id"], "whatsapp", "Ya confirmó esta compra por WhatsApp.")


def test_comprada_por_whatsapp_y_vencida_dice_whatsapp(cliente, cfg):
    """El orden de los motivos importa: a quien ya compró no se le pide cotizar de nuevo."""
    cot = cotizar(cliente)
    conn = conectar(cfg)
    conn.execute("INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id, estado) VALUES (?, '573001112233', 'compra_confirmada')", (cot["id"],))
    conn.execute("UPDATE solicitudes SET vigencia_hasta = now() - interval '1 minute' WHERE solicitud_id = ?", (cot["id"],))
    no_se_puede(cliente, cfg, cot["id"], "whatsapp", "Ya confirmó esta compra por WhatsApp.")


def test_sin_unidades_dice_todas_las_referencias_que_faltan(cliente, cfg):
    conn = conectar(cfg)
    cot = cotizar(cliente, 5)
    agregar_item(conn, cot["id"], "FI-601", 15)
    conn.execute("UPDATE solicitudes SET valor_cotizado = 128000 WHERE solicitud_id = ?", (cot["id"],))
    conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -8, 'prueba'),"
                 " ('FI-601', 'garantia', -1, 'prueba')")
    no_se_puede(cliente, cfg, cot["id"], "sin_unidades", "Ya no hay unidades suficientes de FR-101, FI-601.")


def test_dos_pedidos_por_las_ultimas_unidades(cliente, cfg):
    from app.api.pedidos import PedidoIn
    from app.reglas import pedidos

    total = 12 * CON_2_PCT
    a, b = cotizar(cliente, 12), cotizar(cliente, 12, correo="otro@example.com")
    salida = threading.Barrier(2)

    def intento(sid):
        conn = conectar(cfg)
        try:
            salida.wait(10)
            return pedidos.crear(conn, sid, PedidoIn(**cuerpo(total)), "testclient")
        except HTTPException as e:
            return e
        finally:
            conn.close()

    with ThreadPoolExecutor(2) as hilos:
        resultados = list(hilos.map(intento, (a["id"], b["id"])))
    errores = [r for r in resultados if isinstance(r, HTTPException)]
    assert len(errores) == 1 and True in resultados, resultados
    assert errores[0].status_code == 409 and "FR-101" in errores[0].detail
    assert disponible(conectar(cfg)) == (12, 12, 0)


def test_dos_clics_a_la_vez_crean_un_solo_pedido(cliente, cfg, enviados):
    cot = cotizar(cliente)
    enviados.clear()
    with ThreadPoolExecutor(4) as hilos:
        codigos = sorted(r.status_code for r in hilos.map(lambda _: pedir(cliente, cot), range(4)))
    assert codigos == [200, 200, 200, 201]
    assert sorted(t for t, _ in enviados) == ["aviso_asesor", "pedido"]


@pytest.mark.parametrize("cambio, texto", [
    ("INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id, estado) VALUES (?, '573001112233', 'compra_confirmada')",
     "Ya confirmó esta compra por WhatsApp."),
    ("UPDATE solicitudes SET valor_cotizado = 256000 WHERE solicitud_id = ?", "El total cambió. Revíselo antes de confirmar.")])
def test_el_pedido_decide_con_lo_que_dejo_el_agente(cliente, cfg, cambio, texto):
    """El agente tiene la fila bloqueada: el pedido espera y lee después, no la foto de antes."""
    from app.api.pedidos import PedidoIn
    from app.reglas import pedidos

    cot = cotizar(cliente)
    agente = conectar(cfg)
    agente.execute("BEGIN")
    agente.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (cot["id"],))
    agente.execute(cambio, (cot["id"],))
    with ThreadPoolExecutor(1) as hilo:
        intento = hilo.submit(pedidos.crear, conectar(cfg), cot["id"], PedidoIn(**cuerpo()), "testclient")
        with pytest.raises(TimeoutError):
            intento.result(1)
        agente.execute("COMMIT")
        with pytest.raises(HTTPException) as e:
            intento.result(20)
    assert e.value.status_code == 409 and e.value.detail == texto


@pytest.mark.parametrize("escrito, guardado", [
    ("+57 300 111 2233", "3001112233"), ("300-111-2233", "3001112233"), ("6041234567", "6041234567"),
    ("(604) 123 45 67", "6041234567"), ("573001112233", "3001112233")])
def test_telefono_como_lo_escribe_la_gente(cliente, cfg, escrito, guardado):
    cot = cotizar(cliente)
    r = pedir(cliente, cot, telefono=escrito)
    assert r.status_code == 201, r.text
    assert fila_pedido(cfg, cot["id"])["telefono"] == guardado


@pytest.mark.parametrize("telefono", ["123", "5001112233", "", "30011122334", "３００１１１２２３３", "3001112233\x00", "3001112233 ext 4"])
def test_telefono_invalido(cliente, telefono):
    r = pedir(cliente, cotizar(cliente), telefono=telefono)
    assert r.status_code == 422 and r.json()["error"]["campos"] == {"telefono": "Escriba un teléfono de 10 dígitos."}, r.text


def test_recoger_no_guarda_direccion(cliente, cfg):
    cot = cotizar(cliente)
    assert pedir(cliente, cot, entrega="recoger", municipio="Rionegro", direccion="x" * 500).status_code == 201
    p = fila_pedido(cfg, cot["id"])
    assert (p["entrega"], p["municipio"], p["direccion"], p["notas"]) == ("recoger", None, None, "Portería")


@pytest.mark.parametrize("cambios, campos", [
    ({"municipio": None}, {"municipio": "Elija el municipio."}),
    ({"municipio": "Rionegro"}, {"municipio": "Elija el municipio."}),
    ({"direccion": None}, {"direccion": "Escriba la dirección de entrega."}),
    ({"direccion": "   "}, {"direccion": "Escriba la dirección de entrega."}),
    ({"direccion": "\u00a0"}, {"direccion": "Escriba la dirección de entrega."}),
    ({"direccion": "# -"}, {"direccion": "Escriba la dirección de entrega."}),
    *[({"acepta_datos": v}, {"acepta_datos": "Necesitamos su autorización para entregar el pedido."})
      for v in (False, None, 1, 1.0, "yes", "true", [True])],
    *[({"direccion": f"Calle 10{c}Casa 2"}, {"direccion": "Escriba la dirección en una sola línea y sin caracteres invisibles."})
      for c in "\n\r\t\x00\x7f\x85\u2028\u2029\u200b\u200f\u202e\u2066\ufeff\u00ad"],
    *[({"notas": f"Portería{c}Casa 2"}, {"notas": "Quite los caracteres invisibles de las notas."})
      for c in "\t\x00\x1b\x7f\x85\u202a\u202e\u2066\u2069"]])
def test_validaciones(cliente, cfg, cambios, campos):
    cot = cotizar(cliente)
    r = pedir(cliente, cot, **cambios)
    assert r.status_code == 422 and r.json()["error"]["campos"] == campos, r.text
    assert fila_pedido(cfg, cot["id"]) is None


@pytest.mark.parametrize("cambios, campo", [
    ({"precio": 1}, "precio"), ({"items": [{"sku": "FR-101", "cantidad": 1}]}, "items"), ({"solicitud_id": 1}, "solicitud_id"),
    ({"direccion": "x" * 161}, "direccion"), ({"notas": "x" * 301}, "notas"), ({"entrega": "envio"}, "entrega"),
    ({"direccion": "Calle\x0010"}, "direccion"), ({"notas": "Port\x00ería"}, "notas"), ({"notas": "a\x1b[31m"}, "notas"),
    ({"notas": "a\u202eb"}, "notas")])
def test_campos_que_no_se_aceptan(cliente, cfg, cambios, campo):
    cot = cotizar(cliente)
    r = pedir(cliente, cot, **cambios)
    assert r.status_code == 422 and campo in r.json()["error"]["campos"], r.text
    assert fila_pedido(cfg, cot["id"]) is None


def test_texto_que_no_es_unicode_valido(cliente, cfg):
    cot = cotizar(cliente)
    crudo = json.dumps(cuerpo(notas="a\ud800"))  # un sustituto suelto, escapado en ASCII
    r = cliente.post("/api/pedido", headers=enlace(cot) | {"Content-Type": "application/json"}, content=crudo)
    assert r.status_code == 422 and fila_pedido(cfg, cot["id"]) is None


def test_faltan_municipio_y_direccion(cliente):
    cot = cotizar(cliente)
    datos = cuerpo()
    del datos["municipio"], datos["direccion"]
    r = cliente.post("/api/pedido", headers=enlace(cot), json=datos)
    assert r.status_code == 422 and set(r.json()["error"]["campos"]) == {"municipio", "direccion"}


def test_texto_de_la_gente_se_guarda_igual(cliente, cfg):
    cot = cotizar(cliente)
    direccion, notas = "Cra. 43A N° 5-15, Peñón #2 🏠", "Señor José: timbre 3°\r\nCasa azul 👨‍🔧"
    assert pedir(cliente, cot, direccion=direccion, notas=notas).status_code == 201
    p = fila_pedido(cfg, cot["id"])
    assert (p["direccion"], p["notas"]) == (direccion, notas)


def test_notas_de_varias_lineas_y_en_blanco(cliente, cfg):
    a, b = cotizar(cliente), cotizar(cliente, correo="otro@example.com")
    assert pedir(cliente, a, notas="Torre 2\nApto 301 👨‍🔧").status_code == 201
    assert pedir(cliente, b, notas="   ").status_code == 201
    assert fila_pedido(cfg, a["id"])["notas"] == "Torre 2\nApto 301 👨‍🔧"
    assert fila_pedido(cfg, b["id"])["notas"] is None


def test_limite_por_ip(cfg, enviados):
    with TestClient(crear_app(dataclasses.replace(cfg, limite_solicitudes_10min=2), seguimiento_activo=False)) as c:
        cot = cotizar(c)
        assert [pedir(c, cot).status_code for _ in range(3)] == [201, 200, 429]
        assert c.get("/api/pedido", headers=enlace(cot)).status_code == 200
        assert cotizar(c, correo="otro@example.com")["id"]  # cada límite lleva su propia cuenta


def test_pedido_cancela_recordatorios(cliente, cfg):
    cot = cotizar(cliente)
    sin_enviar = "SELECT COUNT(*) FROM recordatorios WHERE solicitud_id = ? AND enviado_en IS NULL AND NOT cancelado"
    conn = conectar(cfg)
    assert conn.execute(sin_enviar, (cot["id"],)).fetchone()[0] == 2
    assert pedir(cliente, cot).status_code == 201
    assert conn.execute(sin_enviar, (cot["id"],)).fetchone()[0] == 0


def test_datos_personales_no_salen(cliente, cfg, enviados, caplog, monkeypatch):
    from app.ia import gemini

    caplog.set_level(logging.DEBUG)
    a_gemini = []
    monkeypatch.setattr(gemini, "sugerir", lambda c, entrada: a_gemini.append(entrada))
    cot = cotizar(cliente)
    r = pedir(cliente, cot)
    assert r.status_code == 201
    pedir(cliente, cot, direccion="Calle 10\x00")  # un error tampoco los devuelve ni los registra
    cliente.post("/api/solicitudes", json=solicitud(vehiculo=None))  # va a la bandeja: llama a Gemini
    assert a_gemini
    enlace_de_pedido = enlace(cot)["X-Cotizacion-Token"]
    auditoria = [dict(f) for f in conectar(cfg).execute("SELECT * FROM auditoria").fetchall()]
    registros = [caplog.text] + [str(x.__dict__) for x in caplog.records]
    gerente = desde(cliente, "203.0.113.50")  # los indicadores solo los lee gerencia; el enlace se sigue leyendo sin sesión
    entrar(gerente, "gerente1")
    kpi_publico = gerente.get("/api/kpi/publico")
    assert kpi_publico.status_code == 200
    salidas = {
        "respuesta": r.text, "enlace": cliente.get("/api/pedido", headers=enlace(cot)).text, "make": str(enviados),
        "gemini": str(a_gemini), "auditoria": str(auditoria), "registros": str(registros),
        "kpi publico": kpi_publico.text, "kpi": cliente.get("/api/kpi").text,
        "kpi solicitudes": cliente.get("/api/kpi/solicitudes").text}
    for nombre, texto in salidas.items():
        assert not [d for d in ("3001112233", "Calle 10", "Portería") if d in texto], nombre
    assert enlace_de_pedido not in salidas["registros"] and enlace_de_pedido not in salidas["auditoria"]
    eventos = [f for f in auditoria if f["accion"] == "pedido_web"]
    assert [(f["tabla"], f["registro_id"], f["antes"], f["despues"], f["usuario_id"]) for f in eventos] == [
        ("solicitudes", str(cot["id"]), None, '{"entrega": "domicilio"}', None)]
    # El enlace no muestra quién es el cliente.
    assert not [d for d in ("Taller Prueba", "taller@example.com") if d in salidas["enlace"]]


def test_consultar_el_enlace_no_cambia_nada(cliente, cfg):
    conn = conectar(cfg)
    def foto():
        return [[dict(f) for f in conn.execute(q).fetchall()] for q in (
            "SELECT * FROM solicitudes ORDER BY 1", "SELECT * FROM solicitud_items ORDER BY 1", "SELECT * FROM pedidos ORDER BY 1",
            "SELECT * FROM recordatorios ORDER BY 1", "SELECT * FROM conversaciones_whatsapp ORDER BY 1",
            "SELECT * FROM auditoria ORDER BY 1")]
    sin_pedido, con_pedido = cotizar(cliente), cotizar(cliente, correo="otro@example.com")
    assert pedir(cliente, con_pedido).status_code == 201
    conn.execute("UPDATE pedidos SET reservado_hasta = now() - interval '1 hour'")
    antes = foto()
    for cot in (sin_pedido, con_pedido):
        assert cliente.get("/api/pedido", headers=enlace(cot)).status_code == 200
    assert foto() == antes


def test_el_enlace_muestra_el_estado_del_pedido(cliente, cfg):
    conn = conectar(cfg)
    estado = lambda cot: cliente.get("/api/pedido", headers=enlace(cot)).json()
    a, b = cotizar(cliente, 2), cotizar(cliente, correo="otro@example.com")
    assert pedir(cliente, a, total=256000).status_code == pedir(cliente, b).status_code == 201
    assert estado(a)["pedido"]["estado"] == "recibido"
    conn.execute("UPDATE pedidos SET confirmado_en = now(), confirmado_por = (SELECT MIN(usuario_id) FROM usuarios) WHERE solicitud_id = ?",
                 (a["id"],))
    assert estado(a)["pedido"]["estado"] == "confirmado"
    repetido = pedir(cliente, a, total=256000)  # ya lo llamaron: no se promete otra llamada
    assert repetido.status_code == 200 and "plazo" not in repetido.json()
    h = entrar(cliente, "asesor1")
    assert cliente.post(f"/api/solicitudes/{a['id']}/cierre", headers=h, json={
        "resultado": "ganada", "items_adicionales": [{"sku": "FR-101", "cantidad": 1}]}).status_code == 201
    assert cliente.post(f"/api/solicitudes/{b['id']}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h).status_code == 201
    entregado = estado(a)
    assert entregado["pedido"]["estado"] == "entregado" and entregado["motivo"] == "ya_pedida"
    # Los productos y el total son los de la venta, con lo que se agregó al cerrar.
    assert entregado["items"][0]["cantidad"] == 3 and entregado["total"] == 384000
    assert estado(b)["pedido"]["estado"] == "cancelado"
    for cot in (a, b):
        repetido = pedir(cliente, cot)
        assert repetido.status_code == 200 and "plazo" not in repetido.json()


def test_correo_del_asesor_trae_el_enlace(cliente, enviados):
    r = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()
    h = entrar(cliente, "asesor1")
    assert cliente.post(f"/api/solicitudes/{r['id']}/confirmar", headers=h, json={"borrador": "Le confirmo el precio."}).status_code == 200
    correo = next(d for t, d in enviados if t == "respuesta")
    vista = cliente.get("/api/pedido", headers=enlace(correo)).json()
    assert vista["codigo"] == r["codigo"] and vista["puede_pedir"] is True
    assert pedir(cliente, correo, total=vista["total"]).status_code == 201


def test_el_reintento_del_correo_trae_el_enlace(cliente, cfg, enviados):
    cot = cotizar(cliente)
    conectar(cfg).execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ?", (cot["id"],))
    enviados.clear()
    seguimiento.ciclo(cfg)
    assert [d["pedido_url"] for t, d in enviados if t == "respuesta"] == [cot["pedido_url"]]


@pytest.mark.parametrize("cambio", ["pedido", "cierre", "enviado"])
def test_un_recordatorio_se_revisa_justo_antes_de_enviarlo(cliente, cfg, monkeypatch, cambio):
    """Mientras sale el primer recordatorio, el otro cliente pide (o su cotización se cierra): el suyo ya no debe salir."""
    a, b = cotizar(cliente), cotizar(cliente, correo="otro@example.com")
    conn = conectar(cfg)
    conn.execute("UPDATE recordatorios SET programado_para = now() - interval '1 hour' WHERE numero = 1")
    h = entrar(cliente, "asesor1")
    salieron = []

    def lento(_cfg, tipo, datos):
        if tipo != "recordatorio":
            return True
        salieron.append(datos["solicitud_id"])
        if len(salieron) == 1:
            otra = b if datos["solicitud_id"] == a["id"] else a
            if cambio == "pedido":
                assert pedir(cliente, otra).status_code == 201
            elif cambio == "cierre":  # el estado basta, aunque el recordatorio no esté cancelado
                assert cliente.post(f"/api/solicitudes/{otra['id']}/cierre", headers=h,
                                    json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201
                conn.execute("UPDATE recordatorios SET cancelado = false WHERE solicitud_id = ?", (otra["id"],))
            else:
                conn.execute("UPDATE recordatorios SET enviado_en = now() WHERE solicitud_id = ? AND numero = 1", (otra["id"],))
        return True

    monkeypatch.setattr(make, "enviar", lento)
    assert seguimiento.ciclo(cfg)["recordatorios"] == 1
    assert len(salieron) == 1


# ---------- BR-20: máximo 3 pedidos creados en 24 horas desde la misma conexión ----------

LLENO = ("Ya se hicieron 3 pedidos desde esta conexión en las últimas 24 horas. Escríbanos o acérquese al mostrador"
         " y le ayudamos.")


def desde(cliente, ip) -> TestClient:
    """La misma aplicación y base, vista desde otra dirección."""
    return TestClient(cliente.app, client=(ip, 50000))


def cotizaciones(cliente, n) -> list[dict]:
    return [cotizar(cliente, correo=f"c{i}@example.com") for i in range(n)]


def envejecer(cfg, intervalo):
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as admin:  # la API no tiene UPDATE a propósito
        admin.execute("UPDATE carsystem.eventos_limite SET creado_en = now() - %s::interval WHERE clave LIKE 'pedido24h:%%'", (intervalo,))


def direcciones_guardadas(cfg) -> list[str]:
    return [f[0] for f in conectar(cfg).execute("SELECT clave FROM eventos_limite WHERE starts_with(clave, 'pedido24h:') ORDER BY 1").fetchall()]


def test_el_cuarto_pedido_del_dia_se_rechaza_y_no_aparta_nada(cliente, cfg, enviados):
    cots = cotizaciones(cliente, 4)
    assert [pedir(cliente, c).status_code for c in cots[:3]] == [201] * 3
    enviados.clear()
    r = pedir(cliente, cots[3])
    assert r.status_code == 429 and mensaje_error(r) == LLENO
    assert fila_pedido(cfg, cots[3]["id"]) is None and disponible(conectar(cfg)) == (12, 3, 9) and enviados == []
    assert conectar(cfg).execute("SELECT COUNT(*) FROM recordatorios WHERE solicitud_id = ? AND cancelado", (cots[3]["id"],)).fetchone()[0] == 0
    repetido = pedir(cliente, cots[0])  # el que ya existe se sigue respondiendo con el límite lleno
    assert repetido.status_code == 200 and repetido.json()["pedido"]["estado"] == "recibido"


def test_repetir_o_fallar_no_gasta_el_limite(cliente, cfg, monkeypatch):
    from app.reglas import pedidos

    a, b, c, vencida = cotizaciones(cliente, 4)
    conectar(cfg).execute("UPDATE solicitudes SET vigencia_hasta = now() - interval '1 minute' WHERE solicitud_id = ?", (vencida["id"],))
    assert [pedir(cliente, x).status_code for x in (a, a, a)] == [201, 200, 200]
    assert pedir(cliente, vencida).status_code == 409
    assert pedir(cliente, b, total=1).status_code == 409
    assert pedir(cliente, b, telefono="123").status_code == 422
    with monkeypatch.context() as m:
        m.setattr(pedidos, "auditar", lambda *x: 1 / 0)  # falla después de anotar el pedido: se deshace todo
        with pytest.raises(ZeroDivisionError):
            pedir(cliente, b)
    assert len(direcciones_guardadas(cfg)) == 1
    assert [pedir(cliente, x).status_code for x in (b, c)] == [201, 201]


def test_a_las_24_horas_se_puede_pedir_otra_vez_y_el_ciclo_borra_las_direcciones(cliente, cfg):
    otra = desde(cliente, "203.0.113.50")
    a, b, c, d, e = cotizaciones(cliente, 5)
    assert pedir(otra, a).status_code == 201
    assert [pedir(cliente, x).status_code for x in (b, c, d)] == [201] * 3
    envejecer(cfg, "23 hours 59 minutes")
    assert pedir(cliente, e).status_code == 429
    envejecer(cfg, "24 hours 1 second")
    assert pedir(cliente, e).status_code == 201
    assert len(direcciones_guardadas(cfg)) == 5  # crear ya no borra: lo hace el ciclo
    assert borrar_eventos_vencidos(conectar(cfg)) == 0  # el plazo de borrado es una hora más largo que la ventana
    envejecer(cfg, "25 hours 1 second")
    assert borrar_eventos_vencidos(conectar(cfg)) == 5
    assert direcciones_guardadas(cfg) == []  # ni las propias ni la de la otra conexión


def test_dos_pedidos_a_la_vez_por_el_tercer_lugar(cliente, cfg):
    from app.api.pedidos import PedidoIn
    from app.reglas import pedidos

    a, b, c, d = cotizaciones(cliente, 4)
    assert pedir(cliente, a).status_code == pedir(cliente, b).status_code == 201
    salida = threading.Barrier(2)

    def intento(sid):
        conn = conectar(cfg)
        try:
            salida.wait(10)
            return pedidos.crear(conn, sid, PedidoIn(**cuerpo()), "testclient")
        except HTTPException as e:
            return e.status_code
        finally:
            conn.close()

    with ThreadPoolExecutor(2) as hilos:
        assert sorted(hilos.map(intento, (c["id"], d["id"])), key=str) == [429, True]
    assert conectar(cfg).execute("SELECT COUNT(*) FROM pedidos").fetchone()[0] == 3


@pytest.mark.parametrize("misma, ajena", [
    (["2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:2:a:b:c:d"], "2001:db8:1:3::1"),
    (["203.0.113.7", "::ffff:203.0.113.7", "203.0.113.7"], "203.0.113.8")])
def test_que_cuenta_como_la_misma_conexion(cliente, misma, ajena):
    cots = cotizaciones(cliente, 5)
    assert [pedir(desde(cliente, ip), c).status_code for ip, c in zip(misma, cots)] == [201] * 3
    assert pedir(desde(cliente, misma[1]), cots[3]).status_code == 429
    assert pedir(desde(cliente, ajena), cots[4]).status_code == 201


@pytest.mark.parametrize("ip, clave", [
    ("203.0.113.7", "203.0.113.7"), ("::ffff:203.0.113.7", "203.0.113.7"), ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
    ("fe80::1%eth0", "fe80::/64"), ("?", "?"), ("testclient", "testclient")])
def test_clave_de_conexion(ip, clave):
    from app.auth.seguridad import conexion_de
    assert conexion_de(ip) == clave


# ---------- TASK-PEDIDO-04: el personal ve, confirma y cierra los pedidos web ----------

def fila_bandeja(cliente, sid, estado="pendientes") -> dict | None:
    return next((s for s in cliente.get("/api/bandeja", params={"estado": estado}).json() if s["id"] == sid), None)


def confirmar(cliente, h, sid):
    return cliente.post(f"/api/solicitudes/{sid}/pedido/confirmar", headers=h)


def ganar(cliente, h, sid, usar=None, **cambios):
    """usar: las unidades apartadas sin confirmar que acepta el personal, {sku: unidades}. None: no manda el campo."""
    datos = {"resultado": "ganada", **cambios} | ({} if usar is None else {"usar_apartadas_sin_confirmar": usar})
    return cliente.post(f"/api/solicitudes/{sid}/cierre", json=datos, headers=h)


def marca(r) -> str | None:
    """La marca legible por la página: la venta se puede cerrar si el asesor acepta usar lo apartado sin confirmar."""
    assert r.status_code == 409, r.text
    return r.json()["error"].get("campos", {}).get("usar_apartadas_sin_confirmar")


def pide(r) -> dict[str, int]:
    """Las unidades que hay que aceptar, tal como las lee la página: de las claves, sin interpretar el texto del aviso."""
    campos = r.json()["error"].get("campos", {})
    assert all(type(v) is str for v in campos.values())  # el formato común: campo → texto
    return {k.removeprefix(MARCA): int(v) for k, v in campos.items() if k.startswith(MARCA)}


MARCA = "usar_apartadas_sin_confirmar."
DE_SOBRA = {"FR-101": 99, "FR-102": 99, "FI-601": 99}


def auditados(cfg, accion) -> list[dict]:
    return [dict(f) for f in conectar(cfg).execute("SELECT * FROM auditoria WHERE accion = ? ORDER BY auditoria_id", (accion,)).fetchall()]


def id_de(cfg, usuario) -> int:
    return conectar(cfg).execute("SELECT usuario_id FROM usuarios WHERE usuario = ?", (usuario,)).fetchone()[0]


def con_pedido(cliente, cfg, cantidad, correo, **reserva) -> int:
    sid = cotizar(cliente, cantidad, correo=correo)["id"]
    insertar_pedido(conectar(cfg), sid, **reserva)
    return sid


def test_pedido_sale_primero_en_la_bandeja(cliente, cfg):
    urgente = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()["id"]
    conectar(cfg).execute("UPDATE solicitudes SET urgencia = 'alta' WHERE solicitud_id = ?", (urgente,))
    cot = cotizar(cliente, correo="otro@example.com")
    entrar(cliente, "asesor1")
    assert fila_bandeja(cliente, cot["id"]) is None  # sin pedido no requiere acción
    creado = pedir(cliente, cot).json()["pedido"]
    lista = cliente.get("/api/bandeja").json()
    assert [s["id"] for s in lista] == [cot["id"], urgente]
    assert lista[0]["pedido"] == {
        "entrega": "domicilio", "telefono": "3001112233", "telefono_verificado": False, "municipio": "Medellín",
        "direccion": "Calle 10 # 20-30", "notas": "Portería", "creado_en": creado["creado_en"],
        "reservado_hasta": creado["reservado_hasta"], "reserva_vencida": False, "confirmado_en": None}
    assert lista[1]["pedido"] is None
    assert not [k for k in lista[0] if k.startswith("pedido_")]


def test_confirmar_pedido(cliente, cfg):
    cot = cotizar(cliente)
    pedir(cliente, cot)
    h = entrar(cliente, "asesor1")
    r = confirmar(cliente, h, cot["id"])
    assert r.status_code == 200 and set(r.json()) == {"confirmado_en"}, r.text
    assert fila_bandeja(cliente, cot["id"]) is None
    abierta = fila_bandeja(cliente, cot["id"], "abiertas")
    assert abierta["pedido"]["confirmado_en"] == r.json()["confirmado_en"] and abierta["pedido"]["telefono"] == "3001112233"
    assert cliente.get("/api/pedido", headers=enlace(cot)).json()["pedido"]["estado"] == "confirmado"
    conectar(cfg).execute("UPDATE pedidos SET confirmado_en = confirmado_en - interval '1 hour'")  # para distinguirlo de «ahora»
    primero = fila_bandeja(cliente, cot["id"], "abiertas")["pedido"]["confirmado_en"]
    repetido = confirmar(cliente, entrar(cliente, "gerente1"), cot["id"])
    assert repetido.status_code == 200 and repetido.json() == {"confirmado_en": primero} != r.json()
    assert fila_pedido(cfg, cot["id"])["confirmado_por"] == id_de(cfg, "asesor1")
    eventos = auditados(cfg, "confirmar_pedido")
    assert [(e["usuario_id"], e["tabla"], e["registro_id"], e["antes"], e["despues"]) for e in eventos] == [
        (id_de(cfg, "asesor1"), "solicitudes", str(cot["id"]), None, None)]
    todo = str([dict(f) for f in conectar(cfg).execute("SELECT * FROM auditoria").fetchall()])
    assert not [d for d in ("3001112233", "Calle 10", "Portería") if d in todo]


def test_confirmar_dos_veces_a_la_vez_se_audita_una(cliente, cfg):
    sid = con_pedido(cliente, cfg, 1, "a@example.com")
    h = entrar(cliente, "asesor1")
    with ThreadPoolExecutor(4) as hilos:
        respuestas = list(hilos.map(lambda _: confirmar(cliente, h, sid), range(4)))
    assert {r.status_code for r in respuestas} == {200} and len({r.json()["confirmado_en"] for r in respuestas}) == 1
    assert len(auditados(cfg, "confirmar_pedido")) == 1


def test_confirmar_exige_sesion_y_csrf(cliente, cfg):
    sid = con_pedido(cliente, cfg, 1, "a@example.com")
    assert confirmar(cliente, {}, sid).status_code == 401
    entrar(cliente, "asesor1")
    assert confirmar(cliente, {}, sid).status_code == 403
    assert confirmar(cliente, {"X-CSRF-Token": "x"}, sid).status_code == 403
    assert fila_pedido(cfg, sid)["confirmado_en"] is None and auditados(cfg, "confirmar_pedido") == []


def test_confirmar_con_reserva_vencida(cliente, cfg):
    a, b = (con_pedido(cliente, cfg, 7, f"{x}@example.com", reservado="-1 minute") for x in "ab")
    h = entrar(cliente, "asesor1")
    assert fila_bandeja(cliente, a)["pedido"]["reserva_vencida"] is True
    assert confirmar(cliente, h, a).status_code == 200
    assert fila_bandeja(cliente, a, "abiertas")["pedido"]["reserva_vencida"] is False  # confirmado: las unidades siguen apartadas
    r = confirmar(cliente, h, b)
    assert r.status_code == 409 and mensaje_error(r) == (
        "No alcanzan las unidades para confirmar este pedido: FR-101 Pastillas de freno delanteras (pide 7, quedan 5).")
    assert fila_pedido(cfg, b)["confirmado_en"] is None and fila_bandeja(cliente, b)  # sigue en la bandeja


def test_confirmar_revisa_todos_los_productos_aunque_la_reserva_siga_activa(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente, 5)["id"]
    agregar_item(conn, sid, "FI-601", 3)
    agregar_item(conn, sid, "FR-102", 1, 500000)
    insertar_pedido(conn, sid)
    conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -10, 'prueba')")
    conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota)"
                 " SELECT sku, 'garantia', -saldo, 'prueba' FROM saldo_actual WHERE sku = 'FI-601'")
    r = confirmar(cliente, entrar(cliente, "asesor1"), sid)
    assert r.status_code == 409
    assert "FR-101 Pastillas de freno delanteras (pide 5, quedan 2)" in mensaje_error(r) and "(pide 3, quedan 0)" in mensaje_error(r)
    assert "FR-102" not in mensaje_error(r)


def test_confirmar_sin_pedido_o_cerrada(cliente, cfg):
    sin_pedido = cotizar(cliente)["id"]
    h = entrar(cliente, "asesor1")
    for sid in (sin_pedido, 999999):
        assert confirmar(cliente, h, sid).status_code == 404
    for i, confirmado in enumerate((False, True)):
        sid = con_pedido(cliente, cfg, 1, f"c{i}@example.com", confirmado=confirmado)
        assert cliente.post(f"/api/solicitudes/{sid}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h).status_code == 201
        r = confirmar(cliente, h, sid)
        assert r.status_code == 409 and mensaje_error(r) == "La solicitud ya está cerrada."
    assert auditados(cfg, "confirmar_pedido") == []


def test_estado_entregado_y_cancelado(cliente, cfg):
    a, b = cotizar(cliente, 2), cotizar(cliente, 3, correo="otro@example.com")
    assert pedir(cliente, a, total=256000).status_code == pedir(cliente, b, total=384000).status_code == 201
    h = entrar(cliente, "asesor1")
    assert confirmar(cliente, h, a["id"]).status_code == confirmar(cliente, h, b["id"]).status_code == 200
    assert disponible(conectar(cfg)) == (12, 5, 7)  # confirmar no descuenta existencias
    estado = lambda cot: cliente.get("/api/pedido", headers=enlace(cot)).json()["pedido"]["estado"]
    assert ganar(cliente, h, a["id"]).status_code == 201
    assert estado(a) == "entregado" and disponible(conectar(cfg)) == (10, 3, 7)
    assert ganar(cliente, h, a["id"]).status_code == 409 and disponible(conectar(cfg)) == (10, 3, 7)
    r = cliente.post(f"/api/solicitudes/{b['id']}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h)
    assert r.status_code == 201 and estado(b) == "cancelado" and disponible(conectar(cfg)) == (10, 0, 10)


def test_cerradas_sin_datos_de_entrega(cliente, cfg):
    cots = [cotizar(cliente), cotizar(cliente, correo="otro@example.com")]
    for c in cots:
        assert pedir(cliente, c).status_code == 201
    h = entrar(cliente, "asesor1")
    cierres = [ganar(cliente, h, cots[0]["id"]),
               cliente.post(f"/api/solicitudes/{cots[1]['id']}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h)]
    r = cliente.get("/api/bandeja", params={"estado": "cerradas"})
    assert {s["id"]: s["pedido"] for s in r.json()} == {c["id"]: None for c in cots}
    for texto in [r.text, cliente.get("/api/bandeja").text, cliente.get("/api/bandeja", params={"estado": "abiertas"}).text,
                  *[c.text for c in cierres], *[confirmar(cliente, h, c["id"]).text for c in cots]]:
        assert not [d for d in ("3001112233", "Calle 10", "Portería") if d in texto]


def test_un_pedido_confirmado_con_correo_pendiente_no_pasa_adelante(cliente, cfg):
    """Sigue en pendientes por el correo, en su orden normal; solo los pedidos por confirmar van primero."""
    sid = con_pedido(cliente, cfg, 1, "a@example.com", confirmado=True)
    conectar(cfg).execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ?", (sid,))
    urgente = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()["id"]
    conectar(cfg).execute("UPDATE solicitudes SET urgencia = 'alta' WHERE solicitud_id = ?", (urgente,))
    entrar(cliente, "asesor1")
    assert [s["id"] for s in cliente.get("/api/bandeja").json()] == [urgente, sid]


def test_la_bandeja_dice_cuanto_apartan_los_otros_pedidos(cliente, cfg):
    conn = conectar(cfg)
    propia = con_pedido(cliente, cfg, 1, "a@example.com")
    agregar_item(conn, propia, "FI-601", 1)
    con_pedido(cliente, cfg, 2, "b@example.com")
    con_pedido(cliente, cfg, 3, "c@example.com", confirmado=True)
    con_pedido(cliente, cfg, 4, "d@example.com", reservado="-1 minute")  # vencida: no aparta
    sin_pedido = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()["id"]
    entrar(cliente, "asesor1")
    cuentas = lambda s: {i["sku"]: (i["existencias"], i["reservado_otros"], i["reservado_otros_confirmado"]) for i in s["items"]}
    fila = cuentas(fila_bandeja(cliente, propia))
    assert fila["FR-101"] == (12, 5, 3) and fila["FI-601"][1:] == (0, 0)
    assert cuentas(fila_bandeja(cliente, sin_pedido))["FR-101"] == (12, 6, 3)


def test_la_bandeja_muestra_la_condicion_de_pago(cliente, cfg):
    """Quien sabe el correo de un cliente con crédito puede pedir a su nombre con otro teléfono: la pantalla debe avisar."""
    cot = cotizar(cliente)
    conectar(cfg).execute("UPDATE clientes SET condicion_pago = 'Crédito', dias_credito = 30 WHERE correo = 'taller@example.com'")
    contado = cotizar(cliente, correo="otro@example.com")
    assert pedir(cliente, cot).status_code == pedir(cliente, contado).status_code == 201
    entrar(cliente, "asesor1")
    datos = lambda c: (lambda f: (f["condicion_pago"], f["dias_credito"], f["pedido"]["telefono_verificado"]))(fila_bandeja(cliente, c["id"]))
    assert datos(cot) == ("Crédito", 30, False) and datos(contado) == ("Contado", 0, False)


# ---------- BR-19: vender en el mostrador unidades apartadas por pedidos sin confirmar ----------

def test_la_venta_avisa_y_puede_usar_lo_apartado_sin_confirmar(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    a = con_pedido(cliente, cfg, 2, "a@example.com")
    b = con_pedido(cliente, cfg, 4, "b@example.com")
    h = entrar(cliente, "asesor1")
    for usar in (None, {}):
        r = ganar(cliente, h, venta, usar)
        assert pide(r) == {"FR-101": 2}
        assert marca(r) == "Esta venta usaría 2 de las 6 unidades de FR-101 apartadas por pedidos sin confirmar."
        assert mensaje_error(r) == "No hay existencias suficientes de FR-101 (quedan 12, 6 reservadas para otros pedidos)."
    assert disponible(conectar(cfg)) == (12, 6, 6) and auditados(cfg, "cierre_ganada") == []
    r = ganar(cliente, h, venta, pide(r))
    assert r.status_code == 201 and r.json()["valor_cop"] == 8 * CON_2_PCT, r.text
    assert disponible(conectar(cfg)) == (4, 6, 0)
    evento, = auditados(cfg, "cierre_ganada")
    assert evento["usuario_id"] == id_de(cfg, "asesor1") and json.loads(evento["despues"]) == {
        "estado": "ganada", "motivo": None, "valor_cop": 8 * CON_2_PCT,
        "apartadas_sin_confirmar": {"FR-101": 2}, "pedidos_afectados": [a, b]}  # 6 libres + 2 apartadas
    for sid in (a, b):  # siguen en la bandeja, sin cambios
        assert fila_bandeja(cliente, sid)["pedido"]["confirmado_en"] is None


def test_la_venta_nunca_usa_lo_confirmado(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 5, "a@example.com", confirmado=True)
    con_pedido(cliente, cfg, 4, "b@example.com")
    h = entrar(cliente, "asesor1")
    for usar in ({}, DE_SOBRA):
        assert marca(r := ganar(cliente, h, venta, usar)) is None and pide(r) == {}
    justa = cotizar_cantidad(cliente, 3).json()["id"]  # 12 − 9 = 3 libres
    r = ganar(cliente, h, justa, {"FR-101": 4}, items_adicionales=[{"sku": "FR-101", "cantidad": 4}])  # 7 = 12 − 5 confirmadas
    assert r.status_code == 201, r.text
    assert disponible(conectar(cfg))[0] == 5


def test_sin_saldo_fisico_no_hay_marca(cliente, cfg):
    venta = cotizar(cliente, 1)["id"]
    con_pedido(cliente, cfg, 5, "a@example.com")
    h = entrar(cliente, "asesor1")
    for usar in ({}, DE_SOBRA):
        r = ganar(cliente, h, venta, usar, items_adicionales=[{"sku": "FR-101", "cantidad": 12}])
        assert marca(r) is None and mensaje_error(r) == (
            "No hay existencias suficientes de FR-101 (quedan 12, 5 reservadas para otros pedidos).")
    assert "campos" not in r.json()["error"]


@pytest.mark.parametrize("usar", [None, {}, {"FR-101": 5}])
def test_una_venta_que_no_necesita_lo_apartado_no_registra_nada_extra(cliente, cfg, usar):
    venta = cotizar(cliente, 7)["id"]
    con_pedido(cliente, cfg, 5, "a@example.com")
    assert ganar(cliente, entrar(cliente, "asesor1"), venta, usar).status_code == 201
    assert set(json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])) == {"estado", "motivo", "valor_cop"}


def test_varios_productos_todo_o_nada(cliente, cfg):
    conn = conectar(cfg)
    saldo = lambda sku: disponible(conn, sku)[0]
    venta = cotizar(cliente, 8)["id"]
    a = con_pedido(cliente, cfg, 5, "a@example.com")
    agregar_item(conn, a, "FI-601", 10)
    b = con_pedido(cliente, cfg, 1, "b@example.com")
    agregar_item(conn, b, "FR-102", 9, 500000)
    antes = {s: saldo(s) for s in ("FR-101", "FI-601", "FR-102")}
    h = entrar(cliente, "asesor1")
    extra = [{"sku": "FI-601", "cantidad": antes["FI-601"] - 8}]  # libres: saldo − 10
    r = ganar(cliente, h, venta, items_adicionales=extra)
    assert marca(r) == "Esta venta usaría 2 de las 10 unidades de FI-601 y 2 de las 6 unidades de FR-101 apartadas por pedidos sin confirmar."
    assert pide(r) == {"FI-601": 2, "FR-101": 2}
    # Un tercer producto que no alcanza ni usando lo apartado: no se ofrece ni se vende nada.
    for usar in ({}, DE_SOBRA):
        r = ganar(cliente, h, venta, usar, items_adicionales=[*extra, {"sku": "FR-102", "cantidad": antes["FR-102"] + 1}])
        assert marca(r) is None and "FR-102" in mensaje_error(r)
    assert {s: saldo(s) for s in antes} == antes
    assert conn.execute("SELECT COUNT(*) FROM solicitud_items WHERE solicitud_id = ?", (venta,)).fetchone()[0] == 1
    assert ganar(cliente, h, venta, {"FI-601": 2, "FR-101": 2}, items_adicionales=extra).status_code == 201
    evento = json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])
    assert evento["apartadas_sin_confirmar"] == {"FI-601": 2, "FR-101": 2} and evento["pedidos_afectados"] == [a, b]
    assert saldo("FR-101") == 4 and saldo("FI-601") == 8


# JSON crudo: así llegan también una clave repetida o 2.0, que un dict de Python no puede representar.
@pytest.mark.parametrize("valor", ["true", "false", "1", '"yes"', "null", "[]", '[{"sku": "FR-101", "unidades": 2}]', '{"FR-101": true}',
                                   '{"FR-101": 0}', '{"FR-101": -2}', '{"FR-101": 2.5}', '{"FR-101": 2.0}', '{"FR-101": "2"}',
                                   '{"FR-101": null}', '{"FR-101": 10001}', '{"fr-101": 2}', '{"": 2}', '{"FR-101": 2, "X": 2}'])
def test_una_aceptacion_invalida_se_rechaza(cliente, cfg, valor):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    r = cliente.post(f"/api/solicitudes/{venta}/cierre", headers=entrar(cliente, "asesor1") | {"Content-Type": "application/json"},
                     content='{"resultado": "ganada", "usar_apartadas_sin_confirmar": %s}' % valor)
    assert r.status_code == 422 and all(k.startswith("usar_apartadas_sin_confirmar") for k in r.json()["error"]["campos"]), r.text
    assert disponible(conectar(cfg)) == (12, 6, 6) and auditados(cfg, "cierre_ganada") == []


def test_una_clave_repetida_vale_por_la_ultima_y_un_sku_ajeno_no_da_permiso(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    h = entrar(cliente, "asesor1") | {"Content-Type": "application/json"}
    for valor in ('{"FR-101": 9, "FR-101": 1}', '{"FR-102": 50}', '{"ZZ-999": 50}'):
        r = cliente.post(f"/api/solicitudes/{venta}/cierre", headers=h, content='{"resultado": "ganada", "usar_apartadas_sin_confirmar": %s}' % valor)
        assert r.status_code == 409 and pide(r) == {"FR-101": 2}, r.text
    assert ganar(cliente, h, venta, {"FR-101": 2, "ZZ-999": 50}).status_code == 201
    assert json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])["apartadas_sin_confirmar"] == {"FR-101": 2}


@pytest.mark.parametrize("aceptadas, estado", [(1, 409), (2, 201), (3, 201)])
def test_la_aceptacion_cubre_esas_unidades_o_menos(cliente, cfg, aceptadas, estado):
    """Necesita 2. La auditoría guarda las usadas, no las aceptadas."""
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    assert ganar(cliente, entrar(cliente, "asesor1"), venta, {"FR-101": aceptadas}).status_code == estado
    assert disponible(conectar(cfg))[0] == (12 if estado == 409 else 4)
    assert [json.loads(e["despues"])["apartadas_sin_confirmar"] for e in auditados(cfg, "cierre_ganada")] == [{"FR-101": 2}] * (estado == 201)


def test_si_llega_otro_pedido_con_el_aviso_abierto_se_pregunta_otra_vez(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    h = entrar(cliente, "asesor1")
    vieja = pide(ganar(cliente, h, venta))
    insertar_pedido(conectar(cfg), cotizar_cantidad(cliente, 3, correo="b@example.com").json()["id"])
    for _ in range(2):  # repetir la aceptación vieja nunca alcanza
        r = ganar(cliente, h, venta, vieja)
        assert marca(r) == "Esta venta usaría 5 de las 9 unidades de FR-101 apartadas por pedidos sin confirmar."
        assert vieja == {"FR-101": 2} and pide(r) == {"FR-101": 5}
    conn = conectar(cfg)
    assert disponible(conn) == (12, 9, 3) and auditados(cfg, "cierre_ganada") == []
    assert conn.execute("SELECT estado FROM solicitudes WHERE solicitud_id = ?", (venta,)).fetchone()[0] == "precio_enviado"
    assert ganar(cliente, h, venta, pide(r)).status_code == 201


def test_si_cambia_la_cantidad_de_la_solicitud_se_pregunta_otra_vez(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    h = entrar(cliente, "asesor1")
    vieja = pide(ganar(cliente, h, venta))
    conectar(cfg).execute("UPDATE solicitud_items SET cantidad = 9 WHERE solicitud_id = ?", (venta,))
    assert pide(ganar(cliente, h, venta, vieja)) == {"FR-101": 3}
    conectar(cfg).execute("UPDATE solicitud_items SET cantidad = 7 WHERE solicitud_id = ?", (venta,))
    assert ganar(cliente, h, venta, vieja).status_code == 201  # menos de lo aceptado


def test_dos_productos_y_uno_pasa_de_lo_aceptado(cliente, cfg):
    conn = conectar(cfg)
    venta = cotizar(cliente, 8)["id"]
    a = con_pedido(cliente, cfg, 6, "a@example.com")
    saldo = disponible(conn, "FI-601")[0]
    agregar_item(conn, a, "FI-601", 10)
    extra = [{"sku": "FI-601", "cantidad": saldo - 8}]  # usa 2
    h = entrar(cliente, "asesor1")
    for usar in ({"FR-101": 2}, {"FI-601": 2}, {"FR-101": 2, "FI-601": 1}, {"FR-101": 1, "FI-601": 50}):
        r = ganar(cliente, h, venta, usar, items_adicionales=extra)
        assert marca(r) and pide(r) == {"FI-601": 2, "FR-101": 2}, usar  # el aviso trae todo, no solo lo que falta
    assert disponible(conn)[0] == 12 and disponible(conn, "FI-601")[0] == saldo
    assert conn.execute("SELECT COUNT(*) FROM solicitud_items WHERE solicitud_id = ?", (venta,)).fetchone()[0] == 1


def test_dos_cierres_a_la_vez_por_lo_mismo_apartado(cliente, cfg):
    """Los dos vieron «usaría 2»: gana el primero y al segundo se le pregunta por lo que de verdad usaría."""
    a, b = (cotizar(cliente, 5, correo=f"{x}@example.com")["id"] for x in "xy")
    con_pedido(cliente, cfg, 9, "p@example.com")
    h = entrar(cliente, "asesor1")
    vistas = [pide(ganar(cliente, h, x)) for x in (a, b)]
    assert vistas == [{"FR-101": 2}] * 2
    primero, segundo = en_orden(cfg, *(lambda x=x, v=v: ganar(cliente, h, x, v) for x, v in zip((a, b), vistas)))
    assert primero.status_code == 201 and marca(segundo) and pide(segundo) == {"FR-101": 5}
    assert disponible(conectar(cfg))[0] == 7 and len(auditados(cfg, "cierre_ganada")) == 1


def test_el_mismo_cierre_dos_veces_a_la_vez_vende_una(cliente, cfg):
    venta = cotizar(cliente, 8)["id"]
    con_pedido(cliente, cfg, 6, "a@example.com")
    h = entrar(cliente, "asesor1")
    r = en_orden(cfg, *[lambda: ganar(cliente, h, venta, {"FR-101": 2})] * 2)
    assert [x.status_code for x in r] == [201, 409] and mensaje_error(r[1]) == "La solicitud ya está cerrada." and pide(r[1]) == {}
    assert disponible(conectar(cfg))[0] == 4


def test_un_pedido_confirmado_siempre_tiene_sus_unidades(cliente, cfg):
    """Dos pedidos de 6 y una venta de mostrador de 6: queda para uno. Confirma el primero que llegue, sea cual sea."""
    venta = cotizar(cliente, 6, correo="m@example.com")["id"]
    a, b = (con_pedido(cliente, cfg, 6, f"{x}@example.com") for x in "ab")
    g = entrar(cliente, "gerente1")
    assert ganar(cliente, g, venta, {"FR-101": 6}).status_code == 201
    assert disponible(conectar(cfg)) == (6, 12, 0)
    assert confirmar(cliente, g, b).status_code == 200  # la reserva sin confirmar de A no lo impide
    r = confirmar(cliente, g, a)
    assert r.status_code == 409 and "FR-101 Pastillas de freno delanteras (pide 6, quedan 0)" in mensaje_error(r)
    assert marca(ganar(cliente, g, a, DE_SOBRA)) is None  # ni cerrándolo se le quitan las unidades a B
    assert ganar(cliente, g, b).status_code == 201  # sus unidades ya son suyas: se entrega sin aviso
    assert disponible(conectar(cfg))[0] == 0
    # A no queda bloqueado para siempre: cuando entra mercancía, se puede confirmar.
    entra = cliente.post("/api/existencias/FR-101/movimientos", json={"tipo": "entrada", "cantidad": 6, "nota": "Reposición"}, headers=g)
    assert entra.status_code == 201, entra.text
    assert confirmar(cliente, g, a).status_code == 200


def test_si_se_cancela_el_confirmado_el_otro_se_puede_confirmar(cliente, cfg):
    a, b = (con_pedido(cliente, cfg, 6, f"{x}@example.com") for x in "ab")
    conectar(cfg).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -6, 'prueba')")
    h = entrar(cliente, "asesor1")
    assert confirmar(cliente, h, a).status_code == 200 and confirmar(cliente, h, b).status_code == 409
    assert cliente.post(f"/api/solicitudes/{a}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h).status_code == 201
    assert confirmar(cliente, h, b).status_code == 200


@pytest.mark.parametrize("usar", [{}, {"FR-101": 5}])
def test_un_pedido_confirmado_se_entrega_sin_aviso(cliente, cfg, usar):
    propio = con_pedido(cliente, cfg, 5, "a@example.com", confirmado=True)
    con_pedido(cliente, cfg, 7, "b@example.com")
    conectar(cfg).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -7, 'prueba')")
    r = ganar(cliente, entrar(cliente, "asesor1"), propio, usar)  # queda justo lo suyo, y el otro sigue apartando 7
    assert r.status_code == 201, r.text
    assert set(json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])) == {"estado", "motivo", "valor_cop"}


def test_un_pedido_confirmado_con_una_unidad_mas_si_avisa(cliente, cfg):
    propio = con_pedido(cliente, cfg, 5, "a@example.com", confirmado=True)
    otro = con_pedido(cliente, cfg, 7, "b@example.com")
    h = entrar(cliente, "asesor1")
    extra = [{"sku": "FR-101", "cantidad": 1}]
    assert marca(ganar(cliente, h, propio, items_adicionales=extra)) == (
        "Esta venta usaría 1 de las 7 unidades de FR-101 apartadas por pedidos sin confirmar.")
    assert marca(ganar(cliente, h, propio, DE_SOBRA, items_adicionales=[{"sku": "FR-101", "cantidad": 8}])) is None  # 13 de 12
    assert ganar(cliente, h, propio, {"FR-101": 1}, items_adicionales=extra).status_code == 201
    evento = json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])
    assert evento["apartadas_sin_confirmar"] == {"FR-101": 1} and evento["pedidos_afectados"] == [otro]


def test_un_pedido_confirmado_con_otro_producto_apartado_si_avisa(cliente, cfg):
    conn = conectar(cfg)
    propio = con_pedido(cliente, cfg, 5, "a@example.com", confirmado=True)
    otro = con_pedido(cliente, cfg, 7, "b@example.com")
    agregar_item(conn, otro, "FI-601", disponible(conn, "FI-601")[0])
    h = entrar(cliente, "asesor1")
    extra = [{"sku": "FI-601", "cantidad": 2}]
    assert marca(ganar(cliente, h, propio, items_adicionales=extra)).startswith("Esta venta usaría 2 de las ")
    assert "FR-101" not in marca(ganar(cliente, h, propio, items_adicionales=extra))
    assert ganar(cliente, h, propio, {"FI-601": 2}, items_adicionales=extra).status_code == 201
    evento = json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])
    assert evento["apartadas_sin_confirmar"] == {"FI-601": 2} and evento["pedidos_afectados"] == [otro]


def test_un_pedido_sin_confirmar_si_avisa_al_cerrarlo(cliente, cfg):
    a, _ = (con_pedido(cliente, cfg, 6, f"{x}@example.com") for x in "ab")
    conectar(cfg).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -6, 'prueba')")
    assert "6 de las 6 unidades" in marca(ganar(cliente, entrar(cliente, "asesor1"), a))


def test_un_conteo_bajo_no_deja_entregar_lo_confirmado_por_otro(cliente, cfg):
    a, b = (con_pedido(cliente, cfg, 5, f"{x}@example.com", confirmado=True) for x in "ab")
    con_pedido(cliente, cfg, 2, "c@example.com")
    conectar(cfg).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -3, 'prueba')")
    h = entrar(cliente, "asesor1")
    assert [marca(ganar(cliente, h, x, DE_SOBRA)) for x in (a, b)] == [None, None]  # 9 − 5 del otro < 5


# ---------- La reserva y el plazo saltan los festivos (PD-03) ----------

def poner_reloj(monkeypatch, bogota: str) -> None:
    """La hora que leen el pedido, su plazo y la página de festivos. La base y la vigencia siguen con la real."""
    from app.agente import horario
    from app.api import listas
    from app.api import pedidos as api_pedidos
    from app.reglas import pedidos

    momento = datetime.fromisoformat(bogota).replace(tzinfo=horario.BOGOTA)

    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return momento.astimezone(tz)

    monkeypatch.setattr(pedidos, "datetime", Reloj)
    monkeypatch.setattr(api_pedidos, "datetime", Reloj)
    monkeypatch.setattr(listas, "_reloj", lambda: momento.astimezone(timezone.utc))


@pytest.mark.parametrize("ahora, plazo", [
    ("2026-12-07T10:00", "en los próximos 15 minutos"),          # lunes: el martes 8 es festivo
    ("2026-12-07T19:00", "el miércoles desde las 7:30 a. m."),
    ("2026-12-08T10:00", "mañana desde las 7:30 a. m.")])        # el festivo mismo
def test_un_pedido_junto_a_un_festivo_aparta_hasta_el_miercoles(cliente, enviados, monkeypatch, ahora, plazo):
    """Con los festivos que trae la base, no con unos de la prueba."""
    poner_reloj(monkeypatch, ahora)
    cot = cotizar(cliente)
    enviados.clear()
    r = pedir(cliente, cot)
    assert r.status_code == 201, r.text
    assert r.json()["pedido"]["reservado_hasta"] == "2026-12-09T23:00:00Z" and r.json()["plazo"] == plazo  # miércoles, 6 p. m.
    assert [d["plazo"] for tipo, d in enviados if tipo == "pedido"] == [plazo]


def test_un_festivo_registrado_despues_no_cambia_las_reservas_que_ya_existen(cliente, monkeypatch):
    """La fecha prometida se guarda con el pedido: agregar o quitar un festivo solo cuenta para los pedidos siguientes."""
    poner_reloj(monkeypatch, "2026-12-09T10:00")
    hasta = lambda c: cliente.get("/api/pedido", headers=enlace(c)).json()["pedido"]["reservado_hasta"]
    antes, despues, al_final = cotizaciones(cliente, 3)
    assert pedir(cliente, antes).status_code == 201 and hasta(antes) == "2026-12-10T23:00:00Z"
    h = entrar(cliente, "gerente1")
    assert cliente.post("/api/festivos", json={"fecha": "2026-12-10", "nombre": "Día cívico"}, headers=h).status_code == 201
    assert hasta(antes) == "2026-12-10T23:00:00Z"  # vence en el festivo: el pedido sigue en la bandeja
    assert antes["id"] in [f["id"] for f in cliente.get("/api/bandeja").json()]
    assert pedir(cliente, despues).status_code == 201 and hasta(despues) == "2026-12-11T23:00:00Z"
    assert cliente.delete("/api/festivos/2026-12-10", headers=h).status_code == 204
    assert hasta(despues) == "2026-12-11T23:00:00Z"
    assert pedir(cliente, al_final).status_code == 201 and hasta(al_final) == "2026-12-10T23:00:00Z"


def test_los_festivos_de_la_reserva_se_leen_dentro_de_la_transaccion(cliente, cfg, monkeypatch):
    """Con el bloqueo global tomado, el mismo que toma gerencia para cambiar un festivo."""
    from app.agente import horario
    from app.api.pedidos import PedidoIn
    from app.reglas import pedidos

    cot, leer, estados = cotizar(cliente), horario.festivos_de, []

    def anotar(conn):
        estados.append(conn._conn.info.transaction_status)
        otro = conectar(cfg)
        assert otro.execute("SELECT pg_try_advisory_lock(?)", (_BLOQUEO_ESCRITURA,)).fetchone()[0] == 0
        otro.close()
        return leer(conn)

    monkeypatch.setattr(horario, "festivos_de", anotar)
    assert pedidos.crear(conectar(cfg), cot["id"], PedidoIn(**cuerpo()), "203.0.113.9") is True
    assert estados == [psycopg.pq.TransactionStatus.INTRANS]


# ---------- Quien confirmó o cerró un pedido se va de la empresa (páginas Equipo y Usuarios) ----------

def test_un_asesor_que_se_va_no_rompe_los_pedidos_que_atendio(cliente, cfg, enviados):
    from tests.test_equipo import _guardado

    confirmado, cerrado, nuevo = cotizaciones(cliente, 3)
    assert [pedir(cliente, c).status_code for c in (confirmado, cerrado)] == [201, 201]
    se_va, jefe = desde(cliente, "203.0.113.60"), desde(cliente, "203.0.113.61")
    ha, hg = entrar(se_va, "asesor1"), entrar(jefe, "gerente1")
    asesor, gerente = id_de(cfg, "asesor1"), id_de(cfg, "gerente1")
    for uid, correo in ((asesor, "se-va@example.com"), (gerente, "sigue@example.com")):
        assert jefe.patch(f"/api/usuarios/{uid}", json={"correo": correo}, headers=hg).status_code == 200
    for c in (confirmado, cerrado):
        assert se_va.post(f"/api/solicitudes/{c['id']}/pedido/confirmar", headers=ha).status_code == 200
    assert ganar(se_va, ha, cerrado["id"]).status_code == 201
    avisados = lambda: [d["destinatarios"] for tipo, d in enviados if tipo == "aviso_asesor"]

    # En Equipo: la persona queda inactiva, pero su cuenta es otra cosa y sigue abierta (SR-35). Por eso la guía pide las dos.
    _guardado(jefe, hg, "E07", activo=False)
    assert fila_bandeja(se_va, confirmado["id"], "abiertas")["pedido"]["telefono"] == "3001112233"
    enviados.clear()
    assert pedir(cliente, nuevo).status_code == 201
    assert len(avisados()) == 1 and set(avisados()[0]) == {"se-va@example.com", "sigue@example.com"}

    # En Usuarios: sale de inmediato, deja de ver datos de entrega y de recibir avisos.
    assert jefe.patch(f"/api/usuarios/{asesor}", json={"activo": False}, headers=hg).status_code == 200
    assert se_va.get("/api/bandeja").status_code == 401
    assert se_va.post(f"/api/solicitudes/{nuevo['id']}/pedido/confirmar", headers=ha).status_code == 401
    enviados.clear()
    otro = cotizar(cliente, correo="otro-mas@example.com")
    assert pedir(desde(cliente, "203.0.113.62"), otro).status_code == 201
    assert avisados() == [["sigue@example.com"]]

    # Lo que hizo queda: el pedido sigue confirmado a su nombre, otra persona lo cierra y el historial dice quién cerró cada uno.
    f = fila_pedido(cfg, confirmado["id"])
    assert f["confirmado_por"] == asesor and f["confirmado_en"]
    assert cliente.get("/api/pedido", headers=enlace(confirmado)).json()["pedido"]["estado"] == "confirmado"
    assert ganar(jefe, hg, confirmado["id"]).status_code == 201
    assert [fila_bandeja(jefe, c["id"], "cerradas")["cerrada_por"] for c in (cerrado, confirmado)] == ["asesor1", "gerente1"]
    eventos = jefe.get("/api/auditoria", params={"accion": "confirmar_pedido"}).json()
    assert {(e["registro_id"], e["usuario"]) for e in eventos} == {(str(c["id"]), "asesor1") for c in (confirmado, cerrado)}


# ---------- Una PQR sobre una venta que fue un pedido web ----------

def test_una_pqr_no_muestra_los_datos_de_entrega_ni_impide_borrarlos(cliente, cfg):
    from app.reglas import pedidos

    cargada = conectar(cfg).execute("SELECT MAX(auditoria_id) FROM auditoria").fetchone()[0]  # la carga inicial nombra municipios
    sid = pedido_cerrado(cliente, cfg, edad="31 days")
    cid = conectar(cfg).execute("SELECT cliente_id FROM solicitudes WHERE solicitud_id = ?", (sid,)).fetchone()[0]
    h = entrar(cliente, "asesor1")
    opciones = cliente.get("/api/pqr/opciones", params={"cliente_id": cid})
    assert [v["id"] for v in opciones.json()["ventas"]] == [sid]
    alta = cliente.post("/api/pqr", headers=h, json={"cliente_id": cid, "solicitud_id": sid, "sku": "FR-101", "tipo": "Garantía",
                                                   "canal": "Web", "descripcion": "La pieza llegó rota", "acepta_ley_1581": True})
    assert alta.status_code == 201, alta.text
    ruta = f"/api/pqr/{alta.json()['id']}"
    lista = cliente.get("/api/pqr")
    assert alta.json()["codigo"] in lista.text
    cierre = cliente.post(f"{ruta}/cerrar", headers=h, json={"respuesta": "Se cambió la pieza"})
    assert cierre.status_code == 200
    auditoria = str([dict(f) for f in conectar(cfg).execute("SELECT * FROM auditoria WHERE auditoria_id > ?", (cargada,)).fetchall()])
    assert "crear_pqr" in auditoria and "cierre_ganada" in auditoria
    datos = ("3001112233", "Calle 10", "Portería", "Bello")
    antes = fila_pedido(cfg, sid)
    assert [antes[c] for c in DATOS] == ["3001112233", "Bello", "Calle 10 # 20-30", "Portería"]  # sí estaban guardados
    for salida in (opciones.text, alta.text, lista.text, cierre.text, cliente.get("/api/pqr", params={"estado": "cerradas"}).text, auditoria):
        assert not [d for d in datos if d in salida]
    for buscado in datos:  # la búsqueda tampoco los encuentra
        assert cliente.get("/api/pqr", params={"q": buscado}).json() == []
    assert pedidos.borrar_datos_vencidos(conectar(cfg)) == 1
    assert [fila_pedido(cfg, sid)[c] for c in DATOS] == [None] * 4
    f = next(x for x in cliente.get("/api/pqr").json() if x["codigo"] == alta.json()["codigo"])
    assert (f["solicitud_id"], f["estado"], f["descripcion"]) == (sid, "Cerrada", "La pieza llegó rota")


def test_el_diagnostico_no_muestra_los_datos_de_entrega(cliente, cfg):
    """DESIGN-TABLAS-01, parte 4: problemas de datos, entrevistas, publicaciones e instrucciones de la IA, antes y después del cierre."""
    cot = cotizar(cliente)
    datos = {"telefono": "3009998877", "municipio": "Bello", "direccion": "Calle 987 # 65-43", "notas": "Timbre del zaguán"}
    assert pedir(cliente, cot, entrega="domicilio", **datos).status_code == 201
    h = entrar(cliente, "gerente1")
    for cerrar_antes in (False, True):
        if cerrar_antes:
            assert ganar(cliente, h, cot["id"]).status_code == 201
        assert [fila_pedido(cfg, cot["id"])[c] for c in DATOS] == list(datos.values())  # sí están guardados
        for ruta in ("calidad-datos", "testimonios", "publicaciones", "instrucciones-ia"):
            r = cliente.get(f"/api/{ruta}")
            assert r.status_code == 200 and r.json() and cot["codigo"] not in r.text
            assert not [d for d in (datos["telefono"], datos["direccion"], datos["notas"]) if d in r.text]


def test_una_pqr_no_se_enlaza_a_un_pedido_web_sin_entregar(cliente, cfg):
    cot = cotizar(cliente)
    assert pedir(cliente, cot).status_code == 201
    cid = conectar(cfg).execute("SELECT cliente_id FROM solicitudes WHERE solicitud_id = ?", (cot["id"],)).fetchone()[0]
    h = entrar(cliente, "asesor1")
    antes = cliente.get("/api/bandeja").json()
    assert cliente.get("/api/pqr/opciones", params={"cliente_id": cid}).json()["ventas"] == []
    alta = {"cliente_id": cid, "tipo": "Petición", "canal": "Web", "descripcion": "Pregunta por su pedido", "acepta_ley_1581": True}
    r = cliente.post("/api/pqr", headers=h, json=alta | {"solicitud_id": cot["id"]})
    assert r.status_code == 422 and mensaje_error(r) == "Esa venta no es de este cliente."
    assert cliente.post("/api/pqr", headers=h, json=alta).status_code == 201  # sin enlazarla sí se registra
    assert cliente.get("/api/bandeja").json() == antes and fila_pedido(cfg, cot["id"])["telefono"] == "3001112233"


# ---------- Gerencia edita un producto que está en pedidos abiertos (página Productos) ----------

def editar_fr101(cliente, h, **cambios):
    datos = cliente.get("/api/productos/FR-101").json()
    cuerpo_put = {k: v for k, v in datos.items() if k not in ("sku", "precio_cop")} | cambios
    assert cliente.put("/api/productos/FR-101", json=cuerpo_put, headers=h).status_code == 200


def lo_que_ve_cada_pagina(cliente) -> tuple:
    """(catálogo, ficha, unidades libres en Existencias) de FR-101. Con sesión."""
    ex = next(e for e in cliente.get("/api/existencias").json() if e["sku"] == "FR-101")
    return (next(p for p in cliente.get("/api/catalogo").json() if p["sku"] == "FR-101")["disponible"],
            cliente.get("/api/catalogo/FR-101").json()["disponible"], ex["existencias"] - ex["reservado"])


@pytest.mark.parametrize("confirmar_antes", [False, True])
def test_editar_el_producto_no_cambia_el_total_aceptado(cliente, cfg, confirmar_antes):
    cot = cotizar(cliente, 2)
    assert pedir(cliente, cot, total=256_000).status_code == 201
    h = entrar(cliente, "gerente1")
    confirmar = lambda: cliente.post(f"/api/solicitudes/{cot['id']}/pedido/confirmar", headers=h)
    if confirmar_antes:
        assert confirmar().status_code == 200
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 300_000}, headers=h).status_code == 200
    # El costo nuevo deja el precio aceptado ($128.000) por debajo del mínimo de hoy: el pedido se respeta igual.
    editar_fr101(cliente, h, costo_promedio_cop=150_000, stock_minimo=50)
    assert conectar(cfg).execute("SELECT precio_minimo('FR-101')").fetchone()[0] > 128_000
    visto = cliente.get("/api/pedido", headers=enlace(cot)).json()
    assert visto["total"] == 256_000 and visto["items"][0]["precio_unitario"] == 128_000
    assert lo_que_ve_cada_pagina(cliente) == (True, True, 10)
    assert confirmar().status_code == 200
    r = ganar(cliente, h, cot["id"])
    assert r.status_code == 201 and r.json()["valor_cop"] == 256_000, r.text
    assert lo_que_ve_cada_pagina(cliente) == (True, True, 10)


# ---------- BR-21: el pedido conserva los nombres que aceptó el cliente ----------

HOY = "Pastillas <b>cerámicas</b> & \"Pro\" 'X'"


def nombre_en_enlace(cliente, cot) -> list[str]:
    return [i["producto"] for i in cliente.get("/api/pedido", headers=enlace(cot)).json()["items"]]


def nombres_en_bandeja(cliente, sid, estado) -> list[tuple]:
    return [(i["producto"], i["producto_hoy"]) for i in fila_bandeja(cliente, sid, estado)["items"]]


def guardados(cfg, sid) -> dict:
    return json.loads(conectar(cfg).execute("SELECT nombres_productos FROM pedidos WHERE solicitud_id = ?", (sid,)).fetchone()[0])


@pytest.mark.parametrize("resultado", ["ganada", "perdida"])
def test_cambiar_el_nombre_despues_del_pedido_no_cambia_lo_aceptado(cliente, cfg, resultado):
    cot, sin_pedido = cotizar(cliente), cotizar(cliente, correo="otro@example.com")
    antes = nombre_en_enlace(cliente, cot)
    assert pedir(cliente, cot).status_code == 201 and guardados(cfg, cot["id"]) == {"FR-101": antes[0]}
    h = entrar(cliente, "gerente1")
    assert nombres_en_bandeja(cliente, cot["id"], "pendientes") == [(antes[0], None)]
    editar_fr101(cliente, h, nombre=HOY)
    assert nombre_en_enlace(cliente, cot) == antes and nombre_en_enlace(cliente, sin_pedido) == [HOY]
    for estado in ("pendientes", "abiertas"):
        assert nombres_en_bandeja(cliente, cot["id"], estado) == [(antes[0], HOY)]
    assert nombres_en_bandeja(cliente, sin_pedido["id"], "abiertas") == [(HOY, None)]
    assert cliente.get("/api/catalogo/FR-101").json()["producto"] == HOY
    repetido = pedir(cliente, cot)  # conserva los primeros nombres
    assert repetido.status_code == 200 and repetido.json()["items"][0]["producto"] == antes[0] and guardados(cfg, cot["id"]) == {"FR-101": antes[0]}
    cierre = {"resultado": resultado} | ({"motivo": "Precio"} if resultado == "perdida" else {})
    assert cliente.post(f"/api/solicitudes/{cot['id']}/cierre", json=cierre, headers=h).status_code == 201
    assert nombre_en_enlace(cliente, cot) == antes
    assert nombres_en_bandeja(cliente, cot["id"], "cerradas") == [(antes[0], HOY)] and fila_bandeja(cliente, cot["id"], "cerradas")["pedido"] is None
    # El borrado de los 30 días no toca los nombres: no son datos personales.
    envejecer_cierre(cfg, cot["id"], "31 days")
    from app.reglas.pedidos import borrar_datos_vencidos
    assert borrar_datos_vencidos(conectar(cfg)) == 1 and nombre_en_enlace(cliente, cot) == antes
    editar_fr101(cliente, h, nombre=antes[0])
    assert nombres_en_bandeja(cliente, cot["id"], "cerradas") == [(antes[0], None)]


def test_sin_unidades_para_confirmar_se_dice_el_nombre_aceptado(cliente, cfg):
    """BR-21: el mismo nombre que muestran la bandeja y el enlace de ese pedido, no el que gerencia puso después."""
    cot = cotizar(cliente, 7)
    aceptado, = nombre_en_enlace(cliente, cot)
    assert pedir(cliente, cot, total=cot["precio_total"]).status_code == 201
    h = entrar(cliente, "gerente1")
    editar_fr101(cliente, h, nombre=HOY)
    conectar(cfg).execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, nota) VALUES ('FR-101', 'garantia', -7, 'prueba')")
    r = confirmar(cliente, h, cot["id"])
    assert r.status_code == 409 and mensaje_error(r) == (
        f"No alcanzan las unidades para confirmar este pedido: FR-101 {aceptado} (pide 7, quedan 5).")


def test_cambiar_el_nombre_antes_del_pedido_guarda_el_de_ese_momento(cliente, cfg):
    cot = cotizar(cliente)
    h = entrar(cliente, "gerente1")
    editar_fr101(cliente, h, nombre=HOY)
    r = pedir(cliente, cot)
    assert r.status_code == 201 and r.json()["items"][0]["producto"] == HOY and guardados(cfg, cot["id"]) == {"FR-101": HOY}
    editar_fr101(cliente, h, nombre="Otro nombre")
    assert nombre_en_enlace(cliente, cot) == [HOY] and nombres_en_bandeja(cliente, cot["id"], "abiertas") == [(HOY, "Otro nombre")]
    assert HOY not in str(auditados(cfg, "pedido_web"))


def test_dos_productos_y_uno_agregado_al_cerrar(cliente, cfg):
    cot = cotizar(cliente)
    conn = conectar(cfg)
    agregar_item(conn, cot["id"], "FI-601", 1)  # precio de prueba: el total de la cotización no cambia
    hoy = {f["sku"]: f["nombre"] for f in conn.execute("SELECT sku, nombre FROM productos").fetchall()}
    assert pedir(cliente, cot).status_code == 201 and guardados(cfg, cot["id"]) == {k: hoy[k] for k in ("FR-101", "FI-601")}
    h = entrar(cliente, "gerente1")
    editar_fr101(cliente, h, nombre=HOY)
    r = ganar(cliente, h, cot["id"], items_adicionales=[{"sku": "FR-102", "cantidad": 1}, {"sku": "FR-101", "cantidad": 1}])
    assert r.status_code == 201, r.text
    assert nombre_en_enlace(cliente, cot) == [hoy["FR-101"], hoy["FI-601"], hoy["FR-102"]]
    assert nombres_en_bandeja(cliente, cot["id"], "cerradas") == [(hoy["FR-101"], HOY), (hoy["FI-601"], None), (hoy["FR-102"], None)]
    assert set(guardados(cfg, cot["id"])) == {"FR-101", "FI-601"}  # lo agregado no tiene nombre aceptado: vale el de hoy


def test_el_cliente_no_manda_los_nombres(cliente, cfg):
    cot = cotizar(cliente)
    assert pedir(cliente, cot, nombres_productos={"FR-101": "Gratis"}).status_code == 422 and fila_pedido(cfg, cot["id"]) is None


@pytest.mark.parametrize("antes_de_pedir", [False, True])
def test_un_cambio_de_nombre_en_el_mismo_instante_deja_uno_de_los_dos(cliente, cfg, antes_de_pedir):
    """Con el cambio sin confirmar, el pedido no espera: guarda el nombre vigente. Confirmado antes, guarda el nuevo."""
    cot = cotizar(cliente)
    viejo = nombre_en_enlace(cliente, cot)[0]
    otro = conectar(cfg)
    otro.execute("BEGIN")
    otro.execute("UPDATE productos SET nombre = ? WHERE sku = 'FR-101'", (HOY,))
    if antes_de_pedir:
        otro.execute("COMMIT")
    assert pedir(cliente, cot).status_code == 201
    if not antes_de_pedir:
        otro.execute("COMMIT")
    assert guardados(cfg, cot["id"]) == {"FR-101": HOY if antes_de_pedir else viejo}


def test_un_conteo_que_deja_menos_de_lo_apartado_se_rechaza_con_un_mensaje_claro(cliente, cfg):
    sin_confirmar = cotizar(cliente, 5)
    assert pedir(cliente, sin_confirmar, total=sin_confirmar["precio_total"]).status_code == 201
    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/existencias/FR-101/movimientos", json={"tipo": "conteo", "cantidad": 3, "nota": "Conteo de prueba"}, headers=h)
    assert r.status_code == 201, r.text
    assert lo_que_ve_cada_pagina(cliente)[:2] == (False, False)
    r = cliente.post(f"/api/solicitudes/{sin_confirmar['id']}/pedido/confirmar", headers=h)
    assert r.status_code == 409 and "No alcanzan las unidades" in mensaje_error(r) and "quedan 3" in mensaje_error(r)
    r = ganar(cliente, h, sin_confirmar["id"])
    assert r.status_code == 409 and mensaje_error(r) == "No hay existencias suficientes de FR-101 (quedan 3)."


def test_el_aviso_con_una_sola_unidad_apartada(cliente, cfg):
    conn = conectar(cfg)
    venta = cotizar(cliente, 12)["id"]
    a = con_pedido(cliente, cfg, 1, "a@example.com")
    h = entrar(cliente, "asesor1")
    assert marca(ganar(cliente, h, venta)) == "Esta venta usaría la única unidad de FR-101 apartada por pedidos sin confirmar."
    agregar_item(conn, a, "FI-601", 3)
    extra = [{"sku": "FI-601", "cantidad": disponible(conn, "FI-601")[0]}]
    assert marca(ganar(cliente, h, venta, items_adicionales=extra)) == (
        "Esta venta usaría 3 de las 3 unidades de FI-601 y la única unidad de FR-101 apartadas por pedidos sin confirmar.")


def cien_iguales(cfg, sid, con_pedido_vencido=False) -> None:
    """100 copias más antiguas de una cotización. Como administrador y sin triggers: el reloj de v3 no deja elegir la fecha."""
    with psycopg.connect(cfg.database_url_admin) as admin:
        admin.execute("SET session_replication_role = replica")
        ids = admin.execute(
            "INSERT INTO carsystem.solicitudes (cliente_id, canal, estado, valor_cotizado, vigencia_hasta, first_message_at, price_sent_at,"
            " autoriza_datos) SELECT cliente_id, canal, estado, valor_cotizado, vigencia_hasta, first_message_at - interval '1 day',"
            " price_sent_at, true FROM carsystem.solicitudes, generate_series(1, 100) WHERE solicitud_id = %s RETURNING solicitud_id", (sid,)).fetchall()
        if con_pedido_vencido:
            admin.execute("INSERT INTO carsystem.pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
                          " SELECT x, 'recoger', '3001112233', 128000, now(), now() - interval '1 minute', '{\"FR-101\": \"Pastillas\"}' FROM unnest(%s::bigint[]) x",
                          ([i[0] for i in ids],))


def test_un_pedido_confirmado_no_se_pierde_entre_cien_cotizaciones(cliente, cfg):
    cien_iguales(cfg, cotizar(cliente, correo="viejo@example.com")["id"])
    sin_confirmar, cot = cotizar(cliente, correo="s@example.com"), cotizar(cliente, correo="otro@example.com")
    assert pedir(cliente, sin_confirmar).status_code == pedir(cliente, cot).status_code == 201
    h = entrar(cliente, "asesor1")
    assert confirmar(cliente, h, cot["id"]).status_code == 200
    abiertas = cliente.get("/api/bandeja", params={"estado": "abiertas"}).json()
    assert len(abiertas) == 100 and [s["id"] for s in abiertas[:2]] == [cot["id"], sin_confirmar["id"]]
    assert (abiertas[0]["pedido"]["telefono"], abiertas[0]["pedido"]["direccion"]) == ("3001112233", "Calle 10 # 20-30")
    resto = [(s["first_message_at"], s["id"]) for s in abiertas[2:]]
    assert resto == sorted(resto) and not [s for s in abiertas[2:] if s["pedido"]]


def test_cien_pedidos_vencidos_no_tapan_una_solicitud_urgente(cliente, cfg):
    cien_iguales(cfg, cotizar(cliente, correo="falso@example.com")["id"], con_pedido_vencido=True)
    urgente = cliente.post("/api/solicitudes", json=solicitud(vehiculo=None)).json()["id"]
    conectar(cfg).execute("UPDATE solicitudes SET urgencia = 'alta' WHERE solicitud_id = ?", (urgente,))
    activo = con_pedido(cliente, cfg, 1, "a@example.com")
    entrar(cliente, "asesor1")
    lista = cliente.get("/api/bandeja").json()
    assert len(lista) == 100 and [s["id"] for s in lista[:2]] == [activo, urgente]
    assert all(s["pedido"]["reserva_vencida"] for s in lista[2:])


def conversacion(conn, sid, estado):
    conn.execute("INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id, estado) VALUES (?, ?, ?)", (sid, f"57300{sid:07d}", estado))


def test_orden_de_las_abiertas(cliente, cfg):
    """Confirmados en la web, compras por WhatsApp, pedidos web que aún apartan y el resto; dentro de cada grupo, urgencia y
    antigüedad. Se crean al revés: por antigüedad sola, la lista saldría invertida."""
    conn = conectar(cfg)
    nueva = lambda n: cotizar(cliente, correo=f"o{n}@example.com")["id"]
    simple, vencido, chat, urgente = (nueva(n) for n in range(4))
    insertar_pedido(conn, vencido, reservado="-1 minute")
    conversacion(conn, chat, "abierta")
    activo, activo_urgente = nueva(4), nueva(5)
    compra, compra_urgente = nueva(6), nueva(7)
    confirmado, confirmado_vencido = nueva(8), nueva(9)
    for sid in (activo, activo_urgente):
        insertar_pedido(conn, sid)
    for sid in (compra, compra_urgente):
        conversacion(conn, sid, "compra_confirmada")
    insertar_pedido(conn, confirmado, confirmado=True)
    insertar_pedido(conn, confirmado_vencido, reservado="-1 minute", confirmado=True)  # confirmado: la reserva ya no vence
    for sid in (urgente, activo_urgente, compra_urgente, confirmado_vencido):
        conn.execute("UPDATE solicitudes SET urgencia = 'alta' WHERE solicitud_id = ?", (sid,))
    entrar(cliente, "asesor1")
    assert [s["id"] for s in cliente.get("/api/bandeja", params={"estado": "abiertas"}).json()] == [
        confirmado_vencido, confirmado, compra_urgente, compra, activo_urgente, activo, urgente, simple, vencido, chat]


def test_cien_pedidos_vencidos_no_tapan_una_compra_por_whatsapp(cliente, cfg):
    compra = cotizar(cliente, correo="w@example.com")["id"]
    conversacion(conectar(cfg), compra, "compra_confirmada")
    cien_iguales(cfg, cotizar(cliente, correo="falso@example.com")["id"], con_pedido_vencido=True)
    entrar(cliente, "asesor1")
    lista = cliente.get("/api/bandeja", params={"estado": "abiertas"}).json()
    assert len(lista) == 100 and lista[0]["id"] == compra and lista[0]["estado_conversacion"] == "compra_confirmada"


def en_orden(cfg, *acciones) -> list:
    """Corre las acciones a la vez, pero haciendo fila en el bloqueo global en el orden dado."""
    guardia, mira = conectar(cfg), conectar(cfg)
    en_fila = "SELECT COUNT(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND database = (SELECT oid FROM pg_database WHERE datname = current_database())"
    guardia.execute("SELECT pg_advisory_lock(?)", (_BLOQUEO_ESCRITURA,))
    with ThreadPoolExecutor(len(acciones)) as hilos:
        futuros = []
        try:
            for n, accion in enumerate(acciones, 1):
                futuros.append(hilos.submit(accion))
                limite = time.monotonic() + 15
                while mira.execute(en_fila).fetchone()[0] < n:
                    assert time.monotonic() < limite, "la acción no esperó el bloqueo global"
                    time.sleep(0.02)
        finally:
            guardia.execute("SELECT pg_advisory_unlock(?)", (_BLOQUEO_ESCRITURA,))
        return [f.result(30) for f in futuros]


@pytest.mark.parametrize("primero", ["venta", "confirmacion"])
def test_venta_de_mostrador_y_confirmacion_a_la_vez(cliente, cfg, primero):
    venta, pedido = cotizar(cliente, 12)["id"], con_pedido(cliente, cfg, 12, "a@example.com")
    h = entrar(cliente, "asesor1")
    acciones = {"venta": lambda: ganar(cliente, h, venta, {"FR-101": 12}), "confirmacion": lambda: confirmar(cliente, h, pedido)}
    orden = [primero, *(k for k in acciones if k != primero)]
    r = dict(zip(orden, en_orden(cfg, *(acciones[k] for k in orden))))
    if primero == "venta":
        assert r["venta"].status_code == 201 and r["confirmacion"].status_code == 409 and "quedan 0" in mensaje_error(r["confirmacion"])
        assert disponible(conectar(cfg))[0] == 0 and fila_pedido(cfg, pedido)["confirmado_en"] is None
    else:
        assert r["confirmacion"].status_code == 200 and marca(r["venta"]) is None
        assert disponible(conectar(cfg)) == (12, 12, 0)


@pytest.mark.parametrize("primero", ["venta", "pedido"])
def test_venta_de_mostrador_y_pedido_nuevo_a_la_vez(cliente, cfg, primero):
    venta, viejo = cotizar(cliente, 12)["id"], con_pedido(cliente, cfg, 4, "a@example.com")
    nuevo = cotizar(cliente, 8, correo="b@example.com")
    h = entrar(cliente, "asesor1")
    acciones = {"venta": lambda: ganar(cliente, h, venta, {"FR-101": 4}), "pedido": lambda: pedir(cliente, nuevo, total=8 * CON_2_PCT)}
    orden = [primero, *(k for k in acciones if k != primero)]
    r = dict(zip(orden, en_orden(cfg, *(acciones[k] for k in orden))))
    if primero == "pedido":  # el nuevo llegó después del aviso: hay que aceptar también sus unidades
        assert r["pedido"].status_code == 201 and pide(r["venta"]) == {"FR-101": 12} and disponible(conectar(cfg)) == (12, 12, 0)
        r["venta"] = ganar(cliente, h, venta, {"FR-101": 12})
    assert r["venta"].status_code == 201 and disponible(conectar(cfg))[0] == 0  # nunca por debajo de 0
    evento = json.loads(auditados(cfg, "cierre_ganada")[0]["despues"])
    if primero == "venta":  # el pedido nuevo respeta el saldo: no se crea
        assert r["pedido"].status_code == 409 and fila_pedido(cfg, nuevo["id"]) is None
        assert evento["apartadas_sin_confirmar"] == {"FR-101": 4} and evento["pedidos_afectados"] == [viejo]
    else:  # el pedido existe, queda como afectado y ya no se puede confirmar
        assert r["pedido"].status_code == 201
        assert evento["apartadas_sin_confirmar"] == {"FR-101": 12} and evento["pedidos_afectados"] == [viejo, nuevo["id"]]
        assert confirmar(cliente, h, nuevo["id"]).status_code == 409


@pytest.mark.parametrize("accion", ["confirmar", "cerrar"])
def test_confirmar_y_cerrar_deciden_con_la_solicitud_bloqueada(cliente, cfg, accion):
    """Otro proceso (el agente) tiene la fila: se espera y se lee lo que dejó, no la foto de antes."""
    sid = con_pedido(cliente, cfg, 1, "a@example.com")
    h = entrar(cliente, "asesor1")
    otro = conectar(cfg)
    otro.execute("BEGIN")
    otro.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (sid,))
    otro.execute("UPDATE solicitud_items SET cantidad = 13 WHERE solicitud_id = ?", (sid,))
    with ThreadPoolExecutor(1) as hilo:
        intento = hilo.submit(confirmar if accion == "confirmar" else ganar, cliente, h, sid)
        with pytest.raises(TimeoutError):
            intento.result(1)
        otro.execute("COMMIT")
        r = intento.result(20)
    assert r.status_code == 409 and "FR-101" in mensaje_error(r), r.text


def test_tres_pedidos_falsos_no_impiden_vender_en_el_mostrador(cliente, cfg):
    """El ataque de la revisión de seguridad: una conexión aparta las 12 unidades con 3 pedidos."""
    falsos = [cotizar(cliente, 4, correo=f"falso{i}@example.com") for i in range(3)]
    assert [pedir(cliente, c, total=506_800).status_code for c in falsos] == [201] * 3
    assert disponible(conectar(cfg)) == (12, 12, 0)
    h = entrar(cliente, "asesor1")
    r = cliente.post("/api/solicitudes/equipo", headers=h, json=solicitud(
        correo=None, canal="Mostrador", autoriza_seguimiento=False, items=[{"sku": "FR-101", "cantidad": 2}]))
    venta = r.json()["id"]
    assert r.json()["estado"] == "en_bandeja"  # el precio automático sigue respetando lo apartado
    assert cliente.get("/api/catalogo/FR-101").json()["disponible"] is False
    item, = fila_bandeja(cliente, venta)["items"]
    assert (item["existencias"], item["reservado_otros"], item["reservado_otros_confirmado"]) == (12, 12, 0)
    assert cliente.post(f"/api/solicitudes/{venta}/confirmar", json={"borrador": "Aquí tiene su precio."}, headers=h).status_code == 200
    assert "2 de las 12 unidades de FR-101" in marca(ganar(cliente, h, venta))
    assert ganar(cliente, h, venta, pide(ganar(cliente, h, venta))).status_code == 201
    ids = [c["id"] for c in falsos]
    evento = auditados(cfg, "cierre_ganada")[0]
    assert json.loads(evento["despues"])["pedidos_afectados"] == ids
    assert not [d for d in ("3001112233", "Calle 10", "falso", "Taller Prueba") if d in str(evento)]
    assert [s["id"] for s in cliente.get("/api/bandeja").json()] == ids  # no se cancelan
    assert [confirmar(cliente, h, sid).status_code for sid in ids] == [200, 200, 409]  # quedan 10: alcanza para dos


# ---------- El total que aceptó el cliente: otra versión de la aplicación pudo cambiar la cotización después del pedido ----------

CAMBIO = ("El total de la cotización cambió después del pedido: el cliente aceptó $128.000 y ahora es $256.000. No confirme ni"
          " entregue este pedido: ciérrelo como perdida y registre una solicitud nueva. Antes, acuerde el nuevo total con el cliente;"
          " si tiene crédito, solo con un contacto que ya esté en los registros de la empresa.")


def cambiar_total(cfg, sid, total=256000):
    conectar(cfg).execute("UPDATE solicitudes SET valor_cotizado = ? WHERE solicitud_id = ?", (total, sid))


def test_no_se_confirma_un_total_que_el_cliente_no_acepto(cliente, cfg):
    cot = cotizar(cliente)
    assert pedir(cliente, cot).status_code == 201
    cambiar_total(cfg, cot["id"])
    h = entrar(cliente, "asesor1")
    r = confirmar(cliente, h, cot["id"])
    assert r.status_code == 409 and mensaje_error(r) == CAMBIO, r.text
    assert fila_pedido(cfg, cot["id"])["confirmado_en"] is None and auditados(cfg, "confirmar_pedido") == []
    cambiar_total(cfg, cot["id"], 128000)
    assert confirmar(cliente, h, cot["id"]).status_code == 200


def test_un_pedido_ya_confirmado_responde_igual_aunque_cambie_el_total(cliente, cfg):
    sid = con_pedido(cliente, cfg, 1, "a@example.com")
    h = entrar(cliente, "asesor1")
    primera = confirmar(cliente, h, sid)
    assert primera.status_code == 200
    cambiar_total(cfg, sid)
    repetida = confirmar(cliente, h, sid)
    assert repetida.status_code == 200 and repetida.json() == primera.json() and len(auditados(cfg, "confirmar_pedido")) == 1


@pytest.mark.parametrize("confirmado", [False, True])
def test_no_se_vende_un_total_que_el_cliente_no_acepto(cliente, cfg, confirmado):
    sid = con_pedido(cliente, cfg, 1, "a@example.com", confirmado=confirmado)
    cambiar_total(cfg, sid)
    h = entrar(cliente, "asesor1")
    for cambios in ({}, {"items_adicionales": [{"sku": "FR-101", "cantidad": 1}]}):  # con el extra, la venta sí valdría $256.000
        r = ganar(cliente, h, sid, DE_SOBRA, **cambios)
        assert r.status_code == 409 and r.json()["error"] == {"codigo": "CONFLICTO", "mensaje": CAMBIO}, r.text
    conn = conectar(cfg)
    assert disponible(conn)[0] == 12 and auditados(cfg, "cierre_ganada") == []
    assert conn.execute("SELECT cantidad FROM solicitud_items WHERE solicitud_id = ?", (sid,)).fetchone()[0] == 1
    assert cliente.post(f"/api/solicitudes/{sid}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h).status_code == 201


@pytest.mark.parametrize("caso", ["unidades apartadas", "apartadas y aceptadas", "apartadas por un confirmado", "total cambiado"])
def test_una_referencia_agregada_que_no_existe_se_dice_antes_que_los_demas_avisos(cliente, cfg, caso):
    """422 con la referencia, sin escribir nada, también cuando la misma venta daría un 409."""
    if caso == "total cambiado":
        venta = con_pedido(cliente, cfg, 1, "a@example.com")
        cambiar_total(cfg, venta)
    else:
        venta = cotizar(cliente, 8)["id"]
        con_pedido(cliente, cfg, 6, "a@example.com", confirmado=caso == "apartadas por un confirmado")
    usar = DE_SOBRA if caso == "apartadas y aceptadas" else None
    h = entrar(cliente, "asesor1")
    if caso != "apartadas y aceptadas":
        assert ganar(cliente, h, venta).status_code == 409  # sin la referencia mala, el caso sí da un 409
    conn = conectar(cfg)
    tablas = ("solicitudes", "solicitud_items", "cierres", "movimientos_stock", "recordatorios", "pedidos", "auditoria")
    leer = lambda: {t: sorted(str(dict(f)) for f in conn.execute(f"SELECT * FROM {t}").fetchall()) for t in tablas}
    antes, mala, buena = leer(), {"sku": "ZZ-999", "cantidad": 1}, {"sku": "FR-101", "cantidad": 1}
    for items in ([mala], [buena, mala]):
        r = ganar(cliente, h, venta, usar, items_adicionales=items)
        assert r.status_code == 422, r.text
        assert r.json() == {"error": {"codigo": "VALIDACION", "mensaje": "La referencia ZZ-999 no existe. Revise el SKU."}}
        assert leer() == antes


def test_agregar_productos_al_cerrar_no_es_un_cambio_de_total(cliente, cfg):
    con, sin = con_pedido(cliente, cfg, 1, "a@example.com"), cotizar(cliente, correo="b@example.com")["id"]
    cambiar_total(cfg, sin)  # sin pedido web no hay un total aceptado que comparar
    h = entrar(cliente, "asesor1")
    r = ganar(cliente, h, con, items_adicionales=[{"sku": "FR-101", "cantidad": 1}])
    assert r.status_code == 201 and r.json()["valor_cop"] == 256000, r.text
    assert ganar(cliente, h, sin).status_code == 201


# ---------- N2: los avisos salen aunque falle la respuesta ----------

def test_los_avisos_salen_aunque_falle_la_respuesta(cliente, cfg, monkeypatch, enviados):
    from app.reglas import pedidos

    cot = cotizar(cliente)
    enviados.clear()

    def falla(conn, _sid):
        conn.close()  # la causa más probable: se cayó la conexión de la petición
        raise RuntimeError("sin respuesta")

    monkeypatch.setattr(pedidos, "vista", falla)
    with pytest.raises(RuntimeError, match="sin respuesta"):  # el cliente recibe el mismo error de antes
        pedir(cliente, cot)
    assert fila_pedido(cfg, cot["id"]) is not None
    assert [t for t, _ in enviados] == ["aviso_asesor", "pedido"]
    with pytest.raises(RuntimeError):  # un reintento del mismo pedido no vuelve a avisar
        pedir(cliente, cot)
    assert len(enviados) == 2


@pytest.mark.parametrize("falla, sale", [("aviso_asesor", "pedido"), ("pedido", "aviso_asesor")])
def test_un_aviso_que_falla_no_impide_el_otro(cliente, monkeypatch, caplog, falla, sale):
    cot, salieron = cotizar(cliente), []

    def enviar(_cfg, tipo, _datos):
        if tipo == falla:
            raise RuntimeError("Make")
        salieron.append(tipo)
        return True

    monkeypatch.setattr(make, "enviar", enviar)
    assert pedir(cliente, cot).status_code == 201
    assert salieron == [sale] and len([x for x in caplog.records if x.levelno >= logging.ERROR]) == 1


def test_los_avisos_usan_una_sola_conexion_a_la_vez(cliente, cfg, monkeypatch):
    cot, vistas = cotizar(cliente), []
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as admin:
        def abiertas() -> int:
            return admin.execute("SELECT COUNT(*) FROM pg_stat_activity WHERE datname = current_database() AND pid <> pg_backend_pid()"
                                 " AND backend_type = 'client backend'").fetchone()[0]

        def enviar(_cfg, tipo, _datos):
            limite = time.monotonic() + 3  # PostgreSQL tarda un instante en quitar las que se acaban de cerrar
            while abiertas() > antes + 1 and time.monotonic() < limite:
                time.sleep(0.02)
            vistas.append((tipo, abiertas() - antes))
            return True

        time.sleep(0.5)
        antes = abiertas()
        monkeypatch.setattr(make, "enviar", enviar)
        assert pedir(cliente, cot).status_code == 201
    assert vistas == [("aviso_asesor", 1), ("pedido", 1)]


# ---------- Pedido web junto con los tramos de volumen y los registros de Make (fusión con marketing) ----------

@pytest.mark.parametrize("extra, precio_extra, valor", [
    ([{"sku": "MO-202", "cantidad": 1}], 420_000, 926_800),  # solo lo agregado ($420.000) no llega al primer tramo
    ([{"sku": "MO-202", "cantidad": 2}], 415_800, 1_338_400),  # lo agregado ($840.000) sí: 1 %
    ([{"sku": "FR-101", "cantidad": 1}, {"sku": "MO-202", "cantidad": 1}], 415_800, 1_049_300),  # lo agregado suma $548.000
    ([{"sku": "FR-101", "cantidad": 1}], None, 633_500),  # hoy valdría $128.000 sola: conserva los $126.700
], ids=["bajo el tramo", "en el tramo", "con una referencia ya pedida", "solo una unidad más"])
def test_lo_agregado_al_cerrar_un_pedido_web_usa_su_propio_tramo(cliente, cfg, extra, precio_extra, valor):
    """DESIGN-MKT-01 §4.2: el tramo usa solo lo agregado y lo ya cotizado conserva su precio, también la unidad de más."""
    cot = cotizar(cliente, 4)
    assert cot["precio_total"] == 506_800  # 4 × $126.700, con el 1 % de volumen
    assert pedir(cliente, cot, total_esperado=506_800).status_code == 201
    h = entrar(cliente, "asesor1")
    assert confirmar(cliente, h, cot["id"]).status_code == 200
    r = ganar(cliente, h, cot["id"], items_adicionales=extra)
    assert r.status_code == 201 and r.json()["valor_cop"] == valor
    conn = conectar(cfg)
    precios = dict(tuple(f.values()) for f in conn.execute(
        "SELECT sku, precio_unitario FROM solicitud_items WHERE solicitud_id = ?", (cot["id"],)).fetchall())
    assert precios == {"FR-101": 126_700} | ({"MO-202": precio_extra} if precio_extra else {})
    v = cliente.get("/api/pedido", headers=enlace(cot)).json()
    assert v["total"] == valor == sum(i["cantidad"] * i["precio_unitario"] for i in v["items"])
    assert conn.execute("SELECT valor_cop FROM cierres WHERE solicitud_id = ?", (cot["id"],)).fetchone()[0] == valor
    assert fila_pedido(cfg, cot["id"])["total_cop"] == 506_800  # lo que aceptó el cliente no cambia
    vendidas = dict(tuple(f.values()) for f in conn.execute(
        "SELECT sku, -SUM(cantidad)::int FROM movimientos_stock WHERE tipo = 'salida_venta' AND cierre_id ="
        " (SELECT cierre_id FROM cierres WHERE solicitud_id = ?) GROUP BY sku", (cot["id"],)).fetchall())
    agregadas = {e["sku"]: e["cantidad"] for e in extra}
    assert vendidas == agregadas | {"FR-101": 4 + agregadas.get("FR-101", 0)}


def test_make_recibe_el_pedido_y_los_registros_no_llevan_datos_ni_enlaces(cliente, cfg, monkeypatch, caplog):
    """Con el envío real de make.py y los registros propios de httpx: solo el tipo y el resultado."""
    import httpx

    recibidos = []

    def responder(peticion):
        recibidos.append(json.loads(peticion.content))
        return httpx.Response(200)

    with httpx.Client(transport=httpx.MockTransport(responder)) as falso:
        monkeypatch.setattr(httpx, "post", falso.post)
        monkeypatch.setattr(make, "enviar", ENVIAR)
        caplog.set_level(logging.INFO)  # el nivel de la raíz en producción
        cot = cotizar(cliente, 4)
        assert pedir(cliente, cot, total_esperado=506_800).status_code == 201
    assert [d["tipo"] for d in recibidos] == ["respuesta", "aviso_asesor", "pedido"]
    respuesta, aviso, pedido = recibidos
    assert respuesta["pedido_url"] == pedido["pedido_url"] == cot["pedido_url"]
    assert respuesta["precio_total"] == pedido["total"] == 506_800 and aviso["motivo"] == "Pedido web por confirmar"
    assert set(pedido) == {"tipo", "correo", "nombre", "solicitud_id", "codigo", "items", "pedido_url", "total", "entrega", "plazo"}
    assert not [d for d in ("3001112233", "Calle 10", "Portería") if d in json.dumps(recibidos, ensure_ascii=False)]
    de_make = [r.getMessage() for r in caplog.records if r.name == "carsystem.make"]
    assert de_make == [f"Make respondió 200 para '{t}'" for t in ("respuesta", "aviso_asesor", "pedido")]
    registros = caplog.text + str([r.__dict__ for r in caplog.records])
    secretos = (cfg.make_webhook_url, "make.invalid", cot["pedido_url"], enlace(cot)["X-Cotizacion-Token"], "taller@example.com",
                "Taller Prueba", "3001112233", "Calle 10", "Portería")
    assert not [s for s in secretos if s in registros]


# ---------- Borrado de los datos de entrega (TASK-PEDIDO-05, PD-04, SR-33) ----------

DATOS = ("telefono", "municipio", "direccion", "notas")


def pedido_cerrado(cliente, cfg, resultado="ganada", entrega="domicilio", correo="cerrada@example.com", edad="31 days") -> int:
    """Solicitud con su pedido, cerrada hace `edad` (None: sin cierre). Devuelve el número de solicitud."""
    sid = cotizar(cliente, correo=correo)["id"]
    extra = {"municipio": "Bello", "direccion": "Calle 10 # 20-30", "notas": "Portería"} if entrega == "domicilio" else {}
    insertar_pedido_datos(conectar(cfg), sid, entrega, **extra)
    if edad is not None:
        h = entrar(cliente, "asesor1")
        r = ganar(cliente, h, sid) if resultado == "ganada" else cliente.post(
            f"/api/solicitudes/{sid}/cierre", json={"resultado": "perdida", "motivo": "Precio"}, headers=h)
        assert r.status_code == 201, r.text
        envejecer_cierre(cfg, sid, edad)
    return sid


def insertar_pedido_datos(conn, sid, entrega, **extra):
    conn.execute(
        "INSERT INTO pedidos (solicitud_id, entrega, telefono, municipio, direccion, notas, total_cop, autoriza_datos_en, reservado_hasta, nombres_productos)"
        " VALUES (?, ?, '3001112233', ?, ?, ?, 128000, now(), now() + interval '1 day', '{\"FR-101\": \"Pastillas\"}')",
        (sid, entrega, extra.get("municipio"), extra.get("direccion"), extra.get("notas")))


def envejecer_cierre(cfg, sid, edad):
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as admin:  # la API no puede cambiar un cierre
        admin.execute("UPDATE carsystem.cierres SET creado_en = now() - %s::interval WHERE solicitud_id = %s", (edad, sid))


def eventos_de_borrado(cfg) -> list[dict]:
    return auditados(cfg, "borrar_datos_pedido")


@pytest.mark.parametrize("resultado", ["ganada", "perdida"])
@pytest.mark.parametrize("entrega", ["domicilio", "recoger"])
def test_borra_a_los_30_dias_del_cierre(cliente, cfg, resultado, entrega):
    from app.reglas import pedidos

    sid = pedido_cerrado(cliente, cfg, resultado, entrega)
    antes = fila_pedido(cfg, sid)
    conn = conectar(cfg)
    assert pedidos.borrar_datos_vencidos(conn) == 1
    f = fila_pedido(cfg, sid)
    assert [f[c] for c in DATOS] == [None] * 4 and f["datos_borrados_en"] is not None
    assert all(f[c] == antes[c] for c in ("entrega", "total_cop", "creado_en", "reservado_hasta", "autoriza_datos_en"))
    assert pedidos.borrar_datos_vencidos(conn) == 0
    ev = eventos_de_borrado(cfg)
    assert len(ev) == 1 and ev[0]["usuario_id"] is None and ev[0]["registro_id"] == str(sid)
    assert ev[0]["antes"] is None and ev[0]["despues"] is None
    assert "3001112233" not in str(ev) and "Calle 10" not in str(ev)


def test_el_limite_de_30_dias_se_cumple_a_cada_lado(cliente, cfg):
    from app.reglas import pedidos

    antes = pedido_cerrado(cliente, cfg, edad="29 days 23 hours 59 minutes", correo="a@example.com")
    despues = pedido_cerrado(cliente, cfg, edad="30 days 1 minute", correo="b@example.com")
    assert pedidos.borrar_datos_vencidos(conectar(cfg)) == 1
    assert fila_pedido(cfg, antes)["telefono"] == "3001112233" and fila_pedido(cfg, antes)["datos_borrados_en"] is None
    assert fila_pedido(cfg, despues)["telefono"] is None
    assert [e["registro_id"] for e in eventos_de_borrado(cfg)] == [str(despues)]


def test_no_borra_antes_ni_si_sigue_abierta(cliente, cfg):
    from app.reglas import pedidos

    cerrada_hace_29 = pedido_cerrado(cliente, cfg, edad="29 days", correo="a@example.com")
    abierta = pedido_cerrado(cliente, cfg, edad=None, correo="b@example.com")
    conectar(cfg).execute("UPDATE pedidos SET creado_en = now() - interval '90 days' WHERE solicitud_id = ?", (abierta,))
    antes = [dict(fila_pedido(cfg, s)) for s in (cerrada_hace_29, abierta)]
    assert pedidos.borrar_datos_vencidos(conectar(cfg)) == 0
    assert [dict(fila_pedido(cfg, s)) for s in (cerrada_hace_29, abierta)] == antes
    assert eventos_de_borrado(cfg) == []


def test_borra_solo_esos_cuatro_campos(cliente, cfg):
    from app.reglas import pedidos

    sid = pedido_cerrado(cliente, cfg)
    otra = cotizar(cliente, correo="otra@example.com")["id"]  # una solicitud sin pedido no se toca
    antes = dict(fila_pedido(cfg, sid))
    solicitud_antes = dict(conectar(cfg).execute("SELECT * FROM solicitudes WHERE solicitud_id = ?", (sid,)).fetchone())
    pedidos.borrar_datos_vencidos(conectar(cfg))
    despues = dict(fila_pedido(cfg, sid))
    assert {k for k in antes if antes[k] != despues[k]} == {*DATOS, "datos_borrados_en"}
    assert dict(conectar(cfg).execute("SELECT * FROM solicitudes WHERE solicitud_id = ?", (sid,)).fetchone()) == solicitud_antes
    assert fila_pedido(cfg, otra) is None


def test_borra_aunque_make_no_este_configurado(cliente, cfg):
    sid = pedido_cerrado(cliente, cfg)
    r = seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url=""))
    assert r == {"recordatorios": 0, "reintentos": 0, "omitido": False}
    assert fila_pedido(cfg, sid)["telefono"] is None


def test_un_fallo_al_borrar_no_detiene_los_recordatorios(cliente, cfg, enviados, monkeypatch, caplog):
    from app.reglas import pedidos

    crear_recordatorio_vencido(cfg, cliente)
    enviados.clear()

    def falla(conn):
        raise RuntimeError("telefono 3001112233")

    monkeypatch.setattr(pedidos, "borrar_datos_vencidos", falla)
    assert seguimiento.ciclo(cfg)["recordatorios"] == 1
    errores = [x for x in caplog.records if x.levelno >= logging.ERROR]
    assert len(errores) == 1 and "RuntimeError" in errores[0].getMessage()
    assert "3001112233" not in caplog.text + str([x.__dict__ for x in caplog.records])


def test_un_fallo_al_borrar_eventos_no_detiene_el_borrado_de_datos(cliente, cfg, monkeypatch):
    sid = pedido_cerrado(cliente, cfg)

    def falla(conn):
        raise RuntimeError("x")

    monkeypatch.setattr(seguimiento, "borrar_eventos_vencidos", falla)
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url=""))
    assert fila_pedido(cfg, sid)["telefono"] is None


def test_un_fallo_al_borrar_datos_no_detiene_el_borrado_de_eventos(cliente, cfg, monkeypatch):
    from app.reglas import pedidos

    clave_limite(cfg, "pedido24h:vieja", "25 hours")
    monkeypatch.setattr(pedidos, "borrar_datos_vencidos", lambda conn: 1 / 0)
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url=""))
    assert direcciones_guardadas(cfg) == []


def test_un_fallo_entre_el_borrado_y_el_evento_no_deja_nada_a_medias(cliente, cfg, monkeypatch):
    from app.reglas import pedidos

    sid = pedido_cerrado(cliente, cfg)
    antes = dict(fila_pedido(cfg, sid))
    monkeypatch.setattr(pedidos, "auditar", lambda *a: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        pedidos.borrar_datos_vencidos(conectar(cfg))
    assert dict(fila_pedido(cfg, sid)) == antes and eventos_de_borrado(cfg) == []


def test_dos_ciclos_a_la_vez_escriben_un_solo_evento(cliente, cfg):
    from app.reglas import pedidos

    sids = [pedido_cerrado(cliente, cfg, correo=f"p{i}@example.com") for i in range(3)]
    barrera = threading.Barrier(2)

    def correr(_):
        conn = conectar(cfg)
        try:
            barrera.wait()
            return pedidos.borrar_datos_vencidos(conn)
        finally:
            conn.close()

    with ThreadPoolExecutor(2) as ex:
        borrados = list(ex.map(correr, range(2)))
    assert sum(borrados) == 3
    assert sorted(e["registro_id"] for e in eventos_de_borrado(cfg)) == sorted(str(s) for s in sids)


def test_otro_servidor_tiene_un_pedido_y_cada_uno_se_borra_y_registra_una_vez(cliente, cfg):
    """Sin depender del azar: el otro servidor tiene una fila bloqueada, este hace las demás sin esperar y la siguiente pasada la completa."""
    from app.reglas import pedidos

    sids = [pedido_cerrado(cliente, cfg, correo=f"p{i}@example.com") for i in range(3)]
    ocupado, libres = sids[1], [sids[0], sids[2]]
    registrados = lambda: sorted(int(e["registro_id"]) for e in eventos_de_borrado(cfg))
    otro, este = conectar(cfg), conectar(cfg)
    otro.execute("BEGIN")
    otro.execute("SELECT 1 FROM pedidos WHERE solicitud_id = ? FOR UPDATE", (ocupado,))
    este.execute("SET lock_timeout = '3s'")  # si esperara la fila, falla aquí en vez de colgarse
    try:
        assert pedidos.borrar_datos_vencidos(este) == 2
        assert registrados() == libres
        assert [fila_pedido(cfg, s)["telefono"] for s in sids] == [None, "3001112233", None]
        assert fila_pedido(cfg, ocupado)["datos_borrados_en"] is None
    finally:
        otro.execute("ROLLBACK")
    fechas = {s: fila_pedido(cfg, s)["datos_borrados_en"] for s in libres}
    assert pedidos.borrar_datos_vencidos(este) == 1  # solo el que faltaba
    assert registrados() == sids and fila_pedido(cfg, ocupado)["telefono"] is None
    assert pedidos.borrar_datos_vencidos(otro) == 0 and registrados() == sids
    assert {s: fila_pedido(cfg, s)["datos_borrados_en"] for s in libres} == fechas


def test_la_api_puede_borrar_y_registrar_sin_usuario(cliente, cfg):
    """Corre con el rol de la API (conectar), que no tiene DELETE sobre pedidos ni INSERT directo en auditoria."""
    from app.reglas import pedidos

    pedido_cerrado(cliente, cfg)
    assert pedidos.borrar_datos_vencidos(conectar(cfg)) == 1


def test_el_borrado_no_afloja_el_limite_diario(cliente, cfg):
    a, b, c, d = cotizaciones(cliente, 4)
    assert [pedir(cliente, x).status_code for x in (a, b, c)] == [201] * 3
    envejecer(cfg, "23 hours 59 minutes")
    borrar_eventos_vencidos(conectar(cfg))
    assert pedir(cliente, d).status_code == 429


def test_ciclo_borra_los_eventos_del_limite_vencidos(cliente, cfg):
    clave_limite(cfg, "pedido24h:vieja", "25 hours")
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url=""))
    assert direcciones_guardadas(cfg) == []


def test_crear_ya_no_borra_eventos_pero_solo_cuenta_las_ultimas_24_horas(cliente, cfg):
    clave_limite(cfg, "pedido24h:testclient", "25 hours")
    clave_limite(cfg, "pedido24h:otra", "25 hours")
    a, b, c, d = cotizaciones(cliente, 4)
    assert [pedir(cliente, x).status_code for x in (a, b, c, d)] == [201, 201, 201, 429]  # la vencida no cuenta
    assert "pedido24h:otra" in direcciones_guardadas(cfg)  # solo el ciclo la borra


def test_ciclo_sin_borrado_no_toca_los_datos(cliente, cfg):
    sid = pedido_cerrado(cliente, cfg)
    seguimiento.ciclo(dataclasses.replace(cfg, make_webhook_url=""), con_borrado=False)
    assert fila_pedido(cfg, sid)["telefono"] == "3001112233"
