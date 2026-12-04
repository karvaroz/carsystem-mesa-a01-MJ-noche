"use client"

import { useState } from "react"

import { DialogoFormulario, type Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { TablaDatos } from "@/components/tabla-datos"
import { ANCHO, AreaTexto, exigirTexto } from "@/components/texto-formulario"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api } from "@/lib/api"
import { conEstado, TIPOS_HERRAMIENTA, type Herramienta, type Logico } from "@/lib/equipo"

import { Entrada } from "../productos/partes"

const personal = (v: Logico | null) => (v === null ? "Sin dato" : v ? "Sí" : "No")

/** Con `herramienta` la edita, menos el nombre; con null agrega una. */
function Formulario({ herramienta: h, cerrar, recargar }: { herramienta: Herramienta | null; cerrar: () => void; recargar: () => void }) {
  const [inicial] = useState({ nombre: h?.nombre ?? "", tipo: h?.tipo ?? "", personal: personal(h?.es_personal ?? null), riesgo: h?.riesgo ?? "" })
  const [f, setF] = useState(inicial)
  return (
    <DialogoFormulario titulo={h ? `Editar ${h.nombre}` : "Agregar herramienta"} exito={h ? "Herramienta actualizada." : "Herramienta agregada."} ancho={ANCHO}
      hayCambios={JSON.stringify(f) !== JSON.stringify(inicial)} cerrar={cerrar} recargar={recargar}
      guardar={async () => {
        const cuerpo = { tipo: f.tipo, es_personal: f.personal === "Sin dato" ? null : f.personal === "Sí", riesgo: f.riesgo.trim() || null }
        if (h) return api("PUT", `/api/herramientas/${h.id}`, cuerpo)
        exigirTexto("Nombre", f.nombre, 2)
        return api("POST", "/api/herramientas", { nombre: f.nombre.trim(), ...cuerpo })
      }}>
      <Entrada id="herramienta-nombre" etiqueta="Nombre" valor={f.nombre} cambiar={h ? undefined : (nombre) => setF({ ...f, nombre })} required minLength={2} maxLength={80}
        ayuda="El nombre no se cambia después de crearla." />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="grid min-w-0 gap-1.5"><Label htmlFor="herramienta-tipo">Tipo</Label>
          <NativeSelect id="herramienta-tipo" className="w-full" required value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value })}>
            {!f.tipo && <NativeSelectOption value="">Elija el tipo</NativeSelectOption>}
            {TIPOS_HERRAMIENTA.map((t) => <NativeSelectOption key={t} value={t}>{t}</NativeSelectOption>)}
          </NativeSelect></div>
        <div className="grid min-w-0 gap-1.5"><Label htmlFor="herramienta-personal">¿Es personal de alguien?</Label>
          <NativeSelect id="herramienta-personal" className="w-full" value={f.personal} onChange={(e) => setF({ ...f, personal: e.target.value })}>
            {["Sí", "No", "Sin dato"].map((t) => <NativeSelectOption key={t} value={t}>{t}</NativeSelectOption>)}
          </NativeSelect></div>
      </div>
      <AreaTexto id="herramienta-riesgo" etiqueta="Riesgo (opcional)" valor={f.riesgo} cambiar={(riesgo) => setF({ ...f, riesgo })} maxLength={300} />
    </DialogoFormulario>
  )
}

export function PestanaHerramientas({ r }: { r: Recurso<Herramienta[]> }) {
  const [abierta, setAbierta] = useState<Herramienta | "nueva" | null>(null)
  const lista = ("datos" in r && r.datos) || null
  return (
    <div className="grid grid-cols-1 gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[70ch] text-sm text-muted-foreground">Las herramientas no se borran. Quién las usa y quién tiene acceso se cambia en la ficha de cada persona.</p>
        <Button variant="acento" onClick={() => setAbierta("nueva")}>Agregar herramienta</Button>
      </div>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista?.length === 0 && <EstadoVacio titulo="Aún no hay herramientas" />}
      {!!lista?.length && (
        <TablaDatos titulo="Herramientas" filas={lista} clave={(h) => h.id} columnas={[
          { titulo: "Herramienta", celda: (h) => <span className="wrap-anywhere"><b className="text-navy">{h.nombre}</b><span className="block text-[11px] text-[#6d7d8d]">{h.tipo}</span></span> },
          { titulo: "Personal", celda: (h) => personal(h.es_personal) },
          { titulo: "Riesgo", anchoMovil: true, celda: (h) => <span className="wrap-anywhere">{h.riesgo ?? "Sin riesgo anotado"}</span> },
          { titulo: "Quién la usa", anchoMovil: true, celda: (h) => <span className="wrap-anywhere">{h.usan.map(conEstado).join(", ") || "Nadie"}</span> },
          { titulo: "Quién tiene acceso", anchoMovil: true, celda: (h) => h.acceso.length ? (
            <ul className="grid gap-0.5 wrap-anywhere">{h.acceso.map((p) => <li key={p.id}>{conEstado(p)}: {p.nivel}</li>)}</ul>
          ) : "Nadie" },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (h) => (
            <Button size="sm" variant="outline" aria-label={`Editar ${h.nombre}`} onClick={() => setAbierta(h)}>Editar</Button>
          ) },
        ]} />
      )}
      {abierta && <Formulario herramienta={abierta === "nueva" ? null : abierta} cerrar={() => setAbierta(null)} recargar={r.recargar} />}
    </div>
  )
}
