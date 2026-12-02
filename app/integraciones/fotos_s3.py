"""Bucket privado de fotos en S3. El navegador sube y lee con URL prefirmadas; los archivos no pasan por la API.

Las URL se firman con el rol del servidor, así que nunca dan más permisos que él (infra/modules/imagenes).
"""
from functools import lru_cache

import boto3
from botocore.config import Config as ConfigBoto
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

SUBIDA_S = 300
LECTURA_S = 900
ErroresS3 = (BotoCoreError, ClientError)


class NoSubida(Exception):
    """El archivo todavía no está en el bucket, o cambió mientras se comprobaba."""


def origen(cfg) -> str:
    return f"https://{cfg.imagenes_bucket}.s3.{cfg.imagenes_region}.amazonaws.com"


@lru_cache(maxsize=4)
def cliente(region: str):
    # Un cliente por proceso (es seguro entre hilos). Extremo regional y estilo virtual: la URL firmada queda en el
    # mismo origen que permite la CSP. Sin suma de comprobación automática: el navegador tendría que calcularla.
    # boto3 busca las credenciales una sola vez por cliente: sin ellas se lanza el error, que lru_cache no guarda, y la
    # siguiente petición vuelve a intentarlo. Si no, un fallo pasajero dejaría el servidor sin fotos hasta reiniciarlo.
    sesion = boto3.Session()
    if sesion.get_credentials() is None:
        raise NoCredentialsError
    return sesion.client("s3", region_name=region, endpoint_url=f"https://s3.{region}.amazonaws.com", config=ConfigBoto(
        signature_version="s3v4", s3={"addressing_style": "virtual"}, request_checksum_calculation="when_required",
        connect_timeout=3, read_timeout=10, retries={"total_max_attempts": 2, "mode": "standard"}))


def url_subida(cfg, llave: str, tipo: str, tamano: int) -> str:
    """PUT de un solo archivo: Content-Type y Content-Length van firmados, S3 rechaza otro tipo o tamaño."""
    return cliente(cfg.imagenes_region).generate_presigned_url("put_object", ExpiresIn=SUBIDA_S, Params={
        "Bucket": cfg.imagenes_bucket, "Key": llave, "ContentType": tipo, "ContentLength": tamano})


def url_lectura(cfg, llave: str) -> str:
    return cliente(cfg.imagenes_region).generate_presigned_url("get_object", ExpiresIn=LECTURA_S, Params={
        "Bucket": cfg.imagenes_bucket, "Key": llave})


def inspeccionar(cfg, llave: str) -> tuple[bytes, int, str, str]:
    """Primeros bytes, tamaño real, tipo declarado y ETag del archivo subido."""
    s3 = cliente(cfg.imagenes_region)
    try:
        r = s3.get_object(Bucket=cfg.imagenes_bucket, Key=llave, Range="bytes=0-15")
    except s3.exceptions.NoSuchKey:
        raise NoSubida from None
    with r["Body"] as cuerpo:
        inicio = cuerpo.read()
    return inicio, int(r["ContentRange"].rsplit("/", 1)[1]), r["ContentType"], r["ETag"]


def publicar(cfg, llave: str, destino: str, tipo: str, etag: str) -> None:
    """Copia el archivo ya comprobado. La URL de subida sigue viva unos minutos: con el ETag, si alguien reemplazó
    el archivo después de la comprobación, S3 no lo copia."""
    try:
        cliente(cfg.imagenes_region).copy_object(
            Bucket=cfg.imagenes_bucket, Key=destino, CopySource={"Bucket": cfg.imagenes_bucket, "Key": llave},
            CopySourceIfMatch=etag, MetadataDirective="REPLACE", ContentType=tipo)
    except ClientError as e:
        if e.response["Error"]["Code"] in ("PreconditionFailed", "NoSuchKey"):
            raise NoSubida from None
        raise


def borrar(cfg, llave: str) -> None:
    cliente(cfg.imagenes_region).delete_object(Bucket=cfg.imagenes_bucket, Key=llave)
