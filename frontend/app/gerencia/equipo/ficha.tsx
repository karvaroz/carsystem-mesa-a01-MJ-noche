"use client"

import Link from "next/link"
import { useCallback, useRef, useState } from "react"

import { DialogoFormulario } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError } from "@/components/estados"
import { useRecurso } from "@/components/recurso"
import { ANCHO, AreaTexto, exigirTexto } from "@/components/texto-formulario"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api } from "@/lib/api"
import {
  aCuerpo, aDatos, AREAS, conEstado, jefesPosibles, mover, NIVELES, NUEVA, nuevaClave, opciones, type Datos, type Detalle, type Herramienta, type Persona,
} from "@/lib/equipo"

import { Entrada, Grupo } from "../productos/partes"
import { FilaElegida, quitarYEnfocar } from "./partes"

const MAX_RESPONSABILIDADES = 20 // los topes de la API
const MAX_HERRAMIENTAS = 40

type Cambiar = (c: Partial<Datos>) => void
/** Lo escrito, lo que se leyó y su versión van juntos: se guarda siempre con la versión con la que se abrió. */
type Carga = { f: Datos; inicial: Datos; version: string | null; herramientas: Herramienta[] }

function DatosPersona({ f, cambiar, inicial, persona, personas }: { f: Datos; cambiar: Cambiar; inicial: Datos; persona: Persona | null; personas: Persona[] }) {
  const posibles = jefesPosibles(personas, persona?.id ?? null)
  // El jefe guardado se ofrece siempre, aunque ya no trabaje en la empresa.
  const otros = personas.filter((p) => (p.id === inicial.reporta_a || p.id === f.reporta_a) && !posibles.includes(p))
  return (
    <Grupo titulo="Datos" className="sm:grid-cols-2">
      <Entrada id="persona-nombre" etiqueta="Nombre" valor={f.nombre} cambiar={(nombre) => cambiar({ nombre })} required autoFocus minLength={3} maxLength={80} />
      <Entrada id="persona-cargo" etiqueta="Cargo" valor={f.cargo} cambiar={(cargo) => cambiar({ cargo })} required minLength={2} maxLength={80} />
      <div className="grid min-w-0 content-start gap-1.5"><Label htmlFor="persona-area">Área</Label>
        <NativeSelect id="persona-area" className="w-full" required value={f.area} onChange={(e) => cambiar({ area: e.target.value })}>
          {!f.area && <NativeSelectOption value="">Elija el área</NativeSelectOption>}
          {AREAS.map((a) => <NativeSelectOption key={a} value={a}>{a}</NativeSelectOption>)}
        </NativeSelect></div>
      <div className="grid min-w-0 content-start gap-1.5"><Label htmlFor="persona-jefe">Jefe</Label>
        <NativeSelect id="persona-jefe" className="w-full" value={f.reporta_a} onChange={(e) => cambiar({ reporta_a: e.target.value })}>
          <NativeSelectOption value="">Sin jefe</NativeSelectOption>
          {[...otros, ...posibles].map((p) => <NativeSelectOption key={p.id} value={p.id}>{conEstado(p)}</NativeSelectOption>)}
        </NativeSelect></div>
      <Entrada id="persona-desde" etiqueta="Año de ingreso (opcional)" valor={f.desde} cambiar={(desde) => cambiar({ desde })}
        type="number" min={1950} max={new Date().getFullYear()} step={1} placeholder="AAAA" />
      <Entrada id="persona-horas" etiqueta="Horas por semana (opcional)" valor={f.horas_semana} cambiar={(horas_semana) => cambiar({ horas_semana })} type="number" min={1} max={60} step={1} />
      <div className="flex items-start gap-2 sm:col-span-2"><Checkbox id="persona-externo" checked={f.externo} onCheckedChange={(v) => cambiar({ externo: v === true })} />
        <Label htmlFor="persona-externo" className="leading-snug font-normal">Es una persona externa a la empresa</Label></div>
      {persona && (
        <div className="grid gap-2 sm:col-span-2">
          <div className="flex items-start gap-2"><Checkbox id="persona-activo" checked={f.activo} onCheckedChange={(v) => cambiar({ activo: v === true })} />
            <Label htmlFor="persona-activo" className="leading-snug font-normal">Trabaja actualmente en la empresa</Label></div>
          <div role="status">
            {!f.activo && (
              <p className="rounded-lg bg-[#fff5d9] px-3 py-2 text-sm text-[#8a5d00]">No se ofrecerá como jefe ni como responsable, pero seguirá apareciendo donde ya está. Su cuenta de acceso se desactiva aparte, en <Link href="/gerencia/usuarios/" className="font-semibold underline">Usuarios</Link>.</p>
            )}
          </div>
        </div>
      )}
    </Grupo>
  )
}

