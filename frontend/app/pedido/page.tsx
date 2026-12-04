"use client"

// El cliente confirma su cotización con un enlace privado, {APP_URL}/pedido/#<token> (docs/design/pedido-web.md §8).
// El token es un secreto: se lee de la dirección y viaja solo en X-Cotizacion-Token. No se guarda ni se copia a otro enlace.
import Link from "next/link"
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"

import { CargandoTarjetas, EstadoError } from "@/components/estados"
import { Insignia } from "@/components/insignia"
import { Pagina } from "@/components/pagina"
import { useRecurso } from "@/components/recurso"
import { Button, buttonVariants } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Textarea } from "@/components/ui/textarea"
import { api, apiConEstado, ApiError, fecha, pesos, type VistaPedido } from "@/lib/api"
import {
  cambioDeTotal, cuerpo, esDeLaCotizacion, estadoDePedido, MUNICIPIOS, notaDePedido, pantalla, partirEscribanos, primerError, revisar, saludoWhatsapp,
  tokenDeDireccion, trasFallo, VACIO, type Formulario,
} from "@/lib/pedido"
import { enlaceDeCotizacion, enlaceWhatsapp, recordarCotizacion } from "@/lib/whatsapp"

const INVALIDO = "invalido" as const
const PAUSA_MS = 1000 // tras un cambio, el botón tarda en volver: el segundo clic de un doble clic no acepta un total sin leer
const LIMITE_MS = 30_000 // sin respuesta en este tiempo se deja de esperar; el pedido puede haber quedado guardado
const MIGAS = [{ texto: "Pedido" }]
const TARJETA = "rounded-2xl border border-line bg-white p-5"

/** salida: corta la espera antes del límite. Solo para el GET: dejar de esperar un envío no cancela el pedido. */
async function pedir(token: string, datos?: ReturnType<typeof cuerpo>, salida?: AbortSignal): Promise<{ status: number; datos: VistaPedido }> {
  const corte = new AbortController()
  const cortar = () => corte.abort()
  const reloj = setTimeout(cortar, LIMITE_MS)
  salida?.addEventListener("abort", cortar)
  if (salida?.aborted) cortar()
  try {
    const r = await apiConEstado<VistaPedido>(datos ? "POST" : "GET", "/api/pedido", datos, { "X-Cotizacion-Token": token }, corte.signal)
    if (!Array.isArray(r.datos?.items)) throw new TypeError("La respuesta no es de la API") // p. ej. la página de ingreso de una red wifi
    return r
  } finally {
    clearTimeout(reloj)
    salida?.removeEventListener("abort", cortar)
  }
}

/** El 404 se separa de los demás errores: no se arregla reintentando. */
async function leer(token: string, salida?: AbortSignal): Promise<VistaPedido | typeof INVALIDO> {
  try {
    return (await pedir(token, undefined, salida)).datos
  } catch (e) {
    if (e instanceof ApiError) {
      if (e.status === 404) return INVALIDO
      throw e
    }
    throw new ApiError("No hay conexión con Carsystem. Revise su internet e intente de nuevo.", 0)
  }
}

const Req = () => <span className="text-destructive" aria-hidden> *</span>

/** El texto, con «escríbanos» enlazado a WhatsApp si hay un número configurado. */
function ConWhatsapp({ texto, enlace }: { texto: string; enlace: string | null }) {
  const partes = enlace && partirEscribanos(texto)
  if (!partes) return texto
  return (
    <>{partes[0]}<a href={enlace} target="_blank" rel="noopener noreferrer" className="font-semibold underline">{partes[1]} por WhatsApp<span className="sr-only"> (se abre en otra pestaña)</span></a>{partes[2]}</>
  )
}

function EnlaceInvalido() {
  return (
    <Pagina titulo="Este enlace no es válido" migas={MIGAS}>
      <section aria-labelledby="resultado" className={`max-w-2xl ${TARJETA}`}>
        <h2 id="resultado" tabIndex={-1} className="text-xl font-extrabold text-navy outline-none">No encontramos su cotización</h2>
        <p className="mt-2 text-sm">Puede que el enlace esté incompleto. Ábralo de nuevo desde el correo o la página de su cotización.</p>
        <Link href="/" className={buttonVariants({ variant: "outline", className: "mt-4" })}>Ir al catálogo</Link>
      </section>
    </Pagina>
  )
}

