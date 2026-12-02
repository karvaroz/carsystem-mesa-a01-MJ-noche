"use client"

import type { DriveStep } from "driver.js"

import { useGuia } from "@/components/guia"
import { Button } from "@/components/ui/button"

/** Botón "Guía" de cada página. El recorrido se abre al pulsarlo; con `automatica`, también la primera visita. */
export function BotonGuia({ pasos, clave, automatica = false }: { pasos: DriveStep[]; clave: string; automatica?: boolean }) {
  const iniciar = useGuia(pasos, clave, automatica)
  return (
    <Button variant="outline" onClick={iniciar} aria-label="Ver la guía de esta página">
      <span aria-hidden className="grid size-5 place-items-center rounded-full bg-navy text-[11px] font-bold text-white">?</span> Guía
    </Button>
  )
}
