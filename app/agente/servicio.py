"""Lógica del agente de WhatsApp (automatizacion_ia_make.md §4–§5).

La IA de Make solo conversa: todo dato (existencias, precios, totales, promociones) sale de aquí, y los precios se
calculan con el mismo motor de la web (app/reglas/precio.py). Cada monto que se entrega al agente se anota como
"oficial" en la cotización; la salida (§5.3) rechaza cualquier otro.
"""
import json
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi.encoders import jsonable_encoder

from app.agente import codigos, correo_vendedor, horario, montos, preguntas
from app.api.catalogo import compatibilidades_que_aplican
from app.db.conexion import ahora, auditar, filas, transaccion
from app.reglas.pedidos import disponible_para, faltantes, tiene_pedido
from app.reglas.precio import Linea, cotizar

MAX_ITEMS = 10
MAX_MENSAJE = 1000
MAX_MENSAJES_DIA = 40
TEXTO_SIN_CODIGO = ("¡Hola! Para atenderte por aquí, primero arma tu cotización en {catalogo} y toca «Seguir por WhatsApp». "
                    "Así te damos precios y existencias reales.")
TEXTO_VENCIDA = "Tu cotización venció; este es el total actualizado.\n\n"
TEXTO_EN_REVISION = "Un asesor está revisando tu cotización {codigo} y te responde pronto."


class Rechazo(Exception):
    """Error de negocio que se le explica al agente (no es una falla del sistema)."""


# ---------- Utilidades ----------

def _json(texto: str | None, defecto):
    try:
        return json.loads(texto) if texto else defecto
    except ValueError:
        return defecto


_CAMPOS_CONVERSACION = {"wa_id", "estado", "vendedor_id", "compra_solicitada_en", "vendedor_avisado_en", "resumen_ia",
                        "objeciones_ia", "cambios_chat", "montos_oficiales", "pct_oficiales"}


def _conversacion(conn, sid: int, **campos) -> None:
    """Guarda el estado de la conversación (tabla conversaciones_whatsapp, fuera de la auditoría de solicitudes)."""
    assert campos and set(campos) <= _CAMPOS_CONVERSACION  # nombres fijos del código, nunca del usuario
    columnas = ", ".join(campos)
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in campos)
    conn.execute(f"INSERT INTO conversaciones_whatsapp (solicitud_id, {columnas}) VALUES (?, {', '.join('?' for _ in campos)})"
                 f" ON CONFLICT (solicitud_id) DO UPDATE SET {sets}, actualizado_en = now()", (sid, *campos.values()))


def _anotar_oficiales(conn, sid: int, dinero: list, pct: list | None) -> None:
    """El dinero se acumula. Los porcentajes se reemplazan (un tramo perdido deja de ser oficial); con None no se tocan."""
    s = conn.execute("SELECT montos_oficiales FROM conversaciones_whatsapp WHERE solicitud_id = ?", (sid,)).fetchone()
    d = set(_json(s["montos_oficiales"] if s else None, [])) | {int(round(x)) for x in dinero if x is not None}
    campos = {"montos_oficiales": json.dumps(sorted(d))}
    if pct is not None:
        campos["pct_oficiales"] = json.dumps(sorted({round(float(x), 2) for x in pct}))
    _conversacion(conn, sid, **campos)


def whatsapp_url(cfg, codigo: str | None) -> str | None:
    if not (cfg.whatsapp_numero and codigo):
        return None
    return f"https://wa.me/{cfg.whatsapp_numero}?text={quote(f'Hola, quiero continuar con mi cotización {codigo}')}"


def asignar_codigo(conn, sid: int) -> str:
    for _ in range(10):
        codigo = codigos.nuevo()
        if not conn.execute("SELECT 1 FROM solicitudes WHERE codigo = ?", (codigo,)).fetchone():
            conn.execute("UPDATE solicitudes SET codigo = ? WHERE solicitud_id = ?", (codigo, sid))
            return codigo
    raise RuntimeError("No se pudo generar un código de cotización único")


def _exigir_abierta(s) -> None:
    """Va antes que _exigir_sin_pedido_web: un pedido ya cancelado o entregado no se anuncia como recién recibido."""
    if s["estado"] != "precio_enviado":
        raise Rechazo("La cotización no está disponible para compra; un asesor la revisa.")


def _exigir_sin_pedido_web(conn, s) -> None:
    """Una cotización se compra por un solo canal (RP-07). Se llama con la fila de la solicitud ya bloqueada."""
    if tiene_pedido(conn, s["id"]):
        raise Rechazo("Ya recibimos tu pedido por la web; un asesor te contacta para confirmarlo.")


def _anular_si_faltan_unidades(conn, s) -> str | None:
    """BR-18: si algo no alcanza, la conversación vuelve a 'abierta' y se devuelve el texto para el cliente.

    No lanza el Rechazo: quien llama lo lanza después de cerrar su transacción, para que el cambio de estado quede guardado."""
    faltan = faltantes(conn, s["id"])
    if not faltan:
        return None
    _conversacion(conn, s["id"], estado="abierta")
    quedan = {0: "no queda ninguna", 1: "queda 1"}
    detalle = "; ".join(f"de {f['producto']} {quedan.get(f['quedan'], 'quedan ' + str(f['quedan']))}" for f in faltan)
    pregunta = "¿Quieres cambiar la cantidad?" if all(f["quedan"] for f in faltan) else "¿Buscamos otra opción?"
    return f"Ya no tenemos unidades suficientes: {detalle}. {pregunta}"


