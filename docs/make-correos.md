# Correos con Make (ADR-003)

La API **no envía correos**: hace `POST` al webhook de Make (`MAKE_WEBHOOK_URL`) con un JSON que siempre trae el campo `tipo`. En Make se arma **un solo escenario**:

1. **Webhooks › Custom webhook** (copie su URL en `MAKE_WEBHOOK_URL`).
2. **Router** con una ruta por `tipo` (filtro: `tipo` = valor).
3. En cada ruta, un módulo de correo: **Microsoft 365 Email (Outlook) › Send an Email** (el que se usa), **Gmail › Send an email**, o **HTTP › Make a request** a la API de un proveedor (por ejemplo Resend). Plan gratuito de Make: 2 escenarios activos y unos 1.000 créditos al mes.
4. **Duplicados:** si Make tarda o falla, la API reintenta las respuestas pendientes. Para no enviar dos veces, guarde `solicitud_id` + `tipo` en un *Data store* y filtre los repetidos. **En `aviso_asesor` agregue `motivo` a la llave:** la misma solicitud puede avisar al entrar a la bandeja y otra vez al recibir su pedido web, y sin `motivo` el segundo aviso se perdería.

`APP_URL` define el dominio de todos los enlaces (nunca se toma del encabezado Host).

## Tipos de envío

| `tipo` | Para | Cuándo | Campos |
|---|---|---|---|
| `respuesta` | Cliente | Precio automático o confirmado por el asesor | `correo`, `nombre`, `solicitud_id`, `codigo` (COT-XXXXX), `whatsapp_url` (botón «Seguir por WhatsApp», si hay `WHATSAPP_NUMERO`), `pedido_url` (botón «Confirmar pedido»), `precio_total`, `vigencia_hasta`, `items[] {sku, producto, cantidad, precio_unitario}`, `mensaje` (texto del asesor), `enlace_baja` (si autorizó seguimiento) |
| `recordatorio` | Cliente | Seguimiento 1 y 2 (solo con autorización) | `correo`, `nombre`, `solicitud_id`, `numero`, `version_ab` (A/B), `enlace_baja` |
| `pedido` | Cliente | Confirmó su pedido en la web (una sola vez por cotización, si tiene correo) | `correo`, `nombre`, `solicitud_id`, `codigo`, `items[] {sku, producto, cantidad, precio_unitario}`, `total`, `entrega` (`recoger` o `domicilio`), `plazo` (p. ej. «en los próximos 15 minutos»), `pedido_url` (ver el estado). **Sin teléfono, dirección ni notas.** No se reintenta |
| `aviso_asesor` | Personal | Nueva solicitud en la bandeja, o pedido web (`motivo` = «Pedido web por confirmar», `urgencia` vacía) | `destinatarios[]` (correos del personal activo), `solicitud_id`, `urgencia`, `motivo`, `enlace` (a la bandeja). **Sin datos del cliente.** |
| `alerta_roas` | Gerencia | ROAS de una campaña de pauta bajo `ROAS_UMBRAL` | `campana`, `nombre`, `roas`, `umbral` (el destinatario se configura en Make) |
| `invitacion` | Nuevo usuario | Gerencia lo crea sin contraseña | `correo`, `usuario`, `enlace` (fijar contraseña), `vence_en_minutos` (1440) |
| `bienvenida` | Nuevo usuario | Gerencia lo crea con contraseña | `correo`, `usuario`, `rol`, `enlace` (ingreso). **Nunca incluye la contraseña.** |
| `restablecer_contrasena` | Usuario | "¿Olvidó su contraseña?" o gerencia envía enlace | `correo`, `usuario`, `enlace`, `vence_en_minutos` (30 por olvido, 1440 por gerencia) |
| `contrasena_cambiada` | Usuario | Tras restablecer o fijar una temporal | `correo`, `usuario` (aviso de seguridad: "si no fue usted, avise a gerencia") |

**Texto escrito por personas.** `items[].producto` es el nombre de un producto, que gerencia escribe en la página *Productos* y puede llevar `<` o `&`; igual que `nombre` y `mensaje`, debe pasar por `escapeHTML()` en el contenido HTML. Cómo hacerlo y cómo revisar el escenario activo: punto 6 del paso 12 de [make-paso-a-paso.md](make-paso-a-paso.md).

## Textos sugeridos

- **pedido:** "Hola {{nombre}}, recibimos su pedido {{codigo}} por {{total}}. Un asesor lo llama {{plazo}} para confirmarlo. Usted paga al recibir. Vea el estado aquí: {{pedido_url}}"
- **invitacion:** "Hola {{usuario}}, gerencia de Carsystem le creó una cuenta. Fije su contraseña aquí (vence en 24 horas): {{enlace}}"
- **restablecer_contrasena:** "Recibimos un pedido para cambiar su contraseña. Use este enlace en los próximos {{vence_en_minutos}} minutos: {{enlace}}. Si no fue usted, ignore este correo."
- **contrasena_cambiada:** "La contraseña de {{usuario}} se cambió. Si no fue usted, avise de inmediato a gerencia."

El agente de WhatsApp usa un **segundo escenario** con su propio webhook de Meta; su contrato está en [make-agente.md](make-agente.md). El correo al vendedor lo devuelve la API en `/api/agente/salida` (no es un `tipo` de este escenario).
