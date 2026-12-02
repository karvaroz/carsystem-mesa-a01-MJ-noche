"use client"

import Image from "next/image"
import { useCallback, useRef, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { useConfirmar } from "@/components/confirmar"
import { EstadoError } from "@/components/estados"
import { useManejarError, useRecurso } from "@/components/recurso"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api } from "@/lib/api"
import { ErrorFoto, MAX_FOTOS, subirFoto, type EntidadFoto, type Foto } from "@/lib/fotos"

/** Foto que avisa si no carga: la URL vence a los 15 minutos. Con una URL nueva vuelve a intentarlo. */
function Imagen({ url, alt, className, alFallar }: { url: string; alt: string; className: string; alFallar?: (url: string) => void }) {
  const [fallida, setFallida] = useState("")
  if (fallida === url) return <span className="grid size-full place-items-center p-1 text-center text-[10px] text-[#5b6b7b]">No se pudo cargar</span>
  return <Image src={url} alt={alt} fill className={className} onError={() => { setFallida(url); alFallar?.(url) }} />
}

/** Fotos en grande. */
function Visor({ fotos, nombre, abierto, cerrar, alFallar }: {
  fotos: Foto[]; nombre: string; abierto: boolean; cerrar: () => void; alFallar?: (url: string) => void
}) {
  return (
    <Dialog open={abierto} onOpenChange={(o) => { if (!o) cerrar() }}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{nombre}</DialogTitle>
          <DialogDescription>{fotos.length === 1 ? "1 foto" : `${fotos.length} fotos`}</DialogDescription>
        </DialogHeader>
        {fotos.map((f, i) => (
          <div key={f.id} className="relative h-[60vh] rounded-lg bg-muted/50">
            <Imagen url={f.url} alt={`${nombre}, foto ${i + 1}`} className="object-contain" alFallar={alFallar} />
          </div>
        ))}
      </DialogContent>
    </Dialog>
  )
}

/** Portada del catálogo. Sin fotos, o si la URL de 15 minutos venció, muestra la ilustración. */
export function Portada({ fotos = [], nombre, ilustracion }: { fotos?: Foto[]; nombre: string; ilustracion: React.ReactNode }) {
  const [abierto, setAbierto] = useState(false)
  const [fallida, setFallida] = useState("")
  const primera = fotos[0]
  if (!primera || fallida === primera.url) return ilustracion
  return (
    <>
      <button type="button" onClick={() => setAbierto(true)} aria-label={`Ver fotos de ${nombre}`} className="absolute inset-0">
        <Image src={primera.url} alt="" fill className="object-cover" onError={() => setFallida(primera.url)} />
      </button>
      <Visor fotos={fotos} nombre={nombre} abierto={abierto} cerrar={() => setAbierto(false)} />
    </>
  )
}

/** Miniaturas con subida y borrado, para el personal. El servidor verifica los permisos. */
export function Fotos({ entidad, entidadId, nombre, fotos = [], puedeBorrar, alCambiar }: {
  entidad: EntidadFoto; entidadId: string; nombre: string; fotos?: Foto[]; puedeBorrar: boolean; alCambiar: () => void
}) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const { confirmar, dialogo } = useConfirmar()
  const entrada = useRef<HTMLInputElement>(null)
  const [subiendo, setSubiendo] = useState(false)
  const [fallida, setFallida] = useState("")
  const [abierto, setAbierto] = useState(false)

  async function subir(archivo: File) {
    setSubiendo(true)
    try {
      await subirFoto(entidad, entidadId, archivo)
      avisos.exito("Foto agregada.")
      alCambiar()
    } catch (e) {
      if (e instanceof ErrorFoto) avisos.error(e.message)
      else manejar(e)
    } finally { setSubiendo(false) }
  }

  const borrar = (f: Foto, n: number) => confirmar({
    titulo: `¿Eliminar la foto ${n}?`, descripcion: "El archivo se borra y no se puede recuperar.", accion: "Eliminar", peligro: true,
    alConfirmar: async () => {
      try { await api("DELETE", `/api/imagenes/${f.id}`); avisos.exito("Foto eliminada."); alCambiar() } catch (e) { manejar(e) }
    },
  })

  return (
    <div className="flex flex-wrap items-start gap-2">
      {fotos.map((f, i) => (
        <div key={f.id} className="grid gap-1">
          <button type="button" onClick={() => setAbierto(true)} aria-label={`Ver foto ${i + 1} de ${nombre}`}
            className="relative size-20 overflow-hidden rounded-lg border border-line bg-muted/50">
            <Imagen url={f.url} alt="" className="object-cover" alFallar={setFallida} />
          </button>
          {puedeBorrar && <Button size="sm" variant="ghost" aria-label={`Eliminar foto ${i + 1} de ${nombre}`} onClick={() => borrar(f, i + 1)}>Eliminar</Button>}
        </div>
      ))}
      <input ref={entrada} type="file" accept="image/*" hidden aria-label={`Foto para ${nombre}`} onChange={(e) => {
        const archivo = e.target.files?.[0]
        e.target.value = "" // permite elegir otra vez el mismo archivo
        if (archivo) void subir(archivo)
      }} />
      {fotos.length < MAX_FOTOS
        ? <Button size="sm" variant="outline" disabled={subiendo} onClick={() => entrada.current?.click()}>{subiendo ? "Subiendo…" : "Agregar foto"}</Button>
        : <p className="text-xs text-[#6d7d8d]">Máximo {MAX_FOTOS} fotos.</p>}
      {/* Pide URL nuevas sin recargar la página: no se pierden borradores ni precios sin guardar. */}
      {fotos.some((f) => f.url === fallida) && <Button size="sm" variant="outline" onClick={alCambiar}>Recargar fotos</Button>}
      <Visor fotos={fotos} nombre={nombre} abierto={abierto} cerrar={() => setAbierto(false)} alFallar={setFallida} />
      {dialogo}
    </div>
  )
}

/** Fotos de un producto, para gerencia. */
export function DialogoFotosProducto({ sku, producto, cerrar }: { sku: string; producto: string; cerrar: () => void }) {
  const cargar = useCallback(() => api<Foto[]>("GET", `/api/imagenes?entidad=productos&entidad_id=${sku}`), [sku])
  const r = useRecurso(cargar)
  return (
    <Dialog open onOpenChange={(o) => { if (!o) cerrar() }}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Fotos de {sku}</DialogTitle>
          <DialogDescription>{producto}. Los clientes las ven en el catálogo; la primera es la portada.</DialogDescription>
        </DialogHeader>
        {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
        {r.estado === "cargando" && !r.datos && <p className="text-sm text-muted-foreground">Cargando fotos…</p>}
        {"datos" in r && r.datos && <Fotos entidad="productos" entidadId={sku} nombre={producto} fotos={r.datos} puedeBorrar alCambiar={r.recargar} />}
      </DialogContent>
    </Dialog>
  )
}
