import test from "node:test"
import assert from "node:assert/strict"
import { bajoMinimo, delPrecio, numero, precioAutomatico, sobreCosto, sugerirSku, textoMargen } from "../lib/producto.mjs"

const P = [["FR-101", "Frenos"], ["FR-102", "Frenos"], ["EL-401", "Eléctrico"], ["FR-109", "Motor"]].map(([sku, categoria]) => ({ sku, categoria }))
test("sigue el número más alto del prefijo, aunque esté en otra categoría", () => assert.equal(sugerirSku(P, "Frenos"), "FR-110"))
test("categoría sin productos: sin sugerencia", () => assert.equal(sugerirSku(P, "Filtros"), ""))
test("prefijo agotado: sin sugerencia", () => assert.equal(sugerirSku([{ sku: "FR-999", categoria: "Frenos" }], "Frenos"), ""))
test("empate de prefijos: el primero en orden alfabético", () =>
  assert.equal(sugerirSku([{ sku: "ZZ-100", categoria: "Motor" }, { sku: "MO-201", categoria: "Motor" }], "Motor"), "MO-202"))
test("precio automático solo con marca, línea y los dos años", () => {
  const v = { marca: "Mazda", linea: "3", anio_desde: "2014", anio_hasta: "2019" }
  assert.equal(precioAutomatico(v), true)
  for (const k of Object.keys(v)) assert.equal(precioAutomatico({ ...v, [k]: " " }), false)
})
test("SKU que no cumple ^[A-Z]{2}-[0-9]{3}$ no cuenta: sin sugerencia", () =>
  assert.equal(sugerirSku([{ sku: "fr-101", categoria: "Frenos" }, { sku: "FR-0001", categoria: "Frenos" }], "Frenos"), ""))
test("SKU que no cumple no cambia el siguiente válido", () =>
  assert.equal(sugerirSku([{ sku: "FR-101", categoria: "Frenos" }, { sku: "fr-101", categoria: "Frenos" }, { sku: "FR-0001", categoria: "Frenos" }], "Frenos"), "FR-102"))

test("numero: separadores colombianos y hasta dos decimales", () => {
  assert.equal(numero(500000), "500.000")
  assert.equal(numero(36.986), "36,99")
})
test("ganancia sobre el costo con un decimal; sin costo no se calcula", () => {
  assert.equal(sobreCosto(38000, 24000), "58,3")
  assert.equal(sobreCosto(38000, 0), "—")
})
test("ganancia como parte del precio con un decimal; sin precio no se calcula", () => {
  assert.equal(delPrecio(38000, 24000), "36,8")
  assert.equal(delPrecio(0, 24000), "—")
})
test("margen mínimo en palabras, también con una API anterior o sin cargar", () => {
  assert.equal(textoMargen({ porcentaje: 36.99, del_precio_pct: 27 }), "27 % del precio con IVA (36,99 % sobre el costo)")
  assert.equal(textoMargen({ porcentaje: 37 }), "37 % sobre el costo")
  assert.equal(textoMargen(undefined), "—")
})
test("bajo el mínimo: el precio exacto del margen sí se permite", () => {
  assert.equal(bajoMinimo(14999, 10000, { porcentaje: 50 }), true)
  assert.equal(bajoMinimo(15000, 10000, { porcentaje: 50 }), false)
  assert.equal(bajoMinimo(1, 10000, undefined), false)
})
