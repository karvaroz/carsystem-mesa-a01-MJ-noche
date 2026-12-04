"use client"

import type { DriveStep } from "driver.js"
import { useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { useAvisos } from "@/components/avisos"
import { CargandoTabla, EstadoError, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, dia, pesos } from "@/lib/api"

const PASOS: DriveStep[] = [
  { popover: { title: "Campañas", description: "«Nueva campaña» la registra con sus fechas e inversión." } },
  { element: "#contenido table", popover: { title: "Cada campaña tiene su enlace", description: "«Copiar enlace» para publicarla: quien cotice desde él queda atribuido a la campaña." } },
]

type Campana = { id: string; nombre: string; canal: string; tipo: string; fecha_inicio: string; fecha_fin: string; objetivo: string | null; inversion_cop: number; editable: number }
const TIPOS = ["Pauta", "Orgánico", "Difusión", "Perfil local"]
const NUEVA = { id: "", nombre: "", canal: "", tipo: "Pauta", fecha_inicio: "", fecha_fin: "", objetivo: "", inversion_cop: 0, editable: 1 }
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Campañas" }]
const cargar = () => api<Campana[]>("GET", "/api/campanas")
/** CMP-06 → https://…/?c=WA-CMP06, el formato de la guía. */
const enlace = (id: string) => `${window.location.origin}/?c=WA-${id.replace("-", "")}`

function Formulario({ c, cerrar, guardado }: { c: Campana; cerrar: () => void; guardado: () => void }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const [f, setF] = useState({ ...c, objetivo: c.objetivo ?? "", inversion_cop: String(c.inversion_cop) })
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value })
  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    if (f.fecha_fin < f.fecha_inicio) { setError("La fecha final es anterior a la inicial."); return }
    setError("")
    setOcupado(true)
    const { nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo } = f
    const cuerpo = { nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo: objetivo || null, inversion_cop: Number(f.inversion_cop) }
    try {
      const r = c.id ? await api<{ id: string }>("PUT", `/api/campanas/${c.id}`, cuerpo) : await api<{ id: string }>("POST", "/api/campanas", cuerpo)
      avisos.exito(c.id ? `${r.id} actualizada.` : `Campaña ${r.id} creada. Copie su enlace para publicarla.`)
      guardado()
    } catch (ex) { setError(manejar(ex)) } finally { setOcupado(false) }
  }
  return (
    <Dialog open onOpenChange={(o) => { if (!o && !ocupado) cerrar() }}>
      <DialogContent>
        <DialogHeader><DialogTitle>{c.id ? `Editar ${c.id}` : "Nueva campaña"}</DialogTitle>
          <DialogDescription>Con la inversión real, el tablero calcula el costo por venta y el ROAS.</DialogDescription></DialogHeader>
        <form onSubmit={enviar} className="grid gap-4 sm:grid-cols-2">
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="nombre">Nombre</Label><Input id="nombre" required minLength={3} maxLength={80} value={f.nombre} onChange={set("nombre")} /></div>
          <div className="grid gap-1.5"><Label htmlFor="canal">Canal</Label><Input id="canal" required minLength={2} maxLength={40} placeholder="Instagram" value={f.canal} onChange={set("canal")} /></div>
          <div className="grid gap-1.5"><Label htmlFor="tipo">Tipo</Label>
            <NativeSelect id="tipo" className="w-full" value={f.tipo} onChange={set("tipo")}>{TIPOS.map((t) => <NativeSelectOption key={t} value={t}>{t}</NativeSelectOption>)}</NativeSelect></div>
          <div className="grid gap-1.5"><Label htmlFor="inicio">Empieza</Label><Input id="inicio" type="date" required value={f.fecha_inicio} onChange={set("fecha_inicio")} /></div>
          <div className="grid gap-1.5"><Label htmlFor="fin">Termina</Label><Input id="fin" type="date" required value={f.fecha_fin} onChange={set("fecha_fin")} /></div>
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="inversion">Inversión en pesos (0 si no tiene pauta)</Label>
            <Input id="inversion" type="number" required min={0} max={1000000000} step={1} value={f.inversion_cop} onChange={set("inversion_cop")} /></div>
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="objetivo">Objetivo (opcional)</Label><Input id="objetivo" maxLength={200} value={f.objetivo} onChange={set("objetivo")} /></div>
          {error && <p role="alert" className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={cerrar} disabled={ocupado}>Cancelar</Button>
            <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : c.id ? "Guardar" : "Crear campaña"}</Button></div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default function Campanas() {
  const avisos = useAvisos()
  const r = useRecurso(cargar)
  const [abierta, setAbierta] = useState<Campana | null>(null)
  const lista = ("datos" in r && r.datos) || null
  async function copiar(id: string) {
    try { await navigator.clipboard.writeText(enlace(id)); avisos.exito(`Enlace de ${id} copiado.`) } catch { avisos.info(enlace(id)) }
  }
  if (r.estado === "sin_permiso") return <Pagina titulo="Campañas" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Campañas" migas={migas} descripcion="Cada campaña tiene un enlace: quien cotiza desde él queda atribuido. Los resultados están en Gerencia › Resultados."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_campanas" /><Button variant="acento" onClick={() => setAbierta(NUEVA)}>Nueva campaña</Button></>}>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista && (
        <TablaDatos titulo="Campañas" filas={lista} clave={(c) => c.id} columnas={[
          { titulo: "Campaña", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className="block text-[11px] text-[#6d7d8d]">{c.id} · {c.canal}</span></span> },
          { titulo: "Tipo", celda: (c) => c.tipo },
          { titulo: "Fechas", celda: (c) => `${dia(c.fecha_inicio)} a ${dia(c.fecha_fin)}` },
          { titulo: "Inversión", celda: (c) => pesos(c.inversion_cop), numerica: true },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (c) => (
            <span className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" onClick={() => copiar(c.id)} aria-label={`Copiar el enlace de ${c.id}`}>Copiar enlace</Button>
              {c.editable ? <Button size="sm" variant="outline" onClick={() => setAbierta(c)} aria-label={`Editar ${c.id}`}>Editar</Button> : <Insignia tono="neutro">Línea base</Insignia>}
            </span>
          ) },
        ]} />
      )}
      <p className="mt-3 text-xs text-muted-foreground">«Línea base»: campañas del expediente de julio a septiembre. No se editan porque el tablero se compara con ellas. El nombre, la inversión y las ventas de todas las campañas se ven en Gerencia › Indicadores.</p>
      {abierta && <Formulario c={abierta} cerrar={() => setAbierta(null)} guardado={() => { setAbierta(null); r.recargar() }} />}
    </Pagina>
  )
}
