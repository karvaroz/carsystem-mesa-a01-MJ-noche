import test from "node:test"
import assert from "node:assert/strict"

const datos = new Map()
Object.defineProperty(globalThis, "localStorage", { configurable: true,
  value: { getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => datos.set(k, v) } })
const { agregar, vaciar, MAX_ITEMS } = await import("../lib/cotizacion.ts")
const cesta = () => JSON.parse(datos.get("carsystem_cotizacion") ?? "[]")
const p = (sku) => ({ sku, producto: sku, precio_cop: 1000 })
test.beforeEach(() => vaciar())

test("agrega la cantidad elegida y la suma a la que había", () => {
  assert.equal(agregar(p("FR-101"), 2), "agregado")
  assert.equal(agregar(p("FR-101"), 4), "sumado")
  assert.equal(cesta()[0].cantidad, 6)
})
test("sin cantidad agrega una", () => { agregar(p("FR-101")); assert.equal(cesta()[0].cantidad, 1) })
test("nunca pasa de 50 ni baja de 1", () => {
  agregar(p("FR-101"), 49); agregar(p("FR-101"), 9)
  agregar(p("FR-102"), 0)
  assert.deepEqual(cesta().map((i) => i.cantidad), [50, 1])
})
test("una sexta referencia no entra", () => {
  for (let i = 0; i < MAX_ITEMS; i++) agregar(p(`FR-10${i}`), 1)
  assert.equal(agregar(p("MO-201"), 1), "lleno")
  assert.equal(cesta().length, 5)
})
