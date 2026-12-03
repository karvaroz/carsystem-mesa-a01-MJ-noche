"""Unidades apartadas por pedidos web (TASK-PEDIDO-02, docs/design/pedido-web.md BR-12 a BR-15).

Una reserva está activa mientras la solicitud siga en precio_enviado y el pedido esté confirmado o su reservado_hasta no haya
pasado. RESERVA_ACTIVA es la única definición en Python; la vista disponible_actual (db/migraciones/v8.sql) dice lo mismo en SQL
y tests/test_pedidos.py comprueba que coinciden. El saldo (movimientos_stock) no cambia: el reorden sigue usándolo."""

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
