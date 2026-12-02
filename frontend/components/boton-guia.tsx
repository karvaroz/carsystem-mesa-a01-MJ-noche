"use client"

import type { DriveStep } from "driver.js"

import { useGuia } from "@/components/guia"
import { Button } from "@/components/ui/button"

/** Botón "Guía" de cada página. El recorrido arranca solo la primera vez, cuando los datos ya cargaron. */
export function BotonGuia({ pasos, clave, listo = true }: { pasos: DriveStep[]; clave: string; listo?: boolean }) {
  const iniciar = useGuia(pasos, clave, listo)
  return (
    <Button variant="outline" onClick={iniciar} aria-label="Ver la guía de esta página">
      <span aria-hidden className="grid size-5 place-items-center rounded-full bg-navy text-[11px] font-bold text-white">?</span> Guía
    </Button>
  )
}