def _vehiculo(s) -> str:
    return " ".join(str(x) for x in (s["vehiculo_marca"], s["vehiculo_linea"], s["vehiculo_anio"]) if x) or "no indicado"


def _primer_nombre(nombre: str) -> str:
    return (nombre or "").strip().split(" ")[0] or "cliente"


# ---------- Cotización vista por el agente ----------

def _solicitud(conn, codigo: str, bloquear: bool = False):
    if not codigos.FORMATO.match(codigo or ""):
        raise Rechazo("Código de cotización inválido.")
    if bloquear:
        # Primero el bloqueo y después la lectura, en sentencias separadas: así, quien esperó el bloqueo lee el estado
        # de la conversación ya confirmado por el otro (con FOR UPDATE en la misma consulta leería la foto de antes).
        conn.execute("SELECT 1 FROM solicitudes WHERE codigo = ? FOR UPDATE", (codigo,))
    s = conn.execute(
        "SELECT s.*, s.solicitud_id AS id, w.wa_id, COALESCE(w.estado, 'sin_whatsapp') AS estado_conversacion, w.vendedor_id, w.compra_solicitada_en, w.vendedor_avisado_en, w.resumen_ia, w.objeciones_ia, w.cambios_chat, w.montos_oficiales, w.pct_oficiales,"
        " c.nombre AS cliente_nombre, c.correo AS cliente_correo, c.segmento, v.nombre AS vendedor_nombre,"
        " v.correo AS vendedor_correo FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id"
        " LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id"
        " LEFT JOIN vendedores v ON v.vendedor_id = w.vendedor_id WHERE s.codigo = ?",
        (codigo,)).fetchone()
    if s is None or not s["wa_id"]:
        raise Rechazo("La cotización no existe o no está vinculada a este chat.")
    return s


def _vencida(s) -> bool:
    return not s["vigencia_hasta"] or s["vigencia_hasta"] <= ahora()


def _regla(l: Linea) -> str | None:
    """Texto del descuento de una línea; None es precio de lista. Lo lee el cliente: no debe saber que existe un precio mínimo."""
    if not l.descuento_pct:
        return None
    return "Descuento ajustado" if l.limitado_por_margen else f"Descuento {l.descuento_pct:g} %"


def _regla_guardada(item) -> str | None:
    """Texto cuando el cálculo de hoy ya no explica el precio guardado: no se sabe qué descuento tuvo ni si era el de lista."""
    if item["regla"] == "Precio mínimo":  # texto de versiones anteriores
        return "Descuento ajustado"
    return item["regla"] or (None if item["precio_unitario"] is None else "Precio cotizado")


def _recalcular(conn, cfg, s) -> None:
    """Precios con el motor de la web, regla aplicada, total y vigencia renovada."""
    items = filas(conn.execute("SELECT item_id, sku, cantidad FROM solicitud_items WHERE solicitud_id = ? ORDER BY item_id",
                               (s["id"],)).fetchall())
    lineas, total, vigencia = cotizar(conn, cfg, s["segmento"], items)
    for it, l in zip(items, lineas):
        conn.execute("UPDATE solicitud_items SET precio_unitario = ?, regla = ? WHERE item_id = ?",
                     (l.precio_unitario, _regla(l), it["item_id"]))
    conn.execute("UPDATE solicitudes SET valor_cotizado = ?, vigencia_hasta = ?, actualizado_en = ? WHERE solicitud_id = ?",
                 (total, vigencia, ahora(), s["id"]))


def _promociones(conn, s, items, aplicadas: dict[str, Linea]) -> list[dict]:
    """Ofertas vigentes que dieron el precio guardado de alguna referencia. `aplicadas`: líneas cuyo descuento es real, por SKU."""
    reglas = conn.execute(
        "SELECT sku, porcentaje, ((vigente_hasta AT TIME ZONE 'UTC') - interval '1 day')::date AS vigente_hasta"
        " FROM reglas_precio WHERE activo AND tipo = 'oferta' AND (segmento IS NULL OR segmento = ?)"
        " AND vigente_desde <= now() AND (vigente_hasta IS NULL OR vigente_hasta > now())", (s["segmento"],)).fetchall()
    # El motor toma solo el mayor entre las ofertas de la referencia y su tramo: una menor no se aplicó.
    mayor = {sku: max([l.volumen_pct] + [r["porcentaje"] for r in reglas if r["sku"] in (None, sku)]) for sku, l in aplicadas.items()}
    promos = []
    for r in reglas:
        ejemplo = next((i for i in items if r["sku"] in (None, i["sku"]) and i["sku"] in mayor
                        and r["porcentaje"] >= mayor[i["sku"]]), None)
        if ejemplo is None:
            continue
        promos.append({
            "nombre": f"Oferta {r['porcentaje']:g} %" + (f" en {r['sku']}" if r["sku"] else ""),
            "pct": float(r["porcentaje"]),
            "vigente_hasta": r["vigente_hasta"],
            "sugerencia": f"Ya está aplicada: {ejemplo['producto']} queda en {correo_vendedor.pesos(ejemplo['precio_unitario'])}.",
            "montos": [ejemplo["precio_unitario"]],
        })
    return promos


