"""Motor de precio (BR-01, BR-02). El precio lo calcula solo la API; la IA nunca lo fija (SR-05).

precio_unitario = max(lista × (1 − descuento), piso)
  descuento = regla del segmento + max(oferta vigente del SKU o general, tramo de volumen), tope 100 %
  piso      = costo_promedio × (1 + margen mínimo), redondeado hacia arriba a 100 pesos
  tramo     = mayor porcentaje activo y vigente con subtotal_minimo_cop <= suma de lista × cantidad de las referencias
              elegibles (las que admiten al menos 1 % de descuento sobre la lista sin bajar del piso); una sola vez por cotización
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
    volumen_pct: float = 0.0  # tramo que corresponde a la línea; 0 si la referencia no es elegible

    @property
    def subtotal(self) -> int:
        return self.precio_unitario * self.cantidad


def _centena_arriba(valor: float) -> int:
    return int(math.ceil(valor / 100.0) * 100)


def piso(costo: int, margen_pct: float) -> int:
    return _centena_arriba(costo * (1 + margen_pct / 100.0))


def margen_del_precio(margen_pct: float) -> float:
    """El margen sobre el costo, expresado como parte del precio: 36,99 % sobre el costo es 27 % del precio."""
    return round(100 * margen_pct / (100 + margen_pct), 1)


def capacidad_pct(precio_lista: int, costo: int, margen_pct: float) -> float:
    """Descuento máximo sobre la lista hasta el piso, en porcentaje; nunca negativo."""
    return max(0.0, (1 - piso(costo, margen_pct) / precio_lista) * 100.0)


def calcular_unitario(precio_lista: int, costo: int, descuento_pct: float, margen_minimo_pct: float) -> tuple[int, bool]:
    descuento_pct = max(0.0, min(100.0, descuento_pct))
    piso_cop = piso(costo, margen_minimo_pct)
    propuesto = int(round(precio_lista * (1 - descuento_pct / 100.0) / 100.0) * 100)
    if propuesto < piso_cop:
        return piso_cop, True
    return propuesto, False


# v3 guarda dinero en integer de 32 bits (ADR-007, P-1 a): un total mayor se rechaza en lugar de desbordar.
TOTAL_MAXIMO = 2_147_483_647
# Una referencia es elegible para volumen si su piso admite al menos este descuento.
CAPACIDAD_MINIMA_PCT = 1.0


class TotalFueraDeRango(ValueError):
    """El total de la cotización no cabe en la base."""


class ReferenciaInexistente(ValueError):
    """Se pidió precio para un SKU que no está en el catálogo."""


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


def tramo_volumen(conn, subtotal: int, hoy: str | None = None) -> float:
    """Mayor porcentaje entre los tramos activos y vigentes alcanzados por el subtotal: comprar más nunca da menos descuento."""
    hoy = hoy or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    reglas = conn.execute("SELECT * FROM reglas_precio WHERE activo AND tipo = 'volumen'").fetchall()
    return max((float(r["porcentaje"]) for r in reglas if r["subtotal_minimo_cop"] <= subtotal and _vigente(r, hoy)), default=0.0)


def descuento_para(conn, segmento: str, sku: str, hoy: str | None = None, volumen: float = 0.0) -> float:
    hoy = hoy or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # mismo reloj que now() de la base
    reglas = conn.execute("SELECT * FROM reglas_precio WHERE activo").fetchall()
    seg = sum(r["porcentaje"] for r in reglas if r["tipo"] == "segmento" and r["segmento"] == segmento and _vigente(r, hoy))
    ofertas = [r["porcentaje"] for r in reglas
               if r["tipo"] == "oferta" and (r["sku"] in (None, sku)) and (r["segmento"] in (None, segmento)) and _vigente(r, hoy)]
    return seg + max(max(ofertas, default=0.0), volumen)  # oferta y volumen no se suman: gana el mayor


def cotizar(conn, cfg, segmento: str, items: list[dict]) -> tuple[list[Linea], int, str]:
    """Devuelve (líneas, total, vigencia_hasta)."""
    margen = margen_minimo(conn, cfg)
    filas = []
    for it in items:
        p = conn.execute(
            "SELECT p.precio_cop, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku WHERE p.sku = ?",
            (it["sku"],),
        ).fetchone()
        if p is None:
            raise ReferenciaInexistente(f"La referencia {it['sku']} no existe. Revise el SKU.")
        elegible = capacidad_pct(p["precio_cop"], p["costo_promedio_cop"], margen) >= CAPACIDAD_MINIMA_PCT
        filas.append((it, p, elegible))
    # El tramo sale de las referencias elegibles y se pide una sola vez; las demás no suman ni lo reciben.
    tramo = tramo_volumen(conn, sum(p["precio_cop"] * it["cantidad"] for it, p, ok in filas if ok))
    lineas = []
    for it, p, ok in filas:
        vol = tramo if ok else 0.0
        desc = descuento_para(conn, segmento, it["sku"], volumen=vol)
        unitario, limitado = calcular_unitario(p["precio_cop"], p["costo_promedio_cop"], desc, margen)
        lineas.append(Linea(it["sku"], it["cantidad"], p["precio_cop"], unitario, desc, limitado, vol))
    vigencia = (datetime.now(timezone.utc) + timedelta(days=cfg.vigencia_dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    total = sum(l.subtotal for l in lineas)
    if total > TOTAL_MAXIMO or any(l.precio_unitario > TOTAL_MAXIMO for l in lineas):
        raise TotalFueraDeRango("El total de la cotización supera el máximo permitido. Divida el pedido o hable con un asesor.")
    return lineas, total, vigencia
