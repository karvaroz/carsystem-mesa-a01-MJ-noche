// Lo que encontró el diagnóstico en los datos (Gerencia › Diagnóstico).
import type { Logico } from "@/lib/equipo"

/** Fila de GET /api/calidad-datos. Está resuelto si tiene fecha. */
export type Problema = {
  id: number; regla: string
  /** Nombre de la persona, el cliente…; null si es de la tabla completa */
  registro: string | null
  detalle: string; resuelto_en: string | null; resuelto_por: string | null; nota: string | null
}
/** Fila de GET /api/testimonios */
export type Entrevista = { id: string; persona: string; cargo: string; activo: Logico; fecha: string; tema: string; evidencias: string[] }

/** La base solo guarda el código. El título sale de los detalles de cada registro. */
export const REGLAS: Record<string, string> = {
  "D-1": "Clientes con actividad antes de su registro",
  "D-2": "Clientes sin fecha de registro",
  "D-3": "Clientes sin ciudad ni zona",
  "D-4": "Horas de respuesta anotadas, no medidas",
  "D-5": "Cotizaciones sin hora de envío del precio",
  "D-6": "Contactos sin asesor",
  "D-7": "PQR abierta sin responsable",
  "D-8": "Contactos fuera de julio a septiembre",
  "D-9": "Publicaciones con un precio que no existe",
  "D-10": "Publicaciones con el mismo texto",
  "D-11": "Campañas con métricas que no se comparan",
  "D-12": "Conteos con la hoja de inventario atrasada",
  "D-13": "Clientes con un origen anotado como canal",
  "D-14": "Accesos a WhatsApp Business que no coinciden",
  "D-15": "Accesos a redes sociales que no coinciden",
  "D-16": "Personas con el buzón de ventas que no coinciden",
}
export const tituloRegla = (regla: string): string => REGLAS[regla] ?? regla

export const textoPendientes = (pendientes: number, total: number): string => `${pendientes} ${pendientes === 1 ? "pendiente" : "pendientes"} de ${total}`

export type FiltroProblemas = "pendientes" | "resueltos" | "todos"
export type GrupoProblemas = { regla: string; titulo: string; pendientes: number; total: number; filas: Problema[] }

/** Un grupo por regla, en el orden de su número y las desconocidas al final. Las cuentas son de toda la regla, no del filtro. */
export function agrupar(problemas: Problema[], filtro: FiltroProblemas): GrupoProblemas[] {
  return [...new Set(problemas.map((p) => p.regla))]
    .sort((a, b) => Number(!(a in REGLAS)) - Number(!(b in REGLAS)) || a.localeCompare(b, "es", { numeric: true }))
    .map((regla) => {
      const todas = problemas.filter((p) => p.regla === regla)
      return {
        regla, titulo: tituloRegla(regla), pendientes: todas.filter((p) => !p.resuelto_en).length, total: todas.length,
        filas: todas.filter((p) => filtro === "todos" || !p.resuelto_en === (filtro === "pendientes")),
      }
    })
    .filter((g) => g.filas.length)
}
