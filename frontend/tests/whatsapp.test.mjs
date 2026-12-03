import test from "node:test"
import assert from "node:assert/strict"

const datos = new Map()
Object.defineProperty(globalThis, "sessionStorage", { configurable: true,
  value: { getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => datos.set(k, v), removeItem: (k) => datos.delete(k) } })
const { enlaceWhatsapp, esPaginaDeCliente, recordarCotizacion, enlaceDeCotizacion } = await import("../lib/whatsapp.ts")
const conCodigo = "https://wa.me/15550001111?text=Hola%2C%20quiero%20continuar%20con%20mi%20cotizaci%C3%B3n%20COT-AAAAA"
test.beforeEach(() => recordarCotizacion(null))

test("sin cotización abre un saludo general", () => {
  const u = new URL(enlaceWhatsapp("15550001111", null))
  assert.equal(u.origin + u.pathname, "https://wa.me/15550001111")
  assert.equal(u.searchParams.get("text"), "Hola, quiero cotizar un repuesto")
})
test("con cotización abre el enlace que trae su código", () => {
  recordarCotizacion(conCodigo)
  assert.equal(enlaceDeCotizacion(), conCodigo)
  assert.equal(enlaceWhatsapp("15550001111", enlaceDeCotizacion()), conCodigo)
})
test("una solicitud nueva sin precio olvida el código anterior", () => {
  recordarCotizacion(conCodigo); recordarCotizacion(undefined)
  assert.equal(enlaceDeCotizacion(), null)
  assert.equal(datos.size, 0)
})
test("un enlace guardado que no es de ese número se ignora", () => {
  for (const malo of ["javascript:alert(1)", "https://example.com/15550001111", "https://wa.me/15559999999?text=x", "https://wa.me/155500011112?text=x"])
    assert.match(enlaceWhatsapp("15550001111", malo), /^https:\/\/wa\.me\/15550001111\?text=Hola/)
})
test("sin número configurado no hay enlace", () => {
  assert.equal(enlaceWhatsapp(null, conCodigo), null)
  assert.equal(enlaceWhatsapp("", null), null)
})
test("solo sale en catálogo, repuesto y cotización", () => {
  for (const r of ["/", "/repuesto/", "/repuesto", "/solicitud/"]) assert.equal(esPaginaDeCliente(r), true, r)
  for (const r of ["/login/", "/bandeja/", "/gerencia/", "/indicadores/", "/baja/", "/solicitudes/"]) assert.equal(esPaginaDeCliente(r), false, r)
})
