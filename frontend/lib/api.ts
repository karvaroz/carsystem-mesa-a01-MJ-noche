// Cliente de la API de FastAPI (mismo origen). El CSRF viaja en X-CSRF-Token (doble envío, SR-11).

import type { Foto } from "@/lib/fotos"

export class ApiError extends Error {
  status: number
  campos: Record<string, string>
  constructor(mensaje: string, status: number, campos: Record<string, string> = {}) {
    super(mensaje)
    this.status = status
    this.campos = campos
  }
}

function cookie(nombre: string): string {
  const fila = document.cookie.split("; ").find((c) => c.startsWith(nombre + "="))
  return fila ? decodeURIComponent(fila.split("=")[1]) : ""
}

type Metodo = "GET" | "POST" | "PUT" | "PATCH" | "DELETE"

export async function api<T = unknown>(metodo: Metodo, url: string, cuerpo?: unknown, extra: Record<string, string> = {}): Promise<T> {
  return (await apiConEstado<T>(metodo, url, cuerpo, extra)).datos
}

/** Como api, para quien distingue 200 de 201 o necesita cortar la espera. */
export async function apiConEstado<T>(
  metodo: Metodo,
  url: string,
  cuerpo?: unknown,
  extra: Record<string, string> = {},
  signal?: AbortSignal
): Promise<{ status: number; datos: T }> {
  const headers: Record<string, string> = { Accept: "application/json", ...extra }
  if (cuerpo !== undefined) headers["Content-Type"] = "application/json"
  if (metodo !== "GET") headers["X-CSRF-Token"] = cookie("carsystem_csrf")
  const r = await fetch(url, {
    method: metodo,
    headers,
    credentials: "same-origin",
    body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    signal,
  })
  if (r.status === 204) return { status: r.status, datos: null as T }
  const datos = await r.json().catch(() => ({}))
  if (!r.ok) {
    throw new ApiError(datos?.error?.mensaje ?? "Ocurrió un error.", r.status, datos?.error?.campos ?? {})
  }
  return { status: r.status, datos }
}

export const pesos = (v: number | null | undefined) =>
  v == null
    ? "—"
    : new Intl.NumberFormat("es-CO", { style: "currency", currency: "COP", maximumFractionDigits: 0 }).format(v)

export const fecha = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("es-CO", { dateStyle: "short", timeStyle: "short" }) : "—"

/** Día calendario 'AAAA-MM-DD' → '2/12/2026', sin pasar por zonas horarias. */
export const dia = (d: string | null | undefined) => (d ? d.slice(0, 10).split("-").reverse().map(Number).join("/") : "—")

export type Rol = "asesor" | "gerencia"
export type Usuario = { usuario: string; rol: Rol }

export type Producto = {
  sku: string
  producto: string
  categoria: string
  precio_cop: number
  marca_repuesto: string | null
  disponible: boolean
  requiere_asesor: boolean | null
  notas: string[]
  fotos?: Foto[] // falta mientras responde una API anterior a ADR-008 (despliegue en curso)
}

/** Respuesta de GET /api/catalogo/{sku}. marca y linea llegan como '' cuando no aplican; requiere_asesor llega como 0/1. */
export type Ficha = Omit<Producto, "requiere_asesor" | "notas"> & {
  especificacion: string | null
  referencia_fabricante: string
  garantia_meses: number
  compatibilidades: {
    marca: string; linea: string; anio_desde: number | null; anio_hasta: number | null
    motor: string | null; nota: string | null; requiere_asesor: number
  }[]
}

/** Respuestas a «¿Cómo nos conoció?»: las mismas que acepta la API (app/api/solicitudes.py). */
export const ORIGENES = ["Cliente recurrente", "Publicación Instagram", "Pauta Instagram", "Publicación Facebook",
  "Perfil de Google", "Referido", "Difusión WhatsApp talleres", "Otro"]

