// Reglas de la bandeja que no necesitan el navegador. La API decide: lo de aquí solo explica lo que ella responde.
import type { ItemSolicitud, PedidoBandeja, SolicitudBandeja } from "@/lib/api"

/** Compras confirmadas por WhatsApp. Si falla el correo al vendedor, el equipo las busca en la bandeja (docs/make-paso-a-paso.md, pasos 8 y 9). */
export const compraConfirmada = (s: Pick<SolicitudBandeja, "estado_conversacion">) => s.estado_conversacion === "compra_confirmada"

const pedidoPorConfirmar = (s: SolicitudBandeja) => !!s.pedido && !s.pedido.confirmado_en

/** Gerencia reasigna compras de WhatsApp abiertas. Un pedido web no lleva vendedor. */
export const puedeCambiarVendedor = (s: SolicitudBandeja, esGerencia: boolean) =>
  esGerencia && compraConfirmada(s) && s.estado === "precio_enviado" && !s.pedido

// ---------- Listas e indicadores ----------

const MAXIMO = 100 // el tope de la API por lista

/** Filtra sin ordenar: el orden es el de la API. No busca en el teléfono, la dirección ni las notas. */
export function buscar(lista: SolicitudBandeja[], texto: string): SolicitudBandeja[] {
  const q = texto.trim().toLowerCase()
  return lista.filter((s) => !q || [s.cliente, s.correo, s.codigo, s.vendedor, s.vehiculo_marca, s.vehiculo_linea, ...s.items.map((i) => `${i.sku} ${i.producto} ${i.producto_hoy ?? ""}`), `#${s.id}`]
    .join(" ").toLowerCase().includes(q))
}

/** El nombre que aceptó el cliente y, si cambió, el de hoy (BR-21). */
export const nombreProducto = (i: ItemSolicitud) => i.producto + (i.producto_hoy ? ` (hoy se llama «${i.producto_hoy}»)` : "")

export const cuenta = (lista: unknown[]) => (lista.length >= MAXIMO ? `${MAXIMO}+` : String(lista.length))

export const avisoCorte = (lista: unknown[]) =>
  lista.length >= MAXIMO ? `Se muestran las primeras ${MAXIMO} solicitudes y puede haber más. La búsqueda solo revisa estas.` : ""

/** Un indicador que sale de una lista cortada es un mínimo. */
const contar = (lista: SolicitudBandeja[], cumple: (s: SolicitudBandeja) => unknown) =>
  `${lista.filter(cumple).length}${lista.length >= MAXIMO ? "+" : ""}`

/** Una solicitud con precio puede estar en las dos listas (pedido por confirmar o correo pendiente): cuenta en «Requieren acción»,
 *  no en porCerrar. Se mira en la solicitud y no en la otra lista, que puede llegar cortada. */
export function resumen({ pendientes, abiertas }: Datos) {
  const repetida = (s: SolicitudBandeja) => !!s.envio_pendiente || pedidoPorConfirmar(s)
  const propias = abiertas.filter((s) => !repetida(s)) // las del número y las del detalle son las mismas
  return {
    sinResponder: contar(pendientes, (s) => s.estado === "en_bandeja"),
    porConfirmar: pendientes.filter(pedidoPorConfirmar).length,
    urgentes: contar(pendientes, (s) => s.urgencia === "alta"),
    correos: contar(pendientes, (s) => s.envio_pendiente),
    porCerrar: contar(abiertas, (s) => !repetida(s)),
    repetidas: abiertas.length - propias.length,
    compras: propias.filter((s) => compraConfirmada(s) && !s.pedido?.confirmado_en).length,
    confirmados: propias.filter((s) => s.pedido?.confirmado_en).length,
  }
}

const n = (cantidad: number, uno: string, varios: string) => `${cantidad} ${cantidad === 1 ? uno : varios}`

export const detalleSinResponder = (porConfirmar: number) =>
  porConfirmar ? `Y ${n(porConfirmar, "pedido web", "pedidos web")} por confirmar` : "Sin precio automático"

/** Detalle del indicador «Por cerrar»: avisa de lo que el cliente ya confirmó aunque esté abierta otra pestaña. */
export function detallePorCerrar({ compras, confirmados, repetidas }: { compras: number; confirmados: number; repetidas: number }) {
  const listas = [confirmados && n(confirmados, "pedido web confirmado", "pedidos web confirmados"),
    compras && n(compras, "compra confirmada por WhatsApp", "compras confirmadas por WhatsApp")].filter(Boolean)
  return [...(listas.length ? listas : ["Con precio, sin resultado"]), ...(repetidas ? [`sin contar ${n(repetidas, "que ya está", "que ya están")} en «Requieren acción»`] : [])].join(" · ")
}

