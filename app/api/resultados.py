"""Resultados del negocio para gerencia (la misma base de cálculo que Power BI, app/api/kpi.py) e historial por cliente."""
from fastapi import APIRouter, Depends, HTTPException

from app.api import kpi
from app.auth.seguridad import requiere_rol
from app.db.conexion import fila, filas
from app.deps import obtener_cfg, obtener_conn

router = APIRouter(prefix="/api", tags=["gerencia"])
gerencia = requiere_rol("gerencia")

# Ventas del histórico (expediente) y cierres ganados del sistema, en días de Bogotá.
VENTAS = ("SELECT fecha, cliente_id, valor_cop, sku || ' × ' || cantidad AS detalle, NULL::bigint AS solicitud_id FROM hist_ventas"
          " UNION ALL SELECT (ci.creado_en AT TIME ZONE 'America/Bogota')::date, s.cliente_id, ci.valor_cop,"
          " (SELECT string_agg(i.sku || ' × ' || i.cantidad, ', ' ORDER BY i.item_id) FROM solicitud_items i WHERE i.solicitud_id = s.solicitud_id),"
          " s.solicitud_id FROM cierres ci JOIN solicitudes s ON s.solicitud_id = ci.solicitud_id WHERE ci.resultado = 'ganada'")


@router.get("/resultados")
def resultados(conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    meses = filas(conn.execute(
        f"SELECT to_char(fecha, 'YYYY-MM') AS mes, COUNT(*) AS ventas, SUM(valor_cop)::bigint AS valor_cop FROM ({VENTAS}) v"
        " GROUP BY 1 ORDER BY 1 DESC LIMIT 6").fetchall())
    motivos = filas(conn.execute(
        "SELECT motivo, COUNT(*) AS n FROM (SELECT motivo_perdida AS motivo FROM hist_cotizaciones WHERE motivo_perdida IS NOT NULL"
        " UNION ALL SELECT motivo FROM cierres WHERE resultado = 'perdida') m GROUP BY motivo ORDER BY n DESC, motivo").fetchall())
    hoy = fila(conn.execute(
        "SELECT COUNT(*) FILTER (WHERE estado = 'en_bandeja') AS sin_responder, COUNT(*) FILTER (WHERE estado = 'precio_enviado') AS por_cerrar,"
        " COALESCE(SUM(valor_cotizado) FILTER (WHERE estado = 'precio_enviado'), 0)::bigint AS valor_por_cerrar FROM solicitudes").fetchone())
    return {**kpi.calcular(conn, cfg), "meses": meses[::-1], "motivos_perdida": motivos, "hoy": hoy,
            "correo_configurado": bool(cfg.make_webhook_url)}


@router.get("/clientes/{cliente_id}/compras")
def compras(cliente_id: str, conn=Depends(obtener_conn), u=Depends(gerencia)):
    c = fila(conn.execute("SELECT cliente_id, nombre, segmento FROM clientes WHERE cliente_id = ?", (cliente_id,)).fetchone())
    if c is None:
        raise HTTPException(404, "Cliente no encontrado.")
    c["compras"] = filas(conn.execute(f"SELECT fecha, detalle, valor_cop, solicitud_id FROM ({VENTAS}) v WHERE cliente_id = ?"
                                      " ORDER BY fecha DESC LIMIT 100", (cliente_id,)).fetchall())
    return c
