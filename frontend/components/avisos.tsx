"use client"

// Un solo sistema de avisos para toda la aplicación: éxito o error tras cada acción.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react"

import { cn } from "@/lib/utils"

type Aviso = { texto: string; tipo: "exito" | "error" | "info" }
type Avisos = { exito: (t: string) => void; error: (t: string) => void; info: (t: string) => void }

const Contexto = createContext<Avisos>({ exito: () => {}, error: () => {}, info: () => {} })

export function ProveedorAvisos({ children }: { children: React.ReactNode }) {
  const [aviso, setAviso] = useState<Aviso | null>(null)
  const temporizador = useRef<ReturnType<typeof setTimeout> | null>(null)
  const mostrar = useCallback((texto: string, tipo: Aviso["tipo"]) => {
    setAviso({ texto, tipo })
    if (temporizador.current) clearTimeout(temporizador.current)
    temporizador.current = setTimeout(() => setAviso(null), tipo === "error" ? 6000 : 3200)
  }, [])
  useEffect(() => () => { if (temporizador.current) clearTimeout(temporizador.current) }, [])
  const valor = useMemo<Avisos>(() => ({
    exito: (t) => mostrar(t, "exito"),
    error: (t) => mostrar(t, "error"),
    info: (t) => mostrar(t, "info"),
  }), [mostrar])
  return (
    <Contexto.Provider value={valor}>
      {children}
      <div aria-live="polite" role="status" className="pointer-events-none fixed inset-x-4 bottom-4 z-[60] flex justify-end sm:inset-x-auto sm:right-6 sm:bottom-6">
        {aviso && (
          <div className={cn("pointer-events-auto flex max-w-md items-start gap-3 rounded-xl px-4 py-3 text-sm shadow-lg",
            aviso.tipo === "error" ? "bg-[#7a1f17] text-white" : "bg-navy text-white")}>
            <span aria-hidden className="mt-0.5 font-bold">{aviso.tipo === "error" ? "!" : aviso.tipo === "exito" ? "✓" : "i"}</span>
            <span className="flex-1">{aviso.texto}</span>
            <button type="button" onClick={() => setAviso(null)} className="text-white/70 hover:text-white" aria-label="Cerrar aviso">×</button>
          </div>
        )}
      </div>
    </Contexto.Provider>
  )
}

export const useAvisos = () => useContext(Contexto)
