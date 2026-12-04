import { expect, ingresar, solicitar, tarjeta, test, unico } from "./ayuda"

test.describe("Bandeja del asesor", () => {
  test("responder, enviar el precio y registrar la venta", async ({ browser, page }) => {
    const nombre = `Venta E2E ${unico()}`
    // El cliente pide en una sesión aparte (sin cookies del personal).
    const cliente = await browser.newPage()
    await solicitar(cliente, { nombre })
    await expect(cliente.getByRole("heading", { name: "Recibimos su solicitud" })).toBeVisible()
    await cliente.close()

    await ingresar(page, "asesor")
    const t = await tarjeta(page, nombre)
    await t.getByLabel("Respuesta para el cliente").fill("Buen día, tenemos las pastillas disponibles para entrega hoy.")
    await t.getByRole("button", { name: "Revisar precio y enviar" }).click()

    const envio = page.getByRole("dialog")
    await expect(envio).toContainText("Revise antes de enviar")
    await envio.getByRole("button", { name: /Enviar precio|Confirmar precio/ }).click()
    await expect(envio).toBeHidden()

    const abierta = await tarjeta(page, nombre, "Por cerrar")
    await abierta.getByRole("button", { name: "Cerrar solicitud" }).click()
    const cierre = page.getByRole("dialog")
    await expect(cierre.locator("#resultado")).toHaveValue("ganada")
    await cierre.getByRole("button", { name: "Registrar venta" }).click()
    await expect(cierre).toBeHidden()
    await page.getByLabel("Buscar en la bandeja").fill(nombre)
    await expect(page.locator("article").filter({ hasText: nombre })).toHaveCount(0)
  })

  test("no se puede cerrar como perdida sin motivo", async ({ browser, page }) => {
    const nombre = `Perdida E2E ${unico()}`
    const cliente = await browser.newPage()
    await solicitar(cliente, { nombre })
    await expect(cliente.getByRole("heading", { name: "Recibimos su solicitud" })).toBeVisible()
    await cliente.close()

    await ingresar(page, "asesor")
    const t = await tarjeta(page, nombre)
    await t.getByRole("button", { name: "Cerrar como perdida" }).click()
    const cierre = page.getByRole("dialog")
    const boton = cierre.getByRole("button", { name: "Cerrar como perdida" })
    if (await boton.isEnabled()) await boton.click()
    await expect(cierre, "sin motivo el diálogo debe seguir abierto").toBeVisible()

    await cierre.locator("#motivo").selectOption("Precio")
    await boton.click()
    await expect(cierre).toBeHidden()
    await page.getByLabel("Buscar en la bandeja").fill(nombre)
    await expect(page.locator("article").filter({ hasText: nombre })).toHaveCount(0)
  })

  test("el mensaje del cliente se muestra como texto, sin ejecutar HTML", async ({ browser, page }) => {
    const nombre = `XSS E2E ${unico()}`
    const ataque = `<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>`
    const cliente = await browser.newPage()
    await solicitar(cliente, { nombre, mensaje: ataque })
    await expect(cliente.getByRole("heading", { name: "Recibimos su solicitud" })).toBeVisible()
    await cliente.close()

    let dialogos = 0
    page.on("dialog", (d) => { dialogos++; void d.dismiss() })
    await ingresar(page, "asesor")
    const t = await tarjeta(page, nombre)
    await expect(t).toContainText('<img src=x onerror="window.__xss=1">')
    expect(await t.locator("img[src='x'], script").count()).toBe(0)
    expect(await page.evaluate(() => (window as unknown as { __xss?: number }).__xss)).toBeUndefined()
    expect(dialogos).toBe(0)
  })
})