def _montos(total, items: list[dict]) -> list:
    """Dinero que la cotización muestra hoy."""
    return [total] + [i[k] for i in items for k in ("precio_unitario", "subtotal", "precio_lista")]


def ver_cotizacion(conn, cfg, codigo: str) -> dict:
    s = _solicitud(conn, codigo)
    items = filas(conn.execute(
        "SELECT i.sku, p.nombre AS producto, p.categoria, i.cantidad, p.precio_cop AS precio_lista,"
        " i.precio_unitario, i.regla, (i.cantidad * i.precio_unitario)::BIGINT AS subtotal, i.origen FROM solicitud_items i JOIN productos p ON p.sku = i.sku"
        " WHERE i.solicitud_id = ? ORDER BY i.item_id", (s["id"],)).fetchall())
    for i in items:  # lo que este cliente puede comprar: las unidades que aparta su propio pedido cuentan como suyas
        i["existencias"] = disponible_para(conn, i["sku"], s["id"])
    lineas, _, _ = cotizar(conn, cfg, s["segmento"], items)
    aplicadas = {}  # un descuento es real si explica el precio guardado y no lo recortó el piso
    for i, l in zip(items, lineas):
        coincide = l.precio_unitario == i["precio_unitario"]
        i["regla"] = _regla(l) if coincide else _regla_guardada(i)  # la web y la bandeja guardan el precio sin este texto
        if coincide and not l.limitado_por_margen:
            aplicadas[l.sku] = l
    promos = _promociones(conn, s, items, aplicadas)
    pct = [l.descuento_pct for l in aplicadas.values()] + [p["pct"] for p in promos]
    _anotar_oficiales(conn, s["id"], _montos(s["valor_cotizado"], items), pct)  # los de las promociones son precios unitarios
    return {
        "codigo": codigo, "estado": s["estado"], "estado_conversacion": s["estado_conversacion"],
        "segmento": s["segmento"], "vehiculo": _vehiculo(s), "items": items, "total": s["valor_cotizado"],
        "vigencia_hasta": s["vigencia_hasta"], "promociones": promos,
        "vendedor": s["vendedor_nombre"],
        "notas": ["Para baterías (EL-401) el vendedor confirma polaridad y borne."] if any(i["sku"] == "EL-401" for i in items) else [],
    }


def alternativas(conn, cfg, codigo: str, categoria: str | None, texto: str | None, limite: int = 5) -> dict:
    s = _solicitud(conn, codigo)
    if not (s["vehiculo_marca"] and s["vehiculo_linea"] and s["vehiculo_anio"]):
        return {"alternativas": [], "motivo": "Falta el vehículo completo (marca, línea y año) para confirmar compatibilidad."}
    en_carrito = {r["sku"] for r in conn.execute("SELECT sku FROM solicitud_items WHERE solicitud_id = ?", (s["id"],)).fetchall()}
    compat = compatibilidades_que_aplican(conn, s["vehiculo_marca"], s["vehiculo_linea"], s["vehiculo_anio"])
    claros = {c["sku"] for c in compat if not c["requiere_asesor"]}
    candidatos = filas(conn.execute(
        "SELECT p.sku, p.nombre AS producto, p.categoria, COALESCE(sa.disponible, 0)::BIGINT AS existencias FROM productos p"
        " LEFT JOIN disponible_actual sa ON sa.sku = p.sku ORDER BY p.precio_cop").fetchall())
    q = (texto or "").strip().lower()
    elegidos = [c for c in candidatos if c["sku"] in claros and c["sku"] not in en_carrito and c["existencias"] > 0
                and (not categoria or c["categoria"].lower() == categoria.strip().lower())
                and (not q or q in f"{c['producto']} {c['sku']} {c['categoria']}".lower())][:limite]
    if elegidos:
        for c in elegidos:  # cada una por separado: juntas sumarían un tramo de volumen que nadie pidió
            (linea,), _, _ = cotizar(conn, cfg, s["segmento"], [{"sku": c["sku"], "cantidad": 1}])
            c["precio"] = linea.precio_unitario
        _anotar_oficiales(conn, s["id"], [c["precio"] for c in elegidos], None)
    return {"alternativas": elegidos}


