import test from "node:test"
import assert from "node:assert/strict"

const { aCuerpo, aDatos, antiguedad, filtrar, jefesPosibles, mover, NUEVA, opciones } = await import("../lib/equipo.ts")

const p = (id, jefe_id = null, activo = true, otros = {}) => ({ id, jefe_id, activo, nombre: id, cargo: "", ...otros })
const ids = (lista) => lista.map((x) => x.id)
// E01 manda a E02 y E06; E02 manda a E04; E04 manda a E05.
const EQUIPO = [p("E01"), p("E02", "E01"), p("E06", "E01"), p("E04", "E02"), p("E05", "E04")]

test("una persona nueva puede reportarle a cualquiera activo", () => {
  assert.deepEqual(ids(jefesPosibles(EQUIPO, null)), ["E01", "E02", "E06", "E04", "E05"])
})
test("nadie le reporta a sí mismo ni a quien depende de él, a ningún nivel", () => {
  assert.deepEqual(ids(jefesPosibles(EQUIPO, "E02")), ["E01", "E06"])
  assert.deepEqual(ids(jefesPosibles(EQUIPO, "E01")), [])
  assert.deepEqual(ids(jefesPosibles(EQUIPO, "E05")), ["E01", "E02", "E06", "E04"])
})
test("un inactivo no se ofrece como jefe, pero quien está debajo de él sigue debajo", () => {
  const conInactivo = EQUIPO.map((x) => (x.id === "E04" ? { ...x, activo: false } : x))
  assert.deepEqual(ids(jefesPosibles(conInactivo, null)), ["E01", "E02", "E06", "E05"])
  assert.deepEqual(ids(jefesPosibles(conInactivo, "E02")), ["E01", "E06"])
})
test("un círculo en los datos no lo deja sin terminar", () => {
  const circulo = [p("E01", "E02"), p("E02", "E01"), p("E03", "E01"), p("E04")]
  assert.deepEqual(ids(jefesPosibles(circulo, "E03")), ["E01", "E02", "E04"])
  assert.deepEqual(ids(jefesPosibles(circulo, "E01")), ["E04"])
})

test("mover sube, baja y no cambia nada por fuera de la lista", () => {
  const lista = ["a", "b", "c"]
  assert.deepEqual(mover(lista, 2, 1), ["a", "c", "b"])
  assert.deepEqual(mover(lista, 0, 1), ["b", "a", "c"])
  assert.deepEqual(mover(lista, 0, 2), ["b", "c", "a"])
  assert.deepEqual(mover(lista, 0, -1), lista)
  assert.deepEqual(mover(lista, 2, 3), lista)
  assert.deepEqual(lista, ["a", "b", "c"]) // no cambia la original
})

test("la antigüedad se lee en palabras", () => {
  assert.deepEqual([null, 0, 1, 11].map(antiguedad), ["Sin dato", "Menos de un año", "1 año", "11 años"])
})
test("se busca por nombre o cargo, sin distinguir tildes ni mayúsculas, dentro del estado elegido", () => {
  const lista = [p("E04", null, true, { nombre: "Valentina Ríos", cargo: "Asesora" }), p("E06", null, false, { nombre: "Óscar Betancur", cargo: "Jefe de bodega" })]
  assert.deepEqual(ids(filtrar(lista, "", "activos")), ["E04"])
  assert.deepEqual(ids(filtrar(lista, "", "inactivos")), ["E06"])
  assert.deepEqual(ids(filtrar(lista, "", "todos")), ["E04", "E06"])
  assert.deepEqual(ids(filtrar(lista, " rios ", "todos")), ["E04"])
  assert.deepEqual(ids(filtrar(lista, "BODEGA", "todos")), ["E06"])
  assert.deepEqual(ids(filtrar(lista, "bodega", "activos")), [])
})

test("la API puede enviar 1 y 0 por verdadero y falso", () => {
  const lista = [p("E04", null, 1), p("E06", null, 0)]
  assert.deepEqual(ids(filtrar(lista, "", "activos")), ["E04"])
  assert.deepEqual(ids(filtrar(lista, "", "inactivos")), ["E06"])
  const d = aDatos({ ...DETALLE, externo: 0, activo: 1 })
  assert.deepEqual([d.externo, d.activo], [false, true]) // marcar y desmarcar una casilla no deja un cambio
})
test("una fila ofrece lo que no está en otra fila, y lo suyo", () => {
  const todas = [{ id: 1 }, { id: 2 }, { id: 3 }]
  const filas = [{ clave: 1, id: "1" }, { clave: 2, id: "2" }, { clave: 3, id: "" }]
  assert.deepEqual(ids(opciones(todas, filas, filas[1])), [2, 3])
  assert.deepEqual(ids(opciones(todas, filas, filas[2])), [3])
})

const DETALLE = {
  id: "E04", nombre: "Valentina Ríos", cargo: "Asesora", area: "Comercial", desde: 2022, reporta_a: "E02", externo: false, horas_semana: null,
  responsabilidades: ["Contestar WhatsApp", "Cotizar"], herramientas: [{ id: 9, nombre: "WhatsApp Web", detalle: null }, { id: 17, nombre: "Libreta", detalle: "Azul" }],
  accesos: [{ id: 8, nombre: "WhatsApp Business", nivel: "Compartido" }], activo: true, version: "0123456789abcdef",
}
const CUERPO = {
  nombre: "Valentina Ríos", cargo: "Asesora", area: "Comercial", desde: 2022, reporta_a: "E02", externo: false, horas_semana: null,
  responsabilidades: ["Contestar WhatsApp", "Cotizar"], herramientas: [{ id: 9, detalle: null }, { id: 17, detalle: "Azul" }], accesos: [{ id: 8, nivel: "Compartido" }],
}
test("guardar sin tocar nada envía lo mismo que se leyó, solo con los campos que la API acepta", () => {
  assert.deepEqual(aCuerpo(aDatos(DETALLE)), CUERPO)
})
test("lo que queda vacío va como null y los textos van sin espacios en los extremos", () => {
  const d = { ...aDatos(DETALLE), nombre: " Ana Gil ", desde: "", reporta_a: "", horas_semana: "12" }
  d.herramientas = [{ ...d.herramientas[1], detalle: "  " }]
  d.responsabilidades = [{ clave: 1, texto: " Cotizar " }]
  assert.deepEqual(aCuerpo(d), {
    ...CUERPO, nombre: "Ana Gil", desde: null, reporta_a: null, horas_semana: 12, responsabilidades: ["Cotizar"], herramientas: [{ id: 17, detalle: null }],
  })
})
test("una persona nueva empieza vacía y cada fila tiene su propia clave", () => {
  assert.deepEqual(aCuerpo(NUEVA).responsabilidades, [])
  const d = aDatos(DETALLE)
  const claves = [...d.responsabilidades, ...d.herramientas, ...d.accesos].map((x) => x.clave)
  assert.equal(new Set(claves).size, 5)
})
