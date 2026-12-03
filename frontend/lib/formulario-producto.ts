// Lógica del formulario de productos sin interfaz: conversión de datos, lugar de los errores, alta sin duplicados y orden de las fotos.
import { numero } from "./producto.mjs"

// Igual que el cuerpo de POST /api/productos (app/api/productos.py).
export type VehiculoApi = { marca: string | null; linea: string | null; anio_desde: number | null; anio_hasta: number | null; motor: string | null; nota: string | null }
export type Detalle = {
  sku: string; nombre: string; categoria: string; marca: string; referencia_fabricante: string; especificacion: string | null; garantia_meses: number
  proveedor: string; costo_promedio_cop: number; precio_cop: number; ubicacion: string; stock_minimo: number; tiempo_reposicion_dias: number
  vehiculos: VehiculoApi[]
}
/** Los campos se guardan como se escriben (texto) y se convierten al enviar. `varios`: fila sin marca, para cualquier vehículo. */
export type Fila = { id: number; varios: boolean } & Record<keyof VehiculoApi, string>
export type Datos = Record<Exclude<keyof Detalle, "vehiculos">, string> & { otroProveedor: boolean; vehiculos: Fila[] }
export type Falla = { campo?: string; texto: string }

export const MAX_VEHICULOS = 50
export const ETIQUETAS: Record<string, string> = {
  sku: "SKU", nombre: "Nombre", categoria: "Categoría", marca: "Marca", referencia_fabricante: "Referencia del fabricante",
  especificacion: "Especificación (opcional)", garantia_meses: "Garantía (meses)", proveedor: "Proveedor",
  costo_promedio_cop: "Costo promedio, IVA incluido ($)", precio_cop: "Precio de lista, IVA incluido ($)",
  ubicacion: "Ubicación", stock_minimo: "Stock mínimo", tiempo_reposicion_dias: "Días de reposición", vehiculos: "Vehículos",
}
export const ETIQUETAS_VEHICULO: Record<keyof VehiculoApi, string> = {
  marca: "Marca", linea: "Línea", anio_desde: "Año desde", anio_hasta: "Año hasta", motor: "Motor (opcional)", nota: "Nota (opcional)",
}
const CAMPOS_VEHICULO = Object.keys(ETIQUETAS_VEHICULO) as (keyof VehiculoApi)[]
/** Mínimo de letras sin contar espacios: el navegador los cuenta y la API los quita. */
const MINIMOS = { nombre: 3, marca: 2, referencia_fabricante: 2, proveedor: 2, ubicacion: 2 } as const

export const filaVacia = (id: number, varios = false): Fila => ({ id, varios, marca: "", linea: "", anio_desde: "", anio_hasta: "", motor: "", nota: "" })
export const tieneDatos = (v: Fila) => CAMPOS_VEHICULO.some((c) => v[c].trim() !== "")
export const nombreDe = (v: Fila) => (v.varios ? "Varios modelos" : `${v.marca.trim()} ${v.linea.trim()}`.trim())
export const NUEVO: Datos = {
  sku: "", nombre: "", categoria: "", marca: "", referencia_fabricante: "", especificacion: "", garantia_meses: "", proveedor: "", otroProveedor: false,
  costo_promedio_cop: "", precio_cop: "", ubicacion: "", stock_minimo: "", tiempo_reposicion_dias: "", vehiculos: [filaVacia(0)],
}

const texto = (v: string | number | null) => (v === null ? "" : String(v))
export const aDatos = (d: Detalle): Datos => ({
  sku: d.sku, nombre: d.nombre, categoria: d.categoria, marca: d.marca, referencia_fabricante: d.referencia_fabricante, especificacion: texto(d.especificacion),
  garantia_meses: texto(d.garantia_meses), proveedor: d.proveedor, otroProveedor: false, costo_promedio_cop: texto(d.costo_promedio_cop),
  precio_cop: texto(d.precio_cop), ubicacion: d.ubicacion, stock_minimo: texto(d.stock_minimo), tiempo_reposicion_dias: texto(d.tiempo_reposicion_dias),
  vehiculos: d.vehiculos.map((v, i) => ({
    id: -i - 1, varios: !v.marca, marca: texto(v.marca), linea: texto(v.linea), anio_desde: texto(v.anio_desde), anio_hasta: texto(v.anio_hasta),
    motor: texto(v.motor), nota: texto(v.nota),
  })),
})

