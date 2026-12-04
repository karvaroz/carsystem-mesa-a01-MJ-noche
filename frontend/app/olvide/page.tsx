"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { Pagina } from "@/components/pagina"
import { mensajeDe } from "@/components/recurso"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { element: "#contenido form", popover: { title: "Recuperar la contraseña", description: "Escriba su usuario o su correo. El enlace llega al correo registrado en la cuenta; revise también el spam." } },
]

export default function Olvide() {
  const [valor, setValor] = useState("")
  const [enviando, setEnviando] = useState(false)
  const [listo, setListo] = useState("")
  const [error, setError] = useState("")

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setEnviando(true)
    try {
      const r = await api<{ mensaje: string }>("POST", "/api/auth/olvide", { usuario_o_correo: valor })
      setListo(r.mensaje)
    } catch (ex) {
      setError(mensajeDe(ex))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <Pagina titulo="Recuperar contraseña" migas={[{ texto: "Ingreso del equipo", href: "/login/" }, { texto: "Recuperar contraseña" }]} ancho="estrecho"
      descripcion="Le enviamos un enlace al correo registrado en su cuenta." acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_olvide" />}>
      {listo ? (
        <div role="status" className="grid gap-3 rounded-2xl border border-line bg-white p-6">
          <p className="font-bold text-navy">Revise su correo</p>
          <p className="text-sm text-muted-foreground">{listo} Si no le llega, revise la carpeta de spam o pida a gerencia que restablezca su contraseña.</p>
          <Link href="/login/" className="text-sm font-semibold text-navy underline">Volver al ingreso</Link>
        </div>
      ) : (
        <form onSubmit={enviar} className="grid gap-4 rounded-2xl border border-line bg-white p-5 sm:p-6">
          {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
          <div className="grid gap-1.5"><Label htmlFor="valor">Usuario o correo</Label>
            <Input id="valor" autoFocus required maxLength={120} autoComplete="username" value={valor} onChange={(e) => setValor(e.target.value)} /></div>
          <Button type="submit" variant="acento" disabled={enviando || !valor.trim()}>{enviando ? "Enviando…" : "Enviar enlace"}</Button>
          <Link href="/login/" className="text-sm text-[#6d7d8d] underline">Volver al ingreso</Link>
        </form>
      )}
    </Pagina>
  )
}
