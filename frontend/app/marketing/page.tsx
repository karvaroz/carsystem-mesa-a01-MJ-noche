"use client"

import type { DriveStep } from "driver.js"
import Link from "next/link"
import { useCallback, useState } from "react"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTarjetas, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { cifra, dosDecimales, estadoRoas, TablaCampanas, type Campana } from "@/components/indicadores"
import { Insignia } from "@/components/insignia"
import { Kpi, Kpis } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button, buttonVariants } from "@/components/ui/button"
import { api, dia, pesos } from "@/lib/api"
import { escenario } from "@/lib/escenario.mjs"
import { cn } from "@/lib/utils"

import { Publicaciones } from "./publicaciones"

const PASOS: DriveStep[] = [
  { element: "#contenido [aria-label=\"Resumen de marketing\"]", popover: { title: "Resumen", description: "Inversión, ventas atribuidas, retorno de la pauta y margen mínimo." } },
  { element: "#contenido [aria-labelledby=\"t-camp\"]", popover: { title: "Campañas", description: "Resultado de cada campaña. «Administrar campañas» permite crearlas y corregirlas." } },
  { element: "#reduccion", popover: { title: "Simule", description: "Mueva la barra para ver qué pasaría con menos inversión. Es una proporción, no un pronóstico." } },
  { element: "#contenido [aria-labelledby=\"t-seg\"]", popover: { title: "Segmentos", description: "Clientes agrupados por compras, a la fecha de corte que elija." } },
  { element: "#contenido [aria-labelledby=\"t-mar\"]", popover: { title: "Margen", description: "Cuánto descuento admite cada referencia." } },
  { element: "#contenido [aria-labelledby=\"t-reo\"]", popover: { title: "Punto de reorden", description: "Qué referencias conviene reponer." } },
]

type Grupo = { grupo: string; clientes: number; compras: number; valor_cop: number; valor_pct: number | null; cotizaciones: number; ganadas: number; conversion_pct: number | null }
type Cliente = { cliente_id: string; nombre: string; segmento: string; compras: number; valor_cop: number; dias: number | null; grupo: string }
type Referencia = { sku: string; producto: string; margen_lista_pct: number | null; descuento_maximo_pct: number | null; existencias: number; punto_reorden: number; reponer: boolean }
type Datos = {
  corte: string; margen: { sobre_costo_pct: number | null; del_precio_pct: number | null }; roas_umbral: number | null
  campanas: Campana[]; segmentos: Grupo[]; clientes: Cliente[]; referencias: Referencia[]
}

