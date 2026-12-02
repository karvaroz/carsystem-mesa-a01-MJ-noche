"use client"

import { useEffect, useState } from "react"

import { Pagina } from "@/components/pagina"
import { api, ApiError } from "@/lib/api"

export default function Baja() {
  const [texto, setTexto] = useState("Procesando…")
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token") ?? ""
    api("POST", "/api/seguimiento/baja", { token })
      .then(() => setTexto("Listo, no le escribiremos más sobre esta cotización."))
      .catch((e) => setTexto(e instanceof ApiError ? e.message : "No pudimos procesar la baja."))
  }, [])
  return (
    <Pagina titulo="Darse de baja">
      <p>{texto}</p>
    </Pagina>
  )
}
