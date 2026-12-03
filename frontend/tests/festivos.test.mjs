import test from "node:test"
import assert from "node:assert/strict"

const { diaLargo, pasados, proximos } = await import("../lib/festivos.ts")
const f = (...fechas) => fechas.map((fecha) => ({ fecha }))
const fechas = (lista) => lista.map((x) => x.fecha)

test("el día se lee completo y no se corre por la zona horaria", (t) => {
  const zona = process.env.TZ
  t.after(() => { if (zona === undefined) delete process.env.TZ; else process.env.TZ = zona })
  assert.equal(diaLargo("2026-12-08"), "martes 8 de diciembre de 2026")
  for (const tz of ["UTC", "America/Bogota"]) {
    process.env.TZ = tz
    assert.equal(diaLargo("2026-12-08"), "martes 8 de diciembre de 2026", tz)
  }
})
test("los próximos van del más cercano al más lejano y los anteriores del más reciente al más antiguo", () => {
  const lista = f("2027-01-01", "2026-07-20", "2026-12-25", "2026-11-16")
  assert.deepEqual(fechas(proximos(lista, "2026-12-03")), ["2026-12-25", "2027-01-01"])
  assert.deepEqual(fechas(pasados(lista, "2026-12-03")), ["2026-11-16", "2026-07-20"])
  assert.deepEqual(fechas(lista), ["2027-01-01", "2026-07-20", "2026-12-25", "2026-11-16"]) // no reordena la original
})
test("el de hoy cuenta como anterior", () => {
  const lista = f("2026-12-08", "2026-12-09")
  assert.deepEqual(fechas(proximos(lista, "2026-12-08")), ["2026-12-09"])
  assert.deepEqual(fechas(pasados(lista, "2026-12-08")), ["2026-12-08"])
})
