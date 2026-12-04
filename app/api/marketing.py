"""Análisis de marketing (DESIGN-MKT-01 §7) y publicaciones del expediente, para gerencia: solo lectura, con costos y márgenes que no salen a otros roles."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.kpi import BOGOTA
from app.auth.seguridad import requiere_rol
from app.db.conexion import filas
from app.deps import obtener_cfg, obtener_conn
from app.reglas import marketing

router = APIRouter(prefix="/api", tags=["gerencia"])
gerencia = requiere_rol("gerencia")


@router.get("/marketing")
def ver(corte: str | None = Query(None, pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"), conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    hoy = datetime.now(BOGOTA).date()
    try:
        dia = date.fromisoformat(corte) if corte else hoy
    except ValueError:
        raise HTTPException(422, "Esa fecha no existe.") from None
    if dia > hoy:
        raise HTTPException(422, "La fecha de corte no puede ser futura.")
    return marketing.resumen(conn, cfg, dia)


@router.get("/publicaciones")
def publicaciones(conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Las del expediente, de julio a septiembre. clics es null si la plataforma no lo dio: no es 0."""
    return filas(conn.execute(
        "SELECT p.post_id AS id, p.fecha, p.red, p.formato, p.tema, p.texto, c.nombre AS campana, p.pagada, p.alcance, p.interacciones,"
        " p.clics_enlace AS clics, p.mensajes_directos AS mensajes"
        " FROM hist_publicaciones p JOIN campanas c USING (campana_id) ORDER BY p.fecha DESC, p.post_id DESC").fetchall())