// ---------- Unidades apartadas por otros pedidos (BR-14, BR-15 y BR-19) ----------

const apartadas = (i: ItemSolicitud) => ({ otros: i.reservado_otros ?? 0, confirmadas: i.reservado_otros_confirmado ?? 0 })

export function textoReservado(i: ItemSolicitud): string {
  const { otros, confirmadas } = apartadas(i)
  if (!otros) return ""
  const total = `${n(otros, "reservada", "reservadas")} para otros`
  if (!confirmadas) return `${total}, sin confirmar`
  if (confirmadas >= otros) return `${total} y ${otros === 1 ? "confirmada: no se puede" : "confirmadas: no se pueden"} usar`
  return `${total}: ${n(confirmadas, "confirmada, que no se puede usar,", "confirmadas, que no se pueden usar,")} y ${otros - confirmadas} sin confirmar`
}

/** Si alcanza para vender: "con_aviso" usaría lo apartado sin confirmar. propio: el pedido de esta solicitud ya está confirmado y
 *  sus unidades se entregan sin aviso. */
export function alcance(i: ItemSolicitud, propio = false): "alcanza" | "con_aviso" | "falta" {
  const { otros, confirmadas } = apartadas(i)
  const saldo = i.existencias ?? 0
  if (saldo - confirmadas < i.cantidad) return "falta"
  return !propio && saldo - otros < i.cantidad ? "con_aviso" : "alcanza"
}

// ---------- Pedido web y crédito (SR-34) ----------

export const condicionPago = (s: SolicitudBandeja) =>
  s.dias_credito ? `${s.condicion_pago} a ${s.dias_credito} días` : s.condicion_pago ?? ""

/** Vacío si no es un pedido web de un cliente con crédito. Vale para confirmarlo y para cerrarlo como venta. */
export const recordatorioCredito = (s: SolicitudBandeja) =>
  s.pedido && s.dias_credito
    ? `Cliente con crédito a ${s.dias_credito} días. Antes de confirmar o entregar, llame a un contacto que ya esté en los registros de la empresa, nunca al teléfono del pedido, o exija pago de contado.`
    : ""

export const textoConfirmar = (s: SolicitudBandeja) =>
  (s.dias_credito ? "Confirme solo después de hablar con un contacto que ya esté en los registros de la empresa, o si acuerda pago de contado:"
    : "Confirme después de hablar con el cliente:") + " las unidades quedan apartadas hasta que cierre la solicitud."

export const textoEntrega = (p: PedidoBandeja) => (p.entrega === "domicilio" ? "Domicilio" : "Recoge en el local")

export const textoReserva = (p: PedidoBandeja, fecha: (iso: string) => string) =>
  p.confirmado_en ? "Unidades apartadas hasta que cierre la solicitud"
    : p.reserva_vencida ? "Reserva vencida: revise existencias" : `Unidades apartadas hasta ${fecha(p.reservado_hasta)}`

/** null si no son los 10 dígitos que guarda la API: lo escribió el cliente. */
export const enlaceTelefono = (telefono: string | null) => (/^\d{10}$/.test(telefono ?? "") ? `tel:+57${telefono}` : null)

// ---------- Diálogos: confirmar el pedido y cerrar ----------

type Datos = { pendientes: SolicitudBandeja[]; abiertas: SolicitudBandeja[] }

/** La solicitud como llegó en la última carga: un diálogo no guarda una copia. */
export const porId = ({ pendientes, abiertas }: Datos, id: number) => [...abiertas, ...pendientes].find((s) => s.id === id)

const algunaCortada = ({ pendientes, abiertas }: Datos) => pendientes.length >= MAXIMO || abiertas.length >= MAXIMO

/** La solicitud de un diálogo abierto. Si no aparece y hay una lista cortada puede seguir abierta fuera de las 100: valen los últimos
 *  datos que se vieron y decide la API. Con las listas completas, ya no está. */
export const enDialogo = (datos: Datos, id: number, ultima: SolicitudBandeja | null) =>
  porId(datos, id) ?? (ultima?.id === id && algunaCortada(datos) ? ultima : undefined)

export const avisoFuera = (datos: Datos, id: number) =>
  algunaCortada(datos) && !porId(datos, id)
    ? `Esta solicitud no está entre las primeras ${MAXIMO}: puede seguir abierta o puede que otra persona la haya cerrado. Se muestran los últimos datos; el sistema los revisa al enviar.` : ""

