"use client"

import { useState } from "react"

import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription,
  AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"

type Pedido = { titulo: string; descripcion: React.ReactNode; accion: string; peligro?: boolean; alConfirmar: () => Promise<unknown> | void }

/** Confirmación para acciones de alto impacto (cambiar precio, desactivar usuario, cerrar como perdida). */
export function useConfirmar() {
  const [pedido, setPedido] = useState<Pedido | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const dialogo = (
    <AlertDialog open={pedido !== null} onOpenChange={(o) => { if (!o && !ocupado) setPedido(null) }}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{pedido?.titulo}</AlertDialogTitle>
          <AlertDialogDescription asChild><div>{pedido?.descripcion}</div></AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={ocupado}>Cancelar</AlertDialogCancel>
          <Button variant={pedido?.peligro ? "destructive" : "acento"} disabled={ocupado} onClick={async () => {
            if (!pedido) return
            setOcupado(true)
            try { await pedido.alConfirmar() } finally { setOcupado(false); setPedido(null) }
          }}>{ocupado ? "Guardando…" : pedido?.accion}</Button>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
  return { confirmar: setPedido, dialogo }
}
