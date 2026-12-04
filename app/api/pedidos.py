"""Pedido web: el cliente pide con un enlace firmado, sin cuenta, y el personal confirma el pedido (docs/design/pedido-web.md §6).

El enlace es {APP_URL}/pedido/#<token>: lo que va después de # no llega al servidor y el token viaja en X-Cotizacion-Token,
así no queda en los registros. Teléfono, dirección y notas solo se guardan; ninguna respuesta ni envío de este archivo los
devuelve (SR-33): el personal los ve en la bandeja (app/api/solicitudes.py)."""
import logging
import re
import unicodedata
from contextlib import closing
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import Field, ValidationInfo, field_validator

from app.agente import horario
from app.api.solicitudes import Estricto, personal
from app.auth.seguridad import conexion_de, ip_cliente, verificar_firma
from app.db.conexion import conectar
from app.deps import obtener_cfg, obtener_conn
from app.integraciones import make, seguimiento
from app.reglas import pedidos

log = logging.getLogger("carsystem.pedidos")
router = APIRouter(prefix="/api", tags=["pedidos"])
MUNICIPIOS = ("Medellín", "Bello", "Itagüí", "Envigado", "Sabaneta")  # BR-17


def solicitud_del_enlace(x_cotizacion_token: str | None = Header(None), cfg=Depends(obtener_cfg)) -> int:
    """El prefijo «pedido:» va dentro de la firma: un enlace de baja no sirve aquí, ni al revés."""
    valor = verificar_firma(cfg, x_cotizacion_token or "")
    m = re.fullmatch(r"pedido:([1-9][0-9]{0,17})", valor or "")
    if not m:
        raise HTTPException(404, pedidos.ENLACE_INVALIDO)
    return int(m.group(1))


