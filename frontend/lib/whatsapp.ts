"use client"

// Enlace de WhatsApp del botón flotante. Si el visitante acaba de recibir un precio, abre el chat con el código de esa
// cotización. Se guarda en sessionStorage (solo esta pestaña); si el navegador no lo permite, queda en memoria.
import { useSyncExternalStore } from "react"

const CLAVE = "carsystem_whatsapp"
const PAGINAS = ["/", "/repuesto/", "/solicitud/"]
let memoria: string | null = null
let iniciada = false
const oyentes = new Set<() => void>()

export function enlaceDeCotizacion(): string | null {
  if (!iniciada) {
    iniciada = true
    try {
      memoria = sessionStorage.getItem(CLAVE)
    } catch {
      memoria = null
    }
  }
  return memoria
}

/** Guarda el enlace con código de la última solicitud. Sin enlace (aún no tiene precio) olvida el anterior. */
export function recordarCotizacion(url: string | null | undefined) {
  iniciada = true
  memoria = url || null
  try {
    if (memoria) sessionStorage.setItem(CLAVE, memoria)
    else sessionStorage.removeItem(CLAVE)
  } catch {
    // sin almacenamiento: queda en memoria
  }
  oyentes.forEach((o) => o())
}

/** El enlace de la cotización si es del número actual; si no, un saludo general. Sin número configurado, null. */
export function enlaceWhatsapp(numero: string | null, cotizacion: string | null): string | null {
  if (!numero) return null
  const chat = `https://wa.me/${numero}?text=`
  return cotizacion?.startsWith(chat) ? cotizacion : chat + encodeURIComponent("Hola, quiero cotizar un repuesto")
}

export const esPaginaDeCliente = (ruta: string) => PAGINAS.includes(ruta.endsWith("/") ? ruta : `${ruta}/`)

export function useEnlaceDeCotizacion(): string | null {
  return useSyncExternalStore(
    (o) => {
      oyentes.add(o)
      return () => oyentes.delete(o)
    },
    enlaceDeCotizacion,
    () => null
  )
}
