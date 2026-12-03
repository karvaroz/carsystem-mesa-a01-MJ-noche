"""Productos por gerencia: alta y consulta de un producto con su inventario, sus vehículos y su proveedor (DESIGN-PROD-01).

Costo y proveedor solo salen por aquí: el catálogo y Existencias no los incluyen. El dinero son pesos enteros con IVA
incluido, tanto en el costo como en el precio; el sistema nunca suma el IVA."""
import unicodedata
from contextlib import contextmanager
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, field_validator, model_validator

from app.agente.montos import extraer
from app.api.negocio import Estricto
from app.auth.seguridad import requiere_rol
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api", tags=["productos"])
gerencia = requiere_rol("gerencia")


def _nulo_si_vacio(v: str | None) -> str | None:
    """Los modelos recortan los espacios: un texto opcional en blanco se guarda como NULL."""
    return v or None


def _sin_control(v: str | None) -> str | None:
    """Rechaza saltos de línea y caracteres invisibles o de dirección (categorías Cc, Cf, Zl y Zp de Unicode): el texto se copia
    a mensajes y a la auditoría. Los espacios de los extremos ya se recortaron."""
    if v and any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in v):
        raise ValueError("No use saltos de línea ni caracteres de control.")
    return v


class Vehiculo(Estricto):
    marca: str | None = Field(None, max_length=40)
    linea: str | None = Field(None, max_length=40)
    anio_desde: int | None = Field(None, ge=1950, le=2030)
    anio_hasta: int | None = Field(None, ge=1950, le=2030)
    motor: str | None = Field(None, max_length=40)
    nota: str | None = Field(None, max_length=120)

    _vacios = field_validator("marca", "linea", "motor", "nota")(_nulo_si_vacio)
    _control = field_validator("marca", "linea", "motor", "nota")(_sin_control)

    @field_validator("linea")
    @classmethod
    def _sin_comodines(cls, v: str | None) -> str | None:
        """El catálogo usa la línea guardada como patrón LIKE: estos caracteres harían coincidir otras líneas."""
        if v and any(c in v for c in "%_\\"):
            raise ValueError("La línea no puede llevar %, _ ni \\.")
        return v

    @model_validator(mode="after")
    def _coherente(self):
        if self.linea and not self.marca:
            raise ValueError("Una línea necesita su marca.")
        if (self.anio_desde is None) != (self.anio_hasta is None):
            raise ValueError("Indique los dos años o ninguno.")
        if self.anio_desde is not None and self.anio_desde > self.anio_hasta:
            raise ValueError("El año inicial no puede ser mayor que el final.")
        return self

    def clave(self) -> tuple:
        """Dos vehículos son el mismo si coinciden marca, línea, años y motor, sin distinguir mayúsculas; la nota no cuenta."""
        minuscula = lambda t: t.lower() if t else None
        return (minuscula(self.marca), minuscula(self.linea), self.anio_desde, self.anio_hasta, minuscula(self.motor))

    @property
    def requiere_asesor(self) -> bool:
        return not (self.marca and self.linea and self.anio_desde and self.anio_hasta)


class ProductoCambio(Estricto):
    """Todo el formulario salvo el SKU y el precio de lista, que se cambia en Precios y reglas."""
    nombre: str = Field(min_length=3, max_length=80)
    categoria: Literal["Frenos", "Motor", "Suspensión", "Eléctrico", "Refrigeración", "Filtros"]
    marca: str = Field(min_length=2, max_length=40)
    referencia_fabricante: str = Field(min_length=2, max_length=40)
    especificacion: str | None = Field(None, max_length=200)
    garantia_meses: int = Field(ge=0, le=120)
    proveedor: str = Field(min_length=2, max_length=80)
    costo_promedio_cop: int = Field(ge=1, le=50_000_000)
    ubicacion: str = Field(min_length=2, max_length=40)
    stock_minimo: int = Field(ge=0, le=10_000)
    tiempo_reposicion_dias: int = Field(ge=1, le=365)
    vehiculos: list[Vehiculo] = Field(min_length=1, max_length=50)

    _vacios = field_validator("especificacion")(_nulo_si_vacio)
    _control = field_validator("nombre", "marca", "referencia_fabricante", "especificacion", "proveedor", "ubicacion")(_sin_control)

    @field_validator("nombre")
    @classmethod
    def _sin_montos(cls, v: str) -> str:
        """El nombre se copia al texto oficial de WhatsApp y a la instrucción de la IA: una cifra de dinero ahí se
        confundiría con un precio, y la revisión del agente reemplaza toda respuesta que repita un porcentaje no oficial.
        Usa ese mismo detector."""
        if extraer(v):
            raise ValueError("No escriba precios, porcentajes ni cifras grandes en el nombre.")
        return v

    @field_validator("vehiculos")
    @classmethod
    def _sin_repetidos(cls, v: list[Vehiculo]) -> list[Vehiculo]:
        if len({x.clave() for x in v}) != len(v):
            raise ValueError("Hay vehículos repetidos.")
        return v


