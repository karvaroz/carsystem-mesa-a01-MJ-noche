"use client"

import { useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { DialogoFotos } from "@/components/fotos"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, dia, pesos } from "@/lib/api"
import { cn } from "@/lib/utils"

type Producto = { sku: string; producto: string; precio_cop: number; costo_promedio_cop: number }
type Regla = { id: number; tipo: "segmento" | "oferta" | "volumen"; segmento: string | null; sku: string | null; subtotal_minimo_cop: number | null; porcentaje: number; vigente_desde: string | null; vigente_hasta: string | null; activo: number }
type Margen = { porcentaje: number; del_precio_pct?: number }
type Datos = { productos: Producto[]; reglas: Regla[]; margen: Margen }

const cargar = async (): Promise<Datos> => {
  const [productos, reglas, margen] = await Promise.all([
    api<Producto[]>("GET", "/api/productos"), api<Regla[]>("GET", "/api/reglas-precio"), api<Margen>("GET", "/api/margen-minimo"),
  ])
  return { productos, reglas, margen }
}
const PASOS: DriveStep[] = [
  { element: "#tabla-precios", popover: { title: "Precios de lista", description: "Edite el precio y guarde: se pide confirmación con el precio anterior y el nuevo. La ganancia sobre el costo se recalcula mientras escribe." } },
  { element: "#reglas", popover: { title: "Reglas de descuento", description: "Segmento (permanente, p. ej. talleres), oferta (temporal) y volumen (según el valor del pedido). El del segmento se suma al mayor entre oferta y volumen, y el precio nunca baja del margen mínimo." } },
  { element: "#nueva-regla", popover: { title: "Crear o editar una regla", description: "Una oferta necesita fecha final y, si quiere, una sola referencia. Un descuento por volumen necesita el valor del pedido desde el que aplica. Antes de guardar verá a qué productos aplica." } },
]
/** Porcentajes y valores con separadores colombianos: 36,99 · 500.000 */
const numero = (v: number) => new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 }).format(v)
/** Ganancia sobre el costo (la que usa el margen mínimo) y como parte del precio: no son lo mismo.
 *  Con un decimal: sin él, 36,7 % se leería 37 % junto a un mínimo de 36,99 %. */
const sobreCosto = (precio: number, costo: number) => (costo > 0 ? numero(Math.round((precio / costo - 1) * 1000) / 10) : "—")
const delPrecio = (precio: number, costo: number) => (precio > 0 ? numero(Math.round((1 - costo / precio) * 1000) / 10) : "—")
const sin = (o: Record<string, string>, k: string) => Object.fromEntries(Object.entries(o).filter(([c]) => c !== k))
const TIPOS: Record<string, string> = { segmento: "Segmento", oferta: "Oferta", volumen: "Volumen" }
const pedidosDesde = (v: number | null) => `Pedidos desde $${numero(v ?? 0)}`
const REGLA_VACIA = { tipo: "segmento", segmento: "", sku: "", subtotal_minimo_cop: "", porcentaje: "", vigente_desde: "", vigente_hasta: "" }

