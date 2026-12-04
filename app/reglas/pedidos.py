"""Pedido web: unidades apartadas, creación y confirmación del pedido (docs/design/pedido-web.md BR-11 a BR-16 y BR-19 a BR-21).

Una reserva está activa mientras la solicitud siga en precio_enviado y el pedido esté confirmado o su reservado_hasta no haya
pasado. reserva_activa es la única definición en Python; la vista disponible_actual (db/migraciones/v14.sql) dice lo mismo en SQL
y tests/test_pedidos.py comprueba que coinciden. El saldo (movimientos_stock) no cambia: el reorden sigue usándolo."""
from datetime import datetime, timezone

from fastapi import HTTPException

from app.agente import horario
from app.agente.correo_vendedor import pesos
from app.db.conexion import ahora, auditar, filas, transaccion


def reserva_activa(solicitud: str, pedido: str) -> str:
    """La condición con los alias de cada consulta: fragmentos fijos del código, nunca valores."""
    return f"{solicitud}.estado = 'precio_enviado' AND ({pedido}.confirmado_en IS NOT NULL OR {pedido}.reservado_hasta > now())"


RESERVA_ACTIVA = reserva_activa("q", "p")


def saldo_de(conn, sku: str) -> int:
    return conn.execute("SELECT COALESCE(SUM(cantidad), 0)::BIGINT FROM movimientos_stock WHERE sku = ?", (sku,)).fetchone()[0]


def sql_apartado_por_otros(sku: str, solicitud_id: str) -> str:
    """Consulta de una fila (total, confirmado): unidades que apartan los pedidos activos de OTRAS solicitudes, sin recortar.
    Los argumentos son fragmentos fijos del código (un marcador o una columna), nunca valores."""
    return ("SELECT COALESCE(SUM(i.cantidad), 0)::BIGINT AS total,"
            " COALESCE(SUM(i.cantidad) FILTER (WHERE p.confirmado_en IS NOT NULL), 0)::BIGINT AS confirmado"
            " FROM pedidos p JOIN solicitudes q ON q.solicitud_id = p.solicitud_id JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id"
            f" WHERE i.sku = {sku} AND p.solicitud_id <> {solicitud_id} AND {RESERVA_ACTIVA}")


def reservado_por_otros(conn, sku: str, solicitud_id: int, solo_confirmados: bool = False) -> int:
    f = conn.execute(sql_apartado_por_otros("?", "?"), (sku, solicitud_id)).fetchone()
    return f["confirmado"] if solo_confirmados else f["total"]


def disponible_para(conn, sku: str, solicitud_id: int, solo_confirmados: bool = False) -> int:
    """Saldo menos lo apartado por otros pedidos, nunca menos de 0. Las unidades de la propia solicitud cuentan como suyas.
    solo_confirmados: no descuenta lo que apartan los pedidos sin confirmar (BR-14)."""
    return max(0, saldo_de(conn, sku) - reservado_por_otros(conn, sku, solicitud_id, solo_confirmados))


def tiene_pedido(conn, solicitud_id: int) -> bool:
    return conn.execute("SELECT 1 FROM pedidos WHERE solicitud_id = ?", (solicitud_id,)).fetchone() is not None


def faltantes(conn, solicitud_id: int, solo_confirmados: bool = False) -> list[dict]:
    """Productos de la cotización que hoy no alcanzan, con las unidades que quedan para este cliente y el nombre que aceptó (BR-21)."""
    items = filas(conn.execute(f"SELECT i.sku, {nombre_aceptado('pe', 'i', 'p')} AS producto, i.cantidad FROM solicitud_items i"
                               " JOIN productos p ON p.sku = i.sku LEFT JOIN pedidos pe ON pe.solicitud_id = i.solicitud_id"
                               " WHERE i.solicitud_id = ? ORDER BY i.item_id", (solicitud_id,)).fetchall())
    for i in items:
        i["quedan"] = disponible_para(conn, i["sku"], solicitud_id, solo_confirmados)
    return [i for i in items if i["quedan"] < i["cantidad"]]


