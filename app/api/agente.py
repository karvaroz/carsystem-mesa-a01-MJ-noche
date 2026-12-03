"""Endpoints del agente de WhatsApp para Make (automatizacion_ia_make.md §4–§5).

Todos exigen el encabezado X-Agente-Key (secreto de Make, nunca visible para la IA). Sin AGENTE_KEY configurada
el agente queda apagado (503). El código de la cotización va en la ruta y Make lo fija desde la entrada, así el
agente no puede consultar otra cotización.
"""
import hmac
import json
from typing import Annotated, Literal
from urllib.parse import parse_qs

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from app.agente import servicio
from app.auth.seguridad import requiere_rol
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_cfg, obtener_conn

router = APIRouter(prefix="/api/agente", tags=["agente WhatsApp"])
gestion = APIRouter(prefix="/api", tags=["agente WhatsApp"])
CODIGO = r"^COT-[A-Z0-9]{5}$"


def clave_agente(cfg=Depends(obtener_cfg), x_agente_key: str | None = Header(None, max_length=200)) -> None:
    if not cfg.agente_key:
        raise HTTPException(503, "El agente de WhatsApp no está configurado.")
    if not (x_agente_key and hmac.compare_digest(x_agente_key, cfg.agente_key)):
        raise HTTPException(401, "Clave del agente inválida.")


