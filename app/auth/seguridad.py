"""Autenticación, sesiones, roles, CSRF y límites de peticiones (SR-01, SR-02, SR-03, SR-10, SR-11)."""
import hashlib
import hmac
import ipaddress
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
from fastapi import Depends, HTTPException, Request
from pydantic import AfterValidator, Field

from app.db.conexion import ahora, auditar, conectar, transaccion
from app.deps import obtener_conn

log = logging.getLogger("carsystem.seguridad")
_aviso_proxy_emitido = False  # una vez por proceso

COOKIE_SESION = "carsystem_sesion"
COOKIE_CSRF = "carsystem_csrf"
MIN_LONGITUD_CONTRASENA = 10  # DD-07 (valor por defecto hasta que el dueño decida)


def ip_cliente(request: Request, cfg) -> str:
    """IP real del visitante. CloudFront-Viewer-Address ("ip:puerto", IPv6 sin corchetes) solo se acepta
    si la conexión llega desde una red de cfg.redes_proxy (el ALB); en otro caso un cliente podría falsificarla."""
    if not request.client:
        return "?"
    origen = request.client.host
    try:
        confiable = any(ipaddress.ip_address(origen) in ipaddress.ip_network(r) for r in cfg.redes_proxy)
    except ValueError:
        return origen
    valor = request.headers.get("cloudfront-viewer-address", "")
    if confiable and valor:
        try:
            return str(ipaddress.ip_address(valor.rsplit(":", 1)[0]))
        except ValueError:
            pass
    if confiable:
        _avisar_sin_direccion_del_visitante()
    return origen


def _avisar_sin_direccion_del_visitante() -> None:
    """Una petición llegó desde la red del proxy sin una dirección de visitante válida: los límites por conexión (BR-20, 10
    minutos) contarían a todos los clientes como uno solo. Un aviso por proceso, sin direcciones ni valores de cabeceras."""
    global _aviso_proxy_emitido
    if not _aviso_proxy_emitido:
        _aviso_proxy_emitido = True
        log.warning("Una petición llegó desde una red de REDES_PROXY sin CloudFront-Viewer-Address válida: los límites por "
                    "conexión pueden estar contando a todos los visitantes como uno solo. Revise la configuración de CloudFront y del ALB.")


def conexion_de(ip: str) -> str:
    """A quién se le cuenta un límite diario: la IPv4 completa o la red /64 en IPv6, que un mismo equipo recorre a voluntad.
    Una IPv4 escrita como IPv6 (::ffff:a.b.c.d) es esa IPv4. Lo que no es una dirección queda igual."""
    try:
        dir_ = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if dir_.version == 4:
        return str(dir_)
    if dir_.ipv4_mapped:
        return str(dir_.ipv4_mapped)
    return str(ipaddress.IPv6Network((int(dir_), 64), strict=False))


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _cabe_en_bcrypt(contrasena: str) -> str:
    if len(contrasena.encode("utf-8")) > 72:
        raise ValueError("La contraseña es muy larga: use máximo 72 caracteres (menos si lleva tildes o eñes).")
    return contrasena


# Contraseña nueva en cualquier endpoint: bcrypt solo admite 72 bytes.
ContrasenaNueva = Annotated[str, Field(min_length=MIN_LONGITUD_CONTRASENA, max_length=128), AfterValidator(_cabe_en_bcrypt)]