# ---------- Venta del personal (BR-15 y BR-19) ----------

CAMPO_APARTADAS = "usar_apartadas_sin_confirmar"  # el de app.api.solicitudes.Cierre


class SinUnidades(HTTPException):
    """409 con `campos`: la venta se puede cerrar si el personal acepta usar lo apartado por pedidos sin confirmar.
    El aviso va en la clave del campo y las unidades en `<campo>.<sku>`, como los demás errores de un campo anidado."""

    def __init__(self, mensaje: str, aviso: str, usadas: dict[str, int]):
        super().__init__(409, mensaje)
        self.campos = {CAMPO_APARTADAS: aviso, **{f"{CAMPO_APARTADAS}.{sku}": str(n) for sku, n in usadas.items()}}


def confirmado_propio(conn, solicitud_id: int) -> dict[str, int]:
    """Unidades por sku del pedido de esta solicitud, si está confirmado. Se lee antes de agregar productos al cierre."""
    return {f["sku"]: f["cantidad"] for f in conn.execute(
        "SELECT i.sku, i.cantidad FROM pedidos p JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id"
        " WHERE p.solicitud_id = ? AND p.confirmado_en IS NOT NULL", (solicitud_id,)).fetchall()}


def _aviso_de_uso(usadas: dict[str, int], apartadas: dict[str, int]) -> str:
    partes = [f"la única unidad de {sku}" if apartadas[sku] == 1 else f"{n} de las {apartadas[sku]} unidades de {sku}"
              for sku, n in usadas.items()]
    lista = " y ".join(filter(None, [", ".join(partes[:-1]), partes[-1]]))
    return f"Esta venta usaría {lista} {'apartada' if list(apartadas.values()) == [1] else 'apartadas'} por pedidos sin confirmar."


def exigir_unidades_de_venta(conn, solicitud_id: int, items: list[dict], propio: dict[str, int], aceptadas: dict[str, int]) -> dict:
    """Se llama con el bloqueo global tomado. Lo físico y lo confirmado por otros nunca se pasan por alto; lo apartado sin
    confirmar, solo hasta las unidades por sku que el personal aceptó: si hoy harían falta más, se avisa otra vez.
    propio (confirmado_propio): esas unidades ya son de este cliente y se entregan sin aviso.
    Devuelve lo que se agrega a la auditoría: vacío si no hizo falta usar lo apartado."""
    avisos, apartadas, usadas = [], {}, {}
    for it in sorted(items, key=lambda i: i["sku"]):
        sku, cantidad, suyas = it["sku"], it["cantidad"], propio.get(it["sku"], 0)
        saldo, otros = saldo_de(conn, sku), reservado_por_otros(conn, sku, solicitud_id)
        confirmadas = reservado_por_otros(conn, sku, solicitud_id, solo_confirmados=True)
        aviso = (f"No hay existencias suficientes de {sku} (quedan {saldo}"
                 + (f", {otros} reservadas para otros pedidos" if otros else "") + ").")
        if saldo - confirmadas < cantidad:
            raise HTTPException(409, aviso)
        usa = (cantidad - suyas) - max(0, saldo - otros - suyas)
        if usa > 0:
            avisos.append(aviso)
            apartadas[sku], usadas[sku] = otros - confirmadas, usa
    if not usadas:
        return {}
    if any(n > aceptadas.get(sku, 0) for sku, n in usadas.items()):
        raise SinUnidades(avisos[0], _aviso_de_uso(usadas, apartadas), usadas)
    afectados = conn.execute(
        "SELECT DISTINCT p.solicitud_id FROM pedidos p JOIN solicitudes q ON q.solicitud_id = p.solicitud_id"
        " JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id WHERE i.sku = ANY(?::text[]) AND p.solicitud_id <> ?"
        f" AND p.confirmado_en IS NULL AND {RESERVA_ACTIVA} ORDER BY p.solicitud_id", (list(usadas), solicitud_id)).fetchall()
    return {"apartadas_sin_confirmar": usadas, "pedidos_afectados": [f["solicitud_id"] for f in afectados]}


