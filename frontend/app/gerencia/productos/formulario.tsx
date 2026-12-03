"use client"

import Link from "next/link"
import { useCallback, useRef, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { CargandoTabla, EstadoError } from "@/components/estados"
import { Fotos } from "@/components/fotos"
import { mensajeDe, useManejarError, useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, ApiError, pesos } from "@/lib/api"
import {
  aCuerpo, aCuerpoNuevo, aDatos, avisoDeIntento, crearUnaVez, ErrorAlta, ETIQUETAS, fallasPrevias, filaVacia, lugar, MAX_VEHICULOS, NUEVO, subirEnOrden,
  tieneDatos, trasIntento, type Datos, type Detalle, type Falla, type Fila, type Intento,
} from "@/lib/formulario-producto"
import { ErrorFoto, MAX_FOTOS, subirFoto, type Foto } from "@/lib/fotos"
import { bajoMinimo, delPrecio, sobreCosto, sugerirSku, textoMargen } from "@/lib/producto.mjs"
import { cn } from "@/lib/utils"
import type { Vehiculos } from "@/lib/vehiculo"

import { Entrada, FilaVehiculo, Grupo, Miniatura, type Elegida } from "./partes"

export type Producto = { sku: string; producto: string; categoria: string; marca: string; precio_cop: number; fotos: number }

const CATEGORIAS = ["Frenos", "Motor", "Suspensión", "Eléctrico", "Refrigeración", "Filtros"]
const OTRO = "__otro__"
const SESION = "Su sesión venció. Inicie sesión en otra pestaña e intente de nuevo: aquí no se pierde lo escrito."
const SIN_PERMISO = "No tiene permiso para esta acción."

const enfocar = (e: Element | null) => { if (e instanceof HTMLElement) e.focus() }
const esSesion = (e: unknown) => e instanceof ApiError && e.status === 401
/** useRecurso va a iniciar sesión con un 401 y se perdería lo escrito: aquí llega como un error con su mensaje. */
const sinRedirigir = <T,>(p: Promise<T>) => p.catch((e) => { throw esSesion(e) ? new ApiError(SESION, 0) : e })
const pedirFotos = (sku: string) => api<Foto[]>("GET", `/api/imagenes?entidad=productos&entidad_id=${sku}`)
const ALTA = { leer: (sku: string) => api<Detalle>("GET", `/api/productos/${sku}`), crear: (c: Detalle) => api("POST", "/api/productos", c) }

function fallasDe(e: unknown): Falla[] {
  if (e instanceof ErrorAlta) return [{ texto: e.message }, ...(esSesion(e.causa) ? [{ texto: SESION }] : [])]
  if (esSesion(e)) return [{ texto: SESION }]
  const campos = e instanceof ApiError ? Object.entries(e.campos) : []
  return campos.length ? campos.map(([campo, t]) => ({ campo, texto: t })) : [{ texto: mensajeDe(e) }]
}

type Ayudas = { proveedores: string[]; vehiculos: Vehiculos; margen: { porcentaje: number; del_precio_pct?: number } }
const cargarAyudas = () => sinRedirigir(Promise.all([
  api<string[]>("GET", "/api/proveedores"), api<Vehiculos>("GET", "/api/catalogo/vehiculos"), api<Ayudas["margen"]>("GET", "/api/margen-minimo"),
]).then(([proveedores, vehiculos, margen]): Ayudas => ({ proveedores, vehiculos, margen })))

/** Confirmación propia y no useConfirmar: el foco vuelve al campo donde estaba y el botón de cancelar dice qué pasa. */
type Pregunta = { titulo: string; texto: string; accion: string; seguir: string; hacer: () => void }

/** Con `sku` edita ese producto; con null lo crea y sube sus fotos. `cerrar` recibe el SKU si se creó aquí.
 *  La lista se recarga al cerrar: si la sesión venció, recargarla antes llevaría a iniciar sesión y se perdería lo escrito. */
export function Formulario({ sku: skuInicial, productos, cerrar, alCambiar }: {
  sku: string | null; productos: Producto[]; cerrar: (creado?: string) => void; alCambiar: () => void
}) {
  const avisos = useAvisos()
  const manejar = useManejarError()
  const [sku, setSku] = useState(skuInicial)
  const [f, setF] = useState(NUEVO)
  const [guardado, setGuardado] = useState(NUEVO)
  const [fotos, setFotos] = useState<Elegida[]>([])
  const [subioAlguna, setSubioAlguna] = useState(false)
  const [fotosOcupadas, setFotosOcupadas] = useState(false)
  const [avisoFotos, setAvisoFotos] = useState("")
  const [avisoAlta, setAvisoAlta] = useState("")
  const [fallas, setFallas] = useState<Falla[]>([])
  const [progreso, setProgreso] = useState("")
  const [filaNueva, setFilaNueva] = useState<number | null>(null)
  const [pregunta, setPregunta] = useState<Pregunta | null>(null)
  const siguienteId = useRef(1)
  const sinRespuesta = useRef<Intento[]>([])
  const listaCambio = useRef(false)
  // Sin un disparador de Radix, al cerrar un diálogo el foco se perdería: se guarda de dónde venía.
  const origen = useRef<Element | null>(null)
  const antesDePreguntar = useRef<Element | null>(null)
  const pie = useRef<HTMLDivElement>(null)
  const archivos = useRef<HTMLInputElement>(null)
  const grupoFotos = useRef<HTMLDivElement>(null)
  const agregarVehiculo = useRef<HTMLButtonElement>(null)

  const detalle = useRecurso(useCallback(async () => {
    if (!skuInicial) return true
    const d = aDatos(await ALTA.leer(skuInicial))
    setF(d)
    setGuardado(d)
    return true
  }, [skuInicial]))
  const ayudas = useRecurso(cargarAyudas)
  // Aparte del formulario: si fallan, los demás campos se pueden guardar.
  const guardadas = useRecurso(useCallback(async () => (sku ? sinRedirigir(pedirFotos(sku)) : null), [sku]))
  const listo = skuInicial === null || detalle.estado === "listo"
  const { proveedores = [], vehiculos = [], margen } = ("datos" in ayudas && ayudas.datos) || {}
  const publicadas = ("datos" in guardadas && guardadas.datos) || null

  const editando = sku !== null
  const creado = skuInicial === null && sku !== null ? sku : undefined
  const ocupado = progreso !== ""
  const sinGuardar = fotos.length > 0 || JSON.stringify(f) !== JSON.stringify(guardado)
  const sinPortada = guardadas.estado === "listo" && publicadas ? !publicadas.length : !subioAlguna && !publicadas?.length
  useAvisoSinGuardar(sinGuardar || ocupado || fotosOcupadas)

  const cambiar = (c: Partial<Datos>) => setF({ ...f, ...c })
  const invalidos = fallas.map((x) => x.campo)
  const costo = Number(f.costo_promedio_cop)
  const precio = Number(f.precio_cop)
  // Al editar, la API revisa el margen solo si cambia el costo.
  const exigeMargen = !editando || f.costo_promedio_cop !== guardado.costo_promedio_cop
  const varios = f.vehiculos.filter((v) => v.varios)

  function esperarFoto() {
    if (fotosOcupadas) avisos.info("Espere a que termine de subir la foto.")
    return fotosOcupadas
  }
  function preguntar(p: Pregunta) {
    antesDePreguntar.current = document.activeElement
    setPregunta(p)
  }
  function salir(nuevo?: string) {
    if (listaCambio.current) alCambiar()
    cerrar(nuevo)
  }
  function intentarCerrar() {
    if (ocupado || esperarFoto()) return
    if (!sinGuardar) { salir(creado); return }
    const dudoso = !editando && sinRespuesta.current[0]?.cuerpo.sku
    preguntar({
      titulo: "¿Cerrar sin guardar?", accion: "Cerrar sin guardar", seguir: "Seguir editando", hacer: () => salir(creado),
      texto: dudoso ? `No se sabe si ${dudoso} quedó creado: búsquelo en la lista después de cerrar. Se pierden las fotos elegidas.`
        : editando && fotos.length ? `${sku} ya está creado. Se pierden las fotos que faltan por subir y los cambios sin guardar.`
        : editando ? "Se pierden los cambios sin guardar." : "Se pierden los datos escritos y las fotos elegidas.",
    })
  }

  function cambiarCategoria(categoria: string) {
    // La sugerencia sigue a la categoría mientras el SKU sea el sugerido o esté vacío.
    const escrito = f.sku !== "" && f.sku !== sugerirSku(productos, f.categoria)
    cambiar(escrito || editando ? { categoria } : { categoria, sku: sugerirSku(productos, categoria) })
  }
  /** Agregar o quitar filas cambia su número: los errores anteriores señalarían otra. */
  const cambiarFilas = (filas: Fila[]) => { setFallas([]); cambiar({ vehiculos: filas }) }
  const cambiarFila = (id: number, c: Partial<Fila>) => cambiar({ vehiculos: f.vehiculos.map((v) => (v.id === id ? { ...v, ...c } : v)) })
  function agregarFila() {
    const id = siguienteId.current++
    setFilaNueva(id)
    cambiarFilas([...f.vehiculos, filaVacia(id)])
  }
  function alternarVarios(si: boolean) {
    const id = siguienteId.current++
    setFilaNueva(null)
    if (si) { cambiarFilas([...f.vehiculos.filter(tieneDatos), filaVacia(id, true)]); return }
    const resto = f.vehiculos.filter((v) => !v.varios)
    const quitar = () => cambiarFilas(resto.length ? resto : [filaVacia(id)])
    if (!varios.some(tieneDatos)) { quitar(); return }
    const nota = varios.map((v) => v.nota.trim()).filter(Boolean).join("; ")
    preguntar({ titulo: "¿Quitar «Varios modelos»?", texto: nota ? `Se pierde su nota: «${nota}».` : "Se pierden sus datos.", accion: "Quitar", seguir: "Conservar", hacer: quitar })
  }

  function elegirFotos(lista: File[]) {
    const nuevas = lista.slice(0, MAX_FOTOS - fotos.length).map((archivo): Elegida => ({ id: siguienteId.current++, archivo, vista: "", error: "" }))
    const sobran = lista.length - nuevas.length
    setAvisoFotos(sobran ? `Máximo ${MAX_FOTOS} fotos: ${sobran === 1 ? "no se agregó 1" : `no se agregaron ${sobran}`}.` : "")
    setFotos([...fotos, ...nuevas])
    for (const { id, archivo } of nuevas) {
      const lector = new FileReader()
      lector.onload = () => setFotos((l) => l.map((x) => (x.id === id ? { ...x, vista: String(lector.result) } : x)))
      lector.readAsDataURL(archivo)
    }
  }
  function quitarFoto(id: number) {
    grupoFotos.current?.focus() // el botón desaparece: el foco del teclado se queda en las fotos
    setAvisoFotos("")
    setFotos(fotos.filter((x) => x.id !== id))
  }

  /** Sube las fotos elegidas, deja en pantalla las que faltan y devuelve cuántas son. */
  async function subir(de: string, hayPortada: boolean) {
    const faltan = await subirEnOrden(fotos, hayPortada, async (foto, i) => {
      setProgreso(`Subiendo foto ${i + 1} de ${fotos.length}…`)
      await subirFoto("productos", de, foto.archivo)
      setSubioAlguna(true)
    })
    const errores = new Map([...faltan].map(([x, e]) => [x.id, !e || esSesion(e) ? "" : e instanceof ErrorFoto ? e.message : mensajeDe(e)]))
    setFotos((l) => l.filter((x) => errores.has(x.id)).map((x) => ({ ...x, error: errores.get(x.id) ?? "" })))
    if ([...faltan.values()].some(esSesion)) setFallas([{ texto: SESION }])
    listaCambio.current = true
    return faltan.size
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    if (ocupado || esperarFoto()) return
    const previas = fallasPrevias(f)
    pie.current?.focus() // los campos quedan inactivos mientras guarda y aquí sale el resultado
    setFallas(previas)
    if (previas.length) return
    setProgreso("Guardando…")
    const envio: Intento = { cuerpo: aCuerpoNuevo(f), datos: f }
    let hecho = envio
    try {
      if (editando) await api("PUT", `/api/productos/${sku}`, aCuerpo(f))
      else hecho = await crearUnaVez(envio, sinRespuesta.current, ALTA)
    } catch (ex) {
      if (sinRespuesta.current.length) listaCambio.current = true
      setFallas(fallasDe(ex))
      setProgreso("")
      return
    }
    // Desde aquí el producto existe: nada de lo que falle vuelve a enviar el POST.
    listaCambio.current = true
    const aviso = avisoDeIntento(hecho, envio)
    const faltan = editando ? fotos.length : await subir(hecho.datos.sku, false)
    if (editando) avisos.exito(`${sku}: cambios guardados.`)
    if (!faltan && !aviso) { salir(editando ? creado : hecho.datos.sku); return }
    setSku(hecho.datos.sku)
    setF(trasIntento(hecho, f))
    setGuardado(hecho.datos)
    setAvisoAlta(aviso)
    setProgreso("")
  }

  async function reintentarFotos() {
    if (!sku || ocupado || esperarFoto()) return
    pie.current?.focus()
    setFallas([])
    setProgreso("Subiendo fotos…")
    // La lista en pantalla puede estar desactualizada, y de ella depende cuál queda de portada.
    const hayPortada = await pedirFotos(sku).then((l) => l.length > 0, () => !sinPortada)
    if (!(await subir(sku, hayPortada))) avisos.exito("Fotos agregadas.")
    guardadas.recargar()
    setProgreso("")
  }
  function falloEnFotos(e: unknown) {
    if (esSesion(e)) setFallas([{ texto: SESION }])
    else manejar(e)
  }
  function cambiaronFotos() {
    if (fallas.some((x) => x.texto === SESION)) setFallas([])
    listaCambio.current = true
    guardadas.recargar()
  }

  const entrada = (c: Exclude<keyof Detalle, "vehiculos">, props: Partial<React.ComponentProps<typeof Entrada>>) => (
    <Entrada id={c} etiqueta={ETIQUETAS[c]} valor={f[c]} cambiar={(t) => cambiar({ [c]: t })} invalido={invalidos.includes(c)} required {...props} />
  )
  const enteroEntre = (min: number, max: number) => ({ type: "number", min, max, step: 1 })
  const miniaturas = fotos.length > 0 && (
    <ul aria-label={editando ? "Fotos que faltan por subir" : "Fotos elegidas"} className="flex flex-wrap gap-2">
      {fotos.map((x, i) => <Miniatura key={x.id} foto={x} n={i + 1} portada={sinPortada && i === 0} quitar={() => quitarFoto(x.id)} />)}
    </ul>
  )

  return (
    <Dialog open onOpenChange={(o) => { if (!o) intentarCerrar() }}>
      <DialogContent showCloseButton={false} onOpenAutoFocus={() => { origen.current = document.activeElement }}
        onCloseAutoFocus={(e) => { e.preventDefault(); enfocar(origen.current) }}
        className="max-h-[92dvh] grid-cols-1 grid-rows-[auto_minmax(0,1fr)_auto] gap-0 sm:max-w-3xl">
        <DialogHeader className="-mx-4 border-b border-line px-4 pb-3">
          <DialogTitle>{editando ? `Editar ${sku}` : "Nuevo producto"}</DialogTitle>
          <DialogDescription>{editando ? "El cambio queda en la auditoría con su usuario y la hora." : "Sale en el catálogo al crearlo, sin unidades. El SKU no se puede cambiar después."}</DialogDescription>
        </DialogHeader>

        {/* Al dar la vuelta con Tab, Radix enfoca el primer campo sin desplazar: aquí se lleva a la vista. */}
        <div inert={ocupado} onFocus={(e) => e.target.scrollIntoView({ block: "nearest" })}
          className={cn("-mx-4 grid grid-cols-1 content-start gap-5 overflow-y-auto p-4", ocupado && "opacity-60")}>
          {detalle.estado === "error" && <EstadoError mensaje={detalle.mensaje} reintentar={detalle.recargar} />}
          {detalle.estado === "sin_permiso" && <EstadoError mensaje={SIN_PERMISO} reintentar={detalle.recargar} />}
          {!listo && detalle.estado === "cargando" && <CargandoTabla />}
          {listo && <>
            {(ayudas.estado === "error" || ayudas.estado === "sin_permiso") && (
              <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-[#8a5d00]">
                <span className="flex-1">No se cargaron los proveedores, las sugerencias ni el margen. Puede llenar el formulario sin ellos.{ayudas.estado === "error" && ` ${ayudas.mensaje}`}</span>
                <Button type="button" size="sm" variant="outline" onClick={ayudas.recargar}>Reintentar</Button>
              </div>
            )}
            <form id="form-producto" onSubmit={enviar} className="grid grid-cols-1 gap-5">
              <Grupo titulo="Producto" className="sm:grid-cols-2">
                {entrada("sku", editando ? { cambiar: undefined } : {
                  cambiar: (t) => cambiar({ sku: t.toUpperCase() }), maxLength: 6, pattern: "[A-Z]{2}-[0-9]{3}", title: "Dos letras, guion y tres números: FR-103", placeholder: "FR-103",
                  ayuda: "Al elegir la categoría se sugiere el siguiente. Puede cambiarlo.",
                })}
                <div className="grid content-start gap-1.5"><Label htmlFor="categoria">{ETIQUETAS.categoria}</Label>
                  <NativeSelect id="categoria" required className="w-full" value={f.categoria} aria-invalid={invalidos.includes("categoria") || undefined} onChange={(e) => cambiarCategoria(e.target.value)}>
                    <NativeSelectOption value="">Elija una categoría</NativeSelectOption>
                    {CATEGORIAS.map((c) => <NativeSelectOption key={c} value={c}>{c}</NativeSelectOption>)}
                  </NativeSelect></div>
                {entrada("nombre", { maxLength: 80, className: "sm:col-span-2", ayuda: "Sin precios, porcentajes ni cifras grandes: páselos a la especificación." })}
                {entrada("marca", { maxLength: 40 })}
                {entrada("referencia_fabricante", { maxLength: 40 })}
                {entrada("especificacion", { maxLength: 200, required: false, className: "sm:col-span-2" })}
                {entrada("garantia_meses", enteroEntre(0, 120))}
                <div className="grid content-start gap-1.5"><Label htmlFor="proveedor">{ETIQUETAS.proveedor}</Label>
                  <NativeSelect id="proveedor" required className="w-full" value={f.otroProveedor ? OTRO : f.proveedor} aria-invalid={invalidos.includes("proveedor") || undefined}
                    onChange={(e) => cambiar(e.target.value === OTRO ? { otroProveedor: true, proveedor: "" } : { otroProveedor: false, proveedor: e.target.value })}>
                    <NativeSelectOption value="">Elija un proveedor</NativeSelectOption>
                    {!f.otroProveedor && f.proveedor && !proveedores.includes(f.proveedor) && <NativeSelectOption value={f.proveedor}>{f.proveedor}</NativeSelectOption>}
                    {proveedores.map((p) => <NativeSelectOption key={p} value={p}>{p}</NativeSelectOption>)}
                    <NativeSelectOption value={OTRO}>Otro proveedor…</NativeSelectOption>
                  </NativeSelect></div>
                {f.otroProveedor && <Entrada id="otro-proveedor" etiqueta="Nombre del proveedor nuevo" valor={f.proveedor} cambiar={(t) => cambiar({ proveedor: t })} required maxLength={80}
                  invalido={invalidos.includes("proveedor")} ayuda="Use el nombre comercial" className="sm:col-span-2" />}
              </Grupo>

              <Grupo titulo="Precio" className="sm:grid-cols-2">
                {entrada("costo_promedio_cop", { ...enteroEntre(1, 50_000_000), ayuda: "Lo que paga al proveedor por unidad, con IVA" })}
                {entrada("precio_cop", editando ? { cambiar: undefined, etiqueta: "Precio de lista, IVA incluido", valor: pesos(precio),
                  ayuda: <>Se cambia en <Link href="/gerencia/precios/" className="font-semibold text-navy underline">Precios y reglas</Link>.</> } : enteroEntre(1, 50_000_000))}
                <p className="text-sm sm:col-span-2">
                  {costo > 0 && precio > 0 && <>Ganancia: <b>{sobreCosto(precio, costo)} % sobre el costo</b> ({delPrecio(precio, costo)} % del precio). </>}
                  {costo > 0 && precio > 0 && bajoMinimo(precio, costo, margen)
                    ? <span className="font-semibold text-[#b3261e]">Está bajo el margen mínimo: {textoMargen(margen)}.{exigeMargen && " Así no se puede guardar."}</span>
                    : <span className="text-[#5b6b7b]">Margen mínimo: {textoMargen(margen)}.</span>}
                </p>
              </Grupo>

              <Grupo titulo="Inventario" className="sm:grid-cols-3">
                {entrada("ubicacion", { maxLength: 40 })}
                {entrada("stock_minimo", enteroEntre(0, 10_000))}
                {entrada("tiempo_reposicion_dias", enteroEntre(1, 365))}
              </Grupo>

              <Grupo titulo="Vehículos" className="gap-3">
                <p className="text-xs text-[#5b6b7b]">Con marca, línea y los dos años, el cliente recibe el precio automático. Si falta alguno, lo confirma un asesor.</p>
                <datalist id="marcas-vehiculo">{vehiculos.map((v) => <option key={v.marca} value={v.marca} />)}</datalist>
                {f.vehiculos.map((v, i) => (
                  <FilaVehiculo key={v.id} v={v} n={i + 1} vehiculos={vehiculos} invalidos={invalidos} enfocar={v.id === filaNueva} cambiar={(c) => cambiarFila(v.id, c)}
                    quitar={f.vehiculos.length > 1 && !v.varios ? () => {
                      agregarVehiculo.current?.focus() // el botón desaparece: el foco del teclado no se pierde
                      cambiarFilas(f.vehiculos.filter((x) => x.id !== v.id))
                    } : undefined} />
                ))}
                <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
                  <Button ref={agregarVehiculo} type="button" variant="outline" disabled={f.vehiculos.length >= MAX_VEHICULOS} onClick={agregarFila}>Agregar vehículo</Button>
                  <span className="flex items-start gap-2"><Checkbox id="varios" checked={varios.length > 0} disabled={!varios.length && f.vehiculos.length >= MAX_VEHICULOS} onCheckedChange={(v) => alternarVarios(v === true)} />
                    <Label htmlFor="varios" className="leading-snug font-normal">Sirve para varios modelos: lo confirma un asesor</Label></span>
                </div>
              </Grupo>
            </form>

            {/* Fuera del <form>: los botones de Fotos no tienen type y lo enviarían. */}
            <Grupo titulo="Fotos">
              <div ref={grupoFotos} role="group" aria-label="Fotos del producto" tabIndex={-1} className="grid gap-3 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
                <p className="text-xs text-[#5b6b7b]">Opcional, hasta {MAX_FOTOS}. La primera es la portada.</p>
                {editando && guardadas.estado === "error" && <EstadoError mensaje={guardadas.mensaje} reintentar={guardadas.recargar} />}
                {editando && guardadas.estado === "sin_permiso" && <EstadoError mensaje={SIN_PERMISO} reintentar={guardadas.recargar} />}
                {editando && !publicadas && (guardadas.estado === "cargando" || guardadas.estado === "listo") && <p className="text-sm text-muted-foreground">Cargando fotos…</p>}
                {editando && publicadas && <Fotos entidad="productos" entidadId={sku} nombre={f.nombre} fotos={publicadas} puedeBorrar
                  alCambiar={cambiaronFotos} alOcupar={setFotosOcupadas} alFallar={falloEnFotos} />}
                {editando && fotos.length > 0 && <p className="text-sm font-semibold text-navy">Faltan por subir</p>}
                {miniaturas}
                {!editando && <>
                  <input ref={archivos} type="file" accept="image/*" multiple hidden aria-label="Fotos del producto nuevo" onChange={(e) => {
                    const lista = [...(e.target.files ?? [])]
                    e.target.value = "" // permite elegir otra vez el mismo archivo
                    if (lista.length) elegirFotos(lista)
                  }} />
                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="button" variant="outline" disabled={fotos.length >= MAX_FOTOS} onClick={() => archivos.current?.click()}>Agregar foto</Button>
                    <span role="status" className="text-xs text-[#8a5d00]">{avisoFotos}</span>
                  </div>
                </>}
              </div>
            </Grupo>
          </>}
        </div>

        <div ref={pie} tabIndex={-1} role="group" aria-label="Guardar" className="-mx-4 -mb-4 grid gap-3 rounded-b-xl border-t border-line p-4 pt-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50 focus-visible:ring-inset">
          {fallas.length > 0 && (
            <div role="alert" className="grid max-h-32 gap-1 overflow-y-auto text-sm text-destructive">
              {fallas.map((x, i) => { const donde = x.campo && lugar(x.campo, f); return <p key={i}>{donde && <b>{donde}: </b>}{x.texto}</p> })}
            </div>
          )}
          {avisoAlta && !ocupado && <p role="alert" className="rounded-lg bg-[#fff5d9] px-3 py-2 text-[#8a5d00]">{avisoAlta}</p>}
          {editando && fotos.length > 0 && !ocupado && (
            <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-[#8a5d00]">
              <span className="min-w-0 flex-1 basis-60"><b>{sku} ya está creado.</b> {fotos.length === 1 ? "Falta 1 foto" : `Faltan ${fotos.length} fotos`} por subir. {[...new Set(fotos.map((x) => x.error))].filter(Boolean).join(" ")}
                {sinPortada && fotos.length > 1 && " La primera será la portada: reintente, o quítela para usar la siguiente."}</span>
              <Button type="button" size="sm" variant="outline" onClick={reintentarFotos}>{fotos.length === 1 ? "Reintentar la foto" : `Reintentar las ${fotos.length} fotos`}</Button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <p aria-live="polite" className="mr-auto text-sm font-semibold text-navy">{progreso}</p>
            <Button type="button" variant="ghost" onClick={intentarCerrar} disabled={ocupado}>{editando ? "Cerrar" : "Cancelar"}</Button>
            {listo && <Button type="submit" form="form-producto" variant="acento" disabled={ocupado}>{editando ? "Guardar" : "Crear producto"}</Button>}
          </div>
        </div>
        <AlertDialog open={pregunta !== null} onOpenChange={(o) => { if (!o) setPregunta(null) }}>
          <AlertDialogContent onCloseAutoFocus={(e) => { e.preventDefault(); enfocar(antesDePreguntar.current) }}>
            <AlertDialogHeader>
              <AlertDialogTitle>{pregunta?.titulo}</AlertDialogTitle>
              <AlertDialogDescription>{pregunta?.texto}</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>{pregunta?.seguir}</AlertDialogCancel>
              <Button type="button" variant="destructive" onClick={() => { pregunta?.hacer(); setPregunta(null) }}>{pregunta?.accion}</Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </DialogContent>
    </Dialog>
  )
}
