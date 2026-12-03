"use client"

// Piezas del formulario de productos: grupo, campo, vehículo y miniatura de una foto sin subir.
import Image from "next/image"
import { useState } from "react"

import { Insignia } from "@/components/insignia"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { ETIQUETAS_VEHICULO, nombreDe, type Fila, type VehiculoApi } from "@/lib/formulario-producto"
import { precioAutomatico } from "@/lib/producto.mjs"
import { cn } from "@/lib/utils"
import type { Vehiculos } from "@/lib/vehiculo"

export type Elegida = { id: number; archivo: File; vista: string; error: string }

export function Grupo({ titulo, children, className }: { titulo: string; children: React.ReactNode; className?: string }) {
  return (
    <fieldset className="min-w-0 border-t border-line pt-3">
      <legend className="pr-2 text-sm font-bold text-navy">{titulo}</legend>
      <div className={cn("grid grid-cols-1 gap-4", className)}>{children}</div>
    </fieldset>
  )
}

export function Entrada({ id, etiqueta, valor, cambiar, ayuda, invalido, className, ...props }: {
  id: string; etiqueta: string; valor: string; cambiar?: (v: string) => void; ayuda?: React.ReactNode; invalido?: boolean; className?: string
} & Omit<React.ComponentProps<"input">, "id" | "value" | "onChange" | "className">) {
  return (
    <div className={cn("grid min-w-0 content-start gap-1.5", className)}>
      <Label htmlFor={id}>{etiqueta}</Label>
      <Input id={id} value={valor} onChange={cambiar && ((e) => cambiar(e.target.value))} readOnly={!cambiar} autoComplete="off" aria-invalid={invalido || undefined}
        aria-describedby={ayuda ? `${id}-ayuda` : undefined} className={cambiar ? undefined : "bg-muted text-[#4e6072]"} {...props} />
      {ayuda && <div id={`${id}-ayuda`} className="text-xs text-[#5b6b7b]">{ayuda}</div>}
    </div>
  )
}

export function FilaVehiculo({ v, n, vehiculos, invalidos, enfocar, cambiar, quitar }: {
  v: Fila; n: number; vehiculos: Vehiculos; invalidos: (string | undefined)[]; enfocar: boolean; cambiar: (c: Partial<Fila>) => void; quitar?: () => void
}) {
  const titulo = nombreDe(v)
  const lineas = vehiculos.find((x) => x.marca.toLowerCase() === v.marca.trim().toLowerCase())?.lineas ?? []
  const entrada = (c: keyof VehiculoApi, props: React.ComponentProps<"input">) => (
    <Entrada id={`v${v.id}-${c}`} etiqueta={ETIQUETAS_VEHICULO[c]} valor={v[c]} cambiar={(t) => cambiar({ [c]: t })} invalido={invalidos.includes(`vehiculos.${n - 1}.${c}`)} {...props} />
  )
  const anio = { type: "number", min: 1950, max: 2030, step: 1, placeholder: "AAAA" }
  return (
    <div role="group" aria-label={`Vehículo ${n}${titulo && `: ${titulo}`}`}
      className={cn("grid min-w-0 gap-3 rounded-xl border border-line p-3", invalidos.includes(`vehiculos.${n - 1}`) && "border-destructive")}>
      <div className="flex flex-wrap items-center gap-2">
        <b className="min-w-0 break-words text-navy">Vehículo {n}{titulo && ` · ${titulo}`}</b>
        {precioAutomatico(v) ? <Insignia tono="ok">Precio automático</Insignia> : <Insignia tono="alerta">Lo confirma un asesor</Insignia>}
        {quitar && <Button type="button" size="sm" variant="ghost" className="ml-auto" onClick={quitar} aria-label={`Quitar ${titulo || `vehículo ${n}`}`}>Quitar</Button>}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        {!v.varios && <>
          {entrada("marca", { required: true, maxLength: 40, list: "marcas-vehiculo", autoFocus: enfocar, className: "sm:col-span-2" })}
          {entrada("linea", { maxLength: 40, list: `v${v.id}-lineas`, className: "sm:col-span-2" })}
          <datalist id={`v${v.id}-lineas`}>{lineas.map((l) => <option key={l.linea} value={l.linea} />)}</datalist>
          {entrada("anio_desde", { ...anio, required: v.anio_hasta !== "" })}
          {entrada("anio_hasta", { ...anio, min: v.anio_desde || 1950, required: v.anio_desde !== "" })}
          {entrada("motor", { maxLength: 40, className: "sm:col-span-2" })}
        </>}
        {entrada("nota", { maxLength: 120, className: "sm:col-span-4" })}
      </div>
    </div>
  )
}

/** Foto elegida que aún no se ha subido. La vista es una URL data: porque la CSP no permite blob: en img-src. */
export function Miniatura({ foto, n, portada, quitar }: { foto: Elegida; n: number; portada: boolean; quitar: () => void }) {
  const [ilegible, setIlegible] = useState(false)
  return (
    <li className="grid w-20 content-start gap-1">
      <span className="relative block size-20 overflow-hidden rounded-lg border border-line bg-muted/50">
        {foto.vista && !ilegible ? <Image src={foto.vista} alt={`Foto ${n}: ${foto.archivo.name}`} fill className="object-cover" onError={() => setIlegible(true)} />
          : <span className="grid size-full place-items-center p-1 text-center text-[10px] break-all text-[#5b6b7b]">{foto.archivo.name.slice(0, 40)}</span>}
        {portada && <span className="absolute inset-x-0 bottom-0 bg-navy text-center text-[11px] font-bold text-white">Portada</span>}
      </span>
      <Button type="button" size="sm" variant="ghost" onClick={quitar} aria-label={`Quitar foto ${n}: ${foto.archivo.name}`}>Quitar</Button>
    </li>
  )
}
