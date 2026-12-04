"""Solicitud, respuesta automática, bandeja del asesor y cierre (R1-06…R1-09, docs/design/domain-model.md §3)."""
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.api.catalogo import compatibilidades_que_aplican
from app.auth.seguridad import ip_cliente, requiere_rol, verificar_firma
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.agente.servicio import asignar_codigo, whatsapp_url
from app.ia import gemini
from app.integraciones import make, seguimiento
from app.reglas import campanas
from app.reglas.fotos import fotos_de
from app.reglas.pedidos import (confirmado_propio, exigir_total_aceptado, exigir_unidades_de_venta, nombre_aceptado, reserva_activa,
                                sql_apartado_por_otros)
from app.reglas.precio import TOTAL_MAXIMO, TotalFueraDeRango, cotizar

router = APIRouter(prefix="/api", tags=["solicitudes"])
# Sin separadores de URL ni de listas de destinatarios: el personal le escribe desde un enlace mailto:.
CORREO = re.compile(r"^[^@\s?&%#,;:<>()\"\\]{1,64}@[^@\s?&%#,;:<>()\"\\]+\.[^@\s?&%#,;:<>()\"\\]{2,}$")
SKU = r"^[A-Z]{2}-\d{3}$"
# Código del enlace de campaña: el id (CMP-01) o con el canal delante, como en la guía (?c=WA-CMP01).
ENLACE_CAMPANA = re.compile(r"(?:[A-Z]{2,10}-)?CMP-?([0-9]{2})", re.IGNORECASE)
MOTIVOS = ("Precio", "Compró a competidor", "Respuesta tardía", "Sin seguimiento", "Sin disponibilidad")
ORIGENES = ("Cliente recurrente", "Publicación Instagram", "Pauta Instagram", "Publicación Facebook",
            "Perfil de Google", "Referido", "Difusión WhatsApp talleres", "Otro")


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def validar_correo(v: str | None) -> str | None:
    if v is None:
        return None
    if not CORREO.match(v):
        raise ValueError("Correo inválido.")
    return v.lower()


def exigir_ley_1581(v: bool) -> bool:
    if v is not True:
        raise ValueError("Debe aceptar el tratamiento de datos (Ley 1581 de 2012).")
    return v


class Item(Estricto):
    sku: str = Field(pattern=SKU)
    cantidad: int = Field(ge=1, le=50)


class Vehiculo(Estricto):
    marca: str | None = Field(None, max_length=40)
    linea: str | None = Field(None, max_length=40)
    anio: int | None = Field(None, ge=1950, le=2030)


class SolicitudIn(Estricto):
    nombre: str = Field(min_length=2, max_length=80)
    correo: str = Field(max_length=120)
    tipo_cliente: Literal["Taller", "Particular"]
    canal: Literal["WhatsApp", "Mostrador", "Teléfono", "Instagram", "Correo", "Web"] = "Web"
    items: list[Item] = Field(min_length=1, max_length=5)
    vehiculo: Vehiculo | None = None

    @field_validator("items")
    @classmethod
    def _una_linea_por_referencia(cls, v: list[Item]) -> list[Item]:
        """La misma referencia dos veces se suma en una línea (v3: UNIQUE (solicitud_id, sku))."""
        suma: dict[str, int] = {}
        for it in v:
            suma[it.sku] = suma.get(it.sku, 0) + it.cantidad
        if any(c > 50 for c in suma.values()):
            raise ValueError("Máximo 50 unidades por referencia.")
        return [Item(sku=s, cantidad=c) for s, c in suma.items()]
    mensaje: str | None = Field(None, max_length=1000)
    origen: Literal[ORIGENES] | None = None  # type: ignore[valid-type]
    campana: str | None = None
    acepta_ley_1581: bool
    autoriza_seguimiento: bool = False

    @field_validator("campana")
    @classmethod
    def _campana(cls, v: str | None) -> str | None:
        """Un enlace mal escrito no debe impedir cotizar: se ignora el código."""
        m = ENLACE_CAMPANA.fullmatch(v or "")
        return f"CMP-{m.group(1)}" if m else None

    @field_validator("correo")
    @classmethod
    def _correo(cls, v: str | None) -> str | None:
        return validar_correo(v)

    @field_validator("acepta_ley_1581")
    @classmethod
    def _ley(cls, v: bool) -> bool:
        return exigir_ley_1581(v)


