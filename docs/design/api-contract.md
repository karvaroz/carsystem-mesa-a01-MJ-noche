# Contrato de la API — DESIGN-MVP-01

**Estado:** PROPUESTO · **Fuente única del contrato:** los modelos Pydantic de FastAPI; el esquema OpenAPI (`/openapi.json`) se genera a partir de ellos y es la referencia para la interfaz y Power BI (API-ENG-005). **Prefijo:** `/api` (sin versión en el MVP; `/api/v1` si llega a producción [S]).

## Reglas comunes

| Tema | Regla |
|---|---|
| Formato | JSON UTF-8. Fechas ISO 8601 en UTC. Dinero en pesos enteros |
| Autenticación | Sesión con cookie `HttpOnly`, `Secure` (en HTTPS), `SameSite=Lax`. El token se guarda como hash en `sesiones`. Expira por inactividad [DD-07] |
| CSRF | Las peticiones que cambian datos con sesión llevan el encabezado `X-CSRF-Token` (token doble enviado) |
| Autorización | Se verifica **en la API**, por endpoint (columna Rol). La interfaz solo oculta botones |
| Validación | Pydantic estricto: tipos, longitudes máximas, listas cerradas, correo válido. Campos desconocidos → 422 |
| Errores | `{"error": {"codigo": "VALIDACION", "mensaje": "texto para el usuario", "campos": {...}}}`. Sin trazas ni SQL en la respuesta |
| Códigos | 200, 201, 400, 401 (sin sesión), 403 (rol), 404, 409 (estado o existencias en conflicto), 413 (cuerpo demasiado grande), 422 (validación), 429 (límite), 503 (dependencia caída) |
| Tamaño del cuerpo | Máximo 65.536 bytes (64 KiB) en todas las rutas, contados al recibirlos, con o sin `Content-Length`. Si una ruta lee más, responde 413 `{"error": {"codigo": "CUERPO_DEMASIADO_GRANDE", "mensaje": "La solicitud es demasiado grande."}}`. `POST /api/agente/entrada` y `/salida` conservan su tope de 20.000 bytes, con el mismo código. Los cuerpos válidos más largos caben en UTF-8: un producto con 50 vehículos y todos los textos en su máximo ocupa unos 30 KB con tildes y unos 55 KB con caracteres de 4 bytes; `/api/agente/compra/{codigo}/confirmar` (2 × 4.000 caracteres), unos 32 KB. Envíe los caracteres en UTF-8, no como `\uXXXX`. Las fotos van directo a S3 |
| Límites | `POST /solicitudes` y `POST /auth/login` limitados por IP (valor [DD-09]); 5 intentos fallidos bloquean el usuario un tiempo [DD-07] |
| Idempotencia | `POST /solicitudes` acepta `Idempotency-Key`; la misma clave devuelve la misma solicitud |
| Paginación | `?limite=50&desde=<id>` en listas (bandeja, auditoría) |
| Seguridad de respuesta | Encabezados `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy` y `Cross-Origin-Opener-Policy`; HSTS cuando hay HTTPS. Todo `/api/` responde `Cache-Control: no-store`, salvo que la ruta fije su propio valor (hoy ninguna). Con HTTPS no hay `/api/docs` ni `/openapi.json` (SR-30) |

## Endpoints

