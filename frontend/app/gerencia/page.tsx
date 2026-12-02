"use client"

import Link from "next/link"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTarjetas, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button, buttonVariants } from "@/components/ui/button"
import { api, pesos } from "@/lib/api"

type Campana = { campana_id: string; nombre: string; tipo: string; inversion_cop: number; embudo: { contactos: number; cotizaciones: number; ventas: number }; valor_ventas_cop: number; roas: number | null
  talleres: number; conversion_pct: number | null; costo_por_venta_cop: number | null; ventas_recuperadas: number }
type Indicador = {
  id: string; nombre: string; linea_base: number | null; valor_actual: number | null; meta: number | null; sentido: string | null; n?: number
  por_segmento?: Record<string, { linea_base: number | null; valor_actual: number | null; cerradas: number }>
  por_campana?: Campana[]
}
type Datos = {
  indicadores: Indicador[]; correo_configurado: boolean
  meses: { mes: string; ventas: number; valor_cop: number }[]
  motivos_perdida: { motivo: string; n: number }[]
  hoy: { sin_responder: number; por_cerrar: number; valor_por_cerrar: number }
}
const cargar = () => api<Datos>("GET", "/api/resultados")
const PASOS: DriveStep[] = [
  { element: "#kpis-resultados", popover: { title: "Hoy", description: "Lo que espera respuesta, lo que falta por cerrar y las ventas del último mes con movimiento." } },
  { element: "#indicadores", popover: { title: "Indicadores", description: "«Antes» es la línea base del expediente; «Ahora», lo registrado en el sistema. Son los mismos números que ve Power BI." } },
  { element: "#ventas-mes", popover: { title: "Ventas por mes", description: "Suma el histórico del expediente y las ventas cerradas en el sistema." } },
]
const num = (v: number | null, pct: boolean) => v == null ? "Sin datos" : `${new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 }).format(v)}${pct ? " %" : " h"}`
const nombreMes = (m: string) => new Date(`${m}-15T12:00:00`).toLocaleDateString("es-CO", { month: "long", year: "numeric" })
const cumple = (i: Indicador) => i.meta == null || i.valor_actual == null ? null
  : i.sentido === "menor" ? i.valor_actual < i.meta : i.sentido === "mayor" ? i.valor_actual > i.meta : i.valor_actual >= i.meta

function Barras({ filas }: { filas: { clave: string; etiqueta: string; valor: number; texto: string }[] }) {
  const max = Math.max(...filas.map((f) => f.valor), 1)
  return (
    <ul className="grid gap-3 text-sm">
      {filas.map((f) => (
        <li key={f.clave} className="grid gap-1">
          <span className="flex justify-between gap-3"><span className="first-letter:uppercase">{f.etiqueta}</span><b className="text-navy tabular-nums">{f.texto}</b></span>
          <span aria-hidden className="h-2 overflow-hidden rounded-full bg-[#eef2f6]"><i className="block h-full rounded-full bg-navy" style={{ width: `${Math.max(2, (f.valor / max) * 100)}%` }} /></span>
        </li>
      ))}
    </ul>
  )
}
const caja = "rounded-2xl border border-line bg-white p-4 sm:p-5"
const nota = "block text-[11px] text-[#6d7d8d]"
const titulo = "mb-3 text-lg font-bold text-navy"

