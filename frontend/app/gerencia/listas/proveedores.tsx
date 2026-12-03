"use client"

import Link from "next/link"
import { useState } from "react"

import { DialogoFormulario, type Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api } from "@/lib/api"

export type Proveedor = { id: number; nombre: string; /** Los SKU que surte */ referencias: string[] }

/** Con `proveedor` le cambia el nombre; con null agrega uno. */
function Formulario({ proveedor, cerrar, recargar }: { proveedor: Proveedor | null; cerrar: () => void; recargar: () => void }) {
  const [nombre, setNombre] = useState(proveedor?.nombre ?? "")
  return (
    <DialogoFormulario titulo={proveedor ? "Cambiar nombre" : "Agregar proveedor"} exito={proveedor ? "Proveedor actualizado." : "Proveedor agregado."}
      hayCambios={nombre !== (proveedor?.nombre ?? "")} cerrar={cerrar} recargar={recargar}
      guardar={() => {
        const cuerpo = { nombre: nombre.trim() }
        return proveedor ? api("PUT", `/api/proveedores/${proveedor.id}`, cuerpo) : api("POST", "/api/proveedores", cuerpo)
      }}>
      <div className="grid gap-1.5"><Label htmlFor="proveedor-nombre">Nombre</Label>
        <Input id="proveedor-nombre" required minLength={2} maxLength={80} autoComplete="off" value={nombre} onChange={(e) => setNombre(e.target.value)} /></div>
    </DialogoFormulario>
  )
}

export function PestanaProveedores({ r }: { r: Recurso<Proveedor[]> }) {
  const [abierto, setAbierto] = useState<Proveedor | "nuevo" | null>(null)
  const lista = ("datos" in r && r.datos) || null
  return (
    <div className="grid grid-cols-1 gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[70ch] text-sm text-muted-foreground">Los proveedores no se borran: los productos los usan. Para cambiar el de un producto, edítelo en <Link href="/gerencia/productos/" className="font-semibold text-navy underline">Productos</Link>.</p>
        <Button variant="acento" onClick={() => setAbierto("nuevo")}>Agregar proveedor</Button>
      </div>
      {r.estado === "cargando" && !lista && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {lista?.length === 0 && <EstadoVacio titulo="Aún no hay proveedores" />}
      {!!lista?.length && (
        <TablaDatos titulo="Proveedores" filas={lista} clave={(p) => p.id} columnas={[
          { titulo: "Proveedor", anchoMovil: true, celda: (p) => <b className="wrap-anywhere text-navy">{p.nombre}</b> },
          { titulo: "Referencias", anchoMovil: true, celda: (p) => (p.referencias.length ? p.referencias.join(", ") : <span className="text-[#6d7d8d]">Sin referencias</span>) },
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (p) => (
            <Button size="sm" variant="outline" aria-label={`Cambiar nombre de ${p.nombre}`} onClick={() => setAbierto(p)}>Cambiar nombre</Button>
          ) },
        ]} />
      )}
      {abierto && <Formulario proveedor={abierto === "nuevo" ? null : abierto} cerrar={() => setAbierto(null)} recargar={r.recargar} />}
    </div>
  )
}
