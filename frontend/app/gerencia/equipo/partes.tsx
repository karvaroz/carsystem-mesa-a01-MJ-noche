"use client"

// Piezas de los formularios de Equipo y Proceso: fila que se elige de una lista y quitar sin perder el foco.
import { flushSync } from "react-dom"

import { Insignia } from "@/components/insignia"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import type { Fila } from "@/lib/equipo"

/** El botón de quitar desaparece con su fila: el foco pasa al de agregar, que pudo estar inactivo hasta ese momento. */
export function quitarYEnfocar(quitar: () => void, agregar: HTMLButtonElement | null) {
  flushSync(quitar)
  agregar?.focus()
}

/** Una herramienta o una persona con su dato. Una fila guardada muestra el nombre; una nueva se elige entre `lista`. */
export function FilaElegida({ fila, que, n, lista, inactivo, de, elegir, quitar, children }: {
  fila: Fila
  /** «Herramienta», «Persona» */
  que: string
  n: number; lista: { id: string | number; nombre: string }[]; inactivo?: boolean
  /** De dónde se quita: «los accesos» */
  de: string
  elegir: (id: string) => void; quitar: () => void; children: React.ReactNode
}) {
  const nombre = fila.nombre ?? lista.find((x) => String(x.id) === fila.id)?.nombre ?? `${que} ${n}`
  const id = `fila-${fila.clave}`
  return (
    <li className="min-w-0">
      <div role="group" aria-label={nombre} className="grid grid-cols-1 gap-3 rounded-xl border border-line p-3 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] sm:items-end">
        {fila.nombre !== undefined ? (
          <span className="flex min-w-0 flex-wrap items-center gap-2 sm:self-center"><b className="min-w-0 wrap-anywhere text-navy">{fila.nombre}</b>{inactivo && <Insignia tono="neutro">Inactivo</Insignia>}</span>
        ) : (
          <div className="grid min-w-0 gap-1.5"><Label htmlFor={id}>{que}</Label>
            <NativeSelect id={id} className="w-full" required autoFocus value={fila.id} onChange={(e) => elegir(e.target.value)}>
              <NativeSelectOption value="">Elija de la lista</NativeSelectOption>
              {lista.map((x) => <NativeSelectOption key={x.id} value={String(x.id)}>{x.nombre}</NativeSelectOption>)}
            </NativeSelect></div>
        )}
        {children}
        <Button type="button" size="sm" variant="ghost" className="justify-self-start" aria-label={`Quitar ${nombre} de ${de}`} onClick={quitar}>Quitar</Button>
      </div>
    </li>
  )
}
