import test from "node:test"
import assert from "node:assert/strict"

const b = await import("../lib/bandeja.ts")

const ids = (lista) => lista.map((x) => x.id)
const pedido = (cambio = {}) => ({
  entrega: "domicilio", telefono: "3001112233", telefono_verificado: false, municipio: "Bello", direccion: "Calle 1 # 2-3", notas: null,
  creado_en: "2026-12-03T15:00:00+00:00", reservado_hasta: "2026-12-04T23:00:00+00:00", reserva_vencida: false, confirmado_en: null, ...cambio,
})
const confirmado = pedido({ confirmado_en: "2026-12-03T16:00:00+00:00" })
const s = (id, cambio = {}) => ({
  id, cliente: "Ana", correo: null, codigo: null, vendedor: null, vehiculo_marca: null, vehiculo_linea: null, estado: "precio_enviado",
  urgencia: null, envio_pendiente: 0, estado_conversacion: "sin_whatsapp", condicion_pago: "Contado", dias_credito: 0, pedido: null, items: [], ...cambio,
})
const whatsapp = { estado_conversacion: "compra_confirmada" }
const item = (cantidad, existencias, reservado_otros, reservado_otros_confirmado) => ({ sku: "FR-101", producto: "Pastillas", cantidad, precio_unitario: 1000, existencias, reservado_otros, reservado_otros_confirmado })
const venta = (cambio = {}) => ({ id: 7, resultado: "ganada", motivo: "", sku: "", cantidad: "1", aviso: "", unidades: {}, aceptado: "", error: "", ...cambio })
const AVISO = "Esta venta usaría 2 de las 6 unidades de FR-101 apartadas por pedidos sin confirmar."
const avisada = (cambio = {}) => venta({ aviso: AVISO, unidades: { "FR-101": 2 }, ...cambio })

test("solo compra_confirmada cuenta como compra confirmada por WhatsApp", () => {
  assert.equal(b.compraConfirmada(whatsapp), true)
  for (const e of ["sin_whatsapp", "abierta", "confirmando", undefined]) assert.equal(b.compraConfirmada({ estado_conversacion: e }), false, e)
})

test("la lista conserva el orden de la API, con y sin búsqueda", () => {
  // El orden lo decide la API: pedido web confirmado, compra de WhatsApp, pedido web con reserva activa y el resto.
  const lista = [s(40, { pedido: confirmado }), s(26, whatsapp), s(31, { pedido: pedido() }), s(2), s(9, { pedido: pedido({ reserva_vencida: true }) })]
  assert.deepEqual(ids(b.buscar(lista, "")), [40, 26, 31, 2, 9])
  assert.deepEqual(ids(b.buscar(lista, "  ana ")), [40, 26, 31, 2, 9])
  assert.deepEqual(ids(b.buscar([...lista].reverse(), "")), [9, 2, 31, 26, 40], "no impone un orden propio")
  assert.deepEqual(ids(lista), [40, 26, 31, 2, 9], "no modifica la lista recibida")
})
test("la búsqueda mira lo que se ve de la solicitud, no los datos de entrega", () => {
  const lista = [s(1, { cliente: "Taller Uno", items: [item(1, 1)] }), s(2, { codigo: "COT-7K2QX", pedido: pedido({ notas: "portería azul" }) })]
  assert.deepEqual(ids(b.buscar(lista, "fr-101")), [1])
  assert.deepEqual(ids(b.buscar(lista, "cot-7k")), [2])
  assert.deepEqual(ids(b.buscar(lista, "#2")), [2])
  for (const q of ["3001112233", "portería", "calle 1"]) assert.deepEqual(ids(b.buscar(lista, q)), [], q)
})