export default function Precios() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const r = useRecurso(cargar)
  const [editados, setEditados] = useState<Record<string, string>>({})
  const [texto, setTexto] = useState("")
  const [conFotos, setConFotos] = useState<Producto | null>(null)
  const [nueva, setNueva] = useState(REGLA_VACIA)
  const [editando, setEditando] = useState<Regla | null>(null)
  const [errorRegla, setErrorRegla] = useState("")
  useAvisoSinGuardar(Object.keys(editados).length > 0 || editando !== null)
  const datos = ("datos" in r && r.datos) || null
  const margen = datos?.margen
  // Durante un despliegue, o si se vuelve a la imagen anterior, la API todavía no envía del_precio_pct.
  const textoMargen = !margen ? "—" : margen.del_precio_pct == null ? `${numero(margen.porcentaje)} % sobre el costo`
    : `${numero(margen.del_precio_pct)} % del precio con IVA (${numero(margen.porcentaje)} % sobre el costo)`
  const bajoMinimo = (precio: number, costo: number) => margen !== undefined && precio < costo * (1 + margen.porcentaje / 100)

  const productos = useMemo(() => {
    const q = texto.trim().toLowerCase()
    return (datos?.productos ?? []).filter((p) => !q || `${p.sku} ${p.producto}`.toLowerCase().includes(q))
  }, [datos, texto])

  function guardarPrecio(p: Producto) {
    const nuevo = Number(editados[p.sku])
    if (!Number.isFinite(nuevo) || nuevo <= 0) { avisos.error("Escriba un precio mayor que cero."); return }
    confirmar({
      titulo: `¿Cambiar el precio de ${p.sku}?`,
      descripcion: (
        <div className="grid gap-2 text-sm">
          <p>{p.producto}: <s>{pesos(p.precio_cop)}</s> → <b className="text-navy">{pesos(nuevo)}</b></p>
          <p>Ganancia: <b>{sobreCosto(nuevo, p.costo_promedio_cop)} % sobre el costo</b> ({delPrecio(nuevo, p.costo_promedio_cop)} % del precio).{bajoMinimo(nuevo, p.costo_promedio_cop) && ` Está bajo el margen mínimo: ${textoMargen}. El sistema nunca cotizará por debajo de ese margen, aunque la lista sea menor.`}</p>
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
      descripcion: `${g.tipo === "volumen" ? `Descuento por volumen del ${numero(g.porcentaje)} %. ${pedidosDesde(g.subtotal_minimo_cop)}`
        : `${g.tipo === "segmento" ? "Descuento de segmento" : "Oferta"} del ${numero(g.porcentaje)} % para ${g.segmento ?? "todos los segmentos"}${g.sku ? ` en ${g.sku}` : ""}`}. Las próximas cotizaciones usarán el cambio.`,
      accion: g.activo ? "Desactivar" : "Activar",
      peligro: !!g.activo,
      alConfirmar: async () => {
        try {
          const { tipo, segmento, sku, subtotal_minimo_cop, porcentaje, vigente_desde, vigente_hasta } = g
          await api("PUT", `/api/reglas-precio/${g.id}`, { tipo, segmento, sku, subtotal_minimo_cop, porcentaje, vigente_desde, vigente_hasta, activo: !g.activo })
          avisos.exito("Regla actualizada.")
          // Si está abierta en el formulario, guardarla no debe deshacer este cambio.
          setEditando((e) => (e?.id === g.id ? { ...e, activo: g.activo ? 0 : 1 } : e))
          r.recargar()
        } catch (e) { manejar(e) }
      },
    })
  }

  function editar(g: Regla) {
    setEditando(g)
    setErrorRegla("")
    setNueva({ tipo: g.tipo, segmento: g.segmento ?? "", sku: g.sku ?? "", subtotal_minimo_cop: String(g.subtotal_minimo_cop ?? ""), porcentaje: String(g.porcentaje), vigente_desde: g.vigente_desde ?? "", vigente_hasta: g.vigente_hasta ?? "" })
    document.getElementById("nueva-regla")?.scrollIntoView({ block: "center" })
    document.getElementById("pct")?.focus({ preventScroll: true })
  }
  /** Al cambiar de tipo se limpian los campos que dejan de aplicar: si no, se enviarían aunque ya no se vean. */
  const cambiarTipo = (tipo: string) => setNueva({ ...nueva, tipo, ...(tipo === "volumen" ? { segmento: "", sku: "" } : { subtotal_minimo_cop: "" }) })
  const soltarRegla = () => { setEditando(null); setNueva(REGLA_VACIA); setErrorRegla("") }

  function guardarRegla(e: React.FormEvent) {
    e.preventDefault()
    setErrorRegla("")
    const g = { ...nueva, porcentaje: Number(nueva.porcentaje), subtotal_minimo_cop: nueva.tipo === "volumen" ? Number(nueva.subtotal_minimo_cop) : null }
    if (g.tipo === "segmento" && !g.segmento) { setErrorRegla("Una regla de segmento necesita el segmento."); return }
    if (g.tipo === "oferta" && !g.vigente_hasta && (editando?.activo ?? 1)) { setErrorRegla("Una oferta es temporal: indique hasta qué día aplica."); return }
    if (g.vigente_desde && g.vigente_hasta && g.vigente_hasta < g.vigente_desde) { setErrorRegla("La fecha final es anterior a la inicial."); return }
    const producto = datos?.productos.find((x) => x.sku === g.sku)
    if (g.sku && !producto) { setErrorRegla(`La referencia ${g.sku} no existe. Revise el SKU.`); return }
    confirmar({
      titulo: editando ? "¿Guardar los cambios de esta regla?" : "¿Crear esta regla?",
      descripcion: (
        <div className="grid gap-2 text-sm">
          <p><b className="text-navy">{numero(g.porcentaje)} % de descuento</b> {g.tipo === "volumen" ? <>· <b>{pedidosDesde(g.subtotal_minimo_cop)}</b></> : <>en {producto ? <b>{producto.sku} · {producto.producto}</b> : <b className="text-[#b3261e]">todo el catálogo ({datos?.productos.length} referencias)</b>}</>}</p>
          <p>Para: <b>{g.segmento || "todos los clientes"}</b> · {g.vigente_desde ? `desde el ${dia(g.vigente_desde)}` : editando ? "sin cambiar el inicio" : "desde hoy"}{g.vigente_hasta ? ` hasta el ${dia(g.vigente_hasta)}` : ", sin fecha final"}</p>
          <p className="text-xs">{editando && !editando.activo ? "La regla sigue inactiva hasta que la active." : "Aplica a las cotizaciones nuevas."} Ningún precio baja del margen mínimo: {textoMargen}.</p>
        </div>
      ),
      accion: editando ? "Guardar cambios" : "Crear regla",
      alConfirmar: async () => {
        const cuerpo = { tipo: g.tipo, segmento: g.segmento || null, sku: g.sku || null, subtotal_minimo_cop: g.subtotal_minimo_cop, porcentaje: g.porcentaje,
          vigente_desde: g.vigente_desde || null, vigente_hasta: g.vigente_hasta || null }
        try {
          if (editando) await api("PUT", `/api/reglas-precio/${editando.id}`, { ...cuerpo, activo: !!editando.activo })
          else await api("POST", "/api/reglas-precio", cuerpo)
          avisos.exito(editando ? "Regla actualizada." : "Regla creada.")
          soltarRegla()
          r.recargar()
        } catch (ex) { setErrorRegla(manejar(ex)) }
      },
    })
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Precios y reglas" migas={[{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Precios y reglas" }]}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Precios y reglas" migas={[{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Precios y reglas" }]}
      descripcion="Precio de lista con IVA incluido. Cada cambio queda en la auditoría."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_precios" />}>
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
              <span className="flex items-center gap-2">
                <Input type="number" min={1} className="w-full max-w-32 text-right tabular-nums" aria-label={`Precio de lista de ${p.sku}`}
                  value={editados[p.sku] ?? String(p.precio_cop)} onChange={(e) => setEditados(e.target.value === String(p.precio_cop) ? sin(editados, p.sku) : { ...editados, [p.sku]: e.target.value })} />
              </span>
            ) },
            { titulo: "Sobre costo", celda: (p) => {
              const precio = Number(editados[p.sku] ?? p.precio_cop)
              return <span className="inline-grid justify-items-start gap-0.5"><Insignia tono={bajoMinimo(precio, p.costo_promedio_cop) ? "peligro" : "ok"} className="text-sm font-bold">{sobreCosto(precio, p.costo_promedio_cop)} %</Insignia>
                <span className="text-[13px] text-[#4e6072]">{delPrecio(precio, p.costo_promedio_cop)} % del precio</span></span>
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
        <p className="mb-1 text-sm text-muted-foreground">
          <b>Segmento:</b> descuento permanente para talleres o particulares. <b>Oferta:</b> descuento temporal, opcionalmente para una referencia.{" "}
          <b>Volumen:</b> descuento según el valor del pedido. El del segmento se suma al mayor entre oferta y volumen.
        </p>
        <p className="mb-3 text-sm text-muted-foreground">
          El precio nunca baja del <b>margen mínimo:</b> {textoMargen}. No se edita en esta pantalla.
        </p>
        {datos && datos.reglas.length === 0 && <EstadoVacio titulo="Aún no hay reglas" texto="Todos pagan precio de lista." />}
        {datos && datos.reglas.length > 0 && (
          <TablaDatos titulo="Reglas de descuento" filas={datos.reglas} clave={(g) => g.id} columnas={[
            { titulo: "Tipo", celda: (g) => TIPOS[g.tipo] },
            { titulo: "Aplica a", celda: (g) => (g.tipo === "volumen" ? pedidosDesde(g.subtotal_minimo_cop) : `${g.segmento ?? "Todos los clientes"} · ${g.sku ?? "todo el catálogo"}`) },
            { titulo: "Descuento", celda: (g) => `${numero(g.porcentaje)} %`, numerica: true },
            { titulo: "Vigencia", celda: (g) => (g.vigente_hasta ? `${dia(g.vigente_desde)} a ${dia(g.vigente_hasta)}` : `Desde ${dia(g.vigente_desde)}, sin fecha final`) },
            { titulo: "Estado", celda: (g) => <Insignia tono={g.activo ? "ok" : "neutro"}>{g.activo ? "Activa" : "Inactiva"}</Insignia> },
            { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (g) => (
              <span className="flex gap-2">
                <Button size="sm" variant="outline" onClick={() => editar(g)} aria-label={`Editar la regla ${g.id}`}>Editar</Button>
                <Button size="sm" variant="outline" onClick={() => alternarRegla(g)}>{g.activo ? "Desactivar" : "Activar"}</Button>
              </span>
            ) },
          ]} />
        )}
        <form id="nueva-regla" onSubmit={guardarRegla} className="mt-4 grid gap-3 rounded-2xl border border-line bg-white p-4 sm:grid-cols-3 lg:grid-cols-7 lg:items-end" aria-labelledby="t-nueva">
          <h3 id="t-nueva" className="font-bold text-navy sm:col-span-3 lg:col-span-7">{editando ? `Editar la regla ${editando.id}` : "Nueva regla"}</h3>
          <div className="grid gap-1.5"><Label htmlFor="tipo">Tipo</Label>
            <NativeSelect id="tipo" className="w-full" value={nueva.tipo} onChange={(e) => cambiarTipo(e.target.value)}>
              {Object.entries(TIPOS).map(([v, t]) => <NativeSelectOption key={v} value={v}>{t}</NativeSelectOption>)}
            </NativeSelect></div>
          {nueva.tipo === "volumen" ? (
            <div className="grid gap-1.5 lg:col-span-2"><Label htmlFor="subtotal">Pedido desde ($) <span className="text-destructive">*</span></Label>
              <Input id="subtotal" type="number" min={1} max={2_000_000_000} step={1} required placeholder="500000" value={nueva.subtotal_minimo_cop} onChange={(e) => setNueva({ ...nueva, subtotal_minimo_cop: e.target.value })} /></div>
          ) : (<>
            <div className="grid gap-1.5"><Label htmlFor="seg">Segmento{nueva.tipo === "segmento" && <span className="text-destructive"> *</span>}</Label>
              <NativeSelect id="seg" className="w-full" value={nueva.segmento} onChange={(e) => setNueva({ ...nueva, segmento: e.target.value })}>
                <NativeSelectOption value="">Todos</NativeSelectOption>
                <NativeSelectOption value="Taller">Taller</NativeSelectOption>
                <NativeSelectOption value="Particular">Particular</NativeSelectOption>
              </NativeSelect></div>
            <div className="grid gap-1.5"><Label htmlFor="sku">SKU (vacío: todo el catálogo)</Label>
              <Input id="sku" maxLength={6} placeholder="FI-601" pattern="[A-Z]{2}-[0-9]{3}" value={nueva.sku} onChange={(e) => setNueva({ ...nueva, sku: e.target.value.toUpperCase() })} /></div>
          </>)}
          <div className="grid gap-1.5"><Label htmlFor="pct">Descuento % <span className="text-destructive">*</span></Label>
            <Input id="pct" type="number" min={0} max={100} step={0.5} required value={nueva.porcentaje} onChange={(e) => setNueva({ ...nueva, porcentaje: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="desde">Desde</Label>
            <Input id="desde" type="date" value={nueva.vigente_desde} onChange={(e) => setNueva({ ...nueva, vigente_desde: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="hasta">Hasta{nueva.tipo === "oferta" && <span className="text-destructive"> *</span>}</Label>
            <Input id="hasta" type="date" value={nueva.vigente_hasta} onChange={(e) => setNueva({ ...nueva, vigente_hasta: e.target.value })} /></div>
          <div className="flex flex-wrap gap-2"><Button type="submit" variant="acento">{editando ? "Guardar" : "Agregar regla"}</Button>
            {editando && <Button type="button" variant="ghost" onClick={soltarRegla}>Cancelar</Button>}</div>
          {errorRegla && <p role="alert" className="text-sm text-destructive sm:col-span-3 lg:col-span-7">{errorRegla}</p>}
        </form>
      </section>
      {dialogo}
      {conFotos && <DialogoFotos entidad="productos" entidadId={conFotos.sku} nombre={conFotos.producto} titulo={`Fotos de ${conFotos.sku}`}
        descripcion={`${conFotos.producto}. Los clientes las ven en el catálogo; la primera es la portada.`} cerrar={() => setConFotos(null)} />}
    </Pagina>
  )
}
