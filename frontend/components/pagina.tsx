"use client"

import { useCallback, useState } from "react"

import { Alert, AlertDescription } from "@/components/ui/alert"
import { ApiError } from "@/lib/api"

export type Aviso = { texto: string; tipo: "ok" | "error" } | null

export function useAviso() {
  const [aviso, setAviso] = useState<Aviso>(null)
  const error = useCallback((e: unknown) => {
    if (e instanceof ApiError && e.status === 401 && !window.location.pathname.startsWith("/login")) {
      window.location.href = "/login/"
      return
    }
    const texto =
      e instanceof ApiError
        ? Object.values(e.campos)[0] ?? (e.status === 403 ? "No tiene permiso para esta acción." : e.message)
        : "Ocurrió un error."
    setAviso({ texto, tipo: "error" })
  }, [])
  const ok = useCallback((texto: string) => setAviso({ texto, tipo: "ok" }), [])
  return { aviso, error, ok, limpiar: () => setAviso(null) }
}

export function Pagina({ titulo, aviso, children }: { titulo: string; aviso?: Aviso; children: React.ReactNode }) {
  return (
    <main className="mx-auto w-full max-w-[1240px] flex-1 px-4 py-6">
      <h1 className="mb-4 text-2xl font-semibold">{titulo}</h1>
      <div role="status" aria-live="polite">
        {aviso && (
          <Alert variant={aviso.tipo === "error" ? "destructive" : "default"} className="mb-4">
            <AlertDescription>{aviso.texto}</AlertDescription>
          </Alert>
        )}
      </div>
      {children}
    </main>
  )
}
