"""Login y logout (SEC-01). Mismo mensaje si falla el usuario o la contraseña (SR-02)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth import restablecer
from app.auth.seguridad import (COOKIE_CSRF, COOKIE_SESION, ContrasenaNueva, cerrar_otras_sesiones, cerrar_sesion, hash_contrasena, iniciar_sesion,
                                ip_cliente, usuario_actual, verificar_contrasena)
from app.db.conexion import auditar, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.integraciones import make

router = APIRouter(prefix="/api/auth", tags=["autenticación"])


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usuario: str = Field(min_length=1, max_length=30)
    contrasena: str = Field(min_length=1, max_length=128)


@router.post("/login")
def login(datos: Login, request: Request, response: Response, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    ip = ip_cliente(request, cfg)
    if not request.app.state.limitador.permitir(f"login:{ip}", 10, 60):
        raise HTTPException(429, "Demasiados intentos. Espere un minuto.")
    resultado = iniciar_sesion(conn, cfg, datos.usuario.strip().lower(), datos.contrasena)
    if resultado is None:
        raise HTTPException(401, "Usuario o contraseña incorrectos.")
    token, csrf = resultado
    edad = cfg.sesion_horas * 3600
    response.set_cookie(COOKIE_SESION, token, max_age=edad, httponly=True, secure=cfg.https, samesite="lax", path="/")
    # La cookie CSRF la lee el JavaScript propio para enviarla en X-CSRF-Token (doble envío).
    response.set_cookie(COOKIE_CSRF, csrf, max_age=edad, httponly=False, secure=cfg.https, samesite="strict", path="/")
    u = conn.execute("SELECT usuario, rol FROM usuarios WHERE usuario = ?", (datos.usuario.strip().lower(),)).fetchone()
    return {"usuario": u["usuario"], "rol": u["rol"]}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, conn=Depends(obtener_conn), u=Depends(usuario_actual)):
    cerrar_sesion(conn, request.cookies.get(COOKIE_SESION, ""))
    response.delete_cookie(COOKIE_SESION, path="/")
    response.delete_cookie(COOKIE_CSRF, path="/")


@router.get("/yo")
def yo(u=Depends(usuario_actual)):
    return {"usuario": u["usuario"], "rol": u["rol"]}


class CambioContrasena(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actual: str = Field(min_length=1, max_length=128)
    nueva: ContrasenaNueva


@router.post("/contrasena")
def cambiar_contrasena(datos: CambioContrasena, request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg),
                       u=Depends(usuario_actual)):
    """La persona cambia su propia contraseña. Se cierran sus otras sesiones; esta sigue abierta."""
    if not request.app.state.limitador.permitir(f"contrasena:{u['id']}", 5, 600):
        raise HTTPException(429, "Demasiados intentos. Espere unos minutos.")
    if datos.nueva == datos.actual:
        raise HTTPException(422, "La contraseña nueva debe ser distinta de la actual.")
    with transaccion(conn, usuario_id=u["id"]):
        fila = conn.execute("SELECT hash_contrasena, correo FROM usuarios WHERE usuario_id = ?", (u["id"],)).fetchone()
        if not verificar_contrasena(datos.actual, fila["hash_contrasena"]):
            raise HTTPException(422, "La contraseña actual no es correcta.")
        conn.execute("UPDATE usuarios SET hash_contrasena = ? WHERE usuario_id = ?", (hash_contrasena(datos.nueva), u["id"]))
        restablecer.anular_enlaces(conn, u["id"])
        cerrar_otras_sesiones(conn, u["id"], request.cookies.get(COOKIE_SESION, ""))
        auditar(conn, u["id"], "cambiar_contrasena", "usuarios", u["id"])
    if fila["correo"]:
        make.enviar(cfg, "contrasena_cambiada", {"correo": fila["correo"], "usuario": u["usuario"]})
    return {"mensaje": "Contraseña actualizada. Cerramos sus otras sesiones."}


class Olvido(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usuario_o_correo: str = Field(min_length=1, max_length=120)


RESPUESTA_OLVIDO = {"mensaje": "Si la cuenta existe y tiene correo, le enviamos un enlace que vence en 30 minutos."}


@router.post("/olvide")
def olvide(datos: Olvido, request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    """Siempre responde lo mismo: no revela si el usuario o el correo existen (SR-16)."""
    ip = ip_cliente(request, cfg)
    if not request.app.state.limitador.permitir(f"olvide:{ip}", 5, 600):
        raise HTTPException(429, "Demasiadas solicitudes. Espere unos minutos.")
    valor = datos.usuario_o_correo.strip().lower()
    u = conn.execute("SELECT usuario_id AS id, usuario, correo FROM usuarios WHERE activo AND (usuario = ? OR lower(correo) = ?)",
                     (valor, valor)).fetchone()
    if u is not None:
        # Bloqueo de escritura: dos pedidos simultáneos no dejan dos enlaces válidos (como en /restablecer).
        with transaccion(conn, inmediata=True):
            envio = restablecer.preparar_envio(conn, cfg, dict(u), "olvido")
        restablecer.enviar(cfg, envio)
    return RESPUESTA_OLVIDO


class NuevaContrasena(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)
    contrasena: ContrasenaNueva


@router.post("/restablecer")
def restablecer_contrasena(datos: NuevaContrasena, request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    ip = ip_cliente(request, cfg)
    if not request.app.state.limitador.permitir(f"restablecer:{ip}", 10, 600):
        raise HTTPException(429, "Demasiados intentos. Espere unos minutos.")
    with transaccion(conn, inmediata=True):
        u = restablecer.usar_enlace(conn, cfg, datos.token, datos.contrasena)
    if u is None:
        raise HTTPException(400, "El enlace no es válido, ya se usó o venció. Pida uno nuevo.")
    if u["correo"]:
        make.enviar(cfg, "contrasena_cambiada", {"correo": u["correo"], "usuario": u["usuario"]})
    return {"mensaje": "Contraseña actualizada. Ya puede entrar.", "usuario": u["usuario"]}
