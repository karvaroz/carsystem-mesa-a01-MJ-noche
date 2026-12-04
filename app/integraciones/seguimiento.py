"""Seguimiento (R4-02, SEC-11, BR-06): autorización aparte, baja, máximo 2 recordatorios, versión A/B (KPI-09).

También reintenta las respuestas con precio que quedaron pendientes porque Make no respondió.
"""
import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone

from app.auth.seguridad import borrar_eventos_vencidos, firmar
from app.db.conexion import ahora, conectar
from app.integraciones import make
from app.reglas import pedidos

log = logging.getLogger("carsystem.seguimiento")


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def programar(conn, cfg, solicitud_id: int) -> int:
    """Programa los 2 recordatorios si el cliente autorizó el seguimiento. Devuelve cuántos programó."""
    s = conn.execute(
        "SELECT s.autoriza_seguimiento, s.baja_seguimiento_en IS NOT NULL AS baja_seguimiento, c.autoriza_datos FROM solicitudes s"
        " JOIN clientes c ON c.cliente_id = s.cliente_id WHERE s.solicitud_id = ?", (solicitud_id,)).fetchone()
    if not s or not s["autoriza_seguimiento"] or s["baja_seguimiento"] or not s["autoriza_datos"]:  # v3: boolean (NULL = no registrado)
        return 0
    version = "A" if solicitud_id % 2 else "B"
    base = datetime.now(timezone.utc)
    for numero in (1, 2):
        conn.execute(
            "INSERT INTO recordatorios (solicitud_id, numero, version_ab, programado_para) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (solicitud_id, numero) DO NOTHING",
            (solicitud_id, numero, version, _iso(base + timedelta(minutes=cfg.seguimiento_minutos * numero))),
        )
    return 2


def reprogramar(conn, cfg, solicitud_id: int) -> None:
    """El correo salió más tarde de lo previsto: los recordatorios se cuentan desde ahora, no todos juntos."""
    conn.execute("UPDATE recordatorios SET programado_para = now() + make_interval(mins => ? * numero)"
                 " WHERE solicitud_id = ? AND enviado_en IS NULL AND NOT cancelado", (cfg.seguimiento_minutos, solicitud_id))


def reprogramar_cliente(conn, cfg, cliente_id: str) -> None:
    """El cliente vuelve a tener correo: los recordatorios que vencieron sin dirección no salen todos juntos."""
    for s in conn.execute("SELECT solicitud_id FROM solicitudes WHERE cliente_id = ? AND estado = 'precio_enviado'", (cliente_id,)).fetchall():
        reprogramar(conn, cfg, s["solicitud_id"])


def enlace_baja(cfg, solicitud_id: int) -> str:
    return f"{cfg.app_url}/baja/?token={firmar(cfg, f'baja:{solicitud_id}')}"


def enlace_pedido(cfg, solicitud_id: int) -> str:
    """El token va después de #: el navegador no lo envía al servidor y no queda en los registros."""
    return f"{cfg.app_url}/pedido/#{firmar(cfg, f'pedido:{solicitud_id}')}"


def datos_respuesta(conn, solicitud_id: int, borrador: str | None = None, cfg=None) -> dict:
    s = conn.execute(
        "SELECT s.solicitud_id AS id, s.codigo, s.valor_cotizado, s.vigencia_hasta, s.borrador_ia, c.nombre, c.correo FROM solicitudes s"
        " JOIN clientes c ON c.cliente_id = s.cliente_id WHERE s.solicitud_id = ?", (solicitud_id,)).fetchone()
    items = conn.execute(
        "SELECT i.sku, p.nombre AS producto, i.cantidad, i.precio_unitario FROM solicitud_items i"
        " JOIN productos p ON p.sku = i.sku WHERE i.solicitud_id = ? AND NOT i.es_venta_cruzada ORDER BY i.item_id",
        (solicitud_id,)).fetchall()
    return {
        "solicitud_id": s["id"], "nombre": s["nombre"], "correo": s["correo"], "precio_total": s["valor_cotizado"],
        "vigencia_hasta": s["vigencia_hasta"], "mensaje": borrador or s["borrador_ia"],
        "items": [dict(i) for i in items],
        # Botón «Seguir por WhatsApp» del correo: lo arma la API (agente de WhatsApp).
        "codigo": s["codigo"], "whatsapp_url": _whatsapp_url(cfg, s["codigo"]) if cfg else None,
        "pedido_url": enlace_pedido(cfg, solicitud_id) if cfg else None,  # botón «Confirmar pedido»
    }


def limpiar(cfg) -> None:
    """Borrados por plazo: los datos de entrega de los pedidos web a los 30 días del cierre y las direcciones de todos los límites de
    peticiones a las 25 horas. Cada uno falla por separado y ninguno detiene los recordatorios: se registra solo el tipo de error,
    sin valores de filas."""
    try:
        conn = conectar(cfg)
        try:
            for nombre, borrar in (("datos de pedidos", pedidos.borrar_datos_vencidos), ("eventos del límite", borrar_eventos_vencidos)):
                try:
                    n = borrar(conn)
                    if n:
                        log.info("Borrado por plazo: %s (%d)", nombre, n)
                except Exception as e:
                    log.error("Falló el borrado por plazo de %s (%s)", nombre, type(e).__name__)
        finally:
            conn.close()
    except Exception as e:
        log.error("Falló la conexión de los borrados por plazo (%s)", type(e).__name__)