export default function Resultados() {
  const r = useRecurso(cargar)
  const d = ("datos" in r && r.datos) || null
  const migas = [{ texto: "Gerencia" }, { texto: "Resultados" }]
  if (r.estado === "sin_permiso") return <Pagina titulo="Resultados" migas={migas}><SinPermiso /></Pagina>
  const simples = d?.indicadores.filter((i) => !i.por_segmento && !i.por_campana && i.id <= "KPI-06") ?? []
  const segmentos = Object.entries(d?.indicadores.find((i) => i.por_segmento)?.por_segmento ?? {})
  const campanas = d?.indicadores.find((i) => i.por_campana)?.por_campana ?? []
  const ultimo = d?.meses[d.meses.length - 1]

  return (
    <Pagina titulo="Resultados" migas={migas} descripcion={<>Cómo va el negocio: ventas, cierre y campañas.{r.cargadoEn && ` Actualizado ${r.cargadoEn.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}`}</>}
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_resultados" /><Button variant="outline" onClick={r.recargar}>Actualizar</Button></>}>
      {r.estado === "cargando" && !d && <CargandoTarjetas />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {d && (
        <div className="grid gap-5">
          {!d.correo_configurado && <p role="note" className="rounded-xl bg-[#fff5d9] px-4 py-3 text-sm text-[#8a5d00]"><b>El envío de correos no está configurado.</b> Las cotizaciones, invitaciones y enlaces de contraseña no salen solos; el equipo debe escribir a cada cliente desde la bandeja.</p>}
          <div className="-mb-5"><Kpis etiqueta="Hoy" id="kpis-resultados">
            <Kpi etiqueta="Sin responder" valor={d.hoy.sin_responder} detalle="En la bandeja" tono={d.hoy.sin_responder ? "alerta" : undefined} />
            <Kpi etiqueta="Por cerrar" valor={d.hoy.por_cerrar} detalle={`${pesos(d.hoy.valor_por_cerrar)} cotizados`} />
            <Kpi etiqueta="Ventas del mes" valor={ultimo ? pesos(ultimo.valor_cop) : "—"} detalle={ultimo ? `${nombreMes(ultimo.mes)} · ${ultimo.ventas} ${ultimo.ventas === 1 ? "venta" : "ventas"}` : undefined} />
            <Kpi etiqueta="Tasa de cierre" valor={num(d.indicadores.find((i) => i.id === "KPI-03")?.valor_actual ?? null, true)} detalle="Solicitudes del sistema" />
          </Kpis></div>
          <div className="flex flex-wrap gap-2">
            <Link href="/bandeja/" className={buttonVariants({ variant: "outline" })}>Ir a la bandeja</Link>
            <Link href="/existencias/" className={buttonVariants({ variant: "outline" })}>Ver existencias</Link>
          </div>

          <section id="indicadores" aria-labelledby="t-ind">
            <h2 id="t-ind" className={titulo}>Indicadores</h2>
            <TablaDatos titulo="Indicadores" filas={simples} clave={(i) => i.id} columnas={[
              { titulo: "Indicador", anchoMovil: true, celda: (i) => <b className="text-navy">{i.nombre}</b> },
              { titulo: "Antes", celda: (i) => num(i.linea_base, i.id !== "KPI-01") },
              { titulo: "Ahora", celda: (i) => <span><b>{num(i.valor_actual, i.id !== "KPI-01")}</b>{i.n != null && <span className="block text-[11px] text-[#6d7d8d]">sobre {i.n} {i.n === 1 ? "caso" : "casos"}</span>}</span> },
              { titulo: "Meta", celda: (i) => i.meta == null ? "Sin definir" : `${i.sentido === "menor" ? "Menos de" : i.sentido === "mayor" ? "Más de" : "Mínimo"} ${num(i.meta, i.id !== "KPI-01")}` },
              { titulo: "Estado", celda: (i) => { const c = cumple(i); return c === null ? <Insignia tono="neutro">—</Insignia> : c ? <Insignia tono="ok">Cumple</Insignia> : <Insignia tono="alerta">Por debajo</Insignia> } },
            ]} />
          </section>

          <div className="grid gap-5 lg:grid-cols-3">
            <section id="ventas-mes" className={caja} aria-labelledby="t-mes"><h2 id="t-mes" className={titulo}>Ventas por mes</h2>
              {d.meses.length ? <Barras filas={d.meses.map((m) => ({ clave: m.mes, etiqueta: `${nombreMes(m.mes)} (${m.ventas})`, valor: m.valor_cop, texto: pesos(m.valor_cop) }))} /> : <EstadoVacio titulo="Aún no hay ventas" />}</section>
            <section className={caja} aria-labelledby="t-mot"><h2 id="t-mot" className={titulo}>Por qué se pierden</h2>
              {d.motivos_perdida.length ? <Barras filas={d.motivos_perdida.map((m) => ({ clave: m.motivo, etiqueta: m.motivo, valor: m.n, texto: String(m.n) }))} /> : <EstadoVacio titulo="Sin pérdidas registradas" />}</section>
            <section className={caja} aria-labelledby="t-seg"><h2 id="t-seg" className={titulo}>Cierre por tipo de cliente</h2>
              <ul className="grid gap-3 text-sm">{segmentos.map(([s, v]) => (
                <li key={s} className="flex justify-between gap-3 border-b border-[#edf0f3] pb-2 last:border-0"><span>{s}<span className="block text-[11px] text-[#6d7d8d]">{v.cerradas} cerradas en el sistema</span></span>
                  <span className="text-right"><b className="text-navy">{num(v.valor_actual, true)}</b><span className="block text-[11px] text-[#6d7d8d]">antes {num(v.linea_base, true)}</span></span></li>
              ))}</ul></section>
          </div>

          <section className="min-w-0" aria-labelledby="t-camp"><h2 id="t-camp" className={titulo}>Campañas</h2>
            <p className="mb-3 text-sm text-muted-foreground">Conversión: ventas por cada 100 cotizaciones. ROAS: pesos vendidos por cada peso invertido; bajo 1 se vendió menos de lo que costó. Recuperadas: ventas a clientes que ya compraban antes de la campaña.</p>
            <div className="md:overflow-x-auto"><div className="md:min-w-[940px]">
            <TablaDatos titulo="Campañas" filas={campanas} clave={(c) => c.campana_id} columnas={[
              { titulo: "Campaña", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className={nota}>{c.campana_id} · {c.tipo} · {c.inversion_cop ? `inversión ${pesos(c.inversion_cop)}` : "sin inversión"}</span></span> },
              { titulo: "Contactos", celda: (c) => <span>{c.embudo.contactos}<span className={nota}>{c.talleres} {c.talleres === 1 ? "taller" : "talleres"}</span></span>, numerica: true },
              { titulo: "Cotizaciones", celda: (c) => c.embudo.cotizaciones, numerica: true },
              { titulo: "Ventas", celda: (c) => <span>{c.embudo.ventas}<span className={nota}>{pesos(c.valor_ventas_cop)}</span></span>, numerica: true },
              { titulo: "Conversión", celda: (c) => num(c.conversion_pct, true), numerica: true },
              { titulo: "Costo por venta", celda: (c) => c.costo_por_venta_cop == null ? "—" : pesos(c.costo_por_venta_cop), numerica: true },
              { titulo: "ROAS", celda: (c) => c.roas == null ? <Insignia tono="neutro">—</Insignia> : <Insignia tono={c.roas >= 1 ? "ok" : "peligro"}>{new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 }).format(c.roas)}</Insignia>, numerica: true },
              { titulo: "Recuperadas", celda: (c) => c.ventas_recuperadas, numerica: true },
            ]} />
            </div></div>
          </section>
        </div>
      )}
    </Pagina>
  )
}
