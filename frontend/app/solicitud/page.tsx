"use client"

import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { useEffect, Suspense, useCallback, useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTarjetas } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { mensajeDe, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button, buttonVariants } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError, fecha, ORIGENES, pesos, type ItemSolicitud, type Producto } from "@/lib/api"
import { campanaRecordada, agregar, cambiarCantidad, MAX_ITEMS, quitar, recordarCampana, useCesta, vaciar } from "@/lib/cotizacion"
import { enlaceAPedido } from "@/lib/pedido"
import { recordarCotizacion } from "@/lib/whatsapp"

type Respuesta = { id: number; estado: string; mensaje: string; correo_enviado?: boolean; whatsapp_url?: string | null; pedido_url?: string | null; precio_total?: number; vigencia_hasta?: string; items?: ItemSolicitud[] }
const PASOS: DriveStep[] = [
  { element: "#seccion-paso-1", popover: { title: "1. Sus repuestos", description: "Lo que agregó desde el catálogo. Ajuste cantidades o agregue hasta 5 referencias." } },
  { element: "#seccion-paso-2", popover: { title: "2. Su vehículo", description: "Con marca, línea y año confirmamos la compatibilidad al instante." } },
  { element: "#seccion-paso-3", popover: { title: "3. Sus datos", description: "El correo es donde le llega la cotización. Si hay existencias, llega en segundos." } },
]
const cargarProductos = () => api<Producto[]>("GET", "/api/catalogo")

function Paso({ n, titulo, children, descripcion }: { n: number; titulo: string; descripcion?: string; children: React.ReactNode }) {
  return (
    <section id={`seccion-paso-${n}`} aria-labelledby={`paso-${n}`} className="rounded-2xl border border-line bg-white p-5">
      <h2 id={`paso-${n}`} className="flex items-center gap-2.5 text-base font-bold text-navy">
        <span aria-hidden className="grid size-7 place-items-center rounded-full bg-navy text-xs text-white">{n}</span>{titulo}
      </h2>
      {descripcion && <p className="mt-1 mb-1 text-sm text-muted-foreground">{descripcion}</p>}
      <div className="mt-3">{children}</div>
    </section>
  )
}
const Req = () => <span className="text-destructive" aria-hidden> *</span>

