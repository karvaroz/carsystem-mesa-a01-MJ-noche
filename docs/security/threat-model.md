# Modelo de amenazas y requisitos de seguridad — DESIGN-MVP-01

**Estado:** PROPUESTO · **Método:** STRIDE sobre el diagrama de 2.md y los pasos 1–4 del diseño.

## 1. Alcance

- **Activos:** precios y reglas (integridad del negocio); existencias; datos de clientes (nombre, correo, autorización Ley 1581); credenciales del personal; claves de Gemini y Make; la base PostgreSQL en Supabase y su `DATABASE_URL`.
- **Límites de confianza:** navegador ↔ API (internet o red local); API ↔ Gemini y Make (internet, salida); Power BI ↔ `/api/kpi`; archivo `.env` en el portátil o la VM; API ↔ PostgreSQL de Supabase (internet, TLS); Data API de Supabase (pública con la clave publicable, ADR-005).
- **Datos:** ficticios [H: PDF p. 4], pero se tratan como reales porque el diseño debe servir con clientes reales (definición de MVP, 1.md).
- **Nivel ASVS 5.0.0 propuesto: L1.** Motivo: datos personales básicos sin pagos ni datos sensibles, y un MVP de 6 horas. **Lo decide el dueño (DD-10)**, con nombre y fecha.
- **Capítulos que no aplican:** V5 (no hay carga de archivos), V9 (no se usan tokens autocontenidos como JWT), V10 (sin OAuth/OIDC) y V17 (sin WebRTC).

## 2. Amenazas (STRIDE)

| ID | Categoría | Amenaza | Probabilidad / Impacto |
|---|---|---|---|
| TH-01 | Spoofing | Adivinar o reutilizar contraseñas del personal | Media / Alta |
| TH-02 | Elevación | Un asesor (o el cliente) llama directo a `PUT /precio` o `/rfm` | Media / Alta |
| TH-03 | Tampering | Inyección SQL en el catálogo o la solicitud | Media / Alta |
| TH-04 | Tampering | Inyección de instrucciones en el mensaje del cliente para que Gemini prometa precios o descuentos | Alta / Media |
| TH-05 | Info. disclosure | Clave de Gemini o Make en el repositorio, en el `.pbix` o en el navegador | Media / Alta |
| TH-06 | Info. disclosure | `/api/kpi` o los errores exponen nombres, correos o SQL | Media / Media |
| TH-07 | Info. disclosure | Datos personales enviados a Gemini (el plan gratuito puede usarlos para mejorar productos) | Alta / Media |
| TH-08 | Repudiation | Cambio de precio o cierre sin rastro de quién lo hizo | Media / Media |
| TH-09 | DoS | Inundar `POST /solicitudes` y consumir el cupo de Gemini y los créditos de Make | Media / Media |
| TH-21 | DoS | Enviar cuerpos enormes, sin sesión, para agotar la memoria del servidor (t3.micro, cerca de 1 GB): antes del tope, la API guardaba completo un POST de 40 MB | Media / Alta |
| TH-10 | Tampering | CSRF: un sitio externo hace que el navegador de gerencia cambie precios | Baja / Alta |
| TH-11 | Tampering | XSS: el mensaje del cliente se muestra sin escapar en la bandeja | Media / Alta |
| TH-12 | Info. disclosure / pérdida | Base expuesta o perdida sin respaldo | Baja / Alta |
| TH-13 | Info. disclosure / tampering | Tablas leídas o modificadas por la Data API de Supabase con la clave publicable, o `DATABASE_URL` filtrada | Media / Alta |
| TH-13 | Info. disclosure | Mensajes de seguimiento sin autorización, o sin baja (Ley 1581) | Media / Media |
| TH-14 | Elevación | Usuarios de prueba con contraseña por defecto o publicados en el repositorio | Media / Alta |

## 3. Requisitos de seguridad (`kind: security`)

