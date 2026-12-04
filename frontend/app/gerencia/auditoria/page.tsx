"use client"

import { useCallback, useState } from "react"
import type { DriveStep } from "driver.js"

import { BotonGuia } from "@/components/boton-guia"
import { CargandoTabla, EstadoError, EstadoVacio, SinPermiso } from "@/components/estados"
import { BarraHerramientas, claseCampo } from "@/components/kpi"
import { Pagina } from "@/components/pagina"
import { useManejarError, useRecurso } from "@/components/recurso"
import { TablaDatos } from "@/components/tabla-datos"
import { Button } from "@/components/ui/button"
import { api, fecha, pesos } from "@/lib/api"
import { textoAnidado } from "@/lib/bandeja"
import { tituloRegla } from "@/lib/diagnostico"

type Fila = { id: number; creado_en: string; usuario: string | null; accion: string; tabla: string; registro_id: string | null; antes: string | null; despues: string | null }

const ACCIONES: Record<string, string> = {
  login: "Inició sesión", bloqueo_login: "Bloqueo por intentos fallidos", cambiar_contrasena: "Cambió su contraseña",
  restablecer_contrasena: "Fijó su contraseña con un enlace", enviar_restablecimiento: "Envió un enlace de contraseña", contrasena_temporal: "Fijó una contraseña temporal",
  cambiar_precio: "Cambió un precio", crear_regla: "Creó una regla de precio", editar_regla: "Editó una regla de precio",
  entrada_stock: "Registró una entrada de mercancía", conteo_stock: "Registró un conteo físico",
  editar_borrador: "Editó una respuesta", confirmar_precio: "Confirmó un precio", cierre_ganada: "Cerró una venta", cierre_perdida: "Cerró como perdida",
  registrar_solicitud: "Registró una cotización", crear_cliente: "Creó un cliente", cambiar_cliente: "Corrigió un cliente", agregar_correo_cliente: "Agregó el correo de un cliente", crear_campana: "Creó una campaña", editar_campana: "Editó una campaña",
  crear_pregunta: "Agregó una pregunta de la IA", editar_pregunta: "Editó una pregunta de la IA",
  crear_pqr: "Registró una PQR", editar_pqr: "Corrigió una PQR", cerrar_pqr: "Cerró una PQR", reabrir_pqr: "Reabrió una PQR",
  crear_producto: "Creó un producto", cambiar_producto: "Cambió un producto",
  crear_festivo: "Agregó un festivo", editar_festivo: "Cambió un festivo", eliminar_festivo: "Eliminó un festivo",
  crear_proveedor: "Agregó un proveedor", editar_proveedor: "Cambió el nombre de un proveedor",
  crear_empleado: "Agregó una persona al equipo", editar_empleado: "Cambió los datos de una persona del equipo", editar_area: "Cambió un área",
  crear_herramienta: "Agregó una herramienta", editar_herramienta: "Cambió una herramienta", editar_etapa: "Cambió una etapa del proceso",
  resolver_dato: "Marcó un problema de datos como resuelto", reabrir_dato: "Dejó pendiente un problema de datos",
  subir_foto: "Agregó una foto", eliminar_foto: "Eliminó una foto",
  correo_manual: "Escribió al cliente por su cuenta", baja_seguimiento: "Cliente se dio de baja",
  pedido_web: "Recibió un pedido web", confirmar_pedido: "Confirmó un pedido web", borrar_datos_pedido: "Borró los datos de entrega de un pedido web",
  compra_whatsapp: "Compra confirmada por WhatsApp", reasignar_vendedor: "Reasignó el vendedor", cambiar_vendedor: "Cambió un vendedor",
  crear_usuario: "Creó un usuario", crear_usuario_consola: "Creó un usuario (consola)", cambiar_usuario: "Cambió un usuario",
}
/** Filas que registró la base sin una acción de la aplicación: cargas, llegada de solicitudes o cambios hechos por fuera. */
const TECNICAS: Record<string, string> = { INSERT: "Se creó", UPDATE: "Se modificó", DELETE: "Se eliminó" }
const OBJETOS: Record<string, string> = {
  solicitudes: "Solicitud", productos: "Producto", existencias: "Existencias de", reglas_precio: "Regla de precio", usuarios: "Usuario n.º",
  sesiones: "Usuario n.º", cierres: "Cierre", conteos_inventario: "Conteo", vendedores: "Vendedor", imagenes: "Foto n.º",
  clientes: "Cliente", campanas: "Campaña", conocimiento: "Pregunta n.º", proveedores: "Proveedor n.º", compatibilidades: "Vehículos de", festivos: "Festivo",
  empleados: "Persona", areas: "Área", herramientas: "Herramienta n.º", etapas_proceso: "Etapa", calidad_datos: "Problema de datos n.º",
}
const CAMPOS: Record<string, string> = {
  precio_cop: "Precio", valor_cotizado: "Valor cotizado", valor_cop: "Valor", estado: "Estado", motivo: "Motivo", rol: "Rol", activo: "Activo", usuario: "Usuario",
  borrador: "Respuesta", porcentaje: "Porcentaje", subtotal_minimo_cop: "Pedido desde", segmento: "Segmento", sku: "SKU", tipo: "Tipo", vigente_desde: "Desde", vigente_hasta: "Hasta", correo: "Correo",
  contrasena: "Contraseña", invitacion: "Con invitación", existencias: "Existencias", nota: "Motivo", fecha: "Fecha", nombre: "Nombre", categoria: "Categoría", marca: "Marca",
  ubicacion: "Ubicación", stock_minimo: "Mínimo", costo_promedio_cop: "Costo promedio", tiempo_reposicion_dias: "Reposición (días)", canal: "Canal", codigo: "Código",
  mensaje_cliente: "Mensaje", motivo_bandeja: "Por qué fue a la bandeja", vehiculo_marca: "Marca del vehículo", vehiculo_linea: "Línea", vehiculo_anio: "Año",
  resultado: "Resultado", stock_fisico: "Contado", stock_registrado: "Registrado", diferencia: "Diferencia", fecha_conteo: "Fecha del conteo", especificacion: "Especificación",
  ciudad: "Ciudad", dias_credito: "Días de crédito", fecha_inicio: "Empieza", fecha_fin: "Termina", objetivo: "Objetivo", inversion_cop: "Inversión", pregunta: "Pregunta", respuesta: "Respuesta",
  entrega: "Entrega", apartadas_sin_confirmar: "Unidades usadas de pedidos sin confirmar", pedidos_afectados: "Pedidos afectados",
  vendedor: "Vendedor", vendedor_id: "Vendedor n.º", entidad: "Foto de", entidad_id: "Referencia o solicitud",
  responsable: "Responsable", descripcion: "Descripción", continua_a: "Continúa",
  garantia_meses: "Garantía (meses)", compatibilidad_texto: "Compatibilidad", referencia_fabricante: "Ref. del fabricante",
  proveedor: "Proveedor", vehiculos_quitados: "Vehículos quitados", vehiculos_agregados: "Vehículos agregados",
  area: "Área", responsabilidad: "Responsabilidad", es_personal: "Personal", riesgo: "Riesgo", participa_cliente: "Participa el cliente", secciones: "Qué cambió",
  regla: "Problema", resuelto: "Resuelto",
}
const VALORES: Record<string, string> = { en_bandeja: "en bandeja", precio_enviado: "con precio", margen_minimo: "margen mínimo", recoger: "recoge en el local", domicilio: "domicilio" }
const POR_PAGINA = 50
const PASOS: DriveStep[] = [
  { element: "#filtros-auditoria", popover: { title: "Filtre los eventos", description: "Por acción, persona o fecha. La búsqueda recorre todo el registro, no solo lo que ve." } },
  { element: "#tabla-auditoria", popover: { title: "Quién, qué y cuándo", description: "Una fila por acción, con el valor anterior tachado y el nuevo. El registro no se puede editar ni borrar." } },
  { element: "#detalle-auditoria", popover: { title: "Registro técnico", description: "Muestra también cada cambio de fila que guardó la base de datos." } },
]
const FILTROS = { accion: "", usuario: "", dia_desde: "", dia_hasta: "", detalle: false }