function Detalle({ v, vigencia }: { v: VistaPedido; vigencia?: string }) {
  return (
    <section aria-labelledby="detalle" className={TARJETA}>
      <h2 id="detalle" className="font-bold text-navy">{v.codigo ? `Cotización ${v.codigo}` : "Su solicitud"}</h2>
      {vigencia && <p className="text-sm text-muted-foreground">{vigencia} {fecha(v.vigencia_hasta)}</p>}
      <ul className="mt-3 grid gap-2 text-sm">
        {v.items.map((i) => (
          <li key={i.sku} className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 break-words">{i.cantidad} × {i.producto} <span className="text-xs text-[#5b6b7b]">Ref. {i.sku}</span></span>
            {i.precio_unitario != null && <span className="shrink-0 tabular-nums">{pesos(i.precio_unitario * i.cantidad)}</span>}
          </li>
        ))}
      </ul>
      {v.total != null && (
        <p className="mt-3 flex items-baseline justify-between gap-3 border-t border-line pt-3 font-extrabold text-navy">
          <span>Total con IVA</span><span className="text-xl tabular-nums">{pesos(v.total)}</span>
        </p>
      )}
    </section>
  )
}

/** Se monta de nuevo con cada token (key): el formulario y el resultado anteriores se borran, y una respuesta que llegue tarde
 *  es de un componente que ya no existe. */
function Contenido({ token, numero }: { token: string; numero: string | null }) {
  // Al cambiar de enlace o salir se corta la consulta: si quedara colgada, el navegador haría esperar unos 20 s a la del enlace
  // nuevo, que tiene la misma dirección. El error de ese corte llega a un componente que ya no está. Va antes de useRecurso, que consulta.
  const salida = useRef<AbortController | null>(null)
  useEffect(() => {
    const c = new AbortController()
    salida.current = c
    return () => c.abort()
  }, [])
  const cargar = useCallback(() => leer(token, salida.current?.signal), [token])
  const recurso = useRecurso(cargar)
  /** Lo último que respondió la API después de la carga: reemplaza a lo cargado. */
  const [nueva, setNueva] = useState<{ datos: VistaPedido | typeof INVALIDO; en: Date; yaExistia: boolean } | null>(null)
  /** Un envío quedó sin respuesta: puede que el pedido ya exista. */
  const [sinRespuesta, setSinRespuesta] = useState(false)
  const [f, setF] = useState<Formulario>(VACIO)
  const [campos, setCampos] = useState<Record<string, string>>({})
  const [aviso, setAviso] = useState("")
  const [fase, setFase] = useState<"" | "enviando" | "cambio">("")
  const [revision, setRevision] = useState("")
  const [foco, setFoco] = useState<{ id: string } | null>(null)
  useEffect(() => { if (foco) document.getElementById(foco.id)?.focus() }, [foco])

  const v = nueva?.datos ?? ("datos" in recurso ? recurso.datos : undefined)
  const pedida = v && v !== INVALIDO && v.pedido ? v.codigo : null
  // El botón flotante de las demás páginas deja de ofrecer la cotización que ya se pidió; si recuerda otra, sigue igual.
  useEffect(() => { if (esDeLaCotizacion(enlaceDeCotizacion(), pedida)) recordarCotizacion(null) }, [pedida])

  /** yaExistia: después de un envío, el pedido resultó ser uno anterior. */
  const mostrar = (datos: VistaPedido | typeof INVALIDO, yaExistia = false) => {
    setNueva({ datos, en: new Date(), yaExistia })
    if (datos === INVALIDO || datos.pedido) setFoco({ id: "resultado" })
  }
  /** Muestra el formulario con un total que el cliente no ha visto: foco en el aviso y una pausa antes de aceptar clics. */
  const pausar = async () => {
    setFoco({ id: "aviso" })
    setFase("cambio")
    await new Promise((listo) => setTimeout(listo, PAUSA_MS))
  }
  const poner = <K extends keyof Formulario>(k: K, valor: Formulario[K], campo: string = k) => {
    setF((x) => ({ ...x, [k]: valor }))
    setCampos((x) => ({ ...x, [campo]: "", ...(k === "entrega" && { municipio: "", direccion: "" }) })) // al recoger, esos campos no están
  }

  if (v === INVALIDO) return <EnlaceInvalido />
  if (!v) {
    return (
      <Pagina titulo="Su pedido" migas={MIGAS}>
        {recurso.estado === "error" ? <EstadoError mensaje={recurso.mensaje} reintentar={recurso.recargar} />
          : recurso.estado === "sin_permiso" ? <EstadoError mensaje="No tiene permiso para ver esta información." />
            : <CargandoTarjetas n={2} />}
      </Pagina>
    )
  }
  const p = pantalla(v)
  const whatsapp = numero ? enlaceWhatsapp(numero, `https://wa.me/${numero}?text=${encodeURIComponent(saludoWhatsapp(v.codigo))}`) : null

  if (p.tipo === "pedido") {
    const e = estadoDePedido(p.pedido, v.plazo, (nueva?.en ?? recurso.cargadoEn)?.getTime() ?? 0, fecha)
    const yaExistia = nueva?.yaExistia ?? false
    const nota = notaDePedido(p.pedido.estado, yaExistia)
    return (
      <Pagina titulo="Su pedido" migas={MIGAS}>
        <div className="grid max-w-2xl gap-5">
          <section aria-labelledby="resultado" className={TARJETA}>
            <Insignia tono={e.tono}>{e.nombre}</Insignia>
            <h2 id="resultado" tabIndex={-1} aria-describedby={yaExistia ? "nota" : undefined} className="mt-2 text-xl font-extrabold text-navy outline-none">{e.titulo}</h2>
            {yaExistia && <p id="nota" className="mt-2 rounded-lg bg-[#fff5d9] px-3 py-2 text-sm text-[#7a5300]"><ConWhatsapp texto={nota} enlace={whatsapp} /></p>}
            <div className="mt-2 grid gap-2 text-sm">{e.lineas.map((l) => <p key={l}>{l}</p>)}</div>
            <dl className="mt-4 grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[130px_minmax(0,1fr)]">
              {v.codigo && <><dt className="font-semibold">Código</dt><dd>{v.codigo}</dd></>}
              <dt className="font-semibold">Entrega</dt><dd>{p.pedido.entrega === "domicilio" ? "Domicilio" : "Recoger en el local"}</dd>
              <dt className="font-semibold">Pedido el</dt><dd>{fecha(p.pedido.creado_en)}</dd>
            </dl>
            {nota && !yaExistia && <p className="mt-4 text-sm text-[#4e6072]"><ConWhatsapp texto={nota} enlace={whatsapp} /></p>}
          </section>
          <Detalle v={v} />
          {p.pedido.estado === "cancelado"
            ? <Link href="/solicitud/" className={buttonVariants({ variant: "acento", className: "justify-self-start" })}>Pedir el precio de nuevo</Link>
            : <Link href="/" className={buttonVariants({ variant: "outline", className: "justify-self-start" })}>Volver al catálogo</Link>}
        </div>
      </Pagina>
    )
  }

  if (p.tipo === "no_se_pide") {
    const revisarDeNuevo = async () => {
      setFase("enviando")
      setRevision("")
      try {
        const datos = await cargar()
        mostrar(datos)
        if (datos === INVALIDO || datos.pedido) return
        const cambio = cambioDeTotal(v.total, datos.total, pesos)
        if (datos.puede_pedir) {
          setAviso(cambio && `El total cambió. Revíselo antes de confirmar. ${cambio}`)
          if (cambio) await pausar()
          else setFoco({ id: "detalle-pedido" })
        } else if (datos.motivo !== v.motivo) { setAviso(""); setFoco({ id: "resultado" }) }
        else setRevision(cambio ? `El total cambió. ${cambio}` : `Sigue igual a las ${new Date().toLocaleTimeString("es-CO", { timeStyle: "short" })}.`)
      } catch (e) {
        setRevision(e instanceof ApiError ? e.message : "Ocurrió un error inesperado.")
      } finally {
        setFase("")
      }
    }
    return (
      <Pagina titulo="Su cotización" migas={MIGAS}>
        <div className="grid max-w-2xl gap-5">
          <section aria-labelledby="resultado" className={TARJETA}>
            <h2 id="resultado" tabIndex={-1} className="text-xl font-extrabold text-navy outline-none">{p.titulo}</h2>
            {/* Al enviar, la API dice qué referencias faltan; al cargar solo se sabe que no alcanza. */}
            <p className="mt-2 text-sm"><ConWhatsapp texto={v.motivo === "sin_unidades" && aviso ? aviso : p.texto} enlace={whatsapp} /></p>
            <div className="mt-4 flex flex-wrap gap-2.5">
              {p.pedirPrecio && <Link href="/solicitud/" className={buttonVariants({ variant: "acento" })}>Pedir el precio de nuevo</Link>}
              {p.revisable && <Button variant="outline" aria-disabled={fase !== ""} onClick={() => { if (!fase) revisarDeNuevo() }}>{fase === "enviando" ? "Revisando…" : "Revisar de nuevo"}</Button>}
              <Link href="/" className={buttonVariants({ variant: "outline" })}>Ir al catálogo</Link>
            </div>
            <p role="status" className="mt-2 text-sm text-[#4e6072] empty:mt-0">{revision}</p>
          </section>
          <Detalle v={v} vigencia={v.motivo === "vencida" ? "Venció el" : undefined} />
        </div>
      </Pagina>
    )
  }

  const total = p.total
  const mostrarCampos = (errores: Record<string, string>) => {
    const primero = primerError(errores)
    setCampos(errores)
    setAviso(primero ? "" : Object.values(errores)[0] ?? "Revise los datos e intente de nuevo.")
    setFoco({ id: primero ?? "aviso" })
  }

  async function enviar(e: React.FormEvent) {
    e.preventDefault()
    if (fase) return
    const errores = revisar(f)
    if (primerError(errores)) { mostrarCampos(errores); return }
    setFase("enviando")
    setCampos({})
    setAviso("")
    try {
      const r = await pedir(token, cuerpo(f, total))
      mostrar(r.datos, r.status === 200) // 201: lo creó este envío
    } catch (ex) {
      const error = ex instanceof ApiError ? ex : null
      const que = trasFallo(error?.status, sinRespuesta)
      if (que === "invalido") mostrar(INVALIDO)
      else if (que === "campos") mostrarCampos(error!.campos)
      else if (que === "recargar") await recargarTras(error!.message)
      else if (que === "comprobar") await comprobar(error!.message)
      else {
        if (que === "sin_respuesta") setSinRespuesta(true)
        setAviso(que === "mensaje" ? error!.message
          : "No sabemos si su pedido llegó. Intente de nuevo: no se duplicará. Si ya había llegado, valen los datos del primer envío.")
        setFoco({ id: "aviso" })
      }
    } finally {
      setFase("")
    }
  }

  /** 429 después de un envío sin respuesta: si aquel creó el pedido, se muestra; si no, el mensaje del límite. */
  async function comprobar(mensaje: string) {
    try {
      const datos = await cargar()
      if (datos === INVALIDO || datos.pedido) { mostrar(datos, true); return }
      setAviso(mensaje)
    } catch {
      setAviso(`${mensaje} Todavía no sabemos si su primer envío llegó: vuelva a abrir este enlace en unos minutos para verlo.`)
    }
    setFoco({ id: "aviso" })
  }

  /** 409: la cotización cambió. Se muestra como está ahora, se conserva lo escrito y hace falta otro clic. */
  async function recargarTras(mensaje: string) {
    try {
      const datos = await cargar()
      mostrar(datos, true)
      if (datos === INVALIDO || datos.pedido) return
      setAviso([mensaje, cambioDeTotal(total, datos.total, pesos)].filter(Boolean).join(" "))
      if (datos.puede_pedir) await pausar()
      else setFoco({ id: "resultado" })
    } catch {
      setAviso(`${mensaje} No pudimos actualizar esta página: revise su internet e intente de nuevo.`)
      setFoco({ id: "aviso" })
    }
  }

  const err = (k: string) => campos[k] && <span id={`${k}-error`} className="text-xs text-destructive">{campos[k]}</span>
  /** Error y ayuda del campo, en ese orden. */
  const describe = (k: string, ayuda?: string) => ({
    "aria-invalid": !!campos[k], "aria-describedby": [campos[k] && `${k}-error`, ayuda].filter(Boolean).join(" ") || undefined,
  })
  const domicilio = f.entrega === "domicilio"
  const mensaje = aviso || (primerError(campos) && "Revise los campos marcados.") // desaparece al corregir el último

  return (
    <Pagina titulo="Confirme su pedido" migas={MIGAS}>
      <div id="detalle-pedido" tabIndex={-1} className="grid max-w-2xl gap-5 outline-none">
        <Detalle v={v} vigencia="Válida hasta" />
        <form onSubmit={enviar} noValidate aria-label="Datos del pedido" className={TARJETA}>
          <fieldset disabled={fase !== ""} className="grid min-w-0 gap-4">
            <p className="text-xs text-[#5b6b7b]"><span className="text-destructive">*</span> Obligatorio</p>
            <fieldset className="grid min-w-0 gap-2" aria-describedby={campos.entrega ? "entrega-error" : undefined}>
              <legend className="mb-2 text-sm font-medium">¿Cómo lo recibe?</legend>
              <div className="grid gap-2 sm:grid-cols-2">
                {([["recoger", "Recoger en el local"], ["domicilio", "Domicilio"]] as const).map(([valor, texto]) => (
                  <label key={valor} className="flex min-h-11 items-center gap-2.5 rounded-lg border border-input px-3 text-sm has-checked:border-navy has-checked:bg-muted/60">
                    <input type="radio" name="entrega" id={valor === "recoger" ? "entrega" : undefined} value={valor} checked={f.entrega === valor}
                      onChange={() => poner("entrega", valor)} className="size-4 accent-navy" />
                    {texto}
                  </label>
                ))}
              </div>
              {err("entrega")}
              {/* Siempre está en la página: así el lector de pantalla anuncia el cambio de entrega. */}
              <p role="status" className="text-sm text-[#4e6072]">
                {domicilio ? "Complete el municipio y la dirección. El costo del domicilio se lo informa el asesor al llamar." : "Recójalo en el local cuando el asesor le confirme."}
              </p>
            </fieldset>

            <div className="grid gap-1.5"><Label htmlFor="telefono">Celular o teléfono<Req /></Label>
              <Input id="telefono" type="tel" inputMode="tel" required maxLength={40} autoComplete="tel" className="h-11" value={f.telefono}
                onChange={(e) => poner("telefono", e.target.value)} {...describe("telefono", "telefono-ayuda")} />
              {err("telefono")}
              <span id="telefono-ayuda" className="text-xs text-[#5b6b7b]">El asesor lo llama a este número.</span></div>

            {domicilio && <>
              <div className="grid gap-1.5"><Label htmlFor="municipio">Municipio<Req /></Label>
                <NativeSelect id="municipio" required autoComplete="address-level2" className="w-full [&>select]:h-11 [&>select]:text-base md:[&>select]:text-sm" value={f.municipio}
                  onChange={(e) => poner("municipio", e.target.value)} {...describe("municipio", "municipio-ayuda")}>
                  <NativeSelectOption value="">Elija…</NativeSelectOption>
                  {MUNICIPIOS.map((m) => <NativeSelectOption key={m} value={m}>{m}</NativeSelectOption>)}
                </NativeSelect>
                {err("municipio")}
                <span id="municipio-ayuda" className="text-xs text-[#5b6b7b]">Si está en otro municipio, recoja en el local.</span></div>
              <div className="grid gap-1.5"><Label htmlFor="direccion">Dirección<Req /></Label>
                <Input id="direccion" required maxLength={160} autoComplete="street-address" className="h-11" value={f.direccion}
                  onChange={(e) => poner("direccion", e.target.value)} {...describe("direccion")} />
                {err("direccion")}</div>
            </>}

            <div className="grid gap-1.5"><Label htmlFor="notas">Notas (opcional)</Label>
              <Textarea id="notas" maxLength={300} rows={2} value={f.notas} onChange={(e) => poner("notas", e.target.value)} {...describe("notas")} />
              {err("notas")}</div>

            <div className="grid gap-1.5">
              <div className="flex items-start gap-2 text-sm">
                <Checkbox id="acepta_datos" checked={f.acepta} aria-required onCheckedChange={(x) => poner("acepta", x === true, "acepta_datos")} {...describe("acepta_datos")} />
                <Label htmlFor="acepta_datos" className="leading-snug font-normal"><span>Autorizo usar mi teléfono y dirección para entregar este pedido<Req /></span></Label>
              </div>
              {err("acepta_datos")}
            </div>

            <p className="text-sm">Usted paga al recibir. Un asesor lo llama para confirmar.</p>
            {mensaje && <p id="aviso" role="alert" tabIndex={-1} className="rounded-lg bg-[#fdecec] px-3 py-2 text-sm text-[#b3261e] outline-none"><ConWhatsapp texto={mensaje} enlace={whatsapp} /></p>}
            <Button type="submit" variant="acento" className="h-auto min-h-12 w-full py-2 text-base whitespace-normal">
              {fase === "enviando" ? "Enviando…" : `Confirmar pedido por ${pesos(total)}`}
            </Button>
          </fieldset>
        </form>
      </div>
    </Pagina>
  )
}

const escucharHash = (cambio: () => void) => {
  const alCambiar = () => {
    // Editar solo lo que va después de # crea una entrada del historial que Next no conoce: al volver a ella desde otra página,
    // dejaría esa otra página en pantalla con la dirección del pedido. replaceState la registra, con la misma dirección.
    if (window.history.state === null) window.history.replaceState(null, "", window.location.href)
    cambio()
  }
  window.addEventListener("hashchange", alCambiar)
  return () => window.removeEventListener("hashchange", alCambiar)
}

export default function Pedido() {
  // null mientras se prepara la página: el servidor nunca ve lo que va después de #.
  const token = useSyncExternalStore<string | null>(escucharHash, () => tokenDeDireccion(window.location.pathname, window.location.hash), () => null)
  const [numero, setNumero] = useState<string | null>(null)
  useEffect(() => {
    api<{ whatsapp_numero: string | null }>("GET", "/api/contacto")
      .then((c) => setNumero(c.whatsapp_numero))
      .catch(() => {}) // sin número, «escríbanos» queda como texto
  }, [])

  // «Saltar al contenido» (encabezado) apunta a #contenido y reemplazaría el token: aquí solo mueve el foco.
  useEffect(() => {
    const saltar = (e: MouseEvent) => {
      if (!(e.target instanceof Element) || !e.target.closest('a[href="#contenido"]')) return
      e.preventDefault()
      const contenido = document.getElementById("contenido")
      contenido?.setAttribute("tabindex", "-1")
      contenido?.focus()
    }
    document.addEventListener("click", saltar)
    return () => document.removeEventListener("click", saltar)
  }, [])

  return (
    <>
      {/* React la lleva a <head>; metadata no se puede exportar desde un componente de cliente. */}
      <meta name="robots" content="noindex" />
      {token === null ? <Pagina titulo="Su pedido" migas={MIGAS}><CargandoTarjetas n={2} /></Pagina>
        : token ? <Contenido key={token} token={token} numero={numero} /> : <EnlaceInvalido />}
    </>
  )
}
