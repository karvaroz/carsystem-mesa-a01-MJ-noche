"""Reglas de las fotos de productos y solicitudes (ADR-008)."""
import logging

from app.integraciones import fotos_s3

log = logging.getLogger("carsystem.fotos")
MAX_BYTES = 5 * 1024 * 1024
MAX_FOTOS = 5  # por producto o solicitud


def formato_real(inicio: bytes) -> str | None:
    """Tipo según la firma del archivo, no según lo que declara quien lo sube."""
    if inicio.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if inicio.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if inicio[:4] == b"RIFF" and inicio[8:12] == b"WEBP":
        return "image/webp"
    return None


def fotos_de(conn, cfg, entidad: str, ids: list[str]) -> dict[str, list[dict]]:
    """{entidad_id: [{id, url}]} con URL de lectura de 15 minutos. Si S3 no está configurado o no hay credenciales,
    devuelve {}: el catálogo y la bandeja no dependen de las fotos."""
    if not cfg.imagenes_bucket or not ids:
        return {}
    filas = conn.execute("SELECT imagen_id, entidad_id, llave_s3 FROM imagenes WHERE entidad = ? AND estado = 'activa'"
                         " AND entidad_id = ANY(?) ORDER BY imagen_id", (entidad, ids)).fetchall()
    fotos: dict[str, list[dict]] = {}
    try:
        for f in filas:
            fotos.setdefault(f["entidad_id"], []).append({"id": f["imagen_id"], "url": fotos_s3.url_lectura(cfg, f["llave_s3"])})
    except fotos_s3.ErroresS3 as e:
        log.error("No se pudieron firmar las URL de las fotos: %s", type(e).__name__)
        return {}
    return fotos
