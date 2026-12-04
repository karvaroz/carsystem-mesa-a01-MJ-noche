"""Preguntas de producto de WhatsApp (docs/superpowers/specs/2026-12-03-preguntas-de-producto-design.md).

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


def buscar(conn, texto: str, vehiculo: tuple = (None, None, None)) -> list[tuple[dict, str]]:
    """Hasta MAXIMO productos que el mensaje nombra, cada uno con su línea de texto. `vehiculo` (marca, línea, año)
    es el de la cotización: filtra solo si el mensaje no nombra uno."""
    palabras = _palabras(texto)
    elegidos = _nombrados(palabras, productos_publicos(conn, None, None))
    if not elegidos:
        return []

    nombrado = _vehiculo(conn, palabras)
    marca, linea, anio = nombrado if nombrado[0] else vehiculo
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
    return [(p, f"{p['producto']} ({p['sku']}): {'disponible' if p['disponible'] else 'sin existencias'},"
                f" precio de lista {pesos(p['precio_cop'])}{notas.get(p['sku'], '')}") for p in elegidos[:MAXIMO]]


HORARIO = "Atendemos de lunes a viernes de 7:30 a. m. a 6:00 p. m. y sábados hasta la 1:00 p. m."
# Palabras ya normalizadas (sin tildes y en singular). El orden decide cuando el mensaje trae varias.
_TEMAS = (
    ({"garantia"}, "La garantía depende del producto. Dime qué repuesto es y te digo cuántos meses tiene."),
    ({"horario", "abierto", "abren", "cierran"}, HORARIO),
    ({"asesor", "persona", "humano", "vendedor", "llamar", "llamen"},
     "Para que un asesor te atienda, arma tu cotización en {catalogo} y toca «Seguir por WhatsApp». " + HORARIO),
    ({"vinculada", "vinculado", "estado", "pedido"},
     "Para ver una cotización, escríbeme su código (empieza por COT-). Si no la tienes, arma una en {catalogo}"),
    ({"comprar", "cotizar", "cotizacion", "repuesto", "precio", "venden", "tienen", "catalogo", "disponible"},
     "¡Claro! Manejamos: {categorias}. Dime qué pieza buscas y la marca, línea y año de tu carro."),
    ({"hola", "buena", "bueno", "saludo", "hey"},
     "¡Hola! Soy el asistente de Carsystem. Puedo decirte precios y disponibilidad, garantía y horario. "
     "¿Qué repuesto buscas y para qué carro?"),
)


def tema(conn, texto: str, catalogo: str) -> str | None:
    """Respuesta fija a una consulta que no nombra un producto, o None."""
    palabras = set(_palabras(texto))
    for claves, respuesta in _TEMAS:
        if palabras & claves:
            categorias = sorted({p["categoria"] for p in productos_publicos(conn, None, None)})
            return respuesta.format(catalogo=catalogo, categorias=", ".join(categorias))
    return None


def responder(conn, texto: str, catalogo: str, vehiculo: tuple = (None, None, None)) -> str | None:
    """Lista de los productos que el mensaje nombra, o None si no nombra ninguno."""
    encontrados = buscar(conn, texto, vehiculo)
    if not encontrados:
        return None
    if "garantia" in _palabras(texto):
        encontrados = [(p, f"{linea} · garantía {p['garantia_meses']} meses") for p, linea in encontrados]
    return ("Esto encontré:\n" + "\n".join(f"• {linea}\n  Pídelo aquí: {catalogo}repuesto/?sku={p['sku']}"
                                              for p, linea in encontrados)
            + "\nAl cotizar confirma que le sirva a tu vehículo."
            + f"\nPara tu precio final y comprar, cotiza en {catalogo} y toca «Seguir por WhatsApp».")
