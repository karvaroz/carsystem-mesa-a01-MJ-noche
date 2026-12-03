"""Tope del cuerpo de las peticiones: un envío enorme no llena la memoria del servidor (TH-21, SR-27)."""
from fastapi import HTTPException

# El cuerpo válido más largo (POST /api/productos, 50 vehículos con todos los textos al máximo) ocupa unos 55 KB en UTF-8.
# Las fotos van directo a S3.
MAX_CUERPO = 65_536


class LimiteCuerpo:
    """Cuenta los bytes que llegan, con o sin Content-Length, y corta la lectura al pasar el tope.

    No se usa FastAPI(max_body_size=…): con un Content-Length grande responde texto plano, sin el formato de error de la API
    ni los encabezados de seguridad. Va por dentro de los demás middleware para que el 413 pase por error_http.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        recibido = 0

        async def contar():
            nonlocal recibido
            mensaje = await receive()
            recibido += len(mensaje.get("body", b""))
            if recibido > MAX_CUERPO:
                raise HTTPException(413, "La solicitud es demasiado grande.")
            return mensaje

        await self.app(scope, contar if scope["type"] == "http" else receive, send)
