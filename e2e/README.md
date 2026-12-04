# Pruebas de punta a punta (navegador)

Recorren la aplicación como lo haría una persona, con Chromium y [Playwright](https://playwright.dev):

| Archivo | Qué comprueba |
|---|---|
| `tests/publico.spec.ts` | Las páginas públicas cargan sin errores de consola, no se desbordan en celular y no tienen fallas graves de accesibilidad (axe, WCAG 2 A/AA). El formulario exige la Ley 1581, cotiza solo con existencias y vehículo compatible, y manda al asesor lo demás. |
| `tests/bandeja.spec.ts` | El asesor responde, envía el precio y registra la venta; no puede cerrar como perdida sin motivo; el HTML que escribe un cliente se muestra como texto. |
| `tests/permisos.spec.ts` | Sin sesión no se ve la bandeja; el asesor no cambia precios; gerencia no puede poner un precio bajo el costo y el cambio válido queda en la auditoría; accesibilidad de las pantallas internas. |

## En GitHub

El flujo `.github/workflows/e2e.yml` corre en cada pull request que toque la aplicación, y a mano desde *Actions → E2E → Run workflow*. Levanta PostgreSQL, carga los datos del caso, crea dos usuarios de prueba con contraseñas aleatorias (no se guardan en ninguna parte), arranca la API y corre las pruebas. El informe HTML y las capturas de las pruebas fallidas quedan como artefacto `informe-e2e`.

## En su equipo

Con la API corriendo en `http://127.0.0.1:8000` y dos usuarios creados con `python -m scripts.crear_usuario`:

```bash
cd e2e
npm install
npx playwright install chromium
E2E_ASESOR=... E2E_ASESOR_CLAVE=... E2E_GERENCIA=... E2E_GERENCIA_CLAVE=... npx playwright test
npx playwright show-report informe
```

`BASE_URL` cambia la dirección. No las corra contra producción: crean solicitudes, registran ventas y cambian el precio de FR-101.