/** Por qué el diálogo ya no puede actuar; vacío si puede. */
export const impedimento = (s: SolicitudBandeja | undefined, dialogo: "pedido" | "cierre") =>
  !s ? "Esta solicitud ya no aparece en la bandeja: puede que otra persona la haya cerrado. Cierre esta ventana y búsquela en «Cerradas»."
    : dialogo === "pedido" && !pedidoPorConfirmar(s) ? "Este pedido ya está confirmado. Cierre esta ventana: no hay nada más que hacer aquí." : ""

const CAMPO = "usar_apartadas_sin_confirmar" // BR-19

export type Cierre = {
  id: number; resultado: "ganada" | "perdida"; motivo: string; sku: string; cantidad: string
  /** Aviso de la API sobre las unidades apartadas sin confirmar que usaría exactamente esta venta, y esas unidades por sku */
  aviso: string
  unidades: Record<string, number>
  /** Vacío si no se ha aceptado el aviso; si no, los datos de la solicitud que se veían al aceptarlo */
  aceptado: string
  error: string
}

const SIN_AVISO = { aviso: "", unidades: {}, aceptado: "", error: "" }

export const cierreNuevo = (id: number, resultado: Cierre["resultado"]): Cierre =>
  ({ id, resultado, motivo: "", sku: "", cantidad: "1", ...SIN_AVISO })

/** Otra venta necesita otro aviso. */
export const cambiarVenta = (c: Cierre, cambio: Partial<Pick<Cierre, "resultado" | "motivo" | "sku" | "cantidad">>): Cierre =>
  ({ ...c, ...cambio, ...SIN_AVISO })

const datosDe = (s: SolicitudBandeja) => JSON.stringify({ ...s, fotos: undefined }) // la dirección firmada de una foto cambia en cada carga

export const aceptar = (c: Cierre, s: SolicitudBandeja, acepta: boolean): Cierre => ({ ...c, aceptado: acepta ? datosDe(s) : "" })

/** Si los datos cambiaron después de aceptar, la aceptación no vale. Lo que se escribió se conserva. */
export const conDatos = (c: Cierre, s: SolicitudBandeja): Cierre =>
  c.aceptado && c.aceptado !== datosDe(s)
    ? { ...c, ...SIN_AVISO, error: "La solicitud cambió después de que usted aceptó. Revise los datos y registre la venta otra vez." } : c

/** La aceptación vale para un solo envío: si la API lo rechaza, se vuelve a preguntar con el aviso que traiga. Las unidades vienen
 *  en `<campo>.<sku>`; sin ellas el aviso no se puede aceptar. */
export function trasRechazo(c: Cierre, error: string, campos: Record<string, string>): Cierre {
  const unidades = Object.fromEntries(Object.entries(campos).filter(([k]) => k.startsWith(`${CAMPO}.`)).map(([k, v]) => [k.slice(CAMPO.length + 1), Number(v)]))
  return { ...c, ...SIN_AVISO, error, unidades, aviso: Object.keys(unidades).length ? campos[CAMPO] ?? "" : "" }
}

export function cuerpoCierre({ resultado, motivo, sku, cantidad, aviso, unidades, aceptado }: Cierre) {
  const ganada = resultado === "ganada"
  return {
    resultado, motivo: ganada ? null : motivo,
    items_adicionales: ganada && sku ? [{ sku: sku.toUpperCase(), cantidad: Number(cantidad) }] : [],
    ...(ganada && aviso && aceptado && { [CAMPO]: unidades }),
  }
}

// ---------- Existencias y auditoría ----------

export const textoReservadas = (reservado: number | undefined) => (reservado ? n(reservado, "reservada", "reservadas") : "")

/** Valores con listas u objetos de la auditoría, p. ej. {"FR-101": 2} → «2 de FR-101». */
export function textoAnidado(campo: string, v: unknown): string {
  if (v === null || v === undefined || v === "") return "—"
  if (typeof v !== "object") return campo === "pedidos_afectados" ? `#${v}` : String(v)
  const partes = Array.isArray(v) ? v.map((x) => textoAnidado(campo, x))
    : Object.entries(v).map(([k, x]) => {
      const texto = textoAnidado("", x)
      return typeof x === "object" && x !== null ? `${k}: (${texto})` : campo === "apartadas_sin_confirmar" ? `${texto} de ${k}` : `${k}: ${texto}`
    })
  return partes.join(", ") || "—"
}
