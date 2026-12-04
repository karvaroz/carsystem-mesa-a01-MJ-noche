"use client"

import type { DriveStep } from "driver.js"
import { useCallback, useEffect, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { diasAbierta, nombreResponsable, situacion, TIPOS, type Pqr } from "@/lib/pqr"
import { cn } from "@/lib/utils"

import { DetallePqr } from "./detalle"
import { FormularioPqr } from "./formulario"

const PASOS: DriveStep[] = [
  { popover: { title: "PQR", description: "Con «Registrar PQR» anota una petición, queja, reclamo o garantía." } },
  { element: "#contenido input[type=\"search\"]", popover: { title: "Encuentre un caso", description: "Busque por cliente, código, SKU o descripción, y filtre por estado y tipo." } },
  { element: "#contenido table", popover: { title: "La lista", description: "Primero las abiertas, de la más antigua a la más reciente. «Ver» abre el detalle del caso." } },
]

const MAXIMO = 100 // el tope de la API
const menor = "block text-[11px] text-[#6d7d8d]"

/** Peticiones, quejas, reclamos y garantías: las nuevas y las 10 del expediente, en una sola lista. */
export default function PaginaPqr() {
  const [texto, setTexto] = useState("")
  const [q, setQ] = useState("")
  const [estado, setEstado] = useState("abiertas")
  const [tipo, setTipo] = useState("")
  const [vista, setVista] = useState<Pqr | null>(null)
  // historica: null registra una desde cero
  const [registro, setRegistro] = useState<{ historica: Pqr | null } | null>(null)
  useEffect(() => {
    const t = setTimeout(() => setQ(texto.trim()), 350)
    return () => clearTimeout(t)
  }, [texto])
  const cargar = useCallback(() => {
    const p = new URLSearchParams()
    if (estado) p.set("estado", estado)
    if (tipo) p.set("tipo", tipo)
    if (q) p.set("q", q)
    return api<Pqr[]>("GET", `/api/pqr?${p}`)
  }, [estado, tipo, q])
  const r = useRecurso(cargar)
  const filas = ("datos" in r && r.datos) || []
  const guardado = () => { setVista(null); setRegistro(null); r.recargar() }

  if (r.estado === "sin_permiso") return <Pagina titulo="PQR"><SinPermiso /></Pagina>
  return (
    <Pagina titulo="PQR" descripcion="Peticiones, quejas, reclamos y garantías. Primero las abiertas, de la más antigua a la más reciente."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_pqr" /><Button variant="acento" onClick={() => setRegistro({ historica: null })}>Registrar PQR</Button></>}>
      <BarraHerramientas resultado={r.estado === "listo" ? (filas.length === MAXIMO ? `Las ${MAXIMO} primeras; busque para ver otras` : `${filas.length} PQR`) : undefined}>
        <input type="search" value={texto} maxLength={80} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar PQR"
          placeholder="Cliente, código, SKU, producto o descripción…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
        <select aria-label="Filtrar por estado" value={estado} onChange={(e) => setEstado(e.target.value)} className={claseCampo}>
          <option value="abiertas">Abiertas</option>
          <option value="cerradas">Cerradas</option>
          <option value="">Todas</option>
        </select>
        <select aria-label="Filtrar por tipo" value={tipo} onChange={(e) => setTipo(e.target.value)} className={claseCampo}>
          <option value="">Todos los tipos</option>
          {TIPOS.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !filas.length && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {r.estado === "listo" && filas.length === 0 && <EstadoVacio titulo={q || tipo || estado !== "abiertas" ? "Nada coincide con la búsqueda" : "No hay PQR abiertas"} />}
      {filas.length > 0 && (
        <TablaDatos titulo="PQR" filas={filas} clave={(p) => p.codigo} columnas={[
          { titulo: "PQR", anchoMovil: true, celda: (p) => (
            <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span><b className="text-navy">{p.codigo}</b><span className={menor}>{p.tipo}</span></span>
              {!!p.historica && <Insignia tono="neutro">Histórica</Insignia>}
            </span>
          ) },
          { titulo: "Cliente", anchoMovil: true, celda: (p) => <span className="wrap-anywhere">{p.cliente}{p.sku && <span className={menor}>{[p.sku, p.producto].filter(Boolean).join(" · ")}</span>}</span> },
          { titulo: "Responsable", celda: (p) => nombreResponsable(p) },
          { titulo: "Estado", celda: (p) => {
            const s = situacion(p)
            return <span><Insignia tono={s.tono}>{s.texto}</Insignia>{p.dias_abierta !== null && <span className={cn(menor, "mt-1")}>{diasAbierta(p.dias_abierta)}</span>}</span>
          } },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (p) => (
            <span className="flex flex-wrap items-center gap-2">
              <Button size="sm" variant="outline" aria-label={`Ver ${p.codigo}`} onClick={() => setVista(p)}>Ver</Button>
              {!!p.historica && p.estado === "Abierta" && !p.continua_en && (
                <Button size="sm" variant="outline" aria-label={`Continuar ${p.codigo}`} onClick={() => setRegistro({ historica: p })}>Continuar</Button>
              )}
            </span>
          ) },
        ]} />
      )}
      {vista && <DetallePqr p={vista} cerrar={() => setVista(null)} guardado={guardado} alConflicto={r.recargar} />}
      {registro && <FormularioPqr historica={registro.historica} cerrar={() => setRegistro(null)} guardado={guardado} alConflicto={r.recargar} />}
    </Pagina>
  )
}
