import { Insignia } from "@/components/insignia"
import { TablaDatos } from "@/components/tabla-datos"
import { pesos } from "@/lib/api"

export type Campana = { campana_id: string; nombre: string; tipo: string; inversion_cop: number; embudo: { contactos: number; cotizaciones: number; ventas: number }; valor_ventas_cop: number; roas: number | null }
export type Indicador = {
  id: string; nombre: string; linea_base: number | null; valor_actual: number | null; meta: number | null; sentido: string | null; n?: number
  por_segmento?: Record<string, { linea_base: number | null; valor_actual: number | null; cerradas: number }>
  por_campana?: Campana[]
}

export const num = (v: number | null, pct: boolean) => v == null ? "Sin datos" : `${new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format(v)}${pct ? " %" : " h"}`
const cumple = (i: Indicador) => i.meta == null || i.valor_actual == null ? null
  : i.sentido === "menor" ? i.valor_actual < i.meta : i.sentido === "mayor" ? i.valor_actual > i.meta : i.valor_actual >= i.meta

/** Antes, ahora y meta de cada indicador. La usan Resultados (gerencia) e Indicadores (público). */
export function TablaIndicadores({ filas }: { filas: Indicador[] }) {
  return (
    <TablaDatos titulo="Indicadores" filas={filas} clave={(i) => i.id} columnas={[
      { titulo: "Indicador", anchoMovil: true, celda: (i) => <b className="text-navy">{i.nombre}</b> },
      { titulo: "Antes", celda: (i) => num(i.linea_base, i.id !== "KPI-01") },
      { titulo: "Ahora", celda: (i) => <span><b>{num(i.valor_actual, i.id !== "KPI-01")}</b>{i.n != null && <span className="block text-[11px] text-[#6d7d8d]">sobre {i.n} {i.n === 1 ? "caso" : "casos"}</span>}</span> },
      { titulo: "Meta", celda: (i) => i.meta == null ? "Sin definir" : `${i.sentido === "menor" ? "Menos de" : i.sentido === "mayor" ? "Más de" : "Mínimo"} ${num(i.meta, i.id !== "KPI-01")}` },
      { titulo: "Estado", celda: (i) => { const c = cumple(i); return c === null ? <Insignia tono="neutro">—</Insignia> : c ? <Insignia tono="ok">Cumple</Insignia> : <Insignia tono="alerta">Por debajo</Insignia> } },
    ]} />
  )
}

export function TablaCampanas({ filas }: { filas: Campana[] }) {
  return (
    <>
      <p className="mb-3 text-sm text-muted-foreground">Retorno: pesos vendidos por cada peso invertido. Bajo 1 se vendió menos de lo que costó.</p>
      <TablaDatos titulo="Campañas" filas={filas} clave={(c) => c.campana_id} columnas={[
        { titulo: "Campaña", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className="block text-[11px] text-[#6d7d8d]">{c.campana_id} · {c.tipo}</span></span> },
        { titulo: "Inversión", celda: (c) => pesos(c.inversion_cop), numerica: true },
        { titulo: "Contactos → ventas", celda: (c) => `${c.embudo.contactos} → ${c.embudo.ventas}` },
        { titulo: "Ventas", celda: (c) => pesos(c.valor_ventas_cop), numerica: true },
        { titulo: "Retorno", celda: (c) => c.roas == null ? <Insignia tono="neutro">Sin inversión</Insignia> : <Insignia tono={c.roas >= 1 ? "ok" : "peligro"}>{new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 }).format(c.roas)}</Insignia> },
      ]} />
    </>
  )
}
