"use client"

import { useEffect, useState } from "react"

import { Pagina, useAviso } from "@/components/pagina"
import { TablaDatos } from "@/components/tabla-datos"
import { api, fecha } from "@/lib/api"

type Fila = { id: number; creado_en: string; usuario: string | null; accion: string; tabla: string; registro_id: string | null; antes: string | null; despues: string | null }

export default function Auditoria() {
  const { aviso, error } = useAviso()
  const [filas, setFilas] = useState<Fila[]>([])
  useEffect(() => {
    api<Fila[]>("GET", "/api/auditoria?limite=100").then(setFilas).catch(error)
  }, [error])
  return (
    <Pagina titulo="Auditoría" aviso={aviso}>
      <TablaDatos clave={(f) => f.id} filas={filas} columnas={[
        { titulo: "Fecha", celda: (f) => fecha(f.creado_en) },
        { titulo: "Usuario", celda: (f) => f.usuario ?? "sistema" },
        { titulo: "Acción", celda: (f) => f.accion },
        { titulo: "Tabla", celda: (f) => f.tabla },
        { titulo: "Registro", celda: (f) => f.registro_id },
        { titulo: "Antes", celda: (f) => <code className="text-xs break-all">{f.antes}</code> },
        { titulo: "Después", celda: (f) => <code className="text-xs break-all">{f.despues}</code> },
      ]} />
    </Pagina>
  )
}
