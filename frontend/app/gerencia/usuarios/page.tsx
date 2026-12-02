"use client"

import { useCallback, useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api } from "@/lib/api"

type Fila = { id: number; usuario: string; rol: string; activo: number }

export default function Usuarios() {
  const { aviso, error, ok } = useAviso()
  const [filas, setFilas] = useState<Fila[]>([])
  const [nuevo, setNuevo] = useState({ usuario: "", contrasena: "", rol: "asesor" })
  const cargar = useCallback(() => {
    api<Fila[]>("GET", "/api/usuarios").then(setFilas).catch(error)
  }, [error])
  useEffect(cargar, [cargar])
  return (
    <Pagina titulo="Usuarios" aviso={aviso}>
      <Card className="mb-6">
        <CardHeader><CardTitle>Nuevo usuario</CardTitle></CardHeader>
        <CardContent>
          <form className="grid gap-3 sm:grid-cols-4 sm:items-end" onSubmit={async (e) => {
            e.preventDefault()
            try {
              await api("POST", "/api/usuarios", nuevo)
              setNuevo({ usuario: "", contrasena: "", rol: "asesor" })
              ok("Usuario creado. Entregue la contraseña por el formulario docente, nunca en el repositorio.")
              cargar()
            } catch (ex) { error(ex) }
          }}>
            <div className="grid gap-1.5"><Label htmlFor="u">Usuario</Label>
              <Input id="u" required pattern="[a-z0-9._-]{3,30}" value={nuevo.usuario} onChange={(e) => setNuevo({ ...nuevo, usuario: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="p">Contraseña (mín. 10)</Label>
              <Input id="p" type="password" required minLength={10} autoComplete="new-password" value={nuevo.contrasena} onChange={(e) => setNuevo({ ...nuevo, contrasena: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="r">Rol</Label>
              <NativeSelect id="r" value={nuevo.rol} onChange={(e) => setNuevo({ ...nuevo, rol: e.target.value })}>
                <NativeSelectOption value="asesor">Asesor</NativeSelectOption>
                <NativeSelectOption value="gerencia">Gerencia</NativeSelectOption>
              </NativeSelect></div>
            <Button type="submit">Crear usuario</Button>
          </form>
        </CardContent>
      </Card>
      <TablaDatos clave={(f) => f.id} filas={filas} columnas={[
        { titulo: "Usuario", celda: (f) => f.usuario },
        { titulo: "Rol", celda: (f) => f.rol },
        { titulo: "Estado", celda: (f) => (f.activo ? "Activo" : "Inactivo") },
        { titulo: "Acción", celda: (f) => (
          <Button size="sm" variant="outline" onClick={async () => {
            try { await api("PATCH", `/api/usuarios/${f.id}`, { activo: !f.activo }); cargar() } catch (ex) { error(ex) }
          }}>{f.activo ? "Desactivar" : "Activar"}</Button>
        ) },
      ]} />
    </Pagina>
  )
}
