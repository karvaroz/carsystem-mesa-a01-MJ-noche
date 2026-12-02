"use client"

import { useCallback, useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo, Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button, buttonVariants } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, dia, pesos } from "@/lib/api"
import { descargarCsv } from "@/lib/csv"
import { cn } from "@/lib/utils"

type Fila = { cliente_id: string; nombre: string; segmento: string; condicion_pago: string; correo: string | null; ultima_compra: string; dias_desde_ultima: number; frecuencia: number; valor_cop: number; r: number; f: number; m: number; grupo: string }

type Compras = { nombre: string; segmento: string; compras: { fecha: string; detalle: string; valor_cop: number; solicitud_id: number | null }[] }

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

function HistorialCliente({ cliente }: { cliente: Fila }) {
  const cargarCompras = useCallback(() => api<Compras>("GET", `/api/clientes/${cliente.cliente_id}/compras`), [cliente.cliente_id])
  const r = useRecurso(cargarCompras)
  if (r.estado === "error") return <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />
  if (r.estado !== "listo") return <CargandoTabla filas={3} />
  return (
    <ul className="grid max-h-[50vh] gap-1.5 overflow-y-auto text-sm">
      {r.datos.compras.map((c, i) => (
        <li key={i} className="flex flex-wrap justify-between gap-2 rounded-lg border border-[#edf0f3] px-3 py-2">
          <span><b className="text-navy">{dia(c.fecha)}</b> · {c.detalle}{c.solicitud_id && <span className="text-[#6d7d8d]"> · solicitud #{c.solicitud_id}</span>}</span>
          <span className="tabular-nums">{pesos(c.valor_cop)}</span>
        </li>
      ))}
    </ul>
  )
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
  const [ver, setVer] = useState<Fila | null>(null)
  const filas = useMemo(() => ("datos" in r && r.datos) || [], [r])
  const lista = useMemo(() => filas.filter((x) => (!grupo || x.grupo === grupo) && (!segmento || x.segmento === segmento)), [filas, grupo, segmento])
  const valorTotal = filas.reduce((s, x) => s + x.valor_cop, 0)
  const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Cartera RFM" }]

  function exportar() {
    descargarCsv(`cartera-rfm-${new Date().toISOString().slice(0, 10)}.csv`,
      ["Cliente", "Nombre", "Segmento", "Pago", "Última compra", "Días", "Compras", "Valor", "R", "F", "M", "Grupo", "Correo autorizado"],
      lista.map((x) => [x.cliente_id, x.nombre, x.segmento, x.condicion_pago, x.ultima_compra, x.dias_desde_ultima, x.frecuencia, x.valor_cop, x.r, x.f, x.m, x.grupo, x.correo ?? ""]))
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Cartera RFM" migas={migas}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Cartera RFM" migas={migas}
      descripcion="Clientes según Recencia (qué tan reciente fue su última compra), Frecuencia (cuántas veces compra) y valor Monetario. Cada uno de 1 a 3."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_rfm" /><Button variant="acento" onClick={exportar} disabled={!lista.length}>Exportar CSV</Button></>}>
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
          { titulo: "Cliente", anchoMovil: true, celda: (x) => <span><strong className="block">{x.nombre}</strong><span className="text-[11px] text-[#6d7d8d]">{x.cliente_id} · {x.segmento} · {x.condicion_pago}</span></span> },
          { titulo: "Última compra", celda: (x) => <span>{x.dias_desde_ultima === 0 ? "hoy" : `hace ${x.dias_desde_ultima} ${x.dias_desde_ultima === 1 ? "día" : "días"}`}<span className="block text-[11px] text-[#6d7d8d]">{dia(x.ultima_compra)}</span></span>, numerica: true },
          { titulo: "Compras", celda: (x) => x.frecuencia, numerica: true },
          { titulo: "Valor", celda: (x) => pesos(x.valor_cop), numerica: true },
          { titulo: "Puntaje", celda: (x) => (
            <span className="flex flex-wrap gap-x-2.5 gap-y-1">
              <Puntaje letra="R" valor={x.r} ayuda="Recencia" /><Puntaje letra="F" valor={x.f} ayuda="Frecuencia" /><Puntaje letra="M" valor={x.m} ayuda="Valor" />
            </span>
          ) },
          { titulo: "Grupo", celda: (x) => <Insignia tono={TONO[x.grupo] ?? "neutro"}>{x.grupo}</Insignia> },
          { titulo: "Acciones", sinEtiquetaMovil: true, anchoMovil: true, celda: (x) => (
            <span className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => setVer(x)} aria-label={`Ver compras de ${x.nombre}`}>Ver compras</Button>
              {x.correo
                ? <a className={buttonVariants({ size: "sm", variant: "outline" })} href={`mailto:${x.correo}?subject=${encodeURIComponent("Carsystem Repuestos")}`}>Escribir</a>
                : <span className="text-[11px] text-[#6d7d8d]" title="Ley 1581: solo se contacta a quien aceptó recibir seguimiento y no se dio de baja.">Sin autorización de contacto</span>}
            </span>
          ) },
        ]} /></div>
      )}
      <p className="mt-3.5 text-[11px] text-[#6d7d8d]">Solo gerencia ve esta cartera (SEC-13). Los días se cuentan hasta hoy. Los puntajes comparan a los clientes entre sí (terciles): un «Campeón» es de los más recientes de la cartera, aunque lleve semanas sin comprar; mire también la fecha.</p>
      <Dialog open={ver !== null} onOpenChange={(o) => { if (!o) setVer(null) }}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Compras de {ver?.nombre}</DialogTitle>
            <DialogDescription>{ver?.cliente_id} · {ver?.segmento} · {ver?.frecuencia} compras por {pesos(ver?.valor_cop)}</DialogDescription>
          </DialogHeader>
          {ver && <HistorialCliente key={ver.cliente_id} cliente={ver} />}
        </DialogContent>
      </Dialog>
    </Pagina>
  )
}
