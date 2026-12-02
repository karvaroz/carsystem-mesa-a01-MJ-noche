# ADR-007 · Modelo de datos "carsystem v3" como fuente de verdad

**Estado:** Aprobado por el dueño en la conversación del 2026-12-01 ("Approve all"); registro de aprobación firmado pendiente del dueño. Valores por defecto aplicados: P-1 (a), P-2 sí. Renumerado de ADR-006 a ADR-007: el número 006 lo usa el ADR de AWS · **Fecha:** 2026-12-01 · **Reemplaza en parte:** ADR-005 (esquema propio de la aplicación) · **Mantiene:** ADR-005 (la API es la única que abre la base; psycopg 3) · **Infraestructura AWS:** ADR-006 (RDS PostgreSQL 17 en us-east-2 con Terraform), no este ADR

## Contexto
- El proyecto Supabase (us-west-2) ya tiene un esquema `carsystem` con `meta.version_esquema = '3'`, cargado el 2026-12-02T01:40Z, que **no creó el código del repositorio**. Ninguna sesión de agente lo creó y no hay DDL, cargador ni documento de diseño en el repo (origen: **desconocido**, pregunta P-0).
- Exportado con `pg_dump` 17 (`db/supabase-v3/`, sin versionar). Se restaura sin errores en PostgreSQL 17 sin extensiones de Supabase, con los mismos conteos por tabla.
- v3 tiene 35 tablas y 10 vistas, y reglas en la base:
  - triggers de auditoría (`fn_auditar`, que lee el usuario de `carsystem.usuario_id`);
  - auditoría inmutable;
  - precio no menor al mínimo (`precio_minimo`, regla `margen_minimo`);
  - saldo no negativo con `FOR UPDATE`;
  - reloj de solicitudes (horas reales e inmutables);
  - recordatorio solo con autorización;
  - políticas RLS para un rol `carsystem_api`.
- El dueño decidió (2026-12-01):
  1. v3 es la fuente de verdad y **se adapta la aplicación**;
  2. la base se migra a AWS con todo lo que tiene v3 (destino definido en ADR-006: RDS PostgreSQL 17).
- La aplicación en `main` (ccac4dc, con el agente de WhatsApp) usa otro modelo. Su propia "versión 3" es otra cosa: las columnas del agente.
- Diferencias medidas columna por columna:
  - llaves `*_id` en lugar de `id`;
  - `boolean` en lugar de 0/1;
  - `timestamptz`/`date` en lugar de texto ISO;
  - dinero en `integer`;
  - nombres: `productos.nombre` (antes `producto`), `compatibilidades.marca_vehiculo` (antes `marca`), `saldo_actual.saldo` (antes `unidades`);
  - en v3 no existen `restablecimientos`, `usuarios.correo`, `sesiones.csrf`, varias columnas de `solicitudes` (`origen`, `motivo_bandeja`, `datos_faltantes`, `automatica`, `actualizado_por`) ni las tablas y columnas del agente (`vendedores`, `mensajes_whatsapp`, `solicitudes.codigo`, …).

## Decisión propuesta
1. **v3 es el modelo.** Lo que la aplicación necesita y v3 no tiene se agrega como **v4**:
   - una migración SQL versionada, solo aditiva e idempotente, en `db/migraciones/`;
   - columnas nuevas opcionales o con valor por defecto, y tablas nuevas;
   - nunca se renombra ni se borra nada de v3.
   - Las tablas nuevas siguen las convenciones de v3: llave `*_id`, `boolean`, `timestamptz`, política RLS para `carsystem_api` y trigger de auditoría donde aplique.
2. **La aplicación (incluido el agente) se reescribe contra v3:**
   - nombres de columnas y llaves;
   - `true/false` en SQL;
   - `RETURNING <tabla>_id`.
   - Para no cambiar el contrato JSON de la API ni la interfaz, `conexion.py` convierte al leer:
     - `timestamptz` → texto `AAAA-MM-DDTHH:MM:SSZ` (UTC);
     - `date` → `AAAA-MM-DD`;
     - `numeric` → `float`.
   - Los `boolean` llegan como `bool`, que en JSON es `true/false` en lugar de `1/0`. Se revisa la interfaz.
