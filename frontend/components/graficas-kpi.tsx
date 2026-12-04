"use client"

import { Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { dosDecimales, num, type Campana, type Indicador } from "@/components/indicadores"

export type Version = { version: string; enviadas: number; conversion: number | null }
type Segmento = { segmento: string; linea_base: number | null; valor_actual: number | null }
type Punto = { nombre: string; valor: number | null }

const NAVY = "#10263d", AMBAR = "#f2a900", FONDO = "#e2e8ef"
const eje = { fontSize: 11, fill: "#4e6072" }

/** El dibujo es decorativo para lectores de pantalla: las mismas cifras van como texto debajo. Sin valor: «Sin datos», no cero. */
function Tarjeta({ id, titulo, hayDatos, cifras, children }: { id: string; titulo: string; hayDatos: boolean; cifras: [string, string][]; children: React.ReactElement }) {
  return (
    <figure className="flex min-w-0 flex-col rounded-2xl border border-line bg-white p-4">
      <figcaption className="mb-3 text-sm font-bold text-navy"><span className="block text-[11px] text-[#6d7d8d]">{id}</span>{titulo}</figcaption>
      <div aria-hidden className="h-52">
        {hayDatos ? <ResponsiveContainer width="100%" height="100%">{children}</ResponsiveContainer>
          : <p className="grid h-full place-items-center rounded-xl bg-[#f4f7fa] text-sm text-[#6d7d8d]">Sin datos</p>}
      </div>
      <dl className="mt-3 grid gap-1 text-xs">{cifras.map(([k, v]) => (
        <div key={k} className="flex justify-between gap-3"><dt className="min-w-0 break-words">{k}</dt><dd className="shrink-0 font-bold text-navy tabular-nums">{v}</dd></div>
      ))}</dl>
    </figure>
  )
}

/** Dona de un porcentaje: el valor de hoy o, si aún no hay, el de antes (se dice cuál). */
function Dona({ i }: { i: Indicador }) {
  const valor = i.valor_actual ?? i.linea_base
  const datos = [{ nombre: "Cumplido", valor: valor ?? 0 }, { nombre: "Resto", valor: 100 - (valor ?? 0) }]
  return (
    <Tarjeta id={i.id} titulo={i.nombre} hayDatos={valor != null}
      cifras={[["Antes", num(i.linea_base, true)], ["Ahora", num(i.valor_actual, true)], ["Meta", num(i.meta, true)]]}>
      <PieChart>
        <Pie data={datos} dataKey="valor" nameKey="nombre" innerRadius="62%" outerRadius="90%" startAngle={90} endAngle={-270} isAnimationActive={false}>
          <Cell fill={i.valor_actual == null ? AMBAR : NAVY} /><Cell fill={FONDO} />
        </Pie>
        <text x="50%" y="47%" textAnchor="middle" dominantBaseline="middle" fontSize={22} fontWeight={800} fill={NAVY}>{num(valor, true)}</text>
        <text x="50%" y="60%" textAnchor="middle" dominantBaseline="middle" fontSize={11} fill="#6d7d8d">{i.valor_actual == null ? "antes" : "ahora"}</text>
      </PieChart>
    </Tarjeta>
  )
}

function Barras({ id, titulo, datos, formato, tope }: { id: string; titulo: string; datos: Punto[]; formato: (v: number | null) => string; tope?: number }) {
  return (
    <Tarjeta id={id} titulo={titulo} hayDatos={datos.some((d) => d.valor != null)} cifras={datos.map((d) => [d.nombre, formato(d.valor)])}>
      <BarChart data={datos} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={FONDO} />
        <XAxis dataKey="nombre" tick={eje} interval={0} />
        <YAxis tick={eje} domain={[0, tope ?? "auto"]} />
        <Tooltip formatter={(v) => formato(Number(v))} />
        <Bar dataKey="valor" name="Valor" fill={NAVY} radius={[4, 4, 0, 0]} maxBarSize={48} isAnimationActive={false} />
      </BarChart>
    </Tarjeta>
  )
}

const pct = (v: number | null) => num(v, true)

/** Una gráfica por indicador (KPI-01…09), con los mismos datos de la página. El ROAS va sin umbral (SR-21). */
export function GraficasKpi({ indicadores, segmentos, campanas, versiones }: { indicadores: Indicador[]; segmentos: Segmento[]; campanas: Campana[]; versiones: Version[] }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {indicadores.map((i) => i.id === "KPI-01"
        ? <Barras key={i.id} id={i.id} titulo={i.nombre} formato={(v) => num(v, false)}
            datos={[{ nombre: "Antes", valor: i.linea_base }, { nombre: "Ahora", valor: i.valor_actual }, { nombre: "Meta", valor: i.meta }]} />
        : <Dona key={i.id} i={i} />)}
      <Tarjeta id="KPI-07" titulo="Conversión por segmento (%)" hayDatos={segmentos.some((s) => s.linea_base != null || s.valor_actual != null)}
        cifras={segmentos.flatMap((s): [string, string][] => [[`${s.segmento} · antes`, pct(s.linea_base)], [`${s.segmento} · ahora`, pct(s.valor_actual)]])}>
        <BarChart data={segmentos} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke={FONDO} />
          <XAxis dataKey="segmento" tick={eje} />
          <YAxis tick={eje} domain={[0, 100]} />
          <Tooltip formatter={(v) => pct(Number(v))} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          <Bar dataKey="linea_base" name="Antes" fill={AMBAR} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
          <Bar dataKey="valor_actual" name="Ahora" fill={NAVY} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false} />
        </BarChart>
      </Tarjeta>
      <Barras id="KPI-08" titulo="ROAS por campaña" formato={(v) => v == null ? "Sin datos" : dosDecimales(v)}
        datos={campanas.filter((c) => c.roas != null).map((c) => ({ nombre: c.campana_id, valor: c.roas }))} />
      <Barras id="KPI-09" titulo="Conversión por versión A/B del recordatorio (%)" formato={pct} tope={100}
        datos={versiones.map((v) => ({ nombre: `Versión ${v.version}`, valor: v.conversion }))} />
    </div>
  )
}
