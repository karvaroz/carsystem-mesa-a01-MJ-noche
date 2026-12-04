import test from "node:test"
import assert from "node:assert/strict"
import { readFileSync } from "node:fs"

const { tokenDeHash, enlaceAPedido, pantalla, revisar, cuerpo, primerError, trasFallo, cambioDeTotal, estadoDePedido, MUNICIPIOS, VACIO,
  tokenDeDireccion, notaDePedido, partirEscribanos, saludoWhatsapp, esDeLaCotizacion } =
  await import("../lib/pedido.ts")

const TOKEN = "pedido:12.0123456789abcdef0123456789abcdef"
const vista = (extra = {}) => ({ codigo: "COT-7K2QX", estado: "precio_enviado", total: 486400, vigencia_hasta: "2026-12-09T23:00:00+00:00",
  items: [{ sku: "FR-101", producto: "Pastillas", cantidad: 4, precio_unitario: 121600 }], puede_pedir: true, ...extra })
const pedido = (extra = {}) => ({ estado: "recibido", entrega: "recoger", creado_en: "2026-12-03T15:00:00+00:00", reservado_hasta: "2026-12-04T23:00:00+00:00", ...extra })
const recoger = { ...VACIO, telefono: "300 111 2233", acepta: true }
const domicilio = { ...recoger, entrega: "domicilio", municipio: "Bello", direccion: "Calle 1 # 2-3" }

test("el token sale de lo que va después de #, también si el correo lo codificó", () => {
  assert.equal(tokenDeHash("#" + TOKEN), TOKEN)
  assert.equal(tokenDeHash("#" + encodeURIComponent(TOKEN)), TOKEN)
})
test("sin token o con uno que no cabe en un encabezado, el enlace no es válido y no se consulta", () => {
  for (const h of ["", "#", "#%", "#hola mundo", "#pedido:12.añ", "#a%0Ab", "#" + "a".repeat(201)]) assert.equal(tokenDeHash(h), "", h)
})

test("el botón de la cotización usa solo lo que va después de # de pedido_url", () => {
  assert.equal(enlaceAPedido(`https://otro-dominio.co/pedido/#${TOKEN}`), `/pedido/#${TOKEN}`)
  for (const u of [undefined, null, "", "no es una dirección", "https://x.co/pedido/", "https://x.co/pedido/?t=" + TOKEN]) assert.equal(enlaceAPedido(u), null, String(u))
})

test("qué pantalla se muestra", () => {
  assert.equal(pantalla(vista()).tipo, "formulario")
  for (const estado of ["recibido", "confirmado", "entregado", "cancelado"])
    assert.equal(pantalla(vista({ puede_pedir: false, motivo: "ya_pedida", pedido: pedido({ estado }) })).tipo, "pedido", estado)
  const titulos = ["cerrada", "sin_precio", "whatsapp", "vencida", "sin_unidades", "un_motivo_nuevo"].map((motivo) => {
    const p = pantalla(vista({ puede_pedir: false, motivo }))
    assert.equal(p.tipo, "no_se_pide", motivo)
    assert.ok(p.titulo && p.texto, motivo)
    return p.titulo
  })
  assert.equal(new Set(titulos).size, titulos.length)
  assert.equal(titulos[2], "Ya confirmó esta compra por WhatsApp")
  assert.equal(titulos[3], "Su cotización venció")
})
test("puede pedir pero sin total: no hay formulario, porque no habría qué confirmar", () => {
  assert.equal(pantalla(vista({ total: null })).tipo, "no_se_pide")
})
test("solo se ofrece volver a revisar cuando la respuesta puede cambiar", () => {
  const r = (motivo) => pantalla(vista({ puede_pedir: false, motivo })).revisable
  assert.deepEqual(["cerrada", "whatsapp", "vencida", "sin_precio", "sin_unidades"].map(r), [false, false, false, true, true])
})

