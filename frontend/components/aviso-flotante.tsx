"use client"

import { useCallback, useEffect, useRef, useState } from "react"

export function useAvisoFlotante() {
  const [texto, setTexto] = useState("")
  const t = useRef<ReturnType<typeof setTimeout> | null>(null)
  const mostrar = useCallback((msg: string) => {
    setTexto(msg)
    if (t.current) clearTimeout(t.current)
    t.current = setTimeout(() => setTexto(""), 2600)
  }, [])
  useEffect(() => () => { if (t.current) clearTimeout(t.current) }, [])
  const nodo = (
    <div role="status" aria-live="polite"
      className={`pointer-events-none fixed right-6 bottom-6 z-50 rounded-xl bg-navy px-4 py-3 text-sm text-white shadow-lg transition-all duration-200 ${texto ? "translate-y-0 opacity-100" : "translate-y-2 opacity-0"}`}>
      {texto}
    </div>
  )
  return { mostrar, nodo }
}
