import { Insignia } from "@/components/insignia"
import { TablaDatos } from "@/components/tabla-datos"
import { pesos } from "@/lib/api"

export type Campana = { campana_id: string; nombre: string; tipo: string; inversion_cop: number; embudo: { contactos: number; cotizaciones: number; ventas: number }; valor_ventas_cop: number; roas: number | null
  talleres: number; conversion_pct: number | null; costo_por_venta_cop: number | null; ventas_recuperadas: number
  /** Solo llega a gerencia: sale del margen mínimo. */
  costo_maximo_venta_cop?: number | null }
export type Indicador = {
  id: string; nombre: string; linea_base: number | null; valor_actual: number | null; meta: number | null; sentido: string | null; n?: number
  por_segmento?: Record<string, { linea_base: number | null; valor_actual: number | null; cerradas: number }>
  por_campana?: Campana[]
}

const nota = "block text-[11px] text-[#6d7d8d]"
/** Para cifras con coma o punto: a 11 px «3,70» se lee «370». */
export const cifra = "block text-[13px] text-[#4e6072]"
export const num = (v: number | null, pct: boolean) => v == null ? "Sin datos" : `${new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format(v)}${pct ? " %" : " h"}`
const cumple = (i: Indicador) => i.meta == null || i.valor_actual == null ? null
  : i.sentido === "menor" ? i.valor_actual < i.meta : i.sentido === "mayor" ? i.valor_actual > i.meta : i.valor_actual >= i.meta

/** Antes, ahora y meta de cada indicador. La usan Resultados e Indicadores, ambas de gerencia. */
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

/** Siempre con dos decimales: el umbral se compara así. */
export const dosDecimales = (v: number) => new Intl.NumberFormat("es-CO", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(v)
/** Cómo queda un ROAS frente al umbral, con las mismas reglas que la API (app/reglas/marketing.py). */
export function estadoRoas(v: number, umbral: number): { tono: "ok" | "alerta" | "peligro"; texto: string } {
  const a = Math.round(v * 100), b = Math.round(umbral * 100)
  return a > b ? { tono: "ok", texto: `Sobre ${dosDecimales(umbral)}` } : a === b ? { tono: "alerta", texto: `Igual a ${dosDecimales(umbral)}` } : { tono: "peligro", texto: `Bajo ${dosDecimales(umbral)}` }
}

function Roas({ valor, umbral }: { valor: number | null; umbral?: number | null }) {
  if (valor == null) return <span className="text-[#4e6072]">N/A</span>
  if (umbral == null) return <b>{dosDecimales(valor)}</b>
  const e = estadoRoas(valor, umbral)
  return <span><Insignia tono={e.tono} className="text-sm font-bold">{dosDecimales(valor)}</Insignia><span className={cifra}>{e.texto}</span></span>
}

/** Sin `umbral` el ROAS va sin color: así sale en Indicadores, porque /api/kpi/publico no lo envía (SR-21). */
export function TablaCampanas({ filas, umbral }: { filas: Campana[]; umbral?: number | null }) {
  return (
    <>
      <p className="mb-3 text-sm text-muted-foreground">Conversión: ventas por cada 100 cotizaciones. ROAS: pesos vendidos por cada peso invertido; bajo 1 se vendió menos de lo que costó. Recuperadas: ventas a clientes que ya compraban antes de la campaña.{umbral != null && <> <b className="text-[#4e6072]">Umbral de ROAS: {dosDecimales(umbral)}.</b></>}</p>
      <div className="md:overflow-x-auto"><div className="md:min-w-[940px]">
      <TablaDatos titulo="Campañas" filas={filas} clave={(c) => c.campana_id} columnas={[
        { titulo: "Campaña", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className={cifra}>{c.campana_id} · {c.tipo} · {c.inversion_cop ? `inversión ${pesos(c.inversion_cop)}` : "sin inversión"}</span></span> },
        { titulo: "Contactos", celda: (c) => <span>{c.embudo.contactos}<span className={nota}>{c.talleres} {c.talleres === 1 ? "taller" : "talleres"}</span></span>, numerica: true },
        { titulo: "Cotizaciones", celda: (c) => c.embudo.cotizaciones, numerica: true },
        { titulo: "Ventas", celda: (c) => <span>{c.embudo.ventas}<span className={cifra}>{pesos(c.valor_ventas_cop)}</span></span>, numerica: true },
        { titulo: "Conversión", celda: (c) => num(c.conversion_pct, true), numerica: true },
        { titulo: "Costo por venta", celda: (c) => <span>{pesos(c.costo_por_venta_cop)}{c.costo_maximo_venta_cop != null && <span className={cifra}>máximo {pesos(c.costo_maximo_venta_cop)}</span>}</span>, numerica: true },
        { titulo: "ROAS", celda: (c) => <Roas valor={c.roas} umbral={umbral} />, numerica: true },
        { titulo: "Recuperadas", celda: (c) => c.ventas_recuperadas, numerica: true },
      ]} />
      </div></div>
    </>
  )
}