function Responsabilidades({ f, cambiar }: { f: Datos; cambiar: Cambiar }) {
  const agregar = useRef<HTMLButtonElement>(null)
  const [nueva, setNueva] = useState<number | null>(null)
  const [movida, setMovida] = useState("")
  const filas = f.responsabilidades
  function llevar(i: number, hacia: number) {
    if (hacia < 0 || hacia >= filas.length) return
    cambiar({ responsabilidades: mover(filas, i, hacia) })
    setMovida(`Quedó de número ${hacia + 1} entre ${filas.length}.`)
  }
  return (
    <Grupo titulo="Responsabilidades" className="gap-3">
      {!filas.length && <p className="text-sm text-muted-foreground">Sin responsabilidades anotadas.</p>}
      {filas.length > 0 && (
        <ol className="grid grid-cols-1 gap-3">
          {filas.map((r, i) => {
            const nombre = r.texto.trim() || `responsabilidad ${i + 1}`
            return (
              <li key={r.clave} className="grid min-w-0 gap-2 rounded-xl border border-line p-3">
                <AreaTexto id={`responsabilidad-${r.clave}`} etiqueta={`Responsabilidad ${i + 1}`} valor={r.texto} required minLength={3} maxLength={200} autoFocus={r.clave === nueva}
                  cambiar={(texto) => cambiar({ responsabilidades: filas.map((x) => (x.clave === r.clave ? { ...x, texto } : x)) })} />
                {/* aria-disabled y no disabled: al llegar al extremo, el botón pulsado conserva el foco. */}
                <div className="flex flex-wrap gap-2">
                  <Button type="button" size="sm" variant="outline" className="aria-disabled:opacity-50" aria-disabled={i === 0} aria-label={`Subir ${nombre}`} onClick={() => llevar(i, i - 1)}>Subir</Button>
                  <Button type="button" size="sm" variant="outline" className="aria-disabled:opacity-50" aria-disabled={i === filas.length - 1} aria-label={`Bajar ${nombre}`} onClick={() => llevar(i, i + 1)}>Bajar</Button>
                  <Button type="button" size="sm" variant="ghost" aria-label={`Quitar ${nombre}`}
                    onClick={() => quitarYEnfocar(() => cambiar({ responsabilidades: filas.filter((x) => x.clave !== r.clave) }), agregar.current)}>Quitar</Button>
                </div>
              </li>
            )
          })}
        </ol>
      )}
      <span role="status" className="sr-only">{movida}</span>
      <Button ref={agregar} type="button" variant="outline" className="justify-self-start" disabled={filas.length >= MAX_RESPONSABILIDADES} onClick={() => {
        const clave = nuevaClave()
        setNueva(clave)
        cambiar({ responsabilidades: [...filas, { clave, texto: "" }] })
      }}>Agregar responsabilidad</Button>
    </Grupo>
  )
}

function HerramientasQueUsa({ f, cambiar, todas }: { f: Datos; cambiar: Cambiar; todas: Herramienta[] }) {
  const agregar = useRef<HTMLButtonElement>(null)
  const filas = f.herramientas
  const cambiarFila = (clave: number, c: Partial<(typeof filas)[number]>) => cambiar({ herramientas: filas.map((x) => (x.clave === clave ? { ...x, ...c } : x)) })
  return (
    <Grupo titulo="Herramientas que usa" className="gap-3">
      {!filas.length && <p className="text-sm text-muted-foreground">Sin herramientas anotadas.</p>}
      {filas.length > 0 && (
        <ul className="grid grid-cols-1 gap-3">
          {filas.map((h, i) => (
            <FilaElegida key={h.clave} fila={h} que="Herramienta" n={i + 1} lista={opciones(todas, filas, h)} de="las herramientas que usa" elegir={(id) => cambiarFila(h.clave, { id })}
              quitar={() => quitarYEnfocar(() => cambiar({ herramientas: filas.filter((x) => x.clave !== h.clave) }), agregar.current)}>
              <div className="grid min-w-0 gap-1.5"><Label htmlFor={`detalle-${h.clave}`}>Detalle (opcional)</Label>
                <Input id={`detalle-${h.clave}`} maxLength={120} autoComplete="off" value={h.detalle} onChange={(e) => cambiarFila(h.clave, { detalle: e.target.value })} /></div>
            </FilaElegida>
          ))}
        </ul>
      )}
      <Button ref={agregar} type="button" variant="outline" className="justify-self-start" disabled={filas.length >= Math.min(MAX_HERRAMIENTAS, todas.length)}
        onClick={() => cambiar({ herramientas: [...filas, { clave: nuevaClave(), id: "", detalle: "" }] })}>Agregar herramienta</Button>
    </Grupo>
  )
}