const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Marketing" }]
const CORTES = [{ valor: "", texto: "Hoy" }, { valor: "2026-09-30", texto: "30 sep 2026" }]
const CAMPANAS_CON_ROAS = 3 // las que pide el análisis de Marketing (NEG-04)
const REGLAS: Record<string, string> = {
  "Alto valor": "4 compras o más, más de $ 2.000.000 y la última hace 15 días o menos",
  "Recurrentes": "2 compras o más y la última hace 30 días o menos",
  "Compra única": "Una sola compra",
  "Sin compras recientes": "2 compras o más y la última hace más de 30 días",
  "Sin compras": "Cotizó y todavía no compra",
}
const TONO: Record<string, "ok" | "info" | "alerta" | "neutro"> = { "Alto valor": "ok", "Recurrentes": "info", "Sin compras recientes": "alerta" }
const FRENTE = { ok: "Sobre el umbral", alerta: "Igual al umbral", peligro: "Bajo el umbral" }
const caja = "rounded-2xl border border-line bg-white p-4 sm:p-5"
const titulo = "text-lg font-bold text-navy"
const ayuda = "mt-1 mb-3 text-sm text-[#4e6072]"
const foco = "outline-none focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-navy"
const nota = "block text-[11px] text-[#4e6072]"
const pct = (v: number | null) => (v == null ? "—" : `${new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 }).format(v)} %`)
/** Con dos decimales fijos, para comparar referencias en columna. */
const pct2 = (v: number | null) => (v == null ? "—" : `${dosDecimales(v)} %`)
const plural = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`
const suma = <T,>(filas: T[], f: (x: T) => number) => filas.reduce((s, x) => s + f(x), 0)

function conTotal(filas: Grupo[]): Grupo[] {
  const valor = suma(filas, (g) => g.valor_cop), cotizaciones = suma(filas, (g) => g.cotizaciones), ganadas = suma(filas, (g) => g.ganadas)
  return [...filas, { grupo: "Total", clientes: suma(filas, (g) => g.clientes), compras: suma(filas, (g) => g.compras), valor_cop: valor, valor_pct: valor ? 100 : null,
    cotizaciones, ganadas, conversion_pct: cotizaciones ? Math.round((1000 * ganadas) / cotizaciones) / 10 : null }]
}

function Escenario({ campanas }: { campanas: Campana[] }) {
  const [reduccion, setReduccion] = useState(20)
  const e = escenario(campanas, reduccion)
  if (e.roas === null) return <EstadoVacio titulo="Aún no hay campañas con inversión" texto="Registre la inversión real de una campaña para simular." />
  const cifras = [
    { etiqueta: "Inversión", valor: e.nueva, detalle: `Real: ${pesos(e.inversion)}` },
    { etiqueta: "Ahorro", valor: e.ahorro, detalle: "Frente a la inversión real" },
    { etiqueta: "Ventas estimadas", valor: e.ventas, detalle: `Reales: ${pesos(escenario(campanas, 0).ventas)}` },
  ]
  return (
    <div className={cn(caja, "grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] lg:items-center lg:gap-8")}>
      <div>
        <div className="flex items-baseline justify-between gap-3">
          <label htmlFor="reduccion" className="text-sm font-semibold text-navy">Reducir la inversión</label>
          <span aria-hidden className="text-lg font-extrabold text-navy tabular-nums">{reduccion ? `−${reduccion} %` : "0 %"}</span>
        </div>
        <input id="reduccion" type="range" min={0} max={50} step={5} value={reduccion} aria-valuetext={`${reduccion} % menos`} aria-describedby="nota-escenario"
          onChange={(ev) => setReduccion(Number(ev.target.value))} className={cn("mt-2 h-8 w-full cursor-pointer rounded-md accent-navy", foco)} />
        <span aria-hidden className="flex justify-between text-[11px] text-[#4e6072]"><span>0 %</span><span>50 %</span></span>
      </div>
      <div className="relative grid gap-3 sm:grid-cols-3">
        {/* Lo que anuncia el lector en cada paso: solo las dos cifras que deciden. */}
        <output htmlFor="reduccion" className="sr-only">Inversión {pesos(e.nueva)}. Ventas estimadas {pesos(e.ventas)}.</output>
        {cifras.map((c) => (
          <span key={c.etiqueta} className="block min-w-0">
            <span className="block text-[11px] font-extrabold tracking-[.7px] text-[#4e6072] uppercase">{c.etiqueta}</span>
            <span className="block text-lg font-extrabold tracking-tight text-navy tabular-nums sm:text-xl">{pesos(c.valor)}</span>
            <span className={cifra}>{c.detalle}</span>
          </span>
        ))}
      </div>
    </div>
  )
}

const refCelda = (x: Referencia) => <span><b className="text-navy">{x.producto}</b><span className={nota}>{x.sku}</span></span>

export default function Marketing() {
  const [corte, setCorte] = useState("")
  const cargar = useCallback(() => api<Datos>("GET", `/api/marketing${corte && `?corte=${corte}`}`), [corte])
  const r = useRecurso(cargar)
  const d = ("datos" in r && r.datos) || null
  if (r.estado === "sin_permiso") return <Pagina titulo="Marketing" migas={migas}><SinPermiso /></Pagina>

  // recargar() conserva los datos visibles mientras llega el otro corte.
  const cambiarCorte = (v: string) => { setCorte(v); r.recargar() }
  const pauta = d ? escenario(d.campanas, 0) : null
  const conRoas = d?.campanas.filter((c) => c.roas != null).length ?? 0
  const conInversion = d?.campanas.filter((c) => c.inversion_cop > 0).length ?? 0
  const ventas = d ? suma(d.campanas, (c) => c.embudo.ventas) : 0
  const frente = pauta?.roas != null && d?.roas_umbral != null ? estadoRoas(pauta.roas, d.roas_umbral) : null
  const orden = d?.segmentos.map((g) => g.grupo) ?? []
  const clientes = [...(d?.clientes ?? [])].sort((a, b) => orden.indexOf(a.grupo) - orden.indexOf(b.grupo) || b.valor_cop - a.valor_cop)
  const porMargen = [...(d?.referencias ?? [])].sort((a, b) => (a.descuento_maximo_pct ?? 0) - (b.descuento_maximo_pct ?? 0))
  const porReorden = [...(d?.referencias ?? [])].sort((a, b) => Number(b.reponer) - Number(a.reponer))
  const reponer = porReorden.filter((x) => x.reponer).length

  return (
    <Pagina titulo="Marketing" migas={migas} descripcion={<>Campañas, clientes y margen para decidir dónde invertir.{r.cargadoEn && ` Actualizado ${r.cargadoEn.toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })}`}</>}
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_marketing" /><Button variant="outline" onClick={r.recargar}>Actualizar</Button></>}>
      {r.estado === "cargando" && !d && <CargandoTarjetas />}
      {r.estado === "error" && <div className="mb-5"><EstadoError mensaje={r.mensaje} reintentar={r.recargar} /></div>}
      {d && pauta && (
        <div className="grid gap-8">
          <div className="-mb-5"><Kpis etiqueta="Resumen de marketing">
            <Kpi etiqueta="Inversión" valor={pesos(pauta.inversion)} detalle={`En ${plural(conInversion, "campaña", "campañas")}`} />
            <Kpi etiqueta="Ventas atribuidas" valor={pesos(suma(d.campanas, (c) => c.valor_ventas_cop))} detalle={`${plural(ventas, "venta", "ventas")}, con y sin pauta`} />
            <Kpi etiqueta="ROAS pauta" valor={pauta.roas == null ? "N/A" : dosDecimales(pauta.roas)} detalle={pauta.roas == null ? "Sin inversión" : frente ? FRENTE[frente.tono] : undefined} tono={frente && frente.tono !== "ok" ? frente.tono : undefined} />
            <Kpi etiqueta="Margen mínimo" valor={pct(d.margen.del_precio_pct)} detalle="Del precio con IVA" />
          </Kpis></div>

          <section className="min-w-0" aria-labelledby="t-camp">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h2 id="t-camp" className={titulo}>Campañas</h2>
              <Link href="/gerencia/campanas/" className={buttonVariants({ variant: "outline", size: "sm" })}>Administrar campañas</Link>
            </div>
            {conRoas < CAMPANAS_CON_ROAS && <p role="note" className="mb-3 rounded-xl bg-[#fff5d9] px-4 py-3 text-sm text-[#8a5d00]"><b>{conRoas} de {CAMPANAS_CON_ROAS} campañas con ROAS.</b> El análisis pide al menos {CAMPANAS_CON_ROAS}, y el ROAS necesita una inversión real registrada.</p>}
            {d.campanas.length ? <TablaCampanas filas={d.campanas} umbral={d.roas_umbral} /> : <EstadoVacio titulo="Aún no hay campañas" />}
            {d.margen.del_precio_pct != null && <p className="mt-3 text-xs text-[#4e6072]">Costo máximo por venta: valor promedio por venta × {pct(d.margen.del_precio_pct)}, el margen mínimo. Es una propuesta.</p>}
          </section>

          <section aria-labelledby="t-esc">
            <h2 id="t-esc" className={titulo}>¿Y si se invierte menos?</h2>
            <p id="nota-escenario" className={ayuda}><b>Simulación proporcional, no un pronóstico.</b>{pauta.roas != null && ` Usa solo las campañas con inversión y mantiene su ROAS de ${dosDecimales(pauta.roas)}.`}</p>
            <Escenario campanas={d.campanas} />
          </section>

          <section aria-labelledby="t-seg" aria-busy={r.estado === "cargando"}>
            <h2 id="t-seg" className={titulo}>Segmentos</h2>
            <p className={ayuda}>Grupos de Marketing según compras y cotizaciones hasta la fecha de corte. La <Link href="/gerencia/rfm/" className="font-semibold text-navy underline">cartera RFM</Link> usa otros grupos.</p>
            <div className="mb-3.5 flex flex-wrap items-center gap-x-5 gap-y-1 rounded-2xl border border-line bg-white px-4 py-2">
              <fieldset className="flex flex-wrap items-center gap-x-5">
                <legend className="float-left text-sm font-semibold text-navy">Corte</legend>
                {CORTES.map((c) => (
                  <label key={c.valor} className="flex min-h-10 cursor-pointer items-center gap-2 text-sm">
                    <input type="radio" name="corte" value={c.valor} checked={corte === c.valor} onChange={() => cambiarCorte(c.valor)} className={cn("size-4 rounded-full accent-navy", foco)} /> {c.texto}
                  </label>
                ))}
              </fieldset>
              <span role="status" className="text-xs text-[#4e6072] md:ml-auto">{r.estado === "cargando" ? "Cargando… Se ven datos" : r.estado === "error" ? "No se pudo actualizar. Se ven datos" : "Datos"} hasta el {dia(d.corte)}</span>
              {r.estado === "error" && <Button size="sm" variant="outline" onClick={r.recargar}>Reintentar</Button>}
            </div>
            {/* Son ocho columnas: en una tableta solo caben con menos espacio entre ellas. */}
            <div className="md:max-lg:[&_td]:px-1.5 md:max-lg:[&_th]:px-1.5 md:max-lg:[&_th]:whitespace-normal">
              <TablaDatos titulo="Segmentos de clientes" filas={conTotal(d.segmentos)} clave={(g) => g.grupo} claseFila={(g) => (g.grupo === "Total" ? "bg-[#f8fafc] font-bold" : undefined)} columnas={[
                { titulo: "Grupo", anchoMovil: true, celda: (g) => <span><b className="text-navy">{g.grupo}</b>{REGLAS[g.grupo] && <span className={cifra}>{REGLAS[g.grupo]}</span>}</span> },
                { titulo: "Clientes", celda: (g) => g.clientes, numerica: true },
                { titulo: "Compras", celda: (g) => g.compras, numerica: true },
                { titulo: "Valor", celda: (g) => pesos(g.valor_cop), numerica: true },
                { titulo: "% del valor", celda: (g) => pct(g.valor_pct), numerica: true },
                { titulo: "Cotizaciones", celda: (g) => g.cotizaciones, numerica: true },
                { titulo: "Ganadas", celda: (g) => g.ganadas, numerica: true },
                { titulo: "Conversión", celda: (g) => pct(g.conversion_pct), numerica: true },
              ]} />
            </div>
            <h3 className="mt-5 mb-3 font-bold text-navy">Clientes por grupo</h3>
            {clientes.length ? (
              <TablaDatos titulo="Clientes por grupo" filas={clientes} clave={(c) => c.cliente_id} columnas={[
                { titulo: "Cliente", anchoMovil: true, celda: (c) => <span><b className="text-navy">{c.nombre}</b><span className={nota}>{c.cliente_id} · {c.segmento}</span></span> },
                { titulo: "Grupo", anchoMovil: true, celda: (c) => <Insignia tono={TONO[c.grupo] ?? "neutro"}>{c.grupo}</Insignia> },
                { titulo: "Compras", celda: (c) => c.compras, numerica: true },
                { titulo: "Valor", celda: (c) => pesos(c.valor_cop), numerica: true },
                { titulo: "Días sin comprar", celda: (c) => c.dias ?? "—", numerica: true },
              ]} />
            ) : <EstadoVacio titulo="Sin clientes hasta esa fecha" />}
          </section>

          <div className="grid gap-8 lg:grid-cols-2 lg:gap-5">
            <section className="min-w-0" aria-labelledby="t-mar">
              <h2 id="t-mar" className={titulo}>Margen y descuento máximo</h2>
              <p className={ayuda}><b>Margen sobre el precio con IVA</b>, a precio de lista y con el costo vigente. Primero, las referencias que menos descuento admiten.</p>
              {porMargen.length ? (
                <TablaDatos titulo="Margen y descuento máximo por referencia" filas={porMargen} clave={(x) => x.sku} columnas={[
                  { titulo: "Referencia", anchoMovil: true, celda: refCelda },
                  { titulo: "Margen", celda: (x) => pct2(x.margen_lista_pct), numerica: true },
                  { titulo: "Descuento máximo", celda: (x) => <b>{pct2(x.descuento_maximo_pct)}</b>, numerica: true },
                ]} />
              ) : <EstadoVacio titulo="Sin referencias" />}
            </section>
            <section className="min-w-0" aria-labelledby="t-reo">
              <h2 id="t-reo" className={titulo}>Punto de reorden</h2>
              <p className={ayuda}><b>Propuesta de Marketing, por confirmar con Operaciones.</b> {reponer} de {porReorden.length} por reponer. <Link href="/existencias/" className="font-semibold text-navy underline">Existencias</Link> sigue avisando con el stock mínimo.</p>
              {porReorden.length ? (
                <TablaDatos titulo="Punto de reorden por referencia" filas={porReorden} clave={(x) => x.sku} columnas={[
                  { titulo: "Referencia", anchoMovil: true, celda: refCelda },
                  { titulo: "Saldo", celda: (x) => x.existencias, numerica: true },
                  { titulo: "Reorden", celda: (x) => x.punto_reorden, numerica: true },
                  { titulo: "Estado", celda: (x) => <Insignia tono={x.reponer ? "alerta" : "ok"}>{x.reponer ? "Reponer" : "Suficiente"}</Insignia> },
                ]} />
              ) : <EstadoVacio titulo="Sin referencias" />}
              <p className="mt-3 text-xs text-[#4e6072]">Reorden: unidades vendidas de julio a septiembre × días de reposición ÷ 92 días, redondeado hacia arriba, más el stock mínimo. Se marca «Reponer» si el saldo es menor o igual.</p>
            </section>
          </div>

          <section className={caja} aria-labelledby="t-pen">
            <h2 id="t-pen" className={cn(titulo, "mb-3")}>Pendiente de aprobar</h2>
            <ul className="grid gap-3 text-sm md:grid-cols-3 md:gap-5">
              <li><b className="block text-navy">Oferta de inauguración</b>Faltan el descuento y las fechas. Cuando se aprueben, créela en <Link href="/gerencia/precios/" className="font-semibold text-navy underline">Precios y reglas</Link>.</li>
              <li><b className="block text-navy">Carsystem Puntos</b>El programa no está aprobado y el sistema no lo aplica.</li>
              <li><b className="block text-navy">Margen definitivo</b>{d.margen.del_precio_pct == null ? "Falta definirlo." : `Hoy rige el ${pct(d.margen.del_precio_pct)} del precio con IVA, de forma provisional.`}</li>
            </ul>
          </section>
        </div>
      )}
      <Publicaciones />
    </Pagina>
  )
}