test("teléfono: se acepta como lo escribe la gente", () => {
  for (const t of ["3001112233", "300 111 2233", "+57 300 111-2233", "57 3001112233", "(604) 123 4567", "‪+57 300 111 2233‬"])
    assert.equal(revisar({ ...recoger, telefono: t }).telefono, undefined, t)
  for (const t of ["", "300111223", "30011122334", "2001112233", "6111112233", "300111223a", "+1 300 111 2233", "+57+573001112233"])
    assert.equal(revisar({ ...recoger, telefono: t }).telefono, "Escriba un teléfono de 10 dígitos.", t)
})
test("municipio y dirección solo se exigen con domicilio", () => {
  assert.deepEqual(revisar(recoger), {})
  assert.deepEqual(revisar(domicilio), {})
  assert.deepEqual(revisar({ ...recoger, entrega: "domicilio" }), { municipio: "Elija el municipio.", direccion: "Escriba la dirección de entrega." })
  assert.equal(revisar({ ...domicilio, municipio: "Rionegro" }).municipio, "Elija el municipio.")
  assert.equal(revisar({ ...domicilio, direccion: " # - " }).direccion, "Escriba la dirección de entrega.")
})
test("la autorización empieza sin marcar y es obligatoria", () => {
  assert.equal(VACIO.acepta, false)
  assert.equal(revisar({ ...recoger, acepta: false }).acepta_datos, "Necesitamos su autorización para entregar el pedido.")
})
test("los municipios y los mensajes son los de la API", () => {
  const py = readFileSync(new URL("../../app/api/pedidos.py", import.meta.url), "utf8")
  const lista = py.match(/MUNICIPIOS = \(([^)]*)\)/)[1].match(/"([^"]+)"/g).map((m) => m.slice(1, -1))
  assert.deepEqual([...MUNICIPIOS], lista)
  for (const m of Object.values(revisar({ ...VACIO, entrega: "domicilio" }))) assert.ok(py.includes(`"${m}"`), m)
})

test("el cuerpo lleva el total que se mostró y la autorización como booleano", () => {
  assert.deepEqual(cuerpo(domicilio, 486400), { entrega: "domicilio", telefono: "3001112233", municipio: "Bello", direccion: "Calle 1 # 2-3",
    total_esperado: 486400, acepta_datos: true })
  assert.equal(cuerpo({ ...domicilio, notas: "  Portería  " }, 1).notas, "Portería")
  assert.equal("notas" in cuerpo({ ...domicilio, notas: "   " }, 1), false)
})
test("al recoger no se envían municipio ni dirección aunque se hayan escrito", () => {
  assert.deepEqual(Object.keys(cuerpo({ ...domicilio, entrega: "recoger" }, 1)).sort(), ["acepta_datos", "entrega", "telefono", "total_esperado"])
})

test("el foco va al primer campo con error en el orden de la página", () => {
  assert.equal(primerError({ acepta_datos: "x", telefono: "x" }), "telefono")
  assert.equal(primerError({ acepta_datos: "x", notas: "x", direccion: "x" }), "direccion")
  assert.equal(primerError({ entrega: "x", telefono: "x" }), "entrega")
  assert.equal(primerError({ total_esperado: "x" }), null)
  assert.equal(primerError({}), null)
})

test("qué hacer cuando falla el envío", () => {
  assert.deepEqual([404, 409, 422, 429, 500, 502, 504].map((s) => trasFallo(s)),
    ["invalido", "recargar", "campos", "mensaje", "sin_respuesta", "sin_respuesta", "sin_respuesta"])
  assert.equal(trasFallo(undefined), "sin_respuesta") // se cortó la conexión: no se sabe si llegó
})
test("el cambio de total dice cuánto era y cuánto es", () => {
  const p = (n) => `$${n}`
  assert.equal(cambioDeTotal(100, 120, p), "Antes era $100 y ahora es $120.")
  assert.equal(cambioDeTotal(100, 100, p), "")
  assert.equal(cambioDeTotal(100, null, p), "")
})

test("pedido recibido: el plazo solo aparece si la API lo dio", () => {
  const ahora = Date.parse("2026-12-03T16:00:00Z")
  const f = () => "FECHA"
  assert.ok(estadoDePedido(pedido(), "en los próximos 15 minutos", ahora, f).lineas[0].includes("lo llama en los próximos 15 minutos"))
  const sin = estadoDePedido(pedido(), undefined, ahora, f)
  assert.equal(sin.lineas[0], "Un asesor lo llama para confirmar. Usted paga al recibir.")
  assert.ok(sin.lineas.includes("Apartamos las unidades hasta FECHA."))
  assert.ok(estadoDePedido(pedido(), undefined, ahora, () => "4/12/26, 6:00 p. m.").lineas.includes("Apartamos las unidades hasta 4/12/26, 6:00 p. m.")) // sin doble punto
})
test("pedido recibido con la reserva vencida: sigue abierto y no promete unidades", () => {
  const r = estadoDePedido(pedido(), undefined, Date.parse("2026-12-04T23:00:00Z"), () => "FECHA").lineas.join(" ")
  assert.match(r, /hasta FECHA y ese plazo ya pasó/)
  assert.match(r, /sigue abierto/)
})
test("el costo del domicilio se anuncia solo en un pedido a domicilio que falta confirmar", () => {
  const texto = (extra) => estadoDePedido(pedido(extra), undefined, 0, () => "F").lineas.join(" ")
  const costo = /El costo del domicilio se lo informa el asesor al llamar\./
  assert.match(texto({ entrega: "domicilio" }), costo)
  assert.doesNotMatch(texto({}), costo)
  for (const estado of ["confirmado", "entregado", "cancelado"]) assert.doesNotMatch(texto({ entrega: "domicilio", estado }), costo)
})
test("confirmado, entregado y cancelado no prometen llamada ni reserva con fecha", () => {
  const nombres = ["confirmado", "entregado", "cancelado"].map((estado) => {
    const e = estadoDePedido(pedido({ estado }), undefined, 0, () => "FECHA")
    assert.doesNotMatch(e.lineas.join(" "), /lo llama|FECHA/, estado)
    return e.nombre
  })
  assert.deepEqual(nombres, ["Confirmado", "Entregado", "Cancelado"])
})

