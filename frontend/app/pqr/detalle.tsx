"use client"

import { useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { Insignia } from "@/components/insignia"
import { errorAlGuardar } from "@/components/recurso"
import { useSesion } from "@/components/sesion"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { api, dia, fecha } from "@/lib/api"
import { diasAbierta, nombreResponsable, situacion, type Pqr } from "@/lib/pqr"

import {
  CampoDescripcion, CamposOpcionales, CampoTipo, claseDialogo, Contador, DESCARTAR, ErrorOpciones, esConflicto, MAXIMO, MINIMO, Req, useOpciones,
  type Cambio, type Campos,
} from "./formulario"

type Props = { p: Pqr; cerrar: () => void; guardado: () => void; alConflicto: () => void }

/** React escapa el texto del cliente; nunca se inserta como HTML (SR-12). */
function Dato({ titulo, children, ancho }: { titulo: string; children: React.ReactNode; ancho?: boolean }) {
  return (
    <div className={ancho ? "col-span-2 min-w-0" : "min-w-0"}>
      <dt className="text-[11px] font-extrabold tracking-[.6px] text-[#6d7d8d] uppercase">{titulo}</dt>
      <dd className="wrap-anywhere whitespace-pre-wrap">{children}</dd>
    </div>
  )
}

/** Los datos de la PQR. Mientras se edita, los cuatro que cambian van en los campos y no aquí. */
function Datos({ p, editando }: { p: Pqr; editando: boolean }) {
  const s = situacion(p)
  return (
    <dl className="grid grid-cols-2 gap-x-4 gap-y-3">
      <Dato titulo="Estado"><Insignia tono={s.tono}>{s.texto}</Insignia></Dato>
      <Dato titulo="Fecha">{dia(p.fecha)}{p.dias_abierta !== null && ` · ${diasAbierta(p.dias_abierta)}`}</Dato>
      <Dato titulo="Cliente">{p.cliente} · {p.cliente_id}</Dato>
      <Dato titulo="Canal">{p.canal}</Dato>
      {p.continua_a && <Dato titulo="Continúa a">{p.continua_a}</Dato>}
      {!p.historica && <Dato titulo="Venta">{p.venta ?? (p.solicitud_id !== null ? `#${p.solicitud_id}` : "Sin venta")}</Dato>}
      {!editando && <>
        <Dato titulo="Tipo">{p.tipo}</Dato>
        <Dato titulo="Producto">{p.sku ? [p.sku, p.producto].filter(Boolean).join(" · ") : "Sin producto"}</Dato>
        <Dato titulo="Responsable">{nombreResponsable(p)}</Dato>
        <Dato titulo="Descripción" ancho>{p.descripcion}</Dato>
      </>}
      {p.respuesta && <Dato titulo={p.estado === "Cerrada" ? "Respuesta" : "Respuesta anterior"} ancho>{p.respuesta}</Dato>}
      {/* El expediente no guardó la venta ni quién cerró cada histórica, ni cuándo. */}
      {p.cerrada_por && <Dato titulo="Cerrada por">{p.cerrada_por}</Dato>}
      {p.cerrada_en && <Dato titulo="Cierre">{fecha(p.cerrada_en)}</Dato>}
    </dl>
  )
}

/** Guardar cambios y cerrar una PQR abierta. */
function Abierta({ p, cambio, salir, ocupado, enviar }: {
  p: Pqr; cambio: (hay: boolean) => void; salir: () => void; ocupado: boolean
  enviar: (metodo: "PATCH" | "POST", ruta: string, cuerpo: unknown, hecho: string) => Promise<void>
}) {
  const [inicial] = useState<Campos>({ tipo: p.tipo, descripcion: p.descripcion, sku: p.sku ?? "", responsable: p.responsable_id ?? "" })
  const [f, setF] = useState(inicial)
  const [respuesta, setRespuesta] = useState(p.respuesta ?? "")
  const [cerrando, setCerrando] = useState(false)
  const [falta, setFalta] = useState("")
  const o = useOpciones(null)
  const editada = (x: Campos) => JSON.stringify(x) !== JSON.stringify(inicial)
  const avisar = (x: Campos, r: string) => cambio(editada(x) || r !== (p.respuesta ?? ""))
  const set = (k: keyof Campos) => (e: Cambio) => { const x = { ...f, [k]: e.target.value }; setF(x); avisar(x, respuesta) }

  function guardar(e: React.FormEvent) {
    e.preventDefault()
    const corta = f.descripcion.trim().length < MINIMO
    setFalta(corta ? `Escriba la descripción, de al menos ${MINIMO} caracteres.` : "")
    if (!corta) void enviar("PATCH", "", { tipo: f.tipo, sku: f.sku || null, descripcion: f.descripcion.trim(), responsable: f.responsable || null }, "actualizada")
  }
  function cerrarPqr(e: React.FormEvent) {
    e.preventDefault()
    const corta = respuesta.trim().length < MINIMO
    setFalta(corta ? `Escriba la respuesta que se le dio al cliente, de al menos ${MINIMO} caracteres.` : "")
    if (!corta) void enviar("POST", "/cerrar", { respuesta: respuesta.trim() }, "cerrada")
  }
  function pedirRespuesta() {
    // Cerrar no guarda los campos: sin esto, lo corregido se perdería sin aviso.
    if (editada(f)) { setFalta("Guarde los cambios antes de cerrar la PQR."); return }
    setFalta("")
    setCerrando(true)
  }
  const aviso = falta && <p role="alert" className="text-sm text-destructive">{falta}</p>

  // Las claves evitan que React convierta el botón pulsado en el de enviar.
  if (cerrando) return (
    <form key="cerrar" onSubmit={cerrarPqr} noValidate className="grid grid-cols-1 gap-4">
      <Datos p={p} editando={false} />
      <div className="grid gap-1.5"><Label htmlFor="pqr-respuesta">Respuesta que se le dio al cliente<Req /></Label>
        <Textarea id="pqr-respuesta" rows={3} required autoFocus maxLength={MAXIMO} aria-describedby="pqr-respuesta-contador" value={respuesta}
          onChange={(e) => { setRespuesta(e.target.value); avisar(f, e.target.value) }} />
        <Contador id="pqr-respuesta-contador" texto={respuesta} /></div>
      {aviso}
      <DialogFooter>
        <Button type="button" variant="outline" disabled={ocupado} onClick={() => { setFalta(""); setCerrando(false) }}>Volver</Button>
        <Button type="submit" variant="acento" disabled={ocupado}>{ocupado ? "Guardando…" : "Cerrar PQR"}</Button>
      </DialogFooter>
    </form>
  )
  return (
    <form key="editar" onSubmit={guardar} noValidate className="grid grid-cols-1 gap-4">
      <Datos p={p} editando />
      <CampoTipo valor={f.tipo} cambiar={set("tipo")} />
      <CampoDescripcion valor={f.descripcion} cambiar={set("descripcion")} />
      <CamposOpcionales f={f} cambiar={set} base={p} productos={o.productos} responsables={o.responsables} />
      <ErrorOpciones error={o.error} reintentar={o.reintentar} />
      {aviso}
      <DialogFooter>
        <Button type="button" variant="ghost" disabled={ocupado} onClick={salir}>Cancelar</Button>
        <Button type="button" variant="outline" disabled={ocupado} onClick={pedirRespuesta}>Cerrar PQR</Button>
        <Button type="submit" variant="acento" disabled={ocupado || !editada(f)}>{ocupado ? "Guardando…" : "Guardar cambios"}</Button>
      </DialogFooter>
    </form>
  )
}

/** Ver, corregir, cerrar y reabrir una PQR. La API verifica el rol y el estado. */
export function DetallePqr({ p, cerrar, guardado, alConflicto }: Props) {
  const avisos = useAvisos()
  const { usuario } = useSesion()
  const { confirmar, dialogo } = useConfirmar()
  const [hayCambios, setHayCambios] = useState(false)
  const [error, setError] = useState("")
  const [ocupado, setOcupado] = useState(false)
  useAvisoSinGuardar(hayCambios)

  function salir() {
    if (ocupado) return
    if (hayCambios) confirmar({ ...DESCARTAR, alConfirmar: cerrar })
    else cerrar()
  }

  async function enviar(metodo: "PATCH" | "POST", ruta: string, cuerpo: unknown, hecho: string) {
    setError("")
    setOcupado(true)
    try {
      const r = await api<{ codigo: string }>(metodo, `/api/pqr/${p.id}${ruta}`, cuerpo)
      avisos.exito(`${r.codigo} ${hecho}.`)
      guardado()
    } catch (ex) {
      setError(errorAlGuardar(ex))
      if (esConflicto(ex)) alConflicto()
    } finally { setOcupado(false) }
  }

  const editable = !p.historica && p.estado === "Abierta"
  return (
    <>
      <Dialog open onOpenChange={(abierto) => { if (!abierto) salir() }}>
        <DialogContent className={claseDialogo}>
          <DialogHeader>
            <DialogTitle>{p.codigo}</DialogTitle>
            <DialogDescription>{p.historica ? "Es del expediente de julio a septiembre y no se edita." : `${p.tipo} de ${p.cliente}`}</DialogDescription>
          </DialogHeader>
          {error && <p role="alert" className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e]">{error}</p>}
          {editable ? <Abierta p={p} cambio={setHayCambios} salir={salir} ocupado={ocupado} enviar={enviar} /> : <>
            <Datos p={p} editando={false} />
            {!p.historica && usuario?.rol === "gerencia" && (
              <DialogFooter>
                <Button variant="outline" disabled={ocupado} onClick={() => confirmar({
                  titulo: `¿Reabrir ${p.codigo}?`, descripcion: "Vuelve a la lista de abiertas y conserva la respuesta anterior.", accion: "Reabrir",
                  alConfirmar: () => enviar("POST", "/reabrir", undefined, "reabierta"),
                })}>Reabrir</Button>
              </DialogFooter>
            )}
          </>}
        </DialogContent>
      </Dialog>
      {dialogo}
    </>
  )
}
