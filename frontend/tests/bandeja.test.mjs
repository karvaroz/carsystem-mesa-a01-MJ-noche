import test from "node:test"
import assert from "node:assert/strict"

const { compraConfirmada, confirmadasPrimero, detallePorCerrar } = await import("../lib/bandeja.ts")

const s = (id, estado_conversacion) => ({ id, estado_conversacion })
const ids = (lista) => lista.map((x) => x.id)

test("solo compra_confirmada cuenta como compra confirmada", () => {
  assert.equal(compraConfirmada(s(1, "compra_confirmada")), true)
  for (const e of ["sin_whatsapp", "abierta", "confirmando", undefined]) assert.equal(compraConfirmada(s(1, e)), false, e)
})
test("las compras confirmadas van primero y cada grupo conserva el orden de la API", () => {
  const lista = [s(4, "abierta"), s(26, "compra_confirmada"), s(2, "sin_whatsapp"), s(9, "compra_confirmada"), s(7, "confirmando")]
  assert.deepEqual(ids(confirmadasPrimero(lista)), [26, 9, 4, 2, 7])
  assert.deepEqual(ids(lista), [4, 26, 2, 9, 7], "no modifica la lista recibida")
})
test("sin compras confirmadas el orden no cambia", () => {
  assert.deepEqual(ids(confirmadasPrimero([s(3, "abierta"), s(1, "sin_whatsapp")])), [3, 1])
  assert.deepEqual(confirmadasPrimero([]), [])
})
test("el indicador «Por cerrar» dice cuántas compras están confirmadas", () => {
  assert.equal(detallePorCerrar(0), "Con precio, sin resultado")
  assert.equal(detallePorCerrar(1), "1 compra confirmada por WhatsApp")
  assert.equal(detallePorCerrar(3), "3 compras confirmadas por WhatsApp")
})
