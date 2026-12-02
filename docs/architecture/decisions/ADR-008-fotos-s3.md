# ADR-008 · Fotos de productos y solicitudes con subida directa a S3

**Estado:** Aprobado por el dueño en la conversación del 2026-12-02 (alcance, visibilidad, tabla `imagenes`, API, `boto3` y Terraform); registro de aprobación firmado (K088) pendiente del dueño · **Fecha:** 2026-12-02 · **Aplica:** [diseño de AWS § 5.7](../2026-12-01-aws-architecture-design.md) · **Cambia:** su alcance y su tabla de permisos

## Decisión
1. **Solo `productos` y `solicitudes`**, hasta 5 fotos cada uno y 5 MB por foto. Las fotos de `usuarios`, `vendedores` y `clientes` (datos personales) quedan fuera; agregarlas exige otra migración.
2. **Las fotos de productos son públicas en el catálogo.** El diseño las limitaba a usuarios con sesión, pero el catálogo es público. El bucket sigue privado: se leen con URL prefirmadas de 15 minutos.

   | Registro | Ver | Subir | Borrar |
   |---|---|---|---|
   | `productos` | público | gerencia | gerencia |
   | `solicitudes` | asesor, gerencia | asesor, gerencia | gerencia |
3. **Subida:** la API firma un `PUT` de 5 minutos con tipo y tamaño fijos hacia `pendientes/`; el navegador sube a S3; la API comprueba tamaño, tipo y firma del archivo, y lo copia a `imagenes/`. La copia exige el mismo ETag que se comprobó, porque la URL de subida sigue viva unos minutos.
4. **La interfaz reduce la foto** a 1600 px y la recodifica como JPG antes de subirla: las del celular suelen pasar de 5 MB y traen la ubicación (EXIF). Es una ayuda de la interfaz, no un control: quien llame a la API directamente puede subir una foto con EXIF.
5. **Tabla `imagenes`** (migración v6, solo agrega), con auditoría por trigger y RLS. La aplicación exige la versión de esquema 6.
6. **Solicitudes cerradas:** no admiten fotos nuevas, pero una subida que ya estaba en curso al cerrar puede terminar. Gerencia ve y elimina las que tengan en *Bandeja* → *Cerradas* → *Ver fotos*. No se borran solas: un plazo de conservación es decisión del dueño. La pantalla solo se las ofrece a gerencia; un asesor conserva en la API la lectura de la tabla de permisos.
7. **Subidas abandonadas:** cada petición de subida borra, después de responder, hasta 10 fotos que llevan más de 24 horas sin publicarse, con sus archivos. Cuenta toda fila que no esté `activa`: si alguien oculta una foto cambiando su `estado` directo en la base, el archivo se borra y no se puede recuperar.
8. **Sin `IMAGENES_BUCKET` la aplicación funciona sin fotos.**

## Consecuencias
- **`http_put_response_hop_limit` pasa de 1 a 2.** La API corre en un contenedor con red *bridge* y, con 1 salto, no recibe las credenciales del rol para firmar. Efecto: quien ejecute código en la API puede obtener las credenciales del rol de la instancia. IMDSv2 sigue obligatorio. Ese rol permite:
  - leer `/carsystem/prod/app/*` (valores que el contenedor ya tiene como variables), la imagen de ECR y escribir logs;
  - por `AmazonSSMManagedInstanceCore`, **leer cualquier otro parámetro de SSM de la cuenta en esa región** (`ssm:GetParameter` y `ssm:GetParameters` sobre `*`), también los de otros proyectos, y usar los canales del agente de SSM. Los cifrados con una clave KMS propia siguen protegidos por esa clave.

  Lo que sigue fuera de alcance es `/carsystem/prod/admin*` (clave del dueño de la base), por la negación explícita `NegarAdmin`. Pendiente de evaluar: extender esa negación a todo lo que no sea `/carsystem/prod/app/*`, después de comprobar que el agente de SSM no necesita otros parámetros.
- El rol recibe también `s3:ListBucket` sobre este bucket: sin él, S3 responde 403 en lugar de 404 cuando el archivo aún no se subió.
- La CSP de la API y la de CloudFront incluyen el origen del bucket (`tests/test_infra.py` las compara).
- El respaldo (`scripts/respaldo.py`) guarda las filas de `imagenes`, no los archivos de S3.
- `docker-compose.yml`: la CSP de `frontend/nginx.conf` no incluye ningún bucket; con contenedores locales no hay fotos.

## Dependencias (GOV-PRIN-005)
| Paquete | Versión | Licencia | Motivo |
|---|---|---|---|
| boto3 (con botocore, s3transfer, jmespath, python-dateutil, six, urllib3) | 1.44.17 | Apache 2.0 | Firmar URL de S3 y usar el rol del servidor con renovación de credenciales. Firmar a mano con `httpx` duplicaría código de seguridad |

Costo: S3 se cobra por uso (almacenamiento y peticiones). El tráfico entre los servidores y S3 usa el endpoint de gateway, gratuito.
