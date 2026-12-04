"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useMemo, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, pesos } from "@/lib/api"
import { cn } from "@/lib/utils"

import { Formulario, type Producto } from "./formulario"

const PASOS: DriveStep[] = [
  { popover: { title: "Productos", description: "«Nuevo producto» lo crea con sus fotos. El precio se cambia en Precios y reglas." } },
  { element: "#contenido input[type=\"search\"]", popover: { title: "Buscar", description: "Por SKU, producto o marca." } },
  { element: "#contenido table", popover: { title: "El catálogo", description: "«Editar» corrige los datos y las fotos de cada producto." } },
]

const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Productos" }]
const cargar = () => api<Producto[]>("GET", "/api/productos")

export default function Productos() {
  const { usuario } = useSesion()
  const r = useRecurso(cargar)
  const [texto, setTexto] = useState("")
  const [abierto, setAbierto] = useState<{ sku: string | null } | null>(null)
  const [creado, setCreado] = useState("")
  const todos = ("datos" in r && r.datos) || null
  const lista = useMemo(() => {
    const q = texto.trim().toLowerCase()
    return (todos ?? []).filter((p) => !q || `${p.sku} ${p.producto} ${p.marca}`.toLowerCase().includes(q))
  }, [todos, texto])
  const abrir = (sku: string | null) => { setCreado(""); setAbierto({ sku }) }

  if (r.estado === "sin_permiso" || usuario?.rol === "asesor") return <Pagina titulo="Productos" migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo="Productos" migas={migas} descripcion="Agregue productos con sus fotos o corrija sus datos. El precio se cambia en Precios y reglas."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_productos" /><Button variant="acento" disabled={!todos} onClick={() => abrir(null)}>Nuevo producto</Button></>}>
      <div role="status">
        {creado && (
          <p className="mb-3.5 rounded-2xl bg-ok-bg px-4 py-3 text-sm text-ink">
            <b>{creado} creado.</b> Registre las unidades en <Link href="/existencias/" className="font-semibold text-navy underline">Existencias</Link> para que salga disponible.
          </p>
        )}
      </div>
      <BarraHerramientas resultado={todos ? `${lista.length === todos.length ? "" : `${lista.length} de `}${todos.length} ${todos.length === 1 ? "producto" : "productos"}` : undefined}>
        <input type="search" maxLength={80} value={texto} onChange={(e) => setTexto(e.target.value)} aria-label="Buscar producto"
          placeholder="Buscar por SKU, producto o marca…" className={cn(claseCampo, "min-w-[190px] flex-1")} />
      </BarraHerramientas>
      {r.estado === "cargando" && !todos && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {todos && !lista.length && <EstadoVacio titulo="Ningún producto coincide" />}
      {lista.length > 0 && (
        <TablaDatos titulo="Productos" filas={lista} clave={(p) => p.sku} columnas={[
          { titulo: "SKU", celda: (p) => <b className="text-xs whitespace-nowrap text-navy">{p.sku}</b> },
          { titulo: "Producto", celda: (p) => <span className="break-words"><b className="text-navy">{p.producto}</b><span className="block text-[11px] text-[#6d7d8d]">{p.marca}</span></span> },
          { titulo: "Categoría", celda: (p) => p.categoria },
          { titulo: "Precio", numerica: true, celda: (p) => pesos(p.precio_cop) },
          { titulo: "Fotos", celda: (p) => p.fotos || <Insignia tono="alerta">Sin fotos</Insignia> },
          { titulo: "Acción", sinEtiquetaMovil: true, celda: (p) => <Button size="sm" variant="outline" onClick={() => abrir(p.sku)} aria-label={`Editar ${p.sku}, ${p.producto}`}>Editar</Button> },
        ]} />
      )}
      {abierto && <Formulario sku={abierto.sku} productos={todos ?? []} alCambiar={r.recargar} cerrar={(sku) => {
        setAbierto(null)
        // Sin filtro: el producto nuevo tiene que verse en la lista.
        if (sku) { setCreado(sku); setTexto("") }
      }} />}
    </Pagina>
  )
}
