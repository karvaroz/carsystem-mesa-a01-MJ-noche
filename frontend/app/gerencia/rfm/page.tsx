"use client"

import { useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo, Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { api, pesos } from "@/lib/api"
import { cn } from "@/lib/utils"

type Fila = { cliente_id: string; nombre: string; segmento: string; condicion_pago: string; dias_desde_ultima: number; frecuencia: number; valor_cop: number; r: number; f: number; m: number; grupo: string }

const cargar = () => api<Fila[]>("GET", "/api/rfm")
const PASOS: DriveStep[] = [
  { element: "#kpis-rfm", popover: { title: "Su cartera", description: "Campeones: compran seguido, hace poco y mucho. En riesgo: valiosos que dejaron de comprar; conviene contactarlos." } },
  { element: "#filtros-rfm", popover: { title: "Filtre por grupo o segmento", description: "Por ejemplo: talleres en riesgo para una campaña de reactivación." } },
  { element: "#tabla-rfm", popover: { title: "Puntajes R, F y M", description: "Cada barra va de 1 a 3: Recencia (última compra), Frecuencia (cuántas compras) y valor Monetario." } },
]
const GRUPOS = ["Campeón", "Leal", "Nuevo o reciente", "En riesgo", "Por reactivar"] as const
const TONO: Record<string, "ok" | "info" | "alerta" | "peligro" | "neutro"> = {
  "Campeón": "ok", "Leal": "info", "Nuevo o reciente": "neutro", "En riesgo": "alerta", "Por reactivar": "peligro",
}

function Puntaje({ letra, valor, ayuda }: { letra: string; valor: number; ayuda: string }) {
  return (
    <span title={ayuda} className="inline-flex items-center gap-1 text-xs">
      <b className="text-[#6d7d8d]">{letra}</b>
      <span aria-label={`${ayuda}: ${valor} de 3`} className="flex gap-0.5">
        {[1, 2, 3].map((n) => <i key={n} className={cn("size-2 rounded-sm", n <= valor ? "bg-navy" : "bg-[#e2e8ef]")} />)}
      </span>
    </span>
  )
}

export default function Rfm() {
  const r = useRecurso(cargar)
  const [grupo, setGrupo] = useState("")
  const [segmento, setSegmento] = useState("")
  const filas = useMemo(() => ("datos" in r && r.datos) || [], [r])
  const lista = useMemo(() => filas.filter((x) => (!grupo || x.grupo === grupo) && (!segmento || x.segmento === segmento)), [filas, grupo, segmento])
  const valorTotal = filas.reduce((s, x) => s + x.valor_cop, 0)
  const migas = [{ texto: "Gerencia" }, { texto: "Cartera RFM" }]

  if (r.estado === "sin_permiso") return <Pagina titulo="Cartera RFM" migas={migas}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Cartera RFM" migas={migas}
      descripcion="Clientes según Recencia (qué tan reciente fue su última compra), Frecuencia (cuántas veces compra) y valor Monetario. Cada uno de 1 a 3."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_rfm" listo={filas.length > 0} />}>
      <Kpis etiqueta="Resumen de la cartera" id="kpis-rfm">
        <Kpi etiqueta="Clientes con compras" valor={filas.length || "—"} />
        <Kpi etiqueta="Campeones" valor={filas.filter((x) => x.grupo === "Campeón").length} detalle="Recientes, frecuentes y de alto valor" />
        <Kpi etiqueta="En riesgo" valor={filas.filter((x) => x.grupo === "En riesgo").length} detalle="Valiosos pero sin compras recientes" tono="alerta" />
        <Kpi etiqueta="Valor total" valor={filas.length ? pesos(valorTotal) : "—"} detalle="Histórico + ventas del MVP" />
      </Kpis>
      <BarraHerramientas id="filtros-rfm" resultado={filas.length ? `${lista.length} de ${filas.length} clientes` : undefined}>
        <select aria-label="Filtrar por grupo" value={grupo} onChange={(e) => setGrupo(e.target.value)} className={claseCampo}>
          <option value="">Todos los grupos</option>
          {GRUPOS.map((g) => <option key={g}>{g}</option>)}
        </select>
        <select aria-label="Filtrar por segmento" value={segmento} onChange={(e) => setSegmento(e.target.value)} className={claseCampo}>
          <option value="">Todos los segmentos</option>
          <option>Taller</option>
          <option>Particular</option>
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !filas.length && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {filas.length > 0 && lista.length === 0 && <EstadoVacio titulo="Ningún cliente en ese filtro" />}
      {lista.length > 0 && (
        <div id="tabla-rfm"><TablaDatos titulo="Clientes por grupo RFM" filas={lista} clave={(x) => x.cliente_id} columnas={[
          { titulo: "Cliente", celda: (x) => <span><strong className="block">{x.nombre}</strong><span className="text-[11px] text-[#6d7d8d]">{x.cliente_id} · {x.segmento} · {x.condicion_pago}</span></span> },
          { titulo: "Última compra", celda: (x) => `hace ${x.dias_desde_ultima} días`, numerica: true },
          { titulo: "Compras", celda: (x) => x.frecuencia, numerica: true },
          { titulo: "Valor", celda: (x) => pesos(x.valor_cop), numerica: true },
          { titulo: "Puntaje", celda: (x) => (
            <span className="flex flex-wrap justify-end gap-3 md:justify-start">
              <Puntaje letra="R" valor={x.r} ayuda="Recencia" /><Puntaje letra="F" valor={x.f} ayuda="Frecuencia" /><Puntaje letra="M" valor={x.m} ayuda="Valor" />
            </span>
          ) },
          { titulo: "Grupo", celda: (x) => <Insignia tono={TONO[x.grupo] ?? "neutro"}>{x.grupo}</Insignia> },
        ]} /></div>
      )}
      <p className="mt-3.5 text-[11px] text-[#6d7d8d]">Solo gerencia ve esta cartera (SEC-13). Los puntajes se calculan por terciles entre los clientes con compras.</p>
    </Pagina>
  )
}
