import { accesibilidad, expect, solicitar, test, unico } from "./ayuda"

const PAGINAS = ["/", "/solicitud/", "/login/", "/olvide/"]

test.describe("Páginas públicas", () => {
  for (const ruta of PAGINAS) {
    test(`${ruta} carga sin errores, sin desbordarse y sin fallas graves de accesibilidad`, async ({ page }, info) => {
      const errores: string[] = []
      page.on("pageerror", (e) => errores.push(e.message))
      // El navegador anota cada respuesta 4xx/5xx como error de consola; se revisan aparte por dirección,
      // porque /api/auth/yo responde 401 a propósito cuando el visitante no tiene sesión.
      page.on("console", (m) => { if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) errores.push(m.text()) })
      page.on("response", (r) => {
        if (r.status() >= 400 && !(r.status() === 401 && r.url().endsWith("/api/auth/yo"))) errores.push(`${r.status()} ${r.url()}`)
      })

      const r = await page.goto(ruta)
      expect(r?.status()).toBe(200)
      await page.waitForLoadState("networkidle")
      await expect(page.locator("h1").first()).toBeVisible()

      // Sin desplazamiento horizontal (también en el proyecto «celular»).
      const ancho = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(ancho, "la página se desborda a lo ancho").toBeLessThanOrEqual(0)

      const { nuevas } = await accesibilidad(page, info, ruta)
      expect.soft(nuevas, "fallas graves de accesibilidad").toEqual([])

      expect(errores).toEqual([])
    })
  }

  // Defecto conocido: grises de texto con contraste menor a 4,5:1 (detalle en ayuda.ts).
  // Cuando se corrijan los colores, esta prueba empezará a pasar y Playwright la marcará como fallida: quite test.fail().
  test("el texto de las páginas públicas cumple el contraste WCAG AA", async ({ page }, info) => {
    test.fail()
    const conocidas: string[] = []
    for (const ruta of PAGINAS) {
      await page.goto(ruta)
      await page.waitForLoadState("networkidle")
      conocidas.push(...(await accesibilidad(page, info, ruta)).conocidas)
    }
    expect(conocidas).toEqual([])
  })
})

test.describe("Formulario de solicitud", () => {
  test("sin la autorización de la Ley 1581 no se envía", async ({ page }) => {
    await solicitar(page, { nombre: `Sin ley ${unico()}`, ley: false })
    await expect(page.getByRole("checkbox", { name: /Ley 1581/ })).toHaveAttribute("aria-invalid", "true")
    await expect(page.getByText("Necesitamos su autorización para responder la solicitud.")).toBeVisible()
    await expect(page.getByRole("alert").filter({ hasText: "Revise los campos marcados" })).toBeVisible()
    await expect(page).toHaveURL(/\/solicitud\/$/)
  })

  test("con existencias y vehículo compatible el precio sale solo", async ({ page }) => {
    await solicitar(page, { nombre: `Auto ${unico()}`, sku: "FR-101", vehiculo: { marca: "Mazda", linea: "3", anio: "2016" } })
    await expect(page.getByRole("heading", { name: "¡Su cotización está lista!" })).toBeVisible()
    await expect(page.getByText(/Total: \$/)).toBeVisible()
  })

  test("sin vehículo pasa a un asesor", async ({ page }) => {
    await solicitar(page, { nombre: `Asesor ${unico()}` })
    await expect(page.getByRole("heading", { name: "Recibimos su solicitud" })).toBeVisible()
  })

  // Defecto conocido (revisión del 2026-12-03): el campo reemplaza el vacío por 1 en cada tecla,
  // así que al borrar «1» y escribir «5» queda 15. Cuando se corrija, esta prueba empezará a pasar
  // y Playwright la marcará como fallida: quite test.fail().
  test("la cantidad del carrito se puede reescribir", async ({ page }) => {
    test.fail()
    await page.goto("/solicitud/")
    await page.locator("#nuevo").selectOption("FR-101")
    await page.getByRole("button", { name: "Agregar", exact: true }).click()
    const cantidad = page.getByLabel(/Cantidad de/)
    await cantidad.press("End")
    await cantidad.press("Backspace")
    await cantidad.pressSequentially("5")
    await expect(cantidad).toHaveValue("5", { timeout: 2_000 })
  })
})
