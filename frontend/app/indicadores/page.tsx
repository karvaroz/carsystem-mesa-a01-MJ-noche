"use client"

import type { DriveStep } from "driver.js"
import { BotonGuia } from "@/components/boton-guia"
import { GraficasKpi, type Version } from "@/components/graficas-kpi"
import { CargandoTarjetas, EstadoError, SinPermiso } from "@/components/estados"
import { num, TablaCampanas, TablaIndicadores, type Campana, type Indicador } from "@/components/indicadores"
import { Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { element: "#contenido [aria-label=\"Resumen\"]", popover: { title: "Resumen", description: "El valor de hoy de cada indicador y el que había antes." } },
  { element: "#contenido [aria-labelledby=\"t-ind\"]", popover: { title: "Antes, ahora y meta", description: "Compare cada indicador con su meta." } },
  { element: "#contenido [aria-labelledby=\"t-graf\"]", popover: { title: "Gráficas", description: "Una por indicador, con los datos de hoy." } },
  { element: "#contenido [aria-labelledby=\"t-seg\"]", popover: { title: "Cierre por tipo de cliente", description: "Cuánto se cierra en cada tipo de cliente." } },
  { element: "#contenido [aria-labelledby=\"t-camp\"]", popover: { title: "Campañas", description: "Contactos, ventas y retorno de cada campaña." } },
]

type Segmento = { segmento: string; linea_base: number | null; valor_actual: number | null; cerradas: number }
type Datos = { generado_en: string; indicadores: Indicador[]; segmentos: Segmento[]; campanas: Campana[]; versiones: Version[] }
const cargar = () => api<Datos>("GET", "/api/kpi/publico")
const CORTOS: Record<string, string> = { "KPI-01": "Tiempo hasta el precio", "KPI-02": "Respuestas automáticas", "KPI-03": "Tasa de cierre", "KPI-04": "Con origen registrado" }
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Indicadores" }]
const titulo = "mb-3 text-lg font-bold text-navy"

/** Solo gerencia (lo verifica la API): los mismos números del tablero de Power BI, sin datos personales. */
export default function Indicadores() {
  const r = useRecurso(cargar)
  const d = ("datos" in r && r.datos) || null
  // Las tarjetas y la tabla siguen con los cuatro primeros; las gráficas usan todos.
  const principales = d?.indicadores.filter((i) => i.id in CORTOS) ?? []
  if (r.estado === "sin_permiso") return <Pagina titulo="Indicadores" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Indicadores" migas={migas} descripcion={<>Cómo respondía Carsystem antes y cómo responde ahora.{d && ` Actualizado ${new Date(d.generado_en).toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}`}</>}
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_indicadores" /><Button variant="outline" onClick={r.recargar}>Actualizar</Button></>}>
      {r.estado === "cargando" && !d && <CargandoTarjetas />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {d && (
        <div className="grid gap-5">
          <div className="-mb-5"><Kpis etiqueta="Resumen">
            {principales.map((i) => <Kpi key={i.id} etiqueta={CORTOS[i.id] ?? i.nombre} valor={num(i.valor_actual, i.id !== "KPI-01")} detalle={`Antes: ${num(i.linea_base, i.id !== "KPI-01")}`} />)}
          </Kpis></div>
          <section aria-labelledby="t-ind"><h2 id="t-ind" className={titulo}>Antes, ahora y meta</h2><TablaIndicadores filas={principales} /></section>
          <section aria-labelledby="t-graf"><h2 id="t-graf" className={titulo}>Gráficas</h2><GraficasKpi indicadores={d.indicadores} segmentos={d.segmentos} campanas={d.campanas} versiones={d.versiones} /></section>
          <section aria-labelledby="t-seg" className="rounded-2xl border border-line bg-white p-4 sm:p-5">
            <h2 id="t-seg" className={titulo}>Cierre por tipo de cliente</h2>
            <ul className="grid gap-4 text-sm sm:grid-cols-2">{d.segmentos.map((s) => (
              <li key={s.segmento} className="grid gap-1.5">
                <span className="flex justify-between gap-3"><span>{s.segmento}</span><span><b className="text-navy tabular-nums">{num(s.valor_actual, true)}</b> <span className="text-[#6d7d8d]">· antes {num(s.linea_base, true)}</span></span></span>
                <span aria-hidden className="h-2 overflow-hidden rounded-full bg-[#eef2f6]"><i className="block h-full rounded-full bg-navy" style={{ width: `${s.valor_actual ?? s.linea_base ?? 0}%` }} /></span>
                <span className="text-[11px] text-[#6d7d8d]">{s.valor_actual == null ? "La barra muestra el valor de antes: aún no hay cierres en el sistema" : `${s.cerradas} ${s.cerradas === 1 ? "cerrada" : "cerradas"} en el sistema`}</span>
              </li>
            ))}</ul>
          </section>
          <section className="min-w-0" aria-labelledby="t-camp"><h2 id="t-camp" className={titulo}>Campañas</h2><TablaCampanas filas={d.campanas} /></section>
          <p className="text-xs text-[#6d7d8d]">Proyecto educativo. «Antes» es el histórico de julio a septiembre de 2026; «ahora», lo registrado en el sistema.</p>
        </div>
      )}
    </Pagina>
  )
}
