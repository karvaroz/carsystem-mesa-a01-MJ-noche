"use client"

import { useEffect, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { BuscadorCliente } from "@/components/buscador-cliente"
import { useConfirmar } from "@/components/confirmar"
import { errorAlGuardar } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError, dia, type Producto } from "@/lib/api"
import { CANALES, nombreResponsable, responsableInactivo, TIPOS, type Pqr } from "@/lib/pqr"

type Opciones = { responsables: { id: string; nombre: string }[]; ventas: { id: number; codigo: string | null; fecha: string; productos: string }[] }
export type Campos = { tipo: string; descripcion: string; sku: string; responsable: string }
export type Cambio = React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>

export const MINIMO = 5 // el de la API, para la descripción y la respuesta
export const MAXIMO = 1000
export const DESCARTAR = { titulo: "¿Descartar lo que escribió?", descripcion: "Tiene cambios sin guardar.", accion: "Descartar", peligro: true }
export const claseDialogo = "max-h-[90vh] grid-cols-1 overflow-y-auto sm:max-w-2xl"
export const Req = () => <span className="text-destructive" aria-hidden> *</span>

export const esConflicto = (ex: unknown) => ex instanceof ApiError && ex.status === 409

/** Productos, responsables y ventas del cliente. Si fallan, el formulario sigue abierto: solo faltan esas listas. */
export function useOpciones(clienteId: string | null) {
  const [productos, setProductos] = useState<Producto[]>([])
  const [opciones, setOpciones] = useState<(Opciones & { de: string | null }) | null>(null)
  const [errorProductos, setErrorProductos] = useState("")
  const [errorOpciones, setErrorOpciones] = useState("")
  const [intento, setIntento] = useState(0)
  useEffect(() => {
    let vigente = true
    api<Producto[]>("GET", "/api/catalogo")
      .then((p) => { if (vigente) { setProductos(p); setErrorProductos("") } })
      .catch((e) => { if (vigente) setErrorProductos(errorAlGuardar(e)) })
    return () => { vigente = false }
  }, [intento])
  useEffect(() => {
    let vigente = true
    api<Opciones>("GET", `/api/pqr/opciones${clienteId ? `?cliente_id=${encodeURIComponent(clienteId)}` : ""}`)
      .then((o) => { if (vigente) { setOpciones({ ...o, de: clienteId }); setErrorOpciones("") } })
      .catch((e) => { if (vigente) setErrorOpciones(errorAlGuardar(e)) })
    return () => { vigente = false }
  }, [clienteId, intento])
  return {
    productos,
    responsables: opciones?.responsables ?? [],
    /** null mientras llegan las de este cliente: nunca se ofrecen las de otro */
    ventas: clienteId && opciones?.de === clienteId ? opciones.ventas : null,
    error: errorOpciones || errorProductos,
    reintentar: () => setIntento((n) => n + 1),
  }
}

export function ErrorOpciones({ error, reintentar }: { error: string; reintentar: () => void }) {
  if (!error) return null
  return (
    <div role="alert" className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-sm text-[#8a5d00]">
      <span>No pudimos cargar las listas del formulario. {error}</span>
      <Button type="button" size="sm" variant="outline" onClick={reintentar}>Reintentar</Button>
    </div>
  )
}

export function Contador({ id, texto }: { id: string; texto: string }) {
  return <span id={id} className="text-xs text-[#6d7d8d] tabular-nums">{texto.length} de {MAXIMO} caracteres</span>
}

export function CampoTipo({ valor, cambiar }: { valor: string; cambiar: (e: Cambio) => void }) {
  return (
    <div className="grid gap-1.5"><Label htmlFor="pqr-tipo">Tipo<Req /></Label>
      <NativeSelect id="pqr-tipo" className="w-full" required value={valor} onChange={cambiar}>
        {!valor && <NativeSelectOption value="">Elija el tipo</NativeSelectOption>}
        {TIPOS.map((t) => <NativeSelectOption key={t} value={t}>{t}</NativeSelectOption>)}
      </NativeSelect></div>
  )
}

export function CampoDescripcion({ valor, cambiar }: { valor: string; cambiar: (e: Cambio) => void }) {
  return (
    <div className="grid gap-1.5"><Label htmlFor="pqr-descripcion">Descripción<Req /></Label>
      <Textarea id="pqr-descripcion" rows={3} required maxLength={MAXIMO} aria-describedby="pqr-descripcion-contador" value={valor} onChange={cambiar} />
      <Contador id="pqr-descripcion-contador" texto={valor} /></div>
  )
}

/** Referencia y responsable. El valor guardado se ofrece siempre, aunque ya no esté en la lista o aún no haya cargado. */
export function CamposOpcionales({ f, cambiar, base, productos, responsables }: {
  f: Campos; cambiar: (k: "sku" | "responsable") => (e: Cambio) => void; base: Pqr | null
  productos: Producto[]; responsables: Opciones["responsables"]
}) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      <div className="grid min-w-0 gap-1.5"><Label htmlFor="pqr-sku">Producto (opcional)</Label>
        <NativeSelect id="pqr-sku" className="w-full" value={f.sku} onChange={cambiar("sku")}>
          <NativeSelectOption value="">Sin producto</NativeSelectOption>
          {base?.sku && !productos.some((p) => p.sku === base.sku) && <NativeSelectOption value={base.sku}>{base.sku} · {base.producto}</NativeSelectOption>}
          {productos.map((p) => <NativeSelectOption key={p.sku} value={p.sku}>{p.sku} · {p.producto}</NativeSelectOption>)}
        </NativeSelect></div>
      <div className="grid min-w-0 gap-1.5"><Label htmlFor="pqr-responsable">Responsable (opcional)</Label>
        <NativeSelect id="pqr-responsable" className="w-full" value={f.responsable} onChange={cambiar("responsable")}>
          <NativeSelectOption value="">Sin responsable</NativeSelectOption>
          {base?.responsable_id && !responsables.some((r) => r.id === base.responsable_id) && <NativeSelectOption value={base.responsable_id}>{nombreResponsable(base)}</NativeSelectOption>}
          {responsables.map((r) => <NativeSelectOption key={r.id} value={r.id}>{r.nombre}</NativeSelectOption>)}
        </NativeSelect></div>
    </div>
  )
}

