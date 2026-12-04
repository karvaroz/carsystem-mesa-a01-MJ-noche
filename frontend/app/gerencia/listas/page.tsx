"use client"

import type { DriveStep } from "driver.js"
import { BotonGuia } from "@/components/boton-guia"
import { SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { usePestana } from "@/components/pestana"
import { useRecurso } from "@/components/recurso"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"

import { PestanaFestivos, type Festivos } from "./festivos"
import { PestanaProveedores, type Proveedor } from "./proveedores"

const PASOS: DriveStep[] = [
  { element: "#contenido [role=\"tablist\"]", popover: { title: "Dos listas", description: "Festivos y proveedores." } },
  { element: "#contenido [role=\"tabpanel\"][data-state=\"active\"]", popover: { title: "El detalle", description: "El contenido de la lista elegida." } },
]

const PESTANAS = ["festivos", "proveedores"]
const TITULO = "Proveedores y festivos"
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: TITULO }]
const cargarFestivos = () => api<Festivos>("GET", "/api/festivos")
const cargarProveedores = () => api<Proveedor[]>("GET", "/api/proveedores/referencias")

export default function Listas() {
  const [pestana, elegirPestana] = usePestana(PESTANAS)
  const festivos = useRecurso(cargarFestivos)
  const proveedores = useRecurso(cargarProveedores)

  if (festivos.estado === "sin_permiso" || proveedores.estado === "sin_permiso") return <Pagina titulo={TITULO} migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo={TITULO} migas={migas} acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_listas" />}>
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
