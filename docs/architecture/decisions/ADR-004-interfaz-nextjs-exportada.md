# ADR-004 · Interfaz en Next.js + TypeScript + shadcn/ui, exportada y servida por la API

**Estado:** Aceptado por el dueño el 2026-12-01 (durante el bootcamp) · **Reemplaza:** la parte de interfaz de ADR-001 (plantillas Jinja2)

## Contexto
El dueño pidió Next.js + TypeScript + shadcn/ui y luego un rediseño UX (azul marino y ámbar, búsqueda por vehículo, filtros, cesta de cotización) con una guía de recorrido. La guía del bootcamp pide "interfaz servida por la API", un solo proceso y arranque con un comando (2.md).

## Decisión
- Next.js 16.4.6 con `output: "export"`: `next build` genera archivos estáticos en `frontend/out/`.
- **FastAPI sirve `frontend/out/` en el mismo origen que `/api`**: un solo proceso en ejecución, sin CORS; la cookie de sesión y el token CSRF funcionan igual.
- `frontend/out/` **se versiona**: el jurado arranca con `iniciar.bat` sin instalar Node.js. Quien cambie la interfaz ejecuta `npm run build` y sube el resultado.
- Componentes shadcn/ui (Radix) copiados en `frontend/components/ui/`.
- Guía de recorrido con **Driver.js 1.14.0** (MIT, sin dependencias, funciona en `useEffect` con exportación estática). Se descartaron NextStepjs (requiere `motion` y proveedor; su ventaja multipágina no se necesita), Onborda (sin publicaciones desde 2024-12) y React Joyride (≈10 dependencias).
- La cesta de cotización vive en `localStorage` solo como comodidad del visitante (si falla, queda en memoria); la API sigue limitando a 5 referencias por solicitud.

## Consecuencias
- **CSP:** Next exportado inserta scripts de arranque en línea, así que `script-src` y `style-src` permiten `'unsafe-inline'`. Mitigación: React escapa todo texto, no se usa `dangerouslySetInnerHTML`, y se mantienen `default-src 'self'`, `connect-src 'self'`, `frame-ancestors 'none'` y `object-src 'none'` (SR-12 queda parcialmente debilitado frente a ADR-001; riesgo aceptado).
- Se agregan Node.js 24 y npm como herramienta de **desarrollo** (no de ejecución).
- Docker (pedido por el dueño, aunque la guía lo deja fuera de alcance): `docker-compose.yml` con backend (FastAPI) y frontend (nginx que sirve `out/` y reenvía `/api`). El arranque oficial sigue siendo `iniciar.bat` / `iniciar.sh`.

## Dependencias nuevas (GOV-PRIN-005)
| Paquete | Versión | Licencia | Motivo |
|---|---|---|---|
| next, react, react-dom | 16.4.6 / 19.3.1 | MIT | Interfaz pedida por el dueño |
| shadcn (CLI) + radix-ui, class-variance-authority, lucide-react, tailwindcss | ver `package-lock.json` | MIT / ISC | Componentes accesibles de shadcn/ui |
| driver.js | 1.14.0 | MIT | Guía de recorrido |
| recharts | 3.10.1 | MIT | Gráficas de la página Indicadores (pedido de la dueña, 2026-12-03) |
| bcrypt (Python) | 5.1.0 | Apache-2.0 | Hash de contraseñas (SR-01) |
| httpx | 0.29.0 | BSD-3 | Llamadas a Gemini y Make |
