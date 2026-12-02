"""Dependencias compartidas: una conexión a PostgreSQL por petición (los endpoints corren en hilos)."""
from fastapi import Request

from app.db.conexion import conectar


def obtener_conn(request: Request):
    conn = conectar(request.app.state.cfg)
    try:
        yield conn
    finally:
        conn.close()


def obtener_cfg(request: Request):
    return request.app.state.cfg
