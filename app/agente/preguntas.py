"""Preguntas de producto de un número sin cotización (docs/superpowers/specs/2026-12-03-preguntas-de-producto-design.md).

Sin IA: el mensaje solo se compara en memoria con el catálogo y el texto lo arma la API, con datos que la web ya publica.
"""
import re
import unicodedata

from app.agente.correo_vendedor import pesos
from app.api.catalogo import compatibilidades_que_aplican, productos_publicos

MAXIMO = 5
_VACIAS = {"del", "para", "con"}
_GENERICAS = {"kit"}  # no dicen qué pieza es: necesitan otra palabra del nombre


def _palabras(texto: str) -> list[str]:
    """Sin tildes, en minúsculas y en singular: «Amortiguadores» y «amortiguador» son la misma palabra."""
    plano = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return [_singular(p) for p in re.findall(r"[a-z0-9]+", plano)]


def _singular(p: str) -> str:
    if len(p) > 4 and p.endswith("es") and p[-3] in "dlnr":  # amortiguadores, radiadores
        return p[:-2]
    return p[:-1] if len(p) > 3 and p.endswith("s") else p


def _nombra(palabras: list[str], nombre: str | None) -> bool:
    buscadas = _palabras(nombre or "")
    return bool(buscadas) and any(palabras[i:i + len(buscadas)] == buscadas for i in range(len(palabras)))


def _nombrados(palabras: list[str], productos: list[dict]) -> list[dict]:
    """Productos cuya pieza (primera palabra del nombre) está en el mensaje. De cada pieza salen los que más palabras
    del nombre comparten: «filtro de aceite» es solo el de aceite; «filtros», todos."""
    buscadas = {p for p in palabras if len(p) > 2 and p not in _VACIAS}
    candidatos = []
    for p in productos:
        nombre = _palabras(p["producto"])
        comunes = len(buscadas & set(nombre))
        if nombre[0] not in buscadas or (nombre[0] in _GENERICAS and comunes < 2):
            continue
        # «traseras» no es la pieza delantera que hay en el catálogo.
        if buscadas & {"trasero", "trasera"} and any(n.startswith("delanter") for n in nombre):
            continue
        candidatos.append((nombre[0], comunes, p))
    mejores: dict[str, int] = {}
    for pieza, comunes, _ in candidatos:
        mejores[pieza] = max(mejores.get(pieza, 0), comunes)
    return [p for pieza, comunes, p in candidatos if comunes == mejores[pieza]]


def _vehiculo(conn, palabras: list[str]) -> tuple[str | None, str | None, int | None]:
    """Marca, línea y año que nombra el mensaje, según la tabla de compatibilidades."""
    marca = linea = None
    for f in conn.execute("SELECT DISTINCT marca_vehiculo AS marca, linea FROM compatibilidades"
                          " WHERE marca_vehiculo IS NOT NULL ORDER BY 1, 2").fetchall():
        con_marca = _nombra(palabras, f["marca"])
        if con_marca:
            marca = f["marca"]
        # Una línea solo numérica («3», «2») cuenta si va pegada a su marca: suelta es una cantidad.
        numerica = (f["linea"] or "").isdigit()
        if _nombra(palabras, f"{f['marca']} {f['linea']}" if numerica else f["linea"]):
            marca, linea = f["marca"], f["linea"]
    anio = next((int(p) for p in palabras if re.fullmatch(r"(19|20)\d\d", p)), None)
    return marca, linea, anio


def responder(conn, texto: str, catalogo: str) -> str | None:
    """Texto con hasta MAXIMO productos que el mensaje nombra, o None si no nombra ninguno."""
    palabras = _palabras(texto)
    elegidos = _nombrados(palabras, productos_publicos(conn, None, None))
    if not elegidos:
        return None

    marca, linea, anio = _vehiculo(conn, palabras)
    notas = {}
    if marca:
        compat = compatibilidades_que_aplican(conn, marca, linea, anio)
        for p in elegidos:
            suyas = [c for c in compat if c["sku"] == p["sku"]]
            if suyas:
                # Sin la línea, la compatibilidad con la marca no dice que le sirva a este carro.
                dudosa = linea is None or all(c["requiere_asesor"] for c in suyas)
                notas[p["sku"]] = " · un asesor confirma si le sirve" if dudosa else ""
        elegidos = [p for p in elegidos if p["sku"] in notas]
    if not elegidos:
        return None
    lineas = [f"• {p['producto']} ({p['sku']}): {'disponible' if p['disponible'] else 'sin existencias'},"
              f" precio de lista {pesos(p['precio_cop'])}{notas.get(p['sku'], '')}" for p in elegidos[:MAXIMO]]
    return ("Esto encontré:\n" + "\n".join(lineas)
            + "\nAl cotizar confirma que le sirva a tu vehículo."
            + f"\nPara tu precio final y comprar, cotiza en {catalogo} y toca «Seguir por WhatsApp».")
