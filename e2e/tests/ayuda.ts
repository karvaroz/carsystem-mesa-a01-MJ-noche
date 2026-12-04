import AxeBuilder from "@axe-core/playwright"
import { test as base, expect, type Page, type TestInfo } from "@playwright/test"

// Fallas de accesibilidad ya conocidas (corrida del 2026-12-04). Se miden aparte, en pruebas marcadas con
// test.fail(), para que no oculten fallas nuevas:
// - color-contrast: grises de texto bajo 4,5:1 sobre blanco (#6d7d8d 4,22; #8a98a6 2,94; #8593a1 3,14;
//   #8190a0 3,26; #7d8b99 3,48; text-muted-foreground #68798b 4,32; insignia verde #16845b sobre #e8f6ef 4,2).
// - aria-valid-attr-value: las pestañas de Radix en /bandeja/ apuntan con aria-controls a un panel que no existe,
//   porque la página no usa TabsContent.
const conocida = (regla: string, html: string) =>
  regla === "color-contrast" || (regla === "aria-valid-attr-value" && html.includes('aria-controls="radix-'))

/** Analiza la página con axe (WCAG 2 A/AA) y separa las fallas graves nuevas de las ya conocidas. */
export async function accesibilidad(page: Page, info: TestInfo, nombre: string) {
  const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze()
  await info.attach(`axe${nombre.replaceAll("/", "_")}.json`, { body: JSON.stringify(axe.violations, null, 2), contentType: "application/json" })
  const nuevas: string[] = []
  const conocidas: string[] = []
  for (const v of axe.violations.filter((x) => x.impact === "critical" || x.impact === "serious")) {
    const propias = v.nodes.filter((n) => !conocida(v.id, n.html)).length
    const ya = v.nodes.length - propias
    if (propias) nuevas.push(`${nombre} ${v.id}: ${v.help} (${propias})`)
    if (ya) conocidas.push(`${nombre} ${v.id}: ${v.help} (${ya})`)
  }
  return { nuevas, conocidas }
}

// El recorrido guiado (Driver.js) se abre solo la primera vez y tapa los botones: se marca como visto.
export const test = base.extend({
  page: async ({ page }, usar) => {
    await page.addInitScript(() => {
      const original = Storage.prototype.getItem
      Storage.prototype.getItem = function (clave: string) {
        return clave.startsWith("carsystem_guia") ? "1" : original.call(this, clave)
      }
    })
    await usar(page)
  },
})
export { expect }

export const unico = () => `${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`

type Rol = "asesor" | "gerencia"

export async function ingresar(page: Page, rol: Rol) {
  const usuario = process.env[rol === "asesor" ? "E2E_ASESOR" : "E2E_GERENCIA"]
  const clave = process.env[rol === "asesor" ? "E2E_ASESOR_CLAVE" : "E2E_GERENCIA_CLAVE"]
  if (!usuario || !clave) throw new Error(`Faltan las variables de entorno del usuario ${rol}`)
  await page.goto("/login/")
  await page.locator("#usuario").fill(usuario)
  await page.locator("#contrasena").fill(clave)
  await page.getByRole("button", { name: "Entrar" }).click()
  await page.waitForURL(rol === "gerencia" ? /\/gerencia\/$/ : /\/bandeja\/$/)
}

type Pedido = { nombre: string; sku?: string; vehiculo?: { marca: string; linea: string; anio: string }; mensaje?: string; ley?: boolean }

/** Llena el formulario público /solicitud/ y lo envía. */
export async function solicitar(page: Page, p: Pedido) {
  await page.goto("/solicitud/")
  await page.locator("#nuevo").selectOption(p.sku ?? "FR-101")
  await page.getByRole("button", { name: "Agregar", exact: true }).click()
  if (p.vehiculo) {
    await page.locator("#marca").fill(p.vehiculo.marca)
    await page.locator("#linea").fill(p.vehiculo.linea)
    await page.locator("#anio").fill(p.vehiculo.anio)
  }
  if (p.mensaje) await page.locator("#mensaje").fill(p.mensaje)
  await page.locator("#nombre").fill(p.nombre)
  await page.locator("#correo").fill(`e2e.${unico()}@correo.co`)
  const origen = page.locator("#origen")
  if (!(await origen.inputValue())) await origen.selectOption({ index: 1 })
  if (p.ley !== false) await page.locator("#ley").click()
  await page.getByRole("button", { name: /Solicitar precio/ }).click()
}

/** Busca una solicitud en la bandeja por el nombre del cliente y devuelve su tarjeta. */
export async function tarjeta(page: Page, nombre: string, pestana: "Requieren acción" | "Por cerrar" = "Requieren acción") {
  await page.getByRole("tab", { name: new RegExp(pestana) }).click()
  await page.getByLabel("Buscar en la bandeja").fill(nombre)
  const t = page.locator("article").filter({ hasText: nombre })
  await expect(t).toHaveCount(1)
  return t
}