const entero = (v: string) => (v === "" ? null : Number(v))
const opcional = (v: string) => v.trim() || null
/** Cuerpo del PUT: sin SKU ni precio, que no se cambian al editar. */
export const aCuerpo = (f: Datos) => ({
  nombre: f.nombre.trim(), categoria: f.categoria, marca: f.marca.trim(), referencia_fabricante: f.referencia_fabricante.trim(),
  especificacion: opcional(f.especificacion), garantia_meses: Number(f.garantia_meses), proveedor: f.proveedor.trim(),
  costo_promedio_cop: Number(f.costo_promedio_cop), ubicacion: f.ubicacion.trim(), stock_minimo: Number(f.stock_minimo),
  tiempo_reposicion_dias: Number(f.tiempo_reposicion_dias),
  vehiculos: f.vehiculos.map((v): VehiculoApi => ({
    marca: opcional(v.marca), linea: opcional(v.linea), anio_desde: entero(v.anio_desde), anio_hasta: entero(v.anio_hasta), motor: opcional(v.motor), nota: opcional(v.nota),
  })),
})
/** Cuerpo del POST. */
export const aCuerpoNuevo = (f: Datos): Detalle => ({ sku: f.sku, ...aCuerpo(f), precio_cop: Number(f.precio_cop) })

/** Lo que el navegador no revisa: textos hechos de espacios. */
export function fallasPrevias(f: Datos): Falla[] {
  const fallas: Falla[] = Object.entries(MINIMOS).filter(([c, n]) => f[c as keyof typeof MINIMOS].trim().length < n)
    .map(([campo, n]) => ({ campo, texto: `Escriba al menos ${n} caracteres.` }))
  const sinMarca = f.vehiculos.findIndex((v) => !v.varios && !v.marca.trim())
  if (sinMarca >= 0) fallas.push({ campo: `vehiculos.${sinMarca}.marca`, texto: "Escriba la marca del vehículo." })
  return fallas
}

/** «vehiculos.0.linea» → «Vehículo 1 (Mazda 3) · Línea»: la API nombra los campos por su ruta. */
export function lugar(campo: string, f: Datos): string | undefined {
  const [raiz, i, sub] = campo.split(".")
  const fila = raiz === "vehiculos" && i !== undefined ? f.vehiculos[Number(i)] : undefined
  const etiqueta = fila ? `Vehículo ${Number(i) + 1}${nombreDe(fila) && ` (${nombreDe(fila)})`}${sub ? ` · ${ETIQUETAS_VEHICULO[sub as keyof VehiculoApi] ?? sub}` : ""}` : ETIQUETAS[raiz]
  return etiqueta?.replace(" (opcional)", "")
}

/** ¿Es el producto que se envió? Sin distinguir mayúsculas: la API usa la escritura que ya existe de proveedores, marcas y líneas. */
export function mismoProducto(a: Detalle, b: Detalle): boolean {
  const valores = (d: Detalle) => JSON.stringify([
    ...Object.keys(ETIQUETAS).filter((c) => c !== "vehiculos").map((c) => d[c as keyof Detalle]),
    d.vehiculos.map((v) => CAMPOS_VEHICULO.map((c) => v[c])),
  ]).toLowerCase()
  return valores(a) === valores(b)
}

// ---------- Alta sin duplicados ----------

/** Un envío del formulario: lo que se mandó y lo que había escrito. */
export type Intento = { cuerpo: Detalle; datos: Datos }
/** Error con un mensaje escrito para la persona; `causa` es el error original. */
export class ErrorAlta extends Error {
  causa: unknown
  constructor(mensaje: string, causa?: unknown) { super(mensaje); this.causa = causa }
}
const estado = (e: unknown) => (e as { status?: number } | null)?.status

