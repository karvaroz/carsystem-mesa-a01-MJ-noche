import AxeBuilder from "@axe-core/playwright"
import { expect, ingresar, test } from "./ayuda"

test.describe("Permisos y gerencia", () => {
  test("sin sesión, la bandeja lleva al ingreso", async ({ page }) => {
    await page.goto("/bandeja/")
    await expect(page).toHaveURL(/\/login\//)
  })

  test("contraseña equivocada no entra", async ({ page }) => {
    await page.goto("/login/")
    await page.locator("#usuario").fill(process.env.E2E_ASESOR ?? "asesor")
    await page.locator("#contrasena").fill("no-es-la-clave-123")
    await page.getByRole("button", { name: "Entrar" }).click()
    await expect(page.getByRole("alert")).toBeVisible()
    await expect(page).toHaveURL(/\/login\//)
  })

  test("el asesor no puede cambiar precios", async ({ page }) => {
    await ingresar(page, "asesor")
    await page.goto("/gerencia/precios/")
    await expect(page.getByText("No tiene permiso")).toBeVisible()
    await expect(page.getByLabel("Precio de lista de FR-101")).toHaveCount(0)
  })

  test("gerencia: un precio bajo el costo se rechaza y uno válido queda en la auditoría", async ({ page }) => {
    await ingresar(page, "gerencia")
    await page.goto("/gerencia/precios/")
    const campo = page.getByLabel("Precio de lista de FR-101")
    const fila = campo.locator("xpath=ancestor::*[.//button[normalize-space()='Guardar']][1]")

    await campo.fill("1000")
    await fila.getByRole("button", { name: "Guardar" }).click()
    await page.getByRole("button", { name: "Cambiar precio" }).click()
    await expect(page.getByText("por debajo del mínimo")).toBeVisible()

    await campo.fill("131000")
    await fila.getByRole("button", { name: "Guardar" }).click()
    await page.getByRole("button", { name: "Cambiar precio" }).click()
    await expect(page.getByText(/Precio de FR-101 actualizado/)).toBeVisible()

    await page.goto("/gerencia/auditoria/")
    await expect(page.getByText("FR-101").first()).toBeVisible()
  })

  test("las pantallas internas no tienen fallas graves de accesibilidad", async ({ page }, info) => {
    await ingresar(page, "gerencia")
    for (const ruta of ["/bandeja/", "/existencias/", "/gerencia/", "/gerencia/precios/", "/indicadores/"]) {
      await page.goto(ruta)
      await page.waitForLoadState("networkidle")
      const axe = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze()
      await info.attach(`axe${ruta.replaceAll("/", "_")}.json`, { body: JSON.stringify(axe.violations, null, 2), contentType: "application/json" })
      const graves = axe.violations.filter((v) => v.impact === "critical" || v.impact === "serious")
      expect.soft(graves.map((v) => `${ruta} ${v.id}: ${v.help} (${v.nodes.length})`)).toEqual([])
    }
  })
})
