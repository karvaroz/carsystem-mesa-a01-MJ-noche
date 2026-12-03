"use client"

import { useSyncExternalStore } from "react"

const alCambiarAncla = (avisar: () => void) => {
  window.addEventListener("hashchange", avisar)
  return () => window.removeEventListener("hashchange", avisar)
}

/** La pestaña vive en la dirección (#proveedores), también al recargar o compartir el enlace.
 *  La primera no lleva ancla, y una que no existe abre la primera. */
export function usePestana(pestanas: readonly string[]): [string, (p: string) => void] {
  const primera = pestanas[0]
  const actual = useSyncExternalStore(alCambiarAncla, () => pestanas.find((p) => window.location.hash === `#${p}`) ?? primera, () => primera)
  function elegir(p: string) {
    window.history.replaceState(null, "", window.location.pathname + window.location.search + (p === primera ? "" : `#${p}`))
    window.dispatchEvent(new Event("hashchange")) // replaceState no lo avisa
  }
  return [actual, elegir]
}
