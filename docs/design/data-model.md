# Modelo de datos — DESIGN-MVP-01

**Estado:** PROPUESTO · **Motor:** PostgreSQL (Supabase), esquema `carsystem` ([ADR-005](../architecture/decisions/ADR-005-postgres-supabase.md); antes SQLite, ADR-001) · **Base:** propuesta §4.5, adaptada de PostgreSQL a SQLite.

## Convenciones

- Nombres en español y `snake_case`. Clave primaria `id INTEGER` autoincremental, salvo las claves naturales del expediente (`sku`, `cliente_id`, `campana_id`).
- Fechas y horas en **UTC**, texto ISO 8601 (`2026-12-01T18:30:00Z`); se muestran en America/Bogotá.
- Dinero en **pesos enteros** (`INTEGER`), IVA incluido como en `precio_cop`.
- `PRAGMA foreign_keys = ON` en cada conexión; `PRAGMA journal_mode = WAL`.
- Campos de auditoría en las tablas que se editan: `creado_en`, `actualizado_en`, `actualizado_por` (FK a `usuarios`). El historial completo va en `auditoria`.
- Solo la API abre el archivo (R2-05). Todas las consultas son parametrizadas (SEC-03).
- **Migración:** desde ADR-007 la base es el modelo carsystem v3 (`db/v3/`) más migraciones aditivas (`db/migraciones/`), aplicadas por `python -m app.db.cargar` con el dueño de las tablas. Este documento describe el modelo anterior; las tablas reales están en `db/v3/schema.sql`.
- **v8 (ADR-010):** agrega `reglas_precio.subtotal_minimo_cop`, el tipo `volumen`, la restricción y el índice de la tabla `reglas_precio`. En una base con productos y versión anterior a 8 siembra, una sola vez, una regla `margen_minimo` de 36,99 si no existe ya (la anterior se conserva) y tres tramos (1 % desde 500.000, 2 % desde 1.000.000, 3 % desde 2.000.000) si la tabla no tiene ninguno. Con la base vacía no siembra. No toca secuencias.
- **v9 (ADR-011):** solo permisos y auditoría; no cambia tablas ni filas. Concede a `carsystem_api` `INSERT (nombre)` en `proveedores` (sin `UPDATE` ni `DELETE`; la v11 permite cambiar el nombre) y `DELETE` en `compatibilidades`, y pone el trigger `auditar` en ambas tablas (antes ninguna se auditaba). `productos` y `existencias` ya tenían permisos y auditoría; la API sigue sin poder borrar productos, existencias ni proveedores. Es idempotente. Reversa: retirar los dos permisos y los dos triggers (la versión se queda en 9). Ver [la guía de publicación](../despliegue-operacion.md#publicar-la-página-productos).
- **v10 (DESIGN-TABLAS-01, parte 2):** agrega la tabla `pqr`, su política y sus permisos. No siembra filas ni toca `hist_pqr`.
- **v11 (DESIGN-TABLAS-01, parte 3, primera mitad):** solo permisos y auditoría; no cambia tablas ni filas. Concede a `carsystem_api` `UPDATE (nombre)` en `proveedores` e `INSERT`, `UPDATE` y `DELETE` en `festivos`, y pone el trigger `auditar` en `festivos`. Es idempotente.
- **v12 (DESIGN-TABLAS-01, parte 3, segunda mitad):** agrega una columna, `empleados.activo boolean NOT NULL DEFAULT true` (todas las personas quedan activas), permisos para `carsystem_api` en las ocho tablas de «Equipo y proceso», abajo, y el trigger `auditar` en `areas`, `herramientas` y `etapas_proceso`. No cambia otras filas. Es idempotente y la versión anterior de la aplicación sigue funcionando. Fusionada el 2026-12-03 (PR 49).
- **v13 (DESIGN-TABLAS-01, parte 4):** agrega a `calidad_datos` tres columnas, todas nulas al empezar (`resuelto_en`, `resuelto_por` y `nota_resolucion`), la restricción `calidad_resuelta` y, para `carsystem_api`, `UPDATE` solo de esas tres. No cambia filas ni agrega triggers. Es idempotente y la versión anterior de la aplicación sigue funcionando. `preparar_base` solo aplica las migraciones con número mayor que la versión de la base, así que dos ramas no pueden usar el mismo número.
- **v14 (ADR-009):** agrega la tabla `pedidos` y la vista `disponible_actual`. No cambia nada de las anteriores y va después de ellas. La aplicación exige la versión 14. Mientras se desarrolló se llamó de v9 a v13: una base de desarrollo creada con esa rama puede decir de 9 a 14 y no tener lo de *Productos*, lo de *PQR*, lo de *Proveedores y festivos*, lo de *Equipo* y *Proceso*, lo de *Diagnóstico* o la columna `pedidos.nombres_productos`, que se agregó a esta misma migración antes de publicarla. `cargar` no la arregla: hay que crearla de nuevo. Solo en desarrollo; producción nunca ha tenido `pedidos` ([guía de publicación](../despliegue-operacion.md#publicar-el-pedido-web)).
- **Retención:** los datos son ficticios [H: PDF p. 4]. Tras la calificación se retira la publicación y se revocan las claves (SEC-14). El plazo de retención para datos reales queda como **[DD-08]**.

## Tablas

### Catálogo e inventario

| Tabla | Columnas clave | Restricciones | Índices (motivo) | Acceso |
|---|---|---|---|---|
| `productos` | `sku` PK, `producto`, `categoria`, `precio_cop`, `marca`, `referencia_fabricante`, `especificacion`, `garantia_meses`, `proveedor`, auditoría | `precio_cop > 0` | PK | Lectura: todos. Escritura: gerencia. Desde v9, gerencia crea productos y edita sus datos desde la interfaz (no el SKU ni, ahí, el precio); la API no los borra. `compatibilidad_texto` es obligatorio y se genera al guardar |
| `compatibilidades` | `id`, `sku` FK, `marca`, `linea`, `anio_desde`, `anio_hasta`, `motor`, `nota`, `requiere_asesor` (0/1) | `anio_desde <= anio_hasta` cuando ambos existen | (`marca`, `linea`) — búsqueda del catálogo | Lectura: todos. Escritura: gerencia. Desde v9 la API también puede borrar filas (al editar un producto se reemplazan) y un trigger las audita por SKU. `requiere_asesor` lo calcula la API: verdadero si falta marca, línea o algún año |
| `proveedores` | `proveedor_id` PK, `nombre` | `nombre` UNIQUE; que no se repita con otras mayúsculas lo comprueba la API | PK | Lectura y escritura: gerencia. La API solo puede insertar (v9) y cambiar (v11) `nombre`, sin `DELETE`, y un trigger audita cada cambio. El nombre queda en la auditoría, que no se borra: se pide el nombre comercial. El proveedor sale solo a gerencia, nunca al catálogo ni a *Existencias* |
| `existencias` | `sku` PK/FK, `stock_minimo`, `tiempo_reposicion_dias`, `costo_promedio_cop`, `ubicacion` | `stock_minimo >= 0` | PK | Lectura: asesor, gerencia (el cliente solo ve disponible o no disponible). Escritura: gerencia |
| `movimientos_stock` | `id`, `sku` FK, `tipo` (`saldo_inicial`, `entrada`, `salida_venta`, `ajuste`), `cantidad` (salidas negativas), `cierre_id` FK nulo, `usuario_id` FK nulo, `creado_en` | `tipo` en la lista; saldo resultante ≥ 0 (verificado en la transacción) | (`sku`) — cálculo del saldo | Lectura: asesor, gerencia. Escritura: sistema (venta), gerencia (ajuste) |
| vista `saldo_actual` | `sku`, `SUM(cantidad)` | — | — | Igual que `movimientos_stock` |

Carga inicial: un movimiento `saldo_inicial` por SKU con `stock_fisico` (K-5) → 127 unidades en total.

### Clientes y solicitudes

| Tabla | Columnas clave | Restricciones | Índices (motivo) | Acceso |
|---|---|---|---|---|
| `clientes` | `cliente_id` PK (C###; nuevos C1xx), `nombre`, `segmento` (Taller/Particular), `condicion_pago`, `correo` nulo, `autoriza_datos` (Sí/No registrado), `autoriza_datos_en`, auditoría | `segmento` en la lista | (`correo`) — reconocer al cliente que vuelve | Lectura: asesor, gerencia. Escritura: sistema, asesor. **Teléfono y contacto del CSV no se cargan** (SEC-05) [S] |
| `solicitudes` | `id`, `cliente_id` FK, `canal`, `campana_id` FK nulo, `estado`, `urgencia` nulo, `borrador_ia` nulo, `mensaje_cliente`, `vehiculo_marca/linea/anio`, `valor_cotizado`, `vigencia_hasta`, `first_message_at`, `price_sent_at`, `envio_pendiente`, `autoriza_seguimiento`, `baja_seguimiento`, `version_ab` nulo, `idempotency_key` UNIQUE, auditoría | `estado` en (`nueva`, `en_bandeja`, `precio_enviado`, `ganada`, `perdida`); `canal` en (WhatsApp, Mostrador, Teléfono, Instagram, Correo, Web) | (`estado`, `first_message_at`) — bandeja; (`campana_id`) — ROAS | Crear: cliente (vía API). Leer y avanzar: asesor, gerencia. El cliente no puede leer solicitudes |
| `solicitud_items` | `id`, `solicitud_id` FK, `sku` FK, `cantidad`, `precio_unitario` nulo, `es_venta_cruzada` (0/1) | `cantidad > 0` | (`solicitud_id`) | Como `solicitudes` |
| `cierres` | `id`, `solicitud_id` FK UNIQUE, `resultado` (ganada/perdida), `motivo` nulo, `valor_cop` nulo, `usuario_id` FK, `creado_en` | perdida ⇒ `motivo` en la lista de BR-04; ganada ⇒ `valor_cop > 0` | UNIQUE (`solicitud_id`) — un cierre por solicitud | Escritura: asesor, gerencia. Lectura: asesor, gerencia |
| `recordatorios` | `id`, `solicitud_id` FK, `numero` (1/2), `version_ab` (A/B), `programado_para`, `enviado_en` nulo, `recuperada` (0/1) | `numero` IN (1,2); UNIQUE (`solicitud_id`, `numero`) | (`programado_para`) — envío pendiente | Sistema; lectura: gerencia |
| `pqr` (v10) | `pqr_id` PK (identidad), `cliente_id` FK, `solicitud_id` FK nulo (la venta), `hist_pqr_id` FK nulo (la histórica que continúa), `sku` FK nulo, `tipo`, `canal`, `descripcion`, `responsable` FK nulo a `empleados` (que esté activo al asignarlo lo exige la API, no la base), `estado`, `respuesta` nulo, `creado_en`, `creado_por` FK, `cerrada_en` y `cerrada_por` FK nulos, `actualizado_en`, `actualizado_por` FK nulo | `tipo` en (Petición, Queja, Reclamo, Garantía); `canal`: los 7 que admite `solicitudes` en la base (incluye Facebook); `descripcion` de 5 a 1000 caracteres; `respuesta` hasta 1000; `estado` en (`Abierta`, `Cerrada`). `pqr_cierre_completo`: `Cerrada` exige `respuesta`, `cerrada_en` y `cerrada_por`; `Abierta` exige nulos los dos últimos | UNIQUE (`hist_pqr_id`), `pqr_hist_unica` — una histórica se continúa una sola vez | Crear, leer, editar y cerrar: asesor, gerencia. Reabrir: gerencia. `carsystem_api` tiene SELECT, INSERT y UPDATE, sin DELETE; RLS con la política `api` |

El código visible de una PQR es `PQR-` más `1000 + pqr_id`. No se guarda: lo calcula la API, y nunca coincide con los históricos (PQR-01 a PQR-99). `pqr` **no** tiene el trigger `fn_auditar`: copiaría textos con datos personales a `auditoria`, que no se puede borrar. La API registra un evento por acción, sin descripción, respuesta ni nombres. Conservación: sin plazo definido ([TD-01] de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §13); no se borra nada automáticamente.

### Equipo y proceso

Tablas de v3 con los datos del expediente. Desde v12 las mantiene gerencia en *Equipo* y *Proceso*. Son datos del personal: solo los ve gerencia; el asesor ve únicamente los nombres, como responsables de una PQR.

| Tabla | Columnas clave | Restricciones | Acceso (lectura y escritura: gerencia) |
|---|---|---|---|
| `empleados` | `empleado_id` PK (`E01` a `E99`), `nombre`, `cargo`, `area` FK, `desde` (año) nulo, `reporta_a` nulo (el jefe, otra persona), `externo`, `horas_semana` nulo, `activo` (v12) | `area` en la lista de cinco; `horas_semana` de 1 a 60. Los círculos de jefes, el jefe inactivo y desactivar a quien tiene personas activas a cargo los impide la API, no la base | La API inserta y cambia todo menos el código. Sin `DELETE`: quien se va queda inactivo. Sin trigger de auditoría |
| `responsabilidades` | `empleado_id` FK, `orden`, `descripcion` | PK (`empleado_id`, `orden`) | Solo `INSERT` y `DELETE`: la lista se reemplaza completa. Sin trigger |
| `empleado_herramientas` | `empleado_id` FK, `herramienta_id` FK, `detalle` nulo | PK (`empleado_id`, `herramienta_id`) | Igual |
| `accesos` | `empleado_id` FK, `herramienta_id` FK, `nivel`, `compartido` (calculada) | PK (`empleado_id`, `herramienta_id`); `nivel` en la lista de seis | Igual |
| `areas` | `area` PK, `responsabilidad` | Cinco fijas | Solo `UPDATE (responsabilidad)`. Un trigger audita cada cambio |
| `herramientas` | `herramienta_id` PK (identidad), `nombre`, `tipo`, `es_personal` nulo, `riesgo` nulo | `nombre` UNIQUE; que no se repita con otras mayúsculas lo comprueba la API. `tipo` en la lista de cinco | `INSERT` sin elegir el id y `UPDATE (tipo, es_personal, riesgo)`. El nombre no cambia: `v_matriz_accesos` las busca por nombre. Sin `DELETE`. Un trigger audita cada cambio |
| `etapas_proceso` | `etapa` PK (1 a 9), `nombre`, `participa_cliente` | Nueve fijas | Solo `UPDATE (nombre, participa_cliente)`. Un trigger audita cada cambio |
| `etapa_responsables` | `etapa` FK, `empleado_id` FK, `via_grupo` | PK (`etapa`, `empleado_id`) | Solo `INSERT` y `DELETE`. Sin trigger |

Las cinco tablas sin trigger no lo llevan porque `fn_auditar` copiaría datos del personal a `auditoria`, que no se puede borrar. La API registra un evento por acción, con el código de la persona y las secciones que cambiaron, sin sus valores. Conservación: mientras exista el registro ([DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §6.6). `empleados`, `vendedores` y `usuarios` son tablas separadas. `usuarios.empleado_id` existe en la base (FK nula a `empleados`), pero la aplicación no lo usa. La vista `v_empleados` calcula la antigüedad con el año 2026 fijo y no se usa: la API calcula la suya.

### Diagnóstico

Tablas de v3 con lo que encontró el diagnóstico. Desde v13 gerencia las consulta en *Diagnóstico*; antes no salían por la interfaz. Solo las lee gerencia.

| Tabla | Columnas clave | Restricciones | Acceso (solo gerencia) |
|---|---|---|---|
| `calidad_datos` | `calidad_id` PK (identidad), `regla` (`D-1` a `D-16`), `tabla`, `registro_id` nulo, `detalle`, `creado_en`; desde v13, `resuelto_en`, `resuelto_por` FK a `usuarios` y `nota_resolucion`, nulos | `calidad_resuelta`: los tres últimos nulos (pendiente), o los tres con valor y la nota de 5 a 300 caracteres (resuelto). `registro_id` no es una llave foránea: puede nombrar un registro que ya no existe | `SELECT` y `UPDATE` de esas tres columnas. La base impide a la API agregar o borrar problemas y cambiar las columnas originales. Sin trigger de auditoría |
| `testimonios` | `testimonio_id` PK (`TES-##`), `empleado_id` FK, `fecha`, `tema`, `evidencias_relacionadas` (lista de códigos del expediente) | Una entrevista por persona | Solo `SELECT`: la base impide a la API agregarlas, cambiarlas o borrarlas |

Son 46 problemas y 9 entrevistas, fijos: nada agrega más. `calidad_datos` no lleva el trigger `fn_auditar` porque copiaría el detalle y la nota a `auditoria`, que no se puede borrar, y algunos detalles dicen qué hace una persona con nombre. La API registra un evento por acción, con el número del problema, la regla y si quedó resuelto, sin esos textos. La nota vive solo en `calidad_datos`: al deshacer, se borra. Un respaldo hecho antes la conserva. Conservación de las entrevistas: sin plazo definido ([TD-01] de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §13).

### Negocio, IA y analítica

| Tabla | Columnas clave | Restricciones | Acceso |
|---|---|---|---|
| `campanas` | `campana_id` PK (CMP-##), `nombre`, `canal`, `tipo`, fechas, `inversion_cop`, métricas del CSV | `inversion_cop >= 0` | Lectura: gerencia y `/api/kpi` (agregado). Escritura: gerencia desde `/gerencia/campanas` (v7), solo campañas propias; las del expediente y sus métricas no se editan |
| `reglas_precio` | `id` (`regla_id`), `tipo` (`segmento`, `oferta`, `margen_minimo`, `volumen`), `segmento` nulo, `sku` nulo, `subtotal_minimo_cop` (v8) nulo, `porcentaje`, `vigente_desde`, `vigente_hasta`, `activo`, auditoría | `porcentaje` entre 0 y 100. v8: `reglas_precio_tipo_check` admite `volumen`; `reglas_precio_volumen_check` exige en `volumen` un `subtotal_minimo_cop` mayor que 0 sin segmento ni SKU, y lo deja nulo en los demás tipos. Índice único parcial `reglas_precio_tramo_activo` sobre `subtotal_minimo_cop` donde `tipo = 'volumen'` y `activo`: un solo tramo activo por valor. La función `precio_minimo()` no cambia | Lectura: sistema y gerencia. Escritura: **solo gerencia** (SEC-02); la regla `margen_minimo` no se edita desde la interfaz |
| `conocimiento` | `id`, `pregunta`, `respuesta`, `version`, `activo` | — | Lectura: sistema (Gemini). Escritura: gerencia desde `/gerencia/conocimiento` (v7); `data/conocimiento.csv` solo carga las primeras |
| `festivos` | `fecha` PK, `nombre` | Un festivo por fecha. Que solo se creen, cambien o borren fechas desde mañana lo exige la API, no la base | Lectura: sistema (horario del agente e indicador de horas hábiles) y gerencia. Escritura: gerencia desde `/gerencia/listas` (v11); un trigger audita cada cambio. La carga inicial trae los de julio a diciembre de 2026 |
| `prompts` | `id`, `nombre`, `version`, `texto`, `activo` | UNIQUE (`nombre`, `version`) | **Vacía y sin uso:** nada la lee ni la llena. Las instrucciones de la IA de la bandeja están en un archivo versionado, `app/ia/prompts/borrador_v1.md`, que la API lee cada vez que pide un borrador (NEG-06) y que gerencia ve en *Preguntas de la IA*. `carsystem_api` solo tiene SELECT: la base le impide escribir en ella |
| `usuarios` | `id`, `usuario` UNIQUE, `hash_contrasena`, `rol` (asesor/gerencia), `activo`, `intentos_fallidos`, `bloqueado_hasta`, auditoría | `rol` en la lista | Solo gerencia. **El hash nunca sale por la API** |
| `sesiones` | `id` (token aleatorio, guardado como hash), `usuario_id` FK, `creada_en`, `expira_en` | — | Solo el sistema |
| `auditoria` | `id`, `usuario_id` nulo, `accion`, `tabla`, `registro_id`, `antes` JSON, `despues` JSON, `creado_en` | Solo `INSERT` (sin endpoints de edición ni borrado) | Lectura: gerencia |
| `meta` | `clave` PK, `valor` | — | Sistema |
| `imagenes` (v6) | `imagen_id` PK, `entidad`, `entidad_id`, `llave_s3` UNIQUE, `tipo_contenido`, `bytes`, `estado` (pendiente/activa/rechazada), `subida_por` FK, `creada_en` | `entidad` en `productos`, `solicitudes`; JPG, PNG o WebP; `bytes` de 1 a 5 MB | Fotos de productos: lectura pública. De solicitudes: asesor y gerencia. Borrado: gerencia. Los archivos están en S3 ([ADR-008](../architecture/decisions/ADR-008-fotos-s3.md)) |
| `eventos_limite` (v5) | `eventos_limite_id` PK, `clave`, `creado_en` | Índice (`clave`, `creado_en`). `clave` es el límite y a quién se le cuenta: `login:`, `olvide:`, `restablecer:`, `sol:` y `ped:` con la IP; `pedido24h:` con la conexión (BR-20); `contrasena:` con el `usuario_id`. La IP es un dato personal (Ley 1581) | Solo el sistema: `carsystem_api` tiene SELECT, INSERT y DELETE, sin UPDATE. **Conservación:** 25 horas para todas las claves; la ventana más larga es de 24 horas. Las borra el ciclo de seguimiento cada 10 minutos (`seguridad.borrar_eventos_vencidos`), aunque Make no esté configurado. Los respaldos anteriores al borrado las conservan |
| `pedidos` (v14) | `solicitud_id` PK y FK, `entrega`, `telefono` nulo, `municipio` nulo, `direccion` nulo, `notas` nulo, `total_cop`, `nombres_productos`, `autoriza_datos_en`, `creado_en`, `reservado_hasta`, `confirmado_en` y `confirmado_por` FK nulos a la vez, `datos_borrados_en` nulo | `entrega` en `recoger`, `domicilio`; `telefono` de 10 dígitos que empieza por 3 o por 60; `municipio` entre los 5 de BR-17; `direccion` hasta 160; `notas` hasta 300; `total_cop` > 0; `nombres_productos` es un objeto jsonb no vacío `{sku: nombre}` (BR-21). Mientras `datos_borrados_en` sea nulo, `telefono` es obligatorio y, con `domicilio`, también `municipio` y `direccion` (no en blanco). Si `datos_borrados_en` tiene valor, `telefono`, `municipio`, `direccion` y `notas` deben ser nulos (`pedidos_borrado_sin_datos`): la fila no puede quedar marcada como borrada con los datos puestos | Solo la PK. Acceso: RLS con política `api`; `carsystem_api` tiene SELECT, INSERT y UPDATE, sin DELETE. **Sin trigger `fn_auditar`**: copia la fila completa a una tabla que no se puede borrar y esta tabla guarda teléfono y dirección (Ley 1581). Retención de los datos personales (PD-04): se borran 30 días después de cerrar la solicitud; un pedido sobre una solicitud que nunca se cierra los conserva. Lo hace el ciclo de seguimiento (`pedidos.borrar_datos_vencidos`): `NULL` en los cuatro campos (`nombres_productos` no es un dato personal y se queda) y `datos_borrados_en`, más un evento `borrar_datos_pedido` sin datos ni usuario en la misma transacción; los respaldos anteriores al borrado conservan el dato, por diseño ([diseño](pedido-web.md)). Las filas de `eventos_limite` las borra el mismo ciclo (ver su fila) |

`disponible_actual` (v14, vista con `security_invoker`): `sku`, `saldo`, `reservado`, `disponible`, todos `integer`. `reservado` suma las cantidades de los pedidos con solicitud en `precio_enviado` que están confirmados o cuya `reservado_hasta` no ha pasado; `disponible = max(saldo - reservado, 0)` (BR-12). `saldo_actual` no cambia. Lectura: `carsystem_api` (SELECT).

### Histórico (solo lectura, para líneas base)

`hist_cotizaciones`, `hist_ventas`, `hist_interacciones`, `hist_pqr`, `hist_publicaciones`: copia directa de los CSV, columnas idénticas, cargadas con `encoding="utf-8-sig"`. **Acceso:** solo lectura del sistema para `/api/kpi` y de gerencia; `hist_pqr` también la lee el asesor, en la página PQR, y gerencia ve `hist_publicaciones` en *Marketing*. `carsystem_api` solo tiene SELECT en las cinco: la base misma impide que la API cambie la línea base. Los datos personales de `hist_*` (nombres de contacto, teléfonos) **no se cargan** [S].

## Comprobación de carga (aceptación de T-04)

| Tabla | Filas esperadas |
|---|---|
| `productos` | 12 o más (mínimo desde v9: gerencia agrega productos) |
| `existencias` | 12 o más (saldo total 127 en la carga inicial) |
| `clientes` | 12 o más (gerencia crea clientes) |
| `campanas` | 5 |
| `hist_cotizaciones` | 96 |
| `hist_ventas` | 44 |
| `hist_interacciones` | 204 |
| `hist_pqr` | 10 |
| `hist_publicaciones` | 22 |
