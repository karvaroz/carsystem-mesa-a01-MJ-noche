"use client"

import { useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { DialogoFotosProducto } from "@/components/fotos"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, pesos } from "@/lib/api"
import { cn } from "@/lib/utils"

type Producto = { sku: string; producto: string; precio_cop: number; costo_promedio_cop: number }
type Regla = { id: number; tipo: "segmento" | "oferta"; segmento: string | null; sku: string | null; porcentaje: number; vigente_desde: string | null; vigente_hasta: string | null; activo: number }
type Datos = { productos: Producto[]; reglas: Regla[] }

const cargar = async (): Promise<Datos> => {
  const [productos, reglas] = await Promise.all([api<Producto[]>("GET", "/api/productos"), api<Regla[]>("GET", "/api/reglas-precio")])
  return { productos, reglas }
}
const PASOS: DriveStep[] = [
  { element: "#tabla-precios", popover: { title: "Precios de lista", description: "Edite el precio y guarde: se pide confirmación con el precio anterior y el nuevo. El margen se recalcula mientras escribe." } },
  { element: "#reglas", popover: { title: "Reglas de descuento", description: "Segmento (permanente, p. ej. talleres) y oferta (temporal). Se suman y nunca bajan del costo + margen mínimo." } },
  { element: "#nueva-regla", popover: { title: "Crear una regla", description: "Para una oferta, indique fechas y, si quiere, una sola referencia." } },
]
const margen = (precio: number, costo: number) => (costo > 0 ? Math.round((precio / costo - 1) * 100) : null)
const sin = (o: Record<string, string>, k: string) => Object.fromEntries(Object.entries(o).filter(([c]) => c !== k))
const REGLA_VACIA = { tipo: "segmento", segmento: "", sku: "", porcentaje: "", vigente_desde: "", vigente_hasta: "" }

