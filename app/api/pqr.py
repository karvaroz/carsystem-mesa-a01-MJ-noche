"""Peticiones, quejas, reclamos y garantías (DESIGN-TABLAS-01, parte 2).

Las nuevas viven en `pqr`; las 10 del expediente (`hist_pqr`) solo se leen y salen en la misma lista. La auditoría no se puede
borrar: guarda qué pasó, nunca la descripción, la respuesta ni un nombre (Ley 1581, SR-TAB-03)."""
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.api.solicitudes import correo_de_otro, exigir_ley_1581, insertar_cliente, validar_correo
from app.auth.seguridad import requiere_rol
from app.db.conexion import ahora, auditar, fila, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api", tags=["PQR"])
personal = requiere_rol("asesor", "gerencia")
gerencia = requiere_rol("gerencia")

Tipo = Literal["Petición", "Queja", "Reclamo", "Garantía"]


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def _codigo(pid: int) -> str:
    """Código visible: nunca coincide con los históricos, PQR-01 a PQR-99. La lista lo calcula igual, en SQL."""
    return f"PQR-{1000 + pid}"


# ---------- Lista ----------

# cierre solo sirve para ordenar. El de una histórica continuada es el momento en que se continuó: desde ahí no está abierta.
# Días calendario de Bogotá: la base trabaja en UTC, y allá ya es mañana desde las 7 p. m.
LISTA = """
WITH casos AS (
  SELECT p.pqr_id AS id, 'PQR-' || (1000 + p.pqr_id) AS codigo, false AS historica, p.estado, p.tipo, p.canal, p.cliente_id,
         p.solicitud_id, p.sku, p.descripcion, p.respuesta, p.responsable AS responsable_id,
         COALESCE(h.fecha, (p.creado_en AT TIME ZONE 'America/Bogota')::date) AS fecha,
         NULL::text AS continua_en, p.hist_pqr_id AS continua_a, p.cerrada_en, p.cerrada_por,
         p.estado = 'Abierta' AS abierta, p.cerrada_en AS cierre
  FROM pqr p LEFT JOIN hist_pqr h ON h.pqr_id = p.hist_pqr_id
  UNION ALL
  SELECT NULL, h.pqr_id, true, h.estado, h.tipo, h.canal, h.cliente_id,
         NULL, h.sku, h.descripcion, NULL, h.responsable,
         h.fecha, 'PQR-' || (1000 + n.pqr_id), NULL, NULL, NULL,
         h.estado = 'Abierta' AND n.pqr_id IS NULL,
         COALESCE(n.creado_en, (h.fecha + h.dias_resolucion)::timestamp AT TIME ZONE 'America/Bogota')
  FROM hist_pqr h LEFT JOIN pqr n ON n.hist_pqr_id = h.pqr_id
)
SELECT x.id, x.codigo, x.historica, x.estado, x.tipo, x.canal, x.cliente_id, c.nombre AS cliente, x.solicitud_id, s.codigo AS venta,
       x.sku, pr.nombre AS producto, x.descripcion, x.respuesta, x.responsable_id, e.nombre AS responsable,
       e.activo AS responsable_activo, x.fecha,
       CASE WHEN x.abierta THEN (now() AT TIME ZONE 'America/Bogota')::date - x.fecha END AS dias_abierta,
       x.continua_en, x.continua_a, x.cerrada_en, us.usuario AS cerrada_por
FROM casos x JOIN clientes c ON c.cliente_id = x.cliente_id
  LEFT JOIN solicitudes s ON s.solicitud_id = x.solicitud_id
  LEFT JOIN productos pr ON pr.sku = x.sku
  LEFT JOIN empleados e ON e.empleado_id = x.responsable_id
  LEFT JOIN usuarios us ON us.usuario_id = x.cerrada_por
"""
ORDEN = (" ORDER BY x.abierta DESC, CASE WHEN x.abierta THEN x.fecha END, CASE WHEN NOT x.abierta THEN x.cierre END DESC NULLS LAST,"
         " x.codigo LIMIT 100")