# ---------- El pedido del cliente (TASK-PEDIDO-03, BR-11, BR-13 y BR-16) ----------

PEDIDOS_POR_DIA = 3  # BR-20: pedidos creados en 24 horas desde la misma conexión
_CLAVE_DIA = "pedido24h:"  # en eventos_limite; distinta de "ped:", la del límite por 10 minutos
ENLACE_INVALIDO = "Este enlace no es válido."
NO_SE_PIDE = {"cerrada": "Esta cotización ya está cerrada.", "sin_precio": "Un asesor todavía está revisando su solicitud.",
              "whatsapp": "Ya confirmó esta compra por WhatsApp.", "vencida": "Su cotización venció. Pida el precio de nuevo."}


def _cotizacion(conn, solicitud_id: int):
    s = conn.execute(
        "SELECT s.codigo, s.estado, s.vigencia_hasta, COALESCE(c.valor_cop, s.valor_cotizado) AS total,"  # vendida: lo que se vendió
        " COALESCE(w.estado = 'compra_confirmada', false) AS por_whatsapp, p.solicitud_id AS pedido, p.entrega, p.creado_en,"
        " p.reservado_hasta, p.confirmado_en FROM solicitudes s LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id"
        " LEFT JOIN pedidos p ON p.solicitud_id = s.solicitud_id LEFT JOIN cierres c ON c.solicitud_id = s.solicitud_id"
        " WHERE s.solicitud_id = ?", (solicitud_id,)).fetchone()
    if s is None:
        raise HTTPException(404, ENLACE_INVALIDO)
    return s


def _motivo(s) -> str | None:
    """Por qué no se puede pedir, sin mirar existencias."""
    if s["pedido"]:
        return "ya_pedida"
    if s["estado"] in ("ganada", "perdida"):
        return "cerrada"
    if s["estado"] != "precio_enviado":
        return "sin_precio"
    if s["por_whatsapp"]:
        return "whatsapp"
    if not s["vigencia_hasta"] or s["vigencia_hasta"] <= ahora():
        return "vencida"
    return None


def _estado_pedido(s) -> str:
    """El estado que ve el cliente se calcula; no se guarda aparte."""
    if s["estado"] in ("ganada", "perdida"):
        return "entregado" if s["estado"] == "ganada" else "cancelado"
    return "confirmado" if s["confirmado_en"] else "recibido"


def nombre_aceptado(pedido: str, item: str, producto: str) -> str:
    """El nombre guardado con el pedido; el de hoy si no hay pedido o el producto se agregó al cerrar (BR-21).
    Los argumentos son alias fijos del código, nunca valores."""
    return f"COALESCE({pedido}.nombres_productos ->> {item}.sku, {producto}.nombre)"


def vista(conn, solicitud_id: int) -> dict:
    """Lo que muestra el enlace. Sin nombre, correo, teléfono, dirección ni cantidades en existencia. Solo lee."""
    s = _cotizacion(conn, solicitud_id)
    motivo = _motivo(s) or ("sin_unidades" if faltantes(conn, solicitud_id) else None)
    v = {"codigo": s["codigo"], "estado": s["estado"], "total": s["total"], "vigencia_hasta": s["vigencia_hasta"],
         "items": filas(conn.execute(f"SELECT i.sku, {nombre_aceptado('pe', 'i', 'p')} AS producto, i.cantidad, i.precio_unitario"
                                     " FROM solicitud_items i JOIN productos p ON p.sku = i.sku"
                                     " LEFT JOIN pedidos pe ON pe.solicitud_id = i.solicitud_id WHERE i.solicitud_id = ? ORDER BY i.item_id",
                                     (solicitud_id,)).fetchall()),
         "puede_pedir": motivo is None}
    if motivo:
        v["motivo"] = motivo
    if s["pedido"]:
        v["pedido"] = {"estado": _estado_pedido(s), **{k: s[k] for k in ("entrega", "creado_en", "reservado_hasta")}}
    return v


