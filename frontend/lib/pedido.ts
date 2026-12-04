// Reglas de la página del pedido (/pedido/#<token>) que no necesitan el navegador. La API vuelve a validar todo (app/api/pedidos.py).
import type { PedidoCliente, VistaPedido } from "@/lib/api"

/** Los de la API (BR-17). */
export const MUNICIPIOS = ["Medellín", "Bello", "Itagüí", "Envigado", "Sabaneta"]

export type Formulario = { entrega: "recoger" | "domicilio"; telefono: string; municipio: string; direccion: string; notas: string; acepta: boolean }
export const VACIO: Formulario = { entrega: "recoger", telefono: "", municipio: "", direccion: "", notas: "", acepta: false }

/** El token que va después de #, o "" si el enlace está dañado. Solo caracteres que caben en un encabezado:
 *  con otros, fetch fallaría y parecería un problema de conexión. */
export function tokenDeHash(hash: string): string {
  try {
    const t = decodeURIComponent(hash.replace(/^#/, ""))
    return /^[\w:.-]{1,200}$/.test(t) ? t : ""
  } catch {
    return "" // % suelto
  }
}

/** El token de la dirección. null si todavía no es la del pedido: al llegar desde otra página, Next la pinta antes de cambiar la
 *  dirección, y sin esto se vería un instante «Este enlace no es válido». */
export const tokenDeDireccion = (ruta: string, hash: string): string | null => (/^\/pedido\/?$/.test(ruta) ? tokenDeHash(hash) : null)

/** Ruta interna al pedido. De pedido_url solo se usa el token: el dominio puede ser otro (APP_URL). Una API anterior no lo manda. */
export function enlaceAPedido(pedidoUrl: string | null | undefined): string | null {
  if (!pedidoUrl || !URL.canParse(pedidoUrl)) return null
  const token = tokenDeHash(new URL(pedidoUrl).hash)
  return token ? `/pedido/#${token}` : null
}

type NoSePide = { titulo: string; texto: string; revisable: boolean; pedirPrecio: boolean }
const NO_SE_PIDE: Record<string, NoSePide> = {
  cerrada: { titulo: "Esta cotización ya está cerrada", texto: "Si necesita los repuestos, pida el precio de nuevo.", revisable: false, pedirPrecio: true },
  sin_precio: { titulo: "Un asesor todavía está revisando su solicitud", texto: "Cuando tenga el precio, podrá confirmar el pedido en este mismo enlace.", revisable: true, pedirPrecio: false },
  whatsapp: { titulo: "Ya confirmó esta compra por WhatsApp", texto: "No tiene que pedirla otra vez aquí. Si quiere cambiar algo, escriba en ese mismo chat.", revisable: false, pedirPrecio: false },
  vencida: { titulo: "Su cotización venció", texto: "Pida el precio de nuevo para confirmar el pedido.", revisable: false, pedirPrecio: true },
  sin_unidades: { titulo: "Ya no hay unidades suficientes", texto: "Al menos un repuesto de esta cotización no alcanza para su pedido.", revisable: true, pedirPrecio: true },
}
const OTRO: NoSePide = { titulo: "Esta cotización no se puede pedir ahora", texto: "Escríbanos o acérquese al mostrador y le ayudamos.", revisable: true, pedirPrecio: false }

export type Pantalla =
  | { tipo: "formulario"; total: number }
  | { tipo: "pedido"; pedido: PedidoCliente }
  | ({ tipo: "no_se_pide" } & NoSePide)

export function pantalla(v: VistaPedido): Pantalla {
  if (v.pedido) return { tipo: "pedido", pedido: v.pedido }
  if (v.puede_pedir && v.total != null) return { tipo: "formulario", total: v.total }
  return { tipo: "no_se_pide", ...(NO_SE_PIDE[v.motivo ?? ""] ?? OTRO) }
}

/** Los 10 dígitos. Además de lo que quita la API, quita los caracteres invisibles que agregan los contactos del celular al copiar. */
const digitos = (telefono: string) => telefono.replace(/[\s().\p{Pd}\p{Cf}]/gu, "").replace(/^\+?57(?=\d{10}$)/, "")

/** Errores por campo, con el nombre del campo y el mensaje de la API. */
export function revisar(f: Formulario): Record<string, string> {
  const c: Record<string, string> = {}
  if (!/^(3\d{9}|60\d{8})$/.test(digitos(f.telefono))) c.telefono = "Escriba un teléfono de 10 dígitos."
  if (f.entrega === "domicilio") {
    if (!MUNICIPIOS.includes(f.municipio)) c.municipio = "Elija el municipio."
    if (!/[\p{L}\p{N}]/u.test(f.direccion)) c.direccion = "Escriba la dirección de entrega."
  }
  if (!f.acepta) c.acepta_datos = "Necesitamos su autorización para entregar el pedido."
  return c
}

/** Lo que se envía. total es el que se mostró en el botón. Al recoger, el municipio y la dirección no salen del navegador. */
export function cuerpo(f: Formulario, total: number) {
  const notas = f.notas.trim()
  return {
    entrega: f.entrega, telefono: digitos(f.telefono),
    ...(f.entrega === "domicilio" && { municipio: f.municipio, direccion: f.direccion.trim() }),
    ...(notas && { notas }),
    total_esperado: total, acepta_datos: f.acepta,
  }
}

const ORDEN = ["entrega", "telefono", "municipio", "direccion", "notas", "acepta_datos"]
export const primerError = (campos: Record<string, string>): string | null => ORDEN.find((k) => campos[k]) ?? null

/** Qué hacer si falla el envío. Sin estado (se cortó la conexión o se acabó la espera) o con un 5xx no se sabe si el pedido quedó
 *  guardado. sinRespuesta: un envío anterior quedó así; un 429 se responde antes de mirar si el pedido existe, y hay que comprobarlo. */
export function trasFallo(status: number | undefined, sinRespuesta = false): "invalido" | "recargar" | "campos" | "mensaje" | "comprobar" | "sin_respuesta" {
  if (!status || status >= 500) return "sin_respuesta"
  return status === 404 ? "invalido" : status === 409 ? "recargar" : status === 422 ? "campos" : status === 429 && sinRespuesta ? "comprobar" : "mensaje"
}

export const cambioDeTotal = (antes: number | null, ahora: number | null, pesos: (n: number) => string) =>
  antes == null || ahora == null || ahora === antes ? "" : `Antes era ${pesos(antes)} y ahora es ${pesos(ahora)}.`

type EstadoPedido = { nombre: string; tono: "info" | "ok" | "neutro"; titulo: string; lineas: string[] }

/** Textos del pedido. plazo solo llega al crearlo: al recargar no se promete otra hora. */
export function estadoDePedido(p: PedidoCliente, plazo: string | undefined, ahora: number, fecha: (iso: string) => string): EstadoPedido {
  const domicilio = p.entrega === "domicilio"
  switch (p.estado) {
    case "confirmado":
      return { nombre: "Confirmado", tono: "ok", titulo: "Su pedido está confirmado",
        lineas: [domicilio ? "Se lo entregamos a domicilio. Usted paga al recibir." : "Recójalo en el local. Usted paga al recibir."] }
    case "entregado":
      return { nombre: "Entregado", tono: "ok", titulo: "Su pedido ya se entregó", lineas: ["Gracias por su compra."] }
    case "cancelado":
      return { nombre: "Cancelado", tono: "neutro", titulo: "Este pedido se canceló", lineas: ["Si todavía necesita los repuestos, pida el precio de nuevo."] }
    default: {
      const hasta = `Apartamos las unidades hasta ${fecha(p.reservado_hasta)}`
      return { nombre: "Recibido", tono: "info", titulo: "Recibimos su pedido", lineas: [
        `Un asesor lo llama ${plazo ? plazo + " " : ""}para confirmar. Usted paga al recibir.`,
        ...(domicilio ? ["El costo del domicilio se lo informa el asesor al llamar."] : []),
        Date.parse(p.reservado_hasta) > ahora ? hasta.replace(/\.?$/, ".") // la hora puede terminar en «p. m.»
          : `${hasta} y ese plazo ya pasó. Su pedido sigue abierto: el asesor revisa si todavía hay unidades.`,
      ] }
    }
  }
}

/** Qué decir de los datos de entrega, que la página no puede mostrar (SR-33). yaExistia: el envío no creó el pedido, ya estaba. */
export function notaDePedido(estado: PedidoCliente["estado"], yaExistia: boolean): string {
  const abierto = estado === "recibido" || estado === "confirmado"
  if (yaExistia) {
    return "Este pedido ya estaba registrado: valen los datos de entrega del primer envío."
      + (abierto ? " Para cambiarlos, escríbanos o acérquese al mostrador con el código de su cotización." : "")
  }
  return estado === "recibido" ? "Guarde este enlace para ver cómo va. Si algún dato quedó mal, escríbanos o acérquese al mostrador con el código." : ""
}

/** Antes, «escríbanos» y después, para enlazar la palabra a WhatsApp; null si no está. */
export function partirEscribanos(texto: string): [string, string, string] | null {
  const m = /escríbanos/i.exec(texto)
  return m && [texto.slice(0, m.index), m[0], texto.slice(m.index + m[0].length)]
}

/** Solo el código: nunca el token ni los datos de entrega. */
export const saludoWhatsapp = (codigo: string | null) => `Hola, tengo una pregunta sobre mi pedido o cotización${codigo ? ` ${codigo}` : ""}`

/** Si el enlace de WhatsApp que recuerda la pestaña (o un texto) lleva exactamente este código: COT-1 no es COT-10. */
export function esDeLaCotizacion(enlace: string | null, codigo: string | null): boolean {
  if (!enlace || !codigo) return false
  const texto = URL.canParse(enlace) ? new URL(enlace).searchParams.get("text") ?? "" : enlace
  return texto.match(/\bCOT-[A-Z0-9]+/g)?.includes(codigo) ?? false
}
