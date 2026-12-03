import test from "node:test"
import assert from "node:assert/strict"

const { vehiculoValido, listaAnios, busquedaConVehiculo } = await import("../lib/vehiculo.ts")

const vehiculos = [
  { marca: "Mazda", lineas: [{ linea: "3", anio_desde: 2014, anio_hasta: 2019 }, { linea: "2", anio_desde: 2015, anio_hasta: 2020 }] },
  { marca: "Chevrolet", lineas: [{ linea: "Spark", anio_desde: null, anio_hasta: null }] },
]
const v = (marca = "", linea = "", anio = "") => ({ marca, linea, anio })
const vacio = v()

test("un vehículo completo y válido se conserva", () => {
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "3", "2016")), v("Mazda", "3", "2016"))
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "3", "2014")), v("Mazda", "3", "2014"))
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "3", "2019")), v("Mazda", "3", "2019"))
})
test("las búsquedas parciales que el formulario permite se conservan", () => {
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda")), v("Mazda"))
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "3")), v("Mazda", "3"))
  assert.deepEqual(vehiculoValido(vehiculos, v("", "", "2016")), v("", "", "2016"))
})
test("una marca desconocida descarta todo el vehículo", () => {
  assert.deepEqual(vehiculoValido(vehiculos, v("Tesla", "3", "2016")), vacio)
  assert.deepEqual(vehiculoValido(vehiculos, v("mazda", "3", "2016")), vacio)
})
test("una línea de otra marca o sin marca descarta la línea y el año", () => {
  assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "Spark", "2016")), v("Mazda"))
  assert.deepEqual(vehiculoValido(vehiculos, v("", "3", "2016")), vacio)
})
test("un año fuera del rango de la línea o que no es número se descarta", () => {
  for (const a of ["1800", "2013", "2020", "abc", "2016.5", "+2016", "2016 ", "0x7e0", "-1", "99999999999999999999"])
    assert.deepEqual(vehiculoValido(vehiculos, v("Mazda", "3", a)), v("Mazda", "3"), a)
})
test("sin rango en la línea, el año se valida contra los años que ofrece el selector", () => {
  assert.deepEqual(vehiculoValido(vehiculos, v("Chevrolet", "Spark", "2010")), v("Chevrolet", "Spark", "2010"))
  assert.deepEqual(vehiculoValido(vehiculos, v("Chevrolet", "Spark", "1999")), v("Chevrolet", "Spark"))
  assert.deepEqual(vehiculoValido(vehiculos, v("", "", "2027")), vacio)
})
test("sin lista de vehículos solo se acepta un año suelto del rango fijo del selector", () => {
  assert.deepEqual(vehiculoValido([], v("Mazda", "3", "2016")), vacio)
  assert.deepEqual(vehiculoValido([], v("", "", "2016")), v("", "", "2016"))
  assert.deepEqual(vehiculoValido([], v("", "", "1800")), vacio)
})
test("el resultado siempre aparece entre las opciones del selector", () => {
  const r = vehiculoValido(vehiculos, v("Mazda", "2", "2016"))
  assert.ok(listaAnios(vehiculos[0].lineas[1]).includes(r.anio))
  assert.deepEqual(listaAnios({ anio_desde: 2018, anio_hasta: 2019 }), ["2019", "2018"])
})
test("la búsqueda deja el vehículo en la dirección y conserva lo demás", () => {
  assert.equal(busquedaConVehiculo("?c=ABC", v("Mazda", "3", "2016")), "?c=ABC&marca=Mazda&linea=3&anio=2016")
  assert.equal(busquedaConVehiculo("?marca=Mazda&linea=3&anio=2016&c=ABC", v("Chevrolet")), "?marca=Chevrolet&c=ABC")
  assert.equal(busquedaConVehiculo("?marca=Mazda&anio=1800", vacio), "")
  assert.equal(busquedaConVehiculo("", vacio), "")
})

const { resolverVehiculo, mismoVehiculo } = await import("../lib/vehiculo.ts")
test("sin vehículo en la dirección se consulta de inmediato, sin esperar la lista", () => {
  for (const lista of ["cargando", "fallo", vehiculos]) assert.deepEqual(resolverVehiculo(lista, vacio), { vehiculo: vacio, limpiar: false })
})
test("con vehículo en la dirección se espera la lista", () => {
  assert.deepEqual(resolverVehiculo("cargando", v("Mazda", "3", "2016")), { vehiculo: null, limpiar: false })
})
test("si la lista no cargó se pide el catálogo completo y la dirección se deja como está", () => {
  assert.deepEqual(resolverVehiculo("fallo", v("Mazda", "3", "2016")), { vehiculo: vacio, limpiar: false })
})
test("si la lista no cargó, un año solo se sigue buscando (el selector tiene un rango fijo)", () => {
  assert.deepEqual(resolverVehiculo("fallo", v("", "", "2016")), { vehiculo: v("", "", "2016"), limpiar: false })
  assert.deepEqual(resolverVehiculo("fallo", v("Mazda", "", "2016")), { vehiculo: vacio, limpiar: false })
  assert.deepEqual(resolverVehiculo("fallo", v("", "", "1800")), { vehiculo: vacio, limpiar: false })
  assert.deepEqual(resolverVehiculo([], v("", "", "2016")), { vehiculo: v("", "", "2016"), limpiar: false })
})
test("con la lista, lo válido se usa y lo inválido se limpia de la dirección", () => {
  assert.deepEqual(resolverVehiculo(vehiculos, v("Mazda", "3", "2016")), { vehiculo: v("Mazda", "3", "2016"), limpiar: false })
  assert.deepEqual(resolverVehiculo(vehiculos, v("Mazda", "3", "1800")), { vehiculo: v("Mazda", "3"), limpiar: true })
  assert.deepEqual(resolverVehiculo(vehiculos, v("Tesla")), { vehiculo: vacio, limpiar: true })
})
test("mismoVehiculo compara los tres campos", () => {
  assert.equal(mismoVehiculo(v("Mazda", "3"), v("Mazda", "3")), true)
  assert.equal(mismoVehiculo(v("Mazda", "3"), v("Mazda", "3", "2016")), false)
})
