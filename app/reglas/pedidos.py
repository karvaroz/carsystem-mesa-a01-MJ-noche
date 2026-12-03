"""Pedido web: unidades apartadas y creación del pedido (docs/design/pedido-web.md BR-11 a BR-16 y BR-20).

Una reserva está activa mientras la solicitud siga en precio_enviado y el pedido esté confirmado o su reservado_hasta no haya
pasado. RESERVA_ACTIVA es la única definición en Python; la vista disponible_actual (db/migraciones/v9.sql) dice lo mismo en SQL
y tests/test_pedidos.py comprueba que coinciden. El saldo (movimientos_stock) no cambia: el reorden sigue usándolo."""
from datetime import datetime, timezone

from fastapi import HTTPException

from app.agente import horario
from app.db.conexion import ahora, auditar, filas, transaccion

RESERVA_ACTIVA = "q.estado = 'precio_enviado' AND (p.confirmado_en IS NOT NULL OR p.reservado_hasta > now())"


def saldo_de(conn, sku: str) -> int:
    return conn.execute("SELECT COALESCE(SUM(cantidad), 0)::BIGINT FROM movimientos_stock WHERE sku = ?", (sku,)).fetchone()[0]


def reservado_por_otros(conn, sku: str, solicitud_id: int) -> int:
    """Unidades del sku que apartan los pedidos activos de OTRAS solicitudes. Sin recortar."""
    return conn.execute(
        "SELECT COALESCE(SUM(i.cantidad), 0)::BIGINT FROM pedidos p JOIN solicitudes q ON q.solicitud_id = p.solicitud_id"
        " JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id"
        f" WHERE i.sku = ? AND p.solicitud_id <> ? AND {RESERVA_ACTIVA}", (sku, solicitud_id)).fetchone()[0]


def disponible_para(conn, sku: str, solicitud_id: int) -> int:
    """Saldo menos lo apartado por otros pedidos, nunca menos de 0. Las unidades de la propia solicitud cuentan como suyas."""
    return max(0, saldo_de(conn, sku) - reservado_por_otros(conn, sku, solicitud_id))


def tiene_pedido(conn, solicitud_id: int) -> bool:
    return conn.execute("SELECT 1 FROM pedidos WHERE solicitud_id = ?", (solicitud_id,)).fetchone() is not None


def faltantes(conn, solicitud_id: int) -> list[dict]:
    """Productos de la cotización que hoy no alcanzan, con las unidades que quedan para este cliente."""
    items = filas(conn.execute("SELECT i.sku, p.nombre AS producto, i.cantidad FROM solicitud_items i JOIN productos p ON p.sku = i.sku"
                               " WHERE i.solicitud_id = ? ORDER BY i.item_id", (solicitud_id,)).fetchall())
    for i in items:
        i["quedan"] = disponible_para(conn, i["sku"], solicitud_id)
    return [i for i in items if i["quedan"] < i["cantidad"]]


# ---------- El pedido del cliente (TASK-PEDIDO-03, BR-11, BR-13 y BR-16) ----------

PEDIDOS_POR_DIA = 3  # BR-20: pedidos creados en 24 horas desde la misma conexión
_CLAVE_DIA = "pedido24h:"  # en eventos_limite; distinta de "ped:", la del límite por 10 minutos
ENLACE_INVALIDO = "Este enlace no es válido."
NO_SE_PIDE = {"cerrada": "Esta cotización ya está cerrada.", "sin_precio": "Un asesor todavía está revisando su solicitud.",
              "whatsapp": "Ya confirmó esta compra por WhatsApp.", "vencida": "Su cotización venció. Pida el precio de nuevo."}


def _cotizacion(conn, solicitud_id: int):
    s = conn.execute(
        "SELECT s.codigo, s.estado, s.vigencia_hasta, COALESCE(c.valor_cop, s.valor_cotizado) AS total,"  # vendida: lo que se vendió
        " COALESCE(w.estado = 'compra_confirmada', false) AS por_whatsapp, p.solicitud_id AS pedido, p.entrega, p.creado_en,"
        " p.reservado_hasta, p.confirmado_en FROM solicitudes s LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id"
        " LEFT JOIN pedidos p ON p.solicitud_id = s.solicitud_id LEFT JOIN cierres c ON c.solicitud_id = s.solicitud_id"
        " WHERE s.solicitud_id = ?", (solicitud_id,)).fetchone()
    if s is None:
        raise HTTPException(404, ENLACE_INVALIDO)
    return s


def _motivo(s) -> str | None:
    """Por qué no se puede pedir, sin mirar existencias."""
    if s["pedido"]:
        return "ya_pedida"
    if s["estado"] in ("ganada", "perdida"):
        return "cerrada"
    if s["estado"] != "precio_enviado":
        return "sin_precio"
    if s["por_whatsapp"]:
        return "whatsapp"
    if not s["vigencia_hasta"] or s["vigencia_hasta"] <= ahora():
        return "vencida"
    return None


