"use client"

import { useState } from "react"

import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { api, dia } from "@/lib/api"
import { cn } from "@/lib/utils"

type Publicacion = {
  id: string; fecha: string; red: string; formato: string; tema: string | null; texto: string | null; campana: string; pagada: boolean | number
  alcance: number; interacciones: number; /** null: no se midió, no es cero */ clics: number | null; mensajes: number
}
const cargar = () => api<Publicacion[]>("GET", "/api/publicaciones")
const miles = (v: number) => new Intl.NumberFormat("es-CO").format(v)

/** Histórico de redes, de solo lectura. Carga aparte: si falla, el resto de Marketing sigue a la vista, y al revés. */
export function Publicaciones() {
  const r = useRecurso(cargar)
  const [campana, setCampana] = useState("")
  const todas = ("datos" in r && r.datos) || null
  const campanas = [...new Set(todas?.map((p) => p.campana))].sort((a, b) => a.localeCompare(b, "es"))
  const filas = todas?.filter((p) => !campana || p.campana === campana) ?? []
  if (r.estado === "sin_permiso") return null // el resto de la página ya lo dice
  return (
    <section aria-labelledby="t-pub" className="mt-8 min-w-0">
      <h2 id="t-pub" className="text-lg font-bold text-navy">Publicaciones de julio a septiembre</h2>
      <p className="mt-1 mb-3 text-sm text-[#4e6072]">Histórico de redes sociales. No se edita ni se agregan publicaciones.</p>
      {r.estado === "cargando" && !todas && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {todas?.length === 0 && <EstadoVacio titulo="No hay publicaciones" />}
      {!!todas?.length && (
        <>
          <BarraHerramientas resultado={`${filas.length} ${filas.length === 1 ? "publicación" : "publicaciones"}`}>
            <select aria-label="Filtrar por campaña" value={campana} onChange={(e) => setCampana(e.target.value)} className={cn(claseCampo, "max-w-full")}>
              <option value="">Todas las campañas</option>
              {campanas.map((c) => <option key={c}>{c}</option>)}
            </select>
          </BarraHerramientas>
          {/* Son ocho columnas: en una tableta solo caben con menos espacio entre ellas. */}
          <div className="md:max-lg:[&_td]:px-1.5 md:max-lg:[&_th]:px-1.5 md:max-lg:[&_th]:whitespace-normal">
            <TablaDatos titulo="Publicaciones de julio a septiembre" filas={filas} clave={(p) => p.id} columnas={[
              { titulo: "Fecha", anchoMovil: true, celda: (p) => <time dateTime={p.fecha} className="whitespace-nowrap">{dia(p.fecha)}</time> },
              { titulo: "Publicación", anchoMovil: true, celda: (p) => <span className="wrap-break-word">{p.tema && <b className="text-navy">{p.tema}</b>}{p.texto && <span className="mt-0.5 block max-w-[60ch] text-[#425568]">{p.texto}</span>}</span> },
              { titulo: "Red y formato", celda: (p) => <span className="flex flex-col items-start gap-1"><span>{p.red} · {p.formato}</span>{!!p.pagada && <Insignia tono="info">Pagada</Insignia>}</span> },
              { titulo: "Campaña", celda: (p) => p.campana },
              { titulo: "Alcance", celda: (p) => miles(p.alcance), numerica: true },
              { titulo: "Interacciones", celda: (p) => miles(p.interacciones), numerica: true },
              { titulo: "Clics", celda: (p) => (p.clics == null ? "Sin dato" : miles(p.clics)), numerica: true },
              { titulo: "Mensajes", celda: (p) => miles(p.mensajes), numerica: true },
            ]} />
          </div>
        </>
      )}
    </section>
  )
}
