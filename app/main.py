"""Aplicación FastAPI: API + páginas en un solo proceso (ADR-001)."""
import asyncio
import contextlib
import logging
import os
import re
from pathlib import Path

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agente.servicio import sembrar_vendedores
from app.api import agente, auth, catalogo, diagnostico, equipo, gerencia, imagenes, inventario, kpi, listas, marketing, negocio, pedidos, pqr, productos, resultados, solicitudes
from app.auth.seguridad import LimitadorPG
from app.config import Config, cargar_config
from app.db.conexion import VERSION, conectar, version_esquema
from app.integraciones import fotos_s3, seguimiento
from app.limite_cuerpo import LimiteCuerpo
from app.reglas import precio

FRONTEND = Path(os.environ.get("CARSYSTEM_FRONTEND", Path(__file__).resolve().parent.parent / "frontend" / "out"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx anota en INFO la dirección completa de cada petición y la del webhook de Make es un secreto (MAKE_WEBHOOK_URL).
# make.py y gemini.py registran el resultado sin la dirección.
logging.getLogger("httpx").setLevel(logging.WARNING)


def _ocultar_token(registro: logging.LogRecord) -> bool:
    """uvicorn anota la dirección completa y en AWS eso va a CloudWatch: el valor de ?token= (KPI_TOKEN) no se guarda."""
    if isinstance(registro.args, tuple):
        registro.args = tuple(re.sub(r"([?&]token=)[^&]*", r"\1***", a) if isinstance(a, str) else a for a in registro.args)
    return True


logging.getLogger("uvicorn.access").addFilter(_ocultar_token)
# Política de contenido de la API y de CloudFront (infra/modules/frontend/main.tf, locals.csp_app): deben ser idénticas
# (tests/test_infra.py). Next.js exportado inserta scripts de arranque en línea: se permite 'unsafe-inline' solo para
# scripts y estilos; React escapa todo texto y no se usa dangerouslySetInnerHTML (ADR-004, SR-12).
# {fotos} es el origen del bucket de fotos: el navegador las sube (connect-src) y las muestra (img-src) directo de S3.
CSP_APP: str = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:{fotos}; "
                "font-src 'self'; connect-src 'self'{fotos}; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
# La interfaz no usa cámara, micrófono, ubicación ni pagos: las fotos se eligen con <input type="file"> (SR-30).
PERMISOS: str = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
COOP: str = "same-origin"

CODIGOS = {400: "SOLICITUD_INVALIDA", 401: "NO_AUTENTICADO", 403: "SIN_PERMISO", 404: "NO_ENCONTRADO",
           409: "CONFLICTO", 413: "CUERPO_DEMASIADO_GRANDE", 422: "VALIDACION", 429: "DEMASIADAS_PETICIONES", 503: "NO_DISPONIBLE"}


def crear_app(cfg: Config | None = None, seguimiento_activo: bool = True) -> FastAPI:
    cfg = cfg or cargar_config()

    @contextlib.asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        # La API no crea ni migra tablas (corre con el rol carsystem_api): solo comprueba la versión (ADR-007).
        conn = conectar(cfg)
        try:
            v = version_esquema(conn)
        finally:
            conn.close()
        if v < VERSION:
            raise RuntimeError(f"La base está en la versión {v} y la aplicación necesita la {VERSION}: "
                               "ejecute python -m app.db.cargar con el dueño de las tablas.")
        conn = conectar(cfg)
        try:
            sembrar_vendedores(conn, cfg)  # vendedores del .env si la tabla está vacía
        finally:
            conn.close()
        tarea = None
        if seguimiento_activo:
            tarea = asyncio.create_task(seguimiento.bucle(cfg))
        yield
        if tarea:
            tarea.cancel()

    # Con HTTPS (AWS) la documentación se apaga: en producción solo sirve de mapa a un atacante (SR-30).
    app = FastAPI(title="Carsystem 360 · MVP", version="1.0.0", lifespan=ciclo_de_vida,
                  docs_url=None if cfg.https else "/api/docs", redoc_url=None,
                  openapi_url=None if cfg.https else "/openapi.json")
    app.state.cfg = cfg
    app.state.limitador = LimitadorPG(cfg)
    csp_app = CSP_APP.format(fotos=f" {fotos_s3.origen(cfg)}" if cfg.imagenes_bucket else "")
    app.add_middleware(LimiteCuerpo)  # antes de encabezados(): el primero que se agrega queda más adentro

    @app.middleware("http")
    async def encabezados(request: Request, call_next):
        respuesta = await call_next(request)
        csp = csp_app
        if request.url.path == "/api/docs":
            csp = "default-src 'self' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net"
        respuesta.headers["Content-Security-Policy"] = csp
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["Referrer-Policy"] = "same-origin"
        respuesta.headers["X-Frame-Options"] = "DENY"
        respuesta.headers["Permissions-Policy"] = PERMISOS
        respuesta.headers["Cross-Origin-Opener-Policy"] = COOP
        if request.url.path.startswith("/api/"):  # datos de clientes y precios: ni el navegador ni un intermediario los guarda
            respuesta.headers.setdefault("Cache-Control", "no-store")
        if cfg.https:
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
        return respuesta

    @app.exception_handler(StarletteHTTPException)
    async def error_http(request: Request, exc: StarletteHTTPException):
        error = {"codigo": CODIGOS.get(exc.status_code, "ERROR"), "mensaje": exc.detail}
        if campos := getattr(exc, "campos", None):  # app.reglas.pedidos.SinUnidades
            error["campos"] = campos
        return JSONResponse({"error": error}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def error_validacion(request: Request, exc: RequestValidationError):
        campos = {}
        for e in exc.errors():
            nombre = ".".join(str(p) for p in e["loc"] if p not in ("body", "query", "path"))
            campos[nombre or "solicitud"] = e["msg"].removeprefix("Value error, ")
        return JSONResponse({"error": {"codigo": "VALIDACION", "mensaje": "Revise los datos enviados.", "campos": campos}},
                            status_code=422)

    @app.exception_handler(precio.ReferenciaInexistente)
    @app.exception_handler(precio.TotalFueraDeRango)
    async def cotizacion_invalida(request: Request, exc: ValueError):
        return JSONResponse({"error": {"codigo": "VALIDACION", "mensaje": str(exc)}}, status_code=422)

    @app.exception_handler(psycopg.errors.CheckViolation)
    async def regla_de_la_base(request: Request, exc: psycopg.errors.CheckViolation):
        # Reglas que v3 hace cumplir en la base (precio mínimo, saldo, reloj, autorización de seguimiento).
        # Los mensajes de sus triggers están escritos para personas; los de restricciones CHECK no, y no se exponen.
        # Solo los RAISE de los triggers (sin constraint_name) se reconocen, por el inicio exacto de su mensaje.
        texto = "" if exc.diag.constraint_name else (exc.diag.message_primary or "")
        if texto.startswith("precio de "):  # fn_precio_no_bajo_costo
            mensaje = "El precio queda por debajo del mínimo permitido."
        elif texto.startswith("saldo insuficiente"):  # fn_saldo_no_negativo
            mensaje = "No hay existencias suficientes."
        elif "no autorizó el seguimiento" in texto or "se dio de baja del seguimiento" in texto:  # fn_recordatorio_autorizado
            mensaje = "El cliente no autorizó el seguimiento o se dio de baja."
        else:
            mensaje = "Los datos no cumplen una regla del negocio."
        return JSONResponse({"error": {"codigo": "CONFLICTO", "mensaje": mensaje}}, status_code=409)

    @app.exception_handler(psycopg.DataError)
    async def dato_imposible(request: Request, exc: psycopg.DataError):
        # Valores que pasan la forma pero la base no puede guardar (carácter nulo, número fuera de rango).
        # Con ruta y traza: también llega aquí un error de una consulta propia (división por cero, conversión).
        logging.getLogger("carsystem").error("Dato rechazado por la base en %s %s", request.method, request.url.path, exc_info=exc)
        return JSONResponse({"error": {"codigo": "VALIDACION", "mensaje": "Revise los datos enviados."}}, status_code=422)

    @app.exception_handler(Exception)
    async def error_interno(request: Request, exc: Exception):
        logging.getLogger("carsystem").exception("Error no controlado")
        return JSONResponse({"error": {"codigo": "ERROR_INTERNO", "mensaje": "Ocurrió un error. Intente de nuevo."}},
                            status_code=500, headers={"Cache-Control": "no-store"})  # este error no pasa por encabezados()

    for r in (catalogo.router, solicitudes.router, gerencia.router, inventario.router, resultados.router, marketing.router, negocio.router, productos.router, kpi.router, auth.router,
              pedidos.router, agente.router, agente.gestion, imagenes.router, pqr.router, listas.router, equipo.router, diagnostico.router):
        app.include_router(r)

    @app.get("/api/salud")
    def salud():
        return {"ok": True}

    @app.get("/api/contacto")
    def contacto():
        """Público: solo el número de WhatsApp de la empresa, para el botón flotante. Sin número, la web no lo muestra."""
        return {"whatsapp_numero": cfg.whatsapp_numero or None}

    # Interfaz Next.js exportada como archivos estáticos y servida por la API en el mismo origen (ADR-004).
    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND), html=True), name="interfaz")
    else:
        @app.get("/", include_in_schema=False)
        def sin_interfaz():
            return HTMLResponse("<p>Falta la interfaz: ejecute <code>npm run build</code> en <code>frontend/</code>.</p>", 503)
    return app


app = crear_app()
