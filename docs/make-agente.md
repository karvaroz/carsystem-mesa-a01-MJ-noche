# Agente de WhatsApp: contrato de la API para Make

Implementa la parte de API de `automatizacion_ia_make.md`. Lo que se configura fuera del repositorio queda a cargo del equipo: la app de Meta y su número de prueba, el escenario de Make, la conexión de Gmail y el servicio de Render.

## Configuración (`.env`)

| Variable | Uso |
|---|---|
| `AGENTE_KEY` | Secreto que Make envía en el encabezado `X-Agente-Key`. Sin ella todo `/api/agente/*` responde **503** (apagado); con una clave incorrecta, **401**. |
| `WHATSAPP_NUMERO` | Número del agente (solo dígitos). La API arma `whatsapp_url` = `https://wa.me/<número>?text=Hola, quiero continuar con mi cotización COT-XXXXX`. |
| `VENDEDOR_n_NOMBRE`, `VENDEDOR_n_CORREO` | Se cargan al arrancar **solo si la tabla `vendedores` está vacía**. Después, gerencia los activa o desactiva con la API (`/api/vendedores`). |

## URL base
- **AWS (publicado):** `https://<dominio CloudFront>/api/agente/` (`terraform output dominio_cloudfront`; ver [despliegue.md](despliegue.md)). El comportamiento `/api/*` de CloudFront espera hasta 60 s la respuesta de la API (llamadas a Gemini).
- **Local:** `http://127.0.0.1:8000/api/agente/` (o un túnel público hacia ese puerto).

La clave `AGENTE_KEY` se guarda en AWS en el parámetro `/carsystem/prod/app/AGENTE_KEY` (SSM), no en un `.env`.

## Endpoints (todos con `X-Agente-Key`)

Fije el **código de la cotización en la URL desde la salida de `entrada`**, nunca desde la IA: así el agente no puede consultar otra cotización. Además, la API solo responde por cotizaciones vinculadas a un número de WhatsApp.

| Paso de Make | Método y ruta | Cuerpo | Respuesta |
|---|---|---|---|
| 2 · entrada | `POST /api/agente/entrada` | **formulario** `wa_id`, `mensaje_id`, `texto`, `nombre_perfil` (también acepta JSON) | `{modo: "conversacion", codigo, mensaje_cliente, contexto: {nombre, segmento, vehiculo, estado_conversacion, vendedor, en_horario, hoy}}`, o `{modo: "respuesta_fija", texto_fijo}`, o `{modo: "duplicado"}` |
| herramienta `ver_cotizacion` | `GET /api/agente/cotizacion/{codigo}` | — | ítems (cantidad, existencias, precio de lista, precio unitario, regla, subtotal), total, vigencia, vehículo, segmento, promociones, vendedor, notas |
| herramienta `buscar_alternativas` | `GET /api/agente/alternativas/{codigo}?categoria=&texto=` | — | hasta 5 `{sku, producto, categoria, existencias, precio}`, compatibles y con existencias |
| herramienta `modificar_carrito` | `POST /api/agente/carrito/{codigo}` | JSON `{"acciones":[{"tipo":"agregar\|quitar\|cambiar_cantidad","sku":"FI-601","cantidad":3}]}`. Cualquier otro campo (por ejemplo, un precio) → 422. | `{ok, cambios[], rechazos[], cotizacion}` |
| herramienta `preparar_compra` | `POST /api/agente/compra/{codigo}/preparar` | — | `{resumen: {items, total, vigencia_hasta, vehiculo}, pregunta: "¿Confirmas la compra?"}` |
| herramienta `confirmar_compra` | `POST /api/agente/compra/{codigo}/confirmar` | JSON `{"resumen_conversacion":"…","objeciones":"…"}` | `{ok: true, vendedor: {nombre}, llamar_antes_de, plazo}`, o `{ok: false, error}` si no se pasó por preparar |
| 5 · salida | `POST /api/agente/salida` | **formulario** `mensaje_id` (el de entrada), `codigo`, `respuesta` | `{texto_final, avisar_vendedor, vendedor: {nombre, correo}, correo: {asunto, html}}` |

Las violaciones de reglas de negocio (por ejemplo, la cotización ya confirmada o no vinculada) responden **409** con un mensaje que el agente puede repetir.

### Reglas que aplica la API
- **Vinculación:** el primer mensaje con `COT-XXXXX` vincula el número una sola vez. Otro número que use el mismo código recibe un texto fijo. Los mensajes sin código usan la última cotización vinculada a ese número.
- **Textos fijos (no gastan IA):** cuando no hay código o el código no existe; cuando el código ya está vinculado a otro número; cuando la cotización sigue en revisión (bandeja) o ya está cerrada («ya fue atendida por …»); con mensajes de más de 1.000 caracteres; y desde el mensaje 40 del día del mismo número.
- **Duplicados:** el mismo `mensaje_id` de Meta → `modo: duplicado`. La misma salida repetida devuelve el mismo texto y no vuelve a avisar al vendedor.
- **Precios:** salen del mismo motor de la web (descuento de segmento, ofertas y piso de margen). Cada cambio recalcula el total y renueva la vigencia. Cambiar el carrito anula una confirmación pendiente.
- **Revisión de montos:** si `respuesta` trae un monto o porcentaje que la API no entregó en esa conversación, `texto_final` se reemplaza por el resumen oficial y el mensaje queda con `requiere_revision = 1` (evidencia para la nota de IA).
- **Vendedor:** se asigna en orden de llegada (`ultima_asignacion`, `FOR UPDATE SKIP LOCKED`) entre los activos. `avisar_vendedor` sale `true` una sola vez.
- **Datos personales:** el contexto para la IA lleva solo el nombre de pila. El número y el correo del cliente van solo en el correo al vendedor, que arma la API.

## Gerencia
- `GET /api/vendedores` y `PATCH /api/vendedores/{id}` con `{activo}`: un vendedor inactivo deja de recibir compras.
- `PATCH /api/solicitudes/{id}/vendedor` con `{vendedor_id}`: reasigna una compra. Queda en la auditoría.
- En la bandeja, cada solicitud trae `codigo`, `estado_conversacion` y `vendedor`.

## Instrucciones del agente
[docs/prompts/agente_v1.md](prompts/agente_v1.md), con ajustes a los nombres de campo de esta API (`plazo`).
