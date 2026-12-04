"use client"

import type { DriveStep } from "driver.js"
import { useCallback, useRef, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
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
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, ApiError, type Cliente } from "@/lib/api"
import { cn } from "@/lib/utils"

const PASOS: DriveStep[] = [
  { popover: { title: "Clientes", description: "«Nuevo cliente» lo registra, con su autorización de datos." } },
  { element: "#contenido input[type=\"search\"]", popover: { title: "Busque primero", description: "Por nombre, código o ciudad, para no repetir un cliente." } },
  { element: "#contenido table", popover: { title: "La cartera", description: "Tipo, ciudad, forma de pago y correo. «Editar» corrige los datos." } },
]

const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Clientes" }]

/** Sin `c` crea un cliente; con `c` lo corrige. */
function Formulario({ c, cerrar, guardado, alCerrarFoco }: { c?: Cliente; cerrar: () => void; guardado: (id: string) => void; alCerrarFoco: () => void }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const [f, setF] = useState({ nombre: c?.nombre ?? "", segmento: c?.segmento ?? "Particular", ciudad: c?.ciudad ?? "", dias: String(c?.dias_credito ?? 0), correo: "" })
  const [ley, setLey] = useState(false)
  const [quitar, setQuitar] = useState(false)
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)

  async function guardar() {
    setOcupado(true)
    try {
      const correo = f.correo.trim() || null
      // Al editar, el correo solo viaja si cambia: la API conserva el registrado cuando el campo no llega.
      const cuerpo = { nombre: f.nombre, segmento: f.segmento, ciudad: f.ciudad || null, dias_credito: Number(f.dias),
        ...(quitar ? { correo: null } : correo ? { correo } : {}) }
      const { id } = c ? await api<{ id: string }>("PUT", `/api/clientes/${c.id}`, cuerpo)
        : await api<{ id: string }>("POST", "/api/clientes", { ...cuerpo, acepta_ley_1581: ley })
      avisos.exito(`${id}: cliente ${c ? "actualizado" : "creado"}.`)
      guardado(id)
    } catch (e) {
      const m = manejar(e)
      // Sin respuesta no se sabe si el servidor alcanzó a crearlo: reintentar a ciegas lo duplicaría.
      const incierto = !c && (e instanceof TypeError || (e instanceof ApiError && (e.status === 502 || e.status === 504)))
      setError(incierto ? "No hubo respuesta y el cliente pudo quedar creado. Cierre este formulario y búsquelo por su nombre antes de intentarlo otra vez." : m)
    } finally { setOcupado(false) }
  }
  function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    if (!c && !ley) { setError("Pregunte al cliente si autoriza el tratamiento de sus datos: sin eso no se puede registrar."); return }
    if (!c || f.segmento === c.segmento) { guardar(); return }
    confirmar({
      titulo: `¿Cambiar el tipo a ${f.segmento}?`,
      descripcion: "Las próximas cotizaciones usarán el descuento de ese tipo. Los indicadores por tipo de cliente también cuentan sus compras anteriores en el tipo nuevo.",
      accion: "Cambiar tipo", alConfirmar: guardar,
    })
  }
  return (
    <Dialog open onOpenChange={(o) => { if (!o && !ocupado) cerrar() }}>
      <DialogContent onCloseAutoFocus={(e) => { e.preventDefault(); alCerrarFoco() }}>
        <DialogHeader><DialogTitle>{c ? `Editar ${c.id}` : "Nuevo cliente"}</DialogTitle>
          <DialogDescription>{c ? "El cambio queda en la auditoría con su usuario y la hora." : "Búsquelo antes en la lista para no repetirlo. El código lo asigna el sistema."}</DialogDescription></DialogHeader>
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
          <div className="grid gap-1.5 sm:col-span-2"><Label htmlFor="correo">{c?.tiene_correo ? "Correo nuevo (opcional)" : "Correo (opcional)"}</Label>
            <Input id="correo" type="email" maxLength={120} autoComplete="off" disabled={quitar} aria-describedby="correo-ayuda" value={f.correo} onChange={(e) => setF({ ...f, correo: e.target.value })} />
            <span id="correo-ayuda" className="text-xs text-[#6d7d8d]">{c?.tiene_correo ? "Ya tiene uno, que no se muestra por privacidad. Déjelo vacío para conservarlo." : "Revíselo bien: ahí llegan sus cotizaciones."}</span></div>
          {!!c?.tiene_correo && <div className="flex items-start gap-2 sm:col-span-2"><Checkbox id="quitar" checked={quitar} onCheckedChange={(v) => { setQuitar(v === true); setF({ ...f, correo: "" }) }} />
            <Label htmlFor="quitar" className="leading-snug font-normal">Quitar el correo registrado. Ya no recibirá cotizaciones ni recordatorios por correo.</Label></div>}
          {!c && <div className="flex items-start gap-2 sm:col-span-2"><Checkbox id="ley" checked={ley} onCheckedChange={(v) => setLey(v === true)} />
            <Label htmlFor="ley" className="leading-snug font-normal">El cliente autorizó el tratamiento de sus datos para atender sus cotizaciones y pedidos (Ley 1581 de 2012).</Label></div>}
          {error && <p role="alert" className="text-sm text-destructive sm:col-span-2">{error}</p>}
          <div className="flex justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={cerrar} disabled={ocupado}>Cancelar</Button>
            <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : c ? "Guardar" : "Crear cliente"}</Button></div>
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
  const [editando, setEditando] = useState<Cliente | "nuevo" | null>(null)
  const abridor = useRef<HTMLButtonElement | null>(null) // al cerrar el formulario, el foco vuelve al botón que lo abrió
  function abrir(boton: HTMLButtonElement, que: Cliente | "nuevo") { abridor.current = boton; setEditando(que) }
  const lista = ("datos" in r && r.datos) || null
  // El asesor puede buscar clientes (para registrar pedidos), pero esta pantalla es para corregirlos.
  if (r.estado === "sin_permiso" || usuario?.rol === "asesor") return <Pagina titulo="Clientes" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Clientes" migas={migas} descripcion="Cree clientes o corrija su tipo, ciudad, forma de pago y correo. También se crean solos con su primera cotización."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_clientes" /><Button variant="acento" onClick={(e) => abrir(e.currentTarget, "nuevo")}>Nuevo cliente</Button></>}>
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
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (c) => <Button size="sm" variant="outline" onClick={(e) => abrir(e.currentTarget, c)} aria-label={`Editar a ${c.nombre}`}>Editar</Button> },
        ]} />
      )}
      {editando && <Formulario c={editando === "nuevo" ? undefined : editando} cerrar={() => setEditando(null)} alCerrarFoco={() => abridor.current?.focus()} guardado={(id) => {
        setEditando(null)
        // El nuevo se busca por su código: la lista se corta en 100 y podría no aparecer.
        if (editando === "nuevo") setTexto(id)
        if (editando === "nuevo" && buscado !== id) setBuscado(id)
        else r.recargar()
      }} />}
    </Pagina>
  )
}
