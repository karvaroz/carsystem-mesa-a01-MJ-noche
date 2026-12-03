import test from "node:test"
import assert from "node:assert/strict"

const { avisoDesactivar, paraAsignar } = await import("../lib/vendedores.ts")
const v = (id, activo) => ({ id, nombre: `V${id}`, correo: `v${id}@example.com`, activo, ultima_asignacion: null })

test("al desactivar uno de varios, las compras van a los demás", () => {
  assert.equal(avisoDesactivar([v(1, 1), v(2, 1), v(3, 0)], 1), "Las compras nuevas por WhatsApp irán a los demás vendedores activos. Las que ya tiene no cambian.")
})
test("al desactivar el único activo, avisa que el agente no podrá confirmar", () => {
  assert.equal(avisoDesactivar([v(1, 1), v(2, 0)], 1), "Es el único vendedor activo. El agente no podrá confirmar compras por WhatsApp hasta que active a alguien.")
})
test("para asignar se ofrecen los activos, sin el actual", () => {
  assert.deepEqual(paraAsignar([v(1, 1), v(2, 1), v(3, 0)], 1).map((x) => x.id), [2])
  assert.deepEqual(paraAsignar([v(1, 1), v(2, 1)], null).map((x) => x.id), [1, 2])
})