BUSCAR_EN = ("c.nombre", "x.cliente_id", "x.codigo", "x.sku", "pr.nombre", "x.descripcion")


@router.get("/pqr")
def lista(estado: Literal["abiertas", "cerradas"] | None = None, tipo: Tipo | None = None,
          q: str | None = Query(None, max_length=80), conn=Depends(obtener_conn), u=Depends(personal)):
    """Hasta 100, nuevas e históricas: primero las abiertas, de la más antigua a la más reciente."""
    cond, params = [], []
    if estado:
        cond.append("x.abierta" if estado == "abiertas" else "NOT x.abierta")
    if tipo:
        cond.append("x.tipo = ?")
        params.append(tipo)
    if q and q.strip():
        patron = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        cond.append("(" + " OR ".join(f"{campo} ILIKE ?" for campo in BUSCAR_EN) + ")")
        params += [patron] * len(BUSCAR_EN)
    return filas(conn.execute(LISTA + (" WHERE " + " AND ".join(cond) if cond else "") + ORDEN, params).fetchall())


@router.get("/pqr/opciones")
def opciones(cliente_id: str | None = Query(None, max_length=20), conn=Depends(obtener_conn), u=Depends(personal)):
    """Para los formularios: responsables activos (solo código y nombre) y, con cliente, sus ventas ganadas en la aplicación."""
    responsables = filas(conn.execute("SELECT empleado_id AS id, nombre FROM empleados WHERE activo ORDER BY nombre, empleado_id").fetchall())
    ventas = filas(conn.execute(
        "SELECT s.solicitud_id AS id, s.codigo, (ci.creado_en AT TIME ZONE 'America/Bogota')::date AS fecha,"
        " (SELECT string_agg(i.sku || ' × ' || i.cantidad, ', ' ORDER BY i.item_id) FROM solicitud_items i"
        "  WHERE i.solicitud_id = s.solicitud_id) AS productos"
        " FROM solicitudes s JOIN cierres ci ON ci.solicitud_id = s.solicitud_id WHERE s.cliente_id = ? AND s.estado = 'ganada'"
        " ORDER BY ci.creado_en DESC, s.solicitud_id DESC LIMIT 50", (cliente_id,)).fetchall()) if cliente_id else []
    return {"responsables": responsables, "ventas": ventas}


# ---------- Registrar ----------

class PqrNueva(Estricto):
    """De un cliente conocido (cliente_id) o de uno nuevo, con las reglas de SolicitudEquipoIn."""
    cliente_id: str | None = Field(None, max_length=20)  # va antes que correo: su validador lo consulta
    nombre: str | None = Field(None, min_length=2, max_length=80)
    tipo_cliente: Literal["Taller", "Particular"] | None = None
    correo: str | None = Field(None, max_length=120)
    acepta_ley_1581: bool = Field(False, validate_default=True)
    tipo: Tipo
    canal: Literal["WhatsApp", "Teléfono", "Mostrador", "Instagram", "Facebook", "Correo", "Web"]
    descripcion: str = Field(min_length=5, max_length=1000)
    solicitud_id: int | None = None
    sku: str | None = Field(None, max_length=20)
    responsable: str | None = Field(None, max_length=20)
    hist_pqr_id: str | None = Field(None, max_length=20)

    @field_validator("correo")
    @classmethod
    def _correo(cls, v: str | None, info: ValidationInfo) -> str | None:
        return None if info.data.get("cliente_id") else validar_correo(v)  # el de un cliente conocido no se cambia aquí

    @field_validator("acepta_ley_1581")
    @classmethod
    def _ley(cls, v: bool) -> bool:
        return exigir_ley_1581(v)

    @model_validator(mode="after")
    def _conocido_o_nuevo(self):
        if not self.cliente_id and not (self.nombre and self.tipo_cliente):
            raise ValueError("Elija un cliente o escriba el nombre y el tipo del cliente nuevo.")
        return self


