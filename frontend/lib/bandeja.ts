// Compras confirmadas por WhatsApp en la bandeja. Si falla el correo al vendedor, el equipo las busca aquí (docs/make-paso-a-paso.md, pasos 8 y 9).
import type { SolicitudBandeja } from "@/lib/api"

type Conversacion = Pick<SolicitudBandeja, "estado_conversacion">

export const compraConfirmada = (s: Conversacion) => s.estado_conversacion === "compra_confirmada"

/** Las compras confirmadas primero; dentro de cada grupo se conserva el orden de la API (urgencia y antigüedad). */
export const confirmadasPrimero = <T extends Conversacion>(lista: T[]): T[] =>
  [...lista].sort((a, b) => Number(compraConfirmada(b)) - Number(compraConfirmada(a)))

/** Detalle del indicador «Por cerrar»: avisa de las compras confirmadas aunque esté abierta otra pestaña. */
export const detallePorCerrar = (confirmadas: number) =>
  confirmadas === 0 ? "Con precio, sin resultado"
    : confirmadas === 1 ? "1 compra confirmada por WhatsApp" : `${confirmadas} compras confirmadas por WhatsApp`
