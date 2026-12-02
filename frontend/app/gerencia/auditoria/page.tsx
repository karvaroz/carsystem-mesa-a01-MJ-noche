"use client"

import { useCallback, useMemo, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, fecha, pesos } from "@/lib/api"

type Fila = { id: number; creado_en: string; usuario: string | null; accion: string; tabla: string; registro_id: string | null; antes: string | null; despues: string | null }

const ACCIONES: Record<string, string> = {
  login: "Inició sesión", bloqueo_login: "Bloqueo por intentos fallidos", cambiar_precio: "Cambió un precio",
  crear_regla: "Creó una regla de precio", editar_regla: "Editó una regla de precio", confirmar_precio: "Envió un precio",
  editar_borrador: "Editó un borrador", cierre_ganada: "Cerró una venta", cierre_perdida: "Cerró como perdida",
  crear_usuario: "Creó un usuario", crear_usuario_consola: "Creó un usuario (consola)", cambiar_usuario: "Cambió un usuario",
  baja_seguimiento: "Cliente se dio de baja",
}
const CAMPOS: Record<string, string> = { precio_cop: "Precio", valor_cotizado: "Valor cotizado", valor_cop: "Valor", estado: "Estado", motivo: "Motivo", rol: "Rol", activo: "Activo", usuario: "Usuario", borrador: "Borrador", porcentaje: "Porcentaje" }
const POR_PAGINA = 100
const PASOS: DriveStep[] = [
  { element: "#filtros-auditoria", popover: { title: "Filtre los eventos", description: "Por acción (p. ej. «Cambió un precio») o por usuario." } },
  { element: "#tabla-auditoria", popover: { title: "Quién, qué y cuándo", description: "Cada fila muestra el valor anterior tachado y el nuevo. El registro no se puede editar ni borrar." } },
]

function valor(k: string, v: unknown) {
  if (v === null || v === undefined || v === "") return "—"
  if (typeof v === "number" && /precio|valor/.test(k)) return pesos(v)
  if (typeof v === "boolean" || (k === "activo" && typeof v === "number")) return v ? "Sí" : "No"
  const s = String(v)
  return s.length > 60 ? s.slice(0, 60) + "…" : s
}

function Cambios({ antes, despues }: { antes: string | null; despues: string | null }) {
  const a = antes ? (JSON.parse(antes) as Record<string, unknown>) : {}
  const d = despues ? (JSON.parse(despues) as Record<string, unknown>) : {}
  const claves = [...new Set([...Object.keys(a), ...Object.keys(d)])].filter((k) => !["creado_en", "actualizado_en", "actualizado_por", "id"].includes(k))
  if (!claves.length) return <span className="text-[#6d7d8d]">—</span>
  return (
    <ul className="grid gap-0.5 text-xs">
      {claves.map((k) => (
        <li key={k}><b>{CAMPOS[k] ?? k}:</b> {k in a && <><s className="text-[#6d7d8d]">{valor(k, a[k])}</s> → </>}{valor(k, d[k])}</li>
      ))}
    </ul>
  )
}

export default function Auditoria() {
  const manejar = useManejarError()
  const cargar = useCallback(() => api<Fila[]>("GET", `/api/auditoria?limite=${POR_PAGINA}`), [])
  const r = useRecurso(cargar)
  const [mas, setMas] = useState<Fila[]>([])
  const [fin, setFin] = useState(false)
  const [accion, setAccion] = useState("")
  const [usuario, setUsuario] = useState("")
  const base = useMemo(() => ("datos" in r && r.datos) || [], [r])
  const filas = useMemo(() => [...base, ...mas.filter((m) => !base.some((b) => b.id === m.id))], [base, mas])
  const lista = filas.filter((f) => (!accion || f.accion === accion) && (!usuario || (f.usuario ?? "sistema") === usuario))
  const usuarios = [...new Set(filas.map((f) => f.usuario ?? "sistema"))]
  const acciones = [...new Set(filas.map((f) => f.accion))]
  const migas = [{ texto: "Gerencia" }, { texto: "Auditoría" }]

  async function cargarMas() {
    const ultimo = filas[filas.length - 1]
    if (!ultimo) return
    try {
      const nuevas = await api<Fila[]>("GET", `/api/auditoria?limite=${POR_PAGINA}&desde=${ultimo.id}`)
      setMas((m) => [...m, ...nuevas])
      if (nuevas.length < POR_PAGINA) setFin(true)
    } catch (e) { manejar(e) }
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Auditoría" migas={migas}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Auditoría" migas={migas} descripcion="Registro de quién cambió qué y cuándo. No se puede editar ni borrar."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_auditoria" listo={filas.length > 0} /><Button variant="outline" onClick={() => { setMas([]); setFin(false); r.recargar() }}>Actualizar</Button></>}>
      <BarraHerramientas id="filtros-auditoria" resultado={filas.length ? `${lista.length} de ${filas.length} eventos cargados` : undefined}>
        <select aria-label="Filtrar por acción" value={accion} onChange={(e) => setAccion(e.target.value)} className={claseCampo}>
          <option value="">Todas las acciones</option>
          {acciones.map((a) => <option key={a} value={a}>{ACCIONES[a] ?? a}</option>)}
        </select>
        <select aria-label="Filtrar por usuario" value={usuario} onChange={(e) => setUsuario(e.target.value)} className={claseCampo}>
          <option value="">Todos los usuarios</option>
          {usuarios.map((u) => <option key={u}>{u}</option>)}
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !filas.length && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {"datos" in r && r.datos && lista.length === 0 && <EstadoVacio titulo="No hay eventos con esos filtros" />}
      {lista.length > 0 && (
        <div id="tabla-auditoria"><TablaDatos titulo="Eventos de auditoría" filas={lista} clave={(f) => f.id} columnas={[
          { titulo: "Fecha", celda: (f) => <time dateTime={f.creado_en} className="whitespace-nowrap">{fecha(f.creado_en)}</time> },
          { titulo: "Usuario", celda: (f) => f.usuario ?? "sistema" },
          { titulo: "Acción", celda: (f) => <span><b>{ACCIONES[f.accion] ?? f.accion}</b><span className="block text-[11px] text-[#6d7d8d]">{f.tabla}{f.registro_id ? ` · ${f.registro_id}` : ""}</span></span> },
          { titulo: "Cambios", celda: (f) => <Cambios antes={f.antes} despues={f.despues} /> },
        ]} /></div>
      )}
      {filas.length >= POR_PAGINA && !fin && (
        <div className="mt-4 text-center"><Button variant="outline" onClick={cargarMas}>Cargar más eventos</Button></div>
      )}
    </Pagina>
  )
}