function Accesos({ f, cambiar, todas }: { f: Datos; cambiar: Cambiar; todas: Herramienta[] }) {
  const agregar = useRef<HTMLButtonElement>(null)
  const filas = f.accesos
  const cambiarFila = (clave: number, c: Partial<(typeof filas)[number]>) => cambiar({ accesos: filas.map((x) => (x.clave === clave ? { ...x, ...c } : x)) })
  return (
    <Grupo titulo="Accesos" className="gap-3">
      {!filas.length && <p className="text-sm text-muted-foreground">Sin accesos anotados.</p>}
      {filas.length > 0 && (
        <ul className="grid grid-cols-1 gap-3">
          {filas.map((a, i) => (
            <FilaElegida key={a.clave} fila={a} que="Herramienta" n={i + 1} lista={opciones(todas, filas, a)} de="los accesos" elegir={(id) => cambiarFila(a.clave, { id })}
              quitar={() => quitarYEnfocar(() => cambiar({ accesos: filas.filter((x) => x.clave !== a.clave) }), agregar.current)}>
              <div className="grid min-w-0 gap-1.5"><Label htmlFor={`nivel-${a.clave}`}>Nivel</Label>
                <NativeSelect id={`nivel-${a.clave}`} className="w-full" required value={a.nivel} onChange={(e) => cambiarFila(a.clave, { nivel: e.target.value })}>
                  {!a.nivel && <NativeSelectOption value="">Elija el nivel</NativeSelectOption>}
                  {NIVELES.map((n) => <NativeSelectOption key={n} value={n}>{n}</NativeSelectOption>)}
                </NativeSelect></div>
            </FilaElegida>
          ))}
        </ul>
      )}
      <Button ref={agregar} type="button" variant="outline" className="justify-self-start" disabled={filas.length >= Math.min(MAX_HERRAMIENTAS, todas.length)}
        onClick={() => cambiar({ accesos: [...filas, { clave: nuevaClave(), id: "", nivel: "" }] })}>Agregar acceso</Button>
    </Grupo>
  )
}

/** Con `persona` la muestra y la edita; con null agrega una. Todo se guarda junto: o queda completo o no cambia nada. */
export function Ficha({ persona, personas, cerrar, recargar }: { persona: Persona | null; personas: Persona[]; cerrar: () => void; recargar: () => void }) {
  const id = persona?.id ?? null
  const [carga, setCarga] = useState<Carga | null>(null)
  const r = useRecurso(useCallback(async () => {
    const [detalle, herramientas] = await Promise.all([id ? api<Detalle>("GET", `/api/empleados/${id}`) : null, api<Herramienta[]>("GET", "/api/herramientas")])
    const inicial = detalle ? aDatos(detalle) : NUEVA
    setCarga((x) => x ?? { f: inicial, inicial, version: detalle?.version ?? null, herramientas }) // nunca encima de lo escrito
    return true
  }, [id]))
  const cambiar: Cambiar = (c) => setCarga((x) => x && { ...x, f: { ...x.f, ...c } })

  async function guardar() {
    if (!carga) return
    const cuerpo = aCuerpo(carga.f)
    exigirTexto("Nombre", cuerpo.nombre, 3)
    exigirTexto("Cargo", cuerpo.cargo, 2)
    cuerpo.responsabilidades.forEach((t, i) => exigirTexto(`Responsabilidad ${i + 1}`, t, 3))
    if (id) await api("PUT", `/api/empleados/${id}`, { ...cuerpo, activo: carga.f.activo, version: carga.version })
    else await api("POST", "/api/empleados", cuerpo)
  }

  return (
    <DialogoFormulario titulo={persona?.nombre ?? "Agregar persona"} exito={persona ? "Persona actualizada." : "Persona agregada."} ancho={ANCHO}
      hayCambios={!!carga && JSON.stringify(carga.f) !== JSON.stringify(carga.inicial)} guardar={guardar} cerrar={cerrar} recargar={recargar}>
      {!carga && r.estado === "cargando" && <CargandoTabla />}
      {!carga && (r.estado === "error" || r.estado === "sin_permiso") && <>
        <EstadoError mensaje={r.estado === "error" ? r.mensaje : "No tiene permiso para esta acción."} />
        {/* El botón de EstadoError no tiene type y enviaría el formulario. */}
        <Button type="button" variant="outline" className="justify-self-center" onClick={r.recargar}>Reintentar</Button>
      </>}
      {carga && <>
        <DatosPersona f={carga.f} cambiar={cambiar} inicial={carga.inicial} persona={persona} personas={personas} />
        <Responsabilidades f={carga.f} cambiar={cambiar} />
        <HerramientasQueUsa f={carga.f} cambiar={cambiar} todas={carga.herramientas} />
        <Accesos f={carga.f} cambiar={cambiar} todas={carga.herramientas} />
      </>}
    </DialogoFormulario>
  )
}