function valor(k: string, v: unknown, completo = false) {
  if (v === null || v === undefined || v === "") return "—"
  if (typeof v === "number" && /precio|valor|costo|inversion|subtotal/.test(k)) return pesos(v)
  if (typeof v === "boolean" || (k === "activo" && typeof v === "number")) return v ? "Sí" : "No"
  if (typeof v === "object") return textoAnidado(k, v) // completo: qué unidades y qué pedidos
  const s = k === "regla" ? tituloRegla(String(v)) : (VALORES[String(v)] ?? String(v))
  // Las listas de vehículos van completas: cortadas no dirían qué cambió.
  return !completo && s.length > 60 && !k.startsWith("vehiculos_") ? s.slice(0, 60) + "…" : s
}

/** Solo lo que cambió. Sin valor anterior (altas), lo que trae contenido y una persona reconoce. */
function Cambios({ f, detalle }: { f: Fila; detalle: boolean }) {
  const a = f.antes ? (JSON.parse(f.antes) as Record<string, unknown>) : null
  const d = f.despues ? (JSON.parse(f.despues) as Record<string, unknown>) : {}
  // Al eliminar (un festivo, una fila) solo hay valor anterior.
  const borrado = f.accion === "DELETE" || (a !== null && f.despues === null)
  const claves = Object.keys(borrado && a ? a : d).filter((k) =>
    (detalle || k in CAMPOS) && (a && !borrado ? valor(k, a[k], true) !== valor(k, d[k], true) : valor(k, (a ?? d)[k]) !== "—"))
  // La base no guarda contraseñas en la auditoría: un cambio por fuera de la aplicación llega sin diferencias visibles.
  if (!claves.length && f.tabla === "usuarios" && f.accion === "UPDATE" && JSON.stringify(a) === JSON.stringify(d))
    return <span className="font-semibold text-[#8a5d00]">Sin diferencias visibles: pudo ser un acceso antiguo o una contraseña cambiada fuera de la aplicación.</span>
  if (!claves.length) return <span className="text-[#6d7d8d]">—</span>
  return (
    <ul className="grid gap-0.5 text-xs break-words">
      {claves.map((k) => {
        // Si la diferencia está después del corte, los dos textos van completos: cortados se verían iguales.
        const completo = !!a && !borrado && valor(k, a[k]) === valor(k, d[k])
        return <li key={k}><b>{CAMPOS[k] ?? k}:</b> {a && (k in a || f.accion === "UPDATE") && <><s className="text-[#6d7d8d]">{valor(k, a[k], completo)}</s>{!borrado && " → "}</>}{!borrado && valor(k, d[k], completo)}</li>
      })}
    </ul>
  )
}

