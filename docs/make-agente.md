# Agente de WhatsApp: contrato de la API para Make

Implementa la parte de API de `automatizacion_ia_make.md`. Lo que se configura fuera del repositorio queda a cargo del equipo: la app de Meta y su número de prueba, el escenario de Make y la conexión de correo (Outlook). Se hace clic por clic con [meta-whatsapp-paso-a-paso.md](meta-whatsapp-paso-a-paso.md) y [make-paso-a-paso.md](make-paso-a-paso.md).

**Dos formas de usarla.** El escenario de la guía usa un **agente sin herramientas**: solo llama a `entrada` y `salida`, y la API ejecuta la intención. Así no depende de si Make cuenta cada herramienta como un escenario activo (límite de 2 en el plan gratuito). Las rutas marcadas «herramienta» siguen disponibles para un agente con herramientas, que no envía `intencion`.

## Configuración (`.env`)

| Variable | Uso |
|---|---|
| `AGENTE_KEY` | Secreto que Make envía en el encabezado `X-Agente-Key`. Sin ella todo `/api/agente/*` responde **503** (apagado); con una clave incorrecta, **401**. |
| `WHATSAPP_NUMERO` | Número del agente (solo dígitos). La API arma `whatsapp_url` = `https://wa.me/<número>?text=Hola, quiero continuar con mi cotización COT-XXXXX`. También muestra el botón flotante de la web (`GET /api/contacto`): sin código en el mensaje, un número que no tiene cotizaciones vinculadas recibe el texto fijo con el enlace al catálogo (o los productos que nombre), que no gasta IA; si tiene una, sigue con la última. |
| `VENDEDOR_n_NOMBRE`, `VENDEDOR_n_CORREO` | Se cargan al arrancar **solo si la tabla `vendedores` está vacía**. Después, gerencia los activa o desactiva en la aplicación, en *Gerencia › Vendedores*. |

## URL base
- **AWS (publicado):** `https://<dominio CloudFront>/api/agente/` (`terraform output dominio_cloudfront`; ver [despliegue.md](despliegue.md)). El comportamiento `/api/*` de CloudFront espera hasta 60 s la respuesta de la API (llamadas a Gemini).
- **Local:** `http://127.0.0.1:8000/api/agente/` (o un túnel público hacia ese puerto).

La clave `AGENTE_KEY` se guarda en AWS en el parámetro `/carsystem/prod/app/AGENTE_KEY` (SSM), no en un `.env`.

## Endpoints (todos con `X-Agente-Key`)

Fije el **código de la cotización en la URL desde la salida de `entrada`**, nunca desde la IA: así el agente no puede consultar otra cotización. Además, la API solo responde por cotizaciones vinculadas a un número de WhatsApp.

| Paso de Make | Método y ruta | Cuerpo | Respuesta |
|---|---|---|---|
| 2 · entrada | `POST /api/agente/entrada` | **formulario** `wa_id`, `mensaje_id`, `texto`, `nombre_perfil` (también acepta JSON) | `{modo: "conversacion", codigo, mensaje_cliente, contexto: {nombre, segmento, vehiculo, estado_conversacion, vendedor, en_horario, hoy}, contexto_json}`, o `{modo: "respuesta_fija", texto_fijo}`, o `{modo: "duplicado"}` |
| herramienta `ver_cotizacion` | `GET /api/agente/cotizacion/{codigo}` | — | ítems (cantidad, existencias, precio de lista, precio unitario, regla, subtotal), total, vigencia, vehículo, segmento, promociones, vendedor, notas |
| herramienta `buscar_alternativas` | `GET /api/agente/alternativas/{codigo}?categoria=&texto=` | — | hasta 5 `{sku, producto, categoria, existencias, precio}`, compatibles y con existencias |
| herramienta `modificar_carrito` | `POST /api/agente/carrito/{codigo}` | JSON `{"acciones":[{"tipo":"agregar\|quitar\|cambiar_cantidad","sku":"FI-601","cantidad":3}]}`. Cualquier otro campo (por ejemplo, un precio) → 422. | `{ok, cambios[], rechazos[], cotizacion}` |
| herramienta `preparar_compra` | `POST /api/agente/compra/{codigo}/preparar` | — | `{resumen: {items, total, vigencia_hasta, vehiculo}, pregunta: "¿Confirmas la compra?"}` |
| herramienta `confirmar_compra` | `POST /api/agente/compra/{codigo}/confirmar` | JSON `{"resumen_conversacion":"…","objeciones":"…"}` | `{ok: true, vendedor: {nombre}, llamar_antes_de, plazo}`, o `{ok: false, error}` si no se pasó por preparar, si la cotización venció (hay que preparar otra vez) o si no hay vendedores |
| 5 · salida | `POST /api/agente/salida` | **formulario** `mensaje_id` (el de entrada), `codigo`, `respuesta` y, del agente sin herramientas, `intencion`, `acciones` (texto con la lista JSON), `resumen_conversacion`, `objeciones` | `{texto_final, avisar_vendedor, vendedor: {nombre, correo}, correo: {asunto, html}}` |