def modificar_carrito(conn, cfg, codigo: str, acciones: list[dict]) -> dict:
    rechazos, cambios = [], []
    with transaccion(conn):
        s = _solicitud(conn, codigo, bloquear=True)
        if s["estado"] != "precio_enviado" or s["estado_conversacion"] == "compra_confirmada":
            raise Rechazo("Esta cotización ya no se puede modificar por aquí; el vendedor asignado la gestiona.")
        _exigir_sin_pedido_web(conn, s)
        actuales = {r["sku"]: r for r in conn.execute(
            "SELECT item_id, sku, cantidad FROM solicitud_items WHERE solicitud_id = ?", (s["id"],)).fetchall()}
        cantidades = {k: v["cantidad"] for k, v in actuales.items()}
        for a in acciones:
            tipo, sku, cant = a.get("tipo"), str(a.get("sku") or "").upper(), a.get("cantidad")
            producto = conn.execute("SELECT nombre AS producto FROM productos WHERE sku = ?", (sku,)).fetchone()
            if producto is None:
                rechazos.append(f"{sku or '(sin referencia)'}: no existe en el catálogo.")
                continue
            if tipo == "quitar":
                if sku not in cantidades:
                    rechazos.append(f"{sku}: no está en la cotización.")
                elif len(cantidades) == 1:
                    rechazos.append(f"{sku}: la cotización debe tener al menos un producto.")
                else:
                    cantidades.pop(sku)
                    cambios.append(f"Quitó {sku}")
                continue
            if not isinstance(cant, int) or not 1 <= cant <= 50:
                rechazos.append(f"{sku}: la cantidad debe estar entre 1 y 50.")
                continue
            nueva = cant if tipo == "cambiar_cantidad" else cantidades.get(sku, 0) + cant
            if tipo == "cambiar_cantidad" and sku not in cantidades:
                rechazos.append(f"{sku}: no está en la cotización; pide agregarlo.")
                continue
            if tipo == "agregar" and sku not in cantidades:
                if len(cantidades) >= MAX_ITEMS:
                    rechazos.append(f"{sku}: la cotización ya tiene {MAX_ITEMS} productos.")
                    continue
                compat = (compatibilidades_que_aplican(conn, s["vehiculo_marca"], s["vehiculo_linea"], s["vehiculo_anio"], sku=sku)
                          if s["vehiculo_marca"] and s["vehiculo_linea"] and s["vehiculo_anio"] else [])
                if not compat or all(c["requiere_asesor"] for c in compat):
                    rechazos.append(f"{sku}: no confirmamos compatibilidad con {_vehiculo(s)}; el vendedor puede revisarlo.")
                    continue
            if tipo not in ("agregar", "cambiar_cantidad") or nueva > 50:
                rechazos.append(f"{sku}: acción no válida (máximo 50 unidades por producto).")
                continue
            libres = disponible_para(conn, sku, s["id"])
            if libres < nueva:
                rechazos.append(f"{sku}: solo hay {libres} unidades.")
                continue
            cambios.append(f"{'Agregó' if sku not in cantidades else 'Cambió a'} {nueva} × {sku} ({producto['producto']})")
            cantidades[sku] = nueva
        if cambios:
            conn.execute("DELETE FROM solicitud_items WHERE solicitud_id = ? AND NOT (sku = ANY(?))", (s["id"], list(cantidades)))
            for sku, cant in cantidades.items():
                if sku in actuales:
                    conn.execute("UPDATE solicitud_items SET cantidad = ? WHERE item_id = ?", (cant, actuales[sku]["item_id"]))
                else:
                    conn.execute("INSERT INTO solicitud_items (solicitud_id, sku, cantidad, origen) VALUES (?, ?, ?, 'agente')",
                                 (s["id"], sku, cant))
            _recalcular(conn, cfg, s)
            historial = _json(s["cambios_chat"], []) + cambios
            # Cambiar el carrito invalida una confirmación pendiente: hay que volver a preparar la compra.
            _conversacion(conn, s["id"], cambios_chat=json.dumps(historial, ensure_ascii=False), estado="abierta")
    vista = ver_cotizacion(conn, cfg, codigo)
    return {"ok": bool(cambios), "cambios": cambios, "rechazos": rechazos, "cotizacion": vista}


def preparar_compra(conn, cfg, codigo: str) -> dict:
    with transaccion(conn):
        s = _solicitud(conn, codigo, bloquear=True)
        _exigir_abierta(s)
        if s["estado_conversacion"] == "compra_confirmada":
            raise Rechazo(f"La compra ya está confirmada; te contactará {s['vendedor_nombre']}.")
        _exigir_sin_pedido_web(conn, s)
        faltan = _anular_si_faltan_unidades(conn, s)
        if not faltan:
            if _vencida(s):  # si sigue vigente, conserva precios, total y vigencia
                _recalcular(conn, cfg, s)
            _conversacion(conn, s["id"], estado="confirmando")
    if faltan:
        raise Rechazo(faltan)
    vista = ver_cotizacion(conn, cfg, codigo)
    return {"resumen": {k: vista[k] for k in ("items", "total", "vigencia_hasta", "vehiculo")},
            "pregunta": "¿Confirmas la compra?"}


