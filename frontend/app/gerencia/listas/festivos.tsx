"use client"

import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { errorAlGuardar, useManejarError, type useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { TablaDatos, type Columna } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ApiError } from "@/lib/api"
import { diaLargo, pasados, proximos, type Festivo } from "@/lib/festivos"

export type Festivos = { hoy: string; /** El año siguiente, si no tiene ninguno */ sin_cargar: number | null; festivos: Festivo[] }
export type Recurso<T> = ReturnType<typeof useRecurso<T>>

/** Otra persona lo cambió antes, o ya es hoy: la lista que se ve quedó vieja. */
const listaVieja = (ex: unknown) => ex instanceof ApiError && (ex.status === 404 || ex.status === 409)

/** Formulario corto de las dos pestañas. Si guardar falla sigue abierto, con el error y lo escrito. */
export function DialogoFormulario({ titulo, hayCambios, guardar, exito, cerrar, recargar, children }: {
  titulo: string; hayCambios: boolean; guardar: () => Promise<unknown>; exito: string
  cerrar: () => void; recargar: () => void; children: React.ReactNode
}) {
  const avisos = useAvisos()
  const { confirmar, dialogo } = useConfirmar()
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  useAvisoSinGuardar(hayCambios)

  function salir() {
    if (ocupado) return
    if (hayCambios) confirmar({ titulo: "¿Descartar lo que escribió?", descripcion: "Tiene cambios sin guardar.", accion: "Descartar", peligro: true, alConfirmar: cerrar })
    else cerrar()
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    setError("")
    setOcupado(true)
    try {
      await guardar()
      avisos.exito(exito)
      cerrar()
      recargar()
    } catch (ex) {
      setError(errorAlGuardar(ex))
      if (listaVieja(ex)) recargar()
    } finally { setOcupado(false) }
  }

  return (
    <>
      <Dialog open onOpenChange={(abierto) => { if (!abierto) salir() }}>
        <DialogContent aria-describedby={undefined}>
          <DialogHeader><DialogTitle>{titulo}</DialogTitle></DialogHeader>
          <form onSubmit={enviar} className="grid grid-cols-1 gap-4">
            {children}
            {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm wrap-anywhere text-[#b3261e]">{error}</p>}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={salir} disabled={ocupado}>Cancelar</Button>
              <Button type="submit" variant="acento" disabled={ocupado || !hayCambios}>{ocupado ? "Guardando…" : "Guardar"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
      {dialogo}
    </>
  )
}

/** Con `festivo` lo corrige; con null agrega uno. La API decide qué fechas se aceptan. */
function Formulario({ festivo, cerrar, recargar }: { festivo: Festivo | null; cerrar: () => void; recargar: () => void }) {
  const [fecha, setFecha] = useState(festivo?.fecha ?? "")
  const [nombre, setNombre] = useState(festivo?.nombre ?? "")
  return (
    <DialogoFormulario titulo={festivo ? "Editar festivo" : "Agregar festivo"} exito={festivo ? "Festivo actualizado." : "Festivo agregado."}
      hayCambios={fecha !== (festivo?.fecha ?? "") || nombre !== (festivo?.nombre ?? "")} cerrar={cerrar} recargar={recargar}
      guardar={() => {
        const cuerpo = { fecha, nombre: nombre.trim() }
        return festivo ? api("PUT", `/api/festivos/${festivo.fecha}`, cuerpo) : api("POST", "/api/festivos", cuerpo)
      }}>
      <div className="grid gap-1.5"><Label htmlFor="festivo-fecha">Fecha</Label>
        <Input id="festivo-fecha" type="date" required value={fecha} onChange={(e) => setFecha(e.target.value)} /></div>
      <div className="grid gap-1.5"><Label htmlFor="festivo-nombre">Nombre</Label>
        <Input id="festivo-nombre" required minLength={3} maxLength={80} autoComplete="off" value={nombre} onChange={(e) => setNombre(e.target.value)} /></div>
    </DialogoFormulario>
  )
}

const COLUMNAS: Columna<Festivo>[] = [
  { titulo: "Fecha", anchoMovil: true, celda: (f) => <time dateTime={f.fecha} className="font-semibold text-navy">{diaLargo(f.fecha)}</time> },
  { titulo: "Nombre", anchoMovil: true, celda: (f) => <span className="wrap-anywhere">{f.nombre}</span> },
]

export function PestanaFestivos({ r }: { r: Recurso<Festivos> }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const [abierto, setAbierto] = useState<Festivo | "nuevo" | null>(null)
  const datos = ("datos" in r && r.datos) || null
  const siguientes = datos ? proximos(datos.festivos, datos.hoy) : []
  const anteriores = datos ? pasados(datos.festivos, datos.hoy) : []

  const eliminar = (f: Festivo) => confirmar({
    titulo: `¿Eliminar ${f.nombre}?`, descripcion: `El ${diaLargo(f.fecha)} volverá a ser un día de atención normal.`, accion: "Eliminar", peligro: true,
    alConfirmar: async () => {
      try {
        await api("DELETE", `/api/festivos/${f.fecha}`)
        avisos.exito("Festivo eliminado.")
        r.recargar()
      } catch (e) {
        manejar(e)
        if (listaVieja(e)) r.recargar()
      }
    },
  })

  return (
    <div className="grid grid-cols-1 gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-[70ch] text-sm text-muted-foreground">En estos días el agente de WhatsApp no promete llamadas y el indicador de horas hábiles no los cuenta. El sábado y el domingo ya siguen el horario normal.</p>
        <Button variant="acento" onClick={() => setAbierto("nuevo")}>Agregar festivo</Button>
      </div>
      {datos?.sin_cargar && <p role="note" className="rounded-xl bg-[#fff5d9] px-4 py-3 text-sm text-[#8a5d00]"><b>Faltan los festivos de {datos.sin_cargar}.</b> Sin ellos, el agente prometerá llamadas en esos días.</p>}
      {r.estado === "cargando" && !datos && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {datos && !siguientes.length && <EstadoVacio titulo="No hay festivos próximos" />}
      {siguientes.length > 0 && (
        <TablaDatos titulo="Próximos festivos" filas={siguientes} clave={(f) => f.fecha} columnas={[...COLUMNAS,
          { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (f) => !!f.editable && (
            <span className="flex gap-2">
              <Button size="sm" variant="outline" aria-label={`Editar ${f.nombre}, ${diaLargo(f.fecha)}`} onClick={() => setAbierto(f)}>Editar</Button>
              <Button size="sm" variant="outline" aria-label={`Eliminar ${f.nombre}, ${diaLargo(f.fecha)}`} onClick={() => eliminar(f)}>Eliminar</Button>
            </span>
          ) },
        ]} />
      )}
      {anteriores.length > 0 && (
        <details>
          <summary className="w-fit cursor-pointer rounded-lg py-2 text-sm font-semibold text-navy">Festivos anteriores ({anteriores.length})</summary>
          <div className="mt-2"><TablaDatos titulo="Festivos anteriores" filas={anteriores} clave={(f) => f.fecha} columnas={COLUMNAS} /></div>
        </details>
      )}
      {abierto && <Formulario festivo={abierto === "nuevo" ? null : abierto} cerrar={() => setAbierto(null)} recargar={r.recargar} />}
      {dialogo}
    </div>
  )
}