class SolicitudEquipoIn(SolicitudIn):
    """La registra el personal mientras atiende: un cliente conocido (cliente_id) o uno nuevo, con o sin correo."""
    cliente_id: str | None = Field(None, pattern=r"^C\d{3}$")
    nombre: str | None = Field(None, min_length=2, max_length=80)
    correo: str | None = Field(None, max_length=120)
    tipo_cliente: Literal["Taller", "Particular"] | None = None
    canal: Literal["WhatsApp", "Mostrador", "Teléfono", "Instagram", "Facebook", "Correo", "Web"]

    @model_validator(mode="after")
    def _conocido_o_nuevo(self):
        if not self.cliente_id and not (self.nombre and self.tipo_cliente):
            raise ValueError("Elija un cliente o escriba el nombre y el tipo del cliente nuevo.")
        return self


def bloquear_altas(conn) -> None:
    """Dos altas a la vez no toman el mismo código de cliente ni el mismo correo. Se libera al terminar la transacción.
    Va siempre antes de bloquear la fila de un cliente: en otro orden, dos transacciones se esperarían entre sí."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext('carsystem:clientes'))")


def insertar_cliente(conn, nombre: str, segmento: str, correo: str | None, ciudad: str | None = None, dias_credito: int = 0) -> str:
    """Única alta de clientes: asigna el código. Quien la llama ya comprobó el correo y la autorización de datos."""
    bloquear_altas(conn)
    # Clientes nuevos desde C101; v3 admite C000–C999 (^C[0-9]{3}$).
    ultimo = conn.execute("SELECT MAX(substr(cliente_id, 2)::int) FROM clientes WHERE cliente_id ~ '^C[0-9]{3}$'"
                          " AND substr(cliente_id, 2)::int > 100").fetchone()[0]
    siguiente = (ultimo or 100) + 1
    if siguiente > 999:
        raise HTTPException(503, "No hay más códigos de cliente disponibles; avise a un asesor.")
    nuevo = f"C{siguiente:03d}"
    conn.execute(
        "INSERT INTO clientes (cliente_id, nombre, segmento, ciudad, dias_credito, condicion_pago, correo, autoriza_datos, autoriza_datos_en)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, true, ?)",
        (nuevo, nombre, segmento, ciudad, dias_credito, "Crédito" if dias_credito else "Contado", correo, ahora()))
    return nuevo


def _cliente(conn, datos: SolicitudIn) -> str:
    bloquear_altas(conn)
    c = conn.execute("SELECT cliente_id FROM clientes WHERE correo = ?", (datos.correo,)).fetchone()
    if c:
        conn.execute("UPDATE clientes SET autoriza_datos = true, autoriza_datos_en = ? WHERE cliente_id = ?", (ahora(), c["cliente_id"]))
        return c["cliente_id"]
    return insertar_cliente(conn, datos.nombre, datos.tipo_cliente, datos.correo)


def correo_de_otro(conn, correo: str | None) -> None:
    """El personal no registra a una persona con el correo de otra: el pedido quedaría a nombre equivocado."""
    if not correo:
        return
    bloquear_altas(conn)
    otro = conn.execute("SELECT cliente_id, nombre FROM clientes WHERE lower(correo) = ?", (correo,)).fetchone()
    if otro:
        raise HTTPException(409, f"Ese correo ya es de {otro['nombre']} ({otro['cliente_id']}). Si es la misma persona, búsquela y elíjala.")


def _cliente_conocido(conn, cfg, datos: SolicitudEquipoIn, usuario_id: int) -> str:
    if datos.correo:
        bloquear_altas(conn)
    c = conn.execute("SELECT correo FROM clientes WHERE cliente_id = ? FOR UPDATE", (datos.cliente_id,)).fetchone()
    if c is None:
        raise HTTPException(422, "Ese cliente no existe. Búsquelo de nuevo.")
    nuevo = datos.correo if not c["correo"] else None  # un correo ya registrado no se reemplaza desde aquí
    correo_de_otro(conn, nuevo)
    if nuevo:  # queda quién lo agregó, no la dirección (Ley 1581)
        auditar(conn, usuario_id, "agregar_correo_cliente", "clientes", datos.cliente_id)
    conn.execute("UPDATE clientes SET autoriza_datos = true, autoriza_datos_en = ?, correo = COALESCE(correo, ?) WHERE cliente_id = ?",
                 (ahora(), nuevo, datos.cliente_id))
    if nuevo:
        seguimiento.reprogramar_cliente(conn, cfg, datos.cliente_id)
    return datos.cliente_id


def _motivo_bandeja(conn, datos: SolicitudIn) -> tuple[str | None, list[dict]]:
    """BR-03: precio automático solo si todas las referencias tienen existencias y compatibilidad clara."""
    motivos, detalle = [], []
    v = datos.vehiculo or Vehiculo()
    for it in datos.items:
        p = conn.execute(
            "SELECT p.nombre AS producto, COALESCE(s.disponible, 0) AS unidades FROM productos p"
            " LEFT JOIN disponible_actual s ON s.sku = p.sku WHERE p.sku = ?", (it.sku,)).fetchone()
        if p is None:
            raise HTTPException(422, f"Referencia {it.sku} no existe.")
        motivo = None
        if p["unidades"] < it.cantidad:
            motivo = "sin existencias suficientes"
        elif not (v.marca and v.linea and v.anio):
            motivo = "faltan datos del vehículo"
        else:
            compat = compatibilidades_que_aplican(conn, v.marca, v.linea, v.anio, sku=it.sku)
            if not compat or all(c["requiere_asesor"] for c in compat):
                motivo = "compatibilidad por confirmar"
        if motivo:
            motivos.append(f"{it.sku}: {motivo}")
        detalle.append({"sku": it.sku, "producto": p["producto"], "cantidad": it.cantidad, "motivo": motivo or "disponible"})
    return ("; ".join(motivos) or None), detalle


def _aplicar_precio(conn, cfg, solicitud_id: int, segmento: str) -> tuple[int, str]:
    items = filas(conn.execute("SELECT item_id, sku, cantidad FROM solicitud_items WHERE solicitud_id = ? AND NOT es_venta_cruzada",
                               (solicitud_id,)).fetchall())
    lineas, total, vigencia = cotizar(conn, cfg, segmento, items)
    for it, l in zip(items, lineas):
        conn.execute("UPDATE solicitud_items SET precio_unitario = ? WHERE item_id = ?", (l.precio_unitario, it["item_id"]))
    return total, vigencia


@router.post("/solicitudes", status_code=201)
def crear_solicitud(datos: SolicitudIn, request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg),
                    idempotency_key: str | None = Header(None, max_length=64)):
    ip = ip_cliente(request, cfg)
    if not request.app.state.limitador.permitir(f"sol:{ip}", cfg.limite_solicitudes_10min, 600):
        raise HTTPException(429, "Demasiadas solicitudes. Intente más tarde.")
    if idempotency_key:
        previa = conn.execute("SELECT solicitud_id FROM solicitudes WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if previa:
            return _respuesta_publica(conn, previa["solicitud_id"], cfg)
    return _crear(conn, cfg, datos, idempotency_key)


personal = requiere_rol("asesor", "gerencia")


@router.post("/solicitudes/equipo", status_code=201)
def crear_solicitud_equipo(datos: SolicitudEquipoIn, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(personal),
                           idempotency_key: str | None = Header(None, max_length=64)):
    """Pedidos que llegan por WhatsApp, teléfono o mostrador. El reloj corre desde que se registran (trigger de v3)."""
    if idempotency_key:
        previa = conn.execute("SELECT solicitud_id FROM solicitudes WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
        if previa:
            return _respuesta_publica(conn, previa["solicitud_id"], cfg)
    return _crear(conn, cfg, datos, idempotency_key, u["id"])


def _crear(conn, cfg, datos: SolicitudIn, idempotency_key: str | None, usuario_id: int | None = None) -> dict:
    t = ahora()
    with transaccion(conn, usuario_id=usuario_id):
        if usuario_id and datos.cliente_id:
            cliente_id = _cliente_conocido(conn, cfg, datos, usuario_id)
        else:
            if usuario_id:
                correo_de_otro(conn, datos.correo)
            cliente_id = _cliente(conn, datos)
        c = conn.execute("SELECT segmento, correo FROM clientes WHERE cliente_id = ?", (cliente_id,)).fetchone()
        # El personal cotiza con el tipo registrado del cliente; en la web, con el que la persona declara.
        segmento = c["segmento"] if usuario_id else datos.tipo_cliente
        if datos.autoriza_seguimiento and not c["correo"]:
            raise HTTPException(422, "El seguimiento se envía por correo: escriba el correo del cliente o quite esa autorización.")
        motivo, detalle = _motivo_bandeja(conn, datos)
        campana = datos.campana if datos.campana and conn.execute(
            "SELECT 1 FROM campanas WHERE campana_id = ?", (datos.campana,)).fetchone() else None
        v = datos.vehiculo or Vehiculo()
        cur = conn.execute(
            "INSERT INTO solicitudes (cliente_id, canal, origen, campana_id, estado, motivo_bandeja, mensaje_cliente,"
            " vehiculo_marca, vehiculo_linea, vehiculo_anio, first_message_at, autoriza_datos, autoriza_seguimiento,"
            " idempotency_key, actualizado_en) VALUES (?, ?, ?, ?, 'nueva', ?, ?, ?, ?, ?, ?, true, ?, ?, ?)"
            " RETURNING solicitud_id",
            (cliente_id, datos.canal, datos.origen, campana, motivo, datos.mensaje, v.marca, v.linea, v.anio, t,
             datos.autoriza_seguimiento, idempotency_key, t))
        sid = cur.fetchone()["solicitud_id"]
        asignar_codigo(conn, sid)  # COT-XXXXX para seguir por WhatsApp
        conn.executemany("INSERT INTO solicitud_items (solicitud_id, sku, cantidad) VALUES (?, ?, ?)",
                         [(sid, i.sku, i.cantidad) for i in datos.items])
        if motivo is None:
            total, vigencia = _aplicar_precio(conn, cfg, sid, segmento)
            conn.execute(
                "UPDATE solicitudes SET estado = 'precio_enviado', respuesta_automatica = true, valor_cotizado = ?,"
                " vigencia_hasta = ?, price_sent_at = ?, actualizado_en = ? WHERE solicitud_id = ?",
                (total, vigencia, ahora(), ahora(), sid))
            seguimiento.programar(conn, cfg, sid)
        else:
            conn.execute("UPDATE solicitudes SET estado = 'en_bandeja' WHERE solicitud_id = ?", (sid,))
        if usuario_id:
            auditar(conn, usuario_id, "registrar_solicitud", "solicitudes", sid, None, {"canal": datos.canal})
    # Llamadas externas fuera de la transacción.
    if motivo is None:
        datos_envio = seguimiento.datos_respuesta(conn, sid, cfg=cfg)
        if datos.autoriza_seguimiento:
            datos_envio["enlace_baja"] = seguimiento.enlace_baja(cfg, sid)
        if c["correo"] and not make.enviar(cfg, "respuesta", datos_envio):
            conn.execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ?", (sid,))
    else:
        conocimiento = filas(conn.execute("SELECT pregunta, respuesta FROM conocimiento WHERE activo").fetchall())
        sugerencia = gemini.sugerir(cfg, gemini.construir_entrada(datos.mensaje or "", v.model_dump(), detalle, conocimiento))
        if sugerencia:
            conn.execute("UPDATE solicitudes SET urgencia = ?, borrador_ia = ?, datos_faltantes = ? WHERE solicitud_id = ?",
                         (sugerencia["urgencia"], sugerencia["borrador"], "; ".join(sugerencia["datos_faltantes"]), sid))
        # Aviso a todo el personal activo con correo; el enlace lleva a la bandeja (no incluye datos del cliente).
        destinatarios = [r["correo"] for r in conn.execute(
            "SELECT correo FROM usuarios WHERE activo AND correo IS NOT NULL ORDER BY rol, usuario").fetchall()]
        make.enviar(cfg, "aviso_asesor", {"solicitud_id": sid, "urgencia": sugerencia["urgencia"] if sugerencia else None,
                                          "motivo": motivo, "destinatarios": destinatarios, "enlace": f"{cfg.app_url}/bandeja/"})
    return _respuesta_publica(conn, sid, cfg)


def _respuesta_publica(conn, sid: int, cfg=None) -> dict:
    s = conn.execute("SELECT s.solicitud_id AS id, s.codigo, s.estado, s.valor_cotizado, s.vigencia_hasta, s.envio_pendiente, c.correo"
                     " FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id WHERE s.solicitud_id = ?", (sid,)).fetchone()
    r = {"id": s["id"], "codigo": s["codigo"], "estado": s["estado"]}
    if s["estado"] == "precio_enviado":
        r.update(precio_total=s["valor_cotizado"], vigencia_hasta=s["vigencia_hasta"], items=filas(conn.execute(
            "SELECT i.sku, p.nombre AS producto, i.cantidad, i.precio_unitario FROM solicitud_items i"
            " JOIN productos p ON p.sku = i.sku WHERE i.solicitud_id = ? ORDER BY i.item_id", (sid,)).fetchall()))
        # Solo se promete el correo si salió: si quedó pendiente, el cliente guarda su número.
        r["correo_enviado"] = bool(s["correo"]) and not s["envio_pendiente"]
        r["mensaje"] = ("Le enviamos la cotización a su correo." if r["correo_enviado"] else
                        "Esta es su cotización. El correo todavía no ha salido: guarde el número de solicitud o una captura de esta página.")
        r["whatsapp_url"] = whatsapp_url(cfg, s["codigo"]) if cfg else None
        r["pedido_url"] = seguimiento.enlace_pedido(cfg, sid) if cfg else None
    else:
        r["mensaje"] = "Un asesor revisa su solicitud y le responde pronto."
    return r


class Baja(Estricto):
    token: str = Field(max_length=200)


@router.post("/seguimiento/baja")
def baja(datos: Baja, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    valor = verificar_firma(cfg, datos.token)
    if not valor or not valor.startswith("baja:"):
        raise HTTPException(400, "Enlace inválido o vencido.")
    sid = int(valor.split(":", 1)[1])
    with transaccion(conn):
        conn.execute("UPDATE solicitudes SET baja_seguimiento_en = COALESCE(baja_seguimiento_en, ?), actualizado_en = ?"
                     " WHERE solicitud_id = ?", (ahora(), ahora(), sid))
        conn.execute("UPDATE recordatorios SET cancelado = true WHERE solicitud_id = ? AND enviado_en IS NULL", (sid,))
        auditar(conn, None, "baja_seguimiento", "solicitudes", sid)
    return {"ok": True}


# ---------- Bandeja del asesor ----------

ORDEN_URGENCIA = "CASE urgencia WHEN 'alta' THEN 0 WHEN 'media' THEN 1 WHEN 'baja' THEN 2 ELSE 3 END"
DATOS_PEDIDO = ("entrega", "telefono", "municipio", "direccion", "notas", "creado_en", "reservado_hasta", "reserva_vencida", "confirmado_en")


@router.get("/bandeja")
def bandeja(estado: Literal["pendientes", "abiertas", "cerradas"] = "pendientes", q: str | None = Query(None, max_length=80),
            resultado: Literal["ganada", "perdida"] | None = None, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg),
            u=Depends(personal)):
    """q y resultado solo aplican a las cerradas: se buscan en toda la historia, no en las 100 más recientes."""
    params: list = []
    orden = f"{ORDEN_URGENCIA}, s.first_message_at, s.solicitud_id"
    if estado == "pendientes":
        # Una solicitud cerrada nunca vuelve a la bandeja, aunque su correo siga pendiente.
        por_confirmar = "(pe.solicitud_id IS NOT NULL AND pe.confirmado_en IS NULL)"
        where = f"(s.estado = 'en_bandeja' OR (s.estado = 'precio_enviado' AND (s.envio_pendiente OR {por_confirmar})))"
        # Primero los pedidos que todavía apartan unidades; los vencidos, en su orden: muchos no deben tapar lo urgente.
        orden = f"({por_confirmar} AND {reserva_activa('s', 'pe')}) DESC, {orden}"
    elif estado == "abiertas":
        where = "s.estado = 'precio_enviado'"
        # Un pedido confirmado solo aparece aquí y aparta unidades hasta que se cierre: no puede quedar fuera de las 100 filas.
        # Después, las compras de WhatsApp y los pedidos web que todavía apartan unidades (decisión del dueño, 2026-12-03). Los
        # vencidos van con el resto. Sin pedido o sin conversación la condición es NULL, que en un CASE no se cumple.
        orden = (f"CASE WHEN pe.confirmado_en IS NOT NULL THEN 0 WHEN w.estado = 'compra_confirmada' THEN 1"
                 f" WHEN {reserva_activa('s', 'pe')} THEN 2 ELSE 3 END, {orden}")
    else:
        where, orden = "s.estado IN ('ganada', 'perdida')", "ci.creado_en DESC, ci.cierre_id DESC"
        if resultado:
            where += " AND s.estado = ?"
            params.append(resultado)
        if q and q.strip():
            texto = q.strip().lstrip("#")
            patron = "%" + texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            where += (" AND (c.nombre ILIKE ? OR s.codigo ILIKE ? OR s.solicitud_id::text = ? OR EXISTS (SELECT 1 FROM solicitud_items x"
                      " JOIN productos px ON px.sku = x.sku WHERE x.solicitud_id = s.solicitud_id AND (x.sku ILIKE ? OR px.nombre ILIKE ?)))")
            params += [patron, patron, texto, patron, patron]
    sols = filas(conn.execute(
        "SELECT s.solicitud_id AS id, s.estado, s.canal, s.urgencia, s.borrador_ia, s.datos_faltantes, s.motivo_bandeja, s.mensaje_cliente,"
        " s.vehiculo_marca, s.vehiculo_linea, s.vehiculo_anio, s.valor_cotizado, s.vigencia_hasta, s.first_message_at,"
        " s.price_sent_at, s.envio_pendiente, s.codigo, COALESCE(w.estado, 'sin_whatsapp') AS estado_conversacion,"
        " v.nombre AS vendedor, c.nombre AS cliente, c.segmento, c.condicion_pago, c.dias_credito,"
        " w.vendedor_id, (s.estado NOT IN ('ganada', 'perdida') AND EXISTS (SELECT 1 FROM mensajes_whatsapp m"
        " WHERE m.solicitud_id = s.solicitud_id)) AS tiene_conversacion,"
        # El contacto solo hace falta mientras la solicitud está abierta (SR-18).
        " CASE WHEN s.estado NOT IN ('ganada', 'perdida') THEN c.correo END AS correo,"
        # El borrador es de la IA solo si nadie del equipo lo ha guardado.
        " EXISTS (SELECT 1 FROM auditoria a WHERE a.accion = 'editar_borrador' AND a.tabla = 'solicitudes'"
        " AND a.registro_id = s.solicitud_id::text) AS borrador_editado,"
        " ci.motivo AS motivo_perdida, ci.valor_cop AS valor_venta, ci.creado_en AS cerrada_en, cu.usuario AS cerrada_por,"
        " pe.solicitud_id AS pedido, pe.entrega, pe.telefono, pe.municipio, pe.direccion, pe.notas, pe.creado_en, pe.reservado_hasta,"
        " pe.confirmado_en IS NULL AND pe.reservado_hasta <= now() AS reserva_vencida, pe.confirmado_en"
        " FROM solicitudes s LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id"
        " LEFT JOIN vendedores v ON v.vendedor_id = w.vendedor_id LEFT JOIN cierres ci ON ci.solicitud_id = s.solicitud_id"
        " LEFT JOIN usuarios cu ON cu.usuario_id = ci.usuario_id"
        # Una solicitud cerrada no trae su pedido: los datos de entrega solo se ven mientras está abierta (SR-18).
        " LEFT JOIN pedidos pe ON pe.solicitud_id = s.solicitud_id AND s.estado NOT IN ('ganada', 'perdida')"
        f" JOIN clientes c ON c.cliente_id = s.cliente_id WHERE {where} ORDER BY {orden} LIMIT 100", params).fetchall())
    items: dict[int, list] = {s["id"]: [] for s in sols}
    for i in filas(conn.execute(
            f"SELECT fila.solicitud_id, fila.sku, {nombre_aceptado('np', 'fila', 'p')} AS producto,"
            # El de hoy solo si es otro (BR-21). Los nombres no son datos personales: también salen en las cerradas.
            f" NULLIF(p.nombre, {nombre_aceptado('np', 'fila', 'p')}) AS producto_hoy, fila.cantidad, fila.precio_unitario, COALESCE(sa.saldo, 0) AS existencias,"
            " ap.total AS reservado_otros, ap.confirmado AS reservado_otros_confirmado"
            " FROM solicitud_items fila JOIN productos p ON p.sku = fila.sku LEFT JOIN saldo_actual sa ON sa.sku = fila.sku"
            " LEFT JOIN pedidos np ON np.solicitud_id = fila.solicitud_id"
            f" CROSS JOIN LATERAL ({sql_apartado_por_otros('fila.sku', 'fila.solicitud_id')}) ap"
            " WHERE fila.solicitud_id = ANY(?::bigint[]) ORDER BY fila.item_id", (list(items),)).fetchall()):
        items[i.pop("solicitud_id")].append(i)
    # El historial de cerradas no muestra fotos: no se firman URL que nadie usa.
    fotos = fotos_de(conn, cfg, "solicitudes", [] if estado == "cerradas" else [str(sid) for sid in items])
    for s in sols:
        s["items"] = items[s["id"]]
        s["fotos"] = fotos.get(str(s["id"]), [])
        datos = {k: s.pop(k) for k in DATOS_PEDIDO}
        # El teléfono lo escribió quien tenía el enlace: hoy nadie lo comprueba (TH-20).
        s["pedido"] = {**datos, "reserva_vencida": bool(datos["reserva_vencida"]), "telefono_verificado": False} if s["pedido"] else None
    return sols


def _solicitud(conn, sid: int):
    s = conn.execute("SELECT s.*, s.solicitud_id AS id, c.segmento FROM solicitudes s"
                     " JOIN clientes c ON c.cliente_id = s.cliente_id WHERE s.solicitud_id = ?", (sid,)).fetchone()
    if s is None:
        raise HTTPException(404, "Solicitud no encontrada.")
    return s


class Borrador(Estricto):
    borrador: str = Field(min_length=1, max_length=2000)


@router.patch("/solicitudes/{sid}/borrador")
def editar_borrador(sid: int, datos: Borrador, conn=Depends(obtener_conn), u=Depends(personal)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        s = _solicitud(conn, sid)
        if s["estado"] != "en_bandeja":
            raise HTTPException(409, "Solo se edita el borrador de solicitudes en bandeja.")
        conn.execute("UPDATE solicitudes SET borrador_ia = ?, actualizado_en = ?, actualizado_por = ? WHERE solicitud_id = ?",
                     (datos.borrador, ahora(), u["id"], sid))
        auditar(conn, u["id"], "editar_borrador", "solicitudes", sid, {"borrador": s["borrador_ia"]}, {"borrador": datos.borrador})
    return {"ok": True}


@router.get("/solicitudes/{sid}/precio")
def ver_precio(sid: int, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(personal)):
    """El precio que saldría si se confirma ahora. No guarda nada."""
    s = _solicitud(conn, sid)
    if s["estado"] != "en_bandeja":
        raise HTTPException(409, "La solicitud no está en la bandeja.")
    items = filas(conn.execute("SELECT i.sku, i.cantidad, p.nombre AS producto FROM solicitud_items i JOIN productos p ON p.sku = i.sku"
                               " WHERE i.solicitud_id = ? AND NOT i.es_venta_cruzada ORDER BY i.item_id", (sid,)).fetchall())
    lineas, total, vigencia = cotizar(conn, cfg, s["segmento"], items)
    return {"precio_total": total, "vigencia_hasta": vigencia, "correo_configurado": bool(cfg.make_webhook_url),
            "items": [{"sku": l.sku, "producto": i["producto"], "cantidad": l.cantidad, "precio_lista": l.precio_lista,
                       "precio_unitario": l.precio_unitario, "descuento_pct": l.descuento_pct, "subtotal": l.subtotal,
                       "limitado_por_margen": l.limitado_por_margen} for i, l in zip(items, lineas)]}


class Confirmar(Estricto):
    borrador: str | None = Field(None, min_length=1, max_length=2000)
    total_esperado: int | None = Field(None, ge=0)  # el que vio el asesor: si cambió, no se envía otro sin avisar


@router.post("/solicitudes/{sid}/confirmar")
def confirmar(sid: int, request: Request, datos: Confirmar | None = None, conn=Depends(obtener_conn),
              cfg=Depends(obtener_cfg), u=Depends(personal)):
    # El estado se lee con el mismo bloqueo del cierre: ni dos confirmaciones ni confirmar lo que otra persona acaba de cerrar.
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        s = _solicitud(conn, sid)
        if s["estado"] != "en_bandeja":
            raise HTTPException(409, "La solicitud no está en la bandeja.")
        borrador = (datos.borrador if datos and datos.borrador else s["borrador_ia"] or "").strip()
        if not borrador:
            raise HTTPException(422, "Escriba la respuesta para el cliente antes de confirmar.")
        total, vigencia = _aplicar_precio(conn, cfg, sid, s["segmento"])
        if datos and datos.total_esperado is not None and datos.total_esperado != total:
            raise HTTPException(409, "El precio cambió mientras lo revisaba. Vuelva a revisarlo antes de enviarlo.")
        t = ahora()
        conn.execute(
            "UPDATE solicitudes SET estado = 'precio_enviado', borrador_ia = ?, valor_cotizado = ?, vigencia_hasta = ?,"
            " price_sent_at = ?, actualizado_en = ?, actualizado_por = ? WHERE solicitud_id = ?",
            (borrador, total, vigencia, t, t, u["id"], sid))
        seguimiento.programar(conn, cfg, sid)
        auditar(conn, u["id"], "confirmar_precio", "solicitudes", sid, None, {"valor_cotizado": total})
    envio = seguimiento.datos_respuesta(conn, sid, borrador, cfg=cfg)
    if s["autoriza_seguimiento"]:
        envio["enlace_baja"] = seguimiento.enlace_baja(cfg, sid)
    # Sin correo no hay nada que reintentar: el asesor le da el precio por el canal en que escribió.
    enviado = bool(envio["correo"]) and make.enviar(cfg, "respuesta", envio)
    if envio["correo"] and not enviado:
        conn.execute("UPDATE solicitudes SET envio_pendiente = true WHERE solicitud_id = ?", (sid,))
    return {"precio_total": total, "vigencia_hasta": vigencia, "correo_enviado": bool(enviado)}


@router.post("/solicitudes/{sid}/correo-manual")
def correo_manual(sid: int, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(personal)):
    """El asesor ya le escribió al cliente: el sistema no debe volver a enviarle la misma cotización."""
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        s = _solicitud(conn, sid)
        if s["estado"] != "precio_enviado" or not s["envio_pendiente"]:
            raise HTTPException(409, "Esta solicitud no tiene un correo pendiente.")
        conn.execute("UPDATE solicitudes SET envio_pendiente = false, actualizado_en = ?, actualizado_por = ? WHERE solicitud_id = ?",
                     (ahora(), u["id"], sid))
        seguimiento.reprogramar(conn, cfg, sid)
        auditar(conn, u["id"], "correo_manual", "solicitudes", sid)
    return {"ok": True}


class Cierre(Estricto):
    resultado: Literal["ganada", "perdida"]
    motivo: Literal[MOTIVOS] | None = None  # type: ignore[valid-type]
    items_adicionales: list[Item] = Field(default_factory=list, max_length=5)
    # BR-19: las unidades por sku que decía el aviso que el asesor aceptó. Un sku que la venta no usa no autoriza nada.
    usar_apartadas_sin_confirmar: dict[Annotated[str, Field(pattern=SKU)], Annotated[int, Field(strict=True, ge=1, le=10_000)]] = Field(
        default_factory=dict, max_length=50)


@router.post("/solicitudes/{sid}/cierre", status_code=201)
def cerrar(sid: int, datos: Cierre, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(personal)):
    if datos.resultado == "perdida" and not datos.motivo:
        raise HTTPException(422, "Indique el motivo de la pérdida.")
    if datos.resultado == "ganada" and datos.motivo:
        raise HTTPException(422, "Una venta ganada no lleva motivo de pérdida.")
    reorden = []
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        conn.execute("SELECT 1 FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (sid,))  # el agente cambia los productos con esta fila
        s = _solicitud(conn, sid)
        if s["estado"] in ("ganada", "perdida"):
            raise HTTPException(409, "La solicitud ya está cerrada.")
        if datos.resultado == "ganada" and s["estado"] != "precio_enviado":
            raise HTTPException(409, "Solo se gana una solicitud con precio enviado.")
        t = ahora()
        valor, apartadas = None, {}
        if datos.resultado == "ganada":
            # Solo lee. Va antes de los 409 de total y de unidades: una referencia que no existe se responde con 422 (precio.ReferenciaInexistente).
            lineas = cotizar(conn, cfg, s["segmento"], [i.model_dump() for i in datos.items_adicionales])[0] if datos.items_adicionales else []
            exigir_total_aceptado(conn, sid)  # el de la cotización guardada: lo que se agregue abajo sí puede subir la venta
            propio = confirmado_propio(conn, sid)  # antes de agregar productos: lo agregado no está apartado para este cliente
            if lineas:
                # Si la referencia ya está en la cotización, se suma a su línea y conserva el precio cotizado
                # (v3: UNIQUE (solicitud_id, sku)); si no, entra como venta cruzada con el precio de hoy.
                conn.executemany(
                    "INSERT INTO solicitud_items (solicitud_id, sku, cantidad, precio_unitario, es_venta_cruzada) VALUES (?, ?, ?, ?, true)"
                    " ON CONFLICT (solicitud_id, sku) DO UPDATE SET cantidad = solicitud_items.cantidad + EXCLUDED.cantidad",
                    [(sid, l.sku, l.cantidad, l.precio_unitario) for l in lineas])
            items = filas(conn.execute("SELECT sku, SUM(cantidad) AS cantidad, SUM(cantidad * precio_unitario)::BIGINT AS valor"
                                       " FROM solicitud_items WHERE solicitud_id = ? GROUP BY sku", (sid,)).fetchall())
            apartadas = exigir_unidades_de_venta(conn, sid, items, propio, datos.usar_apartadas_sin_confirmar)
            valor = sum(it["valor"] for it in items)
            if valor > TOTAL_MAXIMO:
                raise TotalFueraDeRango("El valor de la venta supera el máximo permitido. Divida el pedido.")
        cur = conn.execute("INSERT INTO cierres (solicitud_id, resultado, motivo, valor_cop, usuario_id, creado_en)"
                           " VALUES (?, ?, ?, ?, ?, ?) RETURNING cierre_id", (sid, datos.resultado, datos.motivo, valor, u["id"], t))
        cierre_id = cur.fetchone()["cierre_id"]
        if datos.resultado == "ganada":
            for it in items:
                conn.execute("INSERT INTO movimientos_stock (sku, tipo, cantidad, cierre_id, usuario_id, creado_en)"
                             " VALUES (?, 'salida_venta', ?, ?, ?, ?)", (it["sku"], -it["cantidad"], cierre_id, u["id"], t))
                r = conn.execute("SELECT s.saldo AS unidades, e.stock_minimo FROM saldo_actual s JOIN existencias e ON e.sku = s.sku"
                                 " WHERE s.sku = ?", (it["sku"],)).fetchone()
                if r["unidades"] <= r["stock_minimo"]:
                    reorden.append({"sku": it["sku"], "existencias": r["unidades"], "stock_minimo": r["stock_minimo"]})
            conn.execute("UPDATE recordatorios SET recuperada = true WHERE solicitud_id = ? AND enviado_en IS NOT NULL", (sid,))
        conn.execute("UPDATE recordatorios SET cancelado = true WHERE solicitud_id = ? AND enviado_en IS NULL", (sid,))
        conn.execute("UPDATE solicitudes SET estado = ?, actualizado_en = ?, actualizado_por = ? WHERE solicitud_id = ?",
                     (datos.resultado, t, u["id"], sid))
        auditar(conn, u["id"], f"cierre_{datos.resultado}", "solicitudes", sid, {"estado": s["estado"]},
                {"estado": datos.resultado, "motivo": datos.motivo, "valor_cop": valor, **apartadas})
    campanas.revisar_alertas(conn, cfg)
    return {"resultado": datos.resultado, "valor_cop": valor, "reorden": reorden}
