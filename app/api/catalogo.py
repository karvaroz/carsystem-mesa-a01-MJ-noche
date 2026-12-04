"""Catálogo público por marca, línea y año (R1-05, R5-03). El cliente ve disponible sí/no, no cantidades."""
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.conexion import filas
from app.deps import obtener_cfg, obtener_conn
from app.reglas.fotos import fotos_de

router = APIRouter(prefix="/api/catalogo", tags=["catálogo"])


def compatibilidades_que_aplican(conn, marca: str | None, linea: str | None, anio: int | None, sku: str | None = None):
    """Filas de compatibilidad que aplican al vehículo. Las filas sin marca (EL-401) o sin línea
    (Renault genérico) aplican siempre, pero marcadas para confirmar con un asesor."""
    # v3: marca_vehiculo o linea NULL = aplica a cualquiera (se confirma con un asesor).
    sql = "SELECT *, marca_vehiculo AS marca FROM compatibilidades WHERE 1 = 1"
    params: list = []
    if sku:
        sql += " AND sku = ?"
        params.append(sku)
    if marca:
        sql += " AND (marca_vehiculo IS NULL OR lower(marca_vehiculo) = lower(?))"
        params.append(marca.strip())
    if linea:
        sql += " AND (linea IS NULL OR lower(linea) LIKE lower(?) || '%' OR lower(?) LIKE lower(linea) || '%')"
        params += [linea.strip(), linea.strip()]
    if anio:
        sql += " AND (anio_desde IS NULL OR anio_desde <= ?) AND (anio_hasta IS NULL OR anio_hasta >= ?)"
        params += [anio, anio]
    return filas(conn.execute(sql, params).fetchall())


def productos_publicos(conn, skus: list[str] | None, q: str | None):
    sql = (
        "SELECT p.sku, p.nombre AS producto, p.categoria, p.precio_cop, p.marca AS marca_repuesto, p.garantia_meses,"
        " COALESCE(s.disponible, 0) > 0 AS disponible FROM productos p LEFT JOIN disponible_actual s ON s.sku = p.sku WHERE 1 = 1"
    )
    params: list = []
    if skus is not None:
        if not skus:
            return []
        sql += f" AND p.sku IN ({', '.join('?' for _ in skus)})"
        params += skus
    if q:
        sql += " AND (lower(p.nombre) LIKE '%' || lower(?) || '%' OR lower(p.categoria) LIKE '%' || lower(?) || '%')"
        params += [q, q]
    return filas(conn.execute(sql + " ORDER BY p.sku", params).fetchall())


@router.get("")
def buscar(
    marca: str | None = Query(None, max_length=40),
    linea: str | None = Query(None, max_length=40),
    anio: int | None = Query(None, ge=1950, le=2030),
    q: str | None = Query(None, max_length=60),
    conn=Depends(obtener_conn),
    cfg=Depends(obtener_cfg),
):
    vehiculo = bool(marca or linea or anio)
    compat = compatibilidades_que_aplican(conn, marca, linea, anio) if vehiculo else []
    skus = sorted({c["sku"] for c in compat}) if vehiculo else None
    resultado = []
    productos = productos_publicos(conn, skus, q)
    fotos = fotos_de(conn, cfg, "productos", [p["sku"] for p in productos])
    for p in productos:
        p["fotos"] = fotos.get(p["sku"], [])
        filas_sku = [c for c in compat if c["sku"] == p["sku"]]
        p["disponible"] = bool(p["disponible"])
        p["requiere_asesor"] = (not filas_sku or all(c["requiere_asesor"] for c in filas_sku)) if vehiculo else None
        p["notas"] = sorted({c["nota"] for c in filas_sku if c["nota"]})
        resultado.append(p)
    return resultado


@router.get("/vehiculos")
def vehiculos(conn=Depends(obtener_conn)):
    """Marcas, líneas y años de la tabla de compatibilidades, para los selectores del buscador."""
    filas_c = conn.execute(
        "SELECT marca_vehiculo AS marca, linea, MIN(anio_desde) AS desde, MAX(anio_hasta) AS hasta FROM compatibilidades"
        " WHERE marca_vehiculo IS NOT NULL AND linea IS NOT NULL GROUP BY marca_vehiculo, linea"
        " ORDER BY marca_vehiculo, linea").fetchall()
    marcas: dict[str, list] = {}
    for f in filas_c:
        marcas.setdefault(f["marca"], []).append({"linea": f["linea"], "anio_desde": f["desde"], "anio_hasta": f["hasta"]})
    return [{"marca": m, "lineas": ls} for m, ls in marcas.items()]


@router.get("/{sku}")
def ficha(sku: str, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    p = productos_publicos(conn, [sku[:10]], None)
    if not p:
        raise HTTPException(404, "Referencia no encontrada.")
    ficha = p[0]
    ficha.update(filas(conn.execute(
        "SELECT especificacion, referencia_fabricante FROM productos WHERE sku = ?", (ficha["sku"],)).fetchall())[0])
    ficha["disponible"] = bool(ficha["disponible"])
    ficha["fotos"] = fotos_de(conn, cfg, "productos", [ficha["sku"]]).get(ficha["sku"], [])
    ficha["compatibilidades"] = filas(conn.execute(
        "SELECT COALESCE(marca_vehiculo, '') AS marca, COALESCE(linea, '') AS linea, anio_desde, anio_hasta, motor, nota,"
        " requiere_asesor FROM compatibilidades WHERE sku = ? ORDER BY compatibilidad_id",
        (ficha["sku"],)).fetchall())
    return ficha
