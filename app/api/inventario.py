"""Existencias: consulta (personal), entradas de mercancía y conteos físicos (solo gerencia).

El saldo es la suma de movimientos_stock; nunca se edita directo. Los tipos 'entrada' y 'ajuste_conteo' y la tabla
conteos_inventario ya existen en v3: no hay cambio de esquema."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api/existencias", tags=["inventario"])
personal = requiere_rol("asesor", "gerencia")
gerencia = requiere_rol("gerencia")
BOGOTA = timezone(timedelta(hours=-5))


@router.get("")
def existencias(conn=Depends(obtener_conn), u=Depends(personal)):
    rows = filas(conn.execute(
        "SELECT p.sku, p.nombre AS producto, p.categoria, p.marca, p.precio_cop, e.ubicacion, COALESCE(s.saldo, 0) AS existencias,"
        " COALESCE(s.reservado, 0) AS reservado, e.stock_minimo, e.tiempo_reposicion_dias FROM productos p"
        " JOIN existencias e ON e.sku = p.sku LEFT JOIN disponible_actual s ON s.sku = p.sku ORDER BY p.sku").fetchall())
    for r in rows:
        r["reorden"] = r["existencias"] <= r["stock_minimo"]  # NEG-14, BR-05
    return rows


@router.get("/{sku}/movimientos")
def movimientos(sku: str, conn=Depends(obtener_conn), u=Depends(personal)):
    """Últimos 50 movimientos de la referencia: de dónde sale el saldo."""
    return filas(conn.execute(
        "SELECT m.movimiento_id AS id, m.tipo, m.cantidad, COALESCE(m.nota, co.nota) AS nota, m.creado_en, us.usuario, ci.solicitud_id"
        " FROM movimientos_stock m LEFT JOIN usuarios us ON us.usuario_id = m.usuario_id"
        " LEFT JOIN cierres ci ON ci.cierre_id = m.cierre_id LEFT JOIN conteos_inventario co ON co.conteo_id = m.conteo_id"
        " WHERE m.sku = ? ORDER BY m.movimiento_id DESC LIMIT 50", (sku,)).fetchall())


class Movimiento(BaseModel):
    """entrada: unidades que llegan. conteo: unidades contadas en la estantería (el sistema calcula la diferencia)."""
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    tipo: Literal["entrada", "conteo"]
    cantidad: int = Field(ge=0, le=10_000)
    nota: str = Field(min_length=3, max_length=200)


@router.post("/{sku}/movimientos", status_code=201)
def registrar_movimiento(sku: str, datos: Movimiento, conn=Depends(obtener_conn), u=Depends(gerencia)):
    if datos.tipo == "entrada" and datos.cantidad == 0:
        raise HTTPException(422, "Indique cuántas unidades llegaron.")
    # Mismo bloqueo que el cierre de ventas: el conteo se compara con un saldo que nadie más está cambiando.
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        if conn.execute("SELECT 1 FROM existencias WHERE sku = ?", (sku,)).fetchone() is None:
            raise HTTPException(404, "Referencia no encontrada.")
        antes = conn.execute("SELECT COALESCE(SUM(cantidad), 0) FROM movimientos_stock WHERE sku = ?", (sku,)).fetchone()[0]
        if datos.tipo == "entrada":
            despues, conteo_id, tipo = antes + datos.cantidad, None, "entrada"
        else:
            despues, tipo = datos.cantidad, "ajuste_conteo"
            # v3 admite un conteo por referencia y día: otro del mismo día lo corrige (el anterior queda en la auditoría).
            conteo_id = conn.execute(
                "INSERT INTO conteos_inventario (sku, fecha_conteo, stock_registrado, stock_fisico, registrado_por, nota)"
                " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (sku, fecha_conteo) DO UPDATE SET stock_registrado = EXCLUDED.stock_registrado,"
                " stock_fisico = EXCLUDED.stock_fisico, registrado_por = EXCLUDED.registrado_por, nota = EXCLUDED.nota RETURNING conteo_id",
                (sku, datetime.now(BOGOTA).date().isoformat(), antes, despues, u["id"], datos.nota)).fetchone()["conteo_id"]
        if despues != antes:
            conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, conteo_id, usuario_id, nota) VALUES (?, ?, ?, ?, ?, ?)",
                         (sku, tipo, despues - antes, conteo_id, u["id"], datos.nota))
        auditar(conn, u["id"], "entrada_stock" if datos.tipo == "entrada" else "conteo_stock", "existencias", sku,
                {"existencias": antes}, {"existencias": despues, "nota": datos.nota})
    return {"sku": sku, "antes": antes, "existencias": despues, "diferencia": despues - antes}