def _estado_pedido(s) -> str:
    """El estado que ve el cliente se calcula; no se guarda aparte."""
    if s["estado"] in ("ganada", "perdida"):
        return "entregado" if s["estado"] == "ganada" else "cancelado"
    return "confirmado" if s["confirmado_en"] else "recibido"


def vista(conn, solicitud_id: int) -> dict:
    """Lo que muestra el enlace. Sin nombre, correo, teléfono, dirección ni cantidades en existencia. Solo lee."""
    s = _cotizacion(conn, solicitud_id)
    motivo = _motivo(s) or ("sin_unidades" if faltantes(conn, solicitud_id) else None)
    v = {"codigo": s["codigo"], "estado": s["estado"], "total": s["total"], "vigencia_hasta": s["vigencia_hasta"],
         "items": filas(conn.execute("SELECT i.sku, p.nombre AS producto, i.cantidad, i.precio_unitario FROM solicitud_items i"
                                     " JOIN productos p ON p.sku = i.sku WHERE i.solicitud_id = ? ORDER BY i.item_id",
                                     (solicitud_id,)).fetchall()),
         "puede_pedir": motivo is None}
    if motivo:
        v["motivo"] = motivo
    if s["pedido"]:
        v["pedido"] = {"estado": _estado_pedido(s), **{k: s[k] for k in ("entrega", "creado_en", "reservado_hasta")}}
    return v


def _exigir_cupo_del_dia(conn, conexion: str) -> None:
    """BR-20. Se llama con el bloqueo global tomado: dos pedidos a la vez no pasan del máximo."""
    hechos = conn.execute("SELECT COUNT(*) FROM eventos_limite WHERE clave = ? AND creado_en > now() - interval '24 hours'",
                          (_CLAVE_DIA + conexion,)).fetchone()[0]
    if hechos >= PEDIDOS_POR_DIA:
        raise HTTPException(429, f"Ya se hicieron {PEDIDOS_POR_DIA} pedidos desde esta conexión en las últimas 24 horas."
                                 " Escríbanos o acérquese al mostrador y le ayudamos.")


def _anotar_en_el_dia(conn, conexion: str) -> None:
    """Cuenta el pedido y borra los vencidos de todas las conexiones: una dirección no se guarda más de lo necesario."""
    conn.execute("DELETE FROM eventos_limite WHERE starts_with(clave, ?) AND creado_en <= now() - interval '24 hours'", (_CLAVE_DIA,))
    conn.execute("INSERT INTO eventos_limite (clave) VALUES (?)", (_CLAVE_DIA + conexion,))


def crear(conn, solicitud_id: int, datos, conexion: str) -> bool:
    """Crea el pedido (datos: app.api.pedidos.PedidoIn; conexion: auth.seguridad.conexion_de). False si ya existía: se conserva
    sin cambios y no gasta el límite del día.

    Primero el bloqueo global (el mismo del cierre) y después la fila de la solicitud (el mismo del agente de WhatsApp), siempre
    en ese orden; todo lo que se decide se lee después de tener los dos."""
    with transaccion(conn, inmediata=True):
        conn.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (solicitud_id,))
        s = _cotizacion(conn, solicitud_id)
        motivo = _motivo(s)
        if motivo == "ya_pedida":
            return False
        if motivo:
            raise HTTPException(409, NO_SE_PIDE[motivo])
        if datos.total_esperado != s["total"]:
            raise HTTPException(409, "El total cambió. Revíselo antes de confirmar.")
        faltan = faltantes(conn, solicitud_id)
        if faltan:
            raise HTTPException(409, f"Ya no hay unidades suficientes de {', '.join(f['sku'] for f in faltan)}.")
        _exigir_cupo_del_dia(conn, conexion)
        conn.execute(
            "INSERT INTO pedidos (solicitud_id, entrega, telefono, municipio, direccion, notas, total_cop, autoriza_datos_en,"
            " reservado_hasta) VALUES (?, ?, ?, ?, ?, ?, ?, now(), ?)",
            (solicitud_id, datos.entrega, datos.telefono, datos.municipio, datos.direccion, datos.notas, s["total"],
             horario.cierre_siguiente_dia(datetime.now(timezone.utc))))
        _anotar_en_el_dia(conn, conexion)
        conn.execute("UPDATE recordatorios SET cancelado = true WHERE solicitud_id = ? AND enviado_en IS NULL", (solicitud_id,))
        auditar(conn, None, "pedido_web", "solicitudes", solicitud_id, None, {"entrega": datos.entrega})  # sin datos personales
    return True