/**
 * Crea el producto una sola vez y devuelve el envío que quedó creado, que puede ser uno anterior.
 * Un POST sin respuesta (red caída o 5xx) pudo crearlo: queda en `sinRespuesta` y antes de otro POST se consulta su SKU.
 * Solo un 404 permite volver a enviar.
 */
export async function crearUnaVez(nuevo: Intento, sinRespuesta: Intento[], api: { leer: (sku: string) => Promise<Detalle>; crear: (c: Detalle) => Promise<unknown> }): Promise<Intento> {
  async function yaCreado(): Promise<Intento | undefined> {
    const ajenos: Intento[] = []
    for (const i of sinRespuesta) {
      let d: Detalle
      try { d = await api.leer(i.cuerpo.sku) } catch (e) {
        if (estado(e) === 404) continue
        throw new ErrorAlta(`No se pudo comprobar si ${i.cuerpo.sku} quedó creado. Intente de nuevo.`, e)
      }
      if (mismoProducto(d, i.cuerpo)) return i
      ajenos.push(i)
    }
    // El SKU es de otro producto: ese envío no pudo crearlo y ya no hay que consultarlo.
    for (const i of ajenos) sinRespuesta.splice(sinRespuesta.indexOf(i), 1)
    if (ajenos.some((i) => i.cuerpo.sku === nuevo.cuerpo.sku)) throw new ErrorAlta(`El SKU ${nuevo.cuerpo.sku} ya es de otro producto. Escriba otro.`)
  }

  const previo = await yaCreado()
  if (previo) return previo
  try {
    await api.crear(nuevo.cuerpo)
    return nuevo
  } catch (e) {
    const s = estado(e)
    if (s === undefined || s >= 500) sinRespuesta.push(nuevo)
    else if (s !== 409) throw e // un 409 puede ser por un envío anterior que terminó tarde
    const creado = await yaCreado()
    if (creado) return creado
    throw e
  }
}

/** Formulario después de reconocer un envío anterior: conserva lo escrito después, salvo el SKU y el precio, que ya no se editan aquí. */
export const trasIntento = (creado: Intento, escrito: Datos): Datos => ({ ...escrito, sku: creado.datos.sku, precio_cop: creado.datos.precio_cop })

/** Qué decir si lo creado no es lo último que se escribió; "" si es lo mismo. */
export function avisoDeIntento(creado: Intento, nuevo: Intento): string {
  if (JSON.stringify(creado.cuerpo) === JSON.stringify(nuevo.cuerpo)) return ""
  const { sku, precio_cop } = creado.cuerpo
  const partes = [`${sku} ya había quedado creado con los datos del envío anterior.`]
  if (sku !== nuevo.cuerpo.sku) partes.push("El SKU no se puede cambiar.")
  if (precio_cop !== nuevo.cuerpo.precio_cop) partes.push(`El precio quedó en $${numero(precio_cop)}: cámbielo en Precios y reglas.`)
  if (JSON.stringify(aCuerpo(creado.datos)) !== JSON.stringify(aCuerpo(nuevo.datos))) partes.push("Guarde los cambios que hizo después.")
  return partes.join(" ")
}

// ---------- Fotos ----------

/**
 * Sube en orden y devuelve las que faltan con su error (null si no se intentó).
 * Sin portada guardada, la primera que sube lo sería: si falla, se detiene para no publicar otra portada.
 * Con portada, una foto que falla no detiene las demás.
 */
export async function subirEnOrden<T>(fotos: T[], hayPortada: boolean, subir: (foto: T, i: number) => Promise<void>): Promise<Map<T, unknown>> {
  const faltan = new Map<T, unknown>()
  for (const [i, foto] of fotos.entries()) {
    try {
      await subir(foto, i)
      hayPortada = true
    } catch (e) {
      faltan.set(foto, e)
      if (!hayPortada) {
        for (const x of fotos.slice(i + 1)) faltan.set(x, null)
        break
      }
    }
  }
  return faltan
}
