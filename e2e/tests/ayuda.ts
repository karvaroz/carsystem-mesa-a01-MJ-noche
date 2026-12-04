import { test as base, expect, type Page } from "@playwright/test"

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
