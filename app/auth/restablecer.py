"""Enlaces de un solo uso para fijar o restablecer la contraseña del personal (SR-16).

- El token es aleatorio (32 bytes); en la base solo se guarda su SHA-256.
- Vence (30 min por olvido; 24 h por invitación o envío de gerencia) y se usa una sola vez.
- Al usarlo se cierran todas las sesiones del usuario y se desbloquea la cuenta.
- Los enlaces se arman con APP_URL, nunca con el encabezado Host.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from app.auth.seguridad import hash_contrasena
from app.db.conexion import ahora, auditar
from app.integraciones import make

VIGENCIA = {"olvido": timedelta(minutes=30), "invitacion": timedelta(hours=24), "gerencia": timedelta(hours=24)}
ESPERA_ENTRE_ENVIOS = timedelta(minutes=2)  # evita bombardear un buzón con enlaces


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def anular_enlaces(conn, usuario_id: int) -> None:
    """Un enlace nuevo o una contraseña cambiada dejan sin efecto los enlaces sin usar."""
    conn.execute("UPDATE restablecimientos SET usado_en = ? WHERE usuario_id = ? AND usado_en IS NULL", (ahora(), usuario_id))


def crear_enlace(conn, cfg, usuario_id: int, motivo: str) -> str | None:
    """Crea un token y devuelve el enlace. None si se pidió otro hace menos de 2 minutos."""
    t = datetime.now(timezone.utc)
    reciente = conn.execute(
        "SELECT 1 FROM restablecimientos WHERE usuario_id = ? AND usado_en IS NULL AND creado_en > ?",
        (usuario_id, _iso(t - ESPERA_ENTRE_ENVIOS))).fetchone()
    if reciente and motivo == "olvido":
        return None
    anular_enlaces(conn, usuario_id)
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO restablecimientos (token_hash, usuario_id, motivo, creado_en, expira_en) VALUES (?, ?, ?, ?, ?)",
                 (_hash(token), usuario_id, motivo, _iso(t), _iso(t + VIGENCIA[motivo])))
    return f"{cfg.app_url}/restablecer/?token={token}"


def preparar_envio(conn, cfg, usuario: dict, motivo: str) -> tuple[str, dict] | None:
    """Crea el enlace (dentro de la transacción) y devuelve (tipo, datos) para Make.
    El envío se hace después del COMMIT para no retener el bloqueo de escritura."""
    if not usuario.get("correo"):
        return None
    enlace = crear_enlace(conn, cfg, usuario["id"], motivo)
    if enlace is None:
        return None
    tipo = "invitacion" if motivo == "invitacion" else "restablecer_contrasena"
    return tipo, {
        "correo": usuario["correo"], "usuario": usuario["usuario"], "enlace": enlace,
        "vence_en_minutos": int(VIGENCIA[motivo].total_seconds() // 60),
    }


def enviar(cfg, envio: tuple[str, dict] | None) -> bool:
    return bool(envio) and make.enviar(cfg, *envio)


def usar_enlace(conn, cfg, token: str, contrasena: str) -> dict | None:
    """Fija la contraseña si el token es válido. Devuelve el usuario o None (token inválido, vencido o usado)."""
    fila = conn.execute(
        "SELECT r.usuario_id, r.expira_en, r.usado_en, u.usuario, u.correo, u.activo FROM restablecimientos r"
        " JOIN usuarios u ON u.usuario_id = r.usuario_id WHERE r.token_hash = ?", (_hash(token),)).fetchone()
    if fila is None or fila["usado_en"] or not fila["activo"] or fila["expira_en"] <= ahora():
        return None
    t = ahora()
    conn.execute("UPDATE usuarios SET hash_contrasena = ?, intentos_fallidos = 0, bloqueado_hasta = NULL WHERE usuario_id = ?",
                 (hash_contrasena(contrasena), fila["usuario_id"]))
    conn.execute("UPDATE restablecimientos SET usado_en = ? WHERE token_hash = ?", (t, _hash(token)))
    conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (fila["usuario_id"],))
    auditar(conn, fila["usuario_id"], "restablecer_contrasena", "usuarios", fila["usuario_id"])
    return {"id": fila["usuario_id"], "usuario": fila["usuario"], "correo": fila["correo"]}


def contrasena_inutilizable() -> str:
    """Hash de una contraseña aleatoria que nadie conoce: el usuario invitado entra solo con su enlace."""
    return hash_contrasena(secrets.token_urlsafe(48))