// El código de una PQR ya dice qué es: PQR-1001.
const objeto = (f: Fila) => f.accion === "login" ? null : f.tabla === "pqr" ? f.registro_id : `${OBJETOS[f.tabla] ?? f.tabla} ${f.tabla === "solicitudes" ? "#" : ""}${f.registro_id ?? ""}`

export default function Auditoria() {
  const manejar = useManejarError()
  const [filtro, setFiltro] = useState(FILTROS)
  const [mas, setMas] = useState<Fila[]>([])
  const [fin, setFin] = useState(false)
  const pedir = useCallback((desde?: number) => {
    const q = new URLSearchParams({ limite: String(POR_PAGINA) })
    for (const [k, v] of Object.entries(filtro)) if (v) q.set(k, String(v))
    if (desde) q.set("desde", String(desde))
    return api<Fila[]>("GET", `/api/auditoria?${q}`)
  }, [filtro])
  const cargar = useCallback(() => pedir(), [pedir])
  const r = useRecurso(cargar)
  const usuarios = useRecurso(cargarUsuarios)
  const base = ("datos" in r && r.datos) || []
  const filas = [...base, ...mas]
  const migas = [{ texto: "Gerencia", href: "/gerencia/" }, { texto: "Auditoría" }]
  const cambiar = (c: Partial<typeof FILTROS>) => { setMas([]); setFin(false); setFiltro({ ...filtro, ...c }) }
  const filtrado = Object.values(filtro).some(Boolean)

  async function cargarMas() {
    try {
      const nuevas = await pedir(filas[filas.length - 1].id)
      setMas((m) => [...m, ...nuevas])
      if (nuevas.length < POR_PAGINA) setFin(true)
    } catch (e) { manejar(e) }
  }

  if (r.estado === "sin_permiso") return <Pagina titulo="Auditoría" migas={migas}><SinPermiso /></Pagina>

  return (
    <Pagina titulo="Auditoría" migas={migas} descripcion="Quién hizo qué y cuándo. No se puede editar ni borrar."
      acciones={<><BotonGuia pasos={PASOS} clave="carsystem_guia_auditoria" /><Button variant="outline" onClick={() => { setMas([]); setFin(false); r.recargar() }}>Actualizar</Button></>}>
      <BarraHerramientas id="filtros-auditoria">
        <select aria-label="Filtrar por acción" value={filtro.accion} onChange={(e) => cambiar({ accion: e.target.value })} className={`${claseCampo} max-w-full`}>
          <option value="">Todas las acciones</option>
          {Object.entries(ACCIONES).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
        <select aria-label="Filtrar por usuario" value={filtro.usuario} onChange={(e) => cambiar({ usuario: e.target.value })} className={claseCampo}>
          <option value="">Todos los usuarios</option>
          {(("datos" in usuarios && usuarios.datos) || []).map((u) => <option key={u.usuario}>{u.usuario}</option>)}
          <option value="sistema">sistema</option>
        </select>
        <label className="flex items-center gap-1.5 text-xs text-[#526477]">Desde <input type="date" value={filtro.dia_desde} max={filtro.dia_hasta || undefined} onChange={(e) => cambiar({ dia_desde: e.target.value })} className={claseCampo} /></label>
        <label className="flex items-center gap-1.5 text-xs text-[#526477]">Hasta <input type="date" value={filtro.dia_hasta} min={filtro.dia_desde || undefined} onChange={(e) => cambiar({ dia_hasta: e.target.value })} className={claseCampo} /></label>
        <label id="detalle-auditoria" className="flex min-h-10 items-center gap-1.5 text-xs text-[#526477]"><input type="checkbox" className="size-4 accent-navy" checked={filtro.detalle} onChange={(e) => cambiar({ detalle: e.target.checked })} /> Registro técnico</label>
        {filtrado && <Button variant="ghost" onClick={() => cambiar(FILTROS)}>Limpiar</Button>}
      </BarraHerramientas>
      {r.estado === "cargando" && !base.length && <CargandoTabla />}
      {r.estado === "error" && <EstadoError mensaje={r.mensaje} reintentar={r.recargar} />}
      {r.estado === "listo" && filas.length === 0 && <EstadoVacio titulo="No hay eventos con esos filtros" />}
      {filas.length > 0 && (
        <div id="tabla-auditoria" aria-busy={r.estado === "cargando"}><TablaDatos titulo="Eventos de auditoría" filas={filas} clave={(f) => f.id} columnas={[
          { titulo: "Acción", anchoMovil: true, celda: (f) => <span><b>{ACCIONES[f.accion] ?? TECNICAS[f.accion] ?? f.accion}</b>{objeto(f) && <span className="block text-[11px] text-[#6d7d8d]">{objeto(f)}</span>}</span> },
          { titulo: "Usuario", celda: (f) => f.usuario ?? "sistema" },
          { titulo: "Fecha", celda: (f) => <time dateTime={f.creado_en} className="whitespace-nowrap">{fecha(f.creado_en)}</time> },
          { titulo: "Cambios", anchoMovil: true, celda: (f) => <Cambios f={f} detalle={filtro.detalle} /> },
        ]} /></div>
      )}
      {base.length >= POR_PAGINA && !fin && (
        <div className="mt-4 text-center"><Button variant="outline" onClick={cargarMas}>Cargar más eventos</Button></div>
      )}
    </Pagina>
  )
}

function cargarUsuarios() { return api<{ usuario: string }[]>("GET", "/api/usuarios") }
