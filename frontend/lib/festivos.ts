// Festivos (Gerencia › Proveedores y festivos): días 'AAAA-MM-DD', sin hora ni zona horaria.
export type Festivo = { fecha: string; nombre: string; /** 0 si es hoy o ya pasó */ editable: number }

const LARGO = new Intl.DateTimeFormat("es-CO", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })

/** '2026-12-08' → 'martes 8 de diciembre de 2026'. Se lee y se escribe en UTC: en Bogotá no pasa al día anterior. */
export const diaLargo = (fecha: string): string => LARGO.format(new Date(`${fecha}T00:00:00Z`)).replace(",", "")

type ConFecha = { fecha: string }
/** Los que aún se pueden cambiar, del más cercano al más lejano. */
export const proximos = <T extends ConFecha>(lista: T[], hoy: string): T[] =>
  lista.filter((f) => f.fecha > hoy).sort((a, b) => (a.fecha < b.fecha ? -1 : 1))

/** El de hoy y los que pasaron, del más reciente al más antiguo. */
export const pasados = <T extends ConFecha>(lista: T[], hoy: string): T[] =>
  lista.filter((f) => f.fecha <= hoy).sort((a, b) => (a.fecha < b.fecha ? 1 : -1))
