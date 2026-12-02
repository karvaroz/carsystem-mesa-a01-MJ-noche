"""Código público de cotización COT-XXXXX: no adivinable, legible en voz alta y fácil de dictar."""
import re
import secrets

# Sin 0/O ni 1/I/L para evitar confusiones al copiarlo o dictarlo (sigue cumpliendo ^COT-[A-Z0-9]{5}$).
ALFABETO = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
FORMATO = re.compile(r"^COT-[A-Z0-9]{5}$")
_EN_TEXTO = re.compile(r"\bCOT-([A-Z0-9]{5})\b", re.IGNORECASE)


def nuevo() -> str:
    return "COT-" + "".join(secrets.choice(ALFABETO) for _ in range(5))


def buscar(texto: str) -> str | None:
    """Primer código COT-XXXXX del texto, en mayúsculas, o None."""
    m = _EN_TEXTO.search(texto or "")
    return f"COT-{m.group(1).upper()}" if m else None
