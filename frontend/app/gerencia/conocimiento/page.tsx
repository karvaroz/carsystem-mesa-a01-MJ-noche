"use client"

import type { DriveStep } from "driver.js"
import { useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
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

const PASOS: DriveStep[] = [
  { popover: { title: "Preguntas de la IA", description: "«Nueva pregunta» enseña a la IA una respuesta de la empresa. No escriba precios ni datos de clientes." } },
  { element: "#contenido table", popover: { title: "Lo que la IA sabe", description: "Edite o desactive cada respuesta." } },
  { element: "#contenido [aria-labelledby=\"t-instrucciones\"]", popover: { title: "Instrucciones", description: "Las instrucciones en uso, solo para consulta." } },
]

type Pregunta = { id: number; pregunta: string; respuesta: string; version: number; activo: number }
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Preguntas de la IA" }]
const cargar = () => api<Pregunta[]>("GET", "/api/conocimiento")
const cargarInstrucciones = () => api<{ archivo: string; texto: string }>("GET", "/api/instrucciones-ia")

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

/** Solo lectura, con su propia carga: si falla, las preguntas siguen a la vista, y al revés. */
function Instrucciones() {
  const r = useRecurso(cargarInstrucciones)
  const datos = ("datos" in r && r.datos) || null
  return (
    <section aria-labelledby="t-instrucciones" className="mt-8 min-w-0">
      <h2 id="t-instrucciones" className="text-lg font-bold text-navy">Instrucciones de la IA</h2>
      <p className="mt-1 mb-3 max-w-[70ch] text-sm text-muted-foreground">Son las de las respuestas sugeridas en la bandeja. Se cambian en el código, con revisión. Las del agente de WhatsApp están en Make.</p>
      {r.estado === "cargando" && !datos && <CargandoTabla filas={2} />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {datos && (
        <>
          <p className="text-sm wrap-anywhere">Archivo en uso: <b className="text-navy">{datos.archivo}</b></p>
          <details className="mt-1">
            <summary className="w-fit cursor-pointer rounded-lg py-2 text-sm font-semibold text-navy outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy">Ver las instrucciones</summary>
            <p className="mt-2 rounded-2xl border border-line bg-white p-4 text-sm wrap-anywhere whitespace-pre-wrap">{datos.texto}</p>
          </details>
        </>
      )}
    </section>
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
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_conocimiento" /><Button variant="acento" onClick={() => setAbierta("nueva")}>Nueva pregunta</Button></>}>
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
      <Instrucciones />
      {abierta && <Formulario p={abierta === "nueva" ? null : abierta} cerrar={() => setAbierta(null)} guardado={() => { setAbierta(null); r.recargar() }} />}
    </Pagina>
  )
}
