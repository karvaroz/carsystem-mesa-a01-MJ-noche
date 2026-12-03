import test from "node:test"
import assert from "node:assert/strict"

const { aCuerpo, aCuerpoNuevo, aDatos, avisoDeIntento, crearUnaVez, ErrorAlta, fallasPrevias, filaVacia, lugar, mismoProducto, NUEVO, subirEnOrden, tieneDatos, trasIntento } =
  await import("../lib/formulario-producto.ts")

const DETALLE = {
  sku: "FR-103", nombre: "Líquido de frenos", categoria: "Frenos", marca: "Frenotec", referencia_fabricante: "FT-4", especificacion: null, garantia_meses: 6,
  proveedor: "Andina", costo_promedio_cop: 24000, precio_cop: 38000, ubicacion: "A-3", stock_minimo: 0, tiempo_reposicion_dias: 3,
  vehiculos: [{ marca: "Mazda", linea: "3", anio_desde: 2014, anio_hasta: 2019, motor: null, nota: null }, { marca: null, linea: null, anio_desde: null, anio_hasta: null, motor: null, nota: "Universal" }],
}
const intento = (cambios = {}) => { const datos = { ...aDatos(DETALLE), ...cambios }; return { datos, cuerpo: aCuerpoNuevo(datos) } }
const http = (status) => Object.assign(new Error(`HTTP ${status}`), { status })
/** API simulada: cada llamada toma la siguiente respuesta; un Error se lanza. */
function servidor({ leer = [], crear = [] }) {
  const llamadas = []
  const tomar = (l) => { assert.ok(l.length, "llamada inesperada: " + llamadas.at(-1)); const r = l.shift(); if (r instanceof Error) throw r; return r }
  return { llamadas, api: { leer: async (sku) => { llamadas.push("GET " + sku); return tomar(leer) }, crear: async (c) => { llamadas.push("POST " + c.sku); return tomar(crear) } } }
}

test("ida y vuelta: lo que llega de la API se envía igual", () => {
  assert.deepEqual(aCuerpoNuevo(aDatos(DETALLE)), DETALLE)
  assert.deepEqual(aDatos(DETALLE).vehiculos.map((v) => v.varios), [false, true])
  assert.ok(!("sku" in aCuerpo(aDatos(DETALLE))) && !("precio_cop" in aCuerpo(aDatos(DETALLE))))
})
test("el envío recorta espacios y manda null en lo vacío", () => {
  const c = aCuerpo({ ...aDatos(DETALLE), nombre: " Guaya ", especificacion: "  ", vehiculos: [{ ...filaVacia(1), marca: " Kia " }] })
  assert.equal(c.nombre, "Guaya"); assert.equal(c.especificacion, null)
  assert.deepEqual(c.vehiculos, [{ marca: "Kia", linea: null, anio_desde: null, anio_hasta: null, motor: null, nota: null }])
})
test("lugar nombra el campo o el vehículo", () => {
  const f = aDatos(DETALLE)
  assert.equal(lugar("nombre", f), "Nombre")
  assert.equal(lugar("especificacion", f), "Especificación")
  assert.equal(lugar("vehiculos", f), "Vehículos")
  assert.equal(lugar("vehiculos.0.linea", f), "Vehículo 1 (Mazda 3) · Línea")
  assert.equal(lugar("vehiculos.1", f), "Vehículo 2 (Varios modelos)")
  assert.equal(lugar("solicitud", f), undefined)
})
test("textos de espacios y vehículo sin marca se avisan antes de enviar", () => {
  assert.deepEqual(fallasPrevias(aDatos(DETALLE)), [])
  assert.deepEqual(fallasPrevias({ ...aDatos(DETALLE), nombre: " a  ", vehiculos: [filaVacia(1, true), filaVacia(2)] }).map((x) => x.campo), ["nombre", "vehiculos.1.marca"])
  assert.equal(NUEVO.vehiculos.length, 1)
})
test("una fila tiene datos si algún campo no está en blanco", () => {
  assert.equal(tieneDatos({ ...filaVacia(1, true), nota: "  " }), false)
  assert.equal(tieneDatos({ ...filaVacia(1, true), nota: "x" }), true)
})
test("mismo producto: ignora mayúsculas y el orden de las claves, no los valores", () => {
  const al_reves = Object.fromEntries(Object.entries(DETALLE).reverse())
  assert.ok(mismoProducto({ ...al_reves, proveedor: "ANDINA", vehiculos: DETALLE.vehiculos.map((v) => Object.fromEntries(Object.entries(v).reverse())) }, DETALLE))
  assert.ok(!mismoProducto({ ...DETALLE, precio_cop: 39000 }, DETALLE))
  assert.ok(!mismoProducto({ ...DETALLE, vehiculos: DETALLE.vehiculos.slice(1) }, DETALLE))
})

