import test from "node:test"
import assert from "node:assert/strict"

const { agrupar, REGLAS, textoPendientes, tituloRegla } = await import("../lib/diagnostico.ts")

const p = (id, regla, resuelto_en = null) => ({ id, regla, registro: null, detalle: "", resuelto_en, resuelto_por: null, nota: null })
const HOY = "2026-12-03T10:00:00-05:00"
// En desorden a propósito: D-10 antes que D-2 si se comparan como texto.
const PROBLEMAS = [p(1, "D-10"), p(2, "X-1"), p(3, "D-2", HOY), p(4, "D-5"), p(5, "D-5", HOY), p(6, "D-5")]
const reglas = (grupos) => grupos.map((g) => g.regla)
const ids = (grupos) => grupos.map((g) => g.filas.map((f) => f.id))

test("las 16 reglas tienen título", () => {
  assert.deepEqual(Object.keys(REGLAS), Array.from({ length: 16 }, (_, i) => `D-${i + 1}`))
  assert.equal(new Set(Object.values(REGLAS)).size, 16)
  assert.equal(tituloRegla("D-5"), "Cotizaciones sin hora de envío del precio")
})
test("una regla desconocida muestra su código y va al final", () => {
  assert.equal(tituloRegla("D-17"), "D-17")
  const grupos = agrupar([p(1, "A-1"), p(2, "D-16"), p(3, "D-1")], "todos")
  assert.deepEqual(grupos.map((g) => g.titulo), [REGLAS["D-1"], REGLAS["D-16"], "A-1"])
})
test("los grupos van por número de regla y las filas como llegaron", () => {
  const grupos = agrupar(PROBLEMAS, "todos")
  assert.deepEqual(reglas(grupos), ["D-2", "D-5", "D-10", "X-1"])
  assert.deepEqual(ids(grupos), [[3], [4, 5, 6], [1], [2]])
})
test("cada filtro deja lo suyo, sin grupos vacíos", () => {
  const pendientes = agrupar(PROBLEMAS, "pendientes"), resueltos = agrupar(PROBLEMAS, "resueltos")
  assert.deepEqual([reglas(pendientes), ids(pendientes)], [["D-5", "D-10", "X-1"], [[4, 6], [1], [2]]])
  assert.deepEqual([reglas(resueltos), ids(resueltos)], [["D-2", "D-5"], [[3], [5]]])
  assert.deepEqual(agrupar([], "todos"), [])
  assert.deepEqual(agrupar([p(1, "D-1")], "resueltos"), [])
})
test("las cuentas son de toda la regla, no del filtro", () => {
  for (const filtro of ["pendientes", "resueltos", "todos"]) {
    const g = agrupar(PROBLEMAS, filtro).find((x) => x.regla === "D-5")
    assert.deepEqual([g.pendientes, g.total], [2, 3], filtro)
  }
  assert.equal(agrupar(PROBLEMAS, "todos")[0].pendientes, 0)
})
test("el texto de pendientes distingue uno de varios", () => {
  assert.equal(textoPendientes(1, 1), "1 pendiente de 1")
  assert.equal(textoPendientes(7, 16), "7 pendientes de 16")
  assert.equal(textoPendientes(0, 46), "0 pendientes de 46")
})
