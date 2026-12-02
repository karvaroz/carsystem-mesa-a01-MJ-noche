"use client"

import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"

type Pregunta = { id: number; pregunta: string; respuesta: string; version: number; activo: number }
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Preguntas de la IA" }]
const cargar = () => api<Pregunta[]>("GET", "/api/conocimiento")

function Formulario({ p, cerrar, guardado }: { p: Pregunta | null; cerrar: () => void; guardado: () => void }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const [f, setF] = useState({ pregunta: p?.pregunta ?? "", respuesta: p?.respuesta ?? "" })
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setOcupado(true)
    try {
      if (p) await api("PUT", `/api/conocimiento/${p.id}`, { ...f, activo: !!p.activo })
      else await api("POST", "/api/conocimiento", f)
      avisos.exito(p ? "Pregunta actualizada." : "Pregunta agregada. La IA la usa desde la próxima solicitud.")
      guardado()
    } catch (ex) { setError(manejar(ex)) } finally { setOcupado(false) }
  }
  return (
    <Dialog open onOpenChange={(o) => { if (!o && !ocupado) cerrar() }}>
      <DialogContent>
        <DialogHeader><DialogTitle>{p ? "Editar pregunta" : "Nueva pregunta"}</DialogTitle>
          <DialogDescription>Sin precios ni descuentos: esos siempre los calcula el sistema. No escriba datos de clientes.</DialogDescription></DialogHeader>
        <form onSubmit={enviar} className="grid gap-4">
          <div className="grid gap-1.5"><Label htmlFor="pregunta">Pregunta del cliente</Label>
            <Input id="pregunta" required minLength={5} maxLength={200} value={f.pregunta} onChange={(e) => setF({ ...f, pregunta: e.target.value })} /></div>
          <div className="grid gap-1.5"><Label htmlFor="respuesta">Respuesta de la empresa</Label>
            <Textarea id="respuesta" required minLength={5} maxLength={600} rows={5} value={f.respuesta} onChange={(e) => setF({ ...f, respuesta: e.target.value })} /></div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div className="flex justify-end gap-2"><Button type="button" variant="ghost" onClick={cerrar} disabled={ocupado}>Cancelar</Button>
            <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : "Guardar"}</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default function Conocimiento() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const r = useRecurso(cargar)
  const [abierta, setAbierta] = useState<Pregunta | "nueva" | null>(null)
  const [ocupada, setOcupada] = useState<number | null>(null)
  const lista = ("datos" in r && r.datos) || null
  async function alternar(p: Pregunta) {
    setOcupada(p.id)
    try {
      await api("PUT", `/api/conocimiento/${p.id}`, { pregunta: p.pregunta, respuesta: p.respuesta, activo: !p.activo })
      avisos.exito(p.activo ? "La IA deja de usar esta pregunta." : "La IA vuelve a usar esta pregunta.")
      r.recargar()
    } catch (e) { manejar(e) } finally { setOcupada(null) }
  }
  if (r.estado === "sin_permiso") return <Pagina titulo="Preguntas de la IA" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Preguntas de la IA" migas={migas}
      descripcion={<>Lo que la IA sabe de la empresa al redactar borradores en la bandeja.{lista && ` ${lista.filter((p) => p.activo).length} activas.`}</>}
      acciones={<Button variant="acento" onClick={() => setAbierta("nueva")}>Nueva pregunta</Button>}>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista?.length === 0 && <EstadoVacio titulo="Aún no hay preguntas" texto="Agregue las que más hacen los clientes." />}
      {!!lista?.length && (
        <TablaDatos titulo="Preguntas de la IA" filas={lista} clave={(p) => p.id} columnas={[
          { titulo: "Pregunta y respuesta", anchoMovil: true, celda: (p) => <span><b className="text-navy">{p.pregunta}</b><span className="mt-0.5 block max-w-[70ch] text-[#425568]">{p.respuesta}</span></span> },
          { titulo: "Versión", celda: (p) => p.version, numerica: true },
          { titulo: "Estado", celda: (p) => <Insignia tono={p.activo ? "ok" : "neutro"}>{p.activo ? "Activa" : "Inactiva"}</Insignia> },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (p) => (
            <span className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => setAbierta(p)} aria-label={`Editar: ${p.pregunta}`}>Editar</Button>
              <Button size="sm" variant="outline" disabled={ocupada === p.id} onClick={() => alternar(p)} aria-label={`${p.activo ? "Desactivar" : "Activar"}: ${p.pregunta}`}>{p.activo ? "Desactivar" : "Activar"}</Button>
            </span>
          ) },
        ]} />
      )}
      {abierta && <Formulario p={abierta === "nueva" ? null : abierta} cerrar={() => setAbierta(null)} guardado={() => { setAbierta(null); r.recargar() }} />}
    </Pagina>
  )
}
