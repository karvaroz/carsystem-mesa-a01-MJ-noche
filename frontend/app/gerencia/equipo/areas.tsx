"use client"

import { useState } from "react"

import { DialogoFormulario, type Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError } from "@/components/estados"
import { TablaDatos } from "@/components/tabla-datos"
import { ANCHO, AreaTexto, exigirTexto } from "@/components/texto-formulario"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import type { Area } from "@/lib/equipo"

function Formulario({ area, cerrar, recargar }: { area: Area; cerrar: () => void; recargar: () => void }) {
  const [responsabilidad, setResponsabilidad] = useState(area.responsabilidad)
  return (
    <DialogoFormulario titulo={`Editar ${area.area}`} exito="Área actualizada." ancho={ANCHO} hayCambios={responsabilidad !== area.responsabilidad} cerrar={cerrar} recargar={recargar}
      guardar={async () => {
        exigirTexto("Responsabilidad", responsabilidad, 5)
        await api("PUT", `/api/areas/${encodeURIComponent(area.area)}`, { responsabilidad: responsabilidad.trim() })
      }}>
      <AreaTexto id="area-responsabilidad" etiqueta="Responsabilidad" valor={responsabilidad} cambiar={setResponsabilidad} required minLength={5} maxLength={300} />
    </DialogoFormulario>
  )
}

export function PestanaAreas({ r }: { r: Recurso<Area[]> }) {
  const [abierta, setAbierta] = useState<Area | null>(null)
  const lista = ("datos" in r && r.datos) || null
  return (
    <div className="grid grid-cols-1 gap-4">
      <p className="text-sm text-muted-foreground">Las cinco áreas son fijas.</p>
      {r.estado === "cargando" && !lista && <CargandoTabla filas={5} />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {!!lista?.length && (
        <TablaDatos titulo="Áreas" filas={lista} clave={(a) => a.area} columnas={[
          { titulo: "Área", celda: (a) => <b className="text-navy">{a.area}</b> },
          { titulo: "Personas activas", numerica: true, celda: (a) => a.personas },
          { titulo: "Responsabilidad", anchoMovil: true, celda: (a) => <span className="wrap-anywhere">{a.responsabilidad}</span> },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (a) => (
            <Button size="sm" variant="outline" aria-label={`Editar ${a.area}`} onClick={() => setAbierta(a)}>Editar</Button>
          ) },
        ]} />
      )}
      {abierta && <Formulario area={abierta} cerrar={() => setAbierta(null)} recargar={r.recargar} />}
    </div>
  )
}
