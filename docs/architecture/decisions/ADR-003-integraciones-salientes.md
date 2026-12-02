# ADR-003 · Integraciones con Gemini y Make solo desde la API, con un único webhook de Make

**Estado:** PROPUESTO · **Contexto:** DESIGN-MVP-01

## Contexto
La guía pide que Gemini y Make se llamen desde la API (2.md) y que la clave de Gemini viva solo en la API (SEC-08). El plan gratuito de Make tiene unos 1.000 créditos al mes y **2 escenarios activos** (consultado el 2026-12-01). El MVP necesita cuatro envíos: respuesta con precio, aviso al asesor, recordatorio y alerta de ROAS.

## Decisión
1. El navegador nunca llama a Gemini ni a Make: solo la API, con secretos de variables de entorno.
2. **Un solo escenario de Make** con un *Custom Webhook* y un **router** que bifurca por el campo `tipo` (`respuesta`, `aviso_asesor`, `recordatorio`, `alerta_roas`). El segundo escenario activo queda libre.
3. Cada llamada lleva `solicitud_id` + `tipo` para que un reintento no envíe dos correos (Make filtra duplicados con un almacén de datos o la API marca el envío).
4. Gemini responde JSON validado; si falla, se continúa sin IA (degradación).

## Alternativas descartadas
- Un escenario por tipo de envío: excede los 2 escenarios activos del plan gratuito.
- Enviar correo directamente desde la API por SMTP: la guía pide Make para correos y avisos (2.md).

## Consecuencias
- Hay que presupuestar créditos para las pruebas del jurado (recordatorio a 2 minutos).
- Si Make no está disponible, la API deja `envio_pendiente` y la bandeja lo muestra.
