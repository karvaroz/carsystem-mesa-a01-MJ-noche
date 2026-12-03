"use client"

import { useCallback } from "react"

import { EstadoError, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { useRecurso } from "@/components/recurso"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api, fecha, type SolicitudBandeja } from "@/lib/api"

type Conversacion = {
  resumen: string | null
  objeciones: string | null
  mensajes: { id: number; rol: "cliente" | "agente"; texto: string; corregido: number; creado_en: string }[]
}
const MAXIMO = 200 // el tope de la API

/** Abre la lista en el mensaje más reciente. Es una ref fija: React la llama al montar la lista, no en cada render. */
const irAlFinal = (lista: HTMLDivElement | null) => { if (lista) lista.scrollTop = lista.scrollHeight }

function Nota({ titulo, texto }: { titulo: string; texto: string }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-[11px] font-extrabold tracking-[.6px] text-[#6d7d8d] uppercase">{titulo}</h3>
      <p className="break-words whitespace-pre-wrap">{texto}</p>
    </div>
  )
}

/** Conversación de WhatsApp de una solicitud abierta, para gerencia. Solo lectura y sin el número del cliente. */
export function DialogoConversacion({ s, cerrar }: { s: SolicitudBandeja; cerrar: () => void }) {
  const cargar = useCallback(() => api<Conversacion>("GET", `/api/solicitudes/${s.id}/conversacion`), [s.id])
  const r = useRecurso(cargar)
  const c = "datos" in r ? r.datos : undefined
  return (
    <Dialog open onOpenChange={(o) => { if (!o) cerrar() }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Conversación · #{s.id}</DialogTitle>
          <DialogDescription>{s.cliente} · WhatsApp</DialogDescription>
        </DialogHeader>
        {r.estado === "sin_permiso" && <SinPermiso />}
        {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
        {r.estado === "cargando" && !c && <p className="text-sm text-muted-foreground">Cargando conversación…</p>}
        {c?.resumen && <Nota titulo="Resumen de la IA" texto={c.resumen} />}
        {c?.objeciones && <Nota titulo="Objeciones" texto={c.objeciones} />}
        {c?.mensajes.length === 0 && <p className="text-sm text-muted-foreground">Aún no hay mensajes.</p>}
        {c?.mensajes.length === MAXIMO && <p className="text-xs text-[#6d7d8d]">Se muestran los {MAXIMO} mensajes más recientes.</p>}
        {!!c?.mensajes.length && (
          <div ref={irAlFinal} role="region" aria-label="Mensajes" tabIndex={0} className="max-h-[55vh] overflow-y-auto rounded-lg border border-line p-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
            <ol className="grid gap-3">
              {c.mensajes.map((m) => (
                <li key={m.id} className={m.rol === "agente" ? "min-w-0 rounded-lg bg-muted/60 px-3 py-2" : "min-w-0 rounded-lg border border-[#edf0f3] px-3 py-2"}>
                  <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-[#6d7d8d]">
                    <b className="text-navy">{m.rol === "agente" ? "Agente" : "Cliente"}</b>
                    <time dateTime={m.creado_en}>{fecha(m.creado_en)}</time>
                    {!!m.corregido && <Insignia tono="alerta">Corregido por el sistema</Insignia>}
                  </div>
                  {/* React escapa el texto del cliente; nunca se inserta como HTML (SR-12). */}
                  <p className="break-words whitespace-pre-wrap">{m.texto}</p>
                </li>
              ))}
            </ol>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
