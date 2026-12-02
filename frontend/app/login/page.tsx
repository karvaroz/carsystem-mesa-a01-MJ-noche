"use client"

import { useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

export default function Login() {
  const { aviso, error } = useAviso()
  const [usuario, setUsuario] = useState("")
  const [contrasena, setContrasena] = useState("")
  return (
    <Pagina titulo="Ingreso del equipo" aviso={aviso}>
      <Card className="max-w-sm">
        <CardContent>
          <form
            className="grid gap-4"
            onSubmit={async (e) => {
              e.preventDefault()
              try {
                await api("POST", "/api/auth/login", { usuario, contrasena })
                window.location.href = "/bandeja/"
              } catch (ex) {
                setContrasena("")
                error(ex)
              }
            }}
          >
            <div className="grid gap-1.5"><Label htmlFor="usuario">Usuario</Label>
              <Input id="usuario" required maxLength={30} autoComplete="username" value={usuario} onChange={(e) => setUsuario(e.target.value)} /></div>
            <div className="grid gap-1.5"><Label htmlFor="contrasena">Contraseña</Label>
              <Input id="contrasena" type="password" required maxLength={128} autoComplete="current-password" value={contrasena} onChange={(e) => setContrasena(e.target.value)} /></div>
            <Button type="submit">Entrar</Button>
          </form>
        </CardContent>
      </Card>
    </Pagina>
  )
}
