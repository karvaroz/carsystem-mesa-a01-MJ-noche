"use client"

import type { DriveStep } from "driver.js"
import { useRef, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { DialogoFormulario } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { ANCHO, exigirTexto } from "@/components/texto-formulario"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"
import { nuevaClave, opciones, type Etapa, type Fila, type Persona } from "@/lib/equipo"

import { FilaElegida, quitarYEnfocar } from "../equipo/partes"
import { Entrada, Grupo } from "../productos/partes"

const PASOS: DriveStep[] = [
  { element: "#contenido ol:not(nav ol)", popover: { title: "El proceso de atención", description: "Las etapas en orden, de la necesidad al seguimiento, con sus responsables. «Editar» cambia el nombre y los responsables." } },
]

const TITULO = "Proceso"
const MAX_RESPONSABLES = 40 // el tope de la API
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: TITULO }]
const cargar = async () => {
  const [etapas, personas] = await Promise.all([api<Etapa[]>("GET", "/api/proceso"), api<Persona[]>("GET", "/api/empleados")])
  return { etapas, personas }
}

/** `etapa` es la que se veía al abrir, con su versión: si la lista se recarga, lo escrito no cambia. */
function Formulario({ etapa, personas, cerrar, recargar }: { etapa: Etapa; personas: Persona[]; cerrar: () => void; recargar: () => void }) {
  const [inicial] = useState(() => ({
    nombre: etapa.nombre, participa_cliente: !!etapa.participa_cliente,
    responsables: etapa.responsables.map((p): Fila & { inactivo?: boolean; via_grupo: boolean } => ({ clave: nuevaClave(), id: p.id, nombre: p.nombre, inactivo: !p.activo, via_grupo: !!p.via_grupo })),
  }))
  const [f, setF] = useState(inicial)
  const agregar = useRef<HTMLButtonElement>(null)
  const filas = f.responsables
  const activas = personas.filter((p) => p.activo)
  const libres = activas.filter((p) => !filas.some((x) => x.id === p.id)).length - filas.filter((x) => !x.id).length
  const cambiarFila = (clave: number, c: Partial<(typeof filas)[number]>) => setF({ ...f, responsables: filas.map((x) => (x.clave === clave ? { ...x, ...c } : x)) })
  return (
    <DialogoFormulario titulo={`Editar la etapa ${etapa.etapa}`} exito="Etapa actualizada." ancho={ANCHO} hayCambios={JSON.stringify(f) !== JSON.stringify(inicial)} cerrar={cerrar} recargar={recargar}
      guardar={async () => {
        exigirTexto("Nombre", f.nombre, 3)
        await api("PUT", `/api/proceso/${etapa.etapa}`, {
          nombre: f.nombre.trim(), participa_cliente: f.participa_cliente, responsables: filas.map(({ id, via_grupo }) => ({ id, via_grupo })), version: etapa.version,
        })
      }}>
      <Entrada id="etapa-nombre" etiqueta="Nombre" valor={f.nombre} cambiar={(nombre) => setF({ ...f, nombre })} required minLength={3} maxLength={120} />
      <div className="flex items-start gap-2"><Checkbox id="etapa-cliente" checked={f.participa_cliente} onCheckedChange={(v) => setF({ ...f, participa_cliente: v === true })} />
        <Label htmlFor="etapa-cliente" className="leading-snug font-normal">Participa el cliente</Label></div>
      <Grupo titulo="Responsables" className="gap-3">
        <p id="ayuda-grupo" className="text-xs text-[#5b6b7b]">Por grupo: la etapa es del grupo completo, no de una persona en particular.</p>
        {!filas.length && <p className="text-sm text-muted-foreground">Sin responsables</p>}
        {filas.length > 0 && (
          <ul className="grid grid-cols-1 gap-3">
            {filas.map((x, i) => (
              <FilaElegida key={x.clave} fila={x} que="Persona" n={i + 1} lista={opciones(activas, filas, x)} inactivo={x.inactivo} de="los responsables" elegir={(id) => cambiarFila(x.clave, { id })}
                quitar={() => quitarYEnfocar(() => setF({ ...f, responsables: filas.filter((y) => y.clave !== x.clave) }), agregar.current)}>
                <div className="flex min-h-8 items-center gap-2"><Checkbox id={`grupo-${x.clave}`} aria-describedby="ayuda-grupo" checked={x.via_grupo} onCheckedChange={(v) => cambiarFila(x.clave, { via_grupo: v === true })} />
                  <Label htmlFor={`grupo-${x.clave}`} className="font-normal">Por grupo</Label></div>
              </FilaElegida>
            ))}
          </ul>
        )}
        <Button ref={agregar} type="button" variant="outline" className="justify-self-start" disabled={libres <= 0 || filas.length >= MAX_RESPONSABLES}
          onClick={() => setF({ ...f, responsables: [...filas, { clave: nuevaClave(), id: "", via_grupo: false }] })}>Agregar responsable</Button>
      </Grupo>
    </DialogoFormulario>
  )
}

export default function Proceso() {
  const r = useRecurso(cargar)
  const [abierta, setAbierta] = useState<Etapa | null>(null)
  const datos = ("datos" in r && r.datos) || null

  if (r.estado === "sin_permiso") return <Pagina titulo={TITULO} migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo={TITULO} migas={migas} descripcion="Así se atiende a un cliente, de la necesidad al seguimiento. Las etapas no se agregan, quitan ni reordenan." acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_proceso" />}>
      <div className="grid grid-cols-1 gap-4">
        {r.estado === "cargando" && !datos && <CargandoTabla filas={9} />}
        {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
        {datos && (
          <ol className="grid grid-cols-1 gap-3">
            {datos.etapas.map((e) => (
              <li key={e.etapa} className="flex items-start gap-3 rounded-2xl border border-line bg-white p-4">
                <span className="grid size-8 flex-none place-items-center rounded-full bg-navy text-sm font-bold text-white">{e.etapa}</span>
                <div className="grid min-w-0 flex-1 gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="min-w-0 font-bold wrap-anywhere text-navy">{e.nombre}</h2>
                    {!!e.participa_cliente && <Insignia tono="info">Participa el cliente</Insignia>}
                  </div>
                  {e.responsables.length ? (
                    <ul aria-label="Responsables" className="flex flex-wrap gap-x-5 gap-y-1.5 text-sm">
                      {e.responsables.map((p) => (
                        <li key={p.id} className="flex min-w-0 flex-wrap items-center gap-1.5">
                          <span className="min-w-0 wrap-anywhere">{p.nombre}</span>
                          {!!p.via_grupo && <Insignia tono="neutro">Por grupo</Insignia>}
                          {!p.activo && <Insignia tono="alerta">Inactivo</Insignia>}
                        </li>
                      ))}
                    </ul>
                  ) : <p className="text-sm text-muted-foreground">Sin responsables</p>}
                  <Button size="sm" variant="outline" className="justify-self-start" aria-label={`Editar la etapa ${e.etapa}, ${e.nombre}`} onClick={() => setAbierta(e)}>Editar</Button>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>
      {abierta && <Formulario etapa={abierta} personas={datos?.personas ?? []} cerrar={() => setAbierta(null)} recargar={r.recargar} />}
    </Pagina>
  )
}
