import test from "node:test"
import assert from "node:assert/strict"
import { escenario } from "../lib/escenario.mjs"

const C = [{ inversion_cop: 650000, valor_ventas_cop: 59000 }, { inversion_cop: 850000, valor_ventas_cop: 1539000 }, { inversion_cop: 0, valor_ventas_cop: 2855000 }]
test("menos 20 %, sin contar campañas sin inversión", () => {
  const e = escenario(C, 20)
  assert.deepEqual([e.inversion, e.nueva, e.ahorro, e.ventas], [1500000, 1200000, 300000, 1278400])
  assert.equal(e.roas.toFixed(2), "1.07")
})
test("sin reducción no cambia nada", () => assert.equal(escenario(C, 0).ventas, 1598000))
test("sin campañas con inversión no hay ROAS", () => assert.deepEqual(escenario([C[2]], 20), { inversion: 0, nueva: 0, ahorro: 0, ventas: 0, roas: null }))
