"use client"

import Image from "next/image"
import Link from "next/link"
import { useCallback, useRef, useState } from "react"

import { useAvisos } from "@/components/avisos"
import { CargandoTabla, EstadoError } from "@/components/estados"
import { Fotos } from "@/components/fotos"
import { Insignia } from "@/components/insignia"
import { mensajeDe, useRecurso } from "@/components/recurso"
import { useAvisoSinGuardar } from "@/components/sin-guardar"
import {
  AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { api, ApiError, pesos } from "@/lib/api"
import { ErrorFoto, MAX_FOTOS, subirFoto, type Foto } from "@/lib/fotos"
import { bajoMinimo, delPrecio, precioAutomatico, sobreCosto, sugerirSku, textoMargen } from "@/lib/producto.mjs"
import { cn } from "@/lib/utils"
import type { Vehiculos } from "@/lib/vehiculo"

export type Producto = { sku: string; producto: string; categoria: string; marca: string; precio_cop: number; fotos: number }

// Igual que el cuerpo de POST /api/productos (app/api/productos.py).
type VehiculoApi = { marca: string | null; linea: string | null; anio_desde: number | null; anio_hasta: number | null; motor: string | null; nota: string | null }
type Detalle = {
  sku: string; nombre: string; categoria: string; marca: string; referencia_fabricante: string; especificacion: string | null; garantia_meses: number
  proveedor: string; costo_promedio_cop: number; precio_cop: number; ubicacion: string; stock_minimo: number; tiempo_reposicion_dias: number
  vehiculos: VehiculoApi[]
}
/** Los campos se guardan como se escriben (texto) y se convierten al enviar. `varios`: fila sin marca, para cualquier vehículo. */
type Fila = { id: number; varios: boolean } & Record<keyof VehiculoApi, string>
type Datos = Record<Exclude<keyof Detalle, "vehiculos">, string> & { otroProveedor: boolean; vehiculos: Fila[] }
type Elegida = { id: number; archivo: File; vista: string; error: string }
type Falla = { campo?: string; texto: string }

const CATEGORIAS = ["Frenos", "Motor", "Suspensión", "Eléctrico", "Refrigeración", "Filtros"]
const OTRO = "__otro__"
const MAX_VEHICULOS = 50
const ETIQUETAS: Record<string, string> = {
  sku: "SKU", nombre: "Nombre", categoria: "Categoría", marca: "Marca", referencia_fabricante: "Referencia del fabricante",
  especificacion: "Especificación (opcional)", garantia_meses: "Garantía (meses)", proveedor: "Proveedor",
  costo_promedio_cop: "Costo promedio, IVA incluido ($)", precio_cop: "Precio de lista, IVA incluido ($)",
  ubicacion: "Ubicación", stock_minimo: "Stock mínimo", tiempo_reposicion_dias: "Días de reposición", vehiculos: "Vehículos",
}
const ETIQUETAS_VEHICULO: Record<string, string> = {
  marca: "Marca", linea: "Línea", anio_desde: "Año desde", anio_hasta: "Año hasta", motor: "Motor (opcional)", nota: "Nota (opcional)",
}
/** Mínimo de letras sin contar espacios: el navegador los cuenta y la API los quita. */
const MINIMOS = { nombre: 3, marca: 2, referencia_fabricante: 2, proveedor: 2, ubicacion: 2 } as const

const filaVacia = (id: number, varios = false): Fila => ({ id, varios, marca: "", linea: "", anio_desde: "", anio_hasta: "", motor: "", nota: "" })
const NUEVO: Datos = {
  sku: "", nombre: "", categoria: "", marca: "", referencia_fabricante: "", especificacion: "", garantia_meses: "", proveedor: "", otroProveedor: false,
  costo_promedio_cop: "", precio_cop: "", ubicacion: "", stock_minimo: "", tiempo_reposicion_dias: "", vehiculos: [filaVacia(0)],
}
const texto = (v: string | number | null) => (v === null ? "" : String(v))
const aDatos = (d: Detalle): Datos => ({
  sku: d.sku, nombre: d.nombre, categoria: d.categoria, marca: d.marca, referencia_fabricante: d.referencia_fabricante, especificacion: texto(d.especificacion),
  garantia_meses: texto(d.garantia_meses), proveedor: d.proveedor, otroProveedor: false, costo_promedio_cop: texto(d.costo_promedio_cop),
  precio_cop: texto(d.precio_cop), ubicacion: d.ubicacion, stock_minimo: texto(d.stock_minimo), tiempo_reposicion_dias: texto(d.tiempo_reposicion_dias),
  vehiculos: d.vehiculos.map((v, i) => ({
    id: -i - 1, varios: !v.marca, marca: texto(v.marca), linea: texto(v.linea), anio_desde: texto(v.anio_desde), anio_hasta: texto(v.anio_hasta),
    motor: texto(v.motor), nota: texto(v.nota),
  })),
})
const enfocar = (e: Element | null) => { if (e instanceof HTMLElement) e.focus() }
const entero = (v: string) => (v === "" ? null : Number(v))
const opcional = (v: string) => v.trim() || null
/** Cuerpo del PUT; el POST agrega el SKU y el precio. */
const aCuerpo = (f: Datos) => ({
  nombre: f.nombre.trim(), categoria: f.categoria, marca: f.marca.trim(), referencia_fabricante: f.referencia_fabricante.trim(),
  especificacion: opcional(f.especificacion), garantia_meses: Number(f.garantia_meses), proveedor: f.proveedor.trim(),
  costo_promedio_cop: Number(f.costo_promedio_cop), ubicacion: f.ubicacion.trim(), stock_minimo: Number(f.stock_minimo),
  tiempo_reposicion_dias: Number(f.tiempo_reposicion_dias),
  vehiculos: f.vehiculos.map((v): VehiculoApi => ({
    marca: opcional(v.marca), linea: opcional(v.linea), anio_desde: entero(v.anio_desde), anio_hasta: entero(v.anio_hasta), motor: opcional(v.motor), nota: opcional(v.nota),
  })),
})
const nombreDe = (v: Fila) => (v.varios ? "Varios modelos" : `${v.marca.trim()} ${v.linea.trim()}`.trim())

/** «vehiculos.0.linea» → «Vehículo 1 (Mazda 3) · Línea»: la API nombra los campos por su ruta. */
function lugar(campo: string, f: Datos) {
  const [raiz, i, sub] = campo.split(".")
  const fila = raiz === "vehiculos" && i !== undefined ? f.vehiculos[Number(i)] : undefined
  const etiqueta = fila ? `Vehículo ${Number(i) + 1}${nombreDe(fila) && ` (${nombreDe(fila)})`}${sub ? ` · ${ETIQUETAS_VEHICULO[sub] ?? sub}` : ""}` : ETIQUETAS[raiz]
  return etiqueta?.replace(" (opcional)", "")
}
function fallasDe(e: unknown): Falla[] {
  if (e instanceof ApiError && e.status === 401) return [{ texto: "Su sesión venció. Inicie sesión en otra pestaña y vuelva a guardar: aquí no se pierde lo escrito." }]
  const campos = e instanceof ApiError ? Object.entries(e.campos) : []
  return campos.length ? campos.map(([campo, t]) => ({ campo, texto: t })) : [{ texto: mensajeDe(e) }]
}

type Ayudas = { proveedores: string[]; vehiculos: Vehiculos; margen: { porcentaje: number; del_precio_pct?: number } }
const cargarAyudas = async (): Promise<Ayudas> => {
  const [proveedores, vehiculos, margen] = await Promise.all([
    api<string[]>("GET", "/api/proveedores"), api<Vehiculos>("GET", "/api/catalogo/vehiculos"), api<Ayudas["margen"]>("GET", "/api/margen-minimo"),
  ])
  return { proveedores, vehiculos, margen }
}

function Grupo({ titulo, children, className }: { titulo: string; children: React.ReactNode; className?: string }) {
  return (
    <fieldset className="min-w-0 border-t border-line pt-3">
      <legend className="pr-2 text-sm font-bold text-navy">{titulo}</legend>
      <div className={cn("grid grid-cols-1 gap-4", className)}>{children}</div>
    </fieldset>
  )
}

function Entrada({ id, etiqueta, valor, cambiar, ayuda, invalido, className, ...props }: {
  id: string; etiqueta: string; valor: string; cambiar?: (v: string) => void; ayuda?: React.ReactNode; invalido?: boolean; className?: string
} & Omit<React.ComponentProps<"input">, "id" | "value" | "onChange" | "className">) {
  return (
    <div className={cn("grid min-w-0 content-start gap-1.5", className)}>
      <Label htmlFor={id}>{etiqueta}</Label>
      <Input id={id} value={valor} onChange={cambiar && ((e) => cambiar(e.target.value))} readOnly={!cambiar} autoComplete="off" aria-invalid={invalido || undefined}
        aria-describedby={ayuda ? `${id}-ayuda` : undefined} className={cambiar ? undefined : "bg-muted text-[#4e6072]"} {...props} />
      {ayuda && <div id={`${id}-ayuda`} className="text-xs text-[#5b6b7b]">{ayuda}</div>}
    </div>
  )
}

function FilaVehiculo({ v, n, vehiculos, invalidos, enfocar, cambiar, quitar }: {
  v: Fila; n: number; vehiculos: Vehiculos; invalidos: (string | undefined)[]; enfocar: boolean; cambiar: (c: Partial<Fila>) => void; quitar?: () => void
}) {
  const titulo = nombreDe(v)
  const lineas = vehiculos.find((x) => x.marca.toLowerCase() === v.marca.trim().toLowerCase())?.lineas ?? []
  const entrada = (c: keyof VehiculoApi, props: React.ComponentProps<"input">) => (
    <Entrada id={`v${v.id}-${c}`} etiqueta={ETIQUETAS_VEHICULO[c]} valor={v[c]} cambiar={(t) => cambiar({ [c]: t })} invalido={invalidos.includes(`vehiculos.${n - 1}.${c}`)} {...props} />
  )
  const anio = { type: "number", min: 1950, max: 2030, step: 1, placeholder: "AAAA" }
  return (
    <div role="group" aria-label={`Vehículo ${n}${titulo && `: ${titulo}`}`}
      className={cn("grid min-w-0 gap-3 rounded-xl border border-line p-3", invalidos.includes(`vehiculos.${n - 1}`) && "border-destructive")}>
      <div className="flex flex-wrap items-center gap-2">
        <b className="min-w-0 break-words text-navy">Vehículo {n}{titulo && ` · ${titulo}`}</b>
        {precioAutomatico(v) ? <Insignia tono="ok">Precio automático</Insignia> : <Insignia tono="alerta">Lo confirma un asesor</Insignia>}
        {quitar && <Button type="button" size="sm" variant="ghost" className="ml-auto" onClick={quitar} aria-label={`Quitar ${titulo || `vehículo ${n}`}`}>Quitar</Button>}
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        {!v.varios && <>
          {entrada("marca", { required: true, maxLength: 40, list: "marcas-vehiculo", autoFocus: enfocar, className: "sm:col-span-2" })}
          {entrada("linea", { maxLength: 40, list: `v${v.id}-lineas`, className: "sm:col-span-2" })}
          <datalist id={`v${v.id}-lineas`}>{lineas.map((l) => <option key={l.linea} value={l.linea} />)}</datalist>
          {entrada("anio_desde", { ...anio, required: v.anio_hasta !== "" })}
          {entrada("anio_hasta", { ...anio, min: v.anio_desde || 1950, required: v.anio_desde !== "" })}
          {entrada("motor", { maxLength: 40, className: "sm:col-span-2" })}
        </>}
        {entrada("nota", { maxLength: 120, className: "sm:col-span-4" })}
      </div>
    </div>
  )
}

/** Foto elegida que aún no se ha subido. La vista es una URL data: porque la CSP no permite blob: en img-src. */
function Miniatura({ foto, n, portada, quitar }: { foto: Elegida; n: number; portada: boolean; quitar: () => void }) {
  const [ilegible, setIlegible] = useState(false)
  return (
    <li className="grid w-20 content-start gap-1">
      <span className="relative block size-20 overflow-hidden rounded-lg border border-line bg-muted/50">
        {foto.vista && !ilegible ? <Image src={foto.vista} alt={`Foto ${n}: ${foto.archivo.name}`} fill className="object-cover" onError={() => setIlegible(true)} />
          : <span className="grid size-full place-items-center p-1 text-center text-[10px] break-all text-[#5b6b7b]">{foto.archivo.name.slice(0, 40)}</span>}
        {portada && <span className="absolute inset-x-0 bottom-0 bg-navy text-center text-[11px] font-bold text-white">Portada</span>}
      </span>
      <Button type="button" size="sm" variant="ghost" onClick={quitar} aria-label={`Quitar foto ${n}: ${foto.archivo.name}`}>Quitar</Button>
    </li>
  )
}

/** Fotos ya publicadas. Se cargan aparte: si fallan, los demás campos se pueden guardar. */
function FotosGuardadas({ sku, nombre, alCambiar }: { sku: string; nombre: string; alCambiar: () => void }) {
  const r = useRecurso(useCallback(() => api<Foto[]>("GET", `/api/imagenes?entidad=productos&entidad_id=${sku}`), [sku]))
  return (
    <div className="grid gap-3">
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {r.estado === "cargando" && !r.datos && <p className="text-sm text-muted-foreground">Cargando fotos…</p>}
      {"datos" in r && r.datos && <Fotos entidad="productos" entidadId={sku} nombre={nombre} fotos={r.datos} puedeBorrar alCambiar={() => { r.recargar(); alCambiar() }} />}
    </div>
  )
}

/** Con `sku` edita ese producto; con null lo crea y sube sus fotos. `cerrar` recibe el SKU si se creó aquí. */
export function Formulario({ sku: skuInicial, productos, cerrar, alCambiar }: {
  sku: string | null; productos: Producto[]; cerrar: (creado?: string) => void; alCambiar: () => void
}) {
  const avisos = useAvisos()
  const [sku, setSku] = useState(skuInicial)
  const [f, setF] = useState(NUEVO)
  const [guardado, setGuardado] = useState(NUEVO)
  const [fotos, setFotos] = useState<Elegida[]>([])
  const [avisoFotos, setAvisoFotos] = useState("")
  const [fallas, setFallas] = useState<Falla[]>([])
  const [progreso, setProgreso] = useState("")
  const [version, setVersion] = useState(0)
  const [filaNueva, setFilaNueva] = useState<number | null>(null)
  const [confirmando, setConfirmando] = useState(false)
  const siguienteId = useRef(1)
  const sinRespuesta = useRef(false)
  // Sin un disparador de Radix, al cerrar un diálogo el foco se perdería: se guarda de dónde venía.
  const origen = useRef<Element | null>(null)
  const antesDeConfirmar = useRef<Element | null>(null)
  const pie = useRef<HTMLDivElement>(null)
  const archivos = useRef<HTMLInputElement>(null)
  const grupoFotos = useRef<HTMLDivElement>(null)
  const fotosGuardadas = useRef<HTMLDivElement>(null)
  const agregarVehiculo = useRef<HTMLButtonElement>(null)

  const detalle = useRecurso(useCallback(async () => {
    if (!skuInicial) return true
    const d = aDatos(await api<Detalle>("GET", `/api/productos/${skuInicial}`))
    setF(d)
    setGuardado(d)
    return true
  }, [skuInicial]))
  const ayudas = useRecurso(cargarAyudas)
  const listo = skuInicial === null || detalle.estado === "listo"
  const { proveedores = [], vehiculos = [], margen } = ("datos" in ayudas && ayudas.datos) || {}

  const editando = sku !== null
  const creado = skuInicial === null && sku !== null ? sku : undefined
  const ocupado = progreso !== ""
  const sinGuardar = fotos.length > 0 || JSON.stringify(f) !== JSON.stringify(guardado)
  useAvisoSinGuardar(sinGuardar || ocupado)

  const cambiar = (c: Partial<Datos>) => setF({ ...f, ...c })
  const invalidos = fallas.map((x) => x.campo)
  const costo = Number(f.costo_promedio_cop)
  const precio = Number(f.precio_cop)

  /** `Fotos` no informa cuándo sube un archivo; mientras lo hace, su botón «Agregar foto» está desactivado. */
  function subiendoEnFotos() {
    if (!fotosGuardadas.current?.querySelector("button:disabled")) return false
    avisos.info("Espere a que termine de subir la foto.")
    return true
  }
  function intentarCerrar() {
    if (ocupado || subiendoEnFotos()) return
    if (!sinGuardar) { cerrar(creado); return }
    antesDeConfirmar.current = document.activeElement
    setConfirmando(true)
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
    const resto = f.vehiculos.filter((v) => !v.varios && (!si || Object.entries(v).some(([k, t]) => k !== "id" && k !== "varios" && t)))
    cambiarFilas(si ? [...resto, filaVacia(id, true)] : resto.length ? resto : [filaVacia(id)])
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

  /** Sube en orden y devuelve las que fallaron. Una foto que falla no detiene las demás. */
  async function subir(de: string) {
    const faltan: Elegida[] = []
    for (const [i, foto] of fotos.entries()) {
      setProgreso(`Subiendo foto ${i + 1} de ${fotos.length}…`)
      try { await subirFoto("productos", de, foto.archivo) } catch (e) {
        faltan.push({ ...foto, error: e instanceof ErrorFoto ? e.message : mensajeDe(e) })
      }
    }
    return faltan
  }

  /** Un POST sin respuesta (red caída, error 5xx) pudo crear el producto: antes de repetirlo se comprueba. */
  async function crear(cuerpo: ReturnType<typeof aCuerpo> & { sku: string; precio_cop: number }) {
    const yaExiste = async () => {
      const d = await api<Detalle>("GET", `/api/productos/${cuerpo.sku}`).catch(() => null)
      const valores = (o: Detalle) => JSON.stringify((Object.keys(cuerpo) as (keyof Detalle)[]).map((k) => o[k])).toLowerCase()
      return d !== null && valores(d) === valores(cuerpo)
    }
    if (sinRespuesta.current && await yaExiste()) return
    try { await api("POST", "/api/productos", cuerpo) } catch (e) {
      if (!(e instanceof ApiError) || e.status >= 500) sinRespuesta.current = true
      if (!sinRespuesta.current || !(await yaExiste())) throw e
    }
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    if (ocupado || subiendoEnFotos()) return
    const cortos = Object.entries(MINIMOS).filter(([c, n]) => f[c as keyof typeof MINIMOS].trim().length < n)
    const sinMarca = f.vehiculos.findIndex((v) => !v.varios && !v.marca.trim())
    const previas: Falla[] = cortos.map(([campo, n]) => ({ campo, texto: `Escriba al menos ${n} caracteres.` }))
    if (sinMarca >= 0) previas.push({ campo: `vehiculos.${sinMarca}.marca`, texto: "Escriba la marca del vehículo." })
    pie.current?.focus() // los campos quedan inactivos mientras guarda y aquí sale el resultado
    setFallas(previas)
    if (previas.length) return
    setProgreso("Guardando…")
    const cuerpo = aCuerpo(f)
    try {
      if (editando) await api("PUT", `/api/productos/${sku}`, cuerpo)
      else await crear({ sku: f.sku, ...cuerpo, precio_cop: precio })
    } catch (ex) {
      setFallas(fallasDe(ex))
      setProgreso("")
      return
    }
    // Desde aquí el producto existe: nada de lo que falle vuelve a enviar el POST.
    const faltan = editando ? fotos : await subir(f.sku)
    alCambiar()
    if (editando) avisos.exito(`${sku}: cambios guardados.`)
    if (!faltan.length) { cerrar(creado ?? (editando ? undefined : f.sku)); return }
    setSku(f.sku)
    setGuardado(f)
    setFotos(faltan)
    setProgreso("")
  }

  async function reintentarFotos() {
    if (!sku || ocupado || subiendoEnFotos()) return
    pie.current?.focus()
    const faltan = await subir(sku)
    if (!faltan.length) avisos.exito("Fotos agregadas.")
    setFotos(faltan)
    setVersion(version + 1)
    setProgreso("")
    alCambiar()
  }

  const entrada = (c: Exclude<keyof Detalle, "vehiculos">, props: Partial<React.ComponentProps<typeof Entrada>>) => (
    <Entrada id={c} etiqueta={ETIQUETAS[c]} valor={f[c]} cambiar={(t) => cambiar({ [c]: t })} invalido={invalidos.includes(c)} required {...props} />
  )
  const enteroEntre = (min: number, max: number) => ({ type: "number", min, max, step: 1 })
  const miniaturas = fotos.length > 0 && (
    <ul aria-label={editando ? "Fotos que faltan por subir" : "Fotos elegidas"} className="flex flex-wrap gap-2">
      {fotos.map((x, i) => <Miniatura key={x.id} foto={x} n={i + 1} portada={!editando && i === 0} quitar={() => quitarFoto(x.id)} />)}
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
          {!listo && (detalle.estado === "error" ? <EstadoError mensaje={detalle.mensaje} reintentar={detalle.recargar} /> : <CargandoTabla />)}
          {listo && <>
            {ayudas.estado === "error" && (
              <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-[#8a5d00]">
                <span className="flex-1">No se cargaron los proveedores, las sugerencias ni el margen. Puede llenar el formulario sin ellos.</span>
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
                {entrada("nombre", { maxLength: 80, className: "sm:col-span-2", ayuda: "Sin precios ni cifras grandes: páselas a la especificación." })}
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
                    ? <span className="font-semibold text-[#b3261e]">Está bajo el margen mínimo: {textoMargen(margen)}. Así no se puede guardar.</span>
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
                  <span className="flex items-start gap-2"><Checkbox id="varios" checked={f.vehiculos.some((v) => v.varios)} onCheckedChange={(v) => alternarVarios(v === true)} />
                    <Label htmlFor="varios" className="leading-snug font-normal">Sirve para varios modelos: lo confirma un asesor</Label></span>
                </div>
              </Grupo>
            </form>

            {/* Fuera del <form>: los botones de Fotos no tienen type y lo enviarían. */}
            <Grupo titulo="Fotos">
              <div ref={grupoFotos} role="group" aria-label="Fotos del producto" tabIndex={-1} className="grid gap-3 rounded-lg outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
                <p className="text-xs text-[#5b6b7b]">Opcional, hasta {MAX_FOTOS}. La primera es la portada.</p>
                {editando && <div ref={fotosGuardadas}><FotosGuardadas key={version} sku={sku} nombre={f.nombre} alCambiar={alCambiar} /></div>}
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
          {editando && fotos.length > 0 && !ocupado && (
            <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-[#8a5d00]">
              <span className="min-w-0 flex-1 basis-60"><b>{sku} ya está creado.</b> {fotos.length === 1 ? "Falta 1 foto" : `Faltan ${fotos.length} fotos`} por subir. {[...new Set(fotos.map((x) => x.error))].join(" ")}</span>
              <Button type="button" size="sm" variant="outline" onClick={reintentarFotos}>{fotos.length === 1 ? "Reintentar la foto" : `Reintentar las ${fotos.length} fotos`}</Button>
            </div>
          )}
          <div className="flex flex-wrap items-center justify-end gap-2">
            <p aria-live="polite" className="mr-auto text-sm font-semibold text-navy">{progreso}</p>
            <Button type="button" variant="ghost" onClick={intentarCerrar} disabled={ocupado}>{editando ? "Cerrar" : "Cancelar"}</Button>
            {listo && <Button type="submit" form="form-producto" variant="acento" disabled={ocupado}>{editando ? "Guardar" : "Crear producto"}</Button>}
          </div>
        </div>
        {/* No usa useConfirmar: al cancelar, el foco tiene que volver al campo donde estaba. */}
        <AlertDialog open={confirmando} onOpenChange={setConfirmando}>
          <AlertDialogContent onCloseAutoFocus={(e) => { e.preventDefault(); enfocar(antesDeConfirmar.current) }}>
            <AlertDialogHeader>
              <AlertDialogTitle>¿Cerrar sin guardar?</AlertDialogTitle>
              <AlertDialogDescription>{editando && fotos.length > 0 ? `${sku} ya está creado. Se pierden las fotos que faltan por subir y los cambios sin guardar.`
                : editando ? "Se pierden los cambios sin guardar." : "Se pierden los datos escritos y las fotos elegidas."}</AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Cancelar</AlertDialogCancel>
              <Button type="button" variant="destructive" onClick={() => cerrar(creado)}>Cerrar sin guardar</Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </DialogContent>
    </Dialog>
  )
}
