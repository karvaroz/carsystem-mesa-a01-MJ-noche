import type { Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { TablaDatos } from "@/components/tabla-datos"
import { dia } from "@/lib/api"
import type { Entrevista } from "@/lib/diagnostico"

export function PestanaEntrevistas({ r }: { r: Recurso<Entrevista[]> }) {
  const lista = ("datos" in r && r.datos) || null
  return (
    <div className="grid grid-cols-1 gap-4">
      <p className="max-w-[70ch] text-sm text-muted-foreground">Entrevistas del diagnóstico, de octubre de 2026. Solo las ve gerencia y no se editan.</p>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista?.length === 0 && <EstadoVacio titulo="No hay entrevistas" />}
      {!!lista?.length && (
        <TablaDatos titulo="Entrevistas" filas={lista} clave={(e) => e.id} columnas={[
          { titulo: "Persona", anchoMovil: true, celda: (e) => (
            <span className="wrap-break-word">
              <b className="text-navy">{e.persona}</b><span className="block text-[11px] text-[#6d7d8d]">{e.cargo}</span>
              {!e.activo && <Insignia tono="neutro" className="mt-1">Inactivo</Insignia>}
            </span>
          ) },
          { titulo: "Fecha", anchoMovil: true, celda: (e) => <time dateTime={e.fecha} className="whitespace-nowrap">{dia(e.fecha)}</time> },
          { titulo: "Tema", anchoMovil: true, celda: (e) => <span className="block max-w-[70ch] wrap-break-word">{e.tema}</span> },
          { titulo: "Evidencias del expediente", anchoMovil: true, celda: (e) => e.evidencias.join(", ") || "Sin evidencias" },
        ]} />
      )}
    </div>
  )
}
