"""Revisión de montos del agente de WhatsApp (automatizacion_ia_make.md §5.3).

Toda cifra de dinero o porcentaje que el agente escriba debe ser un valor oficial devuelto por la API
para esa cotización. Si aparece otra, la respuesta se reemplaza por el resumen oficial.

Reconoce: $1.234 · $ 1.234.000 · 1.234.000 · 128000 · 128.000 COP · 59 mil · 1,2 millones · 15 % · 2,5%.
No cuenta como dinero: cantidades pequeñas ("3 filtros"), años (2016) ni referencias (FR-101).
"""
import re
from dataclasses import dataclass

_PCT = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{1,2})?)\s*%")
_MILLONES = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{1,3})?)\s*(?:millones|millón|millon|mill\.?)\b", re.IGNORECASE)
_MIL = re.compile(r"(?<![\w.,])(\d{1,3}(?:[.,]\d{1,3})?)\s*(?:mil|k)\b", re.IGNORECASE)
# $ opcional; número con separadores de miles (1.234.000) o entero simple
_DINERO = re.compile(r"(\$\s*)?(?<![\w.,-])(\d{1,3}(?:\.\d{3})+|\d+)(?![\w%]|[.,]\d)(\s*(?:cop|pesos)\b)?", re.IGNORECASE)


@dataclass(frozen=True)
class Monto:
    valor: float
    tipo: str  # "dinero" | "porcentaje"
    texto: str


def _numero(s: str) -> float:
    """'1,2' → 1.2 ; '1.234.000' → 1234000 ; '2.5' → 2.5"""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):
        return float(s.replace(".", ""))
    return float(s.replace(",", "."))


def extraer(texto: str) -> list[Monto]:
    encontrados: list[Monto] = []
    ocupado: list[tuple[int, int]] = []

    def libre(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in ocupado)

    for m in _PCT.finditer(texto):
        encontrados.append(Monto(_numero(m.group(1)), "porcentaje", m.group(0)))
        ocupado.append(m.span())
    for m in _MILLONES.finditer(texto):
        if libre(*m.span()):
            encontrados.append(Monto(round(_numero(m.group(1)) * 1_000_000), "dinero", m.group(0)))
            ocupado.append(m.span())
    for m in _MIL.finditer(texto):
        if libre(*m.span()):
            encontrados.append(Monto(round(_numero(m.group(1)) * 1_000), "dinero", m.group(0)))
            ocupado.append(m.span())
    for m in _DINERO.finditer(texto):
        if not libre(*m.span()):
            continue
        signo, numero, moneda = m.group(1), m.group(2), m.group(3)
        valor = _numero(numero)
        con_marca = bool(signo or moneda or "." in numero)
        es_anio = 1900 <= valor <= 2099 and len(numero) == 4 and not con_marca
        # Sin marca de moneda solo cuenta como dinero un entero de 5 cifras o más (128000)
        if con_marca or (valor >= 10_000 and not es_anio):
            encontrados.append(Monto(valor, "dinero", m.group(0).strip()))
            ocupado.append(m.span())
    return encontrados


def no_oficiales(texto: str, dinero_oficial: set[int], pct_oficial: set[float]) -> list[Monto]:
    """Montos del texto que no están en los valores oficiales de la cotización."""
    malos = []
    for m in extraer(texto):
        if m.tipo == "dinero" and int(round(m.valor)) not in dinero_oficial:
            malos.append(m)
        elif m.tipo == "porcentaje" and not any(abs(m.valor - p) < 0.01 for p in pct_oficial):
            malos.append(m)
    return malos
