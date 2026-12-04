"use client"

import Link from "next/link"
import { useCallback, useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo, Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, fecha, pesos } from "@/lib/api"
import { textoReservadas } from "@/lib/bandeja"
import { agregar } from "@/lib/cotizacion"
import { descargarCsv } from "@/lib/csv"
import { cn } from "@/lib/utils"

type Fila = { // reservado falta mientras responde una API anterior al pedido web
  sku: string; producto: string; categoria: string; marca: string; precio_cop: number; ubicacion: string
  existencias: number; reservado?: number; stock_minimo: number; tiempo_reposicion_dias: number; reorden: boolean
}
const PASOS: DriveStep[] = [
  { element: "#kpis-existencias", popover: { title: "Resumen del inventario", description: "Referencias, unidades, cuántas están en o bajo el mínimo y el valor a precio de lista." } },
  { element: "#filtros-existencias", popover: { title: "Buscar y priorizar", description: "Filtre las que hay que reordenar. El orden por urgencia pone primero las de reposición más lenta." } },
  { element: "#tabla-existencias", popover: { title: "Existencias frente al mínimo", description: "La barra compara el saldo con el mínimo. «Reservadas» son las unidades del saldo que apartan los pedidos web. «Movimientos» muestra de dónde sale el saldo; gerencia registra ahí entradas y conteos. «+ Cotizar» es para venderla a un cliente." } },
  { element: "#exportar-existencias", popover: { title: "Llévelo a Excel", description: "Exporta la vista filtrada en CSV para el pedido al proveedor." } },
]
type Mov = { id: number; tipo: string; cantidad: number; nota: string | null; creado_en: string; usuario: string | null; solicitud_id: number | null }
const TIPO_MOV: Record<string, string> = { saldo_inicial: "Saldo inicial", entrada: "Entrada de mercancía", salida_venta: "Venta", ajuste_conteo: "Ajuste por conteo", devolucion: "Devolución", garantia: "Garantía" }

function Movimientos({ sku }: { sku: string }) {
  const cargarMov = useCallback(() => api<Mov[]>("GET", `/api/existencias/${sku}/movimientos`), [sku])
  const r = useRecurso(cargarMov)
  if (r.estado === "error") return <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />
  if (r.estado !== "listo") return <CargandoTabla filas={3} />
  return (
    <ul className="grid max-h-[45vh] gap-1.5 overflow-y-auto text-sm">
      {r.datos.map((m) => (
        <li key={m.id} className="flex justify-between gap-3 rounded-lg border border-[#edf0f3] px-3 py-2">
          <span className="min-w-0"><b className="text-navy">{TIPO_MOV[m.tipo] ?? m.tipo}</b>{m.solicitud_id && ` · solicitud #${m.solicitud_id}`}
            <span className="block text-[11px] break-words text-[#6d7d8d]">{fecha(m.creado_en)} · {m.usuario ?? "sistema"}{m.nota && ` · ${m.nota}`}</span></span>
          <b className={cn("tabular-nums", m.cantidad < 0 ? "text-[#b3261e]" : "text-ok")}>{m.cantidad > 0 ? "+" : ""}{m.cantidad}</b>
        </li>
      ))}
    </ul>
  )
}

type Orden = "urgencia" | "sku" | "existencias" | "reposicion"

const cargar = () => api<Fila[]>("GET", "/api/existencias")
const numero = (n: number) => new Intl.NumberFormat("es-CO").format(n)

