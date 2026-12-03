"use client"

import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { errorAlGuardar, type useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { ApiError } from "@/lib/api"

export type Recurso<T> = ReturnType<typeof useRecurso<T>>

/** Otra persona lo cambió antes, o ya no se puede cambiar: la lista que se ve quedó vieja. */
export const listaVieja = (ex: unknown) => ex instanceof ApiError && (ex.status === 404 || ex.status === 409)

/** En un formulario largo, guardar con Enter desde arriba dejaría el error fuera de la vista. */
const aLaVista = (e: HTMLElement | null) => e?.scrollIntoView({ block: "nearest" })

/** Formulario en un diálogo. Si guardar falla sigue abierto, con el error y lo escrito. */
export function DialogoFormulario({ titulo, hayCambios, guardar, exito, cerrar, recargar, ancho, children }: {
  titulo: string; hayCambios: boolean; guardar: () => Promise<unknown>; exito: string
  cerrar: () => void; recargar: () => void
  /** Clases del diálogo, para uno más ancho o más largo */
  ancho?: string; children: React.ReactNode
}) {
  const avisos = useAvisos()
  const { confirmar, dialogo } = useConfirmar()
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  useAvisoSinGuardar(hayCambios)

  function salir() {
    if (ocupado) return
    if (hayCambios) confirmar({ titulo: "¿Descartar lo que escribió?", descripcion: "Tiene cambios sin guardar.", accion: "Descartar", peligro: true, alConfirmar: cerrar })
    else cerrar()
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setOcupado(true)
    try {
      await guardar()
      avisos.exito(exito)
      cerrar()
      recargar()
    } catch (ex) {
      setError(errorAlGuardar(ex))
      if (listaVieja(ex)) recargar()
    } finally { setOcupado(false) }
  }

  return (
    <>
      <Dialog open onOpenChange={(abierto) => { if (!abierto) salir() }}>
        <DialogContent aria-describedby={undefined} className={ancho}>
          <DialogHeader><DialogTitle>{titulo}</DialogTitle></DialogHeader>
          <form onSubmit={enviar} className="grid grid-cols-1 gap-4">
            {children}
            {error && <p role="alert" ref={aLaVista} className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm wrap-anywhere text-[#b3261e]">{error}</p>}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={salir} disabled={ocupado}>Cancelar</Button>
              <Button type="submit" variant="acento" disabled={ocupado || !hayCambios}>{ocupado ? "Guardando…" : "Guardar"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      {dialogo}
    </>
  )
}
