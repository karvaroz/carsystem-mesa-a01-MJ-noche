"""Lo que dejó el diagnóstico, para gerencia: problemas de datos y entrevistas (DESIGN-TABLAS-01, parte 4).

De un problema solo se marca si ya se resolvió, con una nota; el dato original no cambia. La auditoría no se puede borrar: guarda la
regla y si quedó resuelto, nunca el detalle ni la nota, que pueden decir qué hace una persona con nombre (Ley 1581, SR-TAB-03)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator

from app.api.negocio import Estricto
from app.api.productos import _sin_control
from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api", tags=["diagnóstico"])
gerencia = requiere_rol("gerencia")


# ---------- Problemas de datos ----------

# registro: el nombre, para no mostrar códigos como E04. Si no tiene nombre, o el registro ya no existe, queda su código.
PROBLEMAS = """
SELECT d.calidad_id AS id, d.regla,
       COALESCE(c.nombre, ca.nombre, e.nombre, p.sku || ' · ' || p.nombre, pu.tema || ', ' || to_char(pu.fecha, 'FMDD/FMMM/YYYY'),
                'Cotización ' || q.cotizacion_id, 'Contacto ' || i.interaccion_id, d.registro_id) AS registro,
       d.detalle, d.resuelto_en, u.usuario AS resuelto_por, d.nota_resolucion AS nota
FROM calidad_datos d
LEFT JOIN clientes c ON d.tabla = 'clientes' AND c.cliente_id = d.registro_id
LEFT JOIN campanas ca ON d.tabla = 'campanas' AND ca.campana_id = d.registro_id
LEFT JOIN empleados e ON d.tabla = 'accesos' AND e.empleado_id = d.registro_id
LEFT JOIN productos p ON d.tabla = 'conteos_inventario' AND p.sku = d.registro_id
LEFT JOIN hist_publicaciones pu ON d.tabla = 'hist_publicaciones' AND pu.post_id = d.registro_id
LEFT JOIN hist_cotizaciones q ON d.tabla = 'hist_cotizaciones' AND q.cotizacion_id = d.registro_id
LEFT JOIN hist_interacciones i ON d.tabla = 'hist_interacciones' AND i.interaccion_id = d.registro_id
LEFT JOIN usuarios u ON u.usuario_id = d.resuelto_por
ORDER BY d.calidad_id"""


class Resolucion(Estricto):
    """Los dos campos son obligatorios: al deshacer, la nota va en null."""
    resuelto: bool
    nota: str | None = Field(min_length=5, max_length=300)

    _control = field_validator("nota")(_sin_control)


@router.get("/calidad-datos")
def problemas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(PROBLEMAS).fetchall())


@router.patch("/calidad-datos/{pid}")
def resolver(pid: int, datos: Resolucion, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Deshacer borra la nota, y la auditoría no la tiene."""
    if datos.resuelto and datos.nota is None:
        raise HTTPException(422, "Escriba qué se hizo.")
    if not datos.resuelto and datos.nota is not None:
        raise HTTPException(422, "La nota solo va al marcarlo como resuelto.")
    with transaccion(conn, usuario_id=u["id"]):
        # Fila bloqueada: si otra persona la cambió mientras tanto, se ve aquí y no se reemplaza su nota.
        p = conn.execute("SELECT regla, resuelto_en FROM calidad_datos WHERE calidad_id = ? FOR UPDATE", (pid,)).fetchone()
        if p is None:
            raise HTTPException(404, "Problema no encontrado.")
        if datos.resuelto and p["resuelto_en"]:
            raise HTTPException(409, "Otra persona ya lo marcó como resuelto.")
        if not datos.resuelto and not p["resuelto_en"]:
            raise HTTPException(409, "Este problema ya está pendiente.")
        if datos.resuelto:
            conn.execute("UPDATE calidad_datos SET resuelto_en = now(), resuelto_por = ?, nota_resolucion = ? WHERE calidad_id = ?",
                         (u["id"], datos.nota, pid))
            accion = "resolver_dato"
        else:
            conn.execute("UPDATE calidad_datos SET resuelto_en = NULL, resuelto_por = NULL, nota_resolucion = NULL WHERE calidad_id = ?", (pid,))
            accion = "reabrir_dato"
        # La regla va solo en el valor nuevo: la pantalla de Auditoría muestra lo que difiere, y así dice siempre de qué problema se trata.
        auditar(conn, u["id"], accion, "calidad_datos", pid, {"resuelto": not datos.resuelto}, {"regla": p["regla"], "resuelto": datos.resuelto})
    return {"id": pid}


# ---------- Entrevistas ----------

@router.get("/testimonios")
def entrevistas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(
        "SELECT t.testimonio_id AS id, e.nombre AS persona, e.cargo, e.activo, t.fecha, t.tema, t.evidencias_relacionadas AS evidencias"
        " FROM testimonios t JOIN empleados e USING (empleado_id) ORDER BY t.fecha, t.testimonio_id").fetchall())