function Formulario() {
  const params = useSearchParams()
  const campana = params.get("c")
  useEffect(() => { if (campana) recordarCampana(campana) }, [campana])
  const clave = useMemo(() => crypto.randomUUID(), [])
  const cesta = useCesta()
  const productos = useRecurso(cargarProductos)
  const lista = useMemo(() => ("datos" in productos && productos.datos) || [], [productos])
  const [skuNuevo, setSkuNuevo] = useState("")
  const [f, setF] = useState(() => ({ nombre: "", correo: "", tipo_cliente: "Particular", origen: "",
    marca: params.get("marca") ?? "", linea: params.get("linea") ?? "", anio: params.get("anio") ?? "", mensaje: "" }))
  const [ley, setLey] = useState(false)
  const [seguimiento, setSeguimiento] = useState(false)
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [error, setError] = useState("")
  const [enviando, setEnviando] = useState(false)
  const [respuesta, setRespuesta] = useState<Respuesta | null>(null)

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value })
  const err = (k: string) => campos[k] && <span id={`${k}-error`} className="text-xs text-destructive">{campos[k]}</span>
  const estimado = cesta.reduce((t, i) => t + i.precio_cop * i.cantidad, 0)
  const agregarSeleccion = useCallback(() => {
    const p = lista.find((x) => x.sku === (skuNuevo || lista[0]?.sku))
    if (p) agregar({ sku: p.sku, producto: p.producto, precio_cop: p.precio_cop })
  }, [lista, skuNuevo])

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    const c: Record<string, string> = {}
    if (!cesta.length) c.items = "Agregue al menos una referencia."
    if (f.nombre.trim().length < 2) c.nombre = "Escriba su nombre o razón social."
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(f.correo)) c.correo = "Escriba un correo válido; ahí le llega la cotización."
    if (!ley) c.acepta_ley_1581 = "Necesitamos su autorización para responder la solicitud."
    setCampos(c)
    if (Object.keys(c).length) { setError("Revise los campos marcados."); return }
    setEnviando(true)
    const anio = f.anio ? Number(f.anio) : null
    try {
      const r = await api<Respuesta>("POST", "/api/solicitudes", {
        nombre: f.nombre, correo: f.correo, tipo_cliente: f.tipo_cliente, canal: "Web", origen: f.origen || null, campana: campana || campanaRecordada(),
        items: cesta.map((i) => ({ sku: i.sku, cantidad: i.cantidad })),
        vehiculo: f.marca || f.linea || anio ? { marca: f.marca || null, linea: f.linea || null, anio } : null,
        mensaje: f.mensaje || null, acepta_ley_1581: ley, autoriza_seguimiento: seguimiento,
      }, { "Idempotency-Key": clave })
      vaciar()
      recordarCotizacion(r.whatsapp_url)
      setRespuesta(r)
      window.scrollTo({ top: 0 })
    } catch (ex) {
      if (ex instanceof ApiError) {
        const s: Record<string, string> = {}
        for (const [k, v] of Object.entries(ex.campos)) s[k.startsWith("items") ? "items" : k.split(".").pop()!] = v
        setCampos(s)
      }
      setError(mensajeDe(ex))
    } finally {
      setEnviando(false)
    }
  }

  if (respuesta) {
    const conPrecio = respuesta.estado === "precio_enviado"
    const pedido = conPrecio ? enlaceAPedido(respuesta.pedido_url) : null // una API anterior no lo manda: la pantalla queda como antes
    const comprar = pedido ? "Si lo prefiere, " : "Para comprar, "
    return (
      <Pagina titulo={conPrecio ? "¡Su cotización está lista!" : "Recibimos su solicitud"} migas={[{ texto: "Cotización", href: "/solicitud/" }, { texto: `Solicitud #${respuesta.id}` }]}>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="grid content-start gap-4 rounded-2xl border border-line bg-white p-5">
            <p className="text-sm">Solicitud <b>#{respuesta.id}</b>. {respuesta.mensaje}</p>
            {conPrecio && respuesta.items && <>
              <TablaDatos titulo="Detalle de la cotización" filas={respuesta.items} clave={(i) => i.sku} columnas={[
                { titulo: "Referencia", celda: (i) => `${i.sku} · ${i.producto}` },
                { titulo: "Cant.", celda: (i) => i.cantidad, numerica: true },
                { titulo: "Precio unitario", celda: (i) => pesos(i.precio_unitario), numerica: true },
              ]} />
              <p className="text-2xl font-extrabold text-navy">Total: {pesos(respuesta.precio_total)}</p>
              <p className="text-sm text-muted-foreground">Precio con IVA, válido hasta {fecha(respuesta.vigencia_hasta)}.</p>
            </>}
          </div>
          <aside className="grid content-start gap-3 rounded-2xl border border-line bg-white p-5 text-sm">
            <h2 className="font-bold text-navy">¿Qué sigue?</h2>
            <ol className="grid list-decimal gap-2 pl-5">
              {conPrecio ? <>
                {pedido && <li>Confirme su pedido aquí mismo. Usted paga al recibir.
                  <Link href={pedido} className={buttonVariants({ variant: "acento", className: "mt-2 h-12 w-full text-base" })}>Confirmar pedido</Link></li>}
                {respuesta.correo_enviado
                  ? <li>Revise el correo con la cotización (también la carpeta de spam).</li>
                  : <li>Guarde el número <b>#{respuesta.id}</b> o una captura de esta página: el correo todavía no ha salido.</li>}
                <li>{respuesta.whatsapp_url
                  ? <>{comprar}<a className="font-semibold text-navy underline" href={respuesta.whatsapp_url} target="_blank" rel="noopener noreferrer">escríbanos por WhatsApp</a>{respuesta.correo_enviado && " o responda el correo"}.</>
                  : respuesta.correo_enviado ? <>{comprar}responda el correo citando el número #{respuesta.id}.</>
                    : <>{comprar}acérquese al mostrador con el número #{respuesta.id}; un asesor también puede contactarlo.</>}</li>
                <li>Entregamos en el área metropolitana en las rutas de las 10:00 a. m. y 3:00 p. m.</li>
              </> : <>
                <li>Un asesor confirma la compatibilidad o la disponibilidad.</li>
                <li>Le enviamos el precio por correo en horario de atención.</li>
                <li>Si nos faltan datos del vehículo, se los pediremos en la respuesta.</li>
              </>}
            </ol>
            <Link href="/" className={buttonVariants({ variant: "outline", className: "mt-2" })}>Volver al catálogo</Link>
          </aside>
        </div>
      </Pagina>
    )
  }

  return (
    <Pagina titulo="Su cotización" migas={[{ texto: "Catálogo", href: "/" }, { texto: "Cotización" }]}
      descripcion="Tres pasos. Si hay existencias, el precio le llega en segundos; si no, un asesor le responde."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_cotizacion" />}>
      <form onSubmit={enviar} noValidate className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start">
        <div className="grid gap-5">
          <Paso n={1} titulo={`Repuestos (${cesta.length} de ${MAX_ITEMS})`} descripcion="El precio final se calcula según su tipo de cliente y las existencias.">
            <div className="grid gap-3">
              {productos.estado === "cargando" && !cesta.length && <CargandoTarjetas n={1} />}
              {cesta.length === 0 && productos.estado !== "cargando" && (
                <p className="text-sm text-muted-foreground">Aún no hay repuestos. Agréguelos desde el <Link className="underline" href="/">catálogo</Link> o elija uno aquí abajo.</p>
              )}
              {cesta.map((i) => (
                <div key={i.sku} className="flex flex-wrap items-center gap-3 rounded-xl border border-line p-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-bold">{i.producto}</p>
                    <p className="text-xs text-muted-foreground">Ref. {i.sku} · {pesos(i.precio_cop)} c/u (precio de lista)</p>
                  </div>
                  <Label htmlFor={`c-${i.sku}`} className="sr-only">Cantidad de {i.producto}</Label>
                  <Input id={`c-${i.sku}`} type="number" min={1} max={50} className="w-20" value={i.cantidad}
                    onChange={(e) => cambiarCantidad(i.sku, Number(e.target.value) || 1)} />
                  <Button type="button" variant="ghost" size="sm" onClick={() => quitar(i.sku)} aria-label={`Quitar ${i.producto}`}>Quitar</Button>
                </div>
              ))}
              {cesta.length < MAX_ITEMS && lista.length > 0 && (
                <div className="flex flex-wrap items-end gap-2">
                  <div className="grid min-w-0 flex-1 gap-1.5">
                    <Label htmlFor="nuevo">Agregar referencia</Label>
                    <NativeSelect id="nuevo" className="w-full" value={skuNuevo || lista[0]?.sku} onChange={(e) => setSkuNuevo(e.target.value)}>
                      {lista.map((p) => <NativeSelectOption key={p.sku} value={p.sku}>{p.sku} · {p.producto}</NativeSelectOption>)}
                    </NativeSelect>
                  </div>
                  <Button type="button" variant="outline" onClick={agregarSeleccion}>Agregar</Button>
                </div>
              )}
              {err("items")}
            </div>
          </Paso>
          <Paso n={2} titulo="Vehículo" descripcion="Con marca, línea y año confirmamos la compatibilidad. Sin ellos, un asesor lo revisa.">
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="grid gap-1.5"><Label htmlFor="marca">Marca</Label><Input id="marca" maxLength={40} placeholder="Mazda" value={f.marca} onChange={set("marca")} /></div>
              <div className="grid gap-1.5"><Label htmlFor="linea">Línea</Label><Input id="linea" maxLength={40} placeholder="3" value={f.linea} onChange={set("linea")} /></div>
              <div className="grid gap-1.5"><Label htmlFor="anio">Año</Label><Input id="anio" type="number" min={1950} max={2030} placeholder="2016" value={f.anio} onChange={set("anio")} aria-invalid={!!campos.anio} />{err("anio")}</div>
              <div className="grid gap-1.5 sm:col-span-3"><Label htmlFor="mensaje">Mensaje (opcional)</Label>
                <Textarea id="mensaje" maxLength={1000} rows={3} placeholder="Cuéntenos qué le pasa al vehículo o qué necesita" value={f.mensaje} onChange={set("mensaje")} /></div>
            </div>
          </Paso>
        </div>

        <div className="lg:sticky lg:top-4">
          <Paso n={3} titulo="Sus datos">
            <div className="grid gap-4">
              <p className="text-xs text-[#6d7d8d]"><span className="text-destructive">*</span> Obligatorio</p>
              <div className="grid gap-1.5"><Label htmlFor="nombre">Nombre o razón social<Req /></Label>
                <Input id="nombre" required maxLength={80} autoComplete="name" value={f.nombre} onChange={set("nombre")} aria-invalid={!!campos.nombre} aria-describedby={campos.nombre ? "nombre-error" : undefined} />{err("nombre")}</div>
              <div className="grid gap-1.5"><Label htmlFor="correo">Correo<Req /></Label>
                <Input id="correo" type="email" required maxLength={120} autoComplete="email" value={f.correo} onChange={set("correo")} aria-invalid={!!campos.correo} aria-describedby={campos.correo ? "correo-error" : "correo-ayuda"} />
                {campos.correo ? err("correo") : <span id="correo-ayuda" className="text-xs text-[#6d7d8d]">Ahí le escribimos con la cotización.</span>}</div>
              <div className="grid grid-cols-2 gap-3">
                <div className="grid gap-1.5"><Label htmlFor="tipo">Usted es</Label>
                  <NativeSelect id="tipo" className="w-full" value={f.tipo_cliente} onChange={set("tipo_cliente")}>
                    <NativeSelectOption value="Particular">Particular</NativeSelectOption>
                    <NativeSelectOption value="Taller">Taller</NativeSelectOption>
                  </NativeSelect></div>
                <div className="grid gap-1.5"><Label htmlFor="origen">¿Cómo nos conoció?</Label>
                  <NativeSelect id="origen" className="w-full" value={f.origen} onChange={set("origen")}>
                    <NativeSelectOption value="">Prefiero no decir</NativeSelectOption>
                    {ORIGENES.map((o) => <NativeSelectOption key={o} value={o}>{o}</NativeSelectOption>)}
                  </NativeSelect></div>
              </div>
              <div className="flex items-start gap-2 text-sm">
                <Checkbox id="ley" checked={ley} onCheckedChange={(v) => setLey(v === true)} aria-invalid={!!campos.acepta_ley_1581} aria-describedby={campos.acepta_ley_1581 ? "acepta_ley_1581-error" : undefined} />
                <Label htmlFor="ley" className="leading-snug font-normal">Autorizo el tratamiento de mis datos personales para responder esta solicitud, según la Ley 1581 de 2012.<Req /></Label>
              </div>
              {err("acepta_ley_1581")}
              <div className="flex items-start gap-2 text-sm">
                <Checkbox id="seg" checked={seguimiento} onCheckedChange={(v) => setSeguimiento(v === true)} />
                <Label htmlFor="seg" className="leading-snug font-normal">Acepto recibir hasta dos mensajes de seguimiento sobre esta cotización (opcional). Puedo darme de baja cuando quiera.</Label>
              </div>
              <div className="rounded-xl bg-muted/60 p-3 text-sm">
                Estimado a precio de lista: <strong className="text-navy">{pesos(estimado)}</strong>
                <span className="block text-xs text-muted-foreground">Los talleres reciben su descuento al calcular el precio final.</span>
              </div>
              {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
              <Button type="submit" variant="acento" className="h-12 text-base" disabled={enviando}>{enviando ? "Enviando…" : "Solicitar precio →"}</Button>
            </div>
          </Paso>
        </div>
      </form>
    </Pagina>
  )
}

export default function Solicitud() {
  return (
    <Suspense fallback={<Pagina titulo="Su cotización"><CargandoTarjetas /></Pagina>}>
      <Formulario />
    </Suspense>
  )
}
