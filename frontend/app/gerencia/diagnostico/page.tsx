"use client"

import type { DriveStep } from "driver.js"
import { BotonGuia } from "@/components/boton-guia"
import { SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { usePestana } from "@/components/pestana"
import { useRecurso } from "@/components/recurso"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"
import type { Entrevista, Problema } from "@/lib/diagnostico"

import { PestanaEntrevistas } from "./entrevistas"
import { PestanaProblemas } from "./problemas"

const PASOS: DriveStep[] = [
  { element: "#contenido [role=\"tablist\"]", popover: { title: "Dos vistas", description: "Problemas encontrados en los datos y entrevistas del diagnóstico." } },
  { element: "#contenido [role=\"tabpanel\"][data-state=\"active\"]", popover: { title: "El detalle", description: "El contenido de la pestaña elegida." } },
]

const PESTANAS = ["problemas", "entrevistas"]
const TITULO = "Diagnóstico"
const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: TITULO }]
const cargarProblemas = () => api<Problema[]>("GET", "/api/calidad-datos")
const cargarEntrevistas = () => api<Entrevista[]>("GET", "/api/testimonios")

export default function Diagnostico() {
  const [pestana, elegirPestana] = usePestana(PESTANAS)
  const problemas = useRecurso(cargarProblemas)
  const entrevistas = useRecurso(cargarEntrevistas)

  if (problemas.estado === "sin_permiso" || entrevistas.estado === "sin_permiso") return <Pagina titulo={TITULO} migas={migas}><SinPermiso /></Pagina>
  return (
    <Pagina titulo={TITULO} migas={migas} acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_diagnostico" />}>
      <Tabs value={pestana} onValueChange={elegirPestana}>
        <TabsList aria-label={TITULO}>
          <TabsTrigger value="problemas">Problemas de datos</TabsTrigger>
          <TabsTrigger value="entrevistas">Entrevistas</TabsTrigger>
        </TabsList>
        <TabsContent value="problemas" className="mt-2"><PestanaProblemas r={problemas} /></TabsContent>
        <TabsContent value="entrevistas" className="mt-2"><PestanaEntrevistas r={entrevistas} /></TabsContent>
      </Tabs>
    </Pagina>
  )
}