test("alta normal: un POST y ninguna consulta", async () => {
  const s = servidor({ crear: [{}] }), n = intento()
  assert.equal(await crearUnaVez(n, [], s.api), n); assert.deepEqual(s.llamadas, ["POST FR-103"])
})
test("un rechazo con respuesta se muestra y no queda pendiente", async () => {
  for (const st of [401, 403, 409, 422]) {
    const s = servidor({ crear: [http(st)] }), p = []
    await assert.rejects(crearUnaVez(intento(), p, s.api), { status: st }); assert.equal(p.length, 0); assert.equal(s.llamadas.length, 1)
  }
})
test("POST sin respuesta pero creado: se reconoce en la misma llamada", async () => {
  const s = servidor({ crear: [new TypeError("red")], leer: [DETALLE] }), n = intento()
  assert.equal(await crearUnaVez(n, [], s.api), n); assert.deepEqual(s.llamadas, ["POST FR-103", "GET FR-103"])
})
test("POST y GET perdidos, se corrige el nombre y se reintenta: no hay segundo POST", async () => {
  const s = servidor({ crear: [new TypeError("red")], leer: [new TypeError("red"), DETALLE] }), p = [], a = intento(), b = intento({ nombre: "Otro nombre" })
  await assert.rejects(crearUnaVez(a, p, s.api), { message: "No se pudo comprobar si FR-103 quedó creado. Intente de nuevo." })
  assert.equal(await crearUnaVez(b, p, s.api), a); assert.deepEqual(s.llamadas, ["POST FR-103", "GET FR-103", "GET FR-103"])
})
test("si la consulta sigue fallando (red, 5xx, 401, 403) no se envía otro POST", async () => {
  for (const e of [new TypeError("red"), http(503), http(401), http(403)]) {
    const s = servidor({ leer: [e] }), p = [intento()]
    await assert.rejects(crearUnaVez(intento({ nombre: "Otro nombre" }), p, s.api), (x) => x instanceof ErrorAlta && x.causa === e); assert.deepEqual(s.llamadas, ["GET FR-103"]); assert.equal(p.length, 1)
  }
})
test("un 404 permite volver a enviar", async () => {
  const s = servidor({ leer: [http(404)], crear: [{}] }), n = intento({ nombre: "Otro nombre" })
  assert.equal(await crearUnaVez(n, [intento()], s.api), n)
})
test("SKU cambiado antes de reintentar: se consulta el del envío anterior", async () => {
  const s = servidor({ leer: [DETALLE] }), a = intento()
  assert.equal(await crearUnaVez(intento({ sku: "FR-104" }), [a], s.api), a); assert.deepEqual(s.llamadas, ["GET FR-103"])
})
test("el SKU es de otro producto: se dice y no se envía; con otro SKU sí", async () => {
  const otro = { ...DETALLE, referencia_fabricante: "ZZ-1" }
  const s = servidor({ leer: [otro] }), p = [intento()]
  await assert.rejects(crearUnaVez(intento(), p, s.api), { message: "El SKU FR-103 ya es de otro producto. Escriba otro." }); assert.equal(p.length, 0)
  const s2 = servidor({ leer: [otro], crear: [{}] }), n = intento({ sku: "FR-104" })
  assert.equal(await crearUnaVez(n, [intento()], s2.api), n); assert.deepEqual(s2.llamadas, ["GET FR-103", "POST FR-104"])
})
test("un envío que termina tarde: el 409 del segundo POST se reconoce como propio", async () => {
  const s = servidor({ leer: [http(404), DETALLE], crear: [http(409)] }), a = intento()
  assert.equal(await crearUnaVez(intento({ nombre: "Otro nombre" }), [a], s.api), a)
})
test("dos envíos sin respuesta con el mismo SKU: reconoce cuál quedó", async () => {
  const a = intento(), b = intento({ nombre: "Otro nombre" }), s = servidor({ leer: [b.cuerpo, b.cuerpo] })
  assert.equal(await crearUnaVez(intento({ nombre: "Tercero" }), [a, b], s.api), b)
})
test("aviso tras reconocer un envío anterior; lo escrito después se conserva", () => {
  const a = intento(), b = intento({ sku: "FR-104", precio_cop: "40000", nombre: "Otro nombre" })
  assert.equal(avisoDeIntento(a, intento()), "")
  assert.equal(avisoDeIntento(a, b), "FR-103 ya había quedado creado con los datos del envío anterior. El SKU no se puede cambiar. El precio quedó en $38.000: cámbielo en Precios y reglas. Guarde los cambios que hizo después.")
  const f = trasIntento(a, b.datos); assert.deepEqual([f.sku, f.precio_cop, f.nombre], ["FR-103", "38000", "Otro nombre"])
})

const subida = async (hayPortada, malas) => { const r = []; const faltan = await subirEnOrden(["a", "b", "c"], hayPortada, async (x) => { if (malas.includes(x)) throw new Error(x); r.push(x) }); return [r.join(""), [...faltan].map(([k, e]) => k + (e ? "!" : "")).join("")] }
test("sin portada, si falla la primera se detiene y quedan todas en orden", async () => assert.deepEqual(await subida(false, ["a"]), ["", "a!bc"]))
test("con la portada arriba, una que falla no detiene las demás", async () => assert.deepEqual(await subida(false, ["b"]), ["ac", "b!"]))
test("con portada ya guardada, tampoco la primera", async () => assert.deepEqual(await subida(true, ["a"]), ["bc", "a!"]))
test("todas suben", async () => assert.deepEqual(await subida(false, []), ["abc", ""]))
