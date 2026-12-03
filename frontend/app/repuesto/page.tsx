"use client"

import Link from "next/link"
import { useSearchParams } from "next/navigation"
import { Suspense, useCallback, useEffect, useState } from "react"

import { CargandoTarjetas, EstadoError, EstadoVacio } from "@/components/estados"
import { Portada } from "@/components/fotos"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Button, buttonVariants } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { api, ApiError, pesos, type Ficha } from "@/lib/api"
import { agregar, MAX_ITEMS, MAX_UNIDADES, recordarCampana } from "@/lib/cotizacion"
import { cn } from "@/lib/utils"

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
  return "todos los años"
}

const limitar = (n: number) => Math.max(1, Math.min(MAX_UNIDADES, Math.trunc(n) || 1))

function Contenido() {
  const params = useSearchParams()
  const sku = params.get("sku") ?? ""
  const campana = params.get("c")
  useEffect(() => { if (campana) recordarCampana(campana) }, [campana])

  // Vehículo y campaña viajan de ida y vuelta entre el catálogo, la ficha y la cotización.
  const conservar = new URLSearchParams()
  for (const k of ["marca", "linea", "anio", "c"]) if (params.get(k)) conservar.set(k, params.get(k)!)
  const hacia = (ruta: string) => ruta + (conservar.size ? "?" + conservar : "")

  // El 404 se separa de los demás errores: useRecurso solo informa un mensaje.
  const cargar = useCallback(async (): Promise<Ficha | typeof NO_EXISTE> => {
    if (!sku) return NO_EXISTE
    try {
      return await api<Ficha>("GET", "/api/catalogo/" + encodeURIComponent(sku))
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return NO_EXISTE
      throw e
    }
  }, [sku])
  const recurso = useRecurso(cargar)

  const [cantidad, setCantidad] = useState("1")
  const [resultado, setResultado] = useState<"agregado" | "sumado" | "lleno" | null>(null)

  const migas = [{ texto: "Catálogo", href: hacia("/") }]
  if (recurso.estado === "cargando") {
    return <Pagina titulo="Repuesto" migas={[...migas, { texto: "Repuesto" }]}><CargandoTarjetas /></Pagina>
  }
  if (recurso.estado === "error") {
    return <Pagina titulo="Repuesto" migas={[...migas, { texto: "Repuesto" }]}><EstadoError mensaje={recurso.mensaje} reintentar={recurso.recargar} /></Pagina>
  }
  if (recurso.estado !== "listo") return null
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
  const ajustar = (delta: number) => { setCantidad(String(limitar(n + delta))); setResultado(null) }
  const sumar = () => {
    setCantidad(String(n))
    setResultado(agregar({ sku: f.sku, producto: f.producto, precio_cop: f.precio_cop }, n))
  }

  return (
    <Pagina titulo={f.producto} migas={[...migas, { texto: f.producto }]}>
      <div className="grid gap-6 md:grid-cols-2">
        <div className="relative grid h-[260px] place-items-center overflow-hidden rounded-2xl bg-[linear-gradient(145deg,#f5f8fb,#eaf0f5)] sm:h-[340px]">
          <Portada fotos={f.fotos} nombre={f.producto} ilustracion={<Ilustracion />} />
        </div>

        <div className="grid min-w-0 content-start gap-4">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-extrabold tracking-[.7px] text-[#6d7d8d] uppercase">{f.categoria}</span>
            <span className="text-[#6d7d8d]">Ref. {f.sku}</span>
            <span className={cn("rounded-full px-2 py-1 text-[10px] font-extrabold", f.disponible ? "bg-ok-bg text-ok" : "bg-[#fff5d9] text-[#9b6a00]")}>
              {f.disponible ? "Disponible" : "Bajo pedido"}
            </span>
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
                onChange={(e) => { setCantidad(e.target.value); setResultado(null) }} onBlur={() => setCantidad(String(n))} />
              <Button type="button" variant="outline" className="size-11 text-lg" aria-label="Agregar una unidad" onClick={() => ajustar(1)}>+</Button>
              <Button type="button" variant="acento" className="h-11 px-4" onClick={sumar}>Agregar a la cotización</Button>
            </div>
            <p className="text-xs text-[#6d7d8d]">De 1 a {MAX_UNIDADES} unidades.</p>
          </div>

          <div role="status" aria-live="polite" className="text-sm">
            {resultado === "lleno" && <p className="rounded-xl bg-[#fdecec] px-3 py-2 text-[#b3261e]">Su cotización ya tiene {MAX_ITEMS} referencias, el máximo por solicitud.</p>}
            {(resultado === "agregado" || resultado === "sumado") && (
              <p className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl bg-ok-bg px-3 py-2 text-ok">
                <span>{resultado === "sumado" ? "Se sumaron las unidades a su cotización." : "Agregado a su cotización."}</span>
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
                  <span>{anios(c.anio_desde, c.anio_hasta)}</span>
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