/** Registra una PQR. Con «historica» continúa ese caso: mismo cliente, y sus datos como punto de partida. */
export function FormularioPqr({ historica, cerrar, guardado, alConflicto }: {
  historica: Pqr | null; cerrar: () => void; guardado: () => void; alConflicto: () => void
}) {
  const avisos = useAvisos()
  const { confirmar, dialogo } = useConfirmar()
  // La API no acepta un responsable inactivo en una PQR nueva: se empieza sin él y no se ofrece.
  const base = historica && responsableInactivo(historica) ? { ...historica, responsable_id: null, responsable: null } : historica
  const [inicial] = useState({
    cliente: historica ? { id: historica.cliente_id, nombre: historica.cliente } : null as { id: string; nombre: string } | null,
    nombre: "", tipo_cliente: "Particular", correo: "", ley: false,
    tipo: historica?.tipo ?? "", canal: historica?.canal ?? "", descripcion: historica?.descripcion ?? "",
    venta: "", sku: historica?.sku ?? "", responsable: base?.responsable_id ?? "",
  })
  const [f, setF] = useState(inicial)
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  const o = useOpciones(f.cliente?.id ?? null)
  const hayCambios = JSON.stringify(f) !== JSON.stringify(inicial)
  useAvisoSinGuardar(hayCambios)
  const set = (k: Exclude<keyof typeof f, "cliente" | "ley">) => (e: Cambio) => setF({ ...f, [k]: e.target.value })

  function salir() {
    if (ocupado) return
    if (hayCambios) confirmar({ ...DESCARTAR, alConfirmar: cerrar })
    else cerrar()
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    const falta = !f.cliente && f.nombre.trim().length < 2 ? "Elija un cliente o escriba el nombre del cliente nuevo."
      : !f.ley ? "Pregunte al cliente si autoriza el tratamiento de sus datos: sin eso no se puede registrar."
        : !f.tipo ? "Elija el tipo de PQR."
          : !f.canal ? "Indique por dónde llegó la PQR."
            : f.descripcion.trim().length < MINIMO ? `Escriba la descripción, de al menos ${MINIMO} caracteres.` : ""
    setError(falta)
    if (falta) return
    setOcupado(true)
    try {
      const r = await api<{ id: number; codigo: string }>("POST", "/api/pqr", {
        ...(f.cliente ? { cliente_id: f.cliente.id } : { nombre: f.nombre.trim(), tipo_cliente: f.tipo_cliente, correo: f.correo.trim() || null }),
        acepta_ley_1581: f.ley, tipo: f.tipo, canal: f.canal, descripcion: f.descripcion.trim(), solicitud_id: f.venta ? Number(f.venta) : null,
        sku: f.sku || null, responsable: f.responsable || null, hist_pqr_id: historica?.codigo ?? null,
      })
      avisos.exito(`${r.codigo} registrada.`)
      guardado()
    } catch (ex) {
      setError(errorAlGuardar(ex))
      if (esConflicto(ex)) alConflicto()
    } finally { setOcupado(false) }
  }

  return (
    <>
      <Dialog open onOpenChange={(abierto) => { if (!abierto) salir() }}>
        <DialogContent className={claseDialogo}>
          <DialogHeader>
            <DialogTitle>{historica ? `Continuar ${historica.codigo}` : "Registrar PQR"}</DialogTitle>
            <DialogDescription>{historica ? "Se crea una PQR nueva enlazada. La histórica no cambia." : "Petición, queja, reclamo o garantía de un cliente."}</DialogDescription>
          </DialogHeader>
          <form onSubmit={enviar} noValidate className="grid grid-cols-1 gap-4">
            {f.cliente ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-muted/60 p-3 text-sm">
                <span className="min-w-0 wrap-anywhere"><b className="text-navy">{f.cliente.nombre}</b> · {f.cliente.id}</span>
                {!historica && <Button type="button" size="sm" variant="outline" disabled={ocupado} onClick={() => setF({ ...f, cliente: null, ley: false, venta: "" })}>Cambiar</Button>}
              </div>
            ) : <>
              <BuscadorCliente elegir={(c) => setF({ ...f, cliente: { id: c.id, nombre: c.nombre }, nombre: "", correo: "", ley: false, venta: "" })} />
              <div className="grid grid-cols-1 gap-4 border-t border-line pt-4 sm:grid-cols-2">
                <div className="grid gap-1.5"><Label htmlFor="pqr-nombre">O cliente nuevo: nombre o razón social<Req /></Label>
                  <Input id="pqr-nombre" maxLength={80} autoComplete="off" value={f.nombre} onChange={set("nombre")} /></div>
                <div className="grid gap-1.5"><Label htmlFor="pqr-tipo-cliente">Tipo de cliente</Label>
                  <NativeSelect id="pqr-tipo-cliente" className="w-full" value={f.tipo_cliente} onChange={set("tipo_cliente")}>
                    <NativeSelectOption value="Particular">Particular</NativeSelectOption><NativeSelectOption value="Taller">Taller</NativeSelectOption>
                  </NativeSelect></div>
                <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="pqr-correo">Correo (opcional)</Label>
                  <Input id="pqr-correo" type="email" maxLength={120} autoComplete="off" value={f.correo} onChange={set("correo")} /></div>
              </div>
            </>}
            <div className="flex items-start gap-2"><Checkbox id="pqr-ley" checked={f.ley} onCheckedChange={(v) => setF({ ...f, ley: v === true })} />
              <Label htmlFor="pqr-ley" className="leading-snug font-normal"><span>El cliente autorizó el tratamiento de sus datos para esta solicitud (Ley 1581 de 2012).<Req /></span></Label></div>
            <div className="grid grid-cols-1 gap-4 border-t border-line pt-4 sm:grid-cols-2">
              <CampoTipo valor={f.tipo} cambiar={set("tipo")} />
              <div className="grid gap-1.5"><Label htmlFor="pqr-canal">¿Por dónde llegó?<Req /></Label>
                <NativeSelect id="pqr-canal" className="w-full" required value={f.canal} onChange={set("canal")}>
                  {!f.canal && <NativeSelectOption value="">Elija el canal</NativeSelectOption>}
                  {CANALES.map((c) => <NativeSelectOption key={c} value={c}>{c}</NativeSelectOption>)}
                </NativeSelect></div>
            </div>
            <CampoDescripcion valor={f.descripcion} cambiar={set("descripcion")} />
            {f.cliente && (o.ventas?.length === 0 ? (
              <p className="text-sm">Este cliente no tiene ventas registradas en la aplicación. <span className="block text-xs text-[#6d7d8d]">Si compró antes, escríbalo en la descripción.</span></p>
            ) : (
              <div className="grid min-w-0 gap-1.5"><Label htmlFor="pqr-venta">Venta (opcional)</Label>
                <NativeSelect id="pqr-venta" className="w-full" value={f.venta} disabled={!o.ventas} onChange={set("venta")}>
                  <NativeSelectOption value="">{o.ventas ? "Sin venta" : o.error ? "No disponible" : "Cargando ventas…"}</NativeSelectOption>
                  {o.ventas?.map((v) => <NativeSelectOption key={v.id} value={String(v.id)}>{[v.codigo ?? `#${v.id}`, dia(v.fecha), v.productos].join(" · ")}</NativeSelectOption>)}
                </NativeSelect></div>
            ))}
            <CamposOpcionales f={f} cambiar={set} base={base} productos={o.productos} responsables={o.responsables} />
            <ErrorOpciones error={o.error} reintentar={o.reintentar} />
            {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={salir} disabled={ocupado}>Cancelar</Button>
              <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : "Registrar PQR"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      {dialogo}
    </>
  )
}
