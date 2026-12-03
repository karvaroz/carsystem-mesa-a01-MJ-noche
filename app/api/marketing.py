"""Análisis de marketing para gerencia (DESIGN-MKT-01 §7): solo lectura, con costos y márgenes que no salen a otros roles."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.kpi import BOGOTA
from app.auth.seguridad import requiere_rol
from app.deps import obtener_cfg, obtener_conn
from app.reglas import marketing

router = APIRouter(prefix="/api", tags=["gerencia"])
gerencia = requiere_rol("gerencia")


@router.get("/marketing")
def ver(corte: date | None = Query(None), conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    hoy = datetime.now(BOGOTA).date()
    if corte is not None and corte > hoy:
        raise HTTPException(422, "La fecha de corte no puede ser futura.")
    return marketing.resumen(conn, cfg, corte or hoy)