3. **Auditoría:**
   - las escrituras ya auditadas por triggers de v3 no se auditan otra vez desde Python;
   - `transaccion()` fija `SET LOCAL carsystem.usuario_id` para que el trigger registre quién fue;
   - los eventos sin fila (inicio de sesión, bloqueo, envío de enlace) siguen con `auditar()`.
4. **Reglas de negocio:** las de la base mandan. La API traduce sus errores (`check_violation`) a 409/422 con mensaje claro, en lugar de 500.
5. **Datos iniciales:**
   - el cargador de CSV deja de crear la base;
   - el punto de partida es el respaldo de v3 (`schema.sql` + `datos.sql`) más la migración v4;
   - las pruebas usan una base plantilla restaurada una vez (`CREATE DATABASE … TEMPLATE`), una por prueba.
6. **Rol de la aplicación:**
   - la API se conecta como `carsystem_api` (con LOGIN y contraseña propia), no como dueño;
   - las políticas RLS de v3 ya lo contemplan;
   - la migración v4 la ejecuta el dueño de las tablas, no la API en cada arranque.
7. **AWS:** el destino lo fija ADR-006 (RDS PostgreSQL 17, us-east-2, Terraform). Este ADR solo aporta lo que la base necesita allí:
   - el respaldo de v3 se restaura con `pg_restore` y luego se aplica v4;
   - hay que crear antes el rol `carsystem_api`;
   - las políticas RLS de v3 son para ese rol y funcionan igual en RDS. No dependen de Supabase.
