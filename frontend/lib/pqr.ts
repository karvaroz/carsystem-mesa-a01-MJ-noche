// Peticiones, quejas, reclamos y garantías (PQR): la fila de GET /api/pqr y cómo se lee en pantalla.
export const TIPOS = ["Petición", "Queja", "Reclamo", "Garantía"] as const
export const CANALES = ["WhatsApp", "Teléfono", "Mostrador", "Instagram", "Facebook", "Correo", "Web"] as const

export type Pqr = {
  /** null en las históricas: solo se leen */
  id: number | null
  codigo: string
  historica: number
  estado: "Abierta" | "Cerrada"
  tipo: string
  canal: string
  cliente_id: string
  cliente: string
  solicitud_id: number | null
  /** Código COT de la venta */
  venta: string | null
  sku: string | null
  producto: string | null
  descripcion: string
  respuesta: string | null
  /** Código del empleado, como E06 */
  responsable_id: string | null
  responsable: string | null
  /** Día de Bogotá, AAAA-MM-DD */
  fecha: string
  dias_abierta: number | null
  /** En una histórica continuada, el código de la nueva */
  continua_en: string | null
  /** En una nueva, el código de la histórica que continúa */
  continua_a: string | null
  cerrada_en: string | null
  cerrada_por: string | null
}

export const diasAbierta = (n: number): string => (n === 0 ? "Desde hoy" : n === 1 ? "Hace 1 día" : `Hace ${n} días`)

/** Una histórica continuada conserva su estado «Abierta», pero el caso sigue en la nueva. */
export const situacion = (p: Pick<Pqr, "estado" | "continua_en">): { tono: "alerta" | "ok" | "neutro"; texto: string } =>
  p.continua_en ? { tono: "neutro", texto: `Continúa en ${p.continua_en}` }
    : p.estado === "Abierta" ? { tono: "alerta", texto: "Abierta" } : { tono: "ok", texto: "Cerrada" }