export default function Precios() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const r = useRecurso(cargar)
  const [editados, setEditados] = useState<Record<string, string>>({})
  const [texto, setTexto] = useState("")
  const [conFotos, setConFotos] = useState<Producto | null>(null)
  const [nueva, setNueva] = useState(REGLA_VACIA)
  const [errorRegla, setErrorRegla] = useState("")
  const datos = ("datos" in r && r.datos) || null

  const productos = useMemo(() => {
    const q = texto.trim().toLowerCase()
    return (datos?.productos ?? []).filter((p) => !q || `${p.sku} ${p.producto}`.toLowerCase().includes(q))
  }, [datos, texto])

  function guardarPrecio(p: Producto) {
    const nuevo = Number(editados[p.sku])
    if (!Number.isFinite(nuevo) || nuevo <= 0) { avisos.error("Escriba un precio mayor que cero."); return }
    const m = margen(nuevo, p.costo_promedio_cop)
    confirmar({
      titulo: `¿Cambiar el precio de ${p.sku}?`,
      descripcion: (
        <div className="grid gap-2 text-sm">
          <p>{p.producto}: <s>{pesos(p.precio_cop)}</s> → <b className="text-navy">{pesos(nuevo)}</b></p>
          <p>Margen sobre el costo promedio: <b>{m}%</b>.{m !== null && m < 20 && " Está bajo el margen mínimo: el sistema nunca cotizará por debajo de costo + margen mínimo, aunque la lista sea menor."}</p>
          <p className="text-xs">El cambio queda registrado en la auditoría con su usuario y la hora.</p>
        </div>
      ),
      accion: "Cambiar precio",
      alConfirmar: async () => {
        try {
          await api("PUT", `/api/productos/${p.sku}/precio`, { precio_cop: nuevo })
          avisos.exito(`Precio de ${p.sku} actualizado a ${pesos(nuevo)}.`)
          setEditados((e) => sin(e, p.sku))
          r.recargar()
        } catch (e) { manejar(e) }
      },
    })
  }

  function alternarRegla(g: Regla) {
    confirmar({
      titulo: g.activo ? "¿Desactivar esta regla?" : "¿Activar esta regla?",
      descripcion: `${g.tipo === "segmento" ? "Descuento de segmento" : "Oferta"} del ${g.porcentaje}% para ${g.segmento ?? "todos los segmentos"}${g.sku ? ` en ${g.sku}` : ""}. Las próximas cotizaciones usarán el cambio.`,
      accion: g.activo ? "Desactivar" : "Activar",
      peligro: !!g.activo,
      alConfirmar: async () => {
        try {
          const { tipo, segmento, sku, porcentaje, vigente_desde, vigente_hasta } = g
          await api("PUT", `/api/reglas-precio/${g.id}`, { tipo, segmento, sku, porcentaje, vigente_desde, vigente_hasta, activo: !g.activo })
          avisos.exito("Regla actualizada.")
          r.recargar()
        } catch (e) { manejar(e) }
      },
    })
  }

  async function crearRegla(e: React.FormEvent) {
    e.preventDefault()
    setErrorRegla("")
    if (nueva.tipo === "segmento" && !nueva.segmento) { setErrorRegla("Una regla de segmento necesita el segmento."); return }
    if (nueva.vigente_desde && nueva.vigente_hasta && nueva.vigente_hasta < nueva.vigente_desde) { setErrorRegla("La fecha final es anterior a la inicial."); return }
    try {
      await api("POST", "/api/reglas-precio", { tipo: nueva.tipo, segmento: nueva.segmento || null, sku: nueva.sku || null,
        porcentaje: Number(nueva.porcentaje), vigente_desde: nueva.vigente_desde || null, vigente_hasta: nueva.vigente_hasta || null })
      setNueva(REGLA_VACIA)
      avisos.exito("Regla creada.")
      r.recargar()
    } catch (ex) { setErrorRegla(manejar(ex)) }
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Precios y reglas" migas={[{ texto: "Gerencia" }, { texto: "Precios y reglas" }]}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Precios y reglas" migas={[{ texto: "Gerencia" }, { texto: "Precios y reglas" }]}
      descripcion="Precio de lista con IVA incluido. Cada cambio queda en la auditoría."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_precios" listo={!!datos} />}>
      <section id="tabla-precios" aria-labelledby="t-precios" className="mb-8">
        <h2 id="t-precios" className="mb-3 text-lg font-bold text-navy">Precios de lista</h2>
        <BarraHerramientas resultado={datos ? `${productos.length} de ${datos.productos.length} referencias` : undefined}>
          <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar referencia"
            placeholder="Buscar por SKU o producto…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
        </BarraHerramientas>
        {r.estado === "cargando" && !datos && <CargandoTabla />}
        {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
        {datos && productos.length === 0 && <EstadoVacio titulo="Ninguna referencia coincide" />}
        {productos.length > 0 && (
          <TablaDatos titulo="Precios de lista" filas={productos} clave={(p) => p.sku} columnas={[
            { titulo: "SKU", celda: (p) => <b className="text-xs text-navy">{p.sku}</b> },
            { titulo: "Producto", celda: (p) => p.producto },
            { titulo: "Costo promedio", celda: (p) => pesos(p.costo_promedio_cop), numerica: true },
            { titulo: "Precio de lista", celda: (p) => (
              <span className="flex items-center justify-end gap-2 md:justify-start">
                <Input type="number" min={1} className="w-32 text-right tabular-nums" aria-label={`Precio de lista de ${p.sku}`}
                  value={editados[p.sku] ?? String(p.precio_cop)} onChange={(e) => setEditados({ ...editados, [p.sku]: e.target.value })} />
              </span>
            ) },
            { titulo: "Margen", celda: (p) => {
              const m = margen(Number(editados[p.sku] ?? p.precio_cop), p.costo_promedio_cop)
              return <Insignia tono={m !== null && m < 20 ? "peligro" : "ok"}>{m}%</Insignia>
            } },
            { titulo: "Acción", sinEtiquetaMovil: true, celda: (p) => {
              const cambiado = editados[p.sku] !== undefined && Number(editados[p.sku]) !== p.precio_cop
              return (
                <span className="flex gap-2">
                  <Button size="sm" variant={cambiado ? "acento" : "outline"} disabled={!cambiado} onClick={() => guardarPrecio(p)}>Guardar</Button>
                  {cambiado && <Button size="sm" variant="ghost" onClick={() => setEditados((e) => sin(e, p.sku))}>Deshacer</Button>}
                  <Button size="sm" variant="outline" aria-label={`Fotos de ${p.sku}`} onClick={() => setConFotos(p)}>Fotos</Button>
                </span>
              )
            } },
          ]} />
        )}
      </section>

      <section id="reglas" aria-labelledby="t-reglas">
        <h2 id="t-reglas" className="text-lg font-bold text-navy">Reglas de descuento</h2>
        <p className="mb-3 text-sm text-muted-foreground">
          <b>Segmento:</b> descuento permanente para talleres o particulares. <b>Oferta:</b> descuento temporal, opcionalmente para una referencia.
          Se suman y el precio nunca baja del costo + margen mínimo.
        </p>
        {datos && datos.reglas.length === 0 && <EstadoVacio titulo="Aún no hay reglas" texto="Todos pagan precio de lista." />}
        {datos && datos.reglas.length > 0 && (
          <TablaDatos titulo="Reglas de descuento" filas={datos.reglas} clave={(g) => g.id} columnas={[
            { titulo: "Tipo", celda: (g) => (g.tipo === "segmento" ? "Segmento" : "Oferta") },
            { titulo: "Aplica a", celda: (g) => `${g.segmento ?? "Todos"}${g.sku ? ` · ${g.sku}` : ""}` },
            { titulo: "Descuento", celda: (g) => `${g.porcentaje}%`, numerica: true },
            { titulo: "Vigencia", celda: (g) => (g.vigente_desde || g.vigente_hasta ? `${g.vigente_desde ?? "—"} → ${g.vigente_hasta ?? "—"}` : "Permanente") },
            { titulo: "Estado", celda: (g) => <Insignia tono={g.activo ? "ok" : "neutro"}>{g.activo ? "Activa" : "Inactiva"}</Insignia> },
            { titulo: "Acción", sinEtiquetaMovil: true, celda: (g) => <Button size="sm" variant="outline" onClick={() => alternarRegla(g)}>{g.activo ? "Desactivar" : "Activar"}</Button> },
          ]} />
        )}
        <form id="nueva-regla" onSubmit={crearRegla} className="mt-4 grid gap-3 rounded-2xl border border-line bg-white p-4 sm:grid-cols-3 lg:grid-cols-7 lg:items-end" aria-labelledby="t-nueva">
          <h3 id="t-nueva" className="font-bold text-navy sm:col-span-3 lg:col-span-7">Nueva regla</h3>
          <div className="grid gap-1.5"><Label htmlFor="tipo">Tipo</Label>
            <NativeSelect id="tipo" className="w-full" value={nueva.tipo} onChange={(e) => setNueva({ ...nueva, tipo: e.target.value })}>
              <NativeSelectOption value="segmento">Segmento</NativeSelectOption>
              <NativeSelectOption value="oferta">Oferta</NativeSelectOption>
            </NativeSelect></div>
          <div className="grid gap-1.5"><Label htmlFor="seg">Segmento{nueva.tipo === "segmento" && <span className="text-destructive"> *</span>}</Label>
            <NativeSelect id="seg" className="w-full" value={nueva.segmento} onChange={(e) => setNueva({ ...nueva, segmento: e.target.value })}>
              <NativeSelectOption value="">Todos</NativeSelectOption>
              <NativeSelectOption value="Taller">Taller</NativeSelectOption>
              <NativeSelectOption value="Particular">Particular</NativeSelectOption>
            </NativeSelect></div>
          <div className="grid gap-1.5"><Label htmlFor="sku">SKU (opcional)</Label>
            <Input id="sku" maxLength={6} placeholder="FI-601" pattern="[A-Z]{2}-[0-9]{3}" value={nueva.sku} onChange={(e) => setNueva({ ...nueva, sku: e.target.value.toUpperCase() })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="pct">Descuento % <span className="text-destructive">*</span></Label>
            <Input id="pct" type="number" min={0} max={100} step={0.5} required value={nueva.porcentaje} onChange={(e) => setNueva({ ...nueva, porcentaje: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="desde">Desde</Label>
            <Input id="desde" type="date" value={nueva.vigente_desde} onChange={(e) => setNueva({ ...nueva, vigente_desde: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="hasta">Hasta</Label>
            <Input id="hasta" type="date" value={nueva.vigente_hasta} onChange={(e) => setNueva({ ...nueva, vigente_hasta: e.target.value })} /></div>
          <Button type="submit" variant="acento">Agregar regla</Button>
          {errorRegla && <p role="alert" className="text-sm text-destructive sm:col-span-3 lg:col-span-7">{errorRegla}</p>}
        </form>
      </section>
      {dialogo}
      {conFotos && <DialogoFotosProducto sku={conFotos.sku} producto={conFotos.producto} cerrar={() => setConFotos(null)} />}
    </Pagina>
  )
}
