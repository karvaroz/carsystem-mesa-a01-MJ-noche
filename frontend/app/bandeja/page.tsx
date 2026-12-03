"use client"

import Link from "next/link"
import { useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { BotonGuia } from "@/components/boton-guia"
import { DialogoConversacion } from "@/components/dialogo-conversacion"
import { DialogoVendedor } from "@/components/dialogo-vendedor"
import { CargandoTarjetas, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Fotos } from "@/components/fotos"
import { Historial } from "@/components/historial"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo, Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { Button, buttonVariants } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { mailto, api, fecha, pesos, type SolicitudBandeja } from "@/lib/api"
import { compraConfirmada, confirmadasPrimero, detallePorCerrar } from "@/lib/bandeja"
import { cn } from "@/lib/utils"

const MOTIVOS = ["Precio", "Compró a competidor", "Respuesta tardía", "Sin seguimiento", "Sin disponibilidad"]
const URGENCIA = { alta: { tono: "peligro", texto: "Urgencia alta" }, media: { tono: "alerta", texto: "Urgencia media" }, baja: { tono: "info", texto: "Urgencia baja" } } as const
type Cierre = { resultado: "ganada" | "perdida"; valor_cop: number | null; reorden: { sku: string; existencias: number; stock_minimo: number }[] }
const PASOS: DriveStep[] = [
  { element: "#kpis-bandeja", popover: { title: "Su día de un vistazo", description: "Cuántas solicitudes esperan respuesta, cuántas son urgentes, qué correos están pendientes y qué ventas faltan por cerrar." } },
  { element: "#pestanas-bandeja", popover: { title: "Tres listas", description: "«Requieren acción»: escriba la respuesta, revise el precio y envíelo. «Por cerrar»: ya tienen precio; regístrelas como venta o pérdida; las compras confirmadas por WhatsApp van primero. «Cerradas»: el historial, con valor o motivo." } },
  { element: "#buscar-bandeja", popover: { title: "Encuentre una solicitud", description: "Busque por cliente, vendedor, SKU, vehículo, código o número." } },
  { element: "#primera-solicitud", popover: { title: "Cada solicitud", description: "Muestra por qué llegó a la bandeja, lo pedido frente a las existencias y el mensaje del cliente. La respuesta nunca lleva precio: el sistema lo calcula y usted lo revisa antes de enviarlo." } },
]

type VistaPrecio = {
  precio_total: number; vigencia_hasta: string; correo_configurado: boolean
  items: { sku: string; producto: string; cantidad: number; precio_lista: number; precio_unitario: number; descuento_pct: number; subtotal: number; limitado_por_margen: boolean }[]
}
type Datos = { pendientes: SolicitudBandeja[]; abiertas: SolicitudBandeja[] }
const SIN_DATOS: Datos = { pendientes: [], abiertas: [] }

const cargar = async (): Promise<Datos> => {
  const [pendientes, abiertas] = await Promise.all([
    api<SolicitudBandeja[]>("GET", "/api/bandeja?estado=pendientes"),
    api<SolicitudBandeja[]>("GET", "/api/bandeja?estado=abiertas"),
  ])
  return { pendientes, abiertas: confirmadasPrimero(abiertas) }
}

function hace(iso: string) {
  const min = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (min < 60) return `hace ${min} min`
  const h = Math.round(min / 60)
  return h < 48 ? `hace ${h} h` : `hace ${Math.round(h / 24)} días`
}

export default function Bandeja() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const r = useRecurso(cargar)
  const { usuario } = useSesion()
  const [pestana, setPestana] = useState<"pendientes" | "abiertas" | "cerradas">("pendientes")
  const [texto, setTexto] = useState("")
  const [borradores, setBorradores] = useState<Record<number, string>>({})
  const [ocupado, setOcupado] = useState<number | null>(null)
  const [envio, setEnvio] = useState<{ s: SolicitudBandeja; precio: VistaPrecio } | null>(null)
  const [cierre, setCierre] = useState<{ s: SolicitudBandeja; resultado: "ganada" | "perdida"; motivo: string; sku: string; cantidad: string } | null>(null)
  const [conversacion, setConversacion] = useState<SolicitudBandeja | null>(null)
  const [cambioVendedor, setCambioVendedor] = useState<SolicitudBandeja | null>(null)
  const esGerencia = usuario?.rol === "gerencia"

  const datos = useMemo(() => ("datos" in r && r.datos) || SIN_DATOS, [r])
  const lista = useMemo(() => {
    const q = texto.trim().toLowerCase()
    return (pestana === "cerradas" ? [] : datos[pestana]).filter((s) => !q || [s.cliente, s.correo, s.codigo, s.vendedor, s.vehiculo_marca, s.vehiculo_linea, ...s.items.map((i) => `${i.sku} ${i.producto}`), `#${s.id}`]
      .join(" ").toLowerCase().includes(q))
  }, [datos, pestana, texto])

  const borrador = (s: SolicitudBandeja) => borradores[s.id] ?? s.borrador_ia ?? ""

  useAvisoSinGuardar(datos.pendientes.some((s) => s.estado === "en_bandeja" && borradores[s.id] !== undefined && borradores[s.id] !== (s.borrador_ia ?? "")))

  async function accion(id: number, f: () => Promise<void>) {
    setOcupado(id)
    try { await f(); r.recargar() } catch (e) { manejar(e) } finally { setOcupado(null) }
  }

  async function revisarPrecio(s: SolicitudBandeja) {
    setOcupado(s.id)
    try { setEnvio({ s, precio: await api<VistaPrecio>("GET", `/api/solicitudes/${s.id}/precio`) }) } catch (e) { manejar(e) } finally { setOcupado(null) }
  }

  async function enviarPrecio() {
    if (!envio) return
    const { s, precio } = envio
    await accion(s.id, async () => {
      try {
        const res = await api<{ precio_total: number; correo_enviado: boolean }>("POST", `/api/solicitudes/${s.id}/confirmar`, { borrador: borrador(s), total_esperado: precio.precio_total })
        if (res.correo_enviado) avisos.exito(`#${s.id}: enviamos el precio de ${pesos(res.precio_total)} a ${s.correo}.`)
        else if (!s.correo) avisos.exito(`#${s.id}: precio confirmado en ${pesos(res.precio_total)}. El cliente no tiene correo: déselo usted por ${s.canal}.`)
        else avisos.error(`#${s.id}: precio confirmado en ${pesos(res.precio_total)}, pero el correo NO ha salido. Escríbale a ${s.correo ?? "su contacto"}.`)
      } finally { setEnvio(null) }
    })
  }

  /** Correo listo para enviar desde el programa del asesor, para cuando el envío automático no sale. */
  const enlaceCorreo = (s: SolicitudBandeja) => {
    const precio = s.valor_cotizado != null ? `\n\nTotal: ${pesos(s.valor_cotizado)} (IVA incluido), válido hasta ${fecha(s.vigencia_hasta)}` : ""
    return mailto(s.correo ?? "", `Carsystem Repuestos: su solicitud #${s.id}`, (borrador(s) || `Hola, ${s.cliente}.`) + precio)
  }

  async function cerrar() {
    if (!cierre) return
    const { s, resultado, motivo, sku, cantidad } = cierre
    await accion(s.id, async () => {
      const res = await api<Cierre>("POST", `/api/solicitudes/${s.id}/cierre`, {
        resultado, motivo: resultado === "perdida" ? motivo : null,
        items_adicionales: resultado === "ganada" && sku ? [{ sku: sku.toUpperCase(), cantidad: Number(cantidad) }] : [],
      })
      const reorden = res.reorden.length ? ` Reordenar: ${res.reorden.map((x) => `${x.sku} (quedan ${x.existencias}, mínimo ${x.stock_minimo})`).join(", ")}.` : ""
      avisos.exito(`#${s.id} cerrada como ${res.resultado}${res.valor_cop ? ` por ${pesos(res.valor_cop)}` : ""}.${reorden}`)
      setCierre(null)
    })
  }

  const urgentes = datos.pendientes.filter((s) => s.urgencia === "alta").length
  const correos = datos.pendientes.filter((s) => s.envio_pendiente).length
  const confirmadas = datos.abiertas.filter(compraConfirmada).length
  const skuValido = !cierre?.sku || /^[A-Za-z]{2}-\d{3}$/.test(cierre.sku)

  return (
    <Pagina titulo="Bandeja del asesor" descripcion="Atienda primero lo urgente y lo más antiguo. El precio lo calcula el sistema; usted lo revisa antes de enviarlo."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_bandeja" automatica={"datos" in r && !!r.datos} /><Link href="/cotizar/" className={buttonVariants({ variant: "acento" })}>Registrar pedido</Link><Link href="/pqr/" className={buttonVariants({ variant: "outline", className: "md:hidden" })}>PQR</Link><Button variant="outline" onClick={r.recargar}>Actualizar</Button></>}>
      {r.estado === "sin_permiso" ? <SinPermiso /> : (
        <>
          <Kpis etiqueta="Resumen de la bandeja" id="kpis-bandeja">
            <Kpi etiqueta="Sin responder" valor={datos.pendientes.filter((s) => s.estado === "en_bandeja").length} detalle="Sin precio automático" />
            <Kpi etiqueta="Urgentes" valor={urgentes} detalle="Clasificadas por la IA" tono={urgentes ? "alerta" : undefined} />
            <Kpi etiqueta="Correos pendientes" valor={correos} detalle={correos ? "No han salido: escríbales usted" : "Todos salieron"} tono={correos ? "alerta" : undefined} />
            <Kpi etiqueta="Por cerrar" valor={datos.abiertas.length} detalle={detallePorCerrar(confirmadas)} tono={confirmadas ? "alerta" : undefined} />
          </Kpis>

          <div className="mb-3.5 flex flex-wrap items-center justify-between gap-3">
            <Tabs id="pestanas-bandeja" value={pestana} onValueChange={(v) => setPestana(v as typeof pestana)}>
              <TabsList>
                <TabsTrigger value="pendientes">Requieren acción ({datos.pendientes.length})</TabsTrigger>
                <TabsTrigger value="abiertas">Por cerrar ({datos.abiertas.length})</TabsTrigger>
                <TabsTrigger value="cerradas">Cerradas</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>
          {pestana === "cerradas" ? <Historial /> : <>
          <BarraHerramientas id="buscar-bandeja" resultado={`${lista.length} ${lista.length === 1 ? "solicitud" : "solicitudes"}`}>
            <input type="search" value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar en la bandeja"
              placeholder="Buscar por cliente, vendedor, SKU, vehículo o número…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
          </BarraHerramientas>

          {r.estado === "cargando" && !("datos" in r && r.datos) && <CargandoTarjetas />}
          {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
          {"datos" in r && r.datos && lista.length === 0 && (
            <EstadoVacio titulo={texto ? "Nada coincide con la búsqueda" : pestana === "pendientes" ? "¡Al día! Nada requiere acción" : "No hay cotizaciones por cerrar"}
              texto={pestana === "pendientes" && !texto ? "Las nuevas solicitudes sin existencias o con compatibilidad por confirmar aparecerán aquí." : undefined} />
          )}

          <div className="grid gap-4">
            {lista.map((s, indice) => {
              const veh = [s.vehiculo_marca, s.vehiculo_linea, s.vehiculo_anio].filter(Boolean).join(" ") || "Vehículo no indicado"
              const enBandeja = s.estado === "en_bandeja"
              const verConversacion = esGerencia && !!s.tiene_conversacion && <Button variant="outline" onClick={() => setConversacion(s)}>Ver conversación</Button>
              return (
                <article key={s.id} id={indice === 0 ? "primera-solicitud" : undefined} className="overflow-hidden rounded-2xl border border-line bg-white" aria-labelledby={`t-${s.id}`}>
                  <header className="flex flex-wrap items-start justify-between gap-3 border-b border-[#edf0f3] px-4 py-3.5 sm:px-5">
                    <div className="min-w-0">
                      <h2 id={`t-${s.id}`} className="flex flex-wrap items-center gap-2 text-base font-bold text-navy">
                        #{s.id} · {s.cliente} <Insignia tono="neutro">{s.segmento}</Insignia>
                      </h2>
                      <p className="mt-0.5 text-xs text-[#6d7d8d]">
                        {s.canal} · <time dateTime={s.first_message_at} title={fecha(s.first_message_at)}>{hace(s.first_message_at)}</time> · {veh}
                      </p>
                      {(s.codigo || s.vendedor) && (
                        <p className="mt-0.5 text-xs text-[#6d7d8d]">
                          {s.codigo && <>Cotización <b className="text-navy">{s.codigo}</b></>}
                          {s.codigo && s.vendedor && " · "}
                          {s.vendedor && <>Vendedor: <b className="text-navy">{s.vendedor}</b></>}
                        </p>
                      )}
                      {s.correo && <p className="mt-1 text-xs"><a className="inline-block py-1 font-semibold break-all text-navy underline" href={enlaceCorreo(s)}>{s.correo}</a></p>}
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {compraConfirmada(s) && <Insignia tono="ok">Compra confirmada por WhatsApp</Insignia>}
                      {s.urgencia && <Insignia tono={URGENCIA[s.urgencia].tono}>{URGENCIA[s.urgencia].texto}</Insignia>}
                      {enBandeja ? <Insignia tono="alerta">Necesita respuesta</Insignia> : <Insignia tono={s.envio_pendiente ? "info" : "ok"}>{s.envio_pendiente ? "Precio confirmado" : "Precio enviado"}</Insignia>}
                      {!!s.envio_pendiente && <Insignia tono="alerta">El correo no ha salido</Insignia>}
                    </div>
                  </header>
                  <div className="grid gap-4 px-4 py-4 sm:px-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
                    <div className="grid content-start gap-3">
                      {enBandeja && s.motivo_bandeja && <p className="rounded-lg bg-[#fff5d9] px-3 py-2 text-xs font-semibold text-[#8a5d00]">Por qué está aquí: {s.motivo_bandeja}</p>}
                      <ul className="grid gap-1.5" aria-label="Repuestos pedidos">
                        {s.items.map((i) => {
                          const falta = (i.existencias ?? 0) < i.cantidad
                          return (
                            <li key={i.sku} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#edf0f3] px-3 py-2 text-sm">
                              <span className="min-w-0"><b className="text-navy">{i.sku}</b> · {i.producto}</span>
                              <span className="flex items-center gap-2 text-xs">
                                Pide {i.cantidad} · hay <b className={falta ? "text-[#b3261e]" : "text-ok"}>{i.existencias}</b>
                                {i.precio_unitario != null && <span className="text-[#6d7d8d]">· {pesos(i.precio_unitario)} c/u</span>}
                              </span>
                            </li>
                          )
                        })}
                      </ul>
                      {s.mensaje_cliente && (
                        <figure className="text-sm">
                          <figcaption className="mb-1 text-[11px] font-extrabold tracking-[.6px] text-[#6d7d8d] uppercase">Mensaje del cliente</figcaption>
                          {/* React escapa el texto del cliente; nunca se inserta como HTML (SR-12). */}
                          <blockquote className="border-l-4 border-line pl-3 break-words whitespace-pre-wrap">{s.mensaje_cliente}</blockquote>
                        </figure>
                      )}
                      {s.datos_faltantes && <p className="text-xs text-[#6d7d8d]"><b>Datos faltantes:</b> {s.datos_faltantes}</p>}
                      <section aria-label={`Fotos de la solicitud #${s.id}`}>
                        <p className="mb-1 text-[11px] font-extrabold tracking-[.6px] text-[#6d7d8d] uppercase">Fotos</p>
                        <Fotos entidad="solicitudes" entidadId={String(s.id)} nombre={`Solicitud #${s.id}`} fotos={s.fotos}
                          puedeBorrar={esGerencia} alCambiar={r.recargar} />
                      </section>
                    </div>
                    {enBandeja ? (
                      <div className="grid content-start gap-1.5">
                        <Label htmlFor={`b-${s.id}`}>Respuesta para el cliente</Label>
                        <p className="text-xs text-[#6d7d8d]">{s.borrador_editado ? "Borrador guardado por el equipo." : s.borrador_ia ? "Borrador sugerido por la IA: revíselo antes de enviar." : "Escriba la respuesta (no hay sugerencia de la IA)."}</p>
                        <Textarea id={`b-${s.id}`} rows={5} maxLength={2000} value={borrador(s)} onChange={(e) => setBorradores({ ...borradores, [s.id]: e.target.value })} />
                        <p className="text-right text-[11px] text-[#6d7d8d]">{borrador(s).length}/2000</p>
                      </div>
                    ) : (
                      <div className="grid content-start gap-1 rounded-xl bg-muted/50 p-4">
                        <p className="text-xs text-[#6d7d8d]">Cotizado</p>
                        <p className="text-2xl font-extrabold text-navy">{pesos(s.valor_cotizado)}</p>
                        <p className="text-xs text-[#6d7d8d]">Válido hasta {fecha(s.vigencia_hasta)}</p>
                      </div>
                    )}
                  </div>
                  <footer className="flex flex-wrap gap-2 border-t border-[#edf0f3] bg-[#fbfcfd] px-4 py-3 sm:px-5">
                    {enBandeja ? (
                      <>
                        <Button variant="acento" disabled={ocupado === s.id || !borrador(s).trim()}
                          onClick={() => revisarPrecio(s)}>{ocupado === s.id ? "Un momento…" : "Revisar precio y enviar"}</Button>
                        <Button variant="outline" disabled={ocupado === s.id || !borrador(s).trim()}
                          onClick={() => accion(s.id, async () => {
                            await api("PATCH", `/api/solicitudes/${s.id}/borrador`, { borrador: borrador(s) })
                            setBorradores((previos) => Object.fromEntries(Object.entries(previos).filter(([id]) => Number(id) !== s.id)))
                            avisos.exito("Borrador guardado.")
                          })}>Guardar borrador</Button>
                        {verConversacion}
                        <Button variant="ghost" className="sm:ml-auto" onClick={() => setCierre({ s, resultado: "perdida", motivo: "", sku: "", cantidad: "1" })}>Cerrar como perdida</Button>
                      </>
                    ) : (
                      <>
                        <Button variant="acento" onClick={() => setCierre({ s, resultado: "ganada", motivo: "", sku: "", cantidad: "1" })}>Cerrar solicitud</Button>
                        {!!s.envio_pendiente && <Button variant="outline" disabled={ocupado === s.id} title="El sistema no volverá a enviarle esta cotización"
                          onClick={() => accion(s.id, async () => { await api("POST", `/api/solicitudes/${s.id}/correo-manual`); avisos.exito(`#${s.id}: queda como respondida.`) })}>Ya le escribí</Button>}
                        {verConversacion}
                        {esGerencia && compraConfirmada(s) && s.estado === "precio_enviado" && <Button variant="outline" onClick={() => setCambioVendedor(s)}>Cambiar vendedor</Button>}
                      </>
                    )}
                  </footer>
                </article>
              )
            })}
          </div>
          </>}

          {conversacion && <DialogoConversacion s={conversacion} cerrar={() => setConversacion(null)} />}
          {cambioVendedor && <DialogoVendedor s={cambioVendedor} cerrar={() => setCambioVendedor(null)} guardado={() => { setCambioVendedor(null); r.recargar() }} />}

          <Dialog open={envio !== null} onOpenChange={(o) => { if (!o && ocupado === null) setEnvio(null) }}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Revise antes de enviar · #{envio?.s.id}</DialogTitle>
                <DialogDescription>{envio?.s.cliente} · {envio?.s.segmento}{envio?.s.correo && ` · ${envio.s.correo}`}</DialogDescription>
              </DialogHeader>
              {envio && (
                <div className="grid gap-3 text-sm">
                  <ul className="grid gap-1.5">
                    {envio.precio.items.map((i) => (
                      <li key={i.sku} className="flex justify-between gap-3 rounded-lg border border-[#edf0f3] px-3 py-2">
                        <span className="min-w-0"><b className="text-navy">{i.sku}</b> · {i.producto} × {i.cantidad}
                          <span className="block text-[11px] text-[#6d7d8d]">
                            {i.descuento_pct > 0 ? <><s>{pesos(i.precio_lista)}</s> {pesos(i.precio_unitario)} c/u · descuento {i.descuento_pct} %</> : <>{pesos(i.precio_unitario)} c/u, precio de lista</>}
                            {i.limitado_por_margen && " · ajustado al precio mínimo"}</span></span>
                        <b className="tabular-nums">{pesos(i.subtotal)}</b>
                      </li>
                    ))}
                  </ul>
                  <p className="flex items-baseline justify-between rounded-lg bg-muted/60 p-3">Total con IVA <b className="text-xl text-navy">{pesos(envio.precio.precio_total)}</b></p>
                  <p className="text-xs text-[#6d7d8d]">Después de confirmar no se puede cambiar. Válido hasta {fecha(envio.precio.vigencia_hasta)}</p>
                  <blockquote className="max-h-32 overflow-y-auto border-l-4 border-line pl-3 text-xs break-words whitespace-pre-wrap">{borrador(envio.s)}</blockquote>
                  {!envio.s.correo && <p role="note" className="rounded-lg bg-[#fff5d9] px-3 py-2 text-xs font-semibold text-[#8a5d00]">El cliente no tiene correo: al confirmar, dele el precio usted por {envio.s.canal}.</p>}
                  {envio.s.correo && !envio.precio.correo_configurado && <p role="note" className="rounded-lg bg-[#fff5d9] px-3 py-2 text-xs font-semibold text-[#8a5d00]">El envío automático de correos no está configurado: al confirmar tendrá que escribirle usted a {envio.s.correo}.</p>}
                </div>
              )}
              <DialogFooter>
                <Button variant="outline" onClick={() => setEnvio(null)} disabled={ocupado !== null}>Volver</Button>
                <Button variant="acento" onClick={enviarPrecio} disabled={ocupado !== null}>{ocupado !== null ? "Enviando…" : envio?.s.correo && envio.precio.correo_configurado ? "Enviar precio" : "Confirmar precio"}</Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>

          <Dialog open={cierre !== null} onOpenChange={(o) => { if (!o && ocupado === null) setCierre(null) }}>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Cerrar solicitud #{cierre?.s.id}</DialogTitle>
                <DialogDescription>
                  {cierre?.resultado === "ganada" ? "Una venta ganada descuenta las existencias y no se puede deshacer." : "Indique por qué se perdió: alimenta el análisis de cierre."}
                </DialogDescription>
              </DialogHeader>
              {cierre && (
                <div className="grid gap-4">
                  {cierre.s.estado === "precio_enviado" && (
                    <div className="grid gap-1.5"><Label htmlFor="resultado">Resultado</Label>
                      <NativeSelect id="resultado" className="w-full" value={cierre.resultado} onChange={(e) => setCierre({ ...cierre, resultado: e.target.value as "ganada" | "perdida" })}>
                        <NativeSelectOption value="ganada">Ganada (venta)</NativeSelectOption>
                        <NativeSelectOption value="perdida">Perdida</NativeSelectOption>
                      </NativeSelect></div>
                  )}
                  {cierre.resultado === "perdida" ? (
                    <div className="grid gap-1.5"><Label htmlFor="motivo">Motivo <span className="text-destructive">*</span></Label>
                      <NativeSelect id="motivo" className="w-full" value={cierre.motivo} onChange={(e) => setCierre({ ...cierre, motivo: e.target.value })} required>
                        <NativeSelectOption value="">Seleccione el motivo…</NativeSelectOption>
                        {MOTIVOS.map((m) => <NativeSelectOption key={m} value={m}>{m}</NativeSelectOption>)}
                      </NativeSelect></div>
                  ) : (
                    <>
                      <div className="grid gap-1 rounded-lg bg-muted/60 p-3 text-sm">
                        {cierre.s.items.map((i) => <p key={i.sku} className="flex justify-between gap-3"><span>{i.cantidad} × {i.sku} {i.producto}</span><span className="text-[#6d7d8d]">quedarán {(i.existencias ?? 0) - i.cantidad}</span></p>)}
                        <p>Valor cotizado: <b className="text-navy">{pesos(cierre.s.valor_cotizado)}</b></p>
                      </div>
                      <div className="grid grid-cols-[1fr_96px] gap-3">
                        <div className="grid gap-1.5"><Label htmlFor="extra">Venta cruzada (opcional)</Label>
                          <Input id="extra" placeholder="Ej. FI-602" maxLength={6} value={cierre.sku} aria-invalid={!skuValido} aria-describedby="extra-ayuda"
                            onChange={(e) => setCierre({ ...cierre, sku: e.target.value.toUpperCase() })} />
                          <span id="extra-ayuda" className={cn("text-[11px]", skuValido ? "text-[#6d7d8d]" : "text-destructive")}>
                            {skuValido ? "Referencia adicional vendida en la misma visita." : "Formato: dos letras, guion y tres números."}
                          </span></div>
                        <div className="grid content-start gap-1.5"><Label htmlFor="cant">Cantidad</Label>
                          <Input id="cant" type="number" min={1} max={50} value={cierre.cantidad} onChange={(e) => setCierre({ ...cierre, cantidad: e.target.value })} /></div>
                      </div>
                    </>
                  )}
                </div>
              )}
              <DialogFooter>
                <Button variant="outline" onClick={() => setCierre(null)} disabled={ocupado !== null}>Cancelar</Button>
                <Button variant={cierre?.resultado === "perdida" ? "destructive" : "acento"} onClick={cerrar}
                  disabled={ocupado !== null || (cierre?.resultado === "perdida" && !cierre.motivo) || !skuValido}>
                  {ocupado !== null ? "Guardando…" : cierre?.resultado === "perdida" ? "Cerrar como perdida" : "Registrar venta"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </>
      )}
    </Pagina>
  )
}
