"use client"

import { useEffect } from "react"

const PREGUNTA = "Tiene cambios sin guardar. ¿Salir de esta página y perderlos?"

/** Avisa antes de perder cambios: al cerrar o recargar (navegador) y al seguir un enlace interno. */
export function useAvisoSinGuardar(hayCambios: boolean) {
  useEffect(() => {
    if (!hayCambios) return
    const alCerrar = (e: BeforeUnloadEvent) => e.preventDefault()
    // En captura, antes del onClick de Next: los enlaces internos no disparan beforeunload.
    const alSeguirEnlace = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null
      if (!a || a.target === "_blank" || e.ctrlKey || e.metaKey || e.shiftKey || a.origin !== location.origin || a.pathname === location.pathname) return
      if (!window.confirm(PREGUNTA)) { e.preventDefault(); e.stopPropagation() }
    }
    window.addEventListener("beforeunload", alCerrar)
    document.addEventListener("click", alSeguirEnlace, true)
    return () => {
      window.removeEventListener("beforeunload", alCerrar)
      document.removeEventListener("click", alSeguirEnlace, true)
    }
  }, [hayCambios])
}