| ID | Propiedad que el sistema cumple | Mitiga | ASVS 5.0.0 (sección) | Elemento de diseño | Prueba |
|---|---|---|---|---|---|
| SR-01 | Las contraseñas se guardan con un hash lento y con sal (bcrypt o argon2) y nunca salen por la API | TH-01, TH-14 | 6.2, 11.4 | `usuarios.hash_contrasena` | Prueba: el hash no aparece en `GET /usuarios` |
| SR-02 | El login bloquea temporalmente tras intentos fallidos y responde igual si falla el usuario o la contraseña | TH-01 | 6.3 | `usuarios.intentos_fallidos`, login | Prueba: el 6.º intento devuelve 429 o bloqueo |
| SR-03 | Cada endpoint verifica el rol en el servidor; solo gerencia cambia precios, reglas y usuarios y ve RFM | TH-02 | 8.2, 8.3 | Columna Rol de api-contract | Pruebas: asesor → 403 en `PUT /precio` y `GET /rfm` (control verificable por el jurado) |
| SR-04 | Todo acceso a la base usa consultas parametrizadas y las entradas se validan con esquemas estrictos | TH-03 | 1.2, 2.2 | Pydantic + parámetros de psycopg (`?` → `%s`) | Prueba: `marca = "' OR 1=1 --"` no devuelve todo |
| SR-05 | Gemini no recibe ni fija precios; su salida se valida contra un esquema y un asesor la confirma; los precios los calcula `reglas/precio` | TH-04 | 2.3, 15.3 | BR-01, `POST /confirmar` | Tres ataques de inyección resistidos (NEG-09) |
| SR-06 | Los secretos viven solo en variables de entorno o `.env` ignorado por git; el `.pbix` no contiene claves | TH-05 | 13.3 | `.env.example`, DD-11 | Revisión: `git grep` sin claves; el `.pbix` se abre sin pedir clave |
| SR-07 | `/api/kpi` y los errores no devuelven datos personales, trazas ni SQL | TH-06 | 13.4, 16.5, 14.2 | Forma de error común; esquema de `/kpi` | Prueba: la respuesta no contiene "@" ni nombres |
| SR-08 | A Gemini solo se envía el texto mínimo, sin nombre, correo ni teléfono | TH-07 | 14.2 | BR-07, cliente Gemini | Prueba: el contenido enviado no tiene correo |
| SR-09 | Cada cambio de precio, regla, usuario o cierre deja usuario, hora, antes y después en una auditoría que solo admite inserciones | TH-08 | 16.2, 16.3 | Tabla `auditoria` | Prueba: cambiar un precio crea una fila |
| SR-10 | Límite de peticiones por IP en solicitudes y login; Gemini se llama solo para solicitudes que entran a la bandeja | TH-09 | 2.4 | Límites de api-contract | Prueba: la petición N+1 devuelve 429 |
| SR-27 | Ninguna ruta acumula más de 65.536 bytes de cuerpo (más una lectura del servidor): se cuentan los bytes recibidos, sin confiar en `Content-Length`, y al pasar el tope responde 413. Riesgo residual: el resto del envío se descarta sin guardarlo, pero consume red, y muchas conexiones a la vez suman memoria (TH-09) | TH-21 | 2.4 | `app/limite_cuerpo.py`; «Tamaño del cuerpo» en api-contract | Prueba: 40 MB con y sin `Content-Length` dan 413 y la conexión sigue (`tests/test_limite_cuerpo.py`) |
| SR-11 | Las sesiones usan cookie `HttpOnly`, `Secure` y `SameSite`, con token CSRF en las peticiones que cambian datos | TH-10 | 3.3, 7.2, 3.5 | Reglas comunes de api-contract | Prueba: un POST sin token devuelve 403 |
| SR-12 | Todo texto del usuario se escapa al mostrarse, con CSP restrictiva | TH-11 | 1.1, 3.2, 3.4 | Plantillas con escape automático; CSP | Prueba: `<script>` en el mensaje se ve como texto |
| SR-13 | La base no se publica; hay respaldo y restauración probados; HTTPS si es pública | TH-12 | 12.2, 14.2 | T-17, ADR-002 | Prueba de restauración (SEC-07) |
| SR-14 | Las tablas viven en el esquema `carsystem` (no expuesto por la Data API), con RLS activado sin políticas y sin permisos para `anon`/`authenticated`; `DATABASE_URL` solo en el servidor, con TLS; nada de Supabase con prefijo `NEXT_PUBLIC_` | TH-13 | 13.3, 14.2 | ADR-005, `proteger_esquema` | Prueba `test_tablas_con_rls_y_fuera_de_public`; consulta a la Data API con la clave publicable sin filas |
| SR-14 | El seguimiento exige autorización aparte, permite baja con token firmado y envía como máximo 2 mensajes | TH-13 | 14.2 | BR-06, `recordatorios` | Prueba: sin autorización, 0 envíos; nunca un 3.º |
| SR-15 | No existen contraseñas por defecto; los usuarios de prueba se crean al instalar con contraseñas que se entregan por el formulario docente | TH-14 | 6.2, 13.3 | Script de alta de usuarios | Revisión: el repositorio no tiene credenciales |
| SR-16 | Restablecer contraseña: token aleatorio de 32 bytes guardado solo como SHA-256, de un solo uso, que vence (30 min por olvido; 24 h por invitación o gerencia); la respuesta de "olvidé" es idéntica exista o no la cuenta; límite por IP y una espera de 2 min entre enlaces; al usarlo se cierran todas las sesiones y se avisa por correo; los enlaces usan `APP_URL`, nunca el encabezado Host | Toma de cuenta, enumeración de usuarios, envenenamiento de enlaces | 6.4, 6.3, 7.4 | `app/auth/restablecer.py`, `/api/auth/olvide`, `/api/auth/restablecer` | `tests/test_correos.py` |
| SR-17 | Agente de WhatsApp: `/api/agente/*` exige `X-Agente-Key` (comparación en tiempo constante; sin clave configurada, apagado); la cotización solo se consulta si está vinculada a un número y ese vínculo es único; la IA no fija precios ni cambia reglas (el carrito rechaza campos extra; los precios salen del motor de la web); cada monto de la respuesta se compara con los valores oficiales entregados y, si no coincide, se reemplaza por el resumen oficial; la compra exige preparar → confirmar y el aviso al vendedor sale una sola vez; con el agente sin herramientas, la `intencion` y las `acciones` de la IA pasan por esas mismas reglas, el «sí» solo vale si llega justo después del resumen de esa misma cotización y cada salida se ejecuta una vez en una sola transacción; riesgo residual: un «sí» enviado segundos antes de ver el resumen y encolado por Make cuenta como respuesta a él; en una consulta, la IA puede escribir una afirmación falsa sin montos o asociar un monto oficial a otro producto (solo lo evitan las instrucciones), sin efecto en precios ni compras; el correo al vendedor lo arma la API con todo el texto escapado; la IA recibe solo el nombre de pila; límites de 1.000 caracteres y 40 mensajes por día | Inyección de instrucciones, precios inventados, toma de cotizaciones ajenas, abuso de créditos, avisos duplicados | 2.3, 2.4, 4.1, 14.2 | `app/agente/`, `app/api/agente.py` | `tests/test_agente_api.py`, `tests/test_agente_puro.py` |
| SR-19 | Fotos: URL de subida de 5 min con tipo y tamaño firmados; la API comprueba tamaño, tipo y firma real del archivo antes de publicarlo, y copia solo el contenido comprobado (ETag); solo JPG, PNG y WebP, sin SVG; bucket privado y lectura con URL de 15 min | Archivo malicioso o reemplazado; acceso a fotos de solicitudes | 5.2, 12.1 | `app/api/imagenes.py`, `app/integraciones/fotos_s3.py` | `tests/test_fotos.py` |
| SR-20 | Solo gerencia edita clientes, campañas y preguntas de la IA, y solo ella crea clientes sin un pedido o cambia y quita su correo; el personal busca clientes sin ver su correo y los crea al registrar un pedido. Toda alta exige la autorización de datos (Ley 1581); agregar un correo al editar no la vuelve a pedir, aunque el cliente no la tenga registrada (decisión del dueño, 2026-12-03). La base impide a la API tocar las métricas del expediente y borrar campañas o preguntas (v7). Las preguntas no admiten precios (SR-05). La auditoría de un cliente registra el alta y que el nombre o el correo cambiaron, no el nombre ni el correo | TH-02, TH-04, TH-06, TH-08 | 8.2, 14.2, 16.2 | `app/api/negocio.py`, `db/migraciones/v7.sql`, `tests/test_negocio.py` |
| SR-21 | `GET /api/marketing` solo lo lee gerencia, y la API lo verifica (sin sesión 401, asesor 403), porque devuelve costos, márgenes, el umbral de ROAS y clientes con nombre. Esos datos no salen por `/api/kpi/publico`, `/api/catalogo` ni `/api/existencias`, y la página de indicadores muestra el ROAS sin color. `GET /api/kpi/publico` también es solo de gerencia desde el 2026-12-03 (sin sesión 401, asesor 403), porque devuelve inversión y ventas por campaña. Solo gerencia crea o cambia tramos de volumen, con usuario y hora en la auditoría; el margen mínimo no se edita desde la interfaz. El agente de WhatsApp no recibe el texto «Precio mínimo» y solo puede escribir porcentajes que el motor aplicó (SR-17). `corte` se valida como fecha no futura y todas las consultas son parametrizadas | TH-02, TH-06, TH-08 | 8.2, 14.2, 16.2 | `app/api/marketing.py`, `app/reglas/marketing.py`, `app/api/gerencia.py`, [ADR-010](../architecture/decisions/ADR-010-volumen-y-margen.md) | `tests/test_marketing.py`, `tests/test_volumen.py` |
| SR-18 | El correo de un cliente solo lo ve el personal con sesión y mientras la solicitud está abierta; la cartera RFM lo entrega solo a gerencia y solo si el cliente autorizó seguimiento y no se dio de baja. Las existencias solo las ajusta gerencia, con motivo y auditoría. Cambiar la contraseña propia exige la actual, limita los intentos y cierra las demás sesiones | TH-02, TH-06, TH-08 | 8.2, 14.2, 6.2 | `/api/bandeja`, `/api/rfm`, `/api/existencias/{sku}/movimientos`, `/api/auth/contrasena` | `tests/test_gerencia.py` |
| SR-22 | Solo gerencia crea y edita productos y ve proveedores y costos: `POST`, `PUT` y `GET /api/productos`, `GET /api/productos/{sku}` y `GET /api/proveedores` exigen el rol `gerencia` en la API (sin sesión 401, asesor 403). El costo y el proveedor no salen por `/api/catalogo` ni `/api/existencias`. La base impide a la API borrar productos, existencias y proveedores y cambiar proveedores: v9 solo le concede insertar el nombre de un proveedor y borrar compatibilidades. Las entradas se validan con modelos estrictos (campos extra, largos, rangos, SKU `AA-000`, sin saltos de línea ni caracteres de control o invisibles; la línea de un vehículo sin `%`, `_` ni `\`, que el catálogo usa como patrón `LIKE`; el nombre sin cifras de dinero ni porcentajes) y las consultas son parametrizadas; la interfaz escapa el texto (React, sin `dangerouslySetInnerHTML`). Cada cambio deja usuario y hora: triggers en `productos`, `existencias`, `proveedores` y `compatibilidades`, más los eventos `crear_producto` y `cambiar_producto`. Riesgo residual: el nombre de un producto lo escribe una persona y llega a correos HTML hechos en Make, donde debe escaparse con `escapeHTML()` (`items[].producto`; ver [make-paso-a-paso.md](../make-paso-a-paso.md)); dos ediciones simultáneas dejan la última | TH-02, TH-03, TH-06, TH-08, TH-11 | 8.2, 14.2, 16.2, 1.2 | `app/api/productos.py`, `db/migraciones/v9.sql`, `app/reglas/auditoria.py`, [ADR-011](../architecture/decisions/ADR-011-alta-de-productos.md) | `tests/test_productos.py`: `test_solo_gerencia`, `test_no_se_filtra_costo_ni_proveedor`, `test_v9_da_solo_los_permisos_necesarios`, `test_campos_extra_y_limites`, `test_put_rechaza_sku_y_precio`, `test_texto_rechaza_caracteres_de_control`, `test_vehiculo_rechaza_caracteres_de_control`, `test_nombre_con_monto`, `test_linea_con_comodines_de_like`, `test_proveedores_y_compatibilidades_quedan_auditados`, `test_evento_crear_producto_con_usuario_y_proveedor_guardado`. Sin prueba automática de `<script>` en el nombre de un producto: el escape lo hace React |

## 4. Correspondencia con los 8 controles de la guía (3.md)

| Control | Requisito de seguridad |
|---|---|
| SEC-01 Autenticación con hash | SR-01, SR-02 |
| SEC-02 Rol verificado; solo gerencia cambia precios | SR-03 |
| SEC-03 Validación y consultas parametrizadas | SR-04 |
| SEC-04 Claves en variables de entorno | SR-06 |
| SEC-05 Solo datos del caso | SR-07, SR-08 |
| SEC-06 Usuario y hora de cada cambio | SR-09 |
| SEC-07 Respaldo y restauración | SR-13 |
| SEC-08 Clave de Gemini solo en la API; el asesor confirma | SR-05, SR-06 |
| SEC-09…14 (publicación y gobierno de datos) | SR-13, SR-14, SR-15, ADR-002 |

Se recomienda presentar al jurado **SR-03** (asesor → 403 al cambiar un precio) y **SR-04** (inyección SQL rechazada), porque se demuestran en segundos.

## 5. Publicación en AWS (ADR-006, diseño [2026-12-01-aws-architecture-design.md](../architecture/2026-12-01-aws-architecture-design.md))

Con la publicación en AWS el entorno cambia (ya no es el portátil ni Supabase); los límites de confianza de la sección 1 que se refieren a Supabase quedan sustituidos por los siguientes. Las amenazas TH-xx y los requisitos SR-xx siguen vigentes.

| Límite de confianza | Qué cruza | Control |
|---|---|---|
| Internet → CloudFront | Todo el tráfico del navegador y de Make | CloudFront es la **única entrada pública**; HTTPS hacia el visitante; encabezados de seguridad y CSP en la distribución para las páginas de S3 |
| CloudFront → ALB interno | `/api/*`, sin caché | ALB **interno** como VPC origin (sin IP pública): no se puede saltar CloudFront; el grupo de seguridad del ALB solo admite el origen de CloudFront. El tramo va por HTTP 80 dentro de AWS: riesgo residual aceptado hasta tener dominio y certificado propios |
| ALB → servidores → RDS | API → PostgreSQL | Servidores y base en subredes privadas; RDS solo acepta el puerto 5432 desde el grupo de seguridad de la aplicación; TLS `verify-full` con el paquete de CA de RDS |
| SSM Parameter Store | Secretos de la aplicación | `/carsystem/prod/app/*` lo leen los servidores; `/carsystem/prod/admin/*` (clave de `carsystem_owner`) **no** es legible por el rol de las instancias; los valores nunca van a Terraform, GitHub ni la imagen |
| GitHub Actions → AWS | Despliegue | Rol por **OIDC**, sin claves de larga duración, ligado al entorno `produccion` (ramas restringidas a `main`); el flujo es manual; `terraform apply` no corre en CI |
| Operación | Administración de servidores | Solo Session Manager (sin SSH ni bastión); las migraciones y el alta de usuarios las ejecuta el dueño |
| IP del cliente | Límites de peticiones | `CloudFront-Viewer-Address` solo se acepta si la conexión viene de `REDES_PROXY` (subredes del ALB); si no, se usa la IP de la conexión y un cliente no puede falsificarla (TH-09, SR-10) |
| Límites compartidos | Varios servidores | Los límites de peticiones y de intentos de acceso viven en PostgreSQL (tabla `eventos_limite`), no en memoria de cada proceso; el bloqueo de recordatorios usa un bloqueo de sesión de PostgreSQL (un solo envío) |
| Make → API | `/api/agente/*` por CloudFront | Segunda entrada pública de la API; exige `X-Agente-Key` (SR-17); tiempo de espera de 60 s hacia el origen |
| Navegador → S3 | Fotos, sin pasar por la API | URL prefirmadas con el rol del servidor (SR-19); CORS solo desde el dominio de la aplicación; la política del bucket niega conexiones sin TLS. Riesgo residual: quien reciba una URL de lectura puede usarla hasta que venza. El límite de saltos de IMDS es 2 para que el contenedor use el rol (ADR-008) |

Amenazas adicionales de esta publicación y su mitigación: exposición del ALB o la base (TH-12, TH-13): no tienen IP pública; secretos filtrados (TH-05): SSM con separación `app`/`admin`; abuso del despliegue: OIDC por entorno, manual y desde `main`; límites evadidos por falsificar la IP (TH-09): ver «IP del cliente».