function BarraStock({ f }: { f: Fila }) {
  const pct = Math.max(4, Math.min(100, Math.round((f.existencias / Math.max(f.stock_minimo, 1)) * 50)))
  return (
    <span className="block"><span className="flex items-center gap-2 md:min-w-[130px]">
      <b className={cn("tabular-nums", f.reorden ? "text-[#b3261e]" : "text-navy")}>{f.existencias}</b>
      <span className="relative h-1.5 max-w-[110px] min-w-14 flex-1 overflow-hidden rounded-full bg-[#e2e8ef]" aria-hidden>
        <i className={cn("block h-full rounded-full", f.reorden ? "bg-[#e2a100]" : "bg-ok")} style={{ width: `${pct}%` }} />
        <i className="absolute inset-y-0 left-1/2 w-0.5 bg-navy" />
      </span>
    </span>{textoReservadas(f.reservado) && <span className="block text-[11px] text-[#4e6072]">{textoReservadas(f.reservado)}</span>}</span>
  )
}

export default function Existencias() {
  const avisos = useAvisos()
  const r = useRecurso(cargar)
  const { usuario } = useSesion()
  const esGerencia = usuario?.rol === "gerencia"
  const manejar = useManejarError()
  const [mover, setMover] = useState<{ f: Fila; tipo: "entrada" | "conteo"; cantidad: string; nota: string } | null>(null)
  const [verMov, setVerMov] = useState<Fila | null>(null)
  const [ocupado, setOcupado] = useState(false)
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

  async function registrar(e: React.FormEvent) {
    e.preventDefault()
    if (!mover) return
    setOcupado(true)
    try {
      const res = await api<{ antes: number; existencias: number }>("POST", `/api/existencias/${mover.f.sku}/movimientos`, { tipo: mover.tipo, cantidad: Number(mover.cantidad), nota: mover.nota })
      avisos.exito(`${mover.f.sku}: ${res.antes} → ${res.existencias} unidades.`)
      setMover(null)
      r.recargar()
    } catch (ex) { manejar(ex) } finally { setOcupado(false) }
  }
  const cantidad = mover && mover.cantidad !== "" ? Number(mover.cantidad) : null
  const queda = mover && cantidad !== null ? (mover.tipo === "entrada" ? mover.f.existencias + cantidad : cantidad) : null

  const porReordenar = filas.filter((f) => f.reorden).length

  function exportar() {
    descargarCsv(`existencias-${new Date().toISOString().slice(0, 10)}.csv`,
      ["SKU", "Producto", "Categoría", "Marca", "Ubicación", "Existencias", "Reservado", "Mínimo", "Reposición (días)", "Estado"],
      lista.map((f) => [f.sku, f.producto, f.categoria, f.marca, f.ubicacion, f.existencias, f.reservado ?? "", f.stock_minimo, f.tiempo_reposicion_dias, f.reorden ? "Reordenar" : "OK"]))
    avisos.exito(`Se descargó el CSV con ${lista.length} referencias.`)
  }

  return (
    <Pagina titulo="Existencias en bodega"
      descripcion={<>Saldo calculado desde los movimientos de inventario {r.cargadoEn && <> · Actualizado {r.cargadoEn.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}</>}</>}
      acciones={r.estado !== "sin_permiso" && <>
        <BotonGuia pasos={PASOS} clave="carsystem_guia_existencias" />
        <Button variant="outline" onClick={r.recargar}>Actualizar</Button>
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
                { titulo: "Acciones", sinEtiquetaMovil: true, anchoMovil: true, celda: (f) => (
                  <span className="flex flex-wrap gap-2">
                    {esGerencia && <Button size="sm" variant={f.reorden ? "acento" : "outline"} onClick={() => setMover({ f, tipo: "entrada", cantidad: "", nota: "" })} aria-label={`Registrar entrada o conteo de ${f.sku}`}>Entrada o conteo</Button>}
                    <Button size="sm" variant="outline" onClick={() => setVerMov(f)} aria-label={`Movimientos de ${f.sku}`}>Movimientos</Button>
                    <Button size="sm" variant="ghost" onClick={() => {
                      const res = agregar({ sku: f.sku, producto: f.producto, precio_cop: f.precio_cop })
                      if (res === "lleno") avisos.error("La cotización ya tiene 5 referencias, el máximo por solicitud.")
                      else avisos.exito(`${f.producto} agregado a la cotización.`)
                    }} aria-label={`Agregar ${f.sku} a una cotización`}>+ Cotizar</Button>
                  </span>
                ) },
              ]} /></div>
          )}
          <div className="mt-3.5 flex flex-wrap gap-x-5 gap-y-1 text-[11px] text-[#6d7d8d]">
            <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-ok" /> Sobre el mínimo</span>
            <span className="flex items-center gap-1.5"><i className="size-2 rounded-full bg-[#e2a100]" /> En o bajo el mínimo · requiere reorden</span>
            <span>En la barra, la marca del centro es el mínimo. <Link href="/solicitud/" className="underline">Ver cotización</Link></span>
          </div>
          <Dialog open={mover !== null} onOpenChange={(o) => { if (!o && !ocupado) setMover(null) }}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Existencias de {mover?.f.sku}</DialogTitle>
                <DialogDescription>{mover?.f.producto} · ahora hay {mover?.f.existencias} (mínimo {mover?.f.stock_minimo}). Queda en la auditoría con su usuario.</DialogDescription>
              </DialogHeader>
              {mover && (
                <form id="form-mover" onSubmit={registrar} className="grid gap-4 text-sm">
                  <fieldset className="grid gap-2">
                    <legend className="mb-1 font-medium">¿Qué va a registrar?</legend>
                    <label className="flex items-start gap-2"><input type="radio" name="tipo-mov" className="mt-1 accent-navy" checked={mover.tipo === "entrada"} onChange={() => setMover({ ...mover, tipo: "entrada" })} />
                      <span><b>Entrada de mercancía</b>: se suma a lo que hay.</span></label>
                    <label className="flex items-start gap-2"><input type="radio" name="tipo-mov" className="mt-1 accent-navy" checked={mover.tipo === "conteo"} onChange={() => setMover({ ...mover, tipo: "conteo" })} />
                      <span><b>Conteo físico</b>: el saldo queda en lo que contó.</span></label>
                  </fieldset>
                  <div className="grid gap-1.5"><Label htmlFor="cantidad-mov">{mover.tipo === "entrada" ? "Unidades que llegaron" : "Unidades contadas"} <span className="text-destructive">*</span></Label>
                    <Input id="cantidad-mov" type="number" inputMode="numeric" required min={mover.tipo === "entrada" ? 1 : 0} max={10000} step={1} value={mover.cantidad} onChange={(e) => setMover({ ...mover, cantidad: e.target.value })} /></div>
                  <div className="grid gap-1.5"><Label htmlFor="nota-mov">Motivo o soporte <span className="text-destructive">*</span></Label>
                    <Input id="nota-mov" required minLength={3} maxLength={200} placeholder={mover.tipo === "entrada" ? "Ej. Factura 1234 de Frenotec" : "Ej. Conteo mensual; dos unidades dañadas"} value={mover.nota} onChange={(e) => setMover({ ...mover, nota: e.target.value })} /></div>
                  {queda !== null && <p aria-live="polite" className="rounded-lg bg-muted/60 p-3">Quedará en <b className="text-navy">{queda}</b> ({queda >= mover.f.existencias ? "+" : ""}{queda - mover.f.existencias}){queda <= mover.f.stock_minimo && " · sigue en o bajo el mínimo"}</p>}
                </form>
              )}
              <DialogFooter>
                <Button variant="outline" onClick={() => setMover(null)} disabled={ocupado}>Cancelar</Button>
                <Button type="submit" form="form-mover" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : "Registrar"}</Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
          <Dialog open={verMov !== null} onOpenChange={(o) => { if (!o) setVerMov(null) }}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Movimientos de {verMov?.sku}</DialogTitle>
                <DialogDescription>{verMov?.producto} · saldo {verMov?.existencias}. Últimos 50.</DialogDescription>
              </DialogHeader>
              {verMov && <Movimientos key={verMov.sku} sku={verMov.sku} />}
            </DialogContent>
          </Dialog>
        </>
      )}
    </Pagina>
  )
}
