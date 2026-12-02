"""Login y logout (SEC-01). Mismo mensaje si falla el usuario o la contraseña (SR-02)."""
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auth.seguridad import COOKIE_CSRF, COOKIE_SESION, cerrar_sesion, iniciar_sesion, usuario_actual
from app.deps import obtener_cfg, obtener_conn

router = APIRouter(prefix="/api/auth", tags=["autenticación"])


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    usuario: str = Field(min_length=1, max_length=30)
    contrasena: str = Field(min_length=1, max_length=128)


@router.post("/login")
def login(datos: Login, request: Request, response: Response, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    ip = request.client.host if request.client else "?"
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