Las violaciones de reglas de negocio (por ejemplo, la cotización ya confirmada o no vinculada) responden **409** con un mensaje que el agente puede repetir. También:
- `preparar_compra` y `confirmar_compra`, si la cotización ya no está abierta (por ejemplo, el personal la cerró después del resumen): «La cotización no está disponible para compra; un asesor la revisa.»
- `modificar_carrito`, `preparar_compra` y `confirmar_compra`, si el cliente ya confirmó su pedido en la web: «Ya recibimos tu pedido por la web; un asesor te contacta para confirmarlo.»
- `preparar_compra` y `confirmar_compra`, si algún producto no alcanza (BR-18): «Ya no tenemos unidades suficientes: de Filtro de aire quedan 2. ¿Quieres cambiar la cantidad?» La conversación vuelve a `abierta`: hay que preparar la compra otra vez.

Si se cumplen varias condiciones, `confirmar_compra` responde la primera de este orden: cerrada, con pedido web, vencida (`{ok: false}`: hay que preparar otra vez), sin unidades. `preparar_compra` sigue el mismo orden, pero una cotización vencida se recalcula en vez de rechazarse, y solo si hay unidades.

`contexto_json` es un **texto** con un JSON: `codigo`, `cliente` (nombre de pila), `segmento`, `vehiculo`, `estado_conversacion`, `vendedor`, `en_horario`, `hoy`, `items`, `total`, `vigencia_hasta`, `promociones`, `notas`, hasta 5 `alternativas` y `pedido_web` (`true` si el cliente ya confirmó su pedido en la web; sin datos de entrega). El agente puede citar cualquier monto que aparezca ahí. Si el mensaje nombra un producto del catálogo que no está en la cotización, `notas` lo trae con disponibilidad y precio de lista (misma búsqueda y límites de las [preguntas de producto](superpowers/specs/2026-12-03-preguntas-de-producto-design.md), filtrada por el vehículo de la cotización); no lo vuelve agregable al carrito.

**Riesgos que quedan:** el orden se mide cuando el mensaje llega a `entrada`, no cuando el cliente lo escribió: con el procesamiento secuencial de Make, un «sí» enviado segundos antes de ver el resumen puede quedar en cola y contar como respuesta a él. Además, la revisión de montos compara valores, no productos (la IA podría asociar un precio oficial al producto equivocado), y en una `consulta` el texto de la IA pasa tal cual si no trae montos (podría afirmar algo falso, por ejemplo una compra hecha). Las instrucciones lo prohíben. Los precios guardados, los resúmenes oficiales y las compras no dependen de ese texto.

