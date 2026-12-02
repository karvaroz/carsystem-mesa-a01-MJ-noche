"use client"

import Link from "next/link"
import { useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo, Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, pesos } from "@/lib/api"
import { agregar } from "@/lib/cotizacion"
import { descargarCsv } from "@/lib/csv"
import { cn } from "@/lib/utils"

type Fila = {
  sku: string; producto: string; categoria: string; marca: string; precio_cop: number; ubicacion: string
  existencias: number; stock_minimo: number; tiempo_reposicion_dias: number; reorden: boolean
}
const PASOS: DriveStep[] = [
  { element: "#kpis-existencias", popover: { title: "Resumen del inventario", description: "Referencias, unidades, cuántas están en o bajo el mínimo y el valor a precio de lista." } },
  { element: "#filtros-existencias", popover: { title: "Buscar y priorizar", description: "Filtre las que hay que reordenar. El orden por urgencia pone primero las de reposición más lenta." } },
  { element: "#tabla-existencias", popover: { title: "Existencias frente al mínimo", description: "La barra compara el saldo con el mínimo. «+ Cotizar» agrega la referencia a una cotización para un cliente de mostrador." } },
  { element: "#exportar-existencias", popover: { title: "Llévelo a Excel", description: "Exporta la vista filtrada en CSV para el pedido al proveedor." } },
]
type Orden = "urgencia" | "sku" | "existencias" | "reposicion"

const cargar = () => api<Fila[]>("GET", "/api/existencias")
const numero = (n: number) => new Intl.NumberFormat("es-CO").format(n)

function BarraStock({ f }: { f: Fila }) {
  const pct = Math.max(6, Math.min(100, Math.round((f.existencias / Math.max(f.stock_minimo, 1)) * 100)))
  return (
    <span className="flex min-w-[130px] items-center justify-end gap-2 md:justify-start">
      <b className={cn("tabular-nums", f.reorden ? "text-[#b3261e]" : "text-navy")}>{f.existencias}</b>
      <span className="h-1.5 max-w-[110px] min-w-14 flex-1 overflow-hidden rounded-full bg-[#eef2f6]" aria-hidden>
        <i className={cn("block h-full rounded-full", f.reorden ? "bg-[#e2a100]" : "bg-ok")} style={{ width: `${pct}%` }} />
      </span>
    </span>
  )
}

