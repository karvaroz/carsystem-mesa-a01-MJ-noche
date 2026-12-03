"""Listas de la empresa que mantiene gerencia: festivos y proveedores (DESIGN-TABLAS-01, parte 3).

Un festivo cierra todo el día: cambia el plazo que promete el agente y las horas hábiles del indicador. Por eso los de hoy y los
pasados no se tocan. Un proveedor no se borra: los productos lo usan. GET /api/proveedores (solo nombres) está en productos.py."""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator

from app.agente.horario import BOGOTA, MESES
from app.api.negocio import Estricto
from app.api.productos import _sin_control
from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, fila, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api", tags=["listas"])
gerencia = requiere_rol("gerencia")


def _reloj() -> datetime:
    return datetime.now(timezone.utc)


def _hoy() -> date:
    """Día calendario de Bogotá: en UTC ya es mañana desde las 7 p. m."""
    return _reloj().astimezone(BOGOTA).date()


# ---------- Festivos ----------

class Festivo(Estricto):
    fecha: date
    nombre: str = Field(min_length=3, max_length=80)

    _control = field_validator("nombre")(_sin_control)


def _exigir_fecha_libre(conn, fecha: date, hoy: date) -> None:
    """Para una fecha nueva. Quien llama ya tiene el bloqueo global de escritura: dos altas a la vez no se cruzan."""
    if fecha <= hoy:
        raise HTTPException(422, "Solo se registran festivos desde mañana.")
    if fecha.year > hoy.year + 2:
        raise HTTPException(422, "Revise el año de la fecha.")
    otro = conn.execute("SELECT nombre FROM festivos WHERE fecha = ?", (fecha,)).fetchone()
    if otro:
        raise HTTPException(409, f"Ya hay un festivo el {fecha.day} de {MESES[fecha.month - 1]}: {otro['nombre']}.")


def _festivo_editable(conn, fecha: date, hoy: date) -> dict:
    antes = fila(conn.execute("SELECT fecha, nombre FROM festivos WHERE fecha = ?", (fecha,)).fetchone())
    if antes is None:
        raise HTTPException(404, "Festivo no encontrado.")
    if fecha <= hoy:
        raise HTTPException(409, "Este festivo ya pasó o es hoy: no se cambia, porque ya afectó plazos e indicadores.")
    return antes


@router.get("/festivos")
def festivos(conn=Depends(obtener_conn), u=Depends(gerencia)):
    """sin_cargar es el año siguiente si todavía no tiene ningún festivo."""
    hoy = _hoy()
    lista = filas(conn.execute("SELECT fecha, nombre, fecha > ?::date AS editable FROM festivos ORDER BY fecha", (hoy,)).fetchall())
    siguiente = hoy.year + 1
    cargado = any(date.fromisoformat(f["fecha"]).year == siguiente for f in lista)
    return {"hoy": hoy.isoformat(), "sin_cargar": None if cargado else siguiente, "festivos": lista}


@router.post("/festivos", status_code=201)
def crear_festivo(datos: Festivo, conn=Depends(obtener_conn), u=Depends(gerencia)):
    nuevo = datos.model_dump(mode="json")
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        _exigir_fecha_libre(conn, datos.fecha, _hoy())
        conn.execute("INSERT INTO festivos (fecha, nombre) VALUES (?, ?)", (datos.fecha, datos.nombre))
        auditar(conn, u["id"], "crear_festivo", "festivos", nuevo["fecha"], None, nuevo)
    return {"fecha": nuevo["fecha"]}


@router.put("/festivos/{fecha}")
def editar_festivo(fecha: date, datos: Festivo, conn=Depends(obtener_conn), u=Depends(gerencia)):
    nuevo = datos.model_dump(mode="json")
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        hoy = _hoy()
        antes = _festivo_editable(conn, fecha, hoy)
        if datos.fecha != fecha:
            _exigir_fecha_libre(conn, datos.fecha, hoy)
        if nuevo != antes:
            conn.execute("UPDATE festivos SET fecha = ?, nombre = ? WHERE fecha = ?", (datos.fecha, datos.nombre, fecha))
            # La fecha nueva, como el trigger: así la auditoría muestra una sola entrada.
            auditar(conn, u["id"], "editar_festivo", "festivos", nuevo["fecha"], antes, nuevo)
    return {"fecha": nuevo["fecha"]}


@router.delete("/festivos/{fecha}", status_code=204)
def eliminar_festivo(fecha: date, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = _festivo_editable(conn, fecha, _hoy())
        conn.execute("DELETE FROM festivos WHERE fecha = ?", (fecha,))
        auditar(conn, u["id"], "eliminar_festivo", "festivos", antes["fecha"], antes, None)


# ---------- Proveedores ----------

class Proveedor(Estricto):
    nombre: str = Field(min_length=2, max_length=80)

    _control = field_validator("nombre")(_sin_control)


def _exigir_nombre_libre(conn, nombre: str, excepto: int | None = None) -> None:
    """Sin distinguir mayúsculas. El bloqueo global, que también toma el formulario de productos, evita duplicarlo a la vez."""
    otro = conn.execute("SELECT nombre FROM proveedores WHERE lower(nombre) = lower(?) AND proveedor_id IS DISTINCT FROM ?"
                        " ORDER BY proveedor_id LIMIT 1", (nombre, excepto)).fetchone()
    if otro:
        raise HTTPException(409, f"Ya existe el proveedor {otro['nombre']}.")


@router.get("/proveedores/referencias")
def proveedores_con_referencias(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(
        "SELECT pr.proveedor_id AS id, pr.nombre, COALESCE(array_agg(p.sku ORDER BY p.sku) FILTER (WHERE p.sku IS NOT NULL), '{}')"
        " AS referencias FROM proveedores pr LEFT JOIN productos p ON p.proveedor_id = pr.proveedor_id"
        " GROUP BY pr.proveedor_id, pr.nombre ORDER BY lower(pr.nombre), pr.nombre").fetchall())


@router.post("/proveedores", status_code=201)
def crear_proveedor(datos: Proveedor, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        _exigir_nombre_libre(conn, datos.nombre)
        pid = conn.execute("INSERT INTO proveedores (nombre) VALUES (?) RETURNING proveedor_id", (datos.nombre,)).fetchone()["proveedor_id"]
        auditar(conn, u["id"], "crear_proveedor", "proveedores", pid, None, {"nombre": datos.nombre})
    return {"id": pid, "nombre": datos.nombre}


@router.put("/proveedores/{pid}")
def editar_proveedor(pid: int, datos: Proveedor, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """El nombre cambia en todos los productos que lo usan."""
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = fila(conn.execute("SELECT nombre FROM proveedores WHERE proveedor_id = ?", (pid,)).fetchone())
        if antes is None:
            raise HTTPException(404, "Proveedor no encontrado.")
        if datos.nombre != antes["nombre"]:
            _exigir_nombre_libre(conn, datos.nombre, pid)
            conn.execute("UPDATE proveedores SET nombre = ? WHERE proveedor_id = ?", (datos.nombre, pid))
            auditar(conn, u["id"], "editar_proveedor", "proveedores", pid, antes, {"nombre": datos.nombre})
    return {"id": pid, "nombre": datos.nombre}
