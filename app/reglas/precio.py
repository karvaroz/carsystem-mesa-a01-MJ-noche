"""Motor de precio (BR-01, BR-02). El precio lo calcula solo la API; la IA nunca lo fija (SR-05).

precio_unitario = max(lista × (1 − descuento), piso)
  descuento = regla del segmento + oferta vigente del SKU (o general), tope 100 %
  piso      = costo_promedio × (1 + margen mínimo), redondeado hacia arriba a 100 pesos
El resultado se redondea a la centena más cercana sin bajar del piso.
"""
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone


@dataclass(frozen=True)
class Linea:
    sku: str
    cantidad: int
    precio_lista: int
    precio_unitario: int
    descuento_pct: float
    limitado_por_margen: bool

    @property
    def subtotal(self) -> int:
        return self.precio_unitario * self.cantidad


def _centena_arriba(valor: float) -> int:
    return int(math.ceil(valor / 100.0) * 100)


def calcular_unitario(precio_lista: int, costo: int, descuento_pct: float, margen_minimo_pct: float) -> tuple[int, bool]:
    descuento_pct = max(0.0, min(100.0, descuento_pct))
    piso = _centena_arriba(costo * (1 + margen_minimo_pct / 100.0))
    propuesto = int(round(precio_lista * (1 - descuento_pct / 100.0) / 100.0) * 100)
    if propuesto < piso:
        return piso, True
    return propuesto, False


# v3 guarda dinero en integer de 32 bits (ADR-007, P-1 a): un total mayor se rechaza en lugar de desbordar.
TOTAL_MAXIMO = 2_147_483_647


class TotalFueraDeRango(ValueError):
    """El total de la cotización no cabe en la base."""


def _vigente(regla, ahora_iso: str) -> bool:
    """[vigente_desde, vigente_hasta): instantes UTC en texto ISO, comparables como texto. vigente_hasta es exclusivo:
    una regla "hasta el 31" se guarda hasta el 1 a las 00:00 (ver app/api/gerencia.py)."""
    desde, hasta = regla["vigente_desde"], regla["vigente_hasta"]
    return (not desde or desde <= ahora_iso) and (not hasta or ahora_iso < hasta)


def margen_minimo(conn, cfg) -> float:
    """El mismo margen que exige la base con precio_minimo() (regla margen_minimo); MARGEN_MINIMO_PCT solo si no hay regla."""
    r = conn.execute("SELECT porcentaje FROM reglas_precio WHERE tipo = 'margen_minimo' AND activo AND vigente_desde <= now()"
                     " AND (vigente_hasta IS NULL OR vigente_hasta > now()) ORDER BY vigente_desde DESC LIMIT 1").fetchone()
    return float(r[0]) if r else float(cfg.margen_minimo_pct)


def descuento_para(conn, segmento: str, sku: str, hoy: str | None = None) -> float:
    hoy = hoy or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # mismo reloj que now() de la base
    reglas = conn.execute("SELECT * FROM reglas_precio WHERE activo").fetchall()
    seg = sum(r["porcentaje"] for r in reglas if r["tipo"] == "segmento" and r["segmento"] == segmento and _vigente(r, hoy))
    ofertas = [r["porcentaje"] for r in reglas
               if r["tipo"] == "oferta" and (r["sku"] in (None, sku)) and (r["segmento"] in (None, segmento)) and _vigente(r, hoy)]
    return seg + (max(ofertas) if ofertas else 0.0)


def cotizar(conn, cfg, segmento: str, items: list[dict]) -> tuple[list[Linea], int, str]:
    """Devuelve (líneas, total, vigencia_hasta)."""
    lineas = []
    margen = margen_minimo(conn, cfg)
    for it in items:
        p = conn.execute(
            "SELECT p.precio_cop, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku WHERE p.sku = ?",
            (it["sku"],),
        ).fetchone()
        desc = descuento_para(conn, segmento, it["sku"])
        unitario, limitado = calcular_unitario(p["precio_cop"], p["costo_promedio_cop"], desc, margen)
        lineas.append(Linea(it["sku"], it["cantidad"], p["precio_cop"], unitario, desc, limitado))
    vigencia = (datetime.now(timezone.utc) + timedelta(days=cfg.vigencia_dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = sum(l.subtotal for l in lineas)
    if total > TOTAL_MAXIMO or any(l.precio_unitario > TOTAL_MAXIMO for l in lineas):
        raise TotalFueraDeRango("El total de la cotización supera el máximo permitido. Divida el pedido o hable con un asesor.")
    return lineas, total, vigencia