test("una solicitud que está en las dos listas cuenta una sola vez", () => {
  const porConfirmar = s(1, { pedido: pedido() })
  const sinCorreo = s(2, { envio_pendiente: 1 })
  const r = b.resumen({ pendientes: [porConfirmar, sinCorreo, s(3, { estado: "en_bandeja", urgencia: "alta" })], abiertas: [s(4, { pedido: confirmado }), porConfirmar, sinCorreo, s(5)] })
  assert.deepEqual(r, { sinResponder: "1", porConfirmar: 1, urgentes: "1", correos: "1", porCerrar: "2", repetidas: 2, compras: 0, confirmados: 1 })
})
test("también cuenta una vez si la lista de pendientes llegó cortada y no la trae", () => {
  assert.equal(b.resumen({ pendientes: [], abiertas: [s(1, { pedido: pedido() })] }).porCerrar, "0")
})
test("un pedido web confirmado que además se compró por WhatsApp cuenta como pedido, no como dos", () => {
  const r = b.resumen({ pendientes: [], abiertas: [s(1, { ...whatsapp, pedido: confirmado }), s(2, whatsapp)] })
  assert.deepEqual([r.porCerrar, r.confirmados, r.compras], ["2", 1, 1])
})
test("el número y el detalle de «Por cerrar» cuentan las mismas solicitudes", () => {
  // Tres compras de WhatsApp; a una no le ha salido el correo y ya cuenta en «Requieren acción».
  const abiertas = [s(1, { ...whatsapp, envio_pendiente: 1 }), s(2, whatsapp), s(3, whatsapp), s(4, { pedido: confirmado, envio_pendiente: 1 })]
  const r = b.resumen({ pendientes: [abiertas[0], abiertas[3]], abiertas })
  assert.deepEqual([r.porCerrar, r.compras, r.confirmados, r.repetidas], ["2", 2, 0, 2])
})
test("un indicador lleva + solo si la lista de la que depende está cortada en 100", () => {
  const lista = (n, cambio) => Array.from({ length: n }, (_, i) => s(i + 1, cambio))
  const cortadas = b.resumen({ pendientes: lista(3, { envio_pendiente: 1 }), abiertas: [s(500, { pedido: pedido() }), ...lista(99)] })
  assert.deepEqual([cortadas.porCerrar, cortadas.correos], ["99+", "3"])
  const pendientes = b.resumen({ pendientes: lista(100, { estado: "en_bandeja", urgencia: "alta" }), abiertas: lista(99) })
  assert.deepEqual([pendientes.porCerrar, pendientes.sinResponder, pendientes.urgentes, pendientes.correos], ["99", "100+", "100+", "0+"])
})
test("con una API anterior, sin pedido en la respuesta, el resumen no falla", () => {
  const vieja = s(1, whatsapp)
  delete vieja.pedido
  assert.deepEqual(b.resumen({ pendientes: [], abiertas: [vieja] }), { sinResponder: "0", porConfirmar: 0, urgentes: "0", correos: "0", porCerrar: "1", repetidas: 0, compras: 1, confirmados: 0 })
})
test("los indicadores dicen qué hay por confirmar y por cerrar", () => {
  assert.equal(b.detalleSinResponder(0), "Sin precio automático")
  assert.equal(b.detalleSinResponder(1), "Y 1 pedido web por confirmar")
  assert.equal(b.detalleSinResponder(3), "Y 3 pedidos web por confirmar")
  const detalle = (compras, confirmados, repetidas) => b.detallePorCerrar({ compras, confirmados, repetidas })
  assert.equal(detalle(0, 0, 0), "Con precio, sin resultado")
  assert.equal(detalle(1, 0, 0), "1 compra confirmada por WhatsApp")
  assert.equal(detalle(3, 0, 0), "3 compras confirmadas por WhatsApp")
  assert.equal(detalle(1, 2, 0), "2 pedidos web confirmados · 1 compra confirmada por WhatsApp")
  assert.equal(detalle(0, 1, 2), "1 pedido web confirmado · sin contar 2 que ya están en «Requieren acción»")
  assert.equal(detalle(0, 0, 1), "Con precio, sin resultado · sin contar 1 que ya está en «Requieren acción»")
})

test("con 100 filas avisa que la lista está cortada", () => {
  const lista = (n) => Array.from({ length: n }, (_, i) => s(i + 1))
  assert.equal(b.avisoCorte(lista(99)), "")
  assert.match(b.avisoCorte(lista(100)), /primeras 100.*puede haber más/)
  assert.equal(b.cuenta(lista(99)), "99")
  assert.equal(b.cuenta(lista(100)), "100+")
})

