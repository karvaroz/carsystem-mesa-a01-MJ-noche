"use client"

import type { DriveStep } from "driver.js"
import { useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, fecha } from "@/lib/api"
import { avisoDesactivar, type Vendedor } from "@/lib/vendedores"

const PASOS: DriveStep[] = [
  { popover: { title: "Vendedores", description: "Reciben por turnos las compras que los clientes confirman por WhatsApp." } },
  { element: "#contenido table", popover: { title: "Quién recibe", description: "«Desactivar» saca a alguien de los turnos y «Activar» lo devuelve." } },
]

const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Vendedores" }]
const cargar = () => api<Vendedor[]>("GET", "/api/vendedores")

export default function Vendedores() {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const r = useRecurso(cargar)
  const [ocupado, setOcupado] = useState<number | null>(null)

  async function cambiar(v: Vendedor) {
    setOcupado(v.id)
    try {
      await api("PATCH", `/api/vendedores/${v.id}`, { activo: !v.activo })
      avisos.exito(v.activo ? `${v.nombre} ya no recibe compras.` : `${v.nombre} vuelve a recibir compras.`)
      r.recargar()
    } catch (e) { manejar(e) } finally { setOcupado(null) }
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Vendedores" migas={migas}><SinPermiso /></Pagina>
  const filas = ("datos" in r && r.datos) || []

  const desactivar = (v: Vendedor) => confirmar({
    titulo: `Desactivar a ${v.nombre}`, descripcion: avisoDesactivar(filas, v.id), accion: "Desactivar", peligro: true,
    alConfirmar: () => cambiar(v),
  })

  return (
    <Pagina titulo="Vendedores" migas={migas} descripcion="Reciben por turnos las compras que los clientes confirman por WhatsApp." acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_vendedores" />}>
      {r.estado === "cargando" && !filas.length && <CargandoTabla filas={3} />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {r.estado === "listo" && filas.length === 0 && <EstadoVacio titulo="No hay vendedores cargados" texto="Se toman de la configuración al arrancar la aplicación." />}
      {filas.length > 0 && (
        <TablaDatos titulo="Vendedores" filas={filas} clave={(v) => v.id} columnas={[
          { titulo: "Vendedor", anchoMovil: true, celda: (v) => (
            <span><strong className="block text-navy">{v.nombre}</strong><span className="text-[11px] break-all text-[#6d7d8d]">{v.correo}</span></span>
          ) },
          { titulo: "Último turno", celda: (v) => (v.ultima_asignacion ? fecha(v.ultima_asignacion) : "Sin turnos aún") },
          { titulo: "Estado", celda: (v) => <Insignia tono={v.activo ? "ok" : "neutro"}>{v.activo ? "Activo" : "Inactivo"}</Insignia> },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (v) => (
            <Button size="sm" variant="outline" disabled={ocupado === v.id} aria-label={`${v.activo ? "Desactivar" : "Activar"} a ${v.nombre}`}
              onClick={() => (v.activo ? desactivar(v) : cambiar(v))}>{v.activo ? "Desactivar" : "Activar"}</Button>
          ) },
        ]} />
      )}
      {dialogo}
    </Pagina>
  )
}
