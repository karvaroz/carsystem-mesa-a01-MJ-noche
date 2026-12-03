"""Pedido web (v8, TASK-PEDIDO-01): tabla pedidos y vista disponible_actual."""
from pathlib import Path

import psycopg
import pytest

from app.db.conexion import conectar
from tests.conftest import entrar, solicitud

V8 = Path(__file__).resolve().parents[1] / "db" / "migraciones" / "v8.sql"


def cotizar(cliente, cantidad=1, correo="taller@example.com", **cambios) -> dict:
    r = cliente.post("/api/solicitudes", json=solicitud(correo=correo, items=[{"sku": "FR-101", "cantidad": cantidad}], **cambios))
    assert r.json()["estado"] == "precio_enviado", r.text
    return r.json()


def insertar_pedido(conn, sid, reservado="1 day", confirmado=False):
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta)"
                 " VALUES (?, 'recoger', '3001112233', 128000, now(), now() + ?::interval)", (sid, reservado))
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


BASE = {"entrega": "recoger", "telefono": "3001112233", "total_cop": 128000}


def insertar(conn, sid, **campos):
    """INSERT de un pedido con BASE y los cambios dados; un valor None se manda como NULL."""
    f = {**BASE, **campos}
    columnas = ", ".join(f)
    marcas = ", ".join("?" for _ in f)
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
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta, datos_borrados_en)"
                 " VALUES (?, 'domicilio', 128000, now(), now(), now())", (sid,))


@pytest.mark.parametrize("campos", [
    {"telefono": "2001112233"}, {"telefono": "300111223"}, {"telefono": "3001112233a"}, {"telefono": "6011122"},
    {"municipio": "Rionegro"}, {"entrega": "envio"},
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


def test_v8_se_puede_aplicar_dos_veces(cfg):
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as c:
        c.execute(V8.read_text(encoding="utf-8"))
        c.execute(V8.read_text(encoding="utf-8"))


def test_telefono_obligatorio_hasta_que_se_borran_los_datos(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta)"
                     " VALUES (?, 'recoger', 128000, now(), now())", (sid,))
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, total_cop, autoriza_datos_en, reservado_hasta, datos_borrados_en)"
                 " VALUES (?, 'recoger', 128000, now(), now(), now())", (sid,))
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
    conn.execute("UPDATE compatibilidades SET requiere_asesor = false WHERE sku = 'FR-102'")  # dato de prueba, como en el agente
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


def agregar_item(conn, sid, sku, cantidad):
    conn.execute("INSERT INTO solicitud_items (solicitud_id, sku, cantidad, precio_unitario) VALUES (?, ?, ?, 50000)",
                 (sid, sku, cantidad))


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
