// Vehículo de la búsqueda del catálogo y su paso por la dirección (?marca=&linea=&anio=).
// La dirección es una entrada no confiable: solo se acepta lo que la lista de vehículos de la API ofrece.
export type Rango = { anio_desde: number | null; anio_hasta: number | null }
export type Vehiculos = { marca: string; lineas: ({ linea: string } & Rango)[] }[]
export type Vehiculo = { marca: string; linea: string; anio: string }

const ANIO_DESDE = 2000
const ANIO_HASTA = 2026

/** Años que ofrece el selector, del más reciente al más antiguo. Sin línea o sin rango, de 2000 a 2026. */
export function listaAnios(rango?: Rango | null): string[] {
  const hasta = rango?.anio_hasta ?? ANIO_HASTA
  const desde = rango?.anio_desde ?? ANIO_DESDE
  return Array.from({ length: Math.max(0, hasta - desde + 1) }, (_, i) => String(hasta - i))
}

/** Del vehículo pedido en la dirección conserva solo lo que coincide con la lista de la API.
 *  Un valor inválido descarta también los que dependen de él, para que los selectores coincidan con los resultados. */
export function vehiculoValido(vehiculos: Vehiculos, pedido: Vehiculo): Vehiculo {
  const marca = pedido.marca ? vehiculos.find((v) => v.marca === pedido.marca) : undefined
  if (pedido.marca && !marca) return { marca: "", linea: "", anio: "" }
  const linea = marca && pedido.linea ? marca.lineas.find((l) => l.linea === pedido.linea) : undefined
  if (pedido.linea && !linea) return { marca: pedido.marca, linea: "", anio: "" }
  const anio = listaAnios(linea).includes(pedido.anio) ? pedido.anio : ""
  return { marca: pedido.marca, linea: pedido.linea, anio }
}

/** Parte de la dirección (?…) con el vehículo puesto o quitado; el resto (por ejemplo c) se conserva. */
export function busquedaConVehiculo(search: string, v: Vehiculo): string {
  const q = new URLSearchParams(search)
  for (const k of ["marca", "linea", "anio"] as const) {
    if (v[k]) q.set(k, v[k])
    else q.delete(k)
  }
  const s = q.toString()
  return s ? "?" + s : ""
}

export const mismoVehiculo = (a: Vehiculo, b: Vehiculo) => a.marca === b.marca && a.linea === b.linea && a.anio === b.anio

/** Lista de vehículos de la API: "cargando" mientras llega, "fallo" si no se pudo cargar. */
export type ListaVehiculos = Vehiculos | "cargando" | "fallo"

/** Qué vehículo consultar según lo que dice la dirección. `vehiculo` null = esperar a la lista;
 *  `limpiar` = la dirección trae valores inválidos que conviene quitar (solo con la lista cargada: sin ella se deja intacta). */
export function resolverVehiculo(lista: ListaVehiculos, pedido: Vehiculo): { vehiculo: Vehiculo | null; limpiar: boolean } {
  const vacio = { marca: "", linea: "", anio: "" }
  if (!pedido.marca && !pedido.linea && !pedido.anio) return { vehiculo: vacio, limpiar: false }
  if (lista === "cargando") return { vehiculo: null, limpiar: false }
  // Sin lista no hay con qué validar marcas ni líneas; un año suelto sí, porque el selector ofrece un rango fijo.
  if (lista === "fallo") return { vehiculo: pedido.marca || pedido.linea ? vacio : vehiculoValido([], pedido), limpiar: false }
  const vehiculo = vehiculoValido(lista, pedido)
  return { vehiculo, limpiar: !mismoVehiculo(vehiculo, pedido) }
}