| Método y ruta | Rol | Tablas | Entrada → Salida | Requisitos |
|---|---|---|---|---|
| `GET /api/catalogo?marca&linea&anio&q` | público | productos, compatibilidades, disponible_actual | Filtros → lista `{sku, producto, categoria, precio_cop, disponible: bool, requiere_asesor}` (sin cantidades exactas) | R1-05, R5-03 |
| `GET /api/catalogo/{sku}` | público | productos, compatibilidades, disponible_actual | → ficha con compatibilidades, `especificacion` (puede ser null), `referencia_fabricante` y `garantia_meses`. En cada compatibilidad, `marca` y `linea` llegan como `''` cuando no aplican y `requiere_asesor` como 0/1. Sin proveedor, costo ni cantidades. 404 si el SKU no existe | R1-05 |
| `POST /api/solicitudes` | público | clientes, solicitudes, solicitud_items, campanas | `{nombre, correo, tipo_cliente, canal, items:[{sku,cantidad}], vehiculo{marca,linea,anio}, mensaje, acepta_ley_1581: true, autoriza_seguimiento, campana?}` (`campana`: `CMP-01` o `WA-CMP01`; un código desconocido se ignora) → 201 `{id, estado, precio?, vigencia_hasta?, pedido_url?}`. `pedido_url`: solo con precio; enlace firmado para confirmar el pedido | R1-06, R1-07, NEG-01, SEC-05 |
| `POST /api/solicitudes/equipo` | asesor, gerencia | clientes, solicitudes, solicitud_items | Como `POST /api/solicitudes`, con `cliente_id` de un cliente conocido **o** `nombre` y `tipo_cliente`; `canal` obligatorio y `correo` opcional. El precio usa el tipo registrado del cliente. Sin correo no hay envío ni seguimiento. La respuesta es la misma, con `pedido_url` si hay precio | R1-06, KPI-04 |
| `GET /api/pedido` | quien tenga el enlace (`X-Cotizacion-Token`) | solicitudes, solicitud_items, pedidos, conversaciones_whatsapp, cierres, movimientos_stock | → `{codigo, estado, items:[{sku, producto, cantidad, precio_unitario}], total, vigencia_hasta, puede_pedir, motivo?, pedido?: {estado, entrega, creado_en, reservado_hasta}}`. Solo lee. Sin nombre, correo, teléfono ni dirección. 404 con un token inválido | RP-01, RP-05 |
| `POST /api/pedido` | quien tenga el enlace (`X-Cotizacion-Token`) | pedidos, recordatorios, auditoria | `{entrega: recoger\|domicilio, telefono, municipio?, direccion?, notas?, total_esperado, acepta_datos: true}` → 201, o 200 si el pedido ya existía (no cambia): lo mismo que el `GET`, más `plazo` (cuándo lo llaman) solo mientras `pedido.estado` sea `recibido`. 404 · 409 · 422 · 429 | RP-01…RP-04, RP-07, RP-08 |
| `POST /api/seguimiento/baja` | público (token firmado del correo) | solicitudes | `{token}` → 200 | SEC-11 |
| `POST /api/auth/login` | público | usuarios, sesiones | `{usuario, contrasena}` → 200 + cookie | SEC-01 |
| `POST /api/auth/logout` | asesor, gerencia | sesiones | → 204 | SEC-01 |
| `GET /api/bandeja?estado` | asesor, gerencia | solicitudes, solicitud_items, clientes | → lista con urgencia, borrador, antigüedad, `condicion_pago`, `dias_credito` y `pedido` (ver «Pedido web: personal»). Como máximo 100 filas por lista. `pendientes` empieza por los pedidos web sin confirmar con la reserva activa (los vencidos van en el orden normal). `abiertas` va en este orden: 1) pedidos web confirmados, 2) compras confirmadas por WhatsApp, 3) pedidos web sin confirmar con la reserva activa y 4) el resto, incluidos los pedidos web vencidos; dentro de cada grupo, urgencia y antigüedad | R1-08, RP-01 |
| `PATCH /api/solicitudes/{id}/borrador` | asesor, gerencia | solicitudes, auditoria | `{borrador}` → 200 | R1-08 |
| `POST /api/solicitudes/{id}/confirmar` | asesor, gerencia | solicitudes, reglas_precio, auditoria | → 200 `{precio, vigencia_hasta}`; precio calculado por la API; llama a Make | R1-08, BR-01 |
| `POST /api/solicitudes/{id}/pedido/confirmar` | asesor, gerencia | pedidos, movimientos_stock, auditoria | Sin cuerpo → 200 `{confirmado_en}`; repetirlo devuelve la misma fecha. 404 sin pedido web; 409 si la solicitud está cerrada, el total de la cotización ya no es el que aceptó el cliente o no alcanzan las unidades (BR-14) | RP-06 |
| `POST /api/solicitudes/{id}/cierre` | asesor, gerencia | cierres, movimientos_stock, solicitud_items, pedidos, auditoria | `{resultado, motivo?, items_adicionales?, usar_apartadas_sin_confirmar?: {sku: unidades}}` → 201; 409 si no alcanzan las existencias, sin contar las unidades que otros pedidos web tienen apartadas (el mensaje dice cuántas; BR-15 y BR-19). 422 si una referencia de `items_adicionales` no existe (el mensaje la nombra): se comprueba antes que los 409 por unidades o por un total cambiado, y no se escribe nada. Como `ganada`, también 409 si hay un pedido web y el total de la cotización ya no es el que aceptó el cliente, sin contar `items_adicionales`; como `perdida` siempre se puede | R1-09, NEG-14, KPI-06 |
| `GET /api/existencias` | asesor, gerencia | existencias, disponible_actual | → saldo, `reservado` (unidades apartadas por pedidos web activos), mínimo y bandera de reorden (sobre el saldo) | NEG-14 |
| `PUT /api/productos/{sku}/precio` | **gerencia** | productos, auditoria | `{precio_cop}` → 200 | SEC-02 |
| `GET/POST/PUT /api/reglas-precio` | **gerencia** | reglas_precio, auditoria | CRUD de reglas | NEG-11, NEG-12, SEC-02 |
| `GET /api/rfm` | **gerencia** | hist_ventas, clientes | → segmentos RFM por cliente | NEG-11, SEC-13 |
| `GET/POST/PATCH /api/usuarios` | **gerencia** | usuarios, auditoria | Alta, baja y cambio de rol (sin exponer el hash) | SEC-01, SEC-02 |
| `GET /api/auditoria` | **gerencia** | auditoria | → lista paginada | SEC-06 |
| `GET /api/kpi` | powerbi (lectura, [DD-11]) | solicitudes, cierres, recordatorios, campanas, hist_* | → `{indicadores:[{id, nombre, linea_base, meta, valor_actual}], por_canal, por_segmento, por_campana:[{embudo:{contactos, cotizaciones, ventas}, talleres, conversion_pct, costo_por_venta_cop, roas, ventas_recuperadas}]}` **sin datos personales** | R2-11, KPI-01…09 |
| `GET /api/kpi/solicitudes` | powerbi | solicitudes, cierres | → filas sin nombre ni correo: `{id, canal, segmento, campana, first_message_at, price_sent_at, estado}` | R1-10, H4 |
| `GET /api/clientes?q` | asesor, gerencia | clientes | → hasta 100 `{id, nombre, segmento, ciudad, condicion_pago, dias_credito, tiene_correo}`; nunca el correo (SR-18) | SEC-05 |
| `POST /api/clientes` | **gerencia** | clientes, auditoria | `{nombre, segmento, ciudad, dias_credito, correo?, acepta_ley_1581}` → 201 `{id}`; el código lo asigna la API. Correo de otro cliente: 409; sin autorización de datos: 422. La auditoría no guarda nombre ni correo. Aprobado por el dueño el 2026-12-02 | NEG-11 |
| `PUT /api/clientes/{id}` | gerencia | clientes, auditoria | `{nombre, segmento, ciudad, dias_credito, correo?}` (0 = contado). Sin `correo` se conserva el registrado; `null` lo quita y detiene los correos automáticos; al volver a tener uno, los recordatorios se cuentan desde ese momento; el de otro cliente: 409. La auditoría guarda «agregado», «corregido» o «quitado», no la dirección. Cambio del correo aprobado por el dueño el 2026-12-03 | NEG-11 |
| `GET, POST /api/campanas` · `PUT /api/campanas/{id}` | gerencia | campanas | `{nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo, inversion_cop}`; el código lo asigna la API. Las del expediente no se editan (409) | NEG-01, NEG-02 |
| `GET, POST /api/conocimiento` · `PUT /api/conocimiento/{id}` | gerencia | conocimiento | `{pregunta, respuesta, activo}`; sin precios (422) y con 40 activas como máximo (409) | NEG-05 |
| `GET /api/kpi/publico` | gerencia | Igual que `/api/kpi` | → `{generado_en, indicadores (KPI-01…06), segmentos, campanas, versiones (KPI-09: version, enviadas, conversion)}` (KPI-05, 06 y 09 desde el 2026-12-03, aprobado por la dueña): solo agregados, con inversión y ventas por campaña, **sin datos personales**. Se recalcula como máximo una vez por minuto. Sin sesión 401, asesor 403: solo gerencia desde el 2026-12-03, por decisión del dueño (del 2026-12-02 al 2026-12-03 fue público) | R2-11 |
| `GET /api/contacto` | público | — | → `{whatsapp_numero}`: solo dígitos, o `null` si `WHATSAPP_NUMERO` no está configurado. Para el botón flotante. Aprobado por el dueño (2026-12-02) | — |
| `GET /api/salud` | público | — | → `{ok: true}` (sin versión ni detalles) | R2-16 |

### Pedido web

- **Enlace:** `{APP_URL}/pedido/#<token>`, con el token `pedido:<solicitud_id>.<firma>`. Lo que va después de `#` no llega al servidor; la página lo envía en el encabezado `X-Cotizacion-Token`. Un token ausente, dañado o de otro tipo da siempre el mismo 404.
- **`motivo`** (solo si `puede_pedir` es `false`), en este orden: `ya_pedida`, `cerrada`, `sin_precio`, `whatsapp`, `vencida`, `sin_unidades`.
- **`pedido.estado`:** `recibido`, `confirmado`, `entregado` o `cancelado`. Entregado, `items` y `total` son los de la venta. Con pedido, `items[].producto` es el nombre guardado al hacerlo; sin pedido, o si se agregó al cerrar, el de hoy (BR-21).
- **409:** cotización cerrada, sin precio, vencida o ya comprada por WhatsApp; `total_esperado` distinto del total actual; o sin unidades (el mensaje trae todas las referencias que faltan). El cuerpo del error no trae `motivo`: se consulta con el `GET`.
- **Validación:** `telefono` se acepta con espacios, guiones, paréntesis o `+57` y se guardan 10 dígitos (3… o 60…). Con `domicilio` son obligatorios `municipio` (BR-17) y `direccion` (máximo 160); con `recoger` se ignoran y no se guardan. `notas`: máximo 300. `direccion` va en una sola línea: un salto de línea o un carácter de control o invisible (Unicode Cc, Cf, Zl, Zp) da 422. `notas` admite saltos de línea; los demás caracteres de control y los que cambian la dirección del texto dan 422. `acepta_datos` debe ser el booleano `true`: `"yes"` o `1` dan 422. Los errores llegan en `campos` con el nombre del campo.
- **Avisos:** salen después de guardar el pedido, aunque falle la respuesta, con un intento independiente para cada uno. Si fallan, la respuesta sigue siendo 201 y el error queda en el registro sin datos del cliente.
- **Límites (429):** `LIMITE_SOLICITUDES_10MIN` peticiones por IP cada 10 minutos, con cuenta propia; y 3 pedidos creados por conexión en 24 horas (BR-20): «Ya se hicieron 3 pedidos desde esta conexión en las últimas 24 horas. Escríbanos o acérquese al mostrador y le ayudamos.» Repetir un pedido que ya existe responde 200 aunque el segundo límite esté lleno.

