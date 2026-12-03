"use client"

import { useEffect, useState } from "react"

import { errorAlGuardar, useManejarError } from "@/components/recurso"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ApiError, type Cliente } from "@/lib/api"

/** Busca un cliente registrado. Lo usan Registrar pedido y PQR. */
export function BuscadorCliente({ elegir }: { elegir: (c: Cliente) => void }) {
  const manejar = useManejarError()
  const [texto, setTexto] = useState("")
  const [hallados, setHallados] = useState<Cliente[] | null>(null)
  const [vencida, setVencida] = useState("")
  useEffect(() => {
    const q = texto.trim()
    if (q.length < 2) return
    let vigente = true
    const espera = setTimeout(() => {
      api<Cliente[]>("GET", "/api/clientes?q=" + encodeURIComponent(q)).then((c) => { if (vigente) setHallados(c) }).catch((e) => {
        if (!vigente) return
        // Está dentro de un formulario: ir a iniciar sesión borraría lo escrito.
        if (e instanceof ApiError && e.status === 401) { setHallados(null); setVencida(errorAlGuardar(e)) }
        else manejar(e)
      })
    }, 250)
    return () => { vigente = false; clearTimeout(espera) }
  }, [texto, manejar])
  const visibles = texto.trim().length < 2 ? null : hallados
  return (
    <div className="grid gap-2">
      <Label htmlFor="buscar-cliente">Buscar un cliente registrado</Label>
      <Input id="buscar-cliente" type="search" autoComplete="off" maxLength={80} placeholder="Nombre, código o ciudad" aria-describedby={vencida ? "buscar-cliente-error" : undefined} value={texto} onChange={(e) => { setTexto(e.target.value); setVencida("") }} />
      {vencida && <p id="buscar-cliente-error" role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{vencida}</p>}
      <div aria-live="polite">
        {visibles?.length === 0 && <p className="text-sm text-muted-foreground">No está registrado. Escríbalo abajo como cliente nuevo.</p>}
        {!!visibles?.length && (
          <ul className="grid max-h-60 gap-1.5 overflow-y-auto">
            {visibles.slice(0, 8).map((c) => (
              <li key={c.id}><button type="button" onClick={() => elegir(c)} className="w-full rounded-xl border border-line px-3 py-2 text-left text-sm hover:border-[#c9d5df] hover:bg-muted">
                <b className="text-navy">{c.nombre}</b> <span className="text-xs text-[#6d7d8d]">{c.id} · {c.segmento}{c.ciudad && ` · ${c.ciudad}`}</span></button></li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