def confirmar_compra(conn, cfg, codigo: str, resumen: str | None, objeciones: str | None,
                     festivos: horario.Festivos | None = None) -> dict:
    """Solo desde 'confirmando', con unidades y una sola vez. Asigna el vendedor que lleva más tiempo sin recibir una compra.
    salida() pasa los festivos que ya leyó; sin ellos, se leen aquí."""
    t = ahora()
    if festivos is None:
        festivos = horario.festivos_de(conn)
    with transaccion(conn):
        s = _solicitud(conn, codigo, bloquear=True)
        _exigir_abierta(s)  # pudo cerrarse entre el resumen y el «sí»
        _exigir_sin_pedido_web(conn, s)
        if s["estado_conversacion"] != "confirmando":
            return {"ok": False, "error": "Primero usa preparar_compra, muestra el resumen y pregunta si confirma."}
        if _vencida(s):  # venció entre el resumen y el «sí»: no se vende al precio viejo
            return {"ok": False, "error": "La cotización venció. Usa preparar_compra otra vez, muestra el total nuevo y pregunta si confirma."}
        faltan = _anular_si_faltan_unidades(conn, s)
        if not faltan:
            v = conn.execute("SELECT vendedor_id AS id, nombre FROM vendedores WHERE activo"
                             " ORDER BY ultima_asignacion NULLS FIRST, vendedor_id"
                             " LIMIT 1 FOR UPDATE SKIP LOCKED").fetchone()
            if v is None:
                return {"ok": False, "error": "No hay vendedores disponibles. Dile al cliente que un asesor lo contactará."}
            conn.execute("UPDATE vendedores SET ultima_asignacion = ? WHERE vendedor_id = ?", (t, v["id"]))
            _conversacion(conn, s["id"], vendedor_id=v["id"], compra_solicitada_en=t, estado="compra_confirmada",
                          resumen_ia=(resumen or "")[:2000] or None, objeciones_ia=(objeciones or "")[:2000] or None)
            auditar(conn, None, "compra_whatsapp", "solicitudes", s["id"], None, {"vendedor": v["nombre"], "codigo": codigo})
            # Dentro de la transacción: si no hay día hábil que prometer, la compra no queda confirmada a medias.
            momento = datetime.now(timezone.utc)
            return {"ok": True, "vendedor": {"nombre": v["nombre"]},
                    "llamar_antes_de": horario.llamar_antes_de(momento, festivos).isoformat(),
                    "plazo": horario.texto_plazo(momento, festivos)}
    raise Rechazo(faltan)  # fuera de la transacción: la conversación ya volvió a «abierta»


# ---------- Entrada y salida de mensajes (§5.1, §5.3) ----------

def _respuesta_fija(texto: str) -> dict:
    return {"modo": "respuesta_fija", "texto_fijo": texto}


def _fija_con_consulta(conn, s, texto: str, catalogo: str, estado: str) -> dict:
    """Cotización en revisión o cerrada: responde también el producto, la garantía o el horario que pregunte."""
    extra = preguntas.responder(conn, texto, catalogo, (s["vehiculo_marca"], s["vehiculo_linea"], s["vehiculo_anio"]))
    if not extra and {"garantia", "horario"} & set(preguntas._palabras(texto)):
        extra = preguntas.tema(conn, texto, catalogo)
    return _respuesta_fija(f"{extra}\n\n{estado}" if extra else estado)


def _nota_catalogo(conn, s, vista: dict, texto: str) -> list[str]:
    """Lo que el mensaje nombra y no está en la cotización: sin esto la IA diría que no se vende. No lo vuelve agregable."""
    en_carrito = {i["sku"] for i in vista["items"]}
    vehiculo = (s["vehiculo_marca"], s["vehiculo_linea"], s["vehiculo_anio"])
    nuevos = [(p, linea) for p, linea in preguntas.buscar(conn, texto, vehiculo) if p["sku"] not in en_carrito]
    if not nuevos:
        return []
    _anotar_oficiales(conn, s["id"], [p["precio_cop"] for p, _ in nuevos], None)
    return ["El catálogo sí tiene lo que el cliente nombra; cuéntaselo. Si no está en alternativas, no lo agregues: "
            "lo revisa un asesor. " + "; ".join(linea for _, linea in nuevos)]


def _contexto_json(conn, cfg, codigo: str, contexto: dict, texto: str) -> str:
    """Todo lo que necesita un agente sin herramientas, en un solo texto. Cada monto que lleva queda anotado como oficial."""
    vista = ver_cotizacion(conn, cfg, codigo)
    s = _solicitud(conn, codigo)
    datos = {"codigo": codigo, "cliente": contexto["nombre"], **{k: v for k, v in contexto.items() if k != "nombre"},
             **{k: vista[k] for k in ("items", "total", "vigencia_hasta", "promociones")},
             "notas": vista["notas"] + _nota_catalogo(conn, s, vista, texto),
             "alternativas": alternativas(conn, cfg, codigo, None, None)["alternativas"],
             "pedido_web": tiene_pedido(conn, s["id"])}  # solo si existe, sin datos de entrega
    return json.dumps(jsonable_encoder(datos), ensure_ascii=False)