class Estricto(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class Entrada(Estricto):
    wa_id: str = Field(pattern=r"^\d{6,20}$")
    mensaje_id: str = Field(min_length=1, max_length=200)
    texto: str = Field(max_length=4000)
    nombre_perfil: str | None = Field(None, max_length=120)


class Salida(Estricto):
    mensaje_id: str = Field(min_length=1, max_length=200)
    codigo: str = Field(pattern=CODIGO)
    respuesta: str = Field(max_length=8000)
    # Agente sin herramientas (docs/make-agente.md): la API ejecuta la intención. Sin ella, solo se revisa el texto.
    # Sin límite propio: un texto largo de la IA no debe impedir la compra (el cuerpo ya tiene tope y el servicio recorta).
    intencion: str | None = None  # vacía cuenta como enviada: anula una confirmación pendiente
    acciones: str | None = None  # lista JSON escrita por la IA
    resumen_conversacion: str | None = None
    objeciones: str | None = None


async def _cuerpo(request: Request, modelo):
    """Make envía formulario (application/x-www-form-urlencoded) para no romper el JSON con comillas del cliente;
    también se acepta JSON."""
    crudo = await request.body()
    if len(crudo) > 20_000:
        raise HTTPException(413, "Cuerpo demasiado grande.")
    try:
        if "application/json" in (request.headers.get("content-type") or ""):
            datos = json.loads(crudo or b"{}")
        else:
            datos = {k: v[0] for k, v in parse_qs(crudo.decode("utf-8"), keep_blank_values=True).items()}
        return modelo.model_validate(datos)
    except (ValueError, ValidationError) as e:
        raise HTTPException(422, f"Datos inválidos: {e.__class__.__name__}") from None


def _negocio(f):
    try:
        return f()
    except servicio.Rechazo as e:
        raise HTTPException(409, str(e)) from None


@router.post("/entrada", dependencies=[Depends(clave_agente)])
async def entrada(request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    d = await _cuerpo(request, Entrada)
    return servicio.entrada(conn, cfg, d.wa_id, d.nombre_perfil, d.mensaje_id, d.texto)


@router.get("/cotizacion/{codigo}", dependencies=[Depends(clave_agente)])
def ver_cotizacion(codigo: str, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    return _negocio(lambda: servicio.ver_cotizacion(conn, cfg, codigo))


@router.get("/alternativas/{codigo}", dependencies=[Depends(clave_agente)])
def alternativas(codigo: str, categoria: str | None = Query(None, max_length=40), texto: str | None = Query(None, max_length=60),
                 conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    return _negocio(lambda: servicio.alternativas(conn, cfg, codigo, categoria, texto))


class Accion(BaseModel):
    model_config = ConfigDict(extra="forbid")  # nunca acepta precios ni descuentos del agente
    tipo: Literal["agregar", "quitar", "cambiar_cantidad"]
    sku: str = Field(pattern=r"^[A-Za-z]{2}-\d{3}$")
    cantidad: int | None = Field(None, ge=1, le=50)


class Carrito(BaseModel):
    model_config = ConfigDict(extra="forbid")
    acciones: list[Accion] = Field(min_length=1, max_length=10)


_LISTA_ACCIONES = TypeAdapter(Annotated[list[Accion], Field(max_length=10)])


def _acciones(texto: str | None) -> list[dict] | None:
    """Mismas reglas que /carrito. None si la IA escribió algo inválido: el cliente recibe una respuesta, no un error."""
    try:
        return [a.model_dump() for a in _LISTA_ACCIONES.validate_json(texto or "")]
    except ValidationError:
        return None


@router.post("/carrito/{codigo}", dependencies=[Depends(clave_agente)])
def carrito(codigo: str, datos: Carrito, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    return _negocio(lambda: servicio.modificar_carrito(conn, cfg, codigo, [a.model_dump() for a in datos.acciones]))


@router.post("/compra/{codigo}/preparar", dependencies=[Depends(clave_agente)])
def preparar(codigo: str, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    return _negocio(lambda: servicio.preparar_compra(conn, cfg, codigo))


class Confirmacion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    resumen_conversacion: str | None = Field(None, max_length=4000)
    objeciones: str | None = Field(None, max_length=4000)


@router.post("/compra/{codigo}/confirmar", dependencies=[Depends(clave_agente)])
def confirmar(codigo: str, datos: Confirmacion | None = None, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    d = datos or Confirmacion()
    return _negocio(lambda: servicio.confirmar_compra(conn, cfg, codigo, d.resumen_conversacion, d.objeciones))


@router.post("/salida", dependencies=[Depends(clave_agente)])
async def salida(request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    d = await _cuerpo(request, Salida)
    return _negocio(lambda: servicio.salida(
        conn, cfg, d.mensaje_id, d.codigo, d.respuesta, d.intencion.lower() if d.intencion is not None else None, _acciones(d.acciones),
        d.resumen_conversacion, d.objeciones))


# ---------- Gestión de vendedores (gerencia) ----------

gerencia = requiere_rol("gerencia")


@gestion.get("/vendedores")
def vendedores(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute("SELECT vendedor_id AS id, nombre, correo, activo, ultima_asignacion FROM vendedores ORDER BY vendedor_id").fetchall())


class CambioVendedor(BaseModel):
    model_config = ConfigDict(extra="forbid")
    activo: bool


@gestion.patch("/vendedores/{vid}")
def cambiar_vendedor(vid: int, datos: CambioVendedor, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Un vendedor inactivo (p. ej. ocupado) deja de recibir compras; todas van a los demás."""
    with transaccion(conn, usuario_id=u["id"]):
        if conn.execute("UPDATE vendedores SET activo = ? WHERE vendedor_id = ? RETURNING vendedor_id", (datos.activo, vid)).fetchone() is None:
            raise HTTPException(404, "Vendedor no encontrado.")
        auditar(conn, u["id"], "cambiar_vendedor", "vendedores", vid, None, {"activo": datos.activo})
    return {"id": vid, "activo": datos.activo}


class Reasignacion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vendedor_id: int


@gestion.patch("/solicitudes/{sid}/vendedor")
def reasignar(sid: int, datos: Reasignacion, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, usuario_id=u["id"]):
        # Primero el bloqueo y después la conversación, en sentencias separadas (como _solicitud en app/agente/servicio.py):
        # quien esperó el bloqueo lee el vendedor que dejó la otra persona, no el de antes.
        s = conn.execute("SELECT estado FROM solicitudes WHERE solicitud_id = ? FOR UPDATE", (sid,)).fetchone()
        if s is None:
            raise HTTPException(404, "Solicitud no encontrada.")
        if s["estado"] in ("ganada", "perdida"):
            raise HTTPException(409, "Esta solicitud ya está cerrada.")
        antes = conn.execute("SELECT estado, vendedor_id FROM conversaciones_whatsapp WHERE solicitud_id = ?", (sid,)).fetchone()
        if antes is None or antes["estado"] != "compra_confirmada":  # al confirmar, el agente asigna por turno y pisaría el cambio
            raise HTTPException(409, "El cliente todavía no confirma la compra. El vendedor se asigna en ese momento.")
        # FOR SHARE: nadie lo desactiva entre esta lectura y la asignación.
        vendedor = conn.execute("SELECT activo FROM vendedores WHERE vendedor_id = ? FOR SHARE", (datos.vendedor_id,)).fetchone()
        if vendedor is None:
            raise HTTPException(422, "Vendedor no encontrado.")
        if not vendedor["activo"]:
            raise HTTPException(409, "Ese vendedor está inactivo. Elija otro.")
        conn.execute("INSERT INTO conversaciones_whatsapp (solicitud_id, vendedor_id) VALUES (?, ?) ON CONFLICT (solicitud_id)"
                     " DO UPDATE SET vendedor_id = EXCLUDED.vendedor_id, actualizado_en = now()", (sid, datos.vendedor_id))
        conn.execute("UPDATE solicitudes SET actualizado_en = ?, actualizado_por = ? WHERE solicitud_id = ?", (ahora(), u["id"], sid))
        auditar(conn, u["id"], "reasignar_vendedor", "solicitudes", sid, {"vendedor_id": antes["vendedor_id"]},
                {"vendedor_id": datos.vendedor_id})
    return {"id": sid, "vendedor_id": datos.vendedor_id}


@gestion.get("/solicitudes/{sid}/conversacion")
def conversacion(sid: int, conn=Depends(obtener_conn), u=Depends(gerencia)) -> dict:
    """Los 200 mensajes más recientes, del más viejo al más nuevo. Nunca entrega el número de WhatsApp."""
    s = conn.execute("SELECT s.estado, w.resumen_ia, w.objeciones_ia FROM solicitudes s"
                     " LEFT JOIN conversaciones_whatsapp w ON w.solicitud_id = s.solicitud_id WHERE s.solicitud_id = ?", (sid,)).fetchone()
    if s is None:
        raise HTTPException(404, "Solicitud no encontrada.")
    if s["estado"] in ("ganada", "perdida"):
        raise HTTPException(409, "Esta solicitud ya está cerrada: su conversación no se muestra.")
    # Por mensaje_id y no por fecha: varios mensajes pueden quedar en el mismo segundo.
    mensajes = filas(conn.execute("SELECT mensaje_id AS id, rol, texto, requiere_revision AS corregido, creado_en FROM mensajes_whatsapp"
                                  " WHERE solicitud_id = ? ORDER BY mensaje_id DESC LIMIT 200", (sid,)).fetchall())
    return {"resumen": s["resumen_ia"], "objeciones": s["objeciones_ia"], "mensajes": mensajes[::-1]}
