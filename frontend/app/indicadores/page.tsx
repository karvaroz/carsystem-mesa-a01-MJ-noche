"use client"

import type { DriveStep } from "driver.js"
import { BotonGuia } from "@/components/boton-guia"
import { CargandoTarjetas, EstadoError, SinPermiso } from "@/components/estados"
import { dosDecimales, num, TablaCampanas, TablaIndicadores, type Campana, type Indicador } from "@/components/indicadores"
import { Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { element: "#contenido [aria-label=\"Resumen\"]", popover: { title: "Resumen", description: "El valor de hoy de cada indicador y el que había antes." } },
  { element: "#contenido [aria-labelledby=\"t-ind\"]", popover: { title: "Antes, ahora y meta", description: "Compare cada indicador con su meta." } },
  { element: "#contenido [aria-labelledby=\"t-seg\"]", popover: { title: "Cierre por tipo de cliente", description: "Cuánto se cierra en cada tipo de cliente." } },
  { element: "#contenido [aria-labelledby=\"t-camp\"]", popover: { title: "Campañas", description: "Contactos, ventas y retorno de cada campaña." } },
]

type Segmento = { segmento: string; linea_base: number | null; valor_actual: number | null; cerradas: number }
type Datos = { generado_en: string; indicadores: Indicador[]; segmentos: Segmento[]; campanas: Campana[] }
const cargar = () => api<Datos>("GET", "/api/kpi/publico")
const CORTOS: Record<string, string> = { "KPI-01": "Tiempo hasta el precio", "KPI-02": "Respuestas automáticas", "KPI-03": "Tasa de cierre", "KPI-04": "Con origen registrado" }
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Indicadores" }]
const titulo = "mb-3 text-lg font-bold text-navy"
const tarjeta = "rounded-2xl border border-line bg-white p-4 sm:p-5"

type Barra = { nombre: string; valor: number | null; texto: string; color?: string }
/** Barras horizontales desde cero, cada una con su cifra escrita; `meta` es la raya sobre la barra. */
function Barras({ filas, max, meta }: { filas: Barra[]; max: number; meta?: number | null }) {
  const ancho = (v: number) => `${max > 0 ? Math.min(100, (v / max) * 100) : 0}%`
  return (
    <ul className="grid gap-2">{filas.map((f) => (
      <li key={f.nombre} className="grid gap-1">
        <span className="flex justify-between gap-3 text-xs text-[#4e6072]"><span className="min-w-0">{f.nombre}</span><b className="text-navy tabular-nums">{f.texto}</b></span>
        <span aria-hidden className="relative h-2.5 rounded-r bg-[#eef2f6]">
          <i className={`block h-full rounded-r ${f.color ?? "bg-navy"}`} style={{ width: ancho(f.valor ?? 0) }} />
          {meta != null && <i className="absolute -inset-y-0.5 w-0.5 -translate-x-1/2 bg-amber" style={{ left: ancho(meta) }} />}
        </span>
      </li>
    ))}</ul>
  )
}
const antesAhora = (antes: number | null, ahora: number | null, pct: boolean): Barra[] => [
  { nombre: "Antes", valor: antes, texto: num(antes, pct), color: "bg-[#8595a6]" },
  { nombre: "Ahora", valor: ahora, texto: num(ahora, pct) },
]

/** Solo gerencia (lo verifica la API): los mismos números del tablero de Power BI, sin datos personales. */
export default function Indicadores() {
  const r = useRecurso(cargar)
  const d = ("datos" in r && r.datos) || null
  if (r.estado === "sin_permiso") return <Pagina titulo="Indicadores" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Indicadores" migas={migas} descripcion={<>Cómo respondía Carsystem antes y cómo responde ahora.{d && ` Actualizado ${new Date(d.generado_en).toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}`}</>}
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_indicadores" /><Button variant="outline" onClick={r.recargar}>Actualizar</Button></>}>
      {r.estado === "cargando" && !d && <CargandoTarjetas />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {d && (
        <div className="grid gap-5">
          <div className="-mb-5"><Kpis etiqueta="Resumen">
            {d.indicadores.map((i) => <Kpi key={i.id} etiqueta={CORTOS[i.id] ?? i.nombre} valor={num(i.valor_actual, i.id !== "KPI-01")} detalle={`Antes: ${num(i.linea_base, i.id !== "KPI-01")}`} />)}
          </Kpis></div>
          <section aria-labelledby="t-ind"><h2 id="t-ind" className={titulo}>Antes, ahora y meta</h2>
            <div className="mb-3 grid gap-3 sm:grid-cols-2">{d.indicadores.map((i) => {
              const pct = i.id !== "KPI-01"
              // Los porcentajes van de 0 a 100; las horas, hasta el mayor de sus tres valores.
              const max = pct ? 100 : Math.max(i.linea_base ?? 0, i.valor_actual ?? 0, i.meta ?? 0)
              return (
                <figure key={i.id} className={tarjeta}>
                  <figcaption className="mb-3 text-sm font-bold text-navy">{CORTOS[i.id] ?? i.nombre}</figcaption>
                  <Barras filas={antesAhora(i.linea_base, i.valor_actual, pct)} max={max} meta={i.meta} />
                  {i.meta != null && <p className="mt-2 text-[11px] text-[#6d7d8d]"><span aria-hidden className="mr-1.5 inline-block h-2.5 w-0.5 bg-amber align-middle" />Meta: {num(i.meta, pct)}</p>}
                </figure>
              )
            })}</div>
            <TablaIndicadores filas={d.indicadores} />
          </section>
          <section aria-labelledby="t-seg" className={tarjeta}>
            <h2 id="t-seg" className={titulo}>Cierre por tipo de cliente</h2>
            <ul className="grid gap-5 text-sm sm:grid-cols-2">{d.segmentos.map((s) => (
              <li key={s.segmento} className="grid content-start gap-2">
                <b className="text-navy">{s.segmento}</b>
                <Barras filas={antesAhora(s.linea_base, s.valor_actual, true)} max={100} />
                <span className="text-[11px] text-[#6d7d8d]">{s.valor_actual == null ? "Aún no hay cierres en el sistema" : `${s.cerradas} ${s.cerradas === 1 ? "cerrada" : "cerradas"} en el sistema`}</span>
              </li>
            ))}</ul>
          </section>
          <section className="min-w-0" aria-labelledby="t-camp"><h2 id="t-camp" className={titulo}>Campañas</h2>
            <figure className={`${tarjeta} mb-3`}>
              <figcaption className="mb-3 text-sm font-bold text-navy">ROAS por campaña</figcaption>
              <Barras max={Math.max(0, ...d.campanas.map((c) => c.roas ?? 0))} filas={d.campanas.map((c) => ({ nombre: `${c.campana_id} · ${c.nombre}`, valor: c.roas, texto: c.roas == null ? "N/A" : dosDecimales(c.roas) }))} />
            </figure>
            <TablaCampanas filas={d.campanas} />
          </section>
          <p className="text-xs text-[#6d7d8d]">Proyecto educativo. «Antes» es el histórico de julio a septiembre de 2026; «ahora», lo registrado en el sistema.</p>
        </div>
      )}
    </Pagina>
  )
}
