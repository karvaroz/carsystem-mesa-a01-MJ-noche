"use client"

import Link from "next/link"
import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { EstadoError, SinPermiso } from "@/components/estados"
import { useManejarError, useRecurso } from "@/components/recurso"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, type SolicitudBandeja } from "@/lib/api"
import { paraAsignar, type Vendedor } from "@/lib/vendedores"

const cargar = () => api<Vendedor[]>("GET", "/api/vendedores")

/** Cambia el vendedor de una compra confirmada por WhatsApp. La API verifica el rol, la compra y que el vendedor esté activo. */
export function DialogoVendedor({ s, cerrar, guardado }: { s: SolicitudBandeja; cerrar: () => void; guardado: () => void }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const r = useRecurso(cargar)
  const [elegido, setElegido] = useState("")
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  const opciones = "datos" in r && r.datos ? paraAsignar(r.datos, s.vendedor_id) : null
  const nuevo = opciones?.find((v) => String(v.id) === elegido)

  async function cambiar() {
    if (!nuevo) return
    setError("")
    setOcupado(true)
    try {
      await api("PATCH", `/api/solicitudes/${s.id}/vendedor`, { vendedor_id: nuevo.id })
      avisos.exito(`#${s.id}: ahora la atiende ${nuevo.nombre}.`)
      guardado()
    } catch (e) { setError(manejar(e)) } finally { setOcupado(false) }
  }

  return (
    <Dialog open onOpenChange={(o) => { if (!o && !ocupado) cerrar() }}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Cambiar vendedor · #{s.id}</DialogTitle>
          <DialogDescription>{s.vendedor && `Ahora la atiende ${s.vendedor}. `}La aplicación no le avisa al nuevo vendedor: dígaselo usted.</DialogDescription>
        </DialogHeader>
        {r.estado === "sin_permiso" && <SinPermiso />}
        {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
        {r.estado === "cargando" && !opciones && <p className="text-sm text-muted-foreground">Cargando vendedores…</p>}
        {opciones?.length === 0 && (
          <p>No hay otro vendedor activo. <Link href="/gerencia/vendedores/" className="font-semibold text-navy underline">Ir a Vendedores</Link></p>
        )}
        {!!opciones?.length && (
          <div className="grid gap-1.5"><Label htmlFor="nuevo-vendedor">Nuevo vendedor</Label>
            <NativeSelect id="nuevo-vendedor" className="w-full" value={elegido} disabled={ocupado} onChange={(e) => setElegido(e.target.value)}>
              <NativeSelectOption value="">Seleccione…</NativeSelectOption>
              {opciones.map((v) => <NativeSelectOption key={v.id} value={v.id}>{v.nombre}</NativeSelectOption>)}
            </NativeSelect></div>
        )}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={cerrar} disabled={ocupado}>Cancelar</Button>
          <Button variant="acento" onClick={cambiar} disabled={ocupado || !nuevo}>{ocupado ? "Guardando…" : "Cambiar"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
