"use client"

import { useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { Badge } from "@/components/ui/badge"
import { api, pesos } from "@/lib/api"

type Fila = { cliente_id: string; nombre: string; segmento: string; condicion_pago: string; dias_desde_ultima: number; frecuencia: number; valor_cop: number; r: number; f: number; m: number; grupo: string }

export default function Rfm() {
  const { aviso, error } = useAviso()
  const [filas, setFilas] = useState<Fila[]>([])
  useEffect(() => {
    api<Fila[]>("GET", "/api/rfm").then(setFilas).catch(error)
  }, [error])
  return (
    <Pagina titulo="Cartera RFM" aviso={aviso}>
      <TablaDatos clave={(x) => x.cliente_id} filas={filas} columnas={[
        { titulo: "Cliente", celda: (x) => x.cliente_id },
        { titulo: "Nombre", celda: (x) => x.nombre },
        { titulo: "Segmento", celda: (x) => x.segmento },
        { titulo: "Pago", celda: (x) => x.condicion_pago },
        { titulo: "Días desde la última compra", celda: (x) => x.dias_desde_ultima },
        { titulo: "Compras", celda: (x) => x.frecuencia },
        { titulo: "Valor", celda: (x) => pesos(x.valor_cop) },
        { titulo: "RFM", celda: (x) => `${x.r}${x.f}${x.m}` },
        { titulo: "Grupo", celda: (x) => <Badge variant="outline">{x.grupo}</Badge> },
      ]} />
    </Pagina>
  )
}
