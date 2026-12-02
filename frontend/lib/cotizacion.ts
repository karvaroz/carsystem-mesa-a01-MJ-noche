"use client"

// Cesta de cotización del visitante. Se guarda en localStorage solo como comodidad;
// si el navegador no lo permite, la cesta funciona en memoria durante la visita.
import { useSyncExternalStore } from "react"

export type ItemCesta = { sku: string; producto: string; precio_cop: number; cantidad: number }
export const MAX_ITEMS = 5 // la API acepta hasta 5 referencias por solicitud

const CLAVE = "carsystem_cotizacion"
const VACIA: ItemCesta[] = []
let memoria: ItemCesta[] = VACIA
const oyentes = new Set<() => void>()
let iniciada = false

function leer(): ItemCesta[] {
  if (!iniciada) {
    iniciada = true
    try {
      const guardada = JSON.parse(localStorage.getItem(CLAVE) ?? "[]")
      if (Array.isArray(guardada)) memoria = guardada.slice(0, MAX_ITEMS)
    } catch {
      memoria = VACIA
    }
  }
  return memoria
}

function guardar(items: ItemCesta[]) {
  memoria = items
  try {
    localStorage.setItem(CLAVE, JSON.stringify(items))
  } catch {
    // sin almacenamiento: queda en memoria
  }
  oyentes.forEach((o) => o())
}

export function agregar(item: Omit<ItemCesta, "cantidad">): "agregado" | "sumado" | "lleno" {
  const actual = leer()
  const existente = actual.find((i) => i.sku === item.sku)
  if (existente) {
    guardar(actual.map((i) => (i.sku === item.sku ? { ...i, cantidad: Math.min(50, i.cantidad + 1) } : i)))
    return "sumado"
  }
  if (actual.length >= MAX_ITEMS) return "lleno"
  guardar([...actual, { ...item, cantidad: 1 }])
  return "agregado"
}

export function cambiarCantidad(sku: string, cantidad: number) {
  guardar(leer().map((i) => (i.sku === sku ? { ...i, cantidad: Math.max(1, Math.min(50, cantidad)) } : i)))
}

export function quitar(sku: string) {
  guardar(leer().filter((i) => i.sku !== sku))
}

export function vaciar() {
  guardar(VACIA)
}

// Código del enlace de campaña (?c=…): se recuerda durante la visita, porque el cliente puede llegar al
// formulario por el encabezado u otra página sin el código en la dirección.
const CLAVE_CAMPANA = "carsystem_campana"
let campanaEnMemoria: string | null = null

export function recordarCampana(codigo: string) {
  campanaEnMemoria = codigo
  try {
    sessionStorage.setItem(CLAVE_CAMPANA, codigo)
  } catch {
    // sin almacenamiento: queda en memoria
  }
}

export function campanaRecordada(): string | null {
  try {
    return campanaEnMemoria ?? sessionStorage.getItem(CLAVE_CAMPANA)
  } catch {
    return campanaEnMemoria
  }
}

export function useCesta(): ItemCesta[] {
  return useSyncExternalStore(
    (o) => {
      oyentes.add(o)
      return () => oyentes.delete(o)
    },
    leer,
    () => VACIA
  )
}
