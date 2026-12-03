"use client"

import { useSyncExternalStore } from "react"

import { SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"

import { PestanaFestivos, type Festivos } from "./festivos"
import { PestanaProveedores, type Proveedor } from "./proveedores"

const TITULO = "Proveedores y festivos"
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: TITULO }]
const cargarFestivos = () => api<Festivos>("GET", "/api/festivos")
const cargarProveedores = () => api<Proveedor[]>("GET", "/api/proveedores/referencias")

// La pestaña vive en la dirección: #proveedores abre la segunda, también al recargar o compartir el enlace.
const alCambiarAncla = (avisar: () => void) => {
  window.addEventListener("hashchange", avisar)
  return () => window.removeEventListener("hashchange", avisar)
}
const pestanaActual = () => (window.location.hash === "#proveedores" ? "proveedores" : "festivos")
function elegirPestana(p: string) {
  window.history.replaceState(null, "", window.location.pathname + window.location.search + (p === "proveedores" ? "#proveedores" : ""))
  window.dispatchEvent(new Event("hashchange")) // replaceState no lo avisa
}

export default function Listas() {
  const pestana = useSyncExternalStore(alCambiarAncla, pestanaActual, () => "festivos")
  const festivos = useRecurso(cargarFestivos)
  const proveedores = useRecurso(cargarProveedores)

  if (festivos.estado === "sin_permiso" || proveedores.estado === "sin_permiso") return <Pagina titulo={TITULO} migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo={TITULO} migas={migas}>
      <Tabs value={pestana} onValueChange={elegirPestana}>
        <TabsList aria-label={TITULO}>
          <TabsTrigger value="festivos">Festivos</TabsTrigger>
          <TabsTrigger value="proveedores">Proveedores</TabsTrigger>
        </TabsList>
        <TabsContent value="festivos" className="mt-2"><PestanaFestivos r={festivos} /></TabsContent>
        <TabsContent value="proveedores" className="mt-2"><PestanaProveedores r={proveedores} /></TabsContent>
      </Tabs>
    </Pagina>
  )
}
