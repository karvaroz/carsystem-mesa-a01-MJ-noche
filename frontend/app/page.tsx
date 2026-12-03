"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"
import { Suspense, useEffect, useMemo, useRef, useState } from "react"
import type { DriveStep } from "driver.js"

import { useAvisos } from "@/components/avisos"
import { CargandoTarjetas } from "@/components/estados"
import { Portada } from "@/components/fotos"
import { useGuia } from "@/components/guia"
import { api, ApiError, pesos, type Producto } from "@/lib/api"
import { agregar, recordarCampana } from "@/lib/cotizacion"
import { busquedaConVehiculo, listaAnios, mismoVehiculo, resolverVehiculo, type ListaVehiculos, type Vehiculo, type Vehiculos } from "@/lib/vehiculo"
import { cn } from "@/lib/utils"

type Orden = "recomendados" | "menor" | "mayor" | "nombre"

const PASOS: DriveStep[] = [
  { element: "#buscador-vehiculo", popover: { title: "1. Busque por su vehículo", description: "Elija marca, línea y año para ver solo los repuestos compatibles. También puede escribir el nombre o la referencia." } },
  { element: "#filtros", popover: { title: "2. Afine los resultados", description: "Filtre por categoría, disponibilidad o rango de precio." } },
  { element: "#primer-agregar", popover: { title: "3. Arme su cotización", description: "Con + agrega el repuesto a su cotización. Puede sumar hasta 5 referencias." } },
  { element: "#boton-cotizacion", popover: { title: "4. Pida el precio", description: "Aquí ve su cotización. Si hay existencias, el precio le llega en segundos." } },
  { element: "#ayuda-asesor", popover: { title: "¿No sabe qué referencia necesita?", description: "Un asesor le ayuda a confirmar la compatibilidad." } },
]

function Ilustracion() {
  return (
    <svg viewBox="0 0 120 90" fill="none" aria-hidden="true" className="h-[86px] w-[105px] opacity-90">
      <path d="M18 34 29 20h54l14 14 7 7v29H16V41l2-7Z" fill="#c8d5e0" stroke="#7c91a4" strokeWidth="2.5" />
      <path d="M34 24h43l11 13H24l10-13Z" fill="#e9eff4" stroke="#9aabba" strokeWidth="2" />
      <rect x="26" y="45" width="68" height="22" rx="5" fill="#d9e3eb" stroke="#9aabba" strokeWidth="2" />
      <path d="M42 50h36M42 56h36M42 62h25" stroke="#9aabba" strokeWidth="2.5" strokeLinecap="round" />
      <circle cx="26" cy="72" r="6" fill="#8799aa" />
      <circle cx="94" cy="72" r="6" fill="#8799aa" />
      <path d="M14 42h11M95 42h11" stroke="#f2a900" strokeWidth="4" strokeLinecap="round" />
    </svg>
  )
}

const etiqueta = "text-[10px] font-extrabold uppercase tracking-[.8px] text-[#8190a0]"
const control = "w-full border-0 bg-transparent py-0.5 text-sm font-semibold text-ink outline-none placeholder:font-medium placeholder:text-[#a4afba]"

export default function Catalogo() {
  return (
    <Suspense fallback={<main className="mx-auto w-full max-w-[1240px] flex-1 px-4 py-7 sm:px-7"><CargandoTarjetas /></main>}>
      <CatalogoContenido />
    </Suspense>
  )
}

