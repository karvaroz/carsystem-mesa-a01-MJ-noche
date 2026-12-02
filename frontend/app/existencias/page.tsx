"use client"

import { useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Badge } from "@/components/ui/badge"
import { api } from "@/lib/api"

type Fila = { sku: string; producto: string; ubicacion: string; existencias: number; stock_minimo: number; tiempo_reposicion_dias: number; reorden: boolean }

export default function Existencias() {
  const { aviso, error } = useAviso()
  const [filas, setFilas] = useState<Fila[]>([])
  useEffect(() => {
    api<Fila[]>("GET", "/api/existencias").then(setFilas).catch(error)
  }, [error])
  return (
    <Pagina titulo="Existencias" aviso={aviso}>
      <TablaDatos clave={(f) => f.sku} filas={filas} columnas={[
        { titulo: "SKU", celda: (f) => f.sku },
        { titulo: "Producto", celda: (f) => f.producto },
        { titulo: "Ubicación", celda: (f) => f.ubicacion },
        { titulo: "Existencias", celda: (f) => f.existencias },
        { titulo: "Mínimo", celda: (f) => f.stock_minimo },
        { titulo: "Reposición (días)", celda: (f) => f.tiempo_reposicion_dias },
        { titulo: "Estado", celda: (f) => <Badge variant={f.reorden ? "destructive" : "default"}>{f.reorden ? "Reordenar" : "OK"}</Badge> },
      ]} />
    </Pagina>
  )
}