def entrada(conn, cfg, wa_id: str, nombre_perfil: str | None, mensaje_id: str, texto: str) -> dict:
    if conn.execute("SELECT 1 FROM mensajes_whatsapp WHERE mensaje_meta_id = ? AND rol = 'cliente'", (mensaje_id,)).fetchone():
        return {"modo": "duplicado"}
    catalogo = f"{cfg.app_url}/"
    codigo = codigos.buscar(texto)
    with transaccion(conn):
        if codigo:
            conn.execute("SELECT 1 FROM solicitudes WHERE codigo = ? FOR UPDATE", (codigo,))  # bloqueo, luego lectura
            s = conn.execute("SELECT s.solicitud_id AS id, w.wa_id FROM solicitudes s LEFT JOIN conversaciones_whatsapp w"
                             " ON w.solicitud_id = s.solicitud_id WHERE s.codigo = ?", (codigo,)).fetchone()
            if s is None:
                return _respuesta_fija(f"No encontramos la cotización {codigo}. Revisa el código o arma una nueva en {catalogo}")
            if s["wa_id"] and s["wa_id"] != wa_id:
                return _respuesta_fija("Esa cotización ya está vinculada a otro número de WhatsApp. Si es tuya, arma una nueva en "
                                       f"{catalogo}")
            if not s["wa_id"]:  # se vincula una sola vez, aunque dos números lleguen a la vez
                vinculo = conn.execute(
                    "INSERT INTO conversaciones_whatsapp (solicitud_id, wa_id) VALUES (?, ?) ON CONFLICT (solicitud_id)"
                    " DO UPDATE SET wa_id = EXCLUDED.wa_id, actualizado_en = now() WHERE conversaciones_whatsapp.wa_id IS NULL"
                    " RETURNING wa_id", (s["id"], wa_id)).fetchone()
                if vinculo is None:
                    return _respuesta_fija("Esa cotización ya está vinculada a otro número de WhatsApp. Si es tuya, arma una nueva en "
                                           f"{catalogo}")
            sid = s["id"]
        else:
            s = conn.execute("SELECT solicitud_id AS id FROM conversaciones_whatsapp WHERE wa_id = ? ORDER BY solicitud_id DESC LIMIT 1",
                             (wa_id,)).fetchone()
            if s is None:
                return _respuesta_fija(preguntas.responder(conn, texto, catalogo) or preguntas.tema(conn, texto, catalogo)
                                       or TEXTO_SIN_CODIGO.format(catalogo=catalogo))
            sid = s["id"]
        s = conn.execute(
            "SELECT s.solicitud_id AS id, s.codigo, s.estado, COALESCE(w.estado, 'sin_whatsapp') AS estado_conversacion,"
            " s.vehiculo_marca, s.vehiculo_linea, s.vehiculo_anio,"
            " c.nombre, c.segmento, v.nombre AS vendedor FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id"
            " LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id"
            " LEFT JOIN vendedores v ON v.vendedor_id = w.vendedor_id WHERE s.solicitud_id = ?", (sid,)).fetchone()
        if s["estado"] in ("ganada", "perdida"):
            return _fija_con_consulta(conn, s, texto, catalogo,
                                      f"Tu cotización {s['codigo']} ya fue atendida por {s['vendedor'] or 'nuestro equipo'}. "
                                      f"Para una nueva compra, arma otra cotización en {catalogo}")
        if s["estado"] != "precio_enviado":
            return _fija_con_consulta(conn, s, texto, catalogo, TEXTO_EN_REVISION.format(codigo=s["codigo"]))
        if len(texto) > MAX_MENSAJE:
            return _respuesta_fija("Tu mensaje es muy largo. ¿Me lo resumes en pocas líneas?")
        inicio_dia = datetime.now(horario.BOGOTA).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        hoy = conn.execute("SELECT COUNT(*) FROM mensajes_whatsapp WHERE wa_id = ? AND rol = 'cliente' AND creado_en >= ?",
                           (wa_id, inicio_dia.strftime("%Y-%m-%dT%H:%M:%SZ"))).fetchone()[0]
        if hoy >= MAX_MENSAJES_DIA:
            return _respuesta_fija("Hoy ya conversamos bastante por aquí. Si quieres comprar, escribe «quiero comprar» mañana "
                                   "o espera la llamada de tu vendedor.")
        if conn.execute("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, mensaje_meta_id, texto, creado_en)"
                        " VALUES (?, ?, 'cliente', ?, ?, ?) ON CONFLICT DO NOTHING RETURNING mensaje_id",
                        (sid, wa_id, mensaje_id, texto, ahora())).fetchone() is None:
            return {"modo": "duplicado"}  # el mismo mensaje llegó dos veces a la vez
        if s["estado_conversacion"] == "sin_whatsapp":
            _conversacion(conn, sid, estado="abierta")
        # Dentro de la transacción: si el contexto falla, el mensaje no queda guardado y el reintento no es «duplicado».
        momento = datetime.now(timezone.utc)
        contexto = {  # nombre de pila; nunca el número ni el correo (los datos personales no van a la IA)
            "nombre": _primer_nombre(s["nombre"]), "segmento": s["segmento"], "vehiculo": _vehiculo(s),
            "estado_conversacion": "abierta" if s["estado_conversacion"] == "sin_whatsapp" else s["estado_conversacion"],
            "vendedor": s["vendedor"], "en_horario": horario.en_horario(momento, horario.festivos_de(conn)),
            "hoy": momento.astimezone(horario.BOGOTA).strftime("%A %d/%m/%Y %H:%M"),
        }
        return {"modo": "conversacion", "codigo": s["codigo"], "mensaje_cliente": texto, "contexto": contexto,
                "contexto_json": _contexto_json(conn, cfg, s["codigo"], contexto, texto)}