def _cliente(conn, datos: PqrNueva, usuario_id: int) -> str:
    if datos.cliente_id:
        if conn.execute("UPDATE clientes SET autoriza_datos = true, autoriza_datos_en = ? WHERE cliente_id = ? RETURNING cliente_id",
                        (ahora(), datos.cliente_id)).fetchone() is None:
            raise HTTPException(422, "Ese cliente no existe. Búsquelo de nuevo.")
        return datos.cliente_id
    correo_de_otro(conn, datos.correo)
    cid = insertar_cliente(conn, datos.nombre, datos.tipo_cliente, datos.correo)
    auditar(conn, usuario_id, "crear_cliente", "clientes", cid, None, {"segmento": datos.tipo_cliente, "ciudad": None, "dias_credito": 0})
    return cid


def _comprobar(conn, sku: str | None, responsable: str | None, ya_estaba: str | None = None) -> None:
    """A quien ya no trabaja en la empresa no se le asigna nada nuevo, pero una PQR que ya tenía se puede corregir sin cambiarlo."""
    if sku is not None and conn.execute("SELECT 1 FROM productos WHERE sku = ?", (sku,)).fetchone() is None:
        raise HTTPException(422, f"Referencia {sku} no existe.")
    if responsable is not None:
        persona = conn.execute("SELECT activo FROM empleados WHERE empleado_id = ?", (responsable,)).fetchone()
        if persona is None:
            raise HTTPException(422, "Ese responsable no existe.")
        if not persona["activo"] and responsable != ya_estaba:
            raise HTTPException(422, "Esa persona está inactiva: elija otro responsable.")


def _sin_continuar(conn, hist_pqr_id: str) -> None:
    n = conn.execute("SELECT pqr_id FROM pqr WHERE hist_pqr_id = ?", (hist_pqr_id,)).fetchone()
    if n:
        raise HTTPException(409, f"Esa PQR ya se continuó en {_codigo(n['pqr_id'])}.")


def _comprobar_historica(conn, hist_pqr_id: str, cliente_id: str) -> None:
    h = conn.execute("SELECT cliente_id, estado FROM hist_pqr WHERE pqr_id = ?", (hist_pqr_id,)).fetchone()
    if h is None:
        raise HTTPException(422, "Esa PQR histórica no existe.")
    if h["cliente_id"] != cliente_id:
        raise HTTPException(422, "La PQR histórica es de otro cliente.")
    if h["estado"] != "Abierta":
        raise HTTPException(409, "Esa PQR histórica ya está cerrada.")
    _sin_continuar(conn, hist_pqr_id)


@router.post("/pqr", status_code=201)
def registrar(datos: PqrNueva, conn=Depends(obtener_conn), u=Depends(personal)):
    try:
        with transaccion(conn, usuario_id=u["id"]):
            cid = _cliente(conn, datos, u["id"])
            _comprobar(conn, datos.sku, datos.responsable)
            if datos.solicitud_id is not None and conn.execute(
                    "SELECT 1 FROM solicitudes WHERE solicitud_id = ? AND cliente_id = ? AND estado = 'ganada'",
                    (datos.solicitud_id, cid)).fetchone() is None:
                raise HTTPException(422, "Esa venta no es de este cliente.")
            if datos.hist_pqr_id is not None:
                _comprobar_historica(conn, datos.hist_pqr_id, cid)
            pid = conn.execute(
                "INSERT INTO pqr (cliente_id, solicitud_id, hist_pqr_id, sku, tipo, canal, descripcion, responsable, creado_por, actualizado_por)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING pqr_id",
                (cid, datos.solicitud_id, datos.hist_pqr_id, datos.sku, datos.tipo, datos.canal, datos.descripcion, datos.responsable,
                 u["id"], u["id"])).fetchone()["pqr_id"]
            despues = {"tipo": datos.tipo, "estado": "Abierta", "responsable": datos.responsable}
            if datos.hist_pqr_id is not None:
                despues["continua_a"] = datos.hist_pqr_id
            auditar(conn, u["id"], "crear_pqr", "pqr", _codigo(pid), None, despues)
    except psycopg.errors.UniqueViolation as e:
        # Otra persona la continuó entre la comprobación y el INSERT. Fuera de la transacción: ya se deshizo y se puede consultar.
        if e.diag.constraint_name == "pqr_hist_unica":
            _sin_continuar(conn, datos.hist_pqr_id)
        raise
    return {"id": pid, "codigo": _codigo(pid)}


