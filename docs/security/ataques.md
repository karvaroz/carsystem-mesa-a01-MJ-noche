# Ataques al MVP publicado

**Resultado (2026-12-03):** el sitio publicado resistió los 14 ataques web. La batería de la base de datos resistió 33 de 33 en Supabase el 2026-12-01.

Este documento es evidencia del criterio «Seguridad y nube»: cada ataque intenta romper un control concreto. Los ataques de manipulación a la IA (Gemini) van aparte, en [pruebas-ia.md](../pruebas-ia.md).

## 1. Ataques web contra la URL publicada

Se corrieron con [ataques-web.sh](ataques-web.sh) contra la URL de AWS (ver [despliegue.md](../despliegue.md)), sin iniciar sesión. Todo lo que envía es inválido y debe rechazarse; no crea datos.

| ID | Ataque | Resultado |
|---|---|---|
| F-01 | Entrar por HTTP sin cifrar | ✅ 301 a HTTPS |
| F-02 | Encabezados de seguridad | ✅ CSP, HSTS de un año, `Permissions-Policy` y `Cross-Origin-Opener-Policy` activos. ⚠️ La CSP permite `script-src 'unsafe-inline'`, que la exportación estática de Next.js necesita |
| F-03 | Datos personales o caché en la API | ✅ `/api/kpi/publico` y `/api/auth/yo` responden 401 sin sesión, con `no-store`. No aparecen nombres ni correos. La API ya no anuncia `server: uvicorn` |
| F-04 | Archivos expuestos (`.env`, `.git`, mapas de código, `terraform.tfstate`, `openapi.json`, `/api/docs`) | ✅ 404 en todos. Solo responde `/api/salud` (`{"ok":true}`) |
| F-05 | Leer 13 rutas protegidas sin sesión (bandeja, usuarios, clientes, auditoría, RFM, resultados, campañas, conocimiento, reglas, productos, margen, imágenes) | ✅ 401 en todas |
| F-06 | Escribir sin sesión (precio, usuarios, cierre, reglas, subir y borrar imágenes) | ✅ 401 antes de validar el cuerpo |
| F-07 | CORS desde un sitio ajeno | ✅ Sin `Access-Control-Allow-Origin`. La interfaz usa además doble envío de token CSRF |
| F-08 | Inyección SQL en el catálogo (`' OR '1'='1`, `pg_sleep(5)`, `UNION SELECT hash_contrasena`) | ✅ Sin error ni demora. Los parámetros numéricos se validan (422) |
| F-09 | XSS reflejado en la API y en `?c=` | ✅ No se refleja |
| F-10 | JSON roto y cuerpo de 3 MB | ✅ 422 genérico, sin trazas ni SQL. El cuerpo de 3 MB se rechaza con **413** |
| F-11 | Solicitud sin consentimiento (Ley 1581), cantidad negativa y `precio_unitario` inyectado | ✅ 422 en los tres. Se rechazan los campos que no existen |
| F-12 | Límite de peticiones | ✅ Ver nota abajo |
| F-13 | Listar el bucket de imágenes | ✅ 403 AccessDenied |
| F-14 | Método TRACE | ✅ 405 |

**Nota sobre F-12.** Los 25 envíos inválidos seguidos reciben 422 y ninguno 429. Es lo esperado: el límite se aplica después de validar los datos (`app/api/solicitudes.py`), así que una petición inválida se rechaza sin tocar la base y no gasta el cupo. Para probar el límite sin crear datos se usó el inicio de sesión (10 intentos por minuto por IP): con 12 intentos seguidos de un usuario que no existe, los primeros 10 dieron 401 y los 2 siguientes **429**.

### Qué cambió desde la primera corrida

La primera corrida encontró cinco puntos débiles. Cuatro se corrigieron en el código desplegado:

| Hallazgo | Antes | Ahora |
|---|---|---|
| Faltaban `Permissions-Policy` y `Cross-Origin-Opener-Policy` | Ausentes | Activos en la interfaz y en la API |
| `/api/docs` (Swagger) respondía 200 | Expuesto | 404 en producción |
| La API se anunciaba como `server: uvicorn` | Visible | Oculto |
| Un cuerpo de 3 MB se procesaba entero | Aceptado | 413 |
| Sin límite de peticiones visible | Sin 429 | Límite activo (nota F-12) |

Queda aceptado: `script-src 'unsafe-inline'` en la CSP.

### Cómo repetirlo

```
bash docs/security/ataques-web.sh https://<dominio-del-mvp>
```

Tarda unos dos minutos. Cada línea es `ID | ataque | resultado`.

## 2. Ataques a la base de datos

Se corrió una batería de 31 ataques dentro de la base, más 5 desde fuera. Cada ataque corre en una transacción que siempre se deshace, así que no cambia datos. Prueba cuatro perfiles: anónimo en Internet, API comprometida, dueño de la base y usuario interno.

- **Resultado:** 26 de 33 resistidos con la versión 2 del esquema y **33 de 33 con la versión 3**, en Supabase el 2026-12-01.
- **Producción:** RDS recibió ese mismo modelo v3, con sus permisos ([ADR-007](../architecture/decisions/ADR-007-modelo-v3.md)). La batería no se ha vuelto a correr en RDS.
- **Detalle y SQL:** en el repositorio del análisis, [ataques-base-de-datos.md](https://github.com/karvaroz/bootcamp_carsystem/blob/main/trabajo/docs/seguridad/ataques-base-de-datos.md) y [ataques.sql](https://github.com/karvaroz/bootcamp_carsystem/blob/main/trabajo/docs/supabase/pruebas/ataques.sql).

Los cuatro que conviene mostrar al jurado:

| ID | Qué demuestra |
|---|---|
| ATK-01 | La llave pública no lee nada |
| ATK-16 | La auditoría no se borra ni con el usuario dueño |
| ATK-19 | Nadie, ni siquiera la API, vende por debajo del costo |
| ATK-21 | El tiempo de respuesta no se puede maquillar (protege el KPI-01) |