def hash_contrasena(contrasena: str) -> str:
    if len(contrasena) < MIN_LONGITUD_CONTRASENA:
        raise ValueError(f"La contraseña debe tener al menos {MIN_LONGITUD_CONTRASENA} caracteres.")
    return bcrypt.hashpw(contrasena.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verificar_contrasena(contrasena: str, hash_guardado: str) -> bool:
    try:
        return bcrypt.checkpw(contrasena.encode("utf-8"), hash_guardado.encode("ascii"))
    except ValueError:
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


# Hash ficticio para que un usuario inexistente tarde lo mismo que uno real (sin filtrar quién existe).
_HASH_FICTICIO = bcrypt.hashpw(b"usuario-inexistente", bcrypt.gensalt()).decode("ascii")


def iniciar_sesion(conn, cfg, usuario: str, contrasena: str) -> tuple[str, str] | None:
    """Devuelve (token, csrf) o None. Bloquea tras cfg.intentos_login fallos (SR-02)."""
    u = conn.execute("SELECT *, usuario_id AS id FROM usuarios WHERE usuario = ? AND activo", (usuario,)).fetchone()
    if u is None:
        verificar_contrasena(contrasena, _HASH_FICTICIO)
        return None
    ahora_dt = datetime.now(timezone.utc)
    if u["bloqueado_hasta"] and _parse(u["bloqueado_hasta"]) > ahora_dt:
        return None
    if not verificar_contrasena(contrasena, u["hash_contrasena"]):
        intentos = u["intentos_fallidos"] + 1
        bloqueo = _iso(ahora_dt + timedelta(minutes=cfg.bloqueo_minutos)) if intentos >= cfg.intentos_login else None
        with transaccion(conn):  # fila y evento en la misma transacción: la auditoría los muestra como una sola acción
            conn.execute(
                "UPDATE usuarios SET intentos_fallidos = ?, bloqueado_hasta = ? WHERE usuario_id = ?",
                (0 if bloqueo else intentos, bloqueo, u["id"]),
            )
            if bloqueo:
                auditar(conn, u["id"], "bloqueo_login", "usuarios", u["id"])
        return None
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with transaccion(conn):
        conn.execute("UPDATE usuarios SET intentos_fallidos = 0, bloqueado_hasta = NULL WHERE usuario_id = ?", (u["id"],))
        conn.execute(
            "INSERT INTO sesiones (token_hash, usuario_id, csrf, creada_en, expira_en) VALUES (?, ?, ?, ?, ?)",
            (_hash_token(token), u["id"], csrf, ahora(), _iso(ahora_dt + timedelta(hours=cfg.sesion_horas))),
        )
        auditar(conn, u["id"], "login", "sesiones", u["id"])
    return token, csrf


def cerrar_sesion(conn, token: str) -> None:
    conn.execute("DELETE FROM sesiones WHERE token_hash = ?", (_hash_token(token),))


def cerrar_otras_sesiones(conn, usuario_id: int, token_actual: str) -> None:
    conn.execute("DELETE FROM sesiones WHERE usuario_id = ? AND token_hash <> ?", (usuario_id, _hash_token(token_actual)))


def usuario_de_sesion(conn, token: str | None) -> dict | None:
    if not token:
        return None
    s = conn.execute(
        "SELECT s.csrf, s.expira_en, u.usuario_id AS id, u.usuario, u.rol FROM sesiones s"
        " JOIN usuarios u ON u.usuario_id = s.usuario_id WHERE s.token_hash = ? AND u.activo",
        (_hash_token(token),),
    ).fetchone()
    if s is None or _parse(s["expira_en"]) <= datetime.now(timezone.utc):
        return None
    return dict(s)


def usuario_actual(request: Request, conn=Depends(obtener_conn)) -> dict:
    u = usuario_de_sesion(conn, request.cookies.get(COOKIE_SESION))
    if u is None:
        raise HTTPException(401, "Inicie sesión.")
    # CSRF de doble envío: toda petición que cambia datos con sesión lleva el encabezado (SR-11).
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        enviado = request.headers.get("X-CSRF-Token", "")
        if not hmac.compare_digest(enviado, u["csrf"]):
            raise HTTPException(403, "Token CSRF inválido.")
    return u


def requiere_rol(*roles: str):
    """El rol se verifica en el servidor; la interfaz solo oculta botones (SR-03)."""

    def dependencia(u: dict = Depends(usuario_actual)) -> dict:
        if u["rol"] not in roles:
            raise HTTPException(403, "No tiene permiso para esta acción.")
        return u

    return dependencia


class LimitadorPG:
    """Ventana deslizante por clave (SR-10) guardada en PostgreSQL: todos los servidores comparten los conteos.

    Usa el rol de la API (carsystem_api) y el reloj de la base, así los servidores nunca discrepan. Un bloqueo
    consultivo por clave, dentro de la transacción, evita que dos peticiones simultáneas rebasen el máximo."""

    def __init__(self, cfg) -> None:
        self._cfg = cfg

    def permitir(self, clave: str, maximo: int, ventana_s: int) -> bool:
        conn = conectar(self._cfg)
        try:
            with transaccion(conn):
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(?))", ("limite:" + clave,))
                conn.execute("DELETE FROM eventos_limite WHERE clave = ? AND creado_en < now() - make_interval(secs => ?)",
                             (clave, ventana_s))
                if conn.execute("SELECT count(*) FROM eventos_limite WHERE clave = ?", (clave,)).fetchone()[0] >= maximo:
                    return False
                conn.execute("INSERT INTO eventos_limite (clave) VALUES (?)", (clave,))
                return True
        finally:
            conn.close()


HORAS_EVENTOS = 25  # más que la ventana más larga que cuenta filas de eventos_limite: las 24 horas de BR-20 (app/reglas/pedidos.py)


def borrar_eventos_vencidos(conn) -> int:
    """Borra las filas de más de HORAS_EVENTOS de todos los límites: guardan direcciones IP (Ley 1581) y LimitadorPG solo borra las
    de la clave que consulta, así que las de quien no vuelve quedarían para siempre. Ningún límite las cuenta ya. Devuelve cuántas borró.

    LimitadorPG puede estar borrando las mismas filas en otro orden: con lock_timeout menor que deadlock_timeout (1 s) casi siempre
    se rinde este borrado, que se repite a los 10 minutos, y no la petición de un visitante. No es una garantía: si el borrado
    tarda más de 500 ms (la primera vez, con muchas filas), una petición que ya esperaba puede fallar una vez."""
    with transaccion(conn):
        conn.execute("SET LOCAL lock_timeout = '500ms'")
        return conn.execute("DELETE FROM eventos_limite WHERE creado_en <= now() - make_interval(hours => ?)", (HORAS_EVENTOS,)).rowcount


def firmar(cfg, valor: str) -> str:
    firma = hmac.new(cfg.secret_key.encode(), valor.encode(), hashlib.sha256).hexdigest()[:32]
    return f"{valor}.{firma}"


def verificar_firma(cfg, token: str) -> str | None:
    if not token.isascii():  # compare_digest falla con texto que no es ASCII: un enlace dañado no debe dar un error 500
        return None
    valor, _, firma = token.rpartition(".")
    if not valor:
        return None
    esperado = firmar(cfg, valor).rpartition(".")[2]
    return valor if hmac.compare_digest(firma, esperado) else None