# ---------- Seguimiento ----------

def _bloquear(conn, pid: int, estado: str) -> dict:
    """La fila bloqueada y en el estado que exige la acción: si otra persona la cambió mientras tanto, se ve aquí."""
    p = fila(conn.execute("SELECT estado, tipo, sku, descripcion, responsable FROM pqr WHERE pqr_id = ? FOR UPDATE", (pid,)).fetchone())
    if p is None:
        raise HTTPException(404, "PQR no encontrada.")
    if p["estado"] != estado:
        raise HTTPException(409, f"Esta PQR ya está {p['estado'].lower()}.")
    return p


class PqrCambio(Estricto):
    """Los cuatro campos son obligatorios; null quita la referencia o el responsable."""
    tipo: Tipo
    sku: str | None = Field(max_length=20)
    descripcion: str = Field(min_length=5, max_length=1000)
    responsable: str | None = Field(max_length=20)


@router.patch("/pqr/{pid}")
def editar(pid: int, datos: PqrCambio, conn=Depends(obtener_conn), u=Depends(personal)):
    with transaccion(conn, usuario_id=u["id"]):
        antes = _bloquear(conn, pid, "Abierta")
        _comprobar(conn, datos.sku, datos.responsable, antes["responsable"])
        cambios = {k: v for k, v in datos.model_dump().items() if v != antes[k]}
        if cambios:
            conn.execute("UPDATE pqr SET tipo = ?, sku = ?, descripcion = ?, responsable = ?, actualizado_en = now(), actualizado_por = ?"
                         " WHERE pqr_id = ?", (datos.tipo, datos.sku, datos.descripcion, datos.responsable, u["id"], pid))
            de = {k: antes[k] for k in cambios if k != "descripcion"}
            if "descripcion" in cambios:
                cambios["descripcion"] = "corregida"
            auditar(conn, u["id"], "editar_pqr", "pqr", _codigo(pid), de, cambios)
    return {"id": pid, "codigo": _codigo(pid)}


class Respuesta(Estricto):
    respuesta: str = Field(min_length=5, max_length=1000)


@router.post("/pqr/{pid}/cerrar")
def cerrar(pid: int, datos: Respuesta, conn=Depends(obtener_conn), u=Depends(personal)):
    with transaccion(conn, usuario_id=u["id"]):
        _bloquear(conn, pid, "Abierta")
        conn.execute("UPDATE pqr SET estado = 'Cerrada', respuesta = ?, cerrada_en = now(), cerrada_por = ?, actualizado_en = now(),"
                     " actualizado_por = ? WHERE pqr_id = ?", (datos.respuesta, u["id"], u["id"], pid))
        auditar(conn, u["id"], "cerrar_pqr", "pqr", _codigo(pid), {"estado": "Abierta"}, {"estado": "Cerrada"})
    return {"id": pid, "codigo": _codigo(pid)}


@router.post("/pqr/{pid}/reabrir")
def reabrir(pid: int, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Conserva la respuesta anterior, como texto editable al volver a cerrar."""
    with transaccion(conn, usuario_id=u["id"]):
        _bloquear(conn, pid, "Cerrada")
        conn.execute("UPDATE pqr SET estado = 'Abierta', cerrada_en = NULL, cerrada_por = NULL, actualizado_en = now(),"
                     " actualizado_por = ? WHERE pqr_id = ?", (u["id"], pid))
        auditar(conn, u["id"], "reabrir_pqr", "pqr", _codigo(pid), {"estado": "Cerrada"}, {"estado": "Abierta"})
    return {"id": pid, "codigo": _codigo(pid)}