### Intenciones del agente sin herramientas
| `intencion` | Qué hace `salida` | `texto_final` |
|---|---|---|
| `modificar` | Aplica `acciones` con las mismas reglas de `modificar_carrito` | Texto de la IA + «Así queda tu cotización» (si había vencido, antes va «Tu cotización venció; este es el total actualizado.»). Si algo se rechaza, o `acciones` viene vacía o es inválida, se descarta el texto de la IA y se explica. Con `[]` (la IA pregunta algo): texto de la IA + «Tu cotización sigue así» |
| `quiere_comprar` | Prepara la compra (`confirmando`) | Solo texto de la API: resumen oficial + «¿Confirmas la compra? Responde sí o no.» Si la cotización había vencido, empieza con «Tu cotización venció; este es el total actualizado.» |
| `confirma_compra` | Si está en `confirmando` y el cliente escribió **después** del resumen: asigna vendedor y `avisar_vendedor: true`. Si no, o si la cotización venció: igual que `quiere_comprar`, nunca compra | Solo texto de la API. Sin vendedores activos, lo explica |
| `modificar`, `quiere_comprar` o `confirma_compra` con un pedido web (`modificar`, también sin acciones o con acciones inválidas), o una compra que ya no alcanza o ya se cerró | No cambia ni compra nada, y no avisa al vendedor | Solo el texto del 409 de arriba |
| `consulta`, `no_confirma`, `pide_humano`, `fuera_de_tema`, vacía o cualquier otra | Anula una confirmación pendiente: el «sí» solo vale justo después del resumen | Texto de la IA |

El `mensaje_id` de `salida` debe ser el mismo de `entrada`: con él se comprueba que el «sí» llegó después del resumen y que ese resumen, el último mensaje del agente a ese número, es de la misma cotización. Si no, se muestra el resumen otra vez. `acciones` solo se lee con `modificar`. Los rechazos de negocio llegan al cliente en `texto_final`, no como 409; el 409 queda para una cotización que no existe o no está vinculada.

### Reglas que aplica la API
- **Vinculación:** el primer mensaje con `COT-XXXXX` vincula el número una sola vez. Otro número que use el mismo código recibe un texto fijo. Los mensajes sin código usan la última cotización vinculada a ese número.
- **Preguntas de producto sin cotización:** un número sin cotización vinculada que escribe sin código y nombra algo del catálogo recibe hasta 5 productos con disponibilidad y precio de lista, filtrados por el vehículo si lo nombra ([diseño](superpowers/specs/2026-12-03-preguntas-de-producto-design.md)). No usa IA ni guarda el mensaje; cada producto lleva el enlace a su ficha (`/repuesto/?sku=`). Si nada coincide, se responde por tema (saludo, qué vendemos, garantía, horario, asesor, estado de la cotización) y, sin tema, el texto fijo de siempre. Con la cotización en revisión o cerrada, el texto fijo va precedido del producto, la garantía o el horario que pregunte.
- **Textos fijos (no gastan IA):** cuando no hay código o el código no existe; cuando el código ya está vinculado a otro número; cuando la cotización sigue en revisión (bandeja) o ya está cerrada («ya fue atendida por …»); con mensajes de más de 1.000 caracteres; y desde el mensaje 40 del día del mismo número.
- **Duplicados:** el mismo `mensaje_id` de Meta → `modo: duplicado`. La misma salida repetida (incluso a la vez) devuelve el mismo texto, no repite el cambio del carrito y no vuelve a avisar al vendedor.
- **Precios:** salen del mismo motor de la web (descuento de segmento, ofertas y piso de margen). Cada cambio recalcula el total y renueva la vigencia. Cambiar el carrito anula una confirmación pendiente.
- **Revisión de montos:** si `respuesta` trae un monto o porcentaje que la API no entregó en esa conversación, `texto_final` se reemplaza por el resumen oficial (que no invita a comprar si ya hay un pedido web; o, si la cotización aún no tiene precios, por el aviso de que un asesor la revisa) y el mensaje queda con `requiere_revision = 1` (evidencia para la nota de IA). Si `modificar` cambió el carrito, solo valen los montos de la cotización ya cambiada; si hay otro, se descarta el texto de la IA y queda el bloque oficial. Sin `intencion` (agente con herramientas), vale cualquier monto que la API ya entregó en la conversación, aunque sea anterior a un cambio del carrito. Si la cotización aún no tiene precios, ningún monto es oficial.
- **Un solo canal:** una cotización con pedido web no se modifica ni se compra por WhatsApp, y una comprada por WhatsApp no se puede pedir en la web.
- **Existencias:** preparar y confirmar comprueban que las unidades alcancen, descontando las que apartan los pedidos web de otros clientes. Una compra por WhatsApp no aparta unidades.
- **Vendedor:** se asigna en orden de llegada (`ultima_asignacion`, `FOR UPDATE SKIP LOCKED`) entre los activos. `avisar_vendedor` sale `true` una sola vez.
- **Horario y plazo:** `en_horario`, `plazo`, `llamar_antes_de` y el correo al vendedor usan el horario de atención (lunes a viernes de 7:30 a. m. a 6:00 p. m., sábado hasta la 1:00 p. m., hora de Bogotá). Un festivo cuenta como domingo: en esos días el agente promete llamar desde las 7:30 a. m. del siguiente día de atención, no en 15 minutos. Si faltan 7 días o más, `plazo` agrega la fecha («el lunes 21 de diciembre desde las 7:30 a. m.»). Make no cambia.
- **Datos personales:** el contexto para la IA lleva solo el nombre de pila. El número y el correo del cliente van solo en el correo al vendedor, que arma la API.