test("un producto con otro nombre hoy muestra los dos, como texto", () => {
  const i = { ...item(1, 1), producto: "Pastillas <b>viejas</b>" }
  assert.equal(b.nombreProducto(i), "Pastillas <b>viejas</b>", "API anterior")
  assert.equal(b.nombreProducto({ ...i, producto_hoy: null }), "Pastillas <b>viejas</b>")
  assert.equal(b.nombreProducto({ ...i, producto_hoy: "Pastillas & más" }), "Pastillas <b>viejas</b> (hoy se llama «Pastillas & más»)")
  const lista = [s(1, { items: [{ ...i, producto_hoy: "Cerámicas" }] }), s(2)]
  for (const q of ["viejas", "cerám"]) assert.deepEqual(ids(b.buscar(lista, q)), [1], q)
})
test("unidades apartadas para otros: las confirmadas no se pueden usar", () => {
  const texto = (otros, confirmadas) => b.textoReservado(item(1, 12, otros, confirmadas))
  assert.equal(texto(0, 0), "")
  assert.equal(texto(undefined, undefined), "", "API anterior")
  assert.equal(texto(5, 0), "5 reservadas para otros, sin confirmar")
  assert.equal(texto(1, 0), "1 reservada para otros, sin confirmar")
  assert.equal(texto(5, 5), "5 reservadas para otros y confirmadas: no se pueden usar")
  assert.equal(texto(1, 1), "1 reservada para otros y confirmada: no se puede usar")
  assert.equal(texto(5, 2), "5 reservadas para otros: 2 confirmadas, que no se pueden usar, y 3 sin confirmar")
  assert.equal(texto(5, 1), "5 reservadas para otros: 1 confirmada, que no se puede usar, y 4 sin confirmar")
})
test("alcance: lo confirmado por otros falta; lo apartado sin confirmar exige aviso", () => {
  assert.equal(b.alcance(item(4, 12, 5, 2)), "alcanza")
  assert.equal(b.alcance(item(7, 12, 5, 2)), "alcanza")
  assert.equal(b.alcance(item(8, 12, 5, 2)), "con_aviso")
  assert.equal(b.alcance(item(10, 12, 5, 2)), "con_aviso")
  assert.equal(b.alcance(item(11, 12, 5, 2)), "falta")
  assert.equal(b.alcance(item(2, 1)), "falta", "API anterior: solo el saldo")
  assert.equal(b.alcance(item(1, undefined)), "falta")
})
test("un pedido propio confirmado entrega sus unidades sin aviso, si lo confirmado por otros lo permite", () => {
  assert.equal(b.alcance(item(5, 12, 10, 0), true), "alcanza")
  assert.equal(b.alcance(item(5, 12, 10, 8), true), "falta")
})

test("crédito: condición de pago y recordatorio, solo en un pedido web", () => {
  const credito = { condicion_pago: "Crédito", dias_credito: 30 }
  assert.equal(b.condicionPago(s(1, credito)), "Crédito a 30 días")
  assert.equal(b.condicionPago(s(1)), "Contado")
  assert.equal(b.condicionPago(s(1, { condicion_pago: undefined, dias_credito: undefined })), "", "API anterior")
  assert.match(b.recordatorioCredito(s(1, { ...credito, pedido: pedido() })), /^Cliente con crédito a 30 días\..*contacto que ya esté en los registros de la empresa, nunca al teléfono del pedido, o exija pago de contado\.$/)
  assert.equal(b.recordatorioCredito(s(1, { pedido: pedido() })), "")
  assert.equal(b.recordatorioCredito(s(1, credito)), "")
})
test("el diálogo de confirmar no manda a hablar con «el cliente» si tiene crédito", () => {
  const conCredito = b.textoConfirmar(s(1, { condicion_pago: "Crédito", dias_credito: 30, pedido: pedido() }))
  assert.match(conCredito, /contacto que ya esté en los registros de la empresa/)
  assert.match(conCredito, /pago de contado/)
  assert.doesNotMatch(conCredito, /hablar con el cliente/)
  assert.match(b.textoConfirmar(s(1, { pedido: pedido() })), /^Confirme después de hablar con el cliente/)
})

test("el pedido se describe según la entrega y la reserva", () => {
  const f = (iso) => `[${iso.slice(0, 10)}]`
  assert.equal(b.textoEntrega(pedido()), "Domicilio")
  assert.equal(b.textoEntrega(pedido({ entrega: "recoger" })), "Recoge en el local")
  assert.equal(b.textoReserva(pedido(), f), "Unidades apartadas hasta [2026-12-04]")
  assert.equal(b.textoReserva(pedido({ reserva_vencida: true }), f), "Reserva vencida: revise existencias")
  assert.equal(b.textoReserva(confirmado, f), "Unidades apartadas hasta que cierre la solicitud")
})
test("el enlace de llamada solo lleva dígitos", () => {
  assert.equal(b.enlaceTelefono("3001112233"), "tel:+573001112233")
  for (const t of [null, "", "300", "3001112233;ext=1", "<b>3001112233</b>"]) assert.equal(b.enlaceTelefono(t), null, String(t))
})
test("cambiar vendedor: gerencia, compra de WhatsApp abierta y nunca con pedido web", () => {
  assert.equal(b.puedeCambiarVendedor(s(1, whatsapp), true), true)
  assert.equal(b.puedeCambiarVendedor(s(1, whatsapp), false), false)
  assert.equal(b.puedeCambiarVendedor(s(1), true), false)
  assert.equal(b.puedeCambiarVendedor(s(1, { ...whatsapp, estado: "en_bandeja" }), true), false)
  for (const p of [pedido(), confirmado]) assert.equal(b.puedeCambiarVendedor(s(1, { ...whatsapp, pedido: p }), true), false)
})

