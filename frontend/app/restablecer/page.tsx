"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Suspense, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { Pagina } from "@/components/pagina"
import { mensajeDe } from "@/components/recurso"
import { Button, buttonVariants } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { popover: { title: "Nueva contraseña", description: "Esta página se abre desde el enlace del correo. El enlace sirve una sola vez y vence pronto." } },
  { element: "#contenido form", popover: { title: "Escríbala dos veces", description: "Mínimo 10 caracteres. Al guardar se cierran las sesiones que tenía abiertas." } },
]

function Formulario() {
  const token = useSearchParams().get("token") ?? ""
  const [clave, setClave] = useState("")
  const [repetir, setRepetir] = useState("")
  const [ver, setVer] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState("")
  const [usuario, setUsuario] = useState("")
  const corta = clave.length > 0 && clave.length < 10
  const distinta = repetir.length > 0 && repetir !== clave

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    if (clave.length < 10 || clave !== repetir) return
    setError("")
    setEnviando(true)
    try {
      const r = await api<{ usuario: string }>("POST", "/api/auth/restablecer", { token, contrasena: clave })
      setUsuario(r.usuario)
    } catch (ex) {
      setError(mensajeDe(ex))
    } finally {
      setEnviando(false)
    }
  }

  if (!token) {
    return (
      <div role="alert" className="grid gap-3 rounded-2xl border border-line bg-white p-6">
        <p className="font-bold text-[#b3261e]">Falta el enlace del correo</p>
        <p className="text-sm text-muted-foreground">Abra esta página desde el enlace que le enviamos, o pida uno nuevo.</p>
        <Link href="/olvide/" className={buttonVariants({ variant: "outline", className: "justify-self-start" })}>Pedir un enlace</Link>
      </div>
    )
  }
  if (usuario) {
    return (
      <div role="status" className="grid gap-3 rounded-2xl border border-line bg-white p-6">
        <p className="text-lg font-bold text-navy">✓ Contraseña lista</p>
        <p className="text-sm text-muted-foreground">Ya puede entrar como <b>{usuario}</b>. Por seguridad cerramos las sesiones que tenía abiertas.</p>
        <Link href="/login/" className={buttonVariants({ variant: "acento", className: "justify-self-start" })}>Ir al ingreso</Link>
      </div>
    )
  }
  return (
    <form onSubmit={enviar} noValidate className="grid gap-4 rounded-2xl border border-line bg-white p-5 sm:p-6">
      {error && (
        <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">
          {error} <Link href="/olvide/" className="font-semibold underline">Pedir un enlace nuevo</Link>
        </p>
      )}
      <div className="grid gap-1.5"><Label htmlFor="clave">Nueva contraseña</Label>
        <div className="flex gap-2">
          <Input id="clave" autoFocus type={ver ? "text" : "password"} autoComplete="new-password" maxLength={128} value={clave}
            aria-invalid={corta} aria-describedby="clave-ayuda" onChange={(e) => setClave(e.target.value)} />
          <Button type="button" variant="outline" onClick={() => setVer(!ver)} aria-pressed={ver}>{ver ? "Ocultar" : "Ver"}</Button>
        </div>
        <span id="clave-ayuda" className={corta ? "text-xs text-destructive" : "text-xs text-[#6d7d8d]"}>Mínimo 10 caracteres. Use una frase fácil de recordar.</span></div>
      <div className="grid gap-1.5"><Label htmlFor="repetir">Repita la contraseña</Label>
        <Input id="repetir" type={ver ? "text" : "password"} autoComplete="new-password" maxLength={128} value={repetir}
          aria-invalid={distinta} aria-describedby="repetir-ayuda" onChange={(e) => setRepetir(e.target.value)} />
        {distinta && <span id="repetir-ayuda" className="text-xs text-destructive">No coincide con la anterior.</span>}</div>
      <Button type="submit" variant="acento" disabled={enviando || clave.length < 10 || clave !== repetir}>{enviando ? "Guardando…" : "Guardar contraseña"}</Button>
    </form>
  )
}

export default function Restablecer() {
  return (
    <Pagina titulo="Nueva contraseña" migas={[{ texto: "Ingreso del equipo", href: "/login/" }, { texto: "Nueva contraseña" }]} ancho="estrecho"
      descripcion="El enlace sirve una sola vez y vence pronto." acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_restablecer" />}>
      <Suspense fallback={<p className="text-sm text-muted-foreground">Cargando…</p>}><Formulario /></Suspense>
    </Pagina>
  )
}
