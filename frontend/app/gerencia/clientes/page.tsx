"use client"

import { useCallback, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, type Cliente } from "@/lib/api"
import { cn } from "@/lib/utils"

const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Clientes" }]

function Formulario({ c, cerrar, guardado }: { c: Cliente; cerrar: () => void; guardado: () => void }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const [f, setF] = useState({ nombre: c.nombre, segmento: c.segmento, ciudad: c.ciudad ?? "", dias: String(c.dias_credito) })
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)

  async function guardar() {
    setOcupado(true)
    try {
      await api("PUT", `/api/clientes/${c.id}`, { nombre: f.nombre, segmento: f.segmento, ciudad: f.ciudad || null, dias_credito: Number(f.dias) })
      avisos.exito(`${c.id}: cliente actualizado.`)
      guardado()
    } catch (e) { setError(manejar(e)) } finally { setOcupado(false) }
  }
  function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    if (f.segmento === c.segmento) { guardar(); return }
    confirmar({
      titulo: `¿Cambiar el tipo a ${f.segmento}?`,
      descripcion: "Las próximas cotizaciones usarán el descuento de ese tipo. Los indicadores por tipo de cliente también cuentan sus compras anteriores en el tipo nuevo.",
      accion: "Cambiar tipo", alConfirmar: guardar,
    })
  }
  return (
    <Dialog open onOpenChange={(o) => { if (!o && !ocupado) cerrar() }}>
      <DialogContent>
        <DialogHeader><DialogTitle>Editar {c.id}</DialogTitle><DialogDescription>El cambio queda en la auditoría con su usuario y la hora.</DialogDescription></DialogHeader>
        <form onSubmit={enviar} className="grid gap-4 sm:grid-cols-2">
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="nombre">Nombre o razón social</Label>
            <Input id="nombre" required minLength={2} maxLength={80} value={f.nombre} onChange={(e) => setF({ ...f, nombre: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="segmento">Tipo</Label>
            <NativeSelect id="segmento" className="w-full" value={f.segmento} onChange={(e) => setF({ ...f, segmento: e.target.value as Cliente["segmento"] })}>
              <NativeSelectOption value="Taller">Taller</NativeSelectOption><NativeSelectOption value="Particular">Particular</NativeSelectOption>
            </NativeSelect></div>
          <div className="grid gap-1.5"><Label htmlFor="ciudad">Ciudad</Label>
            <Input id="ciudad" maxLength={60} value={f.ciudad} onChange={(e) => setF({ ...f, ciudad: e.target.value })} /></div>
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="dias">Días de crédito (0 = paga de contado)</Label>
            <Input id="dias" type="number" required min={0} max={120} value={f.dias} onChange={(e) => setF({ ...f, dias: e.target.value })} /></div>
          {error && <p role="alert" className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={cerrar} disabled={ocupado}>Cancelar</Button>
            <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : "Guardar"}</Button></div>
        </form>
        {dialogo}
      </DialogContent>
    </Dialog>
  )
}

export default function Clientes() {
  const { usuario } = useSesion()
  const [texto, setTexto] = useState("")
  const [buscado, setBuscado] = useState("")
  const r = useRecurso(useCallback(() => api<Cliente[]>("GET", "/api/clientes?q=" + encodeURIComponent(buscado)), [buscado]))
  const [editando, setEditando] = useState<Cliente | null>(null)
  const lista = ("datos" in r && r.datos) || null
  // El asesor puede buscar clientes (para registrar pedidos), pero esta pantalla es para corregirlos.
  if (r.estado === "sin_permiso" || usuario?.rol === "asesor") return <Pagina titulo="Clientes" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Clientes" migas={migas} descripcion="Corrija el tipo, la ciudad y la forma de pago. Los clientes nuevos se crean al registrar su primera cotización.">
      <form onSubmit={(e) => { e.preventDefault(); setBuscado(texto.trim()) }}>
        <BarraHerramientas resultado={lista ? (lista.length === 100 ? "Primeros 100: afine la búsqueda" : `${lista.length} ${lista.length === 1 ? "cliente" : "clientes"}`) : undefined}>
          <input type="search" maxLength={80} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar cliente"
            placeholder="Nombre, código o ciudad" className={cn(claseCampo, "min-w-[190px] flex-1")} />
          <Button type="submit" variant="outline">Buscar</Button>
        </BarraHerramientas>
      </form>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista?.length === 0 && <EstadoVacio titulo="Ningún cliente coincide" />}
      {!!lista?.length && (
        <TablaDatos titulo="Clientes" filas={lista} clave={(c) => c.id} columnas={[
          { titulo: "Cliente", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className="block text-[11px] text-[#6d7d8d]">{c.id}</span></span> },
          { titulo: "Tipo", celda: (c) => <Insignia tono={c.segmento === "Taller" ? "info" : "neutro"}>{c.segmento}</Insignia> },
          { titulo: "Ciudad", celda: (c) => c.ciudad ?? "—" },
          { titulo: "Pago", celda: (c) => c.dias_credito ? `Crédito a ${c.dias_credito} días` : "Contado" },
          { titulo: "Correo", celda: (c) => c.tiene_correo ? "Registrado" : "No tiene" },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (c) => <Button size="sm" variant="outline" onClick={() => setEditando(c)} aria-label={`Editar a ${c.nombre}`}>Editar</Button> },
        ]} />
      )}
      {editando && <Formulario c={editando} cerrar={() => setEditando(null)} guardado={() => { setEditando(null); r.recargar() }} />}
    </Pagina>
  )
}