class ProductoNuevo(ProductoCambio):
    sku: str = Field(pattern=r"^[A-Z]{2}-[0-9]{3}$")
    precio_cop: int = Field(ge=1, le=50_000_000)


def texto_compatibilidad(vehiculos: list[Vehiculo]) -> str:
    """Texto que exige la base (compatibilidad_texto): «Mazda 3 (2014–2019); Renault; Varios modelos»."""
    partes: list[str] = []
    for v in vehiculos:
        if not v.marca:
            texto = "Varios modelos"
        else:
            texto = f"{v.marca} {v.linea}" if v.linea else v.marca
            if v.anio_desde is not None:
                texto += f" ({v.anio_desde}–{v.anio_hasta})"
        if texto not in partes:
            partes.append(texto)
    return "; ".join(partes)


def _normalizar(conn, vehiculos: list[Vehiculo], sku: str) -> list[Vehiculo]:
    """Usa la escritura que ya existe de la marca y de la línea («mazda» no crea una segunda Mazda en el buscador).
    Primero cuentan las filas de la base de otros SKU y luego las anteriores de la misma solicitud. Las filas de este SKU
    no cuentan: una edición las reemplaza, y así también permite corregir las mayúsculas.

    Una marca sin línea solo se acepta si esa marca ya tiene alguna línea, en la base o en la misma solicitud: el
    selector público solo muestra marcas con línea. Las filas guardadas de este SKU no cuentan para eso, porque una
    edición las reemplaza."""
    marcas: dict[str, str] = {}
    lineas: dict[tuple[str, str], str] = {}
    con_linea: set[str] = set()
    for f in conn.execute("SELECT marca_vehiculo, linea FROM compatibilidades WHERE marca_vehiculo IS NOT NULL AND sku <> ?"
                          " ORDER BY compatibilidad_id", (sku,)).fetchall():
        m = f["marca_vehiculo"].lower()
        marcas.setdefault(m, f["marca_vehiculo"])
        if f["linea"]:
            lineas.setdefault((m, f["linea"].lower()), f["linea"])
            con_linea.add(m)
    con_linea |= {v.marca.lower() for v in vehiculos if v.marca and v.linea}
    resultado = []
    for v in vehiculos:
        marca, linea = v.marca, v.linea
        if marca:
            m = marca.lower()
            marca = marcas.setdefault(m, marca)
            if linea:
                linea = lineas.setdefault((m, linea.lower()), linea)
            elif m not in con_linea:
                raise HTTPException(422, f"Agregue al menos una línea de {marca}.")
        resultado.append(v.model_copy(update={"marca": marca, "linea": linea}))
    return resultado


def _proveedor(conn, nombre: str) -> tuple[int, str]:
    """Id y nombre guardado del proveedor, sin distinguir mayúsculas; si no existe, lo crea. Quien llama ya tiene el bloqueo global de
    escritura, así que dos altas simultáneas del mismo nombre no lo duplican."""
    f = conn.execute("SELECT proveedor_id, nombre FROM proveedores WHERE lower(nombre) = lower(?) ORDER BY proveedor_id LIMIT 1",
                     (nombre,)).fetchone()
    if f:
        return f["proveedor_id"], f["nombre"]
    return conn.execute("INSERT INTO proveedores (nombre) VALUES (?) RETURNING proveedor_id", (nombre,)).fetchone()["proveedor_id"], nombre


