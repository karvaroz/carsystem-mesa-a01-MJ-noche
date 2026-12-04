"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useSearchParams } from "next/navigation"
import Image from "next/image"
import { Suspense, useCallback, useEffect, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTarjetas, EstadoError, EstadoVacio } from "@/components/estados"
import { Portada } from "@/components/fotos"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Button, buttonVariants } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ApiError, pesos, type Ficha } from "@/lib/api"
import { agregar, limitar, MAX_ITEMS, MAX_UNIDADES, pasaDelTope, recordarCampana, useCesta } from "@/lib/cotizacion"

const PASOS: DriveStep[] = [
  { element: "#cantidad", popover: { title: "Cuántas unidades", description: "Elija la cantidad y pulse «Agregar a la cotización»." } },
  { element: "#contenido [aria-labelledby=\"compat\"]", popover: { title: "¿Le sirve a su vehículo?", description: "Vehículos compatibles. Si dice que un asesor lo confirma, pida la cotización y se lo revisan." } },
  { element: "#contenido [aria-labelledby=\"datos\"]", popover: { title: "Datos del repuesto", description: "Especificación, garantía y referencia del fabricante." } },
  { element: "#boton-cotizacion", popover: { title: "Pida el precio", description: "Aquí está su cotización con lo que ha agregado." } },
]

const NO_EXISTE = "no_existe" as const

function Ilustracion() {
  return (
    <svg viewBox="0 0 120 90" fill="none" aria-hidden="true" className="h-[130px] w-[160px] opacity-90">
      <path d="M18 34 29 20h54l14 14 7 7v29H16V41l2-7Z" fill="#c8d5e0" stroke="#7c91a4" strokeWidth="2.5" />
      <rect x="26" y="45" width="68" height="22" rx="5" fill="#d9e3eb" stroke="#9aabba" strokeWidth="2" />
      <path d="M42 50h36M42 56h36M42 62h25" stroke="#9aabba" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="26" cy="72" r="6" fill="#8799aa" />
      <circle cx="94" cy="72" r="6" fill="#8799aa" />
    </svg>
  )
}

function anios(desde: number | null, hasta: number | null) {
  if (desde != null && hasta != null) return desde === hasta ? String(desde) : `${desde}–${hasta}`
  if (desde != null) return `desde ${desde}`
  if (hasta != null) return `hasta ${hasta}`
  return ""
}

