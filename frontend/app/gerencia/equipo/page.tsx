"use client"

import type { DriveStep } from "driver.js"
import { BotonGuia } from "@/components/boton-guia"
import { SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { usePestana } from "@/components/pestana"
import { useRecurso } from "@/components/recurso"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"
import type { Area, Herramienta, Persona } from "@/lib/equipo"

import { PestanaAreas } from "./areas"
import { PestanaHerramientas } from "./herramientas"
import { PestanaPersonas } from "./personas"

const PASOS: DriveStep[] = [
  { element: "#contenido [role=\"tablist\"]", popover: { title: "Tres vistas", description: "Personas, áreas y herramientas de la empresa." } },
  { element: "#contenido [role=\"tabpanel\"][data-state=\"active\"]", popover: { title: "El detalle", description: "El contenido de la pestaña elegida." } },
]

const PESTANAS = ["personas", "areas", "herramientas"]
const TITULO = "Equipo"
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: TITULO }]
const cargarPersonas = () => api<Persona[]>("GET", "/api/empleados")
const cargarAreas = () => api<Area[]>("GET", "/api/areas")
const cargarHerramientas = () => api<Herramienta[]>("GET", "/api/herramientas")

export default function Equipo() {
  const [pestana, elegirPestana] = usePestana(PESTANAS)
  const personas = useRecurso(cargarPersonas)
  const areas = useRecurso(cargarAreas)
  const herramientas = useRecurso(cargarHerramientas)
  // Una persona cambia también cuántas hay en su área y quién tiene cada herramienta.
  const recargarTodo = () => { personas.recargar(); areas.recargar(); herramientas.recargar() }

  if ([personas, areas, herramientas].some((r) => r.estado === "sin_permiso")) return <Pagina titulo={TITULO} migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo={TITULO} migas={migas} acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_equipo" />}>
      <Tabs value={pestana} onValueChange={elegirPestana}>
        <TabsList aria-label={TITULO}>
          <TabsTrigger value="personas">Personas</TabsTrigger>
          <TabsTrigger value="areas">Áreas</TabsTrigger>
          <TabsTrigger value="herramientas">Herramientas</TabsTrigger>
        </TabsList>
        <TabsContent value="personas" className="mt-2"><PestanaPersonas r={personas} recargar={recargarTodo} /></TabsContent>
        <TabsContent value="areas" className="mt-2"><PestanaAreas r={areas} /></TabsContent>
        <TabsContent value="herramientas" className="mt-2"><PestanaHerramientas r={herramientas} /></TabsContent>
      </Tabs>
    </Pagina>
  )
}
