"""Correo al vendedor cuando el cliente confirma la compra por WhatsApp (automatizacion_ia_make.md §5.4).

Lo arma la API, no la IA: Make solo lo reenvía al correo del vendedor asignado. Todo texto variable se
escapa como HTML (el resumen y los mensajes vienen del cliente o de la IA). Lo escrito por la IA se marca.
"""
import html
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import quote


@dataclass
class ItemCorreo:
    sku: str
    producto: str
    cantidad: int
    precio_unitario: int
    regla: str | None
    subtotal: int


@dataclass
class DatosCorreo:
    codigo: str
    cliente_nombre: str
    segmento: str
    wa_id: str
    cliente_correo: str | None
    vehiculo: str
    items: list[ItemCorreo]
    total: int
    vigencia_hasta: datetime
    llamar_antes_de: datetime
    enlace_bandeja: str
    cambios: list[str] = field(default_factory=list)
    promociones: list[str] = field(default_factory=list)
    resumen_ia: str | None = None
    objeciones_ia: str | None = None
    ultimos_mensajes: list[tuple[str, str]] = field(default_factory=list)  # (rol, texto)


def pesos(v: int | float) -> str:
    return "$" + f"{int(round(v)):,}".replace(",", ".")


def _hora(dt: datetime) -> str:
    return dt.strftime("%d/%m/%Y %I:%M %p").replace("AM", "a. m.").replace("PM", "p. m.")


def _una_linea(s: str) -> str:
    return " ".join((s or "").split())


def armar(d: DatosCorreo) -> dict:
    e = html.escape
    primer_nombre = _una_linea(d.cliente_nombre).split(" ")[0] or "Cliente"
    asunto = _una_linea(f"🟢 Llamar ya · {d.codigo} · {d.segmento} · {pesos(d.total)} · {primer_nombre} ({d.vehiculo})")[:200]
    tel = "+" + "".join(ch for ch in d.wa_id if ch.isdigit())
    filas = "".join(
        f"<tr><td>{e(i.sku)}</td><td>{e(i.producto)}</td><td style='text-align:right'>{i.cantidad}</td>"
        f"<td style='text-align:right'>{pesos(i.precio_unitario)}</td><td>{e(i.regla or 'Lista')}</td>"
        f"<td style='text-align:right'>{pesos(i.subtotal)}</td></tr>" for i in d.items)
    lista = lambda xs: "<ul>" + "".join(f"<li>{e(x)}</li>" for x in xs) + "</ul>" if xs else "<p>—</p>"  # noqa: E731
    chat = "".join(f"<p><b>{'Cliente' if rol == 'cliente' else 'Agente'}:</b> {e(t)}</p>" for rol, t in d.ultimos_mensajes[-6:])
    cuerpo = f"""<div style="font-family:Arial,sans-serif;color:#172638;max-width:640px">
<h2 style="color:#10263d">Llamar antes de las {e(_hora(d.llamar_antes_de))}</h2>
<p><b>{e(d.codigo)}</b> · confirmada por WhatsApp</p>
<h3>Cliente</h3>
<p>{e(d.cliente_nombre)} · {e(d.segmento)}<br>
Celular: <a href="tel:{e(tel)}">{e(tel)}</a> · <a href="https://wa.me/{quote(tel.lstrip('+'))}">WhatsApp</a><br>
Correo: {e(d.cliente_correo or '—')}<br>Vehículo: {e(d.vehiculo)}</p>
<h3>Ítems</h3>
<table border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse;width:100%">
<tr><th>SKU</th><th>Producto</th><th>Cant.</th><th>Precio unitario</th><th>Regla</th><th>Subtotal</th></tr>{filas}</table>
<p><b>Total: {pesos(d.total)}</b> · válido hasta {e(_hora(d.vigencia_hasta))}</p>
<h3>Cambios en el chat</h3>{lista(d.cambios)}
<h3>Promociones aplicadas</h3>{lista(d.promociones)}
<h3>Resumen de la conversación <small>(resumen generado por IA)</small></h3><p>{e(d.resumen_ia or '—')}</p>
<h3>Objeciones <small>(resumen generado por IA)</small></h3><p>{e(d.objeciones_ia or '—')}</p>
<h3>Últimos mensajes</h3>{chat or '<p>—</p>'}
<p><a href="{e(d.enlace_bandeja)}">Abrir la bandeja para cerrar la venta con su motivo</a></p>
</div>"""
    return {"asunto": asunto, "html": cuerpo}
