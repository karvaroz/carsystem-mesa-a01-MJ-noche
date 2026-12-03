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


def test_domicilio_exige_municipio_y_direccion(cliente, cfg):
    conn = conectar(cfg)
    sid = cotizar(cliente)["id"]
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta)"
                     " VALUES (?, 'domicilio', '3001112233', 128000, now(), now())", (sid,))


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
