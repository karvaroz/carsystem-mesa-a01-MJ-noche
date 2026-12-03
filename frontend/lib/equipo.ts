// Personal, áreas, herramientas y etapas del proceso (Gerencia › Equipo y Gerencia › Proceso).
export const AREAS = ["Administración", "Comercial", "Gerencia", "Mercadeo", "Operaciones"] as const
export const NIVELES = ["Propietaria", "Administradora", "Edición", "Consulta", "Compartido", "Ocasional"] as const
export const TIPOS_HERRAMIENTA = ["Equipo", "Software", "Cuenta", "Registro digital", "Registro en papel"] as const

/** La API envía algunos como 1 y 0: úselos como condición, no los compare con true ni false. */
export type Logico = boolean | number

/** Fila de GET /api/empleados */
export type Persona = {
  /** Código, como E04: no se muestra donde se espera un nombre */
  id: string
  nombre: string
  cargo: string
  area: string
  jefe_id: string | null
  jefe: string | null
  anios: number | null
  externo: Logico
  activo: Logico
}
type Quien = { id: string; nombre: string; activo: Logico }
export type Area = { area: string; responsabilidad: string; personas: number }
export type Herramienta = { id: number; nombre: string; tipo: string; es_personal: Logico | null; riesgo: string | null; usan: Quien[]; acceso: (Quien & { nivel: string })[] }
export type Etapa = { etapa: number; nombre: string; participa_cliente: Logico; responsables: (Quien & { via_grupo: Logico })[]; version: string }

export const conEstado = (p: { nombre: string; activo: Logico }): string => (p.activo ? p.nombre : `${p.nombre} (Inactivo)`)

export const antiguedad = (anios: number | null): string =>
  anios === null ? "Sin dato" : anios < 1 ? "Menos de un año" : anios === 1 ? "1 año" : `${anios} años`

/** Activos que pueden ser jefes de `id` (null: una persona nueva): ni esa persona ni quien dependa de ella, a ningún nivel. */
export function jefesPosibles<T extends Pick<Persona, "id" | "jefe_id" | "activo">>(personas: T[], id: string | null): T[] {
  const jefeDe = new Map(personas.map((p) => [p.id, p.jefe_id]))
  function depende(de: string): boolean {
    const vistos = new Set<string>() // si los datos tienen un círculo, también termina
    for (let x: string | null = de; x && !vistos.has(x); x = jefeDe.get(x) ?? null) {
      if (x === id) return true
      vistos.add(x)
    }
    return false
  }
  return personas.filter((p) => p.activo && !depende(p.id))
}

/** Lista nueva con el elemento movido; igual si `hacia` queda por fuera. */
export function mover<T>(lista: T[], desde: number, hacia: number): T[] {
  const nueva = [...lista]
  if (hacia >= 0 && hacia < lista.length) nueva.splice(hacia, 0, ...nueva.splice(desde, 1))
  return nueva
}

const sinTildes = (t: string) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
export type FiltroEstado = "activos" | "inactivos" | "todos"
export function filtrar<T extends Pick<Persona, "nombre" | "cargo" | "activo">>(personas: T[], texto: string, estado: FiltroEstado): T[] {
  const q = sinTildes(texto.trim())
  return personas.filter((p) => (estado === "todos" || !!p.activo === (estado === "activos")) && sinTildes(`${p.nombre} ${p.cargo}`).includes(q))
}

/** Fila de un formulario que apunta a una herramienta o a una persona. Sin `nombre` es nueva y se elige de una lista. */
export type Fila = { clave: number; id: string; nombre?: string }
let ultimaClave = 0
/** Identifica una fila en pantalla aunque se mueva o aún no diga nada. */
export const nuevaClave = () => ++ultimaClave

/** Lo que se puede elegir en una fila: lo que no está en otra. */
export const opciones = <T extends { id: string | number }>(todas: T[], filas: Fila[], fila: Fila): T[] =>
  todas.filter((x) => !filas.some((f) => f.clave !== fila.clave && f.id === String(x.id)))

/** GET /api/empleados/{id} */
export type Detalle = {
  id: string; nombre: string; cargo: string; area: string; desde: number | null; reporta_a: string | null; externo: Logico; horas_semana: number | null
  responsabilidades: string[]; herramientas: { id: number; nombre: string; detalle: string | null }[]; accesos: { id: number; nombre: string; nivel: string }[]
  activo: Logico; version: string
}
/** Lo que se escribe en el formulario de una persona */
export type Datos = {
  nombre: string; cargo: string; area: string; desde: string; reporta_a: string; externo: boolean; horas_semana: string; activo: boolean
  responsabilidades: { clave: number; texto: string }[]; herramientas: (Fila & { detalle: string })[]; accesos: (Fila & { nivel: string })[]
}

export const NUEVA: Datos = {
  nombre: "", cargo: "", area: "", desde: "", reporta_a: "", externo: false, horas_semana: "", activo: true, responsabilidades: [], herramientas: [], accesos: [],
}

export const aDatos = (d: Detalle): Datos => ({
  nombre: d.nombre, cargo: d.cargo, area: d.area, desde: String(d.desde ?? ""), reporta_a: d.reporta_a ?? "", externo: !!d.externo,
  horas_semana: String(d.horas_semana ?? ""), activo: !!d.activo,
  responsabilidades: d.responsabilidades.map((texto) => ({ clave: nuevaClave(), texto })),
  herramientas: d.herramientas.map((h) => ({ clave: nuevaClave(), id: String(h.id), nombre: h.nombre, detalle: h.detalle ?? "" })),
  accesos: d.accesos.map((a) => ({ clave: nuevaClave(), id: String(a.id), nombre: a.nombre, nivel: a.nivel })),
})

/** Cuerpo de POST /api/empleados. El PUT agrega `activo` y `version`. */
export const aCuerpo = (d: Datos) => ({
  nombre: d.nombre.trim(), cargo: d.cargo.trim(), area: d.area, desde: d.desde ? Number(d.desde) : null, reporta_a: d.reporta_a || null,
  externo: d.externo, horas_semana: d.horas_semana ? Number(d.horas_semana) : null,
  responsabilidades: d.responsabilidades.map((r) => r.texto.trim()),
  herramientas: d.herramientas.map((h) => ({ id: Number(h.id), detalle: h.detalle.trim() || null })),
  accesos: d.accesos.map((a) => ({ id: Number(a.id), nivel: a.nivel })),
})