test("el cierre solo manda las unidades de un aviso aceptado", () => {
  const base = { resultado: "ganada", motivo: null, items_adicionales: [] }
  assert.deepEqual(b.cuerpoCierre(venta()), base)
  assert.deepEqual(b.cuerpoCierre(avisada()), base, "visto, sin aceptar")
  assert.deepEqual(b.cuerpoCierre(venta({ aceptado: "x" })), base, "aceptado sin aviso")
  assert.deepEqual(b.cuerpoCierre(avisada({ aceptado: "x" })), { ...base, usar_apartadas_sin_confirmar: { "FR-101": 2 } })
  assert.deepEqual(b.cuerpoCierre(venta({ sku: "fi-602", cantidad: "2" })), { ...base, items_adicionales: [{ sku: "FI-602", cantidad: 2 }] })
})
test("cerrar como perdida solo manda el motivo", () => {
  assert.deepEqual(b.cuerpoCierre(avisada({ resultado: "perdida", motivo: "Precio", sku: "FI-602", aceptado: "x" })), { resultado: "perdida", motivo: "Precio", items_adicionales: [] })
})
test("si la venta cambia, el aviso y su aceptación se descartan", () => {
  const aceptada = avisada({ aceptado: "x", error: "No hay existencias suficientes" })
  for (const cambio of [{ sku: "FI-602" }, { cantidad: "2" }, { resultado: "perdida" }, { motivo: "Precio" }]) {
    const c = b.cambiarVenta(aceptada, cambio)
    assert.deepEqual([c.aviso, c.unidades, c.aceptado, c.error], ["", {}, "", ""], JSON.stringify(cambio))
    assert.equal(Object.values(cambio)[0], c[Object.keys(cambio)[0]])
  }
  assert.equal(aceptada.aceptado, "x", "no modifica la venta recibida")
})
test("después de un rechazo se pregunta otra vez, con las unidades del aviso nuevo", () => {
  const otro = "Esta venta usaría 2 de las 10 unidades de FI-601 y 5 de las 9 unidades de FR-101 apartadas por pedidos sin confirmar."
  const c = b.trasRechazo(avisada({ aceptado: "x" }), "No hay existencias suficientes",
    { usar_apartadas_sin_confirmar: otro, "usar_apartadas_sin_confirmar.FI-601": "2", "usar_apartadas_sin_confirmar.FR-101": "5" })
  assert.deepEqual([c.aviso, c.unidades, c.aceptado, c.error], [otro, { "FI-601": 2, "FR-101": 5 }, "", "No hay existencias suficientes"])
  const sin = b.trasRechazo(avisada({ aceptado: "x" }), "La solicitud ya está cerrada.", {})
  assert.deepEqual([sin.aviso, sin.unidades, sin.aceptado, sin.error], ["", {}, "", "La solicitud ya está cerrada."])
  const raro = b.trasRechazo(venta(), "x", { usar_apartadas_sin_confirmar: otro })
  assert.equal(raro.aviso, "", "un aviso sin unidades no se puede aceptar")
})
test("los diálogos leen la solicitud de los datos recargados", () => {
  const vieja = s(7, { valor_cotizado: 1 }), nueva = s(7, { valor_cotizado: 2 })
  assert.equal(b.porId({ pendientes: [], abiertas: [s(1), nueva] }, 7), nueva)
  assert.equal(b.porId({ pendientes: [vieja], abiertas: [] }, 7), vieja)
  assert.equal(b.porId({ pendientes: [s(1)], abiertas: [] }, 7), undefined)
})
test("cualquier cambio en los datos descarta una aceptación y conserva lo escrito", () => {
  const antes = s(7, { valor_cotizado: 1000, items: [item(8, 12, 6, 0)] })
  const c = b.aceptar(avisada({ sku: "FI-602", cantidad: "3" }), antes, true)
  assert.equal(b.conDatos(c, { ...antes, fotos: [{ id: 1, url: "otra firma" }] }), c, "la dirección firmada de una foto cambia en cada carga")
  for (const cambio of [{ valor_cotizado: 2000 }, { items: [item(8, 12, 7, 0)] }, { items: [item(8, 12, 6, 2)] }, { items: [item(9, 12, 6, 0)] }, { pedido: confirmado }, { dias_credito: 30 }]) {
    const d = b.conDatos(c, { ...antes, ...cambio })
    assert.deepEqual([d.aviso, d.unidades, d.aceptado, d.sku, d.cantidad], ["", {}, "", "FI-602", "3"], JSON.stringify(cambio))
    assert.match(d.error, /cambió/)
  }
  const visto = avisada()
  assert.equal(b.conDatos(visto, { ...antes, valor_cotizado: 2000 }), visto, "sin aceptar, el aviso recién recibido se queda")
  assert.equal(b.aceptar(c, antes, false).aceptado, "")
  assert.deepEqual(b.cuerpoCierre(c).usar_apartadas_sin_confirmar, { "FR-101": 2 })
})
test("con una lista cortada en 100, una solicitud que no aparece conserva los últimos datos y se puede intentar", () => {
  const lista = (n) => Array.from({ length: n }, (_, i) => s(i + 100)), ultima = s(7, { pedido: pedido(), items: [item(8, 12, 6, 0)] })
  for (const datos of [{ pendientes: lista(100), abiertas: [] }, { pendientes: [], abiertas: lista(100) }]) {
    assert.equal(b.enDialogo(datos, 7, ultima), ultima)
    for (const d of ["pedido", "cierre"]) assert.equal(b.impedimento(b.enDialogo(datos, 7, ultima), d), "")
    assert.match(b.avisoFuera(datos, 7), /primeras 100.*últimos datos/)
    assert.equal(b.avisoFuera(datos, 100), "", "aparece en la lista")
    const c = b.aceptar(avisada(), ultima, true)
    assert.equal(b.conDatos(c, b.enDialogo(datos, 7, ultima)), c, "los datos no cambiaron: la aceptación sigue")
  }
  const completas = { pendientes: lista(99), abiertas: lista(99) }
  assert.equal(b.enDialogo(completas, 7, ultima), undefined)
  assert.match(b.impedimento(b.enDialogo(completas, 7, ultima), "cierre"), /ya no aparece/)
  assert.equal(b.avisoFuera(completas, 7), "")
  const nueva = s(7, { valor_cotizado: 5 })
  assert.equal(b.enDialogo({ pendientes: lista(100), abiertas: [nueva] }, 7, ultima), nueva, "si aparece, valen los datos nuevos")
  assert.equal(b.enDialogo({ pendientes: lista(100), abiertas: [] }, 8, ultima), undefined, "los últimos datos son de otra solicitud")
})
test("un diálogo no actúa sobre una solicitud que ya no está o ya se confirmó", () => {
  assert.match(b.impedimento(undefined, "cierre"), /ya no aparece en la bandeja/)
  assert.match(b.impedimento(undefined, "pedido"), /ya no aparece en la bandeja/)
  assert.equal(b.impedimento(s(1), "cierre"), "")
  assert.equal(b.impedimento(s(1, { pedido: pedido() }), "pedido"), "")
  assert.match(b.impedimento(s(1, { pedido: confirmado }), "pedido"), /ya está confirmado/)
  assert.equal(b.impedimento(s(1, { pedido: confirmado }), "cierre"), "")
})

test("existencias: unidades reservadas bajo el saldo", () => {
  assert.equal(b.textoReservadas(undefined), "")
  assert.equal(b.textoReservadas(0), "")
  assert.equal(b.textoReservadas(1), "1 reservada")
  assert.equal(b.textoReservadas(5), "5 reservadas")
})

test("auditoría: los datos anidados se leen como texto", () => {
  assert.equal(b.textoAnidado("apartadas_sin_confirmar", { "FR-101": 2, "MO-202": 1 }), "2 de FR-101, 1 de MO-202")
  assert.equal(b.textoAnidado("pedidos_afectados", [12, 14]), "#12, #14")
  assert.equal(b.textoAnidado("otro", { a: 1, b: { c: [2, null] } }), "a: 1, b: (c: (2, —))")
  assert.equal(b.textoAnidado("otro", []), "—")
  for (const v of [{ a: { b: {} } }, [{ a: 1 }], { "FR-101": { x: 1 } }]) assert.doesNotMatch(b.textoAnidado("apartadas_sin_confirmar", v), /object Object/)
})