### Pedido web: personal

- **`pedido` en la bandeja:** `{entrega, telefono, telefono_verificado, municipio, direccion, notas, creado_en, reservado_hasta, reserva_vencida, confirmado_en}`. Es `null` sin pedido web y en toda solicitud cerrada (SR-18). `telefono_verificado` es siempre `false`: lo escribió quien tenía el enlace (SR-34). `reserva_vencida` es `false` si el pedido está confirmado.
- **Nombres en la bandeja (BR-21):** `items[].producto` es el nombre guardado con el pedido web, también en las cerradas; sin pedido, o si se agregó al cerrar, el de hoy. `items[].producto_hoy` trae el de hoy solo si es otro; si no, `null`.
- **Productos de la bandeja:** `existencias` es el saldo físico. `reservado_otros` son las unidades que apartan los pedidos activos de otras solicitudes, y `reservado_otros_confirmado`, la parte de los confirmados.
- **Vender lo apartado sin confirmar (BR-19):** si la venta no alcanza **solo** por pedidos sin confirmar, el 409 trae en `campos` el aviso (`usar_apartadas_sin_confirmar`) y, por cada producto, las unidades que usaría (`usar_apartadas_sin_confirmar.<sku>`, un entero como texto). La página no interpreta el aviso. Las unidades de un pedido propio **confirmado** se entregan sin aviso; lo que se agregue al cerrarlo, no. Para completarlo se repite el cierre con esas unidades. Con los bloqueos tomados se cuenta otra vez: con las aceptadas o menos, 201; si de algún producto harían falta más, o no estaba, 409 con el aviso nuevo completo y sin cambios. Vale para todos los productos del cierre, también `items_adicionales`: si a uno no le alcanza el saldo menos lo confirmado por otros, el 409 no trae `campos` y no se vende nada.

```json
{"error": {"codigo": "CONFLICTO", "mensaje": "No hay existencias suficientes de FR-101 (quedan 12, 6 reservadas para otros pedidos).",
           "campos": {"usar_apartadas_sin_confirmar": "Esta venta usaría 2 de las 6 unidades de FR-101 apartadas por pedidos sin confirmar.",
                      "usar_apartadas_sin_confirmar.FR-101": "2"}}}
```

```json
{"resultado": "ganada", "usar_apartadas_sin_confirmar": {"FR-101": 2}}
```

- **`usar_apartadas_sin_confirmar`, 422:** si no es un objeto (también `true`, `false` o `null`), si una clave no tiene forma de SKU, si las unidades no son un entero JSON de 1 a 10.000 (`2.0` y `"2"` tampoco) o con más de 50 productos.
- **`usar_apartadas_sin_confirmar`, sin efecto:** no mandarlo o mandar `{}` no acepta nada. Un SKU que la venta no usa, o que no existe, no autoriza nada. De una clave repetida vale la última.

- **Auditoría:** `confirmar_pedido` guarda solo quién y cuándo. Si se usó lo apartado, `cierre_ganada` agrega `apartadas_sin_confirmar: {sku: unidades usadas}` y `pedidos_afectados: [solicitud_id]`: los pedidos sin confirmar que apartaban esos productos.

## Integraciones salientes (solo desde la API)

| Destino | Cuándo | Contenido | Fallo |
|---|---|---|---|
| **Make** · un solo webhook con router por `tipo` ([ADR-003](adr/ADR-003-integraciones-salientes.md)) | `tipo = respuesta` (precio enviado), `aviso_asesor` (nueva en bandeja), `recordatorio` (seguimiento), `pedido` (pedido web creado), `alerta_roas` | `{tipo, solicitud_id, correo?, nombre?, precio?, vigencia?, version_ab?, campana?, roas?}`. El correo y el nombre del cliente solo van en `respuesta`, `recordatorio` y `pedido`, que son los que Make envía al cliente | Timeout de 5 s [S]; `envio_pendiente = true`; reintento con el mismo `solicitud_id` + `tipo` (Make debe ignorar duplicados). `pedido` y `aviso_asesor` no se reintentan |
| **Gemini** · API REST con clave del servidor | Solicitud que entra a la bandeja | Mensaje del cliente, vehículo, referencias candidatas y conocimiento activo. **Sin** nombre, correo ni teléfono. Salida JSON validada: `{urgencia: alta/media/baja, borrador, datos_faltantes[]}`. Un borrador que contenga cifras de precio se descarta | Timeout de 10 s [S]; la solicitud entra a la bandeja sin borrador |

Los secretos (`GEMINI_API_KEY`, `MAKE_WEBHOOK_URL`, `SECRET_KEY` de sesión) se leen de variables de entorno o de `.env` (no versionado) (SEC-04).

## Cambios durante la implementación (2026-12-01)

| Método y ruta | Rol | Motivo |
|---|---|---|
| `GET /api/catalogo/vehiculos` | público | Selectores de marca, línea y año del buscador (rediseño UX) |
| `GET /api/productos` | gerencia | Tabla de precios con costo promedio para la pantalla de precios |
| `GET /api/auth/yo` | asesor, gerencia | La interfaz sabe qué enlaces mostrar (el rol se sigue verificando en cada endpoint) |
| `GET /api/catalogo`, `GET /api/catalogo/{sku}`, `GET /api/bandeja` | sin cambio | Agregan `fotos: [{id, url}]`; la URL vence a los 15 min. En `estado=cerradas` va siempre vacío: gerencia las consulta con `GET /api/imagenes` ([ADR-008](../architecture/decisions/ADR-008-fotos-s3.md)) |
| `GET /api/imagenes?entidad&entidad_id` | asesor, gerencia | Fotos activas de un producto o solicitud: `[{id, url}]` |
| `POST /api/imagenes/subida` | gerencia (`productos`); asesor, gerencia (`solicitudes`) | `{entidad, entidad_id, tipo_contenido, bytes}` → 201 `{id, url}`; `url` es un `PUT` a S3 de 5 min con ese tipo y tamaño. 409 si ya hay 5 fotos o la solicitud está cerrada; 503 sin bucket |
| `POST /api/imagenes/{id}/confirmar` | igual que la subida | Comprueba el archivo y lo publica → `{id, url}`. 409 si no se subió; 422 si no es la foto declarada |
| `DELETE /api/imagenes/{id}` | **gerencia** | Borra el archivo y la fila → `{ok: true}` |

Las páginas ya no son plantillas Jinja2: son la exportación estática de Next.js servida por FastAPI ([ADR-004](../architecture/decisions/ADR-004-interfaz-nextjs-exportada.md)).

## Cambios: correos del personal y contraseñas (2026-12-01)

| Método y ruta | Rol | Qué hace |
|---|---|---|
| `POST /api/auth/olvide` | público | `{usuario_o_correo}` → siempre la misma respuesta; si la cuenta tiene correo, Make envía `restablecer_contrasena` |
| `POST /api/auth/restablecer` | público (con token del correo) | `{token, contrasena}` → fija la contraseña, cierra sesiones, envía `contrasena_cambiada` |
| `POST /api/usuarios` | gerencia | Ahora acepta `correo`; sin `contrasena` envía `invitacion` (24 h); con contraseña y correo envía `bienvenida` |
| `PATCH /api/usuarios/{id}` | gerencia | Acepta `correo`; cambiar la contraseña cierra las sesiones del usuario |
| `POST /api/usuarios/{id}/restablecer` | gerencia | `{modo: "enlace"}` envía un enlace al correo; `{modo: "temporal", contrasena}` fija una temporal |

Los enlaces de los correos usan `APP_URL`. Payloads de cada `tipo`: [docs/make-correos.md](../make-correos.md).

