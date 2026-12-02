"use client"

import { useCallback, useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, pesos } from "@/lib/api"

type Producto = { sku: string; producto: string; precio_cop: number; costo_promedio_cop: number }
type Regla = { id: number; tipo: string; segmento: string | null; sku: string | null; porcentaje: number; vigente_desde: string | null; vigente_hasta: string | null; activo: number }

export default function Precios() {
  const { aviso, error, ok } = useAviso()
  const [productos, setProductos] = useState<Producto[]>([])
  const [precios, setPrecios] = useState<Record<string, string>>({})
  const [reglas, setReglas] = useState<Regla[]>([])
  const [nueva, setNueva] = useState({ tipo: "segmento", segmento: "", sku: "", porcentaje: "", vigente_desde: "", vigente_hasta: "" })

  const cargar = useCallback(async () => {
    try {
      const p = await api<Producto[]>("GET", "/api/productos")
      setProductos(p)
      setPrecios(Object.fromEntries(p.map((x) => [x.sku, String(x.precio_cop)])))
      setReglas(await api<Regla[]>("GET", "/api/reglas-precio"))
    } catch (e) { error(e) }
  }, [error])
  useEffect(() => { cargar() }, [cargar])

  return (
    <Pagina titulo="Precios y reglas" aviso={aviso}>
      <h2 className="mb-2 text-lg font-medium">Precios de lista (IVA incluido)</h2>
      <TablaDatos clave={(f) => f.sku} filas={productos} columnas={[
        { titulo: "SKU", celda: (f) => f.sku },
        { titulo: "Producto", celda: (f) => f.producto },
        { titulo: "Costo promedio", celda: (f) => pesos(f.costo_promedio_cop) },
        { titulo: "Precio de lista", celda: (f) => (
          <div className="flex gap-2">
            <Input type="number" min={1} className="w-32" aria-label={`Precio ${f.sku}`} value={precios[f.sku] ?? ""}
              onChange={(e) => setPrecios({ ...precios, [f.sku]: e.target.value })} />
            <Button size="sm" onClick={async () => {
              try { await api("PUT", `/api/productos/${f.sku}/precio`, { precio_cop: Number(precios[f.sku]) }); ok(`Precio de ${f.sku} actualizado.`) }
              catch (e) { error(e) }
            }}>Guardar</Button>
          </div>
        ) },
      ]} />
      <Card className="mt-8">
        <CardHeader>
          <CardTitle>Reglas de descuento</CardTitle>
          <CardDescription>El precio nunca baja del costo promedio más el margen mínimo configurado.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4">
          <TablaDatos clave={(r) => r.id} filas={reglas} columnas={[
            { titulo: "#", celda: (r) => r.id },
            { titulo: "Tipo", celda: (r) => r.tipo },
            { titulo: "Segmento", celda: (r) => r.segmento ?? "Todos" },
            { titulo: "SKU", celda: (r) => r.sku ?? "Todos" },
            { titulo: "%", celda: (r) => r.porcentaje },
            { titulo: "Vigencia", celda: (r) => `${r.vigente_desde ?? "—"} → ${r.vigente_hasta ?? "—"}` },
            { titulo: "Estado", celda: (r) => (
              <Button size="sm" variant="outline" onClick={async () => {
                const { id, tipo, segmento, sku, porcentaje, vigente_desde, vigente_hasta } = r
                try { await api("PUT", `/api/reglas-precio/${id}`, { tipo, segmento, sku, porcentaje, vigente_desde, vigente_hasta, activo: !r.activo }); cargar() }
                catch (e) { error(e) }
              }}>{r.activo ? "Desactivar" : "Activar"}</Button>
            ) },
          ]} />
          <form className="grid gap-3 sm:grid-cols-7 sm:items-end" onSubmit={async (e) => {
            e.preventDefault()
            try {
              await api("POST", "/api/reglas-precio", { tipo: nueva.tipo, segmento: nueva.segmento || null, sku: nueva.sku || null,
                porcentaje: Number(nueva.porcentaje), vigente_desde: nueva.vigente_desde || null, vigente_hasta: nueva.vigente_hasta || null })
              setNueva({ tipo: "segmento", segmento: "", sku: "", porcentaje: "", vigente_desde: "", vigente_hasta: "" })
              cargar()
            } catch (ex) { error(ex) }
          }}>
            <div className="grid gap-1.5"><Label htmlFor="tipo">Tipo</Label>
              <NativeSelect id="tipo" value={nueva.tipo} onChange={(e) => setNueva({ ...nueva, tipo: e.target.value })}>
                <NativeSelectOption value="segmento">Segmento</NativeSelectOption>
                <NativeSelectOption value="oferta">Oferta</NativeSelectOption>
              </NativeSelect></div>
            <div className="grid gap-1.5"><Label htmlFor="seg">Segmento</Label>
              <NativeSelect id="seg" value={nueva.segmento} onChange={(e) => setNueva({ ...nueva, segmento: e.target.value })}>
                <NativeSelectOption value="">Todos</NativeSelectOption>
                <NativeSelectOption value="Taller">Taller</NativeSelectOption>
                <NativeSelectOption value="Particular">Particular</NativeSelectOption>
              </NativeSelect></div>
            <div className="grid gap-1.5"><Label htmlFor="sku">SKU (oferta)</Label>
              <Input id="sku" maxLength={6} placeholder="opcional" value={nueva.sku} onChange={(e) => setNueva({ ...nueva, sku: e.target.value.toUpperCase() })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="pct">%</Label>
              <Input id="pct" type="number" min={0} max={100} step={0.5} required value={nueva.porcentaje} onChange={(e) => setNueva({ ...nueva, porcentaje: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="desde">Desde</Label>
              <Input id="desde" type="date" value={nueva.vigente_desde} onChange={(e) => setNueva({ ...nueva, vigente_desde: e.target.value })} /></div>
            <div className="grid gap-1.5"><Label htmlFor="hasta">Hasta</Label>
              <Input id="hasta" type="date" value={nueva.vigente_hasta} onChange={(e) => setNueva({ ...nueva, vigente_hasta: e.target.value })} /></div>
            <Button type="submit">Agregar regla</Button>
          </form>
        </CardContent>
      </Card>
    </Pagina>
  )
}