def _exigir_cupo_del_dia(conn, conexion: str) -> None:
    """BR-20. Se llama con el bloqueo global tomado: dos pedidos a la vez no pasan del máximo."""
    hechos = conn.execute("SELECT COUNT(*) FROM eventos_limite WHERE clave = ? AND creado_en > now() - interval '24 hours'",
                          (_CLAVE_DIA + conexion,)).fetchone()[0]
    if hechos >= PEDIDOS_POR_DIA:
        raise HTTPException(429, f"Ya se hicieron {PEDIDOS_POR_DIA} pedidos desde esta conexión en las últimas 24 horas."
                                 " Escríbanos o acérquese al mostrador y le ayudamos.")


def _anotar_en_el_dia(conn, conexion: str) -> None:
    """Cuenta el pedido. Los vencidos los borra el ciclo de seguimiento (seguridad.borrar_eventos_vencidos): aquí se tiene el bloqueo global."""
    conn.execute("INSERT INTO eventos_limite (clave) VALUES (?)", (_CLAVE_DIA + conexion,))


def crear(conn, solicitud_id: int, datos, conexion: str) -> bool:
    """Crea el pedido (datos: app.api.pedidos.PedidoIn; conexion: auth.seguridad.conexion_de). False si ya existía: se conserva
    sin cambios y no gasta el límite del día.

    Primero el bloqueo global (el mismo del cierre) y después la fila de la solicitud (el mismo del agente de WhatsApp), siempre
    en ese orden; todo lo que se decide se lee después de tener los dos."""
    with transaccion(conn, inmediata=True):
        conn.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (solicitud_id,))
        s = _cotizacion(conn, solicitud_id)
        motivo = _motivo(s)
        if motivo == "ya_pedida":
            return False
        if motivo:
            raise HTTPException(409, NO_SE_PIDE[motivo])
        if datos.total_esperado != s["total"]:
            raise HTTPException(409, "El total cambió. Revíselo antes de confirmar.")
        faltan = faltantes(conn, solicitud_id)
        if faltan:
            raise HTTPException(409, f"Ya no hay unidades suficientes de {', '.join(f['sku'] for f in faltan)}.")
        _exigir_cupo_del_dia(conn, conexion)
        conn.execute(
            "INSERT INTO pedidos (solicitud_id, entrega, telefono, municipio, direccion, notas, total_cop, autoriza_datos_en,"
            " reservado_hasta, nombres_productos) VALUES (?, ?, ?, ?, ?, ?, ?, now(), ?, (SELECT jsonb_object_agg(i.sku, p.nombre)"
            " FROM solicitud_items i JOIN productos p ON p.sku = i.sku WHERE i.solicitud_id = ?))",
            (solicitud_id, datos.entrega, datos.telefono, datos.municipio, datos.direccion, datos.notas, s["total"],
             horario.cierre_siguiente_dia(datetime.now(timezone.utc), horario.festivos_de(conn)), solicitud_id))
        _anotar_en_el_dia(conn, conexion)
        conn.execute("UPDATE recordatorios SET cancelado = true WHERE solicitud_id = ? AND enviado_en IS NULL", (solicitud_id,))
        auditar(conn, None, "pedido_web", "solicitudes", solicitud_id, None, {"entrega": datos.entrega})  # sin datos personales
    return True


def exigir_total_aceptado(conn, solicitud_id: int) -> None:
    """Con la solicitud bloqueada. Esta versión no cambia una cotización con pedido, pero la anterior sí puede mientras las dos
    corren a la vez en un despliegue. Sin pedido web no hay nada que comparar."""
    t = conn.execute("SELECT p.total_cop, s.valor_cotizado FROM pedidos p JOIN solicitudes s ON s.solicitud_id = p.solicitud_id"
                     " WHERE p.solicitud_id = ?", (solicitud_id,)).fetchone()
    if t and t["total_cop"] != t["valor_cotizado"]:
        raise HTTPException(409, f"El total de la cotización cambió después del pedido: el cliente aceptó {pesos(t['total_cop'])} y ahora"
                                 f" es {pesos(t['valor_cotizado'])}. No confirme ni entregue este pedido: ciérrelo como perdida y"
                                 " registre una solicitud nueva. Antes, acuerde el nuevo total con el cliente; si tiene crédito, solo"
                                 " con un contacto que ya esté en los registros de la empresa.")


