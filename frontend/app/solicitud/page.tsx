"use client"

import Link from "next/link"
import { useEffect, useMemo, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Textarea } from "@/components/ui/textarea"
import { api, ApiError, fecha, pesos, type ItemSolicitud, type Producto } from "@/lib/api"
import { agregar, cambiarCantidad, MAX_ITEMS, quitar, useCesta, vaciar } from "@/lib/cotizacion"

const ORIGENES = ["Cliente recurrente", "Publicación Instagram", "Pauta Instagram", "Publicación Facebook",
  "Perfil de Google", "Referido", "Difusión WhatsApp talleres", "Otro"]

type Respuesta = { id: number; estado: string; mensaje: string; precio_total?: number; vigencia_hasta?: string; items?: ItemSolicitud[] }

export default function Solicitud() {
  const { aviso, error, limpiar } = useAviso()
  const clave = useMemo(() => crypto.randomUUID(), [])
  const cesta = useCesta()
  const [productos, setProductos] = useState<Producto[]>([])
  const [skuNuevo, setSkuNuevo] = useState("")
  const [f, setF] = useState({ nombre: "", correo: "", tipo_cliente: "Particular", origen: "", marca: "", linea: "", anio: "", mensaje: "" })
  const [ley, setLey] = useState(false)
  const [seguimiento, setSeguimiento] = useState(false)
  const [campana, setCampana] = useState<string | null>(null)
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [enviando, setEnviando] = useState(false)
  const [respuesta, setRespuesta] = useState<Respuesta | null>(null)

  useEffect(() => {
    const p = new URLSearchParams(window.location.search)
    setCampana(p.get("c"))
    setF((x) => ({ ...x, marca: p.get("marca") ?? "", linea: p.get("linea") ?? "", anio: p.get("anio") ?? "" }))
    api<Producto[]>("GET", "/api/catalogo").then((lista) => {
      setProductos(lista)
      setSkuNuevo(lista[0]?.sku ?? "")
    }).catch(error)
  }, [error])

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value })
  const err = (k: string) => campos[k] && <span className="text-xs text-destructive">{campos[k]}</span>
  const estimado = cesta.reduce((t, i) => t + i.precio_cop * i.cantidad, 0)

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    limpiar()
    setCampos({})
    if (!cesta.length) {
      setCampos({ items: "Agregue al menos una referencia." })
      return
    }
    setEnviando(true)
    const anio = f.anio ? Number(f.anio) : null
    try {
      const r = await api<Respuesta>("POST", "/api/solicitudes", {
        nombre: f.nombre, correo: f.correo, tipo_cliente: f.tipo_cliente, canal: "Web", origen: f.origen || null, campana,
        items: cesta.map((i) => ({ sku: i.sku, cantidad: i.cantidad })),
        vehiculo: f.marca || f.linea || anio ? { marca: f.marca || null, linea: f.linea || null, anio } : null,
        mensaje: f.mensaje || null, acepta_ley_1581: ley, autoriza_seguimiento: seguimiento,
      }, { "Idempotency-Key": clave })
      vaciar()
      setRespuesta(r)
    } catch (ex) {
      if (ex instanceof ApiError) {
        const c: Record<string, string> = {}
        for (const [k, v] of Object.entries(ex.campos)) c[k.startsWith("items") ? "items" : k.split(".").pop()!] = v
        setCampos(c)
      }
      error(ex)
    } finally {
      setEnviando(false)
    }
  }

  if (respuesta) {
    return (
      <Pagina titulo="Solicitud recibida">
        <Card>
          <CardHeader>
            <CardTitle>Solicitud #{respuesta.id}</CardTitle>
            <CardDescription>{respuesta.mensaje}</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3">
            {respuesta.estado === "precio_enviado" && respuesta.items && (
              <>
                <TablaDatos clave={(i) => i.sku} filas={respuesta.items} columnas={[
                  { titulo: "Referencia", celda: (i) => `${i.sku} · ${i.producto}` },
                  { titulo: "Cant.", celda: (i) => i.cantidad },
                  { titulo: "Precio unitario", celda: (i) => pesos(i.precio_unitario) },
                ]} />
                <p className="text-xl font-extrabold text-navy">Total: {pesos(respuesta.precio_total)}</p>
                <p className="text-sm text-muted-foreground">Precio válido hasta {fecha(respuesta.vigencia_hasta)}</p>
              </>
            )}
            <Link href="/" className="text-sm font-semibold text-navy underline">Volver al catálogo</Link>
          </CardContent>
        </Card>
      </Pagina>
    )
  }

  return (
    <Pagina titulo="Su cotización" aviso={aviso}>
      <form onSubmit={enviar} noValidate className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px] lg:items-start">
        <div className="grid gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Repuestos ({cesta.length} de {MAX_ITEMS})</CardTitle>
              <CardDescription>El precio final lo calcula el sistema según su tipo de cliente y las existencias.</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3">
              {cesta.length === 0 && <p className="text-sm text-muted-foreground">Aún no hay repuestos. Agréguelos desde el <Link className="underline" href="/">catálogo</Link> o elija uno aquí.</p>}
              {cesta.map((i) => (
                <div key={i.sku} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-white p-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-bold">{i.producto}</p>
                    <p className="text-xs text-muted-foreground">Ref. {i.sku} · {pesos(i.precio_cop)} c/u (lista)</p>
                  </div>
                  <Label htmlFor={`c-${i.sku}`} className="sr-only">Cantidad de {i.producto}</Label>
                  <Input id={`c-${i.sku}`} type="number" min={1} max={50} className="w-20" value={i.cantidad}
                    onChange={(e) => cambiarCantidad(i.sku, Number(e.target.value) || 1)} />
                  <Button type="button" variant="ghost" size="sm" onClick={() => quitar(i.sku)} aria-label={`Quitar ${i.producto}`}>Quitar</Button>
                </div>
              ))}
              {cesta.length < MAX_ITEMS && (
                <div className="flex flex-wrap items-end gap-2">
                  <div className="grid min-w-0 flex-1 gap-1.5">
                    <Label htmlFor="nuevo">Agregar referencia</Label>
                    <NativeSelect id="nuevo" value={skuNuevo} onChange={(e) => setSkuNuevo(e.target.value)} className="w-full">
                      {productos.map((p) => <NativeSelectOption key={p.sku} value={p.sku}>{p.sku} · {p.producto}</NativeSelectOption>)}
                    </NativeSelect>
                  </div>
                  <Button type="button" variant="outline" onClick={() => {
                    const p = productos.find((x) => x.sku === skuNuevo)
                    if (p) agregar({ sku: p.sku, producto: p.producto, precio_cop: p.precio_cop })
                  }}>Agregar</Button>
                </div>
              )}
              {err("items")}
            </CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Vehículo</CardTitle><CardDescription>Con marca, línea y año confirmamos la compatibilidad.</CardDescription></CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-3">
              <div className="grid gap-1.5"><Label htmlFor="marca">Marca</Label><Input id="marca" maxLength={40} value={f.marca} onChange={set("marca")} /></div>
              <div className="grid gap-1.5"><Label htmlFor="linea">Línea</Label><Input id="linea" maxLength={40} value={f.linea} onChange={set("linea")} /></div>
              <div className="grid gap-1.5"><Label htmlFor="anio">Año</Label><Input id="anio" type="number" min={1950} max={2030} value={f.anio} onChange={set("anio")} aria-invalid={!!campos.anio} />{err("anio")}</div>
              <div className="grid gap-1.5 sm:col-span-3"><Label htmlFor="mensaje">Mensaje (opcional)</Label>
                <Textarea id="mensaje" maxLength={1000} rows={3} placeholder="Cuéntenos qué le pasa al vehículo o qué necesita" value={f.mensaje} onChange={set("mensaje")} /></div>
            </CardContent>
          </Card>
        </div>

        <Card className="lg:sticky lg:top-4">
          <CardHeader><CardTitle>Sus datos</CardTitle></CardHeader>
          <CardContent className="grid gap-4">
            <div className="grid gap-1.5"><Label htmlFor="nombre">Nombre o razón social</Label>
              <Input id="nombre" required maxLength={80} autoComplete="name" value={f.nombre} onChange={set("nombre")} aria-invalid={!!campos.nombre} />{err("nombre")}</div>
            <div className="grid gap-1.5"><Label htmlFor="correo">Correo</Label>
              <Input id="correo" type="email" required maxLength={120} autoComplete="email" value={f.correo} onChange={set("correo")} aria-invalid={!!campos.correo} />{err("correo")}</div>
            <div className="grid grid-cols-2 gap-3">
              <div className="grid gap-1.5"><Label htmlFor="tipo">Usted es</Label>
                <NativeSelect id="tipo" value={f.tipo_cliente} onChange={set("tipo_cliente")} className="w-full">
                  <NativeSelectOption value="Particular">Particular</NativeSelectOption>
                  <NativeSelectOption value="Taller">Taller</NativeSelectOption>
                </NativeSelect></div>
              <div className="grid gap-1.5"><Label htmlFor="origen">¿Cómo nos conoció?</Label>
                <NativeSelect id="origen" value={f.origen} onChange={set("origen")} className="w-full">
                  <NativeSelectOption value="">Prefiero no decir</NativeSelectOption>
                  {ORIGENES.map((o) => <NativeSelectOption key={o} value={o}>{o}</NativeSelectOption>)}
                </NativeSelect></div>
            </div>
            <div className="flex items-start gap-2 text-sm">
              <Checkbox id="ley" checked={ley} onCheckedChange={(v) => setLey(v === true)} aria-invalid={!!campos.acepta_ley_1581} />
              <Label htmlFor="ley" className="leading-snug font-normal">Autorizo el tratamiento de mis datos personales para responder esta solicitud, según la Ley 1581 de 2012.</Label>
            </div>
            {err("acepta_ley_1581")}
            <div className="flex items-start gap-2 text-sm">
              <Checkbox id="seg" checked={seguimiento} onCheckedChange={(v) => setSeguimiento(v === true)} />
              <Label htmlFor="seg" className="leading-snug font-normal">Acepto recibir hasta dos mensajes de seguimiento sobre esta cotización. Puedo darme de baja cuando quiera.</Label>
            </div>
            <div className="rounded-xl bg-muted/60 p-3 text-sm">
              Estimado a precio de lista: <strong className="text-navy">{pesos(estimado)}</strong>
              <span className="block text-xs text-muted-foreground">Los talleres reciben su descuento al calcular el precio.</span>
            </div>
            <button type="submit" disabled={enviando}
              className="min-h-12 rounded-xl bg-amber px-5 font-extrabold text-navy transition hover:bg-amber-light disabled:opacity-60">
              {enviando ? "Enviando…" : "Solicitar precio →"}
            </button>
          </CardContent>
        </Card>
      </form>
    </Pagina>
  )
}