def _pesos(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _exigir_margen(conn, sku: str, precio_cop: int) -> None:
    """El trigger de la base revisa el precio al actualizarlo, no al insertarlo: esta comparación es obligatoria.
    Va después de guardar las existencias y dentro de la transacción, para que el 409 deshaga todo."""
    minimo = conn.execute("SELECT precio_minimo(?)", (sku,)).fetchone()[0]
    if minimo is not None and precio_cop < minimo:
        raise HTTPException(409, f"El precio queda por debajo del mínimo permitido: ${_pesos(minimo)}.")


@contextmanager
def _sin_duplicados(sku: str | None = None):
    """Va por fuera de transaccion(): la base ya deshizo todo. Las restricciones únicas, y no una consulta previa,
    cubren también dos envíos simultáneos. «sku» es el que se intentó crear: la base no lo incluye en el error
    (el rol de la API no ve el detalle de la llave)."""
    try:
        yield
    except psycopg.errors.UniqueViolation as e:
        restriccion = e.diag.constraint_name
        if restriccion == "productos_pkey":
            raise HTTPException(409, f"Ya existe el SKU {sku}" if sku else "Ya existe ese SKU") from None
        if restriccion == "productos_referencia_fabricante_key":
            raise HTTPException(409, "Otra referencia ya usa ese código de fabricante") from None
        raise


def _insertar_vehiculos(conn, sku: str, vehiculos: list[Vehiculo]) -> None:
    for v in vehiculos:
        conn.execute(
            "INSERT INTO compatibilidades (sku, marca_vehiculo, linea, anio_desde, anio_hasta, motor, nota, requiere_asesor)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (sku, v.marca, v.linea, v.anio_desde, v.anio_hasta, v.motor, v.nota, v.requiere_asesor))


@router.post("/productos", status_code=201)
def crear_producto(datos: ProductoNuevo, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Proveedor (si es nuevo), producto, existencias y vehículos, todo o nada. Las existencias quedan en 0:
    las unidades se registran como una entrada en Existencias."""
    t = ahora()
    # inmediata=True: el bloqueo global evita que dos altas simultáneas dupliquen un proveedor o la escritura de una marca.
    with _sin_duplicados(datos.sku), transaccion(conn, inmediata=True, usuario_id=u["id"]):
        vehiculos = _normalizar(conn, datos.vehiculos, datos.sku)
        proveedor_id, proveedor = _proveedor(conn, datos.proveedor)
        texto = texto_compatibilidad(vehiculos)
        conn.execute(
            "INSERT INTO productos (sku, nombre, categoria, precio_cop, marca, referencia_fabricante, compatibilidad_texto,"
            " especificacion, garantia_meses, proveedor_id, actualizado_en, actualizado_por) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datos.sku, datos.nombre, datos.categoria, datos.precio_cop, datos.marca, datos.referencia_fabricante, texto,
             datos.especificacion, datos.garantia_meses, proveedor_id, t, u["id"]))
        conn.execute(
            "INSERT INTO existencias (sku, ubicacion, stock_minimo, tiempo_reposicion_dias, costo_promedio_cop, actualizado_en,"
            " actualizado_por) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (datos.sku, datos.ubicacion, datos.stock_minimo, datos.tiempo_reposicion_dias, datos.costo_promedio_cop, t, u["id"]))
        _insertar_vehiculos(conn, datos.sku, vehiculos)
        _exigir_margen(conn, datos.sku, datos.precio_cop)
        auditar(conn, u["id"], "crear_producto", "productos", datos.sku, None,
                {"nombre": datos.nombre, "categoria": datos.categoria, "marca": datos.marca, "precio_cop": datos.precio_cop,
                 "costo_promedio_cop": datos.costo_promedio_cop, "proveedor": proveedor, "compatibilidad_texto": texto})
    return {"sku": datos.sku}


_CAMPOS_PRODUCTO = ("nombre", "categoria", "marca", "referencia_fabricante", "especificacion", "garantia_meses")
_CAMPOS_EXISTENCIAS = ("ubicacion", "stock_minimo", "tiempo_reposicion_dias", "costo_promedio_cop")
_VEHICULO = ("marca", "linea", "anio_desde", "anio_hasta", "motor", "nota")


def _describir(v) -> str:
    """«Mazda 3 (2014–2019) · motor 1.8 · nota Solo sedán»: marca, línea y años primero, luego motor y nota."""
    d = v if isinstance(v, dict) else {c: getattr(v, c) for c in _VEHICULO}
    texto = texto_compatibilidad([Vehiculo.model_construct(**d)])
    if d["motor"]:
        texto += f" · motor {d['motor']}"
    if d["nota"]:
        texto += f" · nota {d['nota']}"
    return texto


@router.put("/productos/{sku}")
def editar_producto(sku: str, datos: ProductoCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Guarda solo lo que cambió y deja una sola entrada de auditoría (cambiar_producto); sin cambios no escribe nada.
    El SKU y el precio de lista no se editan aquí. Todo o nada, con el mismo bloqueo global que el alta."""
    t = ahora()
    with _sin_duplicados(), transaccion(conn, inmediata=True, usuario_id=u["id"]):
        actual = conn.execute(
            "SELECT p.nombre, p.categoria, p.marca, p.referencia_fabricante, p.especificacion, p.garantia_meses,"
            " p.proveedor_id, pr.nombre AS proveedor, p.precio_cop, p.compatibilidad_texto, e.ubicacion, e.stock_minimo,"
            " e.tiempo_reposicion_dias, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku"
            " JOIN proveedores pr ON pr.proveedor_id = p.proveedor_id WHERE p.sku = ? FOR UPDATE OF p", (sku,)).fetchone()
        if actual is None:
            raise HTTPException(404, "Referencia no encontrada.")
        antes, despues = {}, {}
        nuevo = datos.model_dump()
        cambios_p = {c: nuevo[c] for c in _CAMPOS_PRODUCTO if nuevo[c] != actual[c]}
        cambios_e = {c: nuevo[c] for c in _CAMPOS_EXISTENCIAS if nuevo[c] != actual[c]}
        proveedor_id, proveedor = _proveedor(conn, datos.proveedor)
        if proveedor_id != actual["proveedor_id"]:
            cambios_p["proveedor_id"] = proveedor_id
            antes["proveedor"], despues["proveedor"] = actual["proveedor"], proveedor

        # Vehículos: la lista enviada es la final. Las filas iguales (con la nota) no se tocan.
        guardados = [dict(f) for f in conn.execute(
            "SELECT compatibilidad_id, marca_vehiculo AS marca, linea, anio_desde, anio_hasta, motor, nota FROM compatibilidades"
            " WHERE sku = ? ORDER BY compatibilidad_id", (sku,)).fetchall()]
        finales = _normalizar(conn, datos.vehiculos, sku)
        nuevos = []
        sobran = list(guardados)
        for v in finales:
            fila_v = {c: getattr(v, c) for c in _VEHICULO}
            igual = next((g for g in sobran if all(g[c] == fila_v[c] for c in _VEHICULO)), None)
            if igual:
                sobran.remove(igual)
            else:
                nuevos.append(v)
        if sobran or nuevos:
            texto = texto_compatibilidad(finales)
            # Una corrección de motor o nota no cambia el texto: se compara con el que daban las filas guardadas, no con
            # el guardado (los datos del expediente se escribieron a mano).
            if texto != texto_compatibilidad([Vehiculo.model_construct(**{c: g[c] for c in _VEHICULO}) for g in guardados]):
                cambios_p["compatibilidad_texto"] = texto
            for g in sobran:
                conn.execute("DELETE FROM compatibilidades WHERE compatibilidad_id = ?", (g["compatibilidad_id"],))
            _insertar_vehiculos(conn, sku, nuevos)
            # Solo en «despues» y como texto: la página de auditoría muestra cada valor como cadena y omite la clave
            # cuando el anterior y el nuevo se ven igual.
            if sobran:
                despues["vehiculos_quitados"] = "; ".join(_describir(g) for g in sobran)
            if nuevos:
                despues["vehiculos_agregados"] = "; ".join(_describir(v) for v in nuevos)

        for tabla, cambios in (("productos", cambios_p), ("existencias", cambios_e)):
            if cambios:
                conn.execute(f"UPDATE {tabla} SET {', '.join(c + ' = ?' for c in cambios)}, actualizado_en = ?, actualizado_por = ?"
                             " WHERE sku = ?", (*cambios.values(), t, u["id"], sku))
        if "costo_promedio_cop" in cambios_e:
            _exigir_margen(conn, sku, actual["precio_cop"])
        for c, v in (cambios_p | cambios_e).items():
            if c != "proveedor_id":
                antes[c], despues[c] = actual[c], v
        if antes or despues:
            auditar(conn, u["id"], "cambiar_producto", "productos", sku, antes, despues)
    return {"sku": sku}


@router.get("/productos/{sku}")
def detalle_producto(sku: str, conn=Depends(obtener_conn), u=Depends(gerencia)):
    p = conn.execute(
        "SELECT p.sku, p.nombre, p.categoria, p.marca, p.referencia_fabricante, p.especificacion, p.garantia_meses,"
        " pr.nombre AS proveedor, e.costo_promedio_cop, p.precio_cop, e.ubicacion, e.stock_minimo, e.tiempo_reposicion_dias"
        " FROM productos p JOIN existencias e ON e.sku = p.sku JOIN proveedores pr ON pr.proveedor_id = p.proveedor_id"
        " WHERE p.sku = ?", (sku,)).fetchone()
    if p is None:
        raise HTTPException(404, "Referencia no encontrada.")
    vehiculos = filas(conn.execute(
        "SELECT marca_vehiculo AS marca, linea, anio_desde, anio_hasta, motor, nota FROM compatibilidades WHERE sku = ?"
        " ORDER BY compatibilidad_id", (sku,)).fetchall())
    return {**dict(p), "vehiculos": vehiculos}


@router.get("/proveedores")
def proveedores(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return [f["nombre"] for f in conn.execute("SELECT nombre FROM proveedores ORDER BY lower(nombre), nombre").fetchall()]