8. **Mientras tanto:** la aplicación se niega a crear o migrar tablas sobre un esquema con otro modelo (guardia de la PR #7, elegida por el dueño). Así `main` no puede mezclar modelos en Supabase.

## Preguntas para el dueño
- **P-0:** ¿Quién creó v3 y con qué? Si existe su DDL o su cargador, se reutiliza en lugar del `pg_dump`.
- **P-1 (dinero):** v3 guarda dinero en `integer` (máx. 2.147.483.647). Dos opciones:
  - **(a) recomendada:** la API rechaza con 422 un total que no quepa; con precios reales de repuestos no se alcanza;
  - **(b)** pasar v3 a `bigint`, lo que obliga a recrear las vistas que usan esas columnas.
- **P-2 (agente):** las tablas y columnas del agente (`vendedores`, `mensajes_whatsapp`, `solicitudes.codigo`, …) entran en v4 con las convenciones de v3. ¿De acuerdo?

## Tareas propuestas

| ID | Cambio | Verificación |
|---|---|---|
| T-V3-01 | Guardia: no tocar un esquema con otro modelo (hecha en la PR #7) | Pruebas de la PR #7 |
| T-V3-02 | `db/supabase-v3/schema.sql` versionado (estructura); datos solo si el dueño confirma que son ficticios (lo son según el expediente) | Restauración limpia en PG 17 |
| T-V3-03 | Migración v4 aditiva (tablas y columnas de la app y del agente) | Idempotente: se aplica dos veces sin cambios; RLS y auditoría en tablas nuevas |
| T-V3-04 | `conexion.py`: conversión de tipos al leer, `SET LOCAL carsystem.usuario_id`, errores de la base → 409/422 | Pruebas unitarias |
| T-V3-05 | Reescritura de consultas de `app/` y `scripts/` (incluido el agente) a v3 | Suite completa en verde, incluidas las 22 pruebas del agente |
| T-V3-06 | Pruebas con base plantilla v3+v4; CI igual | CI en verde |
| T-V3-07 | Rol `carsystem_api` con LOGIN para la API; la migración la corre el dueño | La API no puede hacer DDL; RLS activo |
| T-V3-08 | Aplicar v4 en Supabase (escritura en la base desplegada) | Autorización explícita del dueño; respaldo previo |
| T-V3-09 | Carga de v3 + v4 en la RDS de ADR-006 | Aprobación aparte, cuando exista la RDS |

Cambios de esquema y de contrato de datos: requieren aprobación explícita (GOV-AUTH-008). No se elimina nada de v3.

## Implementación (2026-12-01, rama feat/app-sobre-v3)

- **Archivos:**
  - `db/v3/schema.sql`, `datos.sql` y `permisos.sql` son la exportación de Supabase. Los datos van como INSERT y los permisos se leyeron aparte, porque `pg_dump --no-privileges` no los incluye.
  - `db/migraciones/v4.sql` es la migración aditiva.
  - `app/db/conexion.py:preparar_base` crea v3 en una base vacía y aplica v4. Lo usan `python -m app.db.cargar` (dueño de las tablas, `DATABASE_URL_ADMIN`) y las pruebas.
  - `app/db/schema.sql`, el modelo anterior, se elimina.
- **Arranque:** la API ya no crea ni migra tablas al arrancar. Solo comprueba que la base esté en la versión 4.
- **Pruebas:** toda la suite corre como `carsystem_api`, con los permisos de v3 + v4, sobre una copia por prueba de una base plantilla.
- **Permisos nuevos en v4:**
  - `EXECUTE` en `registrar_evento`, para los eventos sin fila. La API no inserta en `auditoria` y no puede imitar una fila de trigger;
  - `DELETE` en `solicitud_items`, porque el agente quita productos del carrito;
  - `SELECT, INSERT, UPDATE` en las tablas nuevas.
- **Auditoría:** se conservan las dos.
  - Los triggers de v3 registran los cambios de fila, con el usuario tomado de `SET LOCAL carsystem.usuario_id`.
  - La API sigue registrando el evento de negocio (`cierre_ganada`, `cambiar_precio`, …), que las pruebas y el tablero de gerencia usan. Lo hace con la función `registrar_evento` (SECURITY DEFINER), que rechaza las acciones INSERT/UPDATE/DELETE.
  - Esto reemplaza la idea inicial de no auditar dos veces.
- **Contrato de la API sin cambios** (prueba `tests/test_contrato.py`):
  - `boolean` llega como 0/1;
  - las fechas llegan como texto ISO UTC;
  - `id` es un alias de `*_id`;
  - `producto` es un alias de `nombre`;
  - las vigencias de las reglas llegan como `AAAA-MM-DD`;
  - la regla `margen_minimo` no aparece en la pantalla de precios.
- **Errores:**
  - las reglas de la base (`check_violation`) responden 409;
  - un total que no cabe en `integer` responde 422 (P-1 a).
- **Diferencia de datos, decidida por el dueño el 2026-12-01: se mantiene v3.** v3 marca FI-601 (Renault Logan, Sandero, Duster) con `requiere_asesor = true`. El `compatibilidades.csv` de la app lo tenía en `false`.
  - Con v3, esas solicitudes van a la bandeja en lugar de recibir precio automático.
  - Las pruebas del agente fijan `false` como precondición.

### Cambios tras la revisión independiente (2026-12-01)

**Bloqueantes:**
- **B1:** una referencia repetida ya no da error 500.
  - En una solicitud, las líneas iguales se suman.
  - En un cierre con venta cruzada de una referencia ya cotizada, se suma a su línea y conserva el precio cotizado, porque v3 exige `UNIQUE (solicitud_id, sku)`.
- **B2:** el estado de la conversación de WhatsApp pasó a la tabla `conversaciones_whatsapp` (v4), sin trigger de auditoría. Incluye el número, los resúmenes de la IA, los montos oficiales y el vendedor.
  - Así no se copian datos personales a la auditoría inmutable, y cada turno del agente no la llena de filas.
  - `solicitudes` solo gana `codigo`.
  - No se modificó v3.
  - `mensaje_cliente` sí queda en la auditoría por el diseño de v3; decisión pendiente del dueño.

**No bloqueantes:**
- **N1:** `scripts/crear_usuario.py` ya no migra la base.
- **N2:** se restaura un respaldo anterior a v4. Las columnas nuevas toman su valor por defecto y la versión queda en 4.
- **N3:** el piso de precio de Python sale de la misma regla `margen_minimo` que usa la base. Los mensajes de los triggers no muestran montos.
- **N4:** `vigente_hasta` es exclusivo: "hasta el 31" se guarda como el 1 a las 00:00 UTC. Una oferta de un solo día funciona y la API devuelve las fechas igual que antes.
- **N5:** la regla `margen_minimo` no se edita desde la pantalla de precios.
- **N6:** se agregó `registrar_evento`, descrito arriba.
- **N7:** cada migración se aplica una sola vez, por número de versión, con `lock_timeout = 5s`.
- **N8:**
  - una venta ganada con motivo responde 422;
  - un cierre que no cabe en `integer` responde 422;
  - el consecutivo de clientes nuevos ya no se repite después de 99 (C101–C999).

**Sin verificar:** si `session_replication_role` funciona en Supabase y RDS. Solo se usa al crear v3 en una base vacía y al restaurar.

**Segunda revisión:**
- **R1:** en el agente, el bloqueo de la cotización y la lectura del estado de la conversación van en sentencias separadas.
  - Así, quien esperó el bloqueo lee el estado ya confirmado.
  - El primer vínculo de un número es condicional (`WHERE wa_id IS NULL`).
  - La prueba `test_dos_numeros_a_la_vez_no_se_quitan_la_cotizacion` lo cubre.
- **R2:** v4 se corrigió en su lugar porque ninguna base ha aplicado la primera versión: ni Supabase (T-V3-08 sin hacer) ni RDS. Las bases locales de prueba que la aplicaron se eliminaron. Desde aquí, cualquier cambio va en una migración v5.
- **N3:** los mensajes de los triggers se reconocen por su inicio exacto y solo si no hay `constraint_name`.
- **N4:** una vigencia final anterior a la inicial, o ya terminada, responde 422.
- **N6:** `registrar_evento` compara con `upper(btrim(...))`.

**Decisión del dueño (2026-12-01):** FI-601 para Renault (Logan, Sandero, Duster) mantiene `requiere_asesor = true`, como en v3.
- Esas solicitudes van a la bandeja para que un asesor confirme la compatibilidad.
- `data/compatibilidades.csv` ya no se carga en la base; queda como referencia histórica.
- La prueba `test_fi601_renault_va_a_la_bandeja` fija este comportamiento.

## T-V3-08 aplicada en Supabase (2026-12-01, autorizada por el dueño)

**Respaldos previos:** `pg_dump -Fc` del esquema `carsystem` y la exportación JSON de `scripts.respaldo`.
- Se guardan fuera del repositorio, en la carpeta `respaldos/`, que está ignorada.
- El `pg_dump` se restauró en una base local para comprobarlo: 35 tablas, versión 3.

**Migración:** `python -m app.db.cargar` con el usuario dueño, `postgres`, por el pooler de sesión.
- La versión pasó de 3 a 4.
- Quedaron 39 tablas: las 4 nuevas tienen RLS y la política `api`.
- `registrar_evento` es ejecutable por `carsystem_api`, que no puede insertar en `auditoria` directamente.
- `anon` y `authenticated` no tienen permisos.

**Datos que agregó la aplicación:**
- reglas Taller 5 % y `margen_minimo` 20 %, vigentes desde 2026-01-01;
- 3 preguntas en `conocimiento`;
- las cifras de embudo de CMP-01 a CMP-05;
- la campaña CMP-06.

**Sin cambios:** las filas de v3 (productos 12, clientes 12, `hist_interacciones` 204…) y la auditoría previa (36 filas). Hay 2 filas nuevas en la auditoría, que registró el trigger de v3 al insertar las reglas.

**Data API de Supabase:** con la clave publicable, el esquema `carsystem` responde PGRST106 («Invalid schema»), y `public` no tiene tablas.

**Pendiente:** dar LOGIN con contraseña a `carsystem_api` y configurar `DATABASE_URL` con ese rol cuando se publique la rama.