## Agente de WhatsApp (2026-12-01)

`POST /api/solicitudes` devuelve además `codigo` (COT-XXXXX) y, con precio, `whatsapp_url`. Los endpoints `/api/agente/*`, `/api/vendedores` y la reasignación de vendedor están en [docs/make-agente.md](../make-agente.md); los cambios del 2026-12-03 están en «Vendedores y conversaciones de WhatsApp», más abajo.

**2026-12-02 (agente sin herramientas):** `POST /api/agente/entrada` agrega `contexto_json` y `POST /api/agente/salida` acepta `intencion`, `acciones`, `resumen_conversacion` y `objeciones` (opcionales). Sin ellos responde como antes. Sin cambios de esquema.

**2026-12-02 (pedido web):** `carrito`, `preparar` y `confirmar` responden 409 si la cotización tiene un pedido web, y `preparar` y `confirmar` también si no alcanzan las unidades (BR-18). En `salida` con `intencion`, el mismo texto llega en `texto_final`.

## Hallazgos del recorrido de gerencia (2026-12-02)

Sin cambios de esquema propios (las fotos, ADR-008, exigen v6). Rutas nuevas:

| Método y ruta | Rol | Qué hace |
|---|---|---|
| `GET /api/resultados` | gerencia | Indicadores de `kpi.calcular`, ventas por mes, motivos de pérdida, trabajo de hoy, `correo_configurado` y `roas_umbral` |
| `GET /api/clientes/{id}/compras` | gerencia | Compras de un cliente de la cartera RFM |
| `GET /api/margen-minimo` | gerencia | `{porcentaje, del_precio_pct}`: margen sobre el costo (36,99) y como parte del precio (27,0); solo lectura (viene de la regla `margen_minimo` y, sin regla, de `MARGEN_MINIMO_PCT`) |
| `GET /api/existencias/{sku}/movimientos` | asesor, gerencia | Últimos 50 movimientos |
| `POST /api/existencias/{sku}/movimientos` | **gerencia** | `{tipo: entrada\|conteo, cantidad, nota}`; la nota es obligatoria y queda en la auditoría |
| `GET /api/solicitudes/{id}/precio` | asesor, gerencia | El precio que saldría al confirmar; no guarda nada |
| `POST /api/solicitudes/{id}/correo-manual` | asesor, gerencia | El asesor ya le escribió al cliente: la cotización deja de estar pendiente y el sistema no la reenvía |
| `POST /api/auth/contrasena` | asesor, gerencia | `{actual, nueva}`; 5 intentos por 10 min, cierra las demás sesiones y anula los enlaces sin usar |

Rutas que cambian:

| Ruta | Cambio |
|---|---|
| `POST /api/solicitudes` | Agrega `correo_enviado`; el mensaje solo dice que el correo salió si salió |
| `GET /api/bandeja` | Agrega `estado=cerradas` con `q` y `resultado`; las filas incluyen `borrador_editado` y, solo en las abiertas, el `correo` del cliente |
| `POST /api/solicitudes/{id}/confirmar` | Acepta `total_esperado`: 409 si el precio cambió desde que el asesor lo vio. Devuelve `correo_enviado` |
| `POST/PUT /api/reglas-precio` | 422 si el SKU no existe, falta el segmento o una oferta activa no tiene `vigente_hasta` (v8 agrega el tipo `volumen`: ver el final de este documento) |
| `GET /api/rfm` | La recencia se cuenta hasta hoy (Bogotá). `correo` solo si el cliente autorizó seguimiento y no se dio de baja (Ley 1581) |
| `GET /api/auditoria` | Filtros `accion`, `usuario`, `dia_desde`, `dia_hasta`. Por defecto, una fila por acción; `detalle=true` devuelve todas las filas. Los cambios hechos fuera de la aplicación se muestran, también el de una contraseña. Excepción: uno disfrazado de intento fallido de acceso (sube solo el contador) se ve únicamente con `detalle=true` |
| Contraseñas nuevas | Máximo 72 bytes (límite de bcrypt): más largas dan 422 en vez de 500 |
| `correo` en `POST /api/solicitudes` | Ya no acepta separadores de URL ni de destinatarios (`? & % , ;`…) |
| Reenvío automático y recordatorios | Una cotización vencida no se envía sola |

## Descuento por volumen y página Marketing (2026-12-02)

Esquema v8 ([ADR-010](../architecture/decisions/ADR-010-volumen-y-margen.md), [DESIGN-MKT-01](DESIGN-MKT-01.md) §6 y §7). La aplicación exigía la versión 8 (hoy exige la 14, por las migraciones v9 a v13 de abajo y la del pedido web).

| Método y ruta | Rol | Cambio |
|---|---|---|
| `GET /api/marketing?corte=AAAA-MM-DD` | **gerencia** | Nuevo, solo lectura. `corte` es opcional (hoy, en Bogotá); solo acepta `AAAA-MM-DD`: una fecha futura, que no existe o con otro formato da 422. Sin sesión 401; asesor 403 |
| `GET /api/reglas-precio` | gerencia | Cada regla trae `subtotal_minimo_cop` (nulo salvo en `volumen`). Sigue sin listar la regla `margen_minimo` |
| `POST` y `PUT /api/reglas-precio` | gerencia | Aceptan `tipo: "volumen"` con `subtotal_minimo_cop` (entero de 1 a 2.000.000.000). 422 si el tipo `volumen` no lo trae o trae segmento o SKU, y 422 si otro tipo lo trae. 409 si ya hay un tramo **activo** con ese valor, aunque su fecha final haya pasado: desactívelo primero |
| `GET /api/margen-minimo` | gerencia | Agrega `del_precio_pct` |
| `GET /api/resultados` | gerencia | Agrega `roas_umbral`; el color del ROAS usa el mismo umbral que *Marketing* |

Respuesta de `GET /api/marketing`:

| Campo | Contenido |
|---|---|
| `corte` | Fecha usada, `AAAA-MM-DD` |
| `margen` | `{sobre_costo_pct, del_precio_pct}`, por ejemplo 36,99 y 27,0 |
| `roas_umbral` | `ROAS_UMBRAL` si está configurado; si no, 1 ÷ margen del precio, calculado con el margen sin redondear y mostrado con dos decimales (3,70). Nulo si el margen mínimo es 0 |
| `campanas` | Los campos de `campanas.metricas` y, por campaña, `costo_maximo_venta_cop` (valor promedio por venta × `del_precio_pct`; nulo sin ventas) y `estado`: `verde` sobre el umbral, `amarillo` igual (a dos decimales), `rojo` debajo, `na` sin ROAS o sin umbral |
| `segmentos` | Un objeto por grupo, en este orden: Alto valor, Recurrentes, Compra única, Sin compras recientes, Sin compras. Cada uno con `clientes`, `compras`, `valor_cop`, `valor_pct`, `cotizaciones`, `ganadas` y `conversion_pct` |
| `clientes` | `cliente_id`, `nombre`, `segmento`, `compras`, `valor_cop`, `dias` (nulo sin compras) y `grupo`. Sin correo ni teléfono |
| `referencias` | Por SKU: `producto`, `margen_lista_pct`, `descuento_maximo_pct` (hasta el piso), `existencias`, `punto_reorden` (unidades de julio a septiembre × días de reposición ÷ 92, redondeado hacia arriba, más el stock mínimo) y `reponer` (saldo menor o igual) |

`/api/kpi/publico`, `/api/catalogo` y `/api/existencias` no cambian sus campos: el costo, el margen y el umbral de ROAS solo salen a gerencia.

