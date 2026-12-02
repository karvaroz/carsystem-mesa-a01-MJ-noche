"use client"

import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useState } from "react"

import { Pagina } from "@/components/pagina"
import { mensajeDe } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, type Rol, type Usuario } from "@/lib/api"

/** Solo rutas internas: evita redirecciones abiertas a otros sitios. */
function destino(rol: Rol): string {
  const s = new URLSearchParams(window.location.search).get("siguiente") ?? ""
  return s.startsWith("/") && !s.startsWith("//") && !s.startsWith("/login") ? s : rol === "gerencia" ? "/gerencia/" : "/bandeja/"
}

export default function Login() {
  const router = useRouter()
  const { usuario, cargando, refrescar } = useSesion()
  const [nombre, setNombre] = useState("")
  const [contrasena, setContrasena] = useState("")
  const [ver, setVer] = useState(false)
  const [error, setError] = useState("")
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    if (!cargando && usuario) router.replace(destino(usuario.rol))
  }, [cargando, usuario, router])

  async function entrar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setEnviando(true)
    try {
      const u = await api<Usuario>("POST", "/api/auth/login", { usuario: nombre, contrasena })
      refrescar()
      router.push(destino(u.rol))
    } catch (ex) {
      setContrasena("")
      setError(mensajeDe(ex))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <Pagina titulo="Ingreso del equipo" descripcion="Para asesores y gerencia. Los clientes no necesitan cuenta." ancho="estrecho">
      <form onSubmit={entrar} className="grid gap-4 rounded-2xl border border-line bg-white p-5 sm:p-6">
        {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
        <div className="grid gap-1.5"><Label htmlFor="usuario">Usuario</Label>
          <Input id="usuario" autoFocus required maxLength={30} autoComplete="username" value={nombre} onChange={(e) => setNombre(e.target.value)} /></div>
        <div className="grid gap-1.5"><Label htmlFor="contrasena">Contraseña</Label>
          <div className="flex gap-2">
            <Input id="contrasena" type={ver ? "text" : "password"} required maxLength={128} autoComplete="current-password" value={contrasena} onChange={(e) => setContrasena(e.target.value)} />
            <Button type="button" variant="outline" onClick={() => setVer(!ver)} aria-pressed={ver}>{ver ? "Ocultar" : "Ver"}</Button>
          </div></div>
        <Button type="submit" variant="acento" disabled={enviando || !nombre || !contrasena}>{enviando ? "Entrando…" : "Entrar"}</Button>
        <p className="text-xs text-[#6d7d8d]">Tras 5 intentos fallidos la cuenta se bloquea unos minutos. <Link href="/olvide/" className="font-semibold text-navy underline">¿Olvidó su contraseña?</Link></p>
      </form>
    </Pagina>
  )
}
