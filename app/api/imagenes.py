"""Fotos de productos y solicitudes con subida directa a S3 (ADR-008, diseño de AWS § 5.7).

1. POST /api/imagenes/subida devuelve una URL prefirmada. 2. El navegador sube el archivo a S3.
3. POST /api/imagenes/{id}/confirmar comprueba el archivo real y lo publica.
"""
import logging
import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, conectar, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.integraciones import fotos_s3
from app.reglas.fotos import MAX_BYTES, MAX_FOTOS, formato_real, fotos_de

router = APIRouter(prefix="/api/imagenes", tags=["imágenes"])
personal = requiere_rol("asesor", "gerencia")
gerencia = requiere_rol("gerencia")
log = logging.getLogger("carsystem.fotos")
Entidad = Literal["productos", "solicitudes"]
# SKU o número de solicitud. [0-9] y no \d, que acepta dígitos de otros alfabetos: "2٣" sería otro cupo de la solicitud 23.
ID_ENTIDAD = r"^([A-Z]{2}-[0-9]{3}|[1-9][0-9]{0,17})$"
SIN_S3 = "El servicio de fotos no está disponible. Intente más tarde."


class Subida(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entidad: Entidad
    entidad_id: str = Field(pattern=ID_ENTIDAD)
    tipo_contenido: Literal["image/jpeg", "image/png", "image/webp"]
    bytes: int = Field(ge=1, le=MAX_BYTES)


def con_bucket(cfg=Depends(obtener_cfg)):
    if not cfg.imagenes_bucket:
        raise HTTPException(503, "Las fotos no están configuradas en este servidor.")
    return cfg


def _verificar_permiso(u: dict, entidad: str) -> None:
    if entidad == "productos" and u["rol"] != "gerencia":
        raise HTTPException(403, "Solo gerencia cambia las fotos de los productos.")


def _bloquear_entidad(conn, entidad: str, entidad_id: str, abierta: bool = False) -> None:
    """Comprueba que exista y la bloquea: dos subidas simultáneas no rebasan el máximo de fotos.
    abierta=True rechaza una solicitud ya cerrada."""
    if entidad == "productos":
        f = conn.execute("SELECT 1 FROM productos WHERE sku = ? FOR UPDATE", (entidad_id,)).fetchone()
    else:
        f = entidad_id.isdigit() and conn.execute("SELECT estado FROM solicitudes WHERE solicitud_id = ? FOR UPDATE",
                                                  (int(entidad_id),)).fetchone()
    if not f:
        raise HTTPException(404, "Referencia no encontrada." if entidad == "productos" else "Solicitud no encontrada.")
    if abierta and entidad == "solicitudes" and f["estado"] in ("ganada", "perdida"):
        raise HTTPException(409, "La solicitud ya está cerrada: no admite fotos nuevas.")


def _borrar_sin_fallar(cfg, llave: str) -> None:
    """Limpieza de pendientes/: si falla, la regla de ciclo de vida del bucket lo borra."""
    try:
        fotos_s3.borrar(cfg, llave)
    except fotos_s3.ErroresS3 as e:
        log.warning("No se pudo borrar un archivo temporal de fotos: %s", type(e).__name__)


@router.get("")
def listar(entidad: Entidad, entidad_id: str = Query(pattern=ID_ENTIDAD), conn=Depends(obtener_conn), cfg=Depends(con_bucket),
           u=Depends(personal)):
    return fotos_de(conn, cfg, entidad, [entidad_id]).get(entidad_id, [])


@router.post("/subida", status_code=201)
def pedir_subida(datos: Subida, tareas: BackgroundTasks, conn=Depends(obtener_conn), cfg=Depends(con_bucket), u=Depends(personal)):
    _verificar_permiso(u, datos.entidad)
    llave = f"pendientes/{uuid.uuid4()}"
    try:
        url = fotos_s3.url_subida(cfg, llave, datos.tipo_contenido, datos.bytes)
    except fotos_s3.ErroresS3 as e:
        log.error("No se pudo firmar la subida de una foto: %s", type(e).__name__)
        raise HTTPException(503, SIN_S3) from None
    with transaccion(conn, usuario_id=u["id"]):
        _bloquear_entidad(conn, datos.entidad, datos.entidad_id, abierta=True)
        # Cuentan las activas y las pendientes cuya URL de subida sigue viva.
        n = conn.execute("SELECT count(*) FROM imagenes WHERE entidad = ? AND entidad_id = ? AND (estado = 'activa'"
                         " OR (estado = 'pendiente' AND creada_en > now() - make_interval(secs => ?)))",
                         (datos.entidad, datos.entidad_id, fotos_s3.SUBIDA_S)).fetchone()[0]
        if n >= MAX_FOTOS:
            raise HTTPException(409, f"Máximo {MAX_FOTOS} fotos. Si una subida falló, espere 5 minutos.")
        imagen_id = conn.execute(
            "INSERT INTO imagenes (entidad, entidad_id, llave_s3, tipo_contenido, bytes, subida_por) VALUES (?, ?, ?, ?, ?, ?)"
            " RETURNING imagen_id", (datos.entidad, datos.entidad_id, llave, datos.tipo_contenido, datos.bytes, u["id"])).fetchone()[0]
    tareas.add_task(_limpiar_abandonadas, cfg)
    return {"id": imagen_id, "url": url}


def _limpiar_abandonadas(cfg) -> None:
    """Borra, después de responder, hasta 10 fotos que nadie terminó de publicar en 24 horas: la fila y sus archivos,
    incluida la copia que dejó una confirmación interrumpida (el ciclo de vida del bucket solo cubre pendientes/)."""
    conn = conectar(cfg)
    try:
        with transaccion(conn):
            # SKIP LOCKED: otro servidor puede estar limpiando, o alguien borrando la misma foto.
            for f in conn.execute("SELECT * FROM imagenes WHERE estado <> 'activa' AND creada_en < now() - interval '24 hours'"
                                  " ORDER BY imagen_id LIMIT 10 FOR UPDATE SKIP LOCKED").fetchall():
                fotos_s3.borrar(cfg, f["llave_s3"])
                fotos_s3.borrar(cfg, _llave_publicada(f))
                conn.execute("DELETE FROM imagenes WHERE imagen_id = ?", (f["imagen_id"],))
    except fotos_s3.ErroresS3 as e:
        log.warning("No se pudieron limpiar las fotos abandonadas: %s", type(e).__name__)
    finally:
        conn.close()


def _imagen(conn, imagen_id: int, bloquear: bool = False):
    f = conn.execute("SELECT * FROM imagenes WHERE imagen_id = ?" + (" FOR UPDATE" if bloquear else ""), (imagen_id,)).fetchone()
    if f is None:
        raise HTTPException(404, "Foto no encontrada.")
    return f


@router.post("/{imagen_id}/confirmar")
def confirmar(imagen_id: int, conn=Depends(obtener_conn), cfg=Depends(con_bucket), u=Depends(personal)):
    f = _imagen(conn, imagen_id)
    _verificar_permiso(u, f["entidad"])
    if f["estado"] == "rechazada":
        raise HTTPException(409, "La foto fue rechazada. Súbala de nuevo.")
    destino = f["llave_s3"]
    try:
        if f["estado"] == "pendiente":
            destino = _publicar(conn, cfg, f, u)
        return {"id": imagen_id, "url": fotos_s3.url_lectura(cfg, destino)}
    except fotos_s3.NoSubida:
        raise HTTPException(409, "El archivo no terminó de subir. Intente de nuevo.") from None
    except fotos_s3.ErroresS3 as e:
        log.error("S3 falló al confirmar la foto %s: %s", imagen_id, type(e).__name__)
        raise HTTPException(503, SIN_S3) from None


def _de(f) -> dict:
    return {"entidad": f["entidad"], "entidad_id": f["entidad_id"]}


def _llave_publicada(f) -> str:
    return f"imagenes/{f['entidad']}/{f['entidad_id']}/{f['llave_s3'].removeprefix('pendientes/')}"


def _publicar(conn, cfg, f, u) -> str:
    temporal = f["llave_s3"]
    inicio, tamano, tipo, etag = fotos_s3.inspeccionar(cfg, temporal)
    if tamano != f["bytes"] or tipo != f["tipo_contenido"] or formato_real(inicio) != f["tipo_contenido"]:
        with transaccion(conn, usuario_id=u["id"]):
            conn.execute("UPDATE imagenes SET estado = 'rechazada' WHERE imagen_id = ? AND estado = 'pendiente'", (f["imagen_id"],))
        _borrar_sin_fallar(cfg, temporal)
        raise HTTPException(422, "El archivo no es una foto JPG, PNG o WebP válida.")
    destino = _llave_publicada(f)
    fotos_s3.publicar(cfg, temporal, destino, f["tipo_contenido"], etag)
    with transaccion(conn, usuario_id=u["id"]):
        _bloquear_entidad(conn, f["entidad"], f["entidad_id"])
        # Una confirmación tardía puede encontrar el cupo ya ocupado por otras fotos.
        activada = conn.execute(
            "UPDATE imagenes SET estado = 'activa', llave_s3 = ? WHERE imagen_id = ? AND estado = 'pendiente' AND"
            " (SELECT count(*) FROM imagenes WHERE entidad = ? AND entidad_id = ? AND estado = 'activa') < ?",
            (destino, f["imagen_id"], f["entidad"], f["entidad_id"], MAX_FOTOS)).rowcount
        if activada:
            auditar(conn, u["id"], "subir_foto", "imagenes", f["imagen_id"], None, _de(f))
        actual = conn.execute("SELECT estado FROM imagenes WHERE imagen_id = ?", (f["imagen_id"],)).fetchone()
    if not activada and (actual is None or actual["estado"] != "activa"):  # si ya es activa, otra petición la confirmó
        _borrar_sin_fallar(cfg, destino)
        raise HTTPException(409, f"Máximo {MAX_FOTOS} fotos." if actual else "La foto fue eliminada.")
    _borrar_sin_fallar(cfg, temporal)
    return destino


@router.delete("/{imagen_id}")
def eliminar(imagen_id: int, conn=Depends(obtener_conn), cfg=Depends(con_bucket), u=Depends(gerencia)):
    with transaccion(conn, usuario_id=u["id"]):
        # La fila queda bloqueada mientras se borra el archivo: una confirmación simultánea espera y ve que ya no existe.
        f = _imagen(conn, imagen_id, bloquear=True)
        # Primero el archivo: si S3 falla, la fila queda y se puede reintentar.
        try:
            fotos_s3.borrar(cfg, f["llave_s3"])
            if f["estado"] == "pendiente":  # una confirmación interrumpida pudo dejar ya la copia publicada
                fotos_s3.borrar(cfg, _llave_publicada(f))
        except fotos_s3.ErroresS3 as e:
            log.error("S3 falló al borrar la foto %s: %s", imagen_id, type(e).__name__)
            raise HTTPException(503, SIN_S3) from None
        conn.execute("DELETE FROM imagenes WHERE imagen_id = ?", (imagen_id,))
        auditar(conn, u["id"], "eliminar_foto", "imagenes", imagen_id, None, _de(f))
    return {"ok": True}