def _lineas_oficiales(vista: dict) -> str:
    lineas = [f"• {i['cantidad']} × {i['producto']}: {correo_vendedor.pesos(i['subtotal'])}" for i in vista["items"]]
    return "\n".join(lineas) + f"\nTotal: {correo_vendedor.pesos(vista['total'])}"


def _sin_precios(vista: dict) -> bool:
    """Todavía la revisa un asesor: no hay montos que mostrar."""
    return vista["total"] is None or any(i["subtotal"] is None for i in vista["items"])


def _resumen_oficial(vista: dict, pedido_web: bool) -> str:
    if _sin_precios(vista):
        return TEXTO_EN_REVISION.format(codigo=vista["codigo"])
    return ("Te confirmo los valores oficiales de tu cotización:\n" + _lineas_oficiales(vista)
            + ("\n¿Te ayudo con algo más?" if pedido_web else "\n¿Te ayudo con algo más o quieres comprarla?"))


def _escrito_tras_el_resumen(conn, s, mensaje_id: str) -> bool:
    """Lo último que el agente le dijo a este número fue sobre esta cotización (en 'confirmando', su resumen) y el
    cliente escribió después. Se mira el número completo: con dos cotizaciones, el «sí» al resumen de una no compra la otra."""
    return conn.execute(
        "SELECT 1 FROM (SELECT solicitud_id, mensaje_id FROM mensajes_whatsapp WHERE wa_id = ? AND rol = 'agente'"
        " ORDER BY mensaje_id DESC LIMIT 1) r JOIN mensajes_whatsapp m ON m.solicitud_id = r.solicitud_id"
        " AND m.mensaje_id > r.mensaje_id WHERE r.solicitud_id = ? AND m.rol = 'cliente' AND m.mensaje_meta_id = ?",
        (s["wa_id"], s["id"], mensaje_id)).fetchone() is not None


def _ejecutar_intencion(conn, cfg, s, mensaje_id: str, intencion: str, acciones: list[dict] | None, resumen: str | None,
                        objeciones: str | None, festivos: horario.Festivos) -> tuple[bool, str]:
    """Ejecuta lo que pidió el cliente según el agente sin herramientas. Devuelve (conservar el texto de la IA, texto de
    la API). El texto de la IA se descarta cuando podría afirmar algo que no pasó. acciones=None: no se pudieron leer."""
    codigo, confirmando = s["codigo"], s["estado_conversacion"] == "confirmando"
    try:
        if intencion == "confirma_compra" and confirmando and _escrito_tras_el_resumen(conn, s, mensaje_id):
            c = confirmar_compra(conn, cfg, codigo, resumen, objeciones, festivos)
            if c["ok"]:
                return False, f"¡Listo! *{c['vendedor']['nombre']}* te va a llamar {c['plazo'].rstrip('.')}."
            if not _vencida(s):  # si venció, sigue abajo: resumen con el total nuevo y otra confirmación
                return False, ("En este momento no pude asignarte un asesor. Tu cotización sigue guardada: escríbeme "
                               "«quiero comprar» en un rato para confirmarla.")
        if intencion in ("quiere_comprar", "confirma_compra"):  # un «sí» sin resumen previo vuelve a mostrar el resumen
            vista = preparar_compra(conn, cfg, codigo)["resumen"]
            aviso = TEXTO_VENCIDA if _vencida(s) else ""  # s: antes de preparar
            return False, (aviso + "Este es el resumen de tu compra:\n" + _lineas_oficiales(vista)
                           + "\n\n¿Confirmas la compra? Responde sí o no.")
        if confirmando:  # el «sí» solo vale justo después del resumen
            _conversacion(conn, s["id"], estado="abierta")
        if intencion != "modificar":
            return True, ""
        if not acciones and s["estado"] == "precio_enviado":  # con acciones lo revisa modificar_carrito
            _exigir_sin_pedido_web(conn, s)
        if acciones == []:  # la IA pregunta qué quiere; si además afirma un cambio, el cliente ve que no se hizo
            vista = ver_cotizacion(conn, cfg, codigo)
            return True, _resumen_oficial(vista, False) if _sin_precios(vista) else "Tu cotización sigue así:\n" + _lineas_oficiales(vista)
        if acciones is None:
            return False, "No pude hacer ese cambio. ¿Me dices el producto y la cantidad que quieres?"
        r = modificar_carrito(conn, cfg, codigo, acciones)
    except Rechazo as e:
        return False, str(e)
    rechazos = "No pude hacer esto:\n" + "\n".join(f"• {x}" for x in r["rechazos"]) if r["rechazos"] else ""
    if not r["cambios"]:
        return False, rechazos
    aviso = TEXTO_VENCIDA if _vencida(s) else ""  # s: antes del cambio, que también actualiza el precio de las demás líneas
    return not rechazos, "\n\n".join(x for x in (aviso + "Así queda tu cotización:\n" + _lineas_oficiales(r["cotizacion"]), rechazos) if x)