def confirmar(conn, solicitud_id: int, usuario_id: int) -> str:
    """El personal confirma el pedido (BR-14). Repetirlo devuelve la misma fecha y no registra nada más.

    Siempre revisa las unidades, aunque la reserva siga activa: una venta de mostrador pudo usarlas (BR-19). Solo cuentan el
    saldo y lo CONFIRMADO por otros: así todo pedido confirmado está cubierto y dos sin confirmar no se bloquean entre sí."""
    with transaccion(conn, inmediata=True, usuario_id=usuario_id):
        conn.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (solicitud_id,))
        s = conn.execute("SELECT s.estado, p.confirmado_en FROM pedidos p JOIN solicitudes s ON s.solicitud_id = p.solicitud_id"
                         " WHERE p.solicitud_id = ?", (solicitud_id,)).fetchone()
        if s is None:
            raise HTTPException(404, "Esta solicitud no tiene un pedido web.")
        if s["estado"] != "precio_enviado":
            raise HTTPException(409, "La solicitud ya está cerrada.")
        if s["confirmado_en"]:
            return s["confirmado_en"]
        exigir_total_aceptado(conn, solicitud_id)
        faltan = faltantes(conn, solicitud_id, solo_confirmados=True)
        if faltan:
            detalle = "; ".join(f"{f['sku']} {f['producto']} (pide {f['cantidad']}, quedan {f['quedan']})" for f in faltan)
            raise HTTPException(409, f"No alcanzan las unidades para confirmar este pedido: {detalle}.")
        confirmado_en = conn.execute("UPDATE pedidos SET confirmado_en = now(), confirmado_por = ? WHERE solicitud_id = ?"
                                     " RETURNING confirmado_en", (usuario_id, solicitud_id)).fetchone()["confirmado_en"]
        auditar(conn, usuario_id, "confirmar_pedido", "solicitudes", solicitud_id)
    return confirmado_en


# ---------- Borrado de los datos de entrega (TASK-PEDIDO-05, PD-04, SR-33, Ley 1581) ----------

DIAS_CONSERVACION = 30  # desde el cierre de la solicitud, ganada o perdida; un pedido sobre una solicitud abierta no se borra


def borrar_datos_vencidos(conn) -> int:
    """Deja en NULL teléfono, municipio, dirección y notas de los pedidos cuya solicitud se cerró hace más de DIAS_CONSERVACION
    días, y registra un evento `borrar_datos_pedido` por pedido, sin usuario ni datos. Todo en una transacción: nunca una fila
    sin su evento ni un evento sin su fila. Dos servidores a la vez no repiten un pedido: la fila bloqueada por el otro se
    omite y, cuando este la ve, ya está marcada. Devuelve cuántos pedidos borró."""
    with transaccion(conn):
        borrados = conn.execute(
            "WITH vencidos AS (SELECT p.solicitud_id FROM pedidos p WHERE p.datos_borrados_en IS NULL AND EXISTS"
            " (SELECT 1 FROM cierres c WHERE c.solicitud_id = p.solicitud_id AND c.creado_en < now() - make_interval(days => ?))"
            " ORDER BY p.solicitud_id FOR UPDATE OF p SKIP LOCKED)"
            " UPDATE pedidos SET telefono = NULL, municipio = NULL, direccion = NULL, notas = NULL, datos_borrados_en = now()"
            " FROM vencidos WHERE pedidos.solicitud_id = vencidos.solicitud_id AND pedidos.datos_borrados_en IS NULL"
            " RETURNING pedidos.solicitud_id", (DIAS_CONSERVACION,)).fetchall()
        for f in sorted(borrados, key=lambda f: f["solicitud_id"]):
            auditar(conn, None, "borrar_datos_pedido", "solicitudes", f["solicitud_id"])
    return len(borrados)