**Cálculo del precio.** `cotizar()` calcula el tramo una vez por cotización con las referencias elegibles; lo usan la respuesta automática de la web, el pedido del personal, la confirmación de la bandeja y el agente de WhatsApp. Cada alternativa del agente se cotiza por separado.

**Agente de WhatsApp.** `preparar_compra` conserva precios, total y vigencia si la cotización está vigente. `confirmar_compra` rechaza una cotización vencida con `{"ok": false, "error": …}`; el agente vuelve a mostrar el resumen con el total nuevo y pide otra confirmación. La lista de porcentajes oficiales se reemplaza en cada consulta. Las líneas se rotulan «Descuento N %», «Descuento ajustado» (el piso limitó el precio) o «Precio cotizado» (el cálculo de hoy no explica el precio guardado); el cliente nunca recibe «Precio mínimo».

## Productos (2026-12-03)

Esquema v9 ([ADR-011](../architecture/decisions/ADR-011-alta-de-productos.md), [DESIGN-PROD-01](DESIGN-PROD-01.md) §6, con los cambios de su §14). La aplicación exigía la versión 9 (hoy exige la 14). Las rutas de `/api/productos` y `/api/proveedores` son solo para **gerencia**: sin sesión 401, asesor 403. `/api/imagenes` conserva sus permisos: su `GET` y las fotos de solicitudes también las puede usar un asesor. Los modelos Pydantic de `app/api/productos.py` son la fuente del contrato.

| Método y ruta | Cambio |
|---|---|
| `GET /api/productos` | Agrega `categoria`, `marca` y `fotos` (número de fotos activas del producto). Conserva `sku`, `producto`, `precio_cop` y `costo_promedio_cop` |
| `GET /api/productos/{sku}` | Nuevo. Los datos del formulario: `sku`, `nombre`, `categoria`, `marca`, `referencia_fabricante`, `especificacion`, `garantia_meses`, `proveedor` (nombre), `costo_promedio_cop`, `precio_cop`, `ubicacion`, `stock_minimo`, `tiempo_reposicion_dias` y `vehiculos` (`marca`, `linea`, `anio_desde`, `anio_hasta`, `motor`, `nota`). 404 «Referencia no encontrada.» |
| `POST /api/productos` | Nuevo → 201 `{sku}`. Mismo cuerpo más `sku` y `precio_cop`. Una sola transacción: proveedor (si es nuevo), producto, existencias en 0 y vehículos |
| `PUT /api/productos/{sku}` | Nuevo → 200 `{sku}`. El cuerpo del `POST` sin `sku` ni `precio_cop` (enviarlos da 422: el precio se cambia con `PUT /api/productos/{sku}/precio`). Guarda solo lo que cambió, bloquea la fila del producto mientras guarda y deja una entrada `cambiar_producto`; sin cambios no escribe nada. 404 si el SKU no existe |
| `GET /api/proveedores` | Nuevo → lista de nombres, en orden alfabético |
| `PUT /api/productos/{sku}/precio`, `/api/imagenes` | Sin cambios |

