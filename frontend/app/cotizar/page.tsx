"use client"

import Link from "next/link"
import { useEffect, useRef, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { mensajeDe, useManejarError, useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { TablaDatos } from "@/components/tabla-datos"
import { Button, buttonVariants } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError, fecha, ORIGENES, pesos, type Cliente, type ItemSolicitud, type Producto } from "@/lib/api"
import { MAX_ITEMS } from "@/lib/cotizacion"

const CANALES = ["WhatsApp", "Teléfono", "Mostrador", "Instagram", "Facebook", "Correo"]
type Vehiculos = { marca: string; lineas: { linea: string }[] }[]
type Respuesta = { id: number; codigo: string | null; estado: string; correo_enviado?: boolean; precio_total?: number; vigencia_hasta?: string; items?: ItemSolicitud[] }
const PASOS: DriveStep[] = [
  { element: "#sec-cliente", popover: { title: "1. Quién pide", description: "Busque primero si ya es cliente: así conserva su tipo, su descuento y su historia. Si no está, escríbalo como nuevo." } },
  { element: "#sec-pedido", popover: { title: "2. Qué pide", description: "Repuestos y vehículo. Con marca, línea y año el sistema confirma la compatibilidad." } },
  { element: "#sec-registro", popover: { title: "3. Por dónde llegó", description: "El canal alimenta los indicadores. Si hay existencias, el precio aparece aquí mismo." } },
]
// Comprueba la sesión con los mismos datos que usa la pantalla: 401 lleva a iniciar sesión.
const cargar = async () => {
  const [, productos, vehiculos] = await Promise.all([
    api<Cliente[]>("GET", "/api/clientes?q=-"), api<Producto[]>("GET", "/api/catalogo"), api<Vehiculos>("GET", "/api/catalogo/vehiculos"),
  ])
  return { productos, vehiculos }
}
const VACIO = { nombre: "", correo: "", tipo_cliente: "Particular", canal: "", origen: "", marca: "", linea: "", anio: "", mensaje: "" }
const caja = "rounded-2xl border border-line bg-white p-5"
const titulo = "mb-3 text-base font-bold text-navy"
const Req = () => <span className="text-destructive" aria-hidden> *</span>

function BuscadorCliente({ elegir }: { elegir: (c: Cliente) => void }) {
  const manejar = useManejarError()
  const [texto, setTexto] = useState("")
  const [hallados, setHallados] = useState<Cliente[] | null>(null)
  useEffect(() => {
    const q = texto.trim()
    if (q.length < 2) return
    let vigente = true
    const espera = setTimeout(() => {
      api<Cliente[]>("GET", "/api/clientes?q=" + encodeURIComponent(q)).then((c) => { if (vigente) setHallados(c) }).catch((e) => { if (vigente) manejar(e) })
    }, 250)
    return () => { vigente = false; clearTimeout(espera) }
  }, [texto, manejar])
  const visibles = texto.trim().length < 2 ? null : hallados
  return (
    <div className="grid gap-2">
      <Label htmlFor="buscar-cliente">Buscar un cliente registrado</Label>
      <Input id="buscar-cliente" type="search" autoComplete="off" maxLength={80} placeholder="Nombre, código o ciudad" value={texto} onChange={(e) => setTexto(e.target.value)} />
      <div aria-live="polite">
        {visibles?.length === 0 && <p className="text-sm text-muted-foreground">No está registrado. Escríbalo abajo como cliente nuevo.</p>}
        {!!visibles?.length && (
          <ul className="grid max-h-60 gap-1.5 overflow-y-auto">
            {visibles.slice(0, 8).map((c) => (
              <li key={c.id}><button type="button" onClick={() => elegir(c)} className="w-full rounded-xl border border-line px-3 py-2 text-left text-sm hover:border-[#c9d5df] hover:bg-muted">
                <b className="text-navy">{c.nombre}</b> <span className="text-xs text-[#6d7d8d]">{c.id} · {c.segmento}{c.ciudad && ` · ${c.ciudad}`}</span></button></li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

export default function Cotizar() {
  const r = useRecurso(cargar)
  // La clave evita duplicar al reenviar; si el pedido cambió, es otro y lleva otra clave.
  const envio = useRef({ cuerpo: "", clave: "" })
  const [cliente, setCliente] = useState<Cliente | null>(null)
  const [f, setF] = useState(VACIO)
  const [items, setItems] = useState<{ sku: string; producto: string; cantidad: string }[]>([])
  const [sku, setSku] = useState("")
  const [ley, setLey] = useState(false)
  const [seguimiento, setSeguimiento] = useState(false)
  const [error, setError] = useState("")
  const [enviando, setEnviando] = useState(false)
  const [hecha, setHecha] = useState<{ r: Respuesta; nombre: string; canal: string } | null>(null)
  useAvisoSinGuardar(!hecha && items.length > 0)

  const datos = ("datos" in r && r.datos) || null
  const set = (k: keyof typeof VACIO) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value })
  const conCorreo = cliente?.tiene_correo ? true : !!f.correo.trim()
  const lineas = datos?.vehiculos.find((v) => v.marca.toLowerCase() === f.marca.trim().toLowerCase())?.lineas ?? []

  function agregar() {
    const p = datos?.productos.find((x) => x.sku === (sku || datos.productos[0]?.sku))
    if (p && !items.some((i) => i.sku === p.sku)) setItems([...items, { sku: p.sku, producto: p.producto, cantidad: "1" }])
  }
  function otra() {
    envio.current = { cuerpo: "", clave: "" }; setCliente(null); setF(VACIO); setItems([]); setLey(false); setSeguimiento(false); setError(""); setHecha(null)
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    const falta = !cliente && f.nombre.trim().length < 2 ? "Elija un cliente o escriba el nombre del cliente nuevo."
      : !items.length ? "Agregue al menos un repuesto."
        : items.some((i) => !(Number(i.cantidad) >= 1 && Number(i.cantidad) <= 50)) ? "Cada cantidad va de 1 a 50."
          : !f.canal ? "Indique por dónde llegó el pedido."
            : !ley ? "Pregunte al cliente si autoriza el tratamiento de sus datos: sin eso no se puede registrar." : ""
    setError(falta)
    if (falta) return
    setEnviando(true)
    const anio = f.anio ? Number(f.anio) : null
    const cuerpo = {
        ...(cliente ? { cliente_id: cliente.id } : { nombre: f.nombre, tipo_cliente: f.tipo_cliente }),
        correo: cliente?.tiene_correo ? null : f.correo.trim() || null, canal: f.canal, origen: f.origen || null,
        items: items.map((i) => ({ sku: i.sku, cantidad: Number(i.cantidad) })),
        vehiculo: f.marca || f.linea || anio ? { marca: f.marca || null, linea: f.linea || null, anio } : null,
        mensaje: f.mensaje || null, acepta_ley_1581: ley, autoriza_seguimiento: seguimiento && conCorreo,
    }
    if (JSON.stringify(cuerpo) !== envio.current.cuerpo) envio.current = { cuerpo: JSON.stringify(cuerpo), clave: crypto.randomUUID() }
    try {
      const res = await api<Respuesta>("POST", "/api/solicitudes/equipo", cuerpo, { "Idempotency-Key": envio.current.clave })
      setHecha({ r: res, nombre: cliente?.nombre ?? f.nombre, canal: f.canal })
      window.scrollTo({ top: 0 })
    } catch (ex) {
      setError(ex instanceof ApiError && ex.status === 401 ? "Su sesión venció. Inicie sesión en otra pestaña y vuelva a enviar." : mensajeDe(ex))
    } finally { setEnviando(false) }
  }

  const migas = [{ texto: "Bandeja", href: "/bandeja/" }, { texto: "Registrar pedido" }]
  if (r.estado === "sin_permiso") return <Pagina titulo="Registrar pedido" migas={migas}><SinPermiso /></Pagina>

  if (hecha) {
    const conPrecio = hecha.r.estado === "precio_enviado"
    return (
      <Pagina titulo={conPrecio ? "Precio listo para el cliente" : "Quedó en la bandeja"} migas={migas}>
        <div className={`${caja} grid max-w-3xl gap-4`}>
          <p className="text-sm">Solicitud <b>#{hecha.r.id}</b> · {hecha.nombre} · {hecha.canal}</p>
          {conPrecio ? <>
            <TablaDatos titulo="Detalle de la cotización" filas={hecha.r.items ?? []} clave={(i) => i.sku} columnas={[
              { titulo: "Referencia", celda: (i) => `${i.sku} · ${i.producto}` },
              { titulo: "Cant.", celda: (i) => i.cantidad, numerica: true },
              { titulo: "Precio unitario", celda: (i) => pesos(i.precio_unitario), numerica: true },
            ]} />
            <p className="text-2xl font-extrabold text-navy">Total: {pesos(hecha.r.precio_total)}</p>
            <p className="text-sm text-muted-foreground">Con IVA, válido hasta {fecha(hecha.r.vigencia_hasta)}. {hecha.r.correo_enviado
              ? "También le enviamos la cotización por correo." : `No salió ningún correo: dele el precio al cliente por ${hecha.canal}.`}</p>
          </> : <p className="text-sm">Falta confirmar existencias o compatibilidad. Responda desde la bandeja.</p>}
          <div className="flex flex-wrap gap-2">
            <Button variant="acento" onClick={otra}>Registrar otra</Button>
            <Link href="/bandeja/" className={buttonVariants({ variant: "outline" })}>Ir a la bandeja</Link>
          </div>
        </div>
      </Pagina>
    )
  }

  return (
    <Pagina titulo="Registrar pedido" migas={migas} descripcion="Para pedidos de WhatsApp, teléfono o mostrador. Regístrela mientras atiende: el tiempo de respuesta corre desde ahora."
      acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_cotizar" />}>
      {r.estado === "cargando" && !datos && <CargandoTabla />}
      {r.estado === "error" && !datos && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {datos && (
        <form onSubmit={enviar} noValidate className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start">
          <div className="grid min-w-0 gap-5">
            <section id="sec-cliente" aria-labelledby="t-cliente" className={caja}>
              <h2 id="t-cliente" className={titulo}>Cliente</h2>
              {cliente ? (
                <div className="grid gap-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-muted/60 p-3 text-sm">
                    <span><b className="text-navy">{cliente.nombre}</b> · {cliente.id} · {cliente.segmento}</span>
                    <Button type="button" size="sm" variant="outline" onClick={() => { setCliente(null); setLey(false); setSeguimiento(false) }}>Cambiar</Button>
                  </div>
                </div>
              ) : <div className="grid gap-4">
                <BuscadorCliente elegir={(c) => { setCliente(c); setF({ ...f, nombre: "", correo: "" }) }} />
                <div className="grid gap-4 border-t border-line pt-4 sm:grid-cols-2">
                  <div className="grid gap-1.5"><Label htmlFor="nombre">O cliente nuevo: nombre o razón social<Req /></Label>
                    <Input id="nombre" maxLength={80} autoComplete="off" value={f.nombre} onChange={set("nombre")} /></div>
                  <div className="grid gap-1.5"><Label htmlFor="tipo">Tipo de cliente</Label>
                    <NativeSelect id="tipo" className="w-full" value={f.tipo_cliente} onChange={set("tipo_cliente")}>
                      <NativeSelectOption value="Particular">Particular</NativeSelectOption><NativeSelectOption value="Taller">Taller</NativeSelectOption>
                    </NativeSelect></div>
                </div>
              </div>}
              {cliente?.tiene_correo ? <p className="mt-3 text-xs text-muted-foreground">Ya tiene un correo registrado: ahí también le llega la cotización.</p> : (
                <div className="mt-4 grid gap-1.5"><Label htmlFor="correo">Correo (opcional)</Label>
                  <Input id="correo" type="email" maxLength={120} autoComplete="off" aria-describedby="correo-ayuda" value={f.correo} onChange={set("correo")} />
                  <span id="correo-ayuda" className="text-xs text-[#6d7d8d]">Sin correo, usted le da el precio directamente.</span></div>
              )}
            </section>
            <section id="sec-pedido" aria-labelledby="t-pedido" className={caja}>
              <h2 id="t-pedido" className={titulo}>Pedido</h2>
              <div className="grid gap-3">
                {items.map((i) => (
                  <div key={i.sku} className="flex flex-wrap items-center gap-3 rounded-xl border border-line p-3 text-sm">
                    <span className="min-w-0 flex-1"><b>{i.producto}</b> <span className="text-xs text-[#6d7d8d]">{i.sku}</span></span>
                    <Input type="number" min={1} max={50} className="w-20" aria-label={`Cantidad de ${i.producto}`} value={i.cantidad}
                      onChange={(e) => setItems(items.map((x) => x.sku === i.sku ? { ...x, cantidad: e.target.value } : x))} />
                    <Button type="button" variant="ghost" size="sm" aria-label={`Quitar ${i.producto}`} onClick={() => setItems(items.filter((x) => x.sku !== i.sku))}>Quitar</Button>
                  </div>
                ))}
                {items.length < MAX_ITEMS && <div className="flex flex-wrap items-end gap-2">
                  <div className="grid min-w-0 flex-1 gap-1.5"><Label htmlFor="repuesto">Repuesto<Req /></Label>
                    <NativeSelect id="repuesto" className="w-full" value={sku || datos.productos[0]?.sku} onChange={(e) => setSku(e.target.value)}>
                      {datos.productos.map((p) => <NativeSelectOption key={p.sku} value={p.sku}>{p.sku} · {p.producto}{p.disponible ? "" : " (agotado)"}</NativeSelectOption>)}
                    </NativeSelect></div>
                  <Button type="button" variant="outline" onClick={agregar}>Agregar</Button>
                </div>}
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="grid gap-1.5"><Label htmlFor="marca">Marca del vehículo</Label><Input id="marca" list="marcas" maxLength={40} value={f.marca} onChange={set("marca")} />
                    <datalist id="marcas">{datos.vehiculos.map((v) => <option key={v.marca} value={v.marca} />)}</datalist></div>
                  <div className="grid gap-1.5"><Label htmlFor="linea">Línea</Label><Input id="linea" list="lineas" maxLength={40} value={f.linea} onChange={set("linea")} />
                    <datalist id="lineas">{lineas.map((l) => <option key={l.linea} value={l.linea} />)}</datalist></div>
                  <div className="grid gap-1.5"><Label htmlFor="anio">Año</Label><Input id="anio" type="number" min={1950} max={2030} value={f.anio} onChange={set("anio")} /></div>
                </div>
                <p className="text-xs text-[#6d7d8d]">Sin los tres datos del vehículo, la solicitud va a la bandeja para confirmar la compatibilidad.</p>
                <div className="grid gap-1.5"><Label htmlFor="mensaje">Qué dijo el cliente (opcional)</Label>
                  <Textarea id="mensaje" rows={3} maxLength={1000} placeholder="Por ejemplo: el carro está detenido y lo necesita hoy" value={f.mensaje} onChange={set("mensaje")} /></div>
              </div>
            </section>
          </div>
          <section id="sec-registro" aria-labelledby="t-registro" className={`${caja} grid gap-4 lg:sticky lg:top-4`}>
            <h2 id="t-registro" className="text-base font-bold text-navy">Registro</h2>
            <div className="grid gap-1.5"><Label htmlFor="canal">¿Por dónde llegó?<Req /></Label>
              <NativeSelect id="canal" className="w-full" value={f.canal} onChange={set("canal")}>
                <NativeSelectOption value="">Elija el canal</NativeSelectOption>
                {CANALES.map((c) => <NativeSelectOption key={c} value={c}>{c}</NativeSelectOption>)}
              </NativeSelect></div>
            <div className="grid gap-1.5"><Label htmlFor="origen">¿Cómo nos conoció?</Label>
              <NativeSelect id="origen" className="w-full" value={f.origen} onChange={set("origen")}>
                <NativeSelectOption value="">No lo dijo</NativeSelectOption>
                {ORIGENES.map((o) => <NativeSelectOption key={o} value={o}>{o}</NativeSelectOption>)}
              </NativeSelect></div>
            <div className="flex items-start gap-2"><Checkbox id="ley" checked={ley} onCheckedChange={(v) => setLey(v === true)} />
              <Label htmlFor="ley" className="leading-snug font-normal">El cliente autorizó el tratamiento de sus datos para esta solicitud (Ley 1581 de 2012).<Req /></Label></div>
            {conCorreo && <div className="flex items-start gap-2"><Checkbox id="seg" checked={seguimiento} onCheckedChange={(v) => setSeguimiento(v === true)} />
              <Label htmlFor="seg" className="leading-snug font-normal">También aceptó hasta dos correos de seguimiento (opcional).</Label></div>}
            {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
            <Button type="submit" variant="acento" className="h-12 text-base" disabled={enviando}>{enviando ? "Calculando…" : "Calcular precio"}</Button>
          </section>
        </form>
      )}
    </Pagina>
  )
}
