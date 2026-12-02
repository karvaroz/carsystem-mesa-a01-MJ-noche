"use client"

import { createContext, useContext, useEffect, useState } from "react"

import { api, type Usuario } from "@/lib/api"

type Estado = { usuario: Usuario | null; cargando: boolean; refrescar: () => void }
const Contexto = createContext<Estado>({ usuario: null, cargando: true, refrescar: () => {} })

export function ProveedorSesion({ children }: { children: React.ReactNode }) {
  const [usuario, setUsuario] = useState<Usuario | null>(null)
  const [cargando, setCargando] = useState(true)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    api<Usuario>("GET", "/api/auth/yo")
      .then(setUsuario)
      .catch(() => setUsuario(null))
      .finally(() => setCargando(false))
  }, [version])
  return (
    <Contexto.Provider value={{ usuario, cargando, refrescar: () => setVersion((v) => v + 1) }}>
      {children}
    </Contexto.Provider>
  )
}

export const useSesion = () => useContext(Contexto)