**Validación (422).** Campos desconocidos prohibidos. `sku`: `AA-000` (dos letras mayúsculas, guion, tres dígitos). `nombre` 3 a 80, `categoria` en Frenos, Motor, Suspensión, Eléctrico, Refrigeración o Filtros, `marca` y `referencia_fabricante` 2 a 40, `especificacion` hasta 200 (opcional), `garantia_meses` 0 a 120, `proveedor` 2 a 80, `costo_promedio_cop` y `precio_cop` 1 a 50.000.000 (pesos enteros, IVA incluido), `ubicacion` 2 a 40, `stock_minimo` 0 a 10.000, `tiempo_reposicion_dias` 1 a 365. `vehiculos`: de 1 a 50 filas, sin repetidas (marca, línea, años y motor, sin distinguir mayúsculas); marca, línea y motor hasta 40 y nota hasta 120; años de 1950 a 2030, los dos o ninguno, con el inicial menor o igual al final; una línea exige marca y no puede llevar `%`, `_` ni `\`. El `nombre` no admite cifras de dinero ni porcentajes («No escriba precios, porcentajes ni cifras grandes en el nombre.»). Ningún texto admite saltos de línea ni caracteres de control o invisibles. «Agregue al menos una línea de X.» si una marca no tiene ninguna línea en la base ni en la solicitud.

**Reglas del guardado.**
- **Margen:** después de guardar las existencias y en la misma transacción, la API compara el precio con `precio_minimo(sku)`; si es menor, 409 «El precio queda por debajo del mínimo permitido: $X.» y no queda nada (ni el proveedor nuevo). Al editar se hace igual solo si cambia el costo.
- **Duplicados:** 409 «Ya existe el SKU FR-103» u «Otra referencia ya usa ese código de fabricante».
- **Proveedor:** se busca sin distinguir mayúsculas y, si no existe, se crea; se guarda la escritura existente.
- **Marca y línea** de un vehículo: se guarda la escritura que ya existe en otros productos («mazda» se guarda «Mazda»).
- **Vehículos al editar:** la lista enviada es la final; se borran los que ya no están y se insertan los nuevos. `requiere_asesor` lo calcula la API (verdadero si falta marca, línea o algún año) y no se envía.
- `compatibilidad_texto` lo genera la API («Mazda 3 (2014–2019); Renault; Varios modelos») y la edición lo cambia solo si el texto generado cambia.
- **Auditoría:** los triggers registran cada fila; además, los eventos `crear_producto` y `cambiar_producto` (este último con `vehiculos_quitados` y `vehiculos_agregados` como texto).
- Dos ediciones a la vez se serializan y queda la última. Un cambio de costo rige en las cotizaciones siguientes; las enviadas no se reescriben.

`/api/catalogo`, `/api/catalogo/{sku}` y `/api/existencias` no cambian sus campos: el costo y el proveedor solo salen a gerencia.

## Vendedores y conversaciones de WhatsApp (2026-12-03)

Parte 1 de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §7 (APR-TABLAS-01). Sin cambios de esquema.

| Método y ruta | Rol | Cambio |
|---|---|---|
| `GET /api/solicitudes/{id}/conversacion` | **gerencia** | Nuevo, solo lectura. → `{resumen, objeciones, mensajes: [{id, rol, texto, corregido, creado_en}]}`. `resumen` y `objeciones` pueden ser nulos; `rol` es `cliente` o `agente`; `corregido` es 1 si el sistema reemplazó el texto de la IA, y 0 si no. Trae los 200 mensajes más recientes, del más antiguo al más nuevo; sin mensajes, la lista va vacía. Nunca incluye `wa_id`. 404 si la solicitud no existe; 409 si está cerrada: «Esta solicitud ya está cerrada: su conversación no se muestra.» |
| `PATCH /api/solicitudes/{id}/vendedor` | **gerencia** | `{vendedor_id}` → `{id, vendedor_id}`, como antes. Ahora solo cambia el vendedor de una compra confirmada y abierta, y solo por uno activo; los errores están abajo |
| `GET /api/bandeja` | asesor, gerencia | Cada fila agrega `vendedor_id` (nulo si no hay) y `tiene_conversacion`: 1 si la solicitud está abierta y tiene mensajes de WhatsApp; si no, 0 |

`GET /api/vendedores` y `PATCH /api/vendedores/{id}` no cambian. En las rutas de gerencia, sin sesión 401; asesor 403.

Errores de `PATCH /api/solicitudes/{id}/vendedor`, en el orden en que se comprueban:

| Código | Cuándo | Mensaje |
|---|---|---|
| 404 | La solicitud no existe | «Solicitud no encontrada.» |
| 409 | Está cerrada (`ganada` o `perdida`) | «Esta solicitud ya está cerrada.» |
| 409 | `estado_conversacion` no es `compra_confirmada`, también con un pedido web | «El cliente todavía no confirma la compra. El vendedor se asigna en ese momento.» |
| 422 | El vendedor no existe | «Vendedor no encontrado.» |
| 409 | El vendedor está inactivo | «Ese vendedor está inactivo. Elija otro.» |

## PQR (2026-12-03)

Parte 2 de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §7 (APR-TABLAS-01). Esquema v10. La aplicación exigía la versión 10 (hoy exige la 14).

| Método y ruta | Rol | Tablas | Entrada → Salida |
|---|---|---|---|
| `GET /api/pqr?estado&tipo&q` | asesor, gerencia | pqr, hist_pqr, clientes, productos, empleados, solicitudes, usuarios | `estado`: `abiertas` o `cerradas` (sin él, todas); `tipo`; `q` hasta 80 caracteres: busca en cliente, código, SKU, producto y descripción, sin distinguir mayúsculas, y `%` y `_` son caracteres normales. → hasta 100 filas, nuevas e históricas |
| `GET /api/pqr/opciones?cliente_id` | asesor, gerencia | empleados, solicitudes, solicitud_items | → `{responsables: [{id, nombre}], ventas: [{id, codigo, fecha, productos}]}`. `responsables`: solo las personas activas (v12). `ventas`: las solicitudes ganadas de ese cliente, hasta 50, de la más reciente a la más antigua; `productos` es texto («FR-101 × 2») |
| `POST /api/pqr` | asesor, gerencia | pqr, clientes, auditoria | Ver abajo → 201 `{id, codigo}` |
| `PATCH /api/pqr/{id}` | asesor, gerencia | pqr, auditoria | `{tipo, sku, descripcion, responsable}`, los cuatro obligatorios; `sku` y `responsable` admiten `null` → `{id, codigo}`. Solo si está abierta |
| `POST /api/pqr/{id}/cerrar` | asesor, gerencia | pqr, auditoria | `{respuesta}`, de 5 a 1000 caracteres → `{id, codigo}` |
| `POST /api/pqr/{id}/reabrir` | **gerencia** | pqr, auditoria | Sin cuerpo → `{id, codigo}`. Conserva la respuesta anterior |

Sin sesión, 401; un asesor que reabre, 403. Las históricas solo se leen: ninguna ruta las cambia.

**Cuerpo de `POST /api/pqr`**

| Campo | Regla |
|---|---|
| `acepta_ley_1581` | Siempre `true`, con cliente conocido o nuevo |
| `cliente_id` | Cliente conocido. Se renueva su autorización de datos, en la misma transacción que crea la PQR; su nombre, tipo y correo no cambian, y un `correo` enviado se ignora |
| `nombre`, `tipo_cliente`, `correo` | Cliente nuevo, en lugar de `cliente_id`. `correo` es opcional. El cliente y la PQR se crean en una sola transacción |
| `tipo` | `Petición`, `Queja`, `Reclamo` o `Garantía` |
| `canal` | `WhatsApp`, `Teléfono`, `Mostrador`, `Instagram`, `Facebook`, `Correo` o `Web` |
| `descripcion` | De 5 a 1000 caracteres |
| `solicitud_id`, `sku`, `responsable` | Opcionales: una venta ganada de ese cliente, una referencia y el código de una persona activa |
| `hist_pqr_id` | Opcional: la PQR histórica abierta, del mismo cliente, que se continúa. Solo una vez |

No acepta `Idempotency-Key`: si se pierde la conexión y se envía otra vez, se crea una segunda PQR.

**Fila de `GET /api/pqr`**

| Campo | Contenido |
|---|---|
| `id`, `codigo`, `historica` | `id` es nulo en una histórica. `codigo` es `PQR-` más 1000 + `id` (`PQR-1001`), o el histórico (`PQR-07`). `historica` es 0 o 1 |
| `estado`, `tipo`, `canal`, `descripcion`, `respuesta` | `estado`: `Abierta` o `Cerrada` |
| `cliente_id`, `cliente`, `sku`, `producto`, `responsable_id`, `responsable` | Códigos y nombres. Sin el correo del cliente |
| `responsable_activo` (v12) | 1 si el responsable está activo en *Equipo* y 0 si no. Nulo si la PQR no tiene responsable. También en las históricas |
| `solicitud_id`, `venta` | La venta enlazada y su código COT, o nulos. Siempre nulos en una histórica |
| `fecha` | `AAAA-MM-DD`, día de creación **en Bogotá**. Una PQR que continúa una histórica lleva la fecha de la histórica |
| `dias_abierta` | Días calendario desde `fecha` hasta hoy, en Bogotá. Nulo si está cerrada o continuada |
| `continua_en`, `continua_a` | En la histórica, el código de la nueva; en la nueva, el de la histórica. Una histórica con `continua_en` conserva `estado: "Abierta"`, pero cuenta como cerrada en el filtro |
| `cerrada_en`, `cerrada_por` | Cuándo se cerró y el usuario que la cerró. Nulos en una abierta y en toda histórica: el expediente no guarda hora ni usuario |

Orden: primero las abiertas, por `fecha`, de la más antigua a la más reciente; después las demás, de la cerrada más reciente a la más antigua. El día de cierre de una histórica es `fecha` más sus días de resolución; el de una histórica continuada es el momento en que se continuó. Solo se usan para ordenar.

**Errores**

| Código | Cuándo | Mensaje |
|---|---|---|
| 422 | Falta `cliente_id` y también el nombre o el tipo | «Elija un cliente o escriba el nombre y el tipo del cliente nuevo.» |
| 422 | Falta la autorización de datos, con cliente conocido o nuevo | «Debe aceptar el tratamiento de datos (Ley 1581 de 2012).» |
| 409 | El correo del cliente nuevo ya es de otro | El mismo de `POST /api/solicitudes/equipo` |
| 422 | El cliente no existe | «Ese cliente no existe. Búsquelo de nuevo.» |
| 422 | La referencia no existe | «Referencia {sku} no existe.» |
| 422 | El responsable no existe | «Ese responsable no existe.» |
| 422 | El responsable está inactivo, al registrar o al cambiarlo en una edición. Editar otro dato y conservar el mismo responsable sí se permite | «Esa persona está inactiva: elija otro responsable.» |
| 422 | La venta no es una solicitud ganada de ese cliente | «Esa venta no es de este cliente.» |
| 422 | La histórica no existe | «Esa PQR histórica no existe.» |
| 422 | La histórica es de otro cliente | «La PQR histórica es de otro cliente.» |
| 409 | La histórica está cerrada | «Esa PQR histórica ya está cerrada.» |
| 409 | La histórica ya se continuó, también si dos personas lo hacen a la vez | «Esa PQR ya se continuó en {codigo}.» |
| 404 | La PQR no existe | «PQR no encontrada.» |
| 409 | Editar o cerrar una cerrada | «Esta PQR ya está cerrada.» |
| 409 | Reabrir una abierta | «Esta PQR ya está abierta.» |

**Auditoría.** Un evento por acción (`crear_pqr`, `editar_pqr`, `cerrar_pqr`, `reabrir_pqr`), con el código visible. Según la acción, guarda tipo, estado, referencia, responsable (su código) y la histórica que continúa; si cambió la descripción, solo `"corregida"`. Nunca guarda el texto de la descripción o de la respuesta, ni nombres. Guardar sin cambios no deja evento. Si se crea un cliente, queda además `crear_cliente`.

## Proveedores y festivos (2026-12-03)

Parte 3 de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §7, primera mitad, con los cambios de su §15 (APR-TABLAS-01). Esquema v11. La aplicación exigía la versión 11 (hoy exige la 14). Todas las rutas son solo para **gerencia**: sin sesión 401, asesor 403. Los modelos Pydantic de `app/api/listas.py` son la fuente del contrato.

| Método y ruta | Tablas | Entrada → Salida |
|---|---|---|
| `GET /api/festivos` | festivos | → `{hoy, sin_cargar, festivos: [{fecha, nombre, editable}]}`, por fecha. `hoy` es el día en Bogotá. `sin_cargar` es el año siguiente si no tiene ningún festivo; si no, nulo. `editable` es 1 en las fechas desde mañana y 0 en las demás |
| `POST /api/festivos` | festivos, auditoria | `{fecha, nombre}` → 201 `{fecha}` |
| `PUT /api/festivos/{fecha}` | festivos, auditoria | `{fecha, nombre}` → `{fecha}`. La fecha de la ruta es la actual; la del cuerpo, la que queda |
| `DELETE /api/festivos/{fecha}` | festivos, auditoria | → 204 |
| `GET /api/proveedores/referencias` | proveedores, productos | → `[{id, nombre, referencias: [sku]}]`, por nombre |
| `POST /api/proveedores` | proveedores, auditoria | `{nombre}` → 201 `{id, nombre}` |
| `PUT /api/proveedores/{id}` | proveedores, auditoria | `{nombre}` → `{id, nombre}`. Los productos que lo usan muestran el nombre nuevo |

`GET /api/proveedores` no cambia: devuelve solo los nombres, para el formulario de *Productos*. Un proveedor no se borra.

**Validación.** `fecha` es `AAAA-MM-DD`, desde mañana (en Bogotá) hasta el 31 de diciembre de dos años después del actual. `nombre`: de 3 a 80 caracteres en un festivo y de 2 a 80 en un proveedor, sin saltos de línea ni caracteres de control o invisibles.

**Errores**

| Código | Cuándo | Mensaje |
|---|---|---|
| 422 | La fecha nueva es hoy o ya pasó | «Solo se registran festivos desde mañana.» |
| 422 | La fecha está demasiado lejos | «Revise el año de la fecha.» |
| 409 | Ya hay un festivo en esa fecha | «Ya hay un festivo el {d} de {mes}: {nombre}.» |
| 409 | Editar o eliminar uno de hoy o pasado | «Este festivo ya pasó o es hoy: no se cambia, porque ya afectó plazos e indicadores.» |
| 404 | El festivo o el proveedor no existe | «Festivo no encontrado.» o «Proveedor no encontrado.» |
| 409 | Otro proveedor ya tiene ese nombre, sin distinguir mayúsculas. También si dos personas lo agregan a la vez | «Ya existe el proveedor {nombre guardado}.» Cambiar solo las mayúsculas de su propio nombre sí se permite |

**Efecto de los festivos.** Un festivo cuenta como domingo: cerrado todo el día. Lo usan `plazo`, `llamar_antes_de` y `en_horario` del agente de WhatsApp, el correo al vendedor, `plazo` y `reservado_hasta` del pedido web y `horas_habiles` de KPI-01 en `GET /api/kpi`. Los campos de esas respuestas no cambian. `reservado_hasta` se guarda al crear el pedido: agregar o quitar un festivo después no cambia las reservas que ya existen.

**Auditoría.** Un evento por acción (`crear_festivo`, `editar_festivo`, `eliminar_festivo`, `crear_proveedor`, `editar_proveedor`), con el valor anterior y el nuevo. Guardar sin cambios no escribe nada.

## Equipo y proceso (2026-12-03)

Parte 3 de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §7, segunda mitad, con los cambios de su §15 (APR-TABLAS-01). Esquema v12. La aplicación exigía la versión 12 (hoy exige la 14). Todas las rutas son solo para **gerencia**: sin sesión 401, asesor 403; una escritura sin token CSRF, 403. Los modelos Pydantic de `app/api/equipo.py` son la fuente del contrato. El cambio de las rutas de PQR está en su sección, arriba. Los booleanos (`activo`, `externo`, `es_personal`, `participa_cliente`, `via_grupo`) se envían como `true` o `false` y llegan como 1 o 0, igual que en las demás rutas.

| Método y ruta | Tablas | Entrada → Salida |
|---|---|---|
| `GET /api/empleados` | empleados | → `[{id, nombre, cargo, area, jefe_id, jefe, anios, externo, activo}]`, primero las activas y después por nombre. `anios` es el año actual en Bogotá menos `desde`, o nulo |
| `GET /api/empleados/{id}` | empleados, responsabilidades, empleado_herramientas, accesos, herramientas | → los campos de la persona (abajo) más `id`, `activo` y `version`. Cada herramienta y cada acceso trae también su `nombre` |
| `POST /api/empleados` | las cuatro primeras de arriba, auditoria | Los campos de la persona → 201 `{id}`. El código lo asigna la API: el más alto más 1, desde `E10` hasta `E99`. Nace activa |
| `PUT /api/empleados/{id}` | las mismas | Los campos de la persona más `activo` y `version`, todos obligatorios → `{id, version}`. Reemplaza los datos y las tres listas en una transacción: o queda todo o no cambia nada |
| `GET /api/areas` | areas, empleados | → `[{area, responsabilidad, personas}]`, por nombre. `personas` cuenta las activas |
| `PUT /api/areas/{area}` | areas, auditoria | `{responsabilidad}`, de 5 a 300 caracteres → `{area}` |
| `GET /api/herramientas` | herramientas, empleado_herramientas, accesos, empleados | → `[{id, nombre, tipo, es_personal, riesgo, usan: [{id, nombre, activo}], acceso: [{id, nombre, activo, nivel}]}]`, por nombre |
| `POST /api/herramientas` | herramientas, auditoria | `{nombre, tipo, es_personal, riesgo}` → 201 `{id}` |
| `PUT /api/herramientas/{id}` | herramientas, auditoria | `{tipo, es_personal, riesgo}` → `{id}`. Enviar `nombre` da 422: no cambia después de crearla |
| `GET /api/proceso` | etapas_proceso, etapa_responsables, empleados | → `[{etapa, nombre, participa_cliente, responsables: [{id, nombre, activo, via_grupo}], version}]`, las 9 en orden |
| `PUT /api/proceso/{etapa}` | etapas_proceso, etapa_responsables, auditoria | `{nombre, participa_cliente, responsables: [{id, via_grupo}], version}` → `{etapa, version}`. Reemplaza los responsables |

Ninguna ruta borra personas, herramientas, áreas ni etapas, ni agrega áreas o etapas.

**Campos de la persona**

| Campo | Regla |
|---|---|
| `nombre`, `cargo` | De 3 a 80 caracteres; de 2 a 80 |
| `area` | `Gerencia`, `Comercial`, `Operaciones`, `Administración` o `Mercadeo` |
| `desde` | Año, de 1950 al actual, o nulo |
| `reporta_a` | Código del jefe, o nulo |
| `externo`, `horas_semana` | Booleano; de 1 a 60, o nulo |
| `responsabilidades` | Lista ordenada de hasta 20 textos, de 3 a 200 caracteres |
| `herramientas` | Hasta 40 `{id, detalle}`, sin repetir. `detalle` hasta 120 caracteres, o nulo (vacío queda nulo) |
| `accesos` | Hasta 40 `{id, nivel}`, sin repetir. `nivel`: `Propietaria`, `Administradora`, `Edición`, `Consulta`, `Compartido` u `Ocasional` |

**Herramienta y etapa.** Una herramienta lleva `nombre` de 2 a 80 caracteres; `tipo`: `Equipo`, `Software`, `Cuenta`, `Registro digital` o `Registro en papel`; `es_personal`, que admite nulo («Sin dato»); y `riesgo` hasta 300, o nulo. Una etapa lleva `nombre` de 3 a 120 y hasta 40 responsables; sin ninguno también es válida. Ningún texto admite saltos de línea ni caracteres de control o invisibles, y los campos desconocidos dan 422.

**`version`.** Es una huella del contenido de la persona o de la etapa. El `PUT` devuelve la que entregó el `GET`: si el contenido cambió entre tanto, responde 409 y no guarda nada. Que cambie el nombre del jefe o de una herramienta no es un choque. Las áreas y las herramientas no la usan: queda el último guardado.

**Errores**

| Código | Cuándo | Mensaje |
|---|---|---|
| 404 | No existe la persona, el área, la herramienta o la etapa | «Persona no encontrada.», «Área no encontrada.», «Herramienta no encontrada.» o «Etapa no encontrada.» |
| 409 | `version` no coincide (persona o etapa) | «Otra persona cambió estos datos. Cierre esta ventana y ábrala de nuevo para ver los actuales.» |
| 422 | El jefe o una herramienta de la persona no existe | «Ese jefe no existe.» o «Esa herramienta no existe.» |
| 422 | Una herramienta se repite en `herramientas` o en `accesos` | «No repita la misma herramienta.» |
| 422 | Se reporta a sí misma | «Nadie puede reportarse a sí mismo.» |
| 422 | El jefe elegido depende de esa persona, en cualquier nivel | «{jefe} ya depende de {persona}: elija otro jefe.» |
| 422 | El jefe está inactivo. También al reactivar a alguien cuyo jefe está inactivo. Una persona inactiva puede conservar el que ya tenía | «{jefe} está inactivo: elija otro jefe.» |
| 409 | Desactivar a quien tiene personas activas a cargo | «{persona} tiene personas activas a cargo: {nombres}. Asígneles otro jefe primero.» |
| 409 | `E99` ya está usado | «No quedan códigos para más personas.» |
| 409 | Ya existe una herramienta con ese nombre, sin distinguir mayúsculas | «Ya existe la herramienta {nombre guardado}.» |
| 422 | Un responsable de la etapa no existe o se repite | «Esa persona no existe.» o «No repita la misma persona.» |
| 422 | Se agrega a la etapa una persona inactiva. Quien ya estaba puede quedarse | «{nombre} está inactivo: elija a otra persona.» |

**Dos cambios a la vez.** Todas las escrituras toman el mismo bloqueo: dos personas no pueden formar un círculo de jefes guardando al tiempo; la segunda recibe el 422.

**Auditoría.** Un evento por acción. Guardar sin cambios no escribe nada.

| Evento | Qué guarda |
|---|---|
| `crear_empleado` | Código, área y estado |
| `editar_empleado` | Código; área y estado, antes y después, si cambiaron; `nombre: "corregido"`; y en `secciones`, cuáles cambiaron entre «datos», «responsabilidades», «herramientas» y «accesos» |
| `editar_area`, `crear_herramienta`, `editar_herramienta` | Valor anterior y nuevo |
| `editar_etapa` | `nombre` y `participa_cliente`, si cambiaron; `secciones: "responsables"`, si cambiaron las personas |

De una persona nunca guarda el nombre, el cargo, el jefe, las responsabilidades, el detalle de una herramienta ni el nivel de un acceso, porque la auditoría no se puede borrar.

## Diagnóstico, publicaciones e instrucciones de la IA (2026-12-03)

Parte 4 de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §7, con los cambios de su §15 (APR-TABLAS-01). Esquema v13. La aplicación exigía la versión 13 (hoy exige la 14, por el pedido web). Todas las rutas son solo para **gerencia**: sin sesión 401, asesor 403; el `PATCH` sin token CSRF, 403. Los modelos Pydantic de `app/api/diagnostico.py` son la fuente del contrato. Los booleanos llegan como 1 o 0, igual que en las demás rutas.

| Método y ruta | Tablas | Entrada → Salida |
|---|---|---|
| `GET /api/calidad-datos` | calidad_datos, usuarios y las tablas de donde sale `registro` (abajo) | → `[{id, regla, registro, detalle, resuelto_en, resuelto_por, nota}]`, por `id`. Son los 46 problemas del diagnóstico, pendientes y resueltos. `regla` es el código, de `D-1` a `D-16`: el título lo pone la interfaz. `resuelto_por` es el nombre de usuario. Los tres últimos son nulos si está pendiente |
| `PATCH /api/calidad-datos/{id}` | calidad_datos, auditoria | `{resuelto: true, nota}`, con `nota` de 5 a 300 caracteres, o `{resuelto: false, nota}` para deshacerlo, con la nota que se ve y se va a borrar. Los dos campos son obligatorios → `{id}` |
| `GET /api/testimonios` | testimonios, empleados | → `[{id, persona, cargo, activo, fecha, tema, evidencias: [texto]}]`, por fecha y código. `evidencias` son códigos del expediente, como `COT-01`; puede ser una lista vacía |
| `GET /api/publicaciones` | hist_publicaciones, campanas | → `[{id, fecha, red, formato, tema, texto, campana, pagada, alcance, interacciones, clics, mensajes}]`, primero las más recientes. `campana` es el nombre. `clics` es nulo si la publicación no trae ese dato: no es un 0 |
| `GET /api/instrucciones-ia` | ninguna: lee el archivo | → `{archivo, texto}`: nombre, sin carpeta, y contenido del archivo con el que la IA sugiere respuestas en la bandeja (`PROMPT`, en `app/ia/gemini.py`). Se lee en cada petición |

Ninguna ruta crea ni borra problemas, ni cambia su regla, su registro o su detalle. Las entrevistas, las publicaciones y las instrucciones solo se leen. Las del agente de WhatsApp no salen por la API: se pegan a mano en Make.

**`registro`.** Es el nombre, no el código, según la tabla del problema:

| Tabla | `registro` |
|---|---|
| `clientes`, `campanas`, `accesos` | Nombre del cliente, de la campaña o de la persona |
| `conteos_inventario` | «{SKU} · {producto}» |
| `hist_publicaciones` | «{tema}, {d/m/aaaa}» |
| `hist_cotizaciones`, `hist_interacciones` | «Cotización {código}», «Contacto {código}» |
| Las demás, y un registro que ya no existe | El código guardado, o nulo si el problema es de toda la tabla |

**Errores de `PATCH /api/calidad-datos/{id}`**

| Código | Cuándo | Mensaje |
|---|---|---|
| 404 | No existe el problema | «Problema no encontrado.» |
| 409 | Ya está resuelto. La nota guardada no cambia | «Otra persona ya lo marcó como resuelto.» |
| 409 | Se deshace uno pendiente | «Este problema ya está pendiente.» |
| 409 | Se deshace con una nota que ya no es la guardada. No se borra nada | «La nota cambió. Léala antes de deshacer.» |
| 422 | Sin nota, o nota de menos de 5 o más de 300 caracteres, con saltos de línea o caracteres de control o invisibles; falta un campo, o sobra uno | El de validación |

**Dos personas a la vez.** La fila se bloquea antes de revisar su estado: si dos personas resuelven el mismo problema, se guarda una nota y la otra persona recibe el 409. Si alguien deshace desde una lista vieja, tampoco borra la nota nueva de otra persona.

**Auditoría.** Un evento por acción, `resolver_dato` o `reabrir_dato`, con el número del problema, el código de la regla y si quedó resuelto, además de quién y cuándo. Nunca guarda el detalle ni la nota: pueden decir qué hace una persona con nombre, y la auditoría no se puede borrar. Por eso deshacer borra la nota del todo: no queda en ningún otro lugar de la aplicación.