function CatalogoContenido() {
  const router = useRouter()
  const avisos = useAvisos()
  const mostrar = avisos.info
  const params = useSearchParams()
  const campana = params.get("c")
  useEffect(() => { if (campana) recordarCampana(campana) }, [campana])
  const iniciarGuia = useGuia(PASOS, "carsystem_guia_catalogo")

  // La dirección (?marca=&linea=&anio=) es la fuente del vehículo pedido: la búsqueda solo la escribe,
  // y un efecto consulta lo que ella dice. Así «Volver», los enlaces del encabezado y la recarga repiten la búsqueda.
  const pm = params.get("marca") ?? ""
  const pl = params.get("linea") ?? ""
  const pa = params.get("anio") ?? ""
  // Búsqueda enviada por el cliente cuyo resultado falta por anunciar (null = ninguna). Solo se anuncia si su respuesta llega y sigue vigente.
  const porAnunciar = useRef<string | null>(null)
  const anunciar = useRef(mostrar)
  useEffect(() => { anunciar.current = mostrar }, [mostrar])
  const [vehiculos, setVehiculos] = useState<ListaVehiculos>("cargando")
  const [intentoLista, setIntentoLista] = useState(0)
  const [reconsulta, setReconsulta] = useState(0)
  const { vehiculo: pedido, limpiar: limpiarDireccion } = resolverVehiculo(vehiculos, { marca: pm, linea: pl, anio: pa })
  const vm = pedido?.marca
  const vl = pedido?.linea
  const va = pedido?.anio

  const [marca, setMarca] = useState("")
  const [linea, setLinea] = useState("")
  const [anio, setAnio] = useState("")
  const [texto, setTexto] = useState("")
  const [productos, setProductos] = useState<Producto[] | null>(null)
  const [vehiculoAplicado, setVehiculoAplicado] = useState({ marca: "", linea: "", anio: "" })
  const [categorias, setCategorias] = useState<string[]>([])
  const [soloDisponibles, setSoloDisponibles] = useState(false)
  const [min, setMin] = useState("")
  const [max, setMax] = useState("")
  const [orden, setOrden] = useState<Orden>("recomendados")
  const [error, setError] = useState("")

  // Si el vehículo pedido cambia (otra búsqueda, un enlace del encabezado, Atrás), los selectores y los resultados lo siguen.
  const [visto, setVisto] = useState("")
  const claveVista = pedido ? [vm, vl, va].join("|") : ""
  if (pedido && claveVista !== visto) {
    setVisto(claveVista)
    setMarca(pedido.marca)
    setLinea(pedido.linea)
    setAnio(pedido.anio)
    setProductos(null)
    setError("")
  }

  useEffect(() => {
    let vigente = true
    api<Vehiculos>("GET", "/api/catalogo/vehiculos")
      .then((l) => { if (vigente) setVehiculos(l) })
      .catch(() => { if (vigente) setVehiculos("fallo") })
    return () => { vigente = false }
  }, [intentoLista])

  // Los valores inválidos de la dirección se quitan, sin añadir una entrada al historial.
  useEffect(() => {
    if (!limpiarDireccion) return
    const busqueda = busquedaConVehiculo(window.location.search, { marca: vm ?? "", linea: vl ?? "", anio: va ?? "" })
    if (busqueda !== window.location.search) window.history.replaceState(null, "", window.location.pathname + busqueda + window.location.hash)
  }, [limpiarDireccion, vm, vl, va])

  // Una consulta por vehículo pedido. Al cambiar el vehículo o salir de la página, la respuesta anterior se descarta.
  useEffect(() => {
    if (vm === undefined || vl === undefined || va === undefined) return
    const v = { marca: vm, linea: vl, anio: va }
    let vigente = true
    const p = new URLSearchParams(Object.entries(v).filter(([, x]) => x))
    api<Producto[]>("GET", "/api/catalogo?" + p)
      .then((lista) => {
        if (!vigente) return
        setError(""); setProductos(lista); setVehiculoAplicado(v)
        if (porAnunciar.current === [vm, vl, va].join("|")) anunciar.current("Resultados actualizados")
        porAnunciar.current = null
      })
      .catch((e) => {
        if (!vigente) return
        porAnunciar.current = null
        setError(e instanceof ApiError ? e.message : "No hay conexión con el servidor. Revise su conexión e intente de nuevo.")
        setProductos([])
        setVehiculoAplicado(v)
      })
    return () => { vigente = false }
  }, [vm, vl, va, reconsulta])

  // Buscar solo escribe el vehículo en la dirección (sin entrada nueva en el historial). Si no cambia el vehículo pedido, vuelve a consultar.
  function buscar(d: Vehiculo) {
    porAnunciar.current = [d.marca, d.linea, d.anio].join("|")
    const busqueda = busquedaConVehiculo(window.location.search, d)
    if (busqueda !== window.location.search) window.history.replaceState(null, "", window.location.pathname + busqueda + window.location.hash)
    if (pedido && mismoVehiculo(pedido, d)) reintentar()
  }

  function reintentar() {
    setProductos(null)
    if (vehiculos === "fallo") { setVehiculos("cargando"); setIntentoLista((k) => k + 1) }
    setReconsulta((k) => k + 1)
  }

  const listaVehiculos = vehiculos === "cargando" || vehiculos === "fallo" ? [] : vehiculos
  const lineas = listaVehiculos.find((v) => v.marca === marca)?.lineas ?? []
  const rango = lineas.find((l) => l.linea === linea)
  const anios = listaAnios(rango)

  const conteo = useMemo(() => {
    const c: Record<string, number> = {}
    for (const p of productos ?? []) c[p.categoria] = (c[p.categoria] ?? 0) + 1
    return Object.entries(c).sort(([a], [b]) => a.localeCompare(b, "es"))
  }, [productos])

  const lista = useMemo(() => {
    const q = texto.trim().toLowerCase()
    const desde = Number(min) || 0
    const hasta = Number(max) || Infinity
    const filtrada = (productos ?? []).filter((p) =>
      (!q || `${p.producto} ${p.sku} ${p.categoria} ${p.marca_repuesto ?? ""}`.toLowerCase().includes(q)) &&
      (!categorias.length || categorias.includes(p.categoria)) &&
      (!soloDisponibles || p.disponible) && p.precio_cop >= desde && p.precio_cop <= hasta)
    const ordenada = [...filtrada]
    if (orden === "menor") ordenada.sort((a, b) => a.precio_cop - b.precio_cop)
    if (orden === "mayor") ordenada.sort((a, b) => b.precio_cop - a.precio_cop)
    if (orden === "nombre") ordenada.sort((a, b) => a.producto.localeCompare(b.producto, "es"))
    return ordenada
  }, [productos, texto, categorias, soloDisponibles, min, max, orden])

  function limpiar() {
    setCategorias([])
    setSoloDisponibles(false)
    setMin("")
    setMax("")
    setTexto("")
  }

  function sumar(p: Producto) {
    const r = agregar({ sku: p.sku, producto: p.producto, precio_cop: p.precio_cop })
    mostrar(r === "lleno" ? "Su cotización ya tiene 5 referencias, el máximo por solicitud." :
      r === "sumado" ? `Se sumó otra unidad de ${p.producto}.` : `${p.producto} agregado a su cotización.`)
  }

  function solicitar(p: Producto) {
    agregar({ sku: p.sku, producto: p.producto, precio_cop: p.precio_cop })
    const q = new URLSearchParams(Object.entries(vehiculoAplicado).filter(([, x]) => x))
    if (campana) q.set("c", campana)
    router.push("/solicitud/?" + q)
  }

  function enlaceFicha(sku: string) {
    const q = new URLSearchParams([["sku", sku], ...Object.entries(vehiculoAplicado).filter(([, x]) => x)])
    if (campana) q.set("c", campana)
    return "/repuesto/?" + q
  }

  const resumenVehiculo = [vehiculoAplicado.marca, vehiculoAplicado.linea, vehiculoAplicado.anio].filter(Boolean).join(" ")

  return (
    <main className="mx-auto w-full max-w-[1240px] flex-1 px-4 py-5 sm:px-7 sm:py-7">
      <nav aria-label="Ruta" className="mb-4 text-xs text-[#8593a1]">Inicio <span className="mx-2 text-[#b2bdc7]">/</span> Catálogo de repuestos</nav>

      <section className="relative overflow-hidden rounded-3xl bg-[linear-gradient(110deg,#10263d,#1b3b57)] px-5 py-6 text-white shadow-[0_12px_32px_rgba(20,40,60,.07)] sm:px-8 sm:py-8">
        <div aria-hidden className="absolute -top-36 -right-24 size-[340px] rounded-full border-[50px] border-white/[.035]" />
        <div className="relative">
          <div className="mb-2 flex items-start justify-between gap-4">
            <p className="text-[11px] font-extrabold uppercase tracking-[1.5px] text-[#f6c34c]">Catálogo de repuestos</p>
            <button type="button" onClick={iniciarGuia} className="rounded-lg border border-white/25 px-3 py-1.5 text-xs font-semibold hover:bg-white/10">
              ¿Cómo funciona?
            </button>
          </div>
          <h1 className="mb-2 text-2xl leading-tight font-bold tracking-tight sm:text-[30px]">Encuentre el repuesto<br />correcto para su vehículo.</h1>
          <p className="mb-5 text-sm text-[#c4d3df]">Busque por vehículo o referencia. Le ayudamos a confirmar la compatibilidad.</p>

          <form id="buscador-vehiculo" onSubmit={(e) => { e.preventDefault(); buscar({ marca, linea, anio }) }}
            className="grid max-w-[1000px] grid-cols-1 gap-1 rounded-2xl bg-white p-2 text-ink min-[430px]:grid-cols-2 min-[430px]:gap-2 lg:grid-cols-[1fr_1fr_1fr_1.35fr_auto] lg:p-3">
            <div className="flex flex-col gap-0.5 border-b border-[#edf0f3] px-3 py-1.5 lg:border-r lg:border-b-0">
              <label htmlFor="marca" className={etiqueta}>Marca</label>
              <select id="marca" className={control} value={marca} onChange={(e) => { setMarca(e.target.value); setLinea(""); setAnio("") }}>
                <option value="">Seleccionar marca</option>
                {listaVehiculos.map((v) => <option key={v.marca}>{v.marca}</option>)}
              </select>
            </div>
            <div className="flex flex-col gap-0.5 border-b border-[#edf0f3] px-3 py-1.5 lg:border-r lg:border-b-0">
              <label htmlFor="linea" className={etiqueta}>Línea</label>
              <select id="linea" className={control} value={linea} disabled={!marca} onChange={(e) => { setLinea(e.target.value); setAnio("") }}>
                <option value="">{marca ? "Seleccionar línea" : "Primero la marca"}</option>
                {lineas.map((l) => <option key={l.linea}>{l.linea}</option>)}
              </select>
            </div>
            <div className="flex flex-col gap-0.5 px-3 py-1.5 lg:border-r lg:border-[#edf0f3]">
              <label htmlFor="anio" className={etiqueta}>Año</label>
              <select id="anio" className={control} value={anio} onChange={(e) => setAnio(e.target.value)}>
                <option value="">Seleccionar año</option>
                {anios.map((a) => <option key={a}>{a}</option>)}
              </select>
            </div>
            <div className="flex flex-col gap-0.5 px-3 py-1.5">
              <label htmlFor="texto" className={etiqueta}>¿Qué repuesto necesita?</label>
              <input id="texto" className={control} maxLength={60} placeholder="Ej. filtro de aceite, FR-101" value={texto} onChange={(e) => setTexto(e.target.value)} />
            </div>
            <button type="submit" className="min-h-12 rounded-xl bg-amber min-[430px]:col-span-2 px-5 font-extrabold text-navy transition hover:-translate-y-px hover:bg-amber-light lg:col-span-1">
              Buscar repuestos →
            </button>
          </form>

          <div className="mt-3 flex flex-col justify-between gap-3 text-xs text-[#c4d3df] sm:flex-row sm:items-center">
            <div className="flex flex-wrap gap-x-5 gap-y-1.5">
              {["Referencias verificadas", "Asesoría especializada", "Cotización en segundos"].map((t) => (
                <span key={t} className="flex items-center gap-1.5"><b className="text-[#f6c34c]">✓</b> {t}</span>
              ))}
            </div>
            <a href="#ayuda-asesor" className="font-semibold text-white underline underline-offset-4">¿No encuentra su repuesto? Le ayudamos</a>
          </div>
        </div>
      </section>

      <section className="mt-8 mb-4 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <h2 className="text-xl font-bold tracking-tight">{resumenVehiculo ? `Repuestos para ${resumenVehiculo}` : "Repuestos disponibles"}</h2>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {productos === null ? "Buscando…" : `${lista.length} ${lista.length === 1 ? "referencia" : "referencias"} · Precios de lista en COP, IVA incluido`}
          </p>
        </div>
        <label className="sr-only" htmlFor="orden">Ordenar</label>
        <select id="orden" value={orden} onChange={(e) => setOrden(e.target.value as Orden)}
          className="rounded-lg border border-line bg-white px-3 py-2.5 text-sm text-[#425568]">
          <option value="recomendados">Ordenar: Recomendados</option>
          <option value="menor">Precio: menor a mayor</option>
          <option value="mayor">Precio: mayor a menor</option>
          <option value="nombre">Nombre A–Z</option>
        </select>
      </section>

      <div className="grid items-start gap-5 md:grid-cols-[230px_minmax(0,1fr)]">
        <aside id="filtros" aria-label="Filtros" className="rounded-2xl border border-line bg-white p-4 md:sticky md:top-4">
          <div className="mb-3 flex items-center justify-between">
            <strong className="text-sm">Filtrar resultados</strong>
            <button type="button" onClick={limpiar} className="text-xs text-[#7d8b99] underline">Limpiar</button>
          </div>
          <fieldset className="border-t border-[#edf0f3] py-3">
            <legend className="mb-2 pt-3 text-xs font-bold tracking-[.7px] text-[#6d7d8d] uppercase">Categoría</legend>
            {conteo.map(([cat, n]) => (
              <label key={cat} className="my-2 flex items-center gap-2 text-sm text-[#4e6072]">
                <input type="checkbox" className="size-4 accent-navy" checked={categorias.includes(cat)}
                  onChange={(e) => setCategorias(e.target.checked ? [...categorias, cat] : categorias.filter((c) => c !== cat))} />
                {cat} <span className="ml-auto text-[11px] text-[#9ba7b2]">{n}</span>
              </label>
            ))}
          </fieldset>
          <fieldset className="border-t border-[#edf0f3] py-3">
            <legend className="mb-2 pt-3 text-xs font-bold tracking-[.7px] text-[#6d7d8d] uppercase">Disponibilidad</legend>
            <label className="flex items-center gap-2 text-sm text-[#4e6072]">
              <input type="checkbox" className="size-4 accent-navy" checked={soloDisponibles} onChange={(e) => setSoloDisponibles(e.target.checked)} /> Solo disponibles
            </label>
          </fieldset>
          <fieldset className="border-t border-[#edf0f3] pt-3">
            <legend className="mb-2 pt-3 text-xs font-bold tracking-[.7px] text-[#6d7d8d] uppercase">Precio (COP)</legend>
            <div className="flex gap-2">
              <input type="number" min={0} aria-label="Precio desde" placeholder="Desde" value={min} onChange={(e) => setMin(e.target.value)} className="w-1/2 min-w-0 rounded-lg border border-line p-2 text-xs" />
              <input type="number" min={0} aria-label="Precio hasta" placeholder="Hasta" value={max} onChange={(e) => setMax(e.target.value)} className="w-1/2 min-w-0 rounded-lg border border-line p-2 text-xs" />
            </div>
          </fieldset>
        </aside>

        <section aria-label="Resultados">
          {error && (
            <div role="alert" className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-destructive/30 bg-white p-4 text-sm text-destructive">
              {error}
              <button type="button" onClick={reintentar} className="rounded-lg border border-line px-3 py-2 font-semibold text-navy">Reintentar</button>
            </div>
          )}
          <div className="grid grid-cols-1 gap-3.5 min-[421px]:grid-cols-2 lg:grid-cols-3">
            {productos !== null && lista.length === 0 && !error && (
              <div className="col-span-full rounded-2xl border border-line bg-white p-8 text-center text-muted-foreground">
                No encontramos repuestos con esos filtros. Pruebe otra búsqueda o solicite ayuda a un asesor.
              </div>
            )}
            {lista.map((p, i) => (
              <article key={p.sku} className="flex min-w-0 flex-col overflow-hidden rounded-2xl border border-line bg-white transition hover:-translate-y-0.5 hover:border-[#d2dce5] hover:shadow-[0_12px_32px_rgba(20,40,60,.07)]">
                <div className="relative grid h-[130px] place-items-center bg-[linear-gradient(145deg,#f5f8fb,#eaf0f5)]">
                  <Portada fotos={p.fotos} nombre={p.producto} ilustracion={<Ilustracion />} />
                  <span className={cn("pointer-events-none absolute top-3 left-3 flex items-center gap-1.5 rounded-full px-2 py-1 text-[10px] font-extrabold before:size-[5px] before:rounded-full before:bg-current",
                    p.disponible ? "bg-ok-bg text-ok" : "bg-[#fff5d9] text-[#9b6a00]")}>
                    {p.disponible ? "Disponible" : "Bajo pedido"}
                  </span>
                  {p.requiere_asesor && (
                    <span className="pointer-events-none absolute top-3 right-3 rounded-full bg-[#eaf2f9] px-2 py-1 text-[10px] font-extrabold text-navy-2">Confirmar compatibilidad</span>
                  )}
                </div>
                <div className="flex flex-1 flex-col p-4">
                  <p className="mb-1 text-[10px] font-extrabold tracking-[.7px] text-[#8a98a6] uppercase">{p.categoria}</p>
                  <h3 className="mb-1.5 min-h-[38px] text-sm leading-snug font-bold">
                    <Link href={enlaceFicha(p.sku)} className="hover:text-navy hover:underline">{p.producto}</Link>
                  </h3>
                  <p className="text-[11px] text-[#8593a1]">Ref. {p.sku}</p>
                  <p className="mt-2 text-[11px] text-[#6c7b8a]">Marca: {p.marca_repuesto}</p>
                  {p.notas.length > 0 && <p className="mt-1 text-[11px] text-[#6c7b8a]">{p.notas.join(" · ")}</p>}
                  <div className="mt-auto flex items-end justify-between gap-2 pt-3.5">
                    <p className="text-xl font-extrabold tracking-tight whitespace-nowrap text-navy">
                      {pesos(p.precio_cop)}<small className="block text-[10px] font-medium tracking-normal text-[#8a97a4]">Precio de lista</small>
                    </p>
                    <button type="button" id={i === 0 ? "primer-agregar" : undefined} onClick={() => sumar(p)} aria-label={`Agregar ${p.producto} a la cotización`}
                      className="grid size-9 place-items-center rounded-[10px] border border-[#dce4eb] bg-white text-xl text-navy hover:border-amber hover:bg-amber">+</button>
                  </div>
                </div>
                <div className="border-t border-[#edf0f3] bg-[#fbfcfd] px-4 py-2.5">
                  <button type="button" onClick={() => solicitar(p)} className="flex w-full items-center justify-between text-xs font-extrabold text-[#31485e] hover:text-navy">
                    Solicitar precio <span className="text-base text-[#9ba8b4]">↗</span>
                  </button>
                </div>
              </article>
            ))}
          </div>

          <div id="ayuda-asesor" className="mt-6 flex flex-col justify-between gap-4 rounded-2xl border border-line bg-white p-5 sm:flex-row sm:items-center">
            <div className="flex items-center gap-3">
              <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-[#fff5d9] text-xl font-extrabold text-[#9b6a00]">?</span>
              <div>
                <strong className="block text-sm">¿No está seguro de cuál referencia necesita?</strong>
                <p className="text-xs text-muted-foreground">Envíenos los datos de su vehículo y un asesor le orientará.</p>
              </div>
            </div>
            <Link href={"/solicitud/" + (campana ? "?c=" + campana : "")} className="rounded-[10px] border border-[#dce4eb] bg-white px-4 py-2.5 text-center text-xs font-extrabold whitespace-nowrap hover:border-navy">
              Solicitar ayuda a un asesor ↗
            </Link>
          </div>
        </section>
      </div>
    </main>
  )
}