export default function Existencias() {
  const avisos = useAvisos()
  const r = useRecurso(cargar)
  const [actualizado, setActualizado] = useState(() => new Date())
  const [texto, setTexto] = useState("")
  const [estado, setEstado] = useState<"todos" | "reorden" | "ok">("todos")
  const [orden, setOrden] = useState<Orden>("urgencia")
  const filas = useMemo(() => ("datos" in r && r.datos) || [], [r])

  const lista = useMemo(() => {
    const q = texto.trim().toLowerCase()
    const l = filas.filter((f) =>
      (!q || `${f.sku} ${f.producto} ${f.ubicacion} ${f.marca} ${f.categoria}`.toLowerCase().includes(q)) &&
      (estado === "todos" || (estado === "reorden") === f.reorden))
    if (orden === "sku") l.sort((a, b) => a.sku.localeCompare(b.sku))
    if (orden === "existencias") l.sort((a, b) => a.existencias - b.existencias)
    if (orden === "reposicion") l.sort((a, b) => b.tiempo_reposicion_dias - a.tiempo_reposicion_dias)
    if (orden === "urgencia") l.sort((a, b) => Number(b.reorden) - Number(a.reorden) || b.tiempo_reposicion_dias - a.tiempo_reposicion_dias)
    return l
  }, [filas, texto, estado, orden])

  const porReordenar = filas.filter((f) => f.reorden).length

  function exportar() {
    descargarCsv(`existencias-${new Date().toISOString().slice(0, 10)}.csv`,
      ["SKU", "Producto", "Categoría", "Marca", "Ubicación", "Existencias", "Mínimo", "Reposición (días)", "Estado"],
      lista.map((f) => [f.sku, f.producto, f.categoria, f.marca, f.ubicacion, f.existencias, f.stock_minimo, f.tiempo_reposicion_dias, f.reorden ? "Reordenar" : "OK"]))
    avisos.exito(`Se descargó el CSV con ${lista.length} referencias.`)
  }

  return (
    <Pagina titulo="Existencias en bodega"
      descripcion={<>Saldo calculado desde los movimientos de inventario · Actualizado <span suppressHydrationWarning>{actualizado.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}</span></>}
      acciones={r.estado !== "sin_permiso" && <>
        <BotonGuia pasos={PASOS} clave="carsystem_guia_existencias" listo={filas.length > 0} />
        <Button variant="outline" onClick={() => { r.recargar(); setActualizado(new Date()) }}>Actualizar</Button>
        <Button id="exportar-existencias" variant="acento" onClick={exportar} disabled={!lista.length}>Exportar CSV</Button>
      </>}>
      {r.estado === "sin_permiso" ? <SinPermiso /> : (
        <>
          <Kpis etiqueta="Resumen de inventario" id="kpis-existencias">
            <Kpi etiqueta="Referencias" valor={filas.length ? numero(filas.length) : "—"} detalle="SKU activos en catálogo" />
            <Kpi etiqueta="Unidades en bodega" valor={filas.length ? numero(filas.reduce((s, f) => s + f.existencias, 0)) : "—"} detalle="Suma de existencias" />
            <Kpi etiqueta="Por reordenar" valor={filas.length ? numero(porReordenar) : "—"} detalle="En o bajo el mínimo" tono={porReordenar ? "alerta" : undefined} />
            <Kpi etiqueta="Valor inventario" valor={filas.length ? pesos(filas.reduce((s, f) => s + f.precio_cop * f.existencias, 0)) : "—"} detalle="Precio de lista × existencias" />
          </Kpis>

          <BarraHerramientas id="filtros-existencias" resultado={filas.length ? `${lista.length} de ${filas.length} referencias` : undefined}>
            <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar existencias"
              placeholder="Buscar por SKU, producto o ubicación…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
            <select aria-label="Filtrar por estado" value={estado} onChange={(e) => setEstado(e.target.value as typeof estado)} className={claseCampo}>
              <option value="todos">Todos los estados</option>
              <option value="reorden">Solo por reordenar</option>
              <option value="ok">Solo OK</option>
            </select>
            <select aria-label="Ordenar" value={orden} onChange={(e) => setOrden(e.target.value as Orden)} className={claseCampo}>
              <option value="urgencia">Ordenar: urgencia primero</option>
              <option value="sku">SKU A–Z</option>
              <option value="existencias">Existencias: menor a mayor</option>
              <option value="reposicion">Reposición: mayor a menor</option>
            </select>
          </BarraHerramientas>

          {r.estado === "cargando" && !filas.length && <CargandoTabla />}
          {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
          {filas.length > 0 && lista.length === 0 && (
            <EstadoVacio titulo="No hay referencias que coincidan" texto="Cambie la búsqueda o el filtro de estado."
              accion={<Button variant="outline" onClick={() => { setTexto(""); setEstado("todos") }}>Limpiar filtros</Button>} />
          )}
          {lista.length > 0 && (
            <div id="tabla-existencias"><TablaDatos titulo="Existencias por referencia" filas={lista} clave={(f) => f.sku}
              claseFila={(f) => (f.reorden ? "border-[#f3dfb0] bg-[#fffdf7] md:bg-[#fffcf4] md:hover:bg-[#fff8e6]" : undefined)}
              columnas={[
                { titulo: "SKU", celda: (f) => <span className="text-xs font-extrabold whitespace-nowrap text-navy">{f.sku}</span> },
                { titulo: "Producto", celda: (f) => <span><strong className="block font-bold">{f.producto}</strong><span className="text-[11px] text-[#6d7d8d]">{f.categoria} · {f.marca}</span></span> },
                { titulo: "Ubicación", celda: (f) => <span className="text-xs text-[#5b6b7b]">{f.ubicacion}</span> },
                { titulo: "Existencias", celda: (f) => <BarraStock f={f} /> },
                { titulo: "Mínimo", celda: (f) => f.stock_minimo, numerica: true },
                { titulo: "Reposición (días)", celda: (f) => f.tiempo_reposicion_dias, numerica: true },
                { titulo: "Estado", celda: (f) => <Insignia tono={f.reorden ? "peligro" : "ok"}>{f.reorden ? "Reordenar" : "OK"}</Insignia> },
                { titulo: "Acción", sinEtiquetaMovil: true, celda: (f) => (
                  <Button size="sm" variant="outline" className="hover:border-amber hover:bg-amber" onClick={() => {
                    const res = agregar({ sku: f.sku, producto: f.producto, precio_cop: f.precio_cop })
                    if (res === "lleno") avisos.error("La cotización ya tiene 5 referencias, el máximo por solicitud.")
                    else avisos.exito(`${f.producto} agregado a la cotización.`)
                  }}>+ Cotizar</Button>
                ) },
              ]} /></div>
          )}
          <div className="mt-3.5 flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-[#6d7d8d]">
            <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-ok" /> Sobre el mínimo</span>
            <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-[#e2a100]" /> En o bajo el mínimo · requiere reorden</span>
            <span>La barra compara las existencias con el mínimo definido. <Link href="/solicitud/" className="underline">Ver cotización</Link></span>
          </div>
        </>
      )}
    </Pagina>
  )
}