def salida(conn, cfg, mensaje_id: str, codigo: str, respuesta: str, intencion: str | None = None,
           acciones: list[dict] | None = None, resumen: str | None = None, objeciones: str | None = None) -> dict:
    """Sin intención (agente con herramientas) solo revisa el texto. Con intención, además la ejecuta.

    Todo va en una transacción con la cotización bloqueada: si Make reintenta, el segundo intento espera y devuelve la
    misma respuesta; si algo falla a la mitad, no queda un cambio a medias.
    """
    aviso = None
    festivos = horario.festivos_de(conn)  # una sola lectura: el cliente y el vendedor reciben la misma promesa
    with transaccion(conn):
        s = _solicitud(conn, codigo, bloquear=True)
        previo = conn.execute("SELECT texto FROM mensajes_whatsapp WHERE respuesta_a = ? AND rol = 'agente'", (mensaje_id,)).fetchone()
        if previo:  # Make reintentó: misma respuesta, sin volver a avisar al vendedor
            return {"texto_final": previo["texto"], "avisar_vendedor": False, "vendedor": None, "correo": None}
        con_ia, bloque = (True, "") if intencion is None else _ejecutar_intencion(
            conn, cfg, s, mensaje_id, intencion, acciones, resumen, objeciones, festivos)
        vista = ver_cotizacion(conn, cfg, codigo)  # también refresca los montos oficiales
        s = _solicitud(conn, codigo)
        texto = (respuesta or "").strip()[:1500 if bloque else 3500] if con_ia else ""  # WhatsApp admite 4.096 caracteres
        dinero, pct = set(_json(s["montos_oficiales"], [])), set(_json(s["pct_oficiales"], []))
        if _sin_precios(vista):
            dinero, pct = set(), set()  # ni el de lista: el precio lo da el asesor
        elif con_ia and intencion == "modificar" and acciones:
            # El carrito cambió y la IA escribió antes de eso: un precio anterior quedaría junto al total nuevo.
            dinero = set(_montos(vista["total"], vista["items"]))
        revisar = bool(montos.no_oficiales(texto, dinero, pct))
        if revisar:
            texto = "" if bloque else _resumen_oficial(vista, tiene_pedido(conn, s["id"]))
        texto = "\n\n".join(x for x in (texto, bloque) if x) or "¿Te ayudo con algo más de tu cotización?"
        if s["estado_conversacion"] == "compra_confirmada" and s["vendedor_avisado_en"] is None:
            _conversacion(conn, s["id"], vendedor_avisado_en=ahora())
            aviso = s
        conn.execute("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, respuesta_a, texto, requiere_revision, creado_en)"
                     " VALUES (?, ?, 'agente', ?, ?, ?, ?)", (s["id"], s["wa_id"], mensaje_id, texto, revisar, ahora()))
    if aviso is None:
        return {"texto_final": texto, "avisar_vendedor": False, "vendedor": None, "correo": None}
    return {"texto_final": texto, "avisar_vendedor": True,
            "vendedor": {"nombre": aviso["vendedor_nombre"], "correo": aviso["vendedor_correo"]},
            "correo": correo_vendedor.armar(_datos_correo(conn, cfg, aviso, vista, festivos))}


def _datos_correo(conn, cfg, s, vista, festivos: horario.Festivos) -> correo_vendedor.DatosCorreo:
    confirmada = datetime.strptime(s["compra_solicitada_en"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    mensajes = conn.execute("SELECT rol, texto FROM mensajes_whatsapp WHERE solicitud_id = ? ORDER BY mensaje_id DESC LIMIT 6",
                            (s["id"],)).fetchall()
    return correo_vendedor.DatosCorreo(
        codigo=s["codigo"], cliente_nombre=s["cliente_nombre"], segmento=s["segmento"], wa_id=s["wa_id"],
        cliente_correo=s["cliente_correo"], vehiculo=vista["vehiculo"],
        items=[correo_vendedor.ItemCorreo(i["sku"], i["producto"], i["cantidad"], i["precio_unitario"], i["regla"], i["subtotal"])
               for i in vista["items"]],
        total=vista["total"], vigencia_hasta=datetime.strptime(vista["vigencia_hasta"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc),
        llamar_antes_de=horario.llamar_antes_de(confirmada, festivos), enlace_bandeja=f"{cfg.app_url}/bandeja/",
        cambios=_json(s["cambios_chat"], []), promociones=[p["nombre"] for p in vista["promociones"]],
        resumen_ia=s["resumen_ia"], objeciones_ia=s["objeciones_ia"],
        ultimos_mensajes=[(m["rol"], m["texto"]) for m in reversed(mensajes)])


# ---------- Vendedores ----------

def sembrar_vendedores(conn, cfg) -> int:
    """Carga los vendedores del .env si la tabla está vacía (no pisa cambios hechos por gerencia)."""
    if conn.execute("SELECT 1 FROM vendedores LIMIT 1").fetchone():
        return 0
    n = 0
    for nombre, correo in cfg.vendedores:
        if nombre and correo:
            conn.execute("INSERT INTO vendedores (nombre, correo, creado_en) VALUES (?, ?, ?) ON CONFLICT (correo) DO NOTHING",
                         (nombre, correo, ahora()))
            n += 1
    return n
