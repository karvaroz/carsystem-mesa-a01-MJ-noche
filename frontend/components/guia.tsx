"use client"

// Recorrido guiado con Driver.js (MIT, sin dependencias). Corre solo en el navegador.
import "driver.js/dist/driver.css"
import { driver, type DriveStep } from "driver.js"
import { useCallback, useEffect } from "react"

const textos = { nextBtnText: "Siguiente", prevBtnText: "Atrás", doneBtnText: "Entendido", progressText: "{{current}} de {{total}}" }

export function useGuia(pasos: DriveStep[], clave: string, autoIniciar = true) {
  const iniciar = useCallback(() => {
    const visibles = pasos.filter((p) => typeof p.element !== "string" || document.querySelector(p.element))
    driver({ ...textos, showProgress: true, popoverClass: "carsystem-tour", steps: visibles }).drive()
  }, [pasos])

  useEffect(() => {
    if (!autoIniciar) return
    let vista = false
    try {
      vista = localStorage.getItem(clave) === "1"
      localStorage.setItem(clave, "1")
    } catch {
      vista = true // sin almacenamiento no se insiste en cada visita
    }
    if (!vista) {
      const t = setTimeout(iniciar, 800)
      return () => clearTimeout(t)
    }
  }, [autoIniciar, clave, iniciar])

  return iniciar
}
