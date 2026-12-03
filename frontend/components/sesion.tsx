"use client"

import { createContext, useCallback, useContext, useEffect, useState } from "react"

import { api, type Usuario } from "@/lib/api"

type Estado = { usuario: Usuario | null; cargando: boolean; refrescar: () => void; olvidar: () => void }
const Contexto = createContext<Estado>({ usuario: null, cargando: true, refrescar: () => {}, olvidar: () => {} })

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
  /** La API respondió 401: ya no hay sesión. Estable entre renders: useRecurso depende de ella. */
  const olvidar = useCallback(() => setUsuario(null), [])
  return (
    <Contexto.Provider value={{ usuario, cargando, refrescar: () => setVersion((v) => v + 1), olvidar }}>
      {children}
    </Contexto.Provider>
  )
}

export const useSesion = () => useContext(Contexto)
