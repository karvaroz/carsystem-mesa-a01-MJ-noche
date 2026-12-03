"use client"

// Cesta de cotización del visitante. Se guarda en localStorage solo como comodidad;
// si el navegador no lo permite, la cesta funciona en memoria durante la visita.
import { useSyncExternalStore } from "react"

export type ItemCesta = { sku: string; producto: string; precio_cop: number; cantidad: number }
export const MAX_ITEMS = 5 // la API acepta hasta 5 referencias por solicitud
export const MAX_UNIDADES = 50 // por referencia
/** Unidades válidas de una referencia: entero de 1 a 50. Lo que no es un número finito cuenta como 1. */
export const limitar = (n: number) => (Number.isFinite(n) ? Math.max(1, Math.min(MAX_UNIDADES, Math.trunc(n))) : 1)

/** Si la cantidad pedida pasó del máximo: lo que el cliente tecleó (null si no tecleó) o lo que sumaría a lo que ya hay en la cesta. */
export const pasaDelTope = (tecleada: number | null, antes: number, n: number) =>
  (tecleada != null && Number.isFinite(tecleada) && tecleada > MAX_UNIDADES) || antes + n > MAX_UNIDADES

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

export function agregar(item: Omit<ItemCesta, "cantidad">, cantidad = 1): "agregado" | "sumado" | "lleno" {
  const actual = leer()
  const existente = actual.find((i) => i.sku === item.sku)
  if (existente) {
    guardar(actual.map((i) => (i.sku === item.sku ? { ...i, cantidad: limitar(i.cantidad + cantidad) } : i)))
    return "sumado"
  }
  if (actual.length >= MAX_ITEMS) return "lleno"
  guardar([...actual, { ...item, cantidad: limitar(cantidad) }])
  return "agregado"
}

export function cambiarCantidad(sku: string, cantidad: number) {
  guardar(leer().map((i) => (i.sku === sku ? { ...i, cantidad: limitar(cantidad) } : i)))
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