function Contenido() {
  const params = useSearchParams()
  const sku = params.get("sku") ?? ""
  const campana = params.get("c")
  useEffect(() => { if (campana) recordarCampana(campana) }, [campana])

  // El vehículo y la campaña pasan de la ficha a la cotización. El catálogo los recupera de la dirección para repetir la búsqueda.
  const conservar = new URLSearchParams()
  for (const k of ["marca", "linea", "anio", "c"]) if (params.get(k)) conservar.set(k, params.get(k)!)
  const hacia = (ruta: string) => ruta + (conservar.size ? "?" + conservar : "")

  // El 404 se separa de los demás errores: useRecurso solo informa un mensaje.
  const cargar = useCallback(async (): Promise<Ficha | typeof NO_EXISTE> => {
    if (!sku) return NO_EXISTE
    try {
      const f = await api<Ficha>("GET", "/api/catalogo/" + encodeURIComponent(sku))
      // /api/catalogo/vehiculos responde 200 con una lista: solo vale la ficha del SKU pedido.
      return f && !Array.isArray(f) && f.sku === sku ? f : NO_EXISTE
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return NO_EXISTE
      throw e
    }
  }, [sku])
  const recurso = useRecurso(cargar)

  const [cantidad, setCantidad] = useState("1")
  const cesta = useCesta()
  type Resultado = { tipo: "agregado" | "sumado" | "lleno"; total: number; tope: boolean; n: number }
  // Lo último que el cliente tecleó: el campo se reescribe al salir de él, antes del clic, y el número original se perdería.
  const [tecleada, setTecleada] = useState<number | null>(null)
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [elegida, setElegida] = useState("")
  const [avisoN, setAvisoN] = useState(0)
  const [rotas, setRotas] = useState<string[]>([])

  const migas = [{ texto: "Catálogo", href: hacia("/") }]
  if (recurso.estado === "cargando") {
    return <Pagina titulo="Repuesto" migas={[...migas, { texto: "Repuesto" }]}><CargandoTarjetas /></Pagina>
  }
  if (recurso.estado === "error" || recurso.estado === "sin_permiso") {
    return (
      <Pagina titulo="Repuesto" migas={[...migas, { texto: "Repuesto" }]}>
        <EstadoError mensaje={recurso.estado === "error" ? recurso.mensaje : "No tiene permiso para ver esta información."} reintentar={recurso.estado === "error" ? recurso.recargar : undefined} />
      </Pagina>
    )
  }
  if (recurso.datos === NO_EXISTE) {
    return (
      <Pagina titulo="Referencia no encontrada" migas={[...migas, { texto: "No encontrada" }]}>
        <EstadoVacio titulo="No encontramos esta referencia" texto="Puede que el enlace haya cambiado. Búsquela en el catálogo o pida ayuda a un asesor."
          accion={<Link href={hacia("/")} className={buttonVariants({ variant: "outline" })}>Volver al catálogo</Link>} />
      </Pagina>
    )
  }

  const f = recurso.datos
  const n = limitar(Number(cantidad))
  const ajustar = (delta: number) => { setCantidad(String(limitar(n + delta))); setTecleada(null); setResultado(null) }
  const sumar = () => {
    const antes = cesta.find((i) => i.sku === f.sku)?.cantidad ?? 0
    const tipo = agregar({ sku: f.sku, producto: f.producto, precio_cop: f.precio_cop }, n)
    setCantidad(String(n))
    setResultado({ tipo, n, total: limitar(antes + n), tope: pasaDelTope(tecleada, antes, n) })
    setTecleada(null)
    setAvisoN((k) => k + 1)
  }
  const fotos = f.fotos ?? []
  const principal = fotos.find((x) => x.url === elegida) ?? fotos[0]
  const ordenadas = principal ? [principal, ...fotos.filter((x) => x !== principal)] : []

  return (
    <Pagina titulo={f.producto} migas={[...migas, { texto: f.producto }]} acciones={<BotonGuia pasos={PASOS} clave="carsystem_guia_repuesto" />}>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="grid min-w-0 content-start gap-3">
          <div className="relative grid h-[260px] place-items-center overflow-hidden rounded-2xl bg-[linear-gradient(145deg,#f5f8fb,#eaf0f5)] sm:h-[340px]">
            <Portada fotos={ordenadas} nombre={f.producto} ilustracion={<Ilustracion />} />
          </div>
          {fotos.length > 1 && (
            <div role="group" aria-label="Fotos del repuesto" className="flex flex-wrap gap-2">
              {fotos.map((x, i) => {
                const rota = rotas.includes(x.url)
                const activa = x === principal
                return (
                  <button key={x.id} type="button" disabled={rota} aria-current={activa ? "true" : undefined}
                    aria-label={rota ? `Foto ${i + 1} de ${fotos.length} no disponible` : `Ver foto ${i + 1} de ${fotos.length}`}
                    onClick={() => setElegida(x.url)}
                    className={`relative size-14 overflow-hidden rounded-lg border bg-white outline-none focus-visible:ring-3 focus-visible:ring-ring/50 disabled:opacity-50 ${activa ? "border-2 border-navy" : "border-line"}`}>
                    {rota
                      ? <span aria-hidden className="grid size-full place-items-center text-xs text-[#5b6b7b]">×</span>
                      : <Image src={x.url} alt="" fill className="object-cover" onError={() => setRotas((r) => [...r, x.url])} />}
                    {activa && <span aria-hidden className="absolute right-0.5 bottom-0.5 grid size-4 place-items-center rounded-full bg-navy text-[10px] leading-none text-white">✓</span>}
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="grid min-w-0 content-start gap-4">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-extrabold tracking-[.7px] text-[#6d7d8d] uppercase">{f.categoria}</span>
            <span className="text-[#6d7d8d]">Ref. {f.sku}</span>
            <Insignia tono={f.disponible ? "ok" : "alerta"}>{f.disponible ? "Disponible" : "Bajo pedido"}</Insignia>
          </div>
          {f.marca_repuesto && <p className="text-sm text-[#4e6072]">Marca: {f.marca_repuesto}</p>}
          <p className="text-3xl font-extrabold tracking-tight text-navy">
            {pesos(f.precio_cop)}
            <small className="block text-xs font-medium tracking-normal text-[#6d7d8d]">Precio de lista, IVA incluido. Los talleres reciben su descuento al cotizar.</small>
          </p>
          {!f.disponible && <p className="rounded-xl bg-[#fff5d9] px-3 py-2 text-sm text-[#7a5300]">Este repuesto es bajo pedido: puede agregarlo y un asesor le responde.</p>}

          <div className="grid gap-2">
            <Label htmlFor="cantidad">Cantidad</Label>
            <div className="flex flex-wrap items-center gap-2">
              <Button type="button" variant="outline" className="size-11 text-lg" aria-label="Quitar una unidad" onClick={() => ajustar(-1)}>–</Button>
              <Input id="cantidad" type="number" inputMode="numeric" min={1} max={MAX_UNIDADES} value={cantidad} className="h-11 w-20 text-center"
                onChange={(e) => { setCantidad(e.target.value); setTecleada(e.target.value === "" ? null : Number(e.target.value)); setResultado(null) }} onBlur={() => setCantidad(String(n))} />
              <Button type="button" variant="outline" className="size-11 text-lg" aria-label="Agregar una unidad" onClick={() => ajustar(1)}>+</Button>
              <Button type="button" variant="acento" className="h-11 px-4" onClick={sumar}>Agregar a la cotización</Button>
            </div>
            <p className="text-xs text-[#6d7d8d]">De 1 a {MAX_UNIDADES} unidades.</p>
          </div>

          <div role="status" aria-live="polite" className="text-sm">
            {resultado?.tipo === "lleno" && <p key={avisoN} className="rounded-xl bg-[#fdecec] px-3 py-2 text-[#b3261e]">Su cotización ya tiene {MAX_ITEMS} referencias, el máximo por solicitud.</p>}
            {resultado && resultado.tipo !== "lleno" && (
              <p key={avisoN} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-ok-bg px-3 py-2 text-ok">
                <span>
                  {resultado.tope
                    ? `Se llegó al máximo de ${MAX_UNIDADES} unidades de esta referencia. Su cotización tiene ${resultado.total}.`
                    : resultado.tipo === "sumado"
                      ? `${resultado.n === 1 ? "Se sumó 1 unidad" : `Se sumaron ${resultado.n} unidades`}. Su cotización tiene ${resultado.total} de esta referencia.`
                      : `Agregado a su cotización: ${resultado.total} ${resultado.total === 1 ? "unidad" : "unidades"}.`}
                </span>
                <Link href={hacia("/solicitud/")} className="font-bold underline">Ver cotización</Link>
              </p>
            )}
          </div>
        </div>
      </div>

      <section aria-labelledby="compat" className="mt-8 rounded-2xl border border-line bg-white p-5">
        <h2 id="compat" className="mb-3 text-lg font-bold text-navy">¿Le sirve a su vehículo?</h2>
        {f.compatibilidades.length === 0 ? (
          <p className="text-sm text-muted-foreground">Un asesor lo confirma.</p>
        ) : (
          <ul className="grid gap-2 text-sm">
            {f.compatibilidades.map((c, i) => {
              const porConfirmar = !c.marca || Boolean(c.requiere_asesor)
              return (
                <li key={i} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-[#edf0f3] pb-2 last:border-0 last:pb-0">
                  <b>{c.marca ? `${c.marca}${c.linea ? " " + c.linea : ""}` : "Varias marcas"}</b>
                  {anios(c.anio_desde, c.anio_hasta) && <span>{anios(c.anio_desde, c.anio_hasta)}</span>}
                  {c.motor && <span className="text-[#4e6072]">Motor {c.motor}</span>}
                  {c.nota && <span className="text-[#4e6072]">{c.nota}</span>}
                  {porConfirmar && <span className="rounded-full bg-[#eaf2f9] px-2 py-0.5 text-xs font-bold text-navy-2">Un asesor lo confirma</span>}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="datos" className="mt-4 rounded-2xl border border-line bg-white p-5">
        <h2 id="datos" className="mb-3 text-lg font-bold text-navy">Datos del repuesto</h2>
        <dl className="grid gap-2 text-sm sm:grid-cols-[180px_minmax(0,1fr)]">
          {f.especificacion && <><dt className="font-semibold">Especificación</dt><dd className="break-words">{f.especificacion}</dd></>}
          {f.garantia_meses > 0 && <><dt className="font-semibold">Garantía</dt><dd>{f.garantia_meses} {f.garantia_meses === 1 ? "mes" : "meses"}</dd></>}
          <dt className="font-semibold">Referencia del fabricante</dt><dd className="break-words">{f.referencia_fabricante}</dd>
        </dl>
      </section>
    </Pagina>
  )
}

export default function Repuesto() {
  return (
    <Suspense fallback={<Pagina titulo="Repuesto"><CargandoTarjetas /></Pagina>}>
      <Contenido />
    </Suspense>
  )
}
