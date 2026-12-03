import test from "node:test"
import assert from "node:assert/strict"

const { destino } = await import("../lib/ingreso.ts")
const ORIGEN = "https://carsystem.example"

test("vuelve a la página pedida, con su consulta", () => {
  for (const s of ["/cotizar/", "/pqr/?a=1", "/gerencia/clientes/#lista", "/"]) assert.equal(destino(s, "asesor", ORIGEN), s)
})
test("sin página pedida va al inicio de cada rol", () => {
  for (const s of [null, ""]) {
    assert.equal(destino(s, "asesor", ORIGEN), "/bandeja/")
    assert.equal(destino(s, "gerencia", ORIGEN), "/gerencia/")
  }
})
test("nunca sale del sitio, ni con las formas que el navegador corrige", () => {
  const malas = ["https://evil.example/", "//evil.example/", "/\\evil.example/", "\\\\evil.example/", "/\t/evil.example/", "/\n/evil.example/", "/\r/evil.example/",
    "\t//evil.example/", "/.//evil.example/", "/..//evil.example/", "/%2e//evil.example/", "/a/..//evil.example/", "/.\\/evil.example/", "///evil.example/",
    "javascript:alert(1)", "evil.example", "//", "/\\"]
  for (const s of malas) assert.equal(destino(s, "asesor", ORIGEN), "/bandeja/", JSON.stringify(s))
})
test("no vuelve a la página de ingreso", () => {
  for (const s of ["/login/", "/login/?siguiente=%2Fpqr%2F", "/./login/"]) assert.equal(destino(s, "asesor", ORIGEN), "/bandeja/", s)
})
