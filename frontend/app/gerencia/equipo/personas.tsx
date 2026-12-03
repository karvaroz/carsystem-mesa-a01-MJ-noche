"use client"

import { useState } from "react"

import type { Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { antiguedad, conEstado, filtrar, type FiltroEstado, type Persona } from "@/lib/equipo"
import { cn } from "@/lib/utils"

import { Ficha } from "./ficha"

export function PestanaPersonas({ r, recargar }: { r: Recurso<Persona[]>; recargar: () => void }) {
  const [texto, setTexto] = useState("")
  const [estado, setEstado] = useState<FiltroEstado>("activos")
  const [abierto, setAbierto] = useState<Persona | "nueva" | null>(null)
  const todas = ("datos" in r && r.datos) || null
  const lista = filtrar(todas ?? [], texto, estado)
  function jefe(p: Persona) {
    const j = todas?.find((x) => x.id === p.jefe_id)
    return j ? conEstado(j) : (p.jefe ?? "Sin jefe")
  }
  return (
    <div className="grid grid-cols-1 gap-1">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[70ch] text-sm text-muted-foreground">Las personas no se borran: cuando alguien se va, se marca como inactivo.</p>
        <Button variant="acento" disabled={!todas} onClick={() => setAbierto("nueva")}>Agregar persona</Button>
      </div>
      <BarraHerramientas resultado={todas ? `${lista.length} ${lista.length === 1 ? "persona" : "personas"}` : undefined}>
        <input type="search" maxLength={80} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar persona"
          placeholder="Buscar por nombre o cargo…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
        <select aria-label="Filtrar por estado" value={estado} onChange={(e) => setEstado(e.target.value as FiltroEstado)} className={claseCampo}>
          <option value="activos">Activos</option>
          <option value="inactivos">Inactivos</option>
          <option value="todos">Todos</option>
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !todas && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {todas && !lista.length && <EstadoVacio titulo="Ninguna persona coincide con el filtro" />}
      {lista.length > 0 && (
        <TablaDatos titulo="Personas" filas={lista} clave={(p) => p.id} columnas={[
          { titulo: "Persona", anchoMovil: true, celda: (p) => <span className="wrap-anywhere"><b className="text-navy">{p.nombre}</b><span className="block text-[11px] text-[#6d7d8d]">{p.cargo}</span></span> },
          { titulo: "Área", celda: (p) => p.area },
          { titulo: "Jefe", celda: (p) => <span className="wrap-anywhere">{jefe(p)}</span> },
          { titulo: "En la empresa", celda: (p) => antiguedad(p.anios) },
          { titulo: "Estado", celda: (p) => (
            <span className="flex flex-wrap gap-1.5">
              <Insignia tono={p.activo ? "ok" : "neutro"}>{p.activo ? "Activo" : "Inactivo"}</Insignia>
              {!!p.externo && <Insignia tono="info">Externo</Insignia>}
            </span>
          ) },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (p) => (
            <Button size="sm" variant="outline" aria-label={`Ver y editar a ${p.nombre}`} onClick={() => setAbierto(p)}>Ver y editar</Button>
          ) },
        ]} />
      )}
      {abierto && <Ficha persona={abierto === "nueva" ? null : abierto} personas={todas ?? []} cerrar={() => setAbierto(null)} recargar={recargar} />}
    </div>
  )
}