class PedidoIn(Estricto):
    """Nunca trae productos, cantidades ni precios (SR-31): total_esperado solo se compara."""
    entrega: Literal["recoger", "domicilio"]  # va primero: municipio y dirección dependen de ella
    telefono: str
    municipio: str | None = Field(None, validate_default=True)
    direccion: str | None = Field(None, max_length=160, validate_default=True)
    notas: str | None = Field(None, max_length=300)
    total_esperado: int
    acepta_datos: bool

    @field_validator("telefono")
    @classmethod
    def _telefono(cls, v: str) -> str:
        """Se acepta como lo escribe la gente («+57 300 111-2233») y se guardan los 10 dígitos."""
        digitos = re.sub(r"^\+?57(?=[0-9]{10}$)", "", re.sub(r"[\s().-]", "", v))
        if not re.fullmatch(r"3[0-9]{9}|60[0-9]{8}", digitos):
            raise ValueError("Escriba un teléfono de 10 dígitos.")
        return digitos

    @field_validator("municipio", "direccion", mode="before")
    @classmethod
    def _recoger_no_guarda_direccion(cls, v, info: ValidationInfo):
        return None if info.data.get("entrega") == "recoger" else v

    @field_validator("direccion")
    @classmethod
    def _una_linea(cls, v: str | None) -> str | None:
        """Una sola línea, sin caracteres de control (Cc), invisibles (Cf) ni separadores de línea o párrafo (Zl, Zp)."""
        if v and any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in v):
            raise ValueError("Escriba la dirección en una sola línea y sin caracteres invisibles.")
        return v

    @field_validator("notas")
    @classmethod
    def _notas(cls, v: str | None) -> str | None:
        """Admite saltos de línea y emoji compuestos; no otros caracteres de control ni los que cambian el orden del texto."""
        if v and any((unicodedata.category(c) == "Cc" and c not in "\n\r") or unicodedata.bidirectional(c) in _BIDI for c in v):
            raise ValueError("Quite los caracteres invisibles de las notas.")
        return v or None

    @field_validator("municipio")
    @classmethod
    def _municipio(cls, v: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("entrega") == "domicilio" and v not in MUNICIPIOS:
            raise ValueError("Elija el municipio.")
        return v

    @field_validator("direccion")
    @classmethod
    def _direccion(cls, v: str | None, info: ValidationInfo) -> str | None:
        if info.data.get("entrega") == "domicilio" and not any(c.isalnum() for c in v or ""):
            raise ValueError("Escriba la dirección de entrega.")
        return v

    @field_validator("acepta_datos", mode="before")  # antes de convertir: "yes" o 1 no son una autorización
    @classmethod
    def _acepta(cls, v):
        if v is not True:
            raise ValueError("Necesitamos su autorización para entregar el pedido.")
        return v


_BIDI = {"LRE", "RLE", "LRO", "RLO", "PDF", "LRI", "RLI", "FSI", "PDI"}


@router.get("/pedido")
def ver_pedido(sid: int = Depends(solicitud_del_enlace), conn=Depends(obtener_conn)):
    """Solo lee: no extiende la reserva ni la vigencia."""
    return pedidos.vista(conn, sid)


@router.post("/pedido", status_code=201)
def crear_pedido(datos: PedidoIn, request: Request, response: Response, sid: int = Depends(solicitud_del_enlace),
                 conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    ip = ip_cliente(request, cfg)
    if not request.app.state.limitador.permitir(f"ped:{ip}", cfg.limite_solicitudes_10min, 600):
        raise HTTPException(429, "Demasiados intentos. Intente más tarde.")
    plazo = horario.texto_plazo(datetime.now(timezone.utc), horario.festivos_de(conn))
    creado = pedidos.crear(conn, sid, datos, conexion_de(ip))
    try:
        respuesta = pedidos.vista(conn, sid)
        if respuesta["pedido"]["estado"] == "recibido":  # después ya lo llamaron: no se promete otra llamada
            respuesta["plazo"] = plazo
    finally:  # el pedido ya está guardado: se avisa aunque falle la respuesta, y un aviso que falla no la cambia
        if creado:
            conn.close()  # ya no hace falta: cada aviso abre la suya y así hay una sola a la vez
            _avisar(cfg, sid, datos.entrega, plazo)
    if not creado:
        response.status_code = 200
    return respuesta


@router.post("/solicitudes/{sid}/pedido/confirmar")
def confirmar_pedido(sid: int, conn=Depends(obtener_conn), u=Depends(personal)):
    return {"confirmado_en": pedidos.confirmar(conn, sid, u["id"])}


def _avisar(cfg, sid: int, entrega: str, plazo: str) -> None:
    """Un intento por aviso, cada uno con su conexión: que se caiga una no afecta al otro. Nunca lanza."""
    for aviso in (_avisar_al_personal, _avisar_al_cliente):
        try:
            with closing(conectar(cfg)) as conn:
                aviso(conn, cfg, sid, entrega, plazo)
        except Exception as e:  # solo el tipo: el mensaje o la traza podrían llevar datos del cliente o el enlace
            log.error("El pedido de la solicitud %s quedó guardado, pero falló un aviso: %s", sid, type(e).__name__)


def _avisar_al_personal(conn, cfg, sid: int, _entrega: str, _plazo: str) -> None:
    destinatarios = [r["correo"] for r in conn.execute(
        "SELECT correo FROM usuarios WHERE activo AND correo IS NOT NULL ORDER BY rol, usuario").fetchall()]
    make.enviar(cfg, "aviso_asesor", {"solicitud_id": sid, "urgencia": None, "motivo": "Pedido web por confirmar",
                                      "destinatarios": destinatarios, "enlace": f"{cfg.app_url}/bandeja/"})


def _avisar_al_cliente(conn, cfg, sid: int, entrega: str, plazo: str) -> None:
    """Solo si tiene correo. Sin teléfono, dirección ni notas."""
    d = seguimiento.datos_respuesta(conn, sid, cfg=cfg)
    if d["correo"]:
        make.enviar(cfg, "pedido", {**{k: d[k] for k in ("correo", "nombre", "solicitud_id", "codigo", "items", "pedido_url")},
                                    "total": d["precio_total"], "entrega": entrega, "plazo": plazo})