test("fuera de /pedido/ todavía no hay enlace que juzgar: Next pinta la página antes de cambiar la dirección", () => {
  assert.equal(tokenDeDireccion("/solicitud/", ""), null)
  assert.equal(tokenDeDireccion("/", "#" + TOKEN), null)
  assert.equal(tokenDeDireccion("/pedido/", "#" + TOKEN), TOKEN)
  assert.equal(tokenDeDireccion("/pedido", "#" + TOKEN), TOKEN)
  assert.equal(tokenDeDireccion("/pedido/", ""), "")
})
test("un 429 después de un envío sin respuesta obliga a comprobar si el pedido existe", () => {
  assert.equal(trasFallo(429, true), "comprobar")
  assert.equal(trasFallo(429, false), "mensaje")
  assert.deepEqual([404, 409, 422, 500, undefined].map((s) => trasFallo(s, true)), ["invalido", "recargar", "campos", "sin_respuesta", "sin_respuesta"])
})
test("sin total anterior no hay cambio que avisar", () => assert.equal(cambioDeTotal(null, 100, String), ""))
test("si el pedido ya existía, dice que valen los datos del primer envío y cómo cambiarlos", () => {
  for (const estado of ["recibido", "confirmado"]) assert.match(notaDePedido(estado, true), /primer envío\. Para cambiarlos, escríbanos o acérquese al mostrador con el código de su cotización\.$/, estado)
  for (const estado of ["entregado", "cancelado"]) { // ya no hay nada que cambiar
    assert.match(notaDePedido(estado, true), /primer envío/, estado)
    assert.doesNotMatch(notaDePedido(estado, true), /cambiar/, estado)
  }
  assert.doesNotMatch(notaDePedido("recibido", false), /primer envío/)
  assert.match(notaDePedido("recibido", false), /Si algún dato quedó mal, escríbanos/)
  for (const estado of ["confirmado", "entregado", "cancelado"]) assert.equal(notaDePedido(estado, false), "", estado)
})
test("«escríbanos» se separa del resto del texto para enlazarlo, también en los mensajes de la API", () => {
  assert.deepEqual(partirEscribanos("Ya se hicieron 3. Escríbanos o acérquese."), ["Ya se hicieron 3. ", "Escríbanos", " o acérquese."])
  assert.deepEqual(partirEscribanos("Si algo quedó mal, escríbanos."), ["Si algo quedó mal, ", "escríbanos", "."])
  assert.equal(partirEscribanos("El total cambió."), null)
})
test("el saludo de WhatsApp solo lleva el código", () => {
  assert.equal(saludoWhatsapp("COT-7K2QX"), "Hola, tengo una pregunta sobre mi pedido o cotización COT-7K2QX")
  assert.equal(saludoWhatsapp(null), "Hola, tengo una pregunta sobre mi pedido o cotización")
})
test("el enlace recordado es de la cotización pedida solo si el código es exactamente el mismo", () => {
  const enlace = (codigo) => `https://wa.me/573000000000?text=${encodeURIComponent(`Hola, quiero continuar con mi cotización ${codigo}`)}`
  assert.equal(esDeLaCotizacion(enlace("COT-7K2QX"), "COT-7K2QX"), true)
  assert.equal(esDeLaCotizacion("Hola, mi cotización COT-7K2QX.", "COT-7K2QX"), true) // también un texto suelto
  assert.equal(esDeLaCotizacion(enlace("COT-9ZZZZ"), "COT-7K2QX"), false)
  assert.equal(esDeLaCotizacion(enlace("COT-10"), "COT-1"), false)
  assert.equal(esDeLaCotizacion(enlace("COT-1"), "COT-10"), false)
  assert.equal(esDeLaCotizacion(enlace("COT-1"), "COT-1"), true)
})
test("sin nada recordado, sin código o con un enlace dañado no hay coincidencia", () => {
  for (const [enlace, codigo] of [[null, "COT-1"], ["", "COT-1"], ["https://wa.me/57?text=Hola", "COT-1"], ["https://wa.me/57?text=COT-1", null], ["https://wa.me/57?text=%", "COT-1"], ["Hola", null]])
    assert.equal(esDeLaCotizacion(enlace, codigo), false, String(enlace))
})
