"use client"

import { useCallback, useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { api, fecha, pesos, type SolicitudBandeja } from "@/lib/api"

const MOTIVOS = ["Precio", "Compró a competidor", "Respuesta tardía", "Sin seguimiento", "Sin disponibilidad"]
const COLOR_URGENCIA = { alta: "destructive", media: "secondary", baja: "outline" } as const

type Cierre = { resultado: "ganada" | "perdida"; valor_cop: number | null; reorden: { sku: string; existencias: number; stock_minimo: number }[] }

export default function Bandeja() {
  const { aviso, error, ok } = useAviso()
  const [estado, setEstado] = useState<"pendientes" | "abiertas">("pendientes")
  const [lista, setLista] = useState<SolicitudBandeja[] | null>(null)
  const [borradores, setBorradores] = useState<Record<number, string>>({})
  const [cerrando, setCerrando] = useState<{ id: number; soloPerdida: boolean } | null>(null)
  const [cierre, setCierre] = useState({ resultado: "ganada", motivo: "", sku: "", cantidad: "1" })

  const cargar = useCallback(async () => {
    setLista(null)
    try {
      const datos = await api<SolicitudBandeja[]>("GET", "/api/bandeja?estado=" + estado)
      setLista(datos)
      setBorradores(Object.fromEntries(datos.map((s) => [s.id, s.borrador_ia ?? ""])))
    } catch (e) {
      error(e)
      setLista([])
    }
  }, [estado, error])

  useEffect(() => {
    cargar()
  }, [cargar])

  async function confirmar(id: number) {
    try {
      const r = await api<{ precio_total: number }>("POST", `/api/solicitudes/${id}/confirmar`, { borrador: borradores[id] || null })
      ok(`Precio enviado: ${pesos(r.precio_total)}.`)
      cargar()
    } catch (e) {
      error(e)
    }
  }

  async function guardar(id: number) {
    try {
      await api("PATCH", `/api/solicitudes/${id}/borrador`, { borrador: borradores[id] })
      ok("Borrador guardado.")
    } catch (e) {
      error(e)
    }
  }

  async function cerrar() {
    if (!cerrando) return
    const cuerpo = {
      resultado: cierre.resultado,
      motivo: cierre.motivo || null,
      items_adicionales: cierre.sku ? [{ sku: cierre.sku.toUpperCase(), cantidad: Number(cierre.cantidad) }] : [],
    }
    try {
      const r = await api<Cierre>("POST", `/api/solicitudes/${cerrando.id}/cierre`, cuerpo)
      const reorden = r.reorden.length
        ? " Reordenar: " + r.reorden.map((x) => `${x.sku} (${x.existencias} ≤ mínimo ${x.stock_minimo})`).join(", ")
        : ""
      ok(`Solicitud cerrada como ${r.resultado}${r.valor_cop ? " por " + pesos(r.valor_cop) : ""}.${reorden}`)
      setCerrando(null)
      cargar()
    } catch (e) {
      setCerrando(null)
      error(e)
    }
  }

  return (
    <Pagina titulo="Bandeja del asesor" aviso={aviso}>
      <Tabs value={estado} onValueChange={(v) => setEstado(v as typeof estado)} className="mb-4">
        <TabsList>
          <TabsTrigger value="pendientes">Pendientes</TabsTrigger>
          <TabsTrigger value="abiertas">Con precio enviado</TabsTrigger>
        </TabsList>
      </Tabs>
      <div aria-live="polite" className="grid gap-4">
        {lista === null && <p className="text-sm text-muted-foreground">Cargando…</p>}
        {lista?.length === 0 && (
          <p className="text-sm text-muted-foreground">{estado === "pendientes" ? "Sin solicitudes pendientes." : "No hay cotizaciones abiertas."}</p>
        )}
        {lista?.map((s) => {
          const veh = [s.vehiculo_marca, s.vehiculo_linea, s.vehiculo_anio].filter(Boolean).join(" ") || "Vehículo no indicado"
          return (
            <Card key={s.id}>
              <CardHeader>
                <CardTitle className="flex flex-wrap items-center gap-2">
                  #{s.id} · {s.cliente} <Badge variant="outline">{s.segmento}</Badge>
                  {s.urgencia && <Badge variant={COLOR_URGENCIA[s.urgencia]}>Urgencia {s.urgencia}</Badge>}
                </CardTitle>
                <CardDescription>{s.canal} · llegó {fecha(s.first_message_at)} · {veh}</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-3">
                {s.motivo_bandeja && <p className="text-sm font-medium text-amber-700">{s.motivo_bandeja}</p>}
                {s.envio_pendiente === 1 && (
                  <p className="text-sm font-medium text-amber-700">El correo con el precio está pendiente: se reintenta automáticamente.</p>
                )}
                <TablaDatos clave={(i) => i.sku} filas={s.items} columnas={[
                  { titulo: "SKU", celda: (i) => i.sku },
                  { titulo: "Producto", celda: (i) => i.producto },
                  { titulo: "Cant.", celda: (i) => i.cantidad },
                  { titulo: "Existencias", celda: (i) => i.existencias },
                  { titulo: "Precio", celda: (i) => pesos(i.precio_unitario) },
                ]} />
                {/* Texto del cliente: React lo escapa, nunca se inserta como HTML (SR-12). */}
                {s.mensaje_cliente && <blockquote className="border-l-4 pl-3 text-sm whitespace-pre-wrap break-words">{s.mensaje_cliente}</blockquote>}
                {s.datos_faltantes && <p className="text-sm text-muted-foreground">Datos faltantes: {s.datos_faltantes}</p>}
                {s.estado === "en_bandeja" ? (
                  <div className="grid gap-1.5">
                    <Label htmlFor={`b-${s.id}`}>Respuesta para el cliente {s.borrador_ia ? "(borrador de IA, revíselo)" : "(sin borrador de IA)"}</Label>
                    <Textarea id={`b-${s.id}`} rows={4} maxLength={2000} value={borradores[s.id] ?? ""}
                      onChange={(e) => setBorradores({ ...borradores, [s.id]: e.target.value })} />
                    <p className="text-xs text-muted-foreground">El precio lo agrega el sistema al confirmar.</p>
                  </div>
                ) : (
                  <p className="text-lg font-semibold">
                    Cotizado: {pesos(s.valor_cotizado)} <span className="text-xs font-normal text-muted-foreground">válido hasta {fecha(s.vigencia_hasta)}</span>
                  </p>
                )}
              </CardContent>
              <CardFooter className="flex flex-wrap gap-2">
                {s.estado === "en_bandeja" ? (
                  <>
                    <Button onClick={() => confirmar(s.id)}>Confirmar y enviar precio</Button>
                    <Button variant="outline" onClick={() => guardar(s.id)}>Guardar borrador</Button>
                    <Button variant="ghost" onClick={() => { setCierre({ resultado: "perdida", motivo: "", sku: "", cantidad: "1" }); setCerrando({ id: s.id, soloPerdida: true }) }}>
                      Cerrar como perdida
                    </Button>
                  </>
                ) : (
                  <Button onClick={() => { setCierre({ resultado: "ganada", motivo: "", sku: "", cantidad: "1" }); setCerrando({ id: s.id, soloPerdida: false }) }}>
                    Cerrar solicitud
                  </Button>
                )}
              </CardFooter>
            </Card>
          )
        })}
      </div>

      <Dialog open={cerrando !== null} onOpenChange={(o) => !o && setCerrando(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cerrar solicitud #{cerrando?.id}</DialogTitle>
            <DialogDescription>Una venta ganada descuenta las existencias.</DialogDescription>
          </DialogHeader>
          <div className="grid gap-3">
            <div className="grid gap-1.5"><Label htmlFor="resultado">Resultado</Label>
              <NativeSelect id="resultado" value={cierre.resultado} onChange={(e) => setCierre({ ...cierre, resultado: e.target.value })}>
                {!cerrando?.soloPerdida && <NativeSelectOption value="ganada">Ganada</NativeSelectOption>}
                <NativeSelectOption value="perdida">Perdida</NativeSelectOption>
              </NativeSelect></div>
            {cierre.resultado === "perdida" ? (
              <div className="grid gap-1.5"><Label htmlFor="motivo">Motivo</Label>
                <NativeSelect id="motivo" value={cierre.motivo} onChange={(e) => setCierre({ ...cierre, motivo: e.target.value })}>
                  <NativeSelectOption value="">Seleccione…</NativeSelectOption>
                  {MOTIVOS.map((m) => <NativeSelectOption key={m} value={m}>{m}</NativeSelectOption>)}
                </NativeSelect></div>
            ) : (
              <div className="grid grid-cols-3 gap-3">
                <div className="col-span-2 grid gap-1.5"><Label htmlFor="extra">Venta cruzada: referencia adicional</Label>
                  <Input id="extra" placeholder="FI-602" maxLength={6} value={cierre.sku} onChange={(e) => setCierre({ ...cierre, sku: e.target.value })} /></div>
                <div className="grid gap-1.5"><Label htmlFor="cant">Cantidad</Label>
                  <Input id="cant" type="number" min={1} max={50} value={cierre.cantidad} onChange={(e) => setCierre({ ...cierre, cantidad: e.target.value })} /></div>
              </div>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setCerrando(null)}>Cancelar</Button>
            <Button onClick={cerrar}>Cerrar solicitud</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Pagina>
  )
}