def ciclo(cfg, con_borrado: bool = True) -> dict:
    """Una pasada: envía recordatorios vencidos y reintenta respuestas pendientes.

    Con varios procesos (1–2 servidores detrás del ALB) solo uno envía a la vez: un bloqueo consultivo de PostgreSQL,
    por sesión y por esquema. Quien no lo obtiene omite la pasada (omitido=True) y lo intenta en la siguiente.
    """
    if con_borrado:
        limpiar(cfg)  # antes de la salida sin Make: el borrado no depende de él ni del bloqueo de los recordatorios
    if not cfg.make_webhook_url:
        return {"recordatorios": 0, "reintentos": 0, "omitido": False}
    conn = conectar(cfg)
    clave = "hashtext(current_schema() || ':seguimiento')"
    if not conn.execute(f"SELECT pg_try_advisory_lock({clave})").fetchone()[0]:
        conn.close()
        return {"recordatorios": 0, "reintentos": 0, "omitido": True}
    enviados = reintentos = 0
    try:
        # Gerencia pudo quitar o corregir el correo del cliente, incluso durante esta pasada: se lee justo antes de cada envío.
        vencidos = conn.execute(
            "SELECT r.recordatorio_id AS id, r.solicitud_id, r.numero, r.version_ab, c.nombre FROM recordatorios r"
            " JOIN solicitudes s ON s.solicitud_id = r.solicitud_id JOIN clientes c ON c.cliente_id = s.cliente_id"
            " WHERE r.enviado_en IS NULL AND NOT r.cancelado AND r.programado_para <= ?"
            " AND s.estado = 'precio_enviado' AND s.baja_seguimiento_en IS NULL AND NOT s.envio_pendiente"
            " AND s.vigencia_hasta > ? AND c.correo IS NOT NULL ORDER BY r.recordatorio_id", (ahora(), ahora())).fetchall()
        for r in vencidos:
            # Mientras se enviaban los anteriores pudo llegar el pedido web, la baja o el cierre (BR-16), o cambiar el correo.
            actual = conn.execute(
                "SELECT c.correo FROM recordatorios r JOIN solicitudes s ON s.solicitud_id = r.solicitud_id"
                " JOIN clientes c ON c.cliente_id = s.cliente_id WHERE r.recordatorio_id = ?"
                " AND r.enviado_en IS NULL AND NOT r.cancelado AND s.estado = 'precio_enviado'", (r["id"],)).fetchone()
            if not actual or not actual["correo"]:
                continue
            ok = make.enviar(cfg, "recordatorio", {
                "solicitud_id": r["solicitud_id"], "numero": r["numero"], "version_ab": r["version_ab"],
                "nombre": r["nombre"], "correo": actual["correo"], "enlace_baja": enlace_baja(cfg, r["solicitud_id"]),
            })
            if ok:
                conn.execute("UPDATE recordatorios SET enviado_en = ? WHERE recordatorio_id = ? AND enviado_en IS NULL", (ahora(), r["id"]))
                enviados += 1
        # Una cotización vencida no se envía sola: al configurar Make saldrían precios viejos a todos los pendientes.
        pendientes = conn.execute(
            "SELECT s.solicitud_id AS id FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id"
            " WHERE s.estado = 'precio_enviado' AND s.envio_pendiente AND s.vigencia_hasta > ? AND c.correo IS NOT NULL"
            " ORDER BY s.solicitud_id", (ahora(),)).fetchall()
        for p in pendientes:
            # Pudo cerrarse o responderse a mano mientras se enviaban los anteriores.
            if not conn.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? AND estado = 'precio_enviado' AND envio_pendiente",
                                (p["id"],)).fetchone():
                continue
            datos = datos_respuesta(conn, p["id"], cfg=cfg)
            if datos["correo"] and make.enviar(cfg, "respuesta", datos):
                conn.execute("UPDATE solicitudes SET envio_pendiente = false WHERE solicitud_id = ?", (p["id"],))
                reprogramar(conn, cfg, p["id"])
                reintentos += 1
    finally:
        try:
            conn.execute(f"SELECT pg_advisory_unlock({clave})")  # al cerrar la sesión también se libera
        finally:
            conn.close()
    return {"recordatorios": enviados, "reintentos": reintentos, "omitido": False}


INTERVALO_BORRADO_S = 600  # los plazos son de 25 horas y 30 días: no hace falta mirarlos cada 20 segundos


async def bucle(cfg, intervalo_s: int = 20) -> None:
    ultimo_borrado = None
    while True:
        try:
            toca = ultimo_borrado is None or time.monotonic() - ultimo_borrado >= INTERVALO_BORRADO_S
            if toca:
                ultimo_borrado = time.monotonic()
            await asyncio.to_thread(ciclo, cfg, toca)
        except Exception:  # el bucle no debe morir por un error puntual; queda en el log
            log.exception("Fallo en el ciclo de seguimiento")
        await asyncio.sleep(intervalo_s)


def _whatsapp_url(cfg, codigo):
    from app.agente.servicio import whatsapp_url  # import tardío: evita un ciclo de importación
    return whatsapp_url(cfg, codigo)
