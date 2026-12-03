import test from "node:test"
import assert from "node:assert/strict"

const { diasAbierta, nombreResponsable, situacion } = await import("../lib/pqr.ts")

test("los días abiertos se leen en palabras", () => {
  assert.deepEqual([0, 1, 12].map(diasAbierta), ["Desde hoy", "Hace 1 día", "Hace 12 días"])
})
test("una histórica continuada ya no está abierta", () => {
  assert.deepEqual(situacion({ estado: "Abierta", continua_en: null }), { tono: "alerta", texto: "Abierta" })
  assert.deepEqual(situacion({ estado: "Abierta", continua_en: "PQR-1001" }), { tono: "neutro", texto: "Continúa en PQR-1001" })
  assert.deepEqual(situacion({ estado: "Cerrada", continua_en: null }), { tono: "ok", texto: "Cerrada" })
})
test("un responsable que ya no trabaja en la empresa se marca con texto", () => {
  assert.equal(nombreResponsable({ responsable: "Óscar Betancur", responsable_activo: false }), "Óscar Betancur (Inactivo)")
  assert.equal(nombreResponsable({ responsable: "Óscar Betancur", responsable_activo: 0 }), "Óscar Betancur (Inactivo)")
  assert.equal(nombreResponsable({ responsable: "Óscar Betancur" }), "Óscar Betancur") // API anterior, durante un despliegue
  assert.equal(nombreResponsable({ responsable: "Óscar Betancur", responsable_activo: true }), "Óscar Betancur")
  assert.equal(nombreResponsable({ responsable: null, responsable_activo: null }), "Sin responsable")
})
