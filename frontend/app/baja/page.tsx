"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useEffect, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { Pagina } from "@/components/pagina"
import { mensajeDe } from "@/components/recurso"
import { buttonVariants } from "@/components/ui/button"
import { api } from "@/lib/api"

const PASOS: DriveStep[] = [
  { element: "#contenido [role=\"status\"]", popover: { title: "Baja de mensajes", description: "Al abrir el enlace del correo la baja se hace sola. Aquí ve si quedó lista o si hubo un error." } },
]

type Estado = { tipo: "procesando" } | { tipo: "ok" } | { tipo: "error"; mensaje: string }

export default function Baja() {
  const [estado, setEstado] = useState<Estado>({ tipo: "procesando" })
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token") ?? ""
    api("POST", "/api/seguimiento/baja", { token })
      .then(() => setEstado({ tipo: "ok" }))
      .catch((e) => setEstado({ tipo: "error", mensaje: mensajeDe(e) }))
  }, [])
  return (
    <Pagina titulo="Mensajes de seguimiento" ancho="estrecho" acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_baja" />}>
      <div role="status" className="grid gap-3 rounded-2xl border border-line bg-white p-6">
        {estado.tipo === "procesando" && <p>Procesando su solicitud…</p>}
        {estado.tipo === "ok" && <>
          <p className="text-lg font-bold text-navy">✓ Listo, no le escribiremos más sobre esta cotización.</p>
          <p className="text-sm text-muted-foreground">Su cotización sigue vigente hasta la fecha indicada en el correo.</p>
        </>}
        {estado.tipo === "error" && <>
          <p className="text-lg font-bold text-[#b3261e]">No pudimos procesar la baja</p>
          <p className="text-sm text-muted-foreground">{estado.mensaje} Si el problema continúa, responda el correo y lo daremos de baja manualmente.</p>
        </>}
        <Link href="/" className={buttonVariants({ variant: "outline", className: "justify-self-start" })}>Ir al catálogo</Link>
      </div>
    </Pagina>
  )
}
