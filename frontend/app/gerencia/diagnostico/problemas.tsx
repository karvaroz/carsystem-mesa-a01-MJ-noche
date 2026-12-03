"use client"

import { useEffect, useRef, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { DialogoFormulario, listaVieja, type Recurso } from "@/components/dialogo-formulario"
import { CargandoTabla, EstadoError, EstadoVacio } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { useManejarError } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { ANCHO, AreaTexto, exigirTexto } from "@/components/texto-formulario"
import { Button } from "@/components/ui/button"
import { api, fecha } from "@/lib/api"
import { agrupar, textoPendientes, type FiltroProblemas, type Problema } from "@/lib/diagnostico"

const VACIO: Record<FiltroProblemas, string> = { pendientes: "No hay problemas pendientes", resueltos: "Aún no hay problemas resueltos", todos: "No hay problemas de datos" }
const registro = (p: Problema) => p.registro ?? "General"

/** `problema` es el que se veía al abrir: si la lista se recarga, lo escrito no cambia. */
function Formulario({ problema, cerrar, recargar }: { problema: Problema; cerrar: () => void; recargar: () => void }) {
  const [nota, setNota] = useState("")
  return (
    <DialogoFormulario titulo="Marcar resuelto" exito="Problema resuelto." ancho={ANCHO} hayCambios={nota !== ""} cerrar={cerrar} recargar={recargar}
      guardar={async () => {
        exigirTexto("Qué se hizo", nota, 5)
        await api("PATCH", `/api/calidad-datos/${problema.id}`, { resuelto: true, nota: nota.trim() })
      }}>
      <div className="min-w-0 rounded-xl bg-[#f8fafc] px-3 py-2.5 text-sm wrap-anywhere"><b className="block text-navy">{registro(problema)}</b>{problema.detalle}</div>
      <AreaTexto id="problema-nota" etiqueta="Qué se hizo" valor={nota} cambiar={setNota} required minLength={5} maxLength={300} />
    </DialogoFormulario>
  )
}

export function PestanaProblemas({ r }: { r: Recurso<Problema[]> }) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const [filtro, setFiltro] = useState<FiltroProblemas>("pendientes")
  const [abierto, setAbierto] = useState<Problema | null>(null)
  const campoFiltro = useRef<HTMLSelectElement>(null)
  const ultimaRegla = useRef<string | null>(null)
  const todos = ("datos" in r && r.datos) || null
  const grupos = agrupar(todos ?? [], filtro)

  // Al cambiar de estado, la fila puede salir del filtro con el botón que tenía el foco: pasa a su grupo, o al filtro si el grupo también salió.
  useEffect(() => {
    if (abierto || !ultimaRegla.current) return
    const espera = setTimeout(() => {
      if (document.activeElement && document.activeElement !== document.body) return
      (document.getElementById(`regla-${ultimaRegla.current}`) ?? campoFiltro.current)?.focus()
    }, 200) // el diálogo tarda 100 ms en cerrarse y devolver el foco
    return () => clearTimeout(espera)
  }, [todos, abierto])

  const deshacer = (p: Problema) => confirmar({
    titulo: "¿Deshacer la resolución?", descripcion: "Volverá a quedar pendiente y la nota se borrará.", accion: "Deshacer", peligro: true,
    alConfirmar: async () => {
      try {
        await api("PATCH", `/api/calidad-datos/${p.id}`, { resuelto: false, nota: p.nota }) // la que se ve: si otra persona la cambió, no se borra
        avisos.exito("Problema pendiente otra vez.")
        r.recargar()
      } catch (e) {
        manejar(e)
        if (listaVieja(e)) r.recargar()
      }
    },
  })
  function actuar(p: Problema) {
    ultimaRegla.current = p.regla
    if (p.resuelto_en) deshacer(p)
    else setAbierto(p)
  }

  return (
    <div className="grid grid-cols-1 gap-3">
      <p className="max-w-[70ch] text-sm text-muted-foreground">Lo que encontró el diagnóstico en los datos de julio a septiembre. Marcar un problema como resuelto no cambia el dato original.</p>
      <BarraHerramientas resultado={todos ? textoPendientes(todos.filter((p) => !p.resuelto_en).length, todos.length) : undefined}>
        <select ref={campoFiltro} aria-label="Filtrar por estado" value={filtro} onChange={(e) => setFiltro(e.target.value as FiltroProblemas)} className={claseCampo}>
          <option value="pendientes">Pendientes</option>
          <option value="resueltos">Resueltos</option>
          <option value="todos">Todos</option>
        </select>
      </BarraHerramientas>
      {r.estado === "cargando" && !todos && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {todos && !grupos.length && <EstadoVacio titulo={VACIO[filtro]} />}
      {/* La clave es la regla: al recargar, un grupo abierto sigue abierto. */}
      {grupos.map((g) => (
        <details key={g.regla} className="min-w-0 rounded-2xl border border-line bg-white">
          <summary id={`regla-${g.regla}`} className="cursor-pointer rounded-2xl px-4 py-3 text-sm wrap-anywhere text-navy outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy">
            <b className="mr-2 ml-1">{g.titulo}</b>
            {g.pendientes ? <span className="text-[#4e6072]">{textoPendientes(g.pendientes, g.total)}</span> : <Insignia tono="ok">Resuelto</Insignia>}
          </summary>
          <div className="px-3 pb-3">
            <TablaDatos titulo={g.titulo} filas={g.filas} clave={(p) => p.id} columnas={[
              { titulo: "Registro", anchoMovil: true, celda: (p) => <b className="wrap-break-word text-navy">{registro(p)}</b> },
              { titulo: "Detalle", anchoMovil: true, celda: (p) => <span className="block max-w-[70ch] wrap-break-word">{p.detalle}</span> },
              { titulo: "Estado", anchoMovil: true, celda: (p) => p.resuelto_en ? (
                <span className="block max-w-[50ch] wrap-anywhere md:min-w-40">
                  <Insignia tono="ok">Resuelto</Insignia>
                  <span className="mt-1 block">{p.nota}</span>
                  <span className="block text-[11px] text-[#4e6072]">{p.resuelto_por} · <time dateTime={p.resuelto_en}>{fecha(p.resuelto_en)}</time></span>
                </span>
              ) : <Insignia tono="alerta">Pendiente</Insignia> },
              { titulo: "Acción", sinEtiquetaMovil: true, anchoMovil: true, celda: (p) => (
                <Button size="sm" variant="outline" aria-label={`${p.resuelto_en ? "Deshacer" : "Marcar resuelto"}: ${registro(p)}`} onClick={() => actuar(p)}>{p.resuelto_en ? "Deshacer" : "Marcar resuelto"}</Button>
              ) },
            ]} />
          </div>
        </details>
      ))}
      {abierto && <Formulario problema={abierto} cerrar={() => setAbierto(null)} recargar={r.recargar} />}
      {dialogo}
    </div>
  )
}
