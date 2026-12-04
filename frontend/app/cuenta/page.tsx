"use client"

import type { DriveStep } from "driver.js"
import { useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { useAvisos } from "@/components/avisos"
import { Pagina } from "@/components/pagina"
import { useManejarError } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { element: "#contenido form", popover: { title: "Cambiar la contraseña", description: "Escriba la actual y dos veces la nueva, de mínimo 10 caracteres. Al guardar se cierran sus otras sesiones." } },
]

const VACIO = { actual: "", nueva: "", repetir: "" }

export default function Cuenta() {
  const { usuario } = useSesion()
  const avisos = useAvisos()
  const manejar = useManejarError()
  const [f, setF] = useState(VACIO)
  const [ver, setVer] = useState(false)
  const [error, setError] = useState("")
  const [enviando, setEnviando] = useState(false)
  const corta = f.nueva.length > 0 && f.nueva.length < 10
  const distinta = f.repetir.length > 0 && f.repetir !== f.nueva
  const tipo = ver ? "text" : "password"

  async function guardar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setEnviando(true)
    try {
      await api("POST", "/api/auth/contrasena", { actual: f.actual, nueva: f.nueva })
      setF(VACIO)
      avisos.exito("Contraseña actualizada. Cerramos sus otras sesiones.")
    } catch (ex) { setError(manejar(ex)) } finally { setEnviando(false) }
  }

  return (
    <Pagina titulo="Cambiar mi contraseña" descripcion={usuario ? <>Cuenta: <b>{usuario.usuario}</b></> : undefined} ancho="estrecho" acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_cuenta" />}>
      <form onSubmit={guardar} className="grid gap-4 rounded-2xl border border-line bg-white p-5 sm:p-6">
        {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
        <div className="grid gap-1.5"><Label htmlFor="actual">Contraseña actual</Label>
          <Input id="actual" type={tipo} required maxLength={128} autoComplete="current-password" value={f.actual} onChange={(e) => setF({ ...f, actual: e.target.value })} /></div>
        <div className="grid gap-1.5"><Label htmlFor="nueva">Contraseña nueva</Label>
          <Input id="nueva" type={tipo} required maxLength={128} autoComplete="new-password" value={f.nueva} aria-invalid={corta} aria-describedby="nueva-ayuda" onChange={(e) => setF({ ...f, nueva: e.target.value })} />
          <span id="nueva-ayuda" className={corta ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>Mínimo 10 caracteres. Use una frase fácil de recordar.</span></div>
        <div className="grid gap-1.5"><Label htmlFor="repetir">Repita la contraseña nueva</Label>
          <Input id="repetir" type={tipo} required maxLength={128} autoComplete="new-password" value={f.repetir} aria-invalid={distinta} aria-describedby="repetir-ayuda" onChange={(e) => setF({ ...f, repetir: e.target.value })} />
          {distinta && <span id="repetir-ayuda" className="text-xs text-destructive">No coincide con la anterior.</span>}</div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="acento" disabled={enviando || !f.actual || f.nueva.length < 10 || f.nueva !== f.repetir}>{enviando ? "Guardando…" : "Guardar contraseña"}</Button>
          <Button type="button" variant="outline" onClick={() => setVer(!ver)} aria-pressed={ver}>{ver ? "Ocultar" : "Ver"}</Button>
        </div>
      </form>
    </Pagina>
  )
}