export type Cliente = {
  id: string; nombre: string; segmento: "Taller" | "Particular"; ciudad: string | null
  condicion_pago: string; dias_credito: number; tiene_correo: number
}

export type ItemSolicitud = {
  sku: string
  producto: string
  cantidad: number
  precio_unitario: number | null
  existencias?: number
  /** Solo en la bandeja: con un pedido web, producto es el nombre que aceptó el cliente; este es el de hoy si cambió (BR-21) */
  producto_hoy?: string | null
  /** Solo en la bandeja: unidades que apartan los pedidos web activos de otras solicitudes, y cuántas son de pedidos confirmados */
  reservado_otros?: number
  reservado_otros_confirmado?: number
}

/** Pedido web como lo ve el personal en una solicitud abierta. El teléfono lo escribió quien tenía el enlace (SR-34). */
export type PedidoBandeja = {
  entrega: "recoger" | "domicilio"
  telefono: string | null
  telefono_verificado: boolean
  municipio: string | null
  direccion: string | null
  notas: string | null
  creado_en: string
  reservado_hasta: string
  reserva_vencida: boolean
  confirmado_en: string | null
}

/** Pedido web como lo ve el cliente: sin teléfono, municipio, dirección ni notas. */
export type PedidoCliente = {
  estado: "recibido" | "confirmado" | "entregado" | "cancelado"
  entrega: "recoger" | "domicilio"
  creado_en: string
  reservado_hasta: string
}

/** Respuesta de GET y POST /api/pedido (app/reglas/pedidos.py, vista). plazo solo llega en el POST y mientras esté recibido. */
export type VistaPedido = {
  codigo: string | null
  estado: SolicitudBandeja["estado"]
  total: number | null
  vigencia_hasta: string | null
  items: ItemSolicitud[]
  puede_pedir: boolean
  motivo?: "ya_pedida" | "cerrada" | "sin_precio" | "whatsapp" | "vencida" | "sin_unidades"
  pedido?: PedidoCliente
  plazo?: string
}

export type SolicitudBandeja = {
  id: number
  codigo: string | null
  estado: "en_bandeja" | "precio_enviado" | "ganada" | "perdida"
  canal: string
  urgencia: "alta" | "media" | "baja" | null
  borrador_ia: string | null
  datos_faltantes: string | null
  motivo_bandeja: string | null
  mensaje_cliente: string | null
  vehiculo_marca: string | null
  vehiculo_linea: string | null
  vehiculo_anio: number | null
  valor_cotizado: number | null
  vigencia_hasta: string | null
  first_message_at: string
  envio_pendiente: number
  estado_conversacion: "sin_whatsapp" | "abierta" | "confirmando" | "compra_confirmada"
  /** Vendedor asignado al confirmar la compra por WhatsApp; gerencia puede cambiarlo después */
  vendedor: string | null
  vendedor_id: number | null
  /** 1 si está abierta y tiene mensajes de WhatsApp guardados */
  tiene_conversacion: number
  cliente: string
  segmento: string
  // condicion_pago, dias_credito y pedido faltan mientras responde una API anterior al pedido web (despliegue en curso)
  condicion_pago?: string
  dias_credito?: number
  /** null sin pedido web y en las cerradas */
  pedido?: PedidoBandeja | null
  correo: string | null
  /** 1 si alguien del equipo guardó el borrador: ya no es el texto de la IA */
  borrador_editado: number
  motivo_perdida: string | null
  valor_venta: number | null
  cerrada_en: string | null
  cerrada_por: string | null
  items: ItemSolicitud[]
  fotos?: Foto[]
}

/** Enlace de correo. La dirección también se codifica: la escribió el cliente y no debe agregar destinatarios ni texto. */
export function mailto(correo: string, asunto: string, cuerpo = "") {
  const para = correo.split("@").map(encodeURIComponent).join("@")
  return `mailto:${para}?subject=${encodeURIComponent(asunto)}${cuerpo && `&body=${encodeURIComponent(cuerpo)}`}`
}
