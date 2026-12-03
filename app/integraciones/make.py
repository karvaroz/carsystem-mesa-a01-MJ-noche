"""Un solo webhook de Make con router por "tipo" (ADR-003). Make envía los correos.

Clientes: respuesta, recordatorio, pedido. Personal: aviso_asesor, alerta_roas, invitacion, bienvenida,
restablecer_contrasena, contrasena_cambiada. Ver docs/make-correos.md.
"""
import logging

import httpx

log = logging.getLogger("carsystem.make")
TIPOS = {"respuesta", "aviso_asesor", "recordatorio", "pedido", "alerta_roas",
         "invitacion", "bienvenida", "restablecer_contrasena", "contrasena_cambiada"}


def enviar(cfg, tipo: str, datos: dict) -> bool:
    """Devuelve True si Make aceptó el envío. Nunca lanza: el llamador marca envio_pendiente."""
    if tipo not in TIPOS:
        raise ValueError(tipo)
    if not cfg.make_webhook_url:
        log.warning("MAKE_WEBHOOK_URL no configurado: envío '%s' queda pendiente", tipo)
        return False
    try:
        r = httpx.post(cfg.make_webhook_url, json={"tipo": tipo, **datos}, timeout=5.0)
        ok = 200 <= r.status_code < 300
        log.log(logging.INFO if ok else logging.WARNING, "Make respondió %s para '%s'", r.status_code, tipo)
        return ok
    except httpx.HTTPError as e:
        log.warning("Make no disponible para '%s': %s", tipo, type(e).__name__)
        return False
