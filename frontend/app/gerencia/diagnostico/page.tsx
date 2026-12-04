"use client"

import { SinPermiso } from "@/components/estados"
import { Pagina } from "@/components/pagina"
import { usePestana } from "@/components/pestana"
import { useRecurso } from "@/components/recurso"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api } from "@/lib/api"
import type { Entrevista, Problema } from "@/lib/diagnostico"

import { PestanaEntrevistas } from "./entrevistas"
import { PestanaProblemas } from "./problemas"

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
    <Pagina titulo={TITULO} migas={migas}>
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