## Gerencia
Estas acciones se hacen en la aplicación con una sesión de gerencia; no usan `X-Agente-Key`. El detalle de las rutas está en [api-contract.md](design/api-contract.md).

- **Activar o desactivar un vendedor:** *Gerencia › Vendedores* (`GET /api/vendedores` y `PATCH /api/vendedores/{id}` con `{activo}`). Un vendedor inactivo deja de recibir compras nuevas; las que ya tiene no cambian. Si no queda ninguno activo, el agente no puede confirmar compras.
- **Mantener los festivos:** *Gerencia › Proveedores y festivos* (`/api/festivos`). Solo se agregan, cambian o eliminan fechas desde mañana: registre cada festivo antes de ese día. Los que falten cuentan como días normales, y el agente prometerá llamadas en ellos.
- **Cambiar el vendedor de una compra:** *Bandeja*, botón «Cambiar vendedor» (`PATCH /api/solicitudes/{id}/vendedor` con `{vendedor_id}`). Exige que el cliente haya confirmado la compra por WhatsApp (un pedido web no lleva vendedor), que la solicitud siga abierta y que el vendedor nuevo esté activo; si no, responde 409. Queda en la auditoría. La aplicación no le avisa al vendedor nuevo: hay que decírselo.
- **Leer la conversación:** *Bandeja*, botón «Ver conversación» (`GET /api/solicitudes/{id}/conversacion`), mientras la solicitud está abierta. Muestra los 200 mensajes más recientes, el resumen y las objeciones que guardó la IA, sin el número de WhatsApp. Los mensajes con `requiere_revision = 1` llevan la marca «Corregido por el sistema».
- En la bandeja, cada solicitud trae `codigo`, `estado_conversacion`, `vendedor`, `vendedor_id` y `tiene_conversacion`. La página muestra el código, el vendedor y, con `compra_confirmada`, la insignia «Compra confirmada por WhatsApp»; en «Por cerrar», esas compras van después de los pedidos web confirmados y antes de los demás.

## Instrucciones del agente
- Sin herramientas (el de la guía): [docs/prompts/agente_v2.md](prompts/agente_v2.md).
- Con herramientas: [docs/prompts/agente_v1.md](prompts/agente_v1.md), con ajustes a los nombres de campo de esta API (`plazo`).
