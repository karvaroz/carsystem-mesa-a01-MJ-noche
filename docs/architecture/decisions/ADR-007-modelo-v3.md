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
