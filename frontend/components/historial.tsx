"use client"

import { useCallback, useEffect, useState } from "react"

import { CargandoTarjetas, EstadoError, EstadoVacio } from "@/components/estados"
import { DialogoFotos } from "@/components/fotos"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, fecha, pesos, type SolicitudBandeja } from "@/lib/api"
import { nombreProducto } from "@/lib/bandeja"
import { cn } from "@/lib/utils"

const MAXIMO = 100 // el tope de la API

/** Solicitudes ganadas y perdidas. La búsqueda recorre toda la historia en el servidor. */
export function Historial() {
  const [texto, setTexto] = useState("")
  const [q, setQ] = useState("")
  const [resultado, setResultado] = useState("")
  const [conFotos, setConFotos] = useState<number | null>(null)
  const { usuario } = useSesion()
  useEffect(() => {
    const t = setTimeout(() => setQ(texto.trim()), 350)
    return () => clearTimeout(t)
  }, [texto])
  const cargar = useCallback(() => {
    const p = new URLSearchParams({ estado: "cerradas" })
    if (q) p.set("q", q)
    if (resultado) p.set("resultado", resultado)
    return api<SolicitudBandeja[]>("GET", `/api/bandeja?${p}`)
  }, [q, resultado])
  const r = useRecurso(cargar)
  const filas = ("datos" in r && r.datos) || []

  return (
    <>
      <BarraHerramientas resultado={r.estado === "listo" ? (filas.length === MAXIMO ? `Las ${MAXIMO} más recientes; busque para ver otras` : `${filas.length} ${filas.length === 1 ? "solicitud" : "solicitudes"}`) : undefined}>
        <input type="search" value={texto} maxLength={80} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar en el historial"
          placeholder="Cliente, SKU, producto o #número…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
        <select aria-label="Filtrar por resultado" value={resultado} onChange={(e) => setResultado(e.target.value)} className={claseCampo}>
          <option value="">Ganadas y perdidas</option>
          <option value="ganada">Solo ganadas</option>
          <option value="perdida">Solo perdidas</option>
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !filas.length && <CargandoTarjetas />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {r.estado === "listo" && filas.length === 0 && <EstadoVacio titulo={q || resultado ? "Nada coincide con la búsqueda" : "Aún no hay solicitudes cerradas"} />}
      {filas.length > 0 && (
        <TablaDatos titulo="Solicitudes cerradas" filas={filas} clave={(s) => s.id} columnas={[
          { titulo: "Solicitud", anchoMovil: true, celda: (s) => <span><strong className="block text-navy">#{s.id} · {s.cliente}</strong><span className="text-[11px] text-[#6d7d8d]">{s.segmento} · {s.canal}</span></span> },
          { titulo: "Repuestos", anchoMovil: true, celda: (s) => s.items.map((i) => `${i.sku} ${nombreProducto(i)} × ${i.cantidad}`).join(", ") },
          { titulo: "Resultado", celda: (s) => s.estado === "ganada" ? <Insignia tono="ok">Ganada</Insignia> : <Insignia tono="peligro">Perdida</Insignia> },
          { titulo: "Valor o motivo", celda: (s) => s.estado === "ganada" ? <b className="tabular-nums">{pesos(s.valor_venta)}</b> : <span>{s.motivo_perdida}{s.valor_cotizado != null && <span className="block text-[11px] text-[#6d7d8d]">Cotizada en {pesos(s.valor_cotizado)}</span>}</span> },
          { titulo: "Cierre", celda: (s) => <span>{fecha(s.cerrada_en)}<span className="block text-[11px] text-[#6d7d8d]">{s.cerrada_por}</span></span> },
          // Para atender a un cliente que pide borrar sus fotos después del cierre.
          ...(usuario?.rol === "gerencia" ? [{ titulo: "Fotos", sinEtiquetaMovil: true, celda: (s: SolicitudBandeja) => (
            <Button size="sm" variant="outline" aria-label={`Ver fotos de la solicitud #${s.id}`} onClick={() => setConFotos(s.id)}>Ver fotos</Button>
          ) }] : []),
        ]} />
      )}
      {conFotos !== null && <DialogoFotos entidad="solicitudes" entidadId={String(conFotos)} nombre={`Solicitud #${conFotos}`} titulo={`Fotos de la solicitud #${conFotos}`}
        descripcion="La solicitud está cerrada: puede ver o eliminar sus fotos, no agregar." puedeSubir={false} cerrar={() => setConFotos(null)} />}
    </>
  )
}
