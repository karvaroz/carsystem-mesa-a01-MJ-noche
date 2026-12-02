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


def _vigente(regla, hoy: str) -> bool:
    return (not regla["vigente_desde"] or regla["vigente_desde"] <= hoy) and (
        not regla["vigente_hasta"] or regla["vigente_hasta"] >= hoy
    )


def descuento_para(conn, segmento: str, sku: str, hoy: str | None = None) -> float:
    hoy = hoy or date.today().isoformat()
    reglas = conn.execute("SELECT * FROM reglas_precio WHERE activo = 1").fetchall()
    seg = sum(r["porcentaje"] for r in reglas if r["tipo"] == "segmento" and r["segmento"] == segmento and _vigente(r, hoy))
    ofertas = [r["porcentaje"] for r in reglas
               if r["tipo"] == "oferta" and (r["sku"] in (None, sku)) and (r["segmento"] in (None, segmento)) and _vigente(r, hoy)]
    return seg + (max(ofertas) if ofertas else 0.0)


def cotizar(conn, cfg, segmento: str, items: list[dict]) -> tuple[list[Linea], int, str]:
    """Devuelve (líneas, total, vigencia_hasta)."""
    lineas = []
    for it in items:
        p = conn.execute(
            "SELECT p.precio_cop, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku WHERE p.sku = ?",
            (it["sku"],),
        ).fetchone()
        desc = descuento_para(conn, segmento, it["sku"])
        unitario, limitado = calcular_unitario(p["precio_cop"], p["costo_promedio_cop"], desc, cfg.margen_minimo_pct)
        lineas.append(Linea(it["sku"], it["cantidad"], p["precio_cop"], unitario, desc, limitado))
    vigencia = (datetime.now(timezone.utc) + timedelta(days=cfg.vigencia_dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return lineas, sum(l.subtotal for l in lineas), vigencia
