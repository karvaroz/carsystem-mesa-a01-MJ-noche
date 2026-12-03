# Arquitectura en AWS para Carsystem 360 (diseño)

**Estado:** Aprobado por el dueño en la conversación del 2026-12-01 ("Approve design"); el registro de aprobación (K088) lo firma el dueño · **Fecha:** 2026-12-01 · **Decisión asociada:** [ADR-006](decisions/ADR-006-aws-terraform.md) (aprobado 2026-12-01: RDS recibe el modelo v3, [ADR-007](decisions/ADR-007-modelo-v3.md)) · **Playbook:** K078 · **Aprobación de implementación:** ninguna todavía (GOV-AUTH-004)

## 1. Intención

Publicar el MVP en AWS para que el jurado lo use hasta el **12/12/2026** y, con el mismo diseño, presentarlo como la arquitectura de producción de Carsystem. Es un proyecto educativo: se usan servicios gratuitos o de bajo costo siempre que no cambien la forma de la arquitectura de producción.

Pedidos del dueño (conversación del 2026-12-01):
- **Solo AWS** para alojar: sin Vercel, Supabase, Railway ni Render.
- **Frontend separado del backend.**
- Servicios de la lista del dueño: VPC, subredes públicas y privadas, Internet Gateway, NAT Gateway, EC2, Application Load Balancer, EC2 Auto Scaling, RDS, S3, CloudWatch, IAM.
- **Subida de imágenes con URL prefirmada** de S3, vinculadas a servicios y empleados (ver P-1).
- Cuenta en el **plan gratuito** de AWS. Opción elegida: **A, consciente de los créditos** (todos los servicios desplegados, con tamaños mínimos).
- Infraestructura como código con **Terraform**.

## 2. Objetivos, no objetivos y antiobjetivos

**Objetivos**
- Una URL pública con HTTPS que funcione hasta el 12/12/2026.
- Que el diagrama que se presenta sea exactamente lo que está desplegado.
- Subir y ver imágenes sin que la API reciba los archivos ni el bucket sea público.
- Poder destruir y volver a crear todo con un comando (`terraform destroy` / `apply`).

**No objetivos**
- Alta disponibilidad real (RDS en dos zonas, mínimo 2 servidores). Queda documentada como un cambio de variables (sección 9).
- Dominio propio y certificado propio. Se usa `*.cloudfront.net`.
- Cambiar reglas de negocio, el contrato de la API existente o el modelo de autorización.

**Antiobjetivos** (aunque funcione, sería un fracaso)
- Que los créditos se agoten antes del 12/12 y la cuenta quede restringida durante la calificación.
- Exponer la base, el balanceador o el bucket de imágenes directamente a Internet.
- Claves de AWS de larga duración en GitHub, en `.env` o en los servidores.

## 3. Restricciones verificadas (2026-12-01)

| Restricción | Evidencia |
|---|---|
| La cuenta es del **plan gratuito**, con **USD 100 de créditos** que vencen el 2027-06-02 | `aws freetier get-account-plan-state` |
| La cuenta está en una AWS Organization cuya política de control de servicios (SCP) **solo permite servicios regionales en `us-east-2` (Ohio)**. En `us-east-1`, `us-west-2` y `sa-east-1` se niegan EC2, ELB, Auto Scaling, RDS, CloudFormation, SSM y Secrets Manager. S3, CloudFront, IAM, CloudWatch, ECR, Budgets y SNS responden. | Llamadas de solo lectura con la CLI, error `explicit deny in a service control policy` |
| Tipos de instancia del plan gratuito en `us-east-2`: t3.micro, t3.small, t4g.micro, t4g.small, t8i.micro, t8i.small, t9g.micro, t9g.small, c7i-flex.large, m7i-flex.large | `aws ec2 describe-instance-types --filters Name=free-tier-eligible,Values=true` |
| Zonas disponibles: us-east-2a, us-east-2b, us-east-2c. Existe la VPC por defecto (172.31.0.0/16), que no se usa. | `describe-availability-zones`, `describe-vpcs` |
| Terraform v1.17.2 instalado en la máquina de trabajo | `terraform version` |
| Reglas del bootcamp: URL con HTTPS hasta el 12/12, ningún pago obligatorio, la API, las claves y la base nunca van al navegador ni a un sitio estático, `docs/despliegue.md` explica dónde quedó | 2.md |
| TEC-04: crecer por fases con costos razonables | 08-tecnologia-e-infraestructura.md |

**Consecuencia:** todo lo regional se despliega en **us-east-2**. El perfil `default` de la CLI hoy apunta a `us-east-1` y debe cambiarse a `us-east-2` (o fijarse `region` en el proveedor de Terraform).

## 4. Enfoques considerados

| | Qué se despliega | USD/mes (lista) | Elegido |
|---|---|---|---|
| **A. Consciente de los créditos** | Todos los servicios de la lista en 2 zonas; ALB + Auto Scaling 1–2 × t3.micro; **un** NAT Gateway regional; RDS en una zona | ≈ 80 | **Sí** (dueño, 2026-12-01) |
| B. Alta disponibilidad completa | A + RDS en dos zonas + mínimo 2 servidores | ≈ 102 | No: el doble de riesgo de agotar créditos por una protección que el jurado no verá |
| C. Mínimo | CloudFront + un EC2 + RDS, sin ALB, NAT ni Auto Scaling | ≈ 15–20 | No: se presentaría como producción algo que no está desplegado |

A queda parametrizado para pasar a B cambiando variables de Terraform (sección 9).

**Base de datos: RDS PostgreSQL en lugar de Aurora** (dueño, 2026-12-01). Precios de lista en us-east-2: Aurora Serverless v2 cuesta 0,12 USD por ACU-hora. Con el mínimo de 0,5 ACU siempre encendido son ≈ USD 44/mes más almacenamiento (0,10 USD/GB-mes) e I/O, frente a ≈ USD 14 de RDS db.t4g.micro. Con pausa automática sería más barato, pero la primera petición tras la inactividad tarda unos 15 s. (`/api/salud` no consulta la base, `app/main.py:91-93`, así que la revisión de salud no la despertaría.) Aurora provisionado (db.t3.medium, 0,082 USD/h) cuesta ≈ USD 60. Pasar a Aurora más adelante es un cambio de Terraform más una migración de datos.

## 5. Arquitectura

```mermaid
flowchart LR
  U[Navegador del equipo / jurado] -->|HTTPS *.cloudfront.net| CF[CloudFront<br/>función de rutas + encabezados de seguridad]
  CF -->|"/* (OAC)"| SF[(S3 frontend<br/>privado)]
  CF -->|"/api/* (VPC origin, sin caché)"| ALB
  U -.->|"PUT/GET con URL prefirmada"| SM[(S3 imágenes<br/>privado)]
  subgraph VPC 10.20.0.0/16 · us-east-2
    subgraph Públicas[Subredes públicas 2a/2b]
      NAT[NAT Gateway regional]
    end
    subgraph App[Subredes privadas de aplicación 2a/2b]
      ALB[ALB interno]
      ASG[Auto Scaling 1–2 × t3.micro<br/>Docker: FastAPI]
    end
    subgraph Datos[Subredes privadas de datos 2a/2b]
      RDS[(RDS PostgreSQL 17<br/>db.t4g.micro, una zona)]
    end
    IGW[Internet Gateway]
    S3EP[Endpoint de gateway S3]
  end
  ALB --> ASG
  ASG -->|5432 TLS| RDS
  ASG --> S3EP --> SM
  ASG --> NAT --> IGW --> EXT[Gemini · Make · ECR · SSM · CloudWatch]
  CW[CloudWatch: logs, métricas, alarmas] -.- ASG
  CW -.- RDS
  CW -.- ALB
```

### 5.1 Red (VPC)
- VPC nueva `10.20.0.0/16` en us-east-2, dos zonas (2a, 2b). No se usa la VPC por defecto.
- **Subredes públicas** (/24 por zona): solo el NAT Gateway. Tabla de rutas `0.0.0.0/0 → Internet Gateway`.
- **Subredes privadas de aplicación** (/24 por zona): ALB interno y servidores EC2. Ruta `0.0.0.0/0 → NAT Gateway`.
- **Subredes privadas de datos** (/24 por zona): RDS. Sin ruta a Internet.
- **Internet Gateway:** necesario para el NAT y requisito de CloudFront VPC origins.
- **NAT Gateway regional** (uno solo para la VPC). Los precios de us-east-2 lo listan como `RegionalNatGateway`. Da salida a Internet a los servidores para Gemini, Make, ECR, SSM y CloudWatch Logs. Cuántas IP públicas usa por zona: **sin verificar**; el costo de la tabla 10 supone 1–2.
- **Endpoint de gateway para S3** (gratuito) en las tablas de las subredes privadas: el tráfico de la API a S3 no pasa por el NAT.

### 5.2 Frontend (separado del backend)
- `frontend/out/` (Next.js exportado, `trailingSlash: true`) se sube a un **bucket S3 privado** (`carsystem-frontend-<sufijo>`), con bloqueo de acceso público y cifrado SSE-S3.
- **CloudFront** lo sirve con **Origin Access Control**; solo la distribución puede leer el bucket.
- **CloudFront Function** en `viewer-request`: si la ruta termina en `/`, agrega `index.html` (p. ej. `/login/` → `/login/index.html`). Sin esto, las rutas del export no cargan desde S3.
- No hay página de error personalizada: CloudFront la aplica a toda la distribución y ocultaría los errores JSON de la API; las páginas estáticas inexistentes reciben el 404 de S3.
- El contenedor nginx de `docker-compose.yml` sigue para el uso local; en AWS lo reemplazan S3 + CloudFront.

### 5.3 Mismo origen para la API
- Comportamiento `/api/*` de CloudFront hacia el ALB con **CloudFront VPC origin**: el ALB es **interno** y no tiene IP pública. Nadie puede saltarse CloudFront.
- Caché desactivada (`CachingDisabled`), política de petición `AllViewerExceptHostHeader` (pasa cookies, encabezados y query), todos los métodos HTTP.
- Como el navegador ve un solo origen, **la cookie de sesión y el token CSRF funcionan igual que hoy** (ADR-004): no hace falta CORS para la API.
- CloudFront → ALB va por HTTP 80 dentro de la red de AWS, porque un certificado para el ALB requiere dominio propio. El tramo navegador → CloudFront es HTTPS. Riesgo residual aceptado para el MVP; con dominio propio se agrega certificado ACM y HTTPS hasta el ALB.

### 5.4 Encabezados de seguridad (cambio necesario)
Hoy la CSP y los demás encabezados los pone **FastAPI** (`app/main.py`). En AWS, el HTML lo entrega S3 a través de CloudFront, **sin pasar por FastAPI**, así que esas páginas quedarían sin CSP.
- Se agrega una **política de encabezados de respuesta de CloudFront** con la misma CSP de `app/main.py`, HSTS, `X-Content-Type-Options`, `Referrer-Policy` y `frame-ancestors 'none'`.
- La CSP debe permitir el bucket de imágenes: `img-src 'self' data: https://<bucket-imagenes>.s3.us-east-2.amazonaws.com` y `connect-src 'self' https://<bucket-imagenes>.s3.us-east-2.amazonaws.com` (la subida va directo a S3). Lo mismo en la CSP de `app/main.py` para mantener una sola política.

### 5.5 Backend (EC2 + ALB + Auto Scaling)
- **Imagen Docker** del backend (el `Dockerfile` actual) publicada en **ECR** (us-east-2), etiquetada con el SHA del commit.
- **Launch template:** Amazon Linux 2023 x86_64, **t3.micro** (plan gratuito, la misma arquitectura que las imágenes que construye CI), disco gp3 de 8 GB cifrado, **IMDSv2 obligatorio**, sin par de claves SSH. El `user_data` instala Docker, lee los parámetros de SSM, descarga la imagen de ECR y la ejecuta con reinicio automático y el driver de logs `awslogs`.
- **Auto Scaling group:** mínimo 1, deseado 1, máximo 2, en las dos subredes privadas de aplicación. Política de seguimiento de CPU al 60 %. Revisión de salud del ALB. Los despliegues usan *instance refresh*.
- **ALB interno:** escucha en 80. Grupo de destino en el puerto 8000, revisión de salud `GET /api/salud`.
- **Varios procesos (cambio necesario, P-4 = a):** el código actual supone un solo proceso. Antes de usar Auto Scaling:
  - el bucle de recordatorios (`app/integraciones/seguimiento.py:90`) toma `pg_try_advisory_lock` en cada vuelta: solo un proceso envía, y si ese servidor cae, otro toma el relevo;
  - el límite de peticiones y de intentos de inicio de sesión (`app/auth/seguridad.py:119`, hoy en memoria) pasa a una tabla de PostgreSQL, compartida por todos los servidores;
  - `SECRET_KEY` fija en SSM (5.8).
  
  Con esto, el *instance refresh* y el máximo de 2 servidores no duplican correos ni reinician los límites.
- **Acceso de operación:** **SSM Session Manager**. Sin SSH, sin bastión, sin puerto 22 abierto.
- Variables del contenedor: todas las de `.env.example`. Las secretas van en SSM (5.8). Las demás son valores fijos en Terraform: `HTTPS=1`, `APP_URL=https://<dominio de CloudFront>` (sin ella, los enlaces de los correos apuntan a `127.0.0.1`, `app/config.py:95`), `GEMINI_MODEL`, `SESION_HORAS` y las reglas de negocio (`VIGENCIA_DIAS`, `MARGEN_MINIMO_PCT`, etc.) con los valores aprobados, más `CARSYSTEM_FRONTEND=/no-existe` (ya en el Dockerfile) y las del bucket de imágenes.
- **IP del cliente (cambio necesario):** `app/api/auth.py` y `app/api/solicitudes.py` limitan peticiones por `request.client.host`. Detrás de CloudFront y del ALB, ese valor sería la IP del ALB para todos, y el límite bloquearía a todos a la vez. `--forwarded-allow-ips` de Uvicorn no basta. CloudFront agrega la IP del usuario a `X-Forwarded-For`, pero después el ALB agrega la IP de CloudFront, que no es de confianza, así que Uvicorn tomaría la de CloudFront. Por eso CloudFront envía el encabezado `CloudFront-Viewer-Address` (política de petición al origen), y la API lo usa **solo** cuando la conexión viene de las subredes del ALB (variable `REDES_PROXY`). En cualquier otro caso usa la IP de la conexión. Una prueba verifica que un cliente no puede falsificarlo.

### 5.6 Base de datos (RDS)
- **RDS PostgreSQL 17**, `db.t4g.micro`, **una zona** (2a), 20 GB gp3, cifrada, en las subredes privadas de datos, sin acceso público.
- Grupo de seguridad: solo el puerto 5432 desde el grupo de seguridad de la aplicación.
- Respaldos automáticos de 7 días. *Desviación registrada el 2026-12-02: el plan gratuito de AWS rechazó 7 días (`FreeTierRestrictionError`); se aplica 1 día con la variable `rds_dias_respaldo` y se vuelve a 7 con plan pagado.* **El despliegue se destruye después de la calificación (P-6).** La variable `proteccion_borrado` (activada por defecto) controla la protección de RDS. Para destruir: respaldo con `scripts.respaldo` hacia una copia local, `proteccion_borrado = false`, `apply` y `destroy`. Sin instantánea final, que seguiría costando después. Los buckets y el repositorio de ECR se crean con `force_destroy` para que `destroy` no falle por tener contenido. El bucket del estado de Terraform se conserva.
- TLS **verificado**: `sslmode=verify-full` con el paquete de CA de RDS dentro de la imagen. Esto cierra el riesgo residual que ADR-005 aceptaba con Supabase.
- **RDS recibe el modelo `carsystem` v3** (decisión del dueño, 2026-12-01; ADR-007). Tres roles separados:
  - **Usuario maestro de RDS:** se usa una sola vez, para crear los roles y restaurar v3.
  - **Rol de migración** (`carsystem_owner`, dueño del esquema): ejecuta la restauración de v3 y las migraciones aditivas (v4). Nunca lo usa la API.
  - **`carsystem_api`:** el rol con el que se conecta la API, con los permisos mínimos y las políticas RLS que ya trae v3 (`db/supabase-v3/permisos.sql`: `SELECT` en catálogos y auditoría, `INSERT/SELECT/UPDATE` en tablas de negocio, sin DDL).
- **Cambio respecto del borrador anterior:** la API ya no es dueña del esquema ni crea tablas al arrancar. Contra v3, la guarda de `app/db/conexion.py` (#7) impide hoy ese DDL. La versión adaptada a v3 (`feat/app-sobre-v3`) debe arrancar sin DDL y dejar las migraciones como un paso aparte.
- Las políticas RLS de v3 se conservan tal cual: la API las cumple al no ser dueña de las tablas.

### 5.7 Imágenes con URL prefirmada (fase 2)

> **Actualizado por [ADR-008](decisions/ADR-008-fotos-s3.md) (2026-12-02):** solo `productos` y `solicitudes`, y las fotos de productos son públicas en el catálogo. Lo demás de esta sección sigue vigente.

**Registros con fotos (P-1):** `productos`, `usuarios`, `vendedores`, `clientes`, `solicitudes`. Permisos (*decisión del diseñador*, con los roles existentes `asesor` y `gerencia`):

| Registro | Ver | Subir | Borrar |
|---|---|---|---|
| `productos` | cualquier usuario con sesión | gerencia | gerencia |
| `usuarios` | cualquier usuario con sesión | el propio usuario o gerencia | el propio usuario o gerencia |
| `vendedores` | cualquier usuario con sesión | gerencia | gerencia |
| `clientes` | asesor, gerencia | asesor, gerencia | gerencia |
| `solicitudes` | asesor, gerencia | asesor, gerencia | gerencia |

Las fotos de `usuarios`, `vendedores` y `clientes` son datos personales: nunca son públicas y se borran con el registro.
**Bucket** `carsystem-imagenes-<sufijo>`: privado, bloqueo de acceso público, SSE-S3, CORS que solo permite `PUT` y `GET` desde el dominio de CloudFront, regla de ciclo de vida que borra a las 24 h lo que quede en `pendientes/` y aborta subidas incompletas.

**Flujo de subida:**
1. El navegador pide `POST /api/imagenes/subida` con `entidad` (ver P-1), `entidad_id`, `tipo_contenido` y `bytes`. La API comprueba sesión, CSRF, rol y que la entidad exista.
2. La API valida el tipo (`image/jpeg`, `image/png`, `image/webp`) y el tamaño (máximo 5 MB, ver P-2), crea un registro en estado `pendiente` y devuelve una **URL prefirmada PUT** que vence en 5 minutos, para la llave `pendientes/<uuid>`, con `Content-Type` y `Content-Length` firmados.
3. El navegador sube el archivo **directamente a S3**. La API no recibe los bytes.
4. El navegador llama a `POST /api/imagenes/{id}/confirmar`. La API hace `HEAD` del objeto, comprueba tamaño y tipo, lee los primeros bytes para validar la firma real del formato, mueve el objeto a `imagenes/<entidad>/<entidad_id>/<uuid>` y marca el registro `activa`. Si algo no cuadra, borra el objeto y marca `rechazada`.

**Flujo de lectura:** la API incluye en sus respuestas una **URL prefirmada GET** de 15 minutos. Las fotos de empleados son datos personales: solo las ven usuarios con sesión.

**Datos (cambio de esquema, requiere aprobación nombrada, GOV-AUTH-008):** tabla nueva `imagenes` (`id`, `entidad`, `entidad_id`, `llave_s3`, `tipo_contenido`, `bytes`, `estado`, `subida_por`, `creada`), con `CHECK` sobre `entidad` y `estado`. La eliminación de una imagen se registra en `auditoria`.

**Permisos:** el rol de los servidores puede `PutObject`, `GetObject`, `DeleteObject` y `CopyObject` solo en ese bucket y esos prefijos. Las URL prefirmadas se firman con ese rol, así que nunca pueden dar más permisos que él.

### 5.8 Secretos y configuración
- **SSM Parameter Store** (`SecureString`, nivel estándar, sin costo) bajo `/carsystem/prod/*`: `DATABASE_URL`, `SECRET_KEY`, `GEMINI_API_KEY`, `MAKE_WEBHOOK_URL`, `KPI_TOKEN`, `AGENTE_KEY`, `WHATSAPP_NUMERO` y `VENDEDOR_n_NOMBRE` / `VENDEDOR_n_CORREO` (datos personales del equipo). `SECRET_KEY` es obligatoria: sin ella cada proceso genera una clave propia (`app/config.py:66-72`), y los enlaces de baja de los correos ya enviados dejan de valer en cada despliegue o cuando hay más de un servidor.
- Se descarta Secrets Manager (USD 0,40 por secreto al mes) mientras no se necesite rotación automática.
- **Los valores de los secretos no van en Terraform:** Terraform crea los parámetros con un valor de marcador mediante argumentos de solo escritura (`value_wo` y `value_wo_version`, Terraform ≥ 1.11), y el dueño carga los reales con la CLI. Terraform no lee esos valores al refrescar, así que no quedan en el estado ni en un plan guardado (`ignore_changes` no bastaba: el proveedor leía el valor descifrado y lo guardaba en el estado).

### 5.9 Observabilidad (CloudWatch)
- Logs del contenedor en el grupo `/carsystem/prod/api`, retención de 14 días.
- Alarmas → tema SNS → correo del dueño: errores 5xx del ALB, destinos no saludables, CPU y créditos de CPU excedentes del EC2, CPU y espacio libre de RDS.
- **AWS Budgets:** presupuesto de USD 100 con avisos al 50 %, 80 % y 100 % (SEC-10).
  - Cuenta el gasto antes de aplicar los créditos; si no, los avisos no llegarían mientras los créditos lo cubren.
- Las métricas básicas de EC2, ALB y RDS no tienen costo extra.

### 5.10 IAM
- **Rol de los servidores** (perfil de instancia): `AmazonSSMManagedInstanceCore`, lectura de ECR, escritura en el grupo de logs, lectura de `/carsystem/prod/*` en SSM con su KMS, y los permisos del bucket de imágenes (5.7).
- **Rol de despliegue para GitHub Actions** con **OIDC**, limitado al repositorio `karvaroz/carsystem-mesa-tbd` y ligado a su entorno de GitHub `produccion` (el dueño restringe sus ramas de despliegue a `main`): subir a ECR, `s3 sync` al bucket del frontend, invalidar CloudFront, iniciar el *instance refresh*. Sin claves de acceso de larga duración.
- Terraform lo ejecuta el dueño con sus credenciales de `aws login`, que son temporales.
- Verificación en dos pasos en la cuenta (SEC-10), a cargo del dueño.

## 6. Terraform
- Carpeta `infra/` en este repositorio. Proveedor `hashicorp/aws` con versión fijada y `.terraform.lock.hcl` versionado. `region = "us-east-2"` en el proveedor. `default_tags` con `Proyecto=carsystem`, `Entorno=prod` y `Gestion=terraform`.
- **Estado remoto:** bucket S3 propio (`carsystem-tfstate-<sufijo>`) con versionado, cifrado y bloqueo nativo de S3 (`use_lockfile = true`), sin DynamoDB. Ese bucket se crea una sola vez, aparte, y no lo destruye `terraform destroy`.
- Módulos internos por área: `red`, `frontend`, `backend`, `datos`, `imagenes`, `observabilidad`, `iam`. Se usan recursos del proveedor directamente; no se agregan módulos de terceros salvo que se justifiquen (GOV-PRIN-005).
- Variables para el cambio a alta disponibilidad (sección 9).
- Validación: `terraform fmt -check`, `terraform validate` y `tflint` en CI; `terraform plan` revisado por el dueño antes de cada `apply`.
- **Dependencia nueva (GOV-PRIN-005):** Terraform. Motivo: lo pidió el dueño y la SCP de la organización niega CloudFormation, así que CDK y SAM tampoco funcionan. Licencia: BSL 1.1 (uso gratuito para este caso). OpenTofu (MPL 2.0) es compatible y queda como alternativa de código abierto (GOV-PRIN-006).

## 7. Entrega continua
- `.github/workflows/ci.yml` solo verifica: pruebas, interfaz, imágenes Docker y el trabajo `infra` (`terraform fmt -check`, `init -backend=false` + `validate` y `tflint`). No tiene credenciales de AWS y no despliega.
- `.github/workflows/desplegar.yml` es **manual por diseño** (`workflow_dispatch`, GOV-AUTH-006): una persona lo lanza desde Actions. Se niega a correr fuera de `main`, exige que el CI haya terminado con éxito para ese mismo commit, usa el entorno de GitHub `produccion` (el dueño puede exigir aprobadores) y se omite con un aviso si la variable `AWS_ROLE_ARN` está vacía. Una sola ejecución a la vez (`concurrency`).
- Pasos, con el rol OIDC (sin claves de larga duración) y las variables del repositorio `AWS_ROLE_ARN`, `ECR_URL`, `BUCKET_FRONTEND`, `CLOUDFRONT_ID` y `ASG_NOMBRE`:
  1. Construye la imagen del backend y la sube a ECR con la etiqueta del SHA; escribe el SHA en el parámetro `/carsystem/prod/app/imagen`.
  2. Sincroniza `frontend/out/` (versionado; el CI comprueba que está al día) con el bucket del frontend e invalida `/*` en CloudFront.
  3. Inicia un *instance refresh* del Auto Scaling group (sin cortar el servicio con 1 servidor: mínimo saludable del 100 % y un servidor extra temporal) y espera el resultado hasta 30 minutos: si no termina en `Successful`, el flujo falla. Si ya había otro en curso, se detiene antes del paso 1 (`.github/scripts/reemplazar-servidores.sh`).

**La infraestructura no se aplica desde CI:** `terraform apply` lo ejecuta el dueño a mano (GOV-AUTH-006).

## 8. Datos iniciales
**Se migra el modelo v3 desde Supabase** (decisión del dueño, 2026-12-01). Pasos, como rol de migración y desde una sesión de Session Manager:
1. Crear los roles `carsystem_owner` y `carsystem_api`; las contraseñas van solo a SSM.
2. Restaurar el esquema y los datos de v3 (`carsystem-v3.dump` o `schema.sql` + `datos.sql`) y aplicar `permisos.sql`.
3. Aplicar la migración aditiva v4 de la versión adaptada a v3.
4. Verificar conteos frente a Supabase y la prueba de RLS: `carsystem_api` sin DDL; anónimo sin acceso.

Las contraseñas de Supabase no viajan a RDS; los usuarios de la aplicación conservan sus hashes. Los usuarios de gerencia y asesor se crean con `scripts.crear_usuario`, que pide la contraseña de forma interactiva (`getpass`). Por eso se ejecuta desde una sesión de **Session Manager** (`docker exec -it … python -m scripts.crear_usuario`), no con Run Command. Los datos que hoy hay en Supabase no se migran, salvo que el dueño lo pida (P-3).

## 9. Paso a alta disponibilidad (opción B)

| Variable de Terraform | A (hoy) | B (producción) |
|---|---|---|
| `rds_multi_az` | `false` | `true` |
| `asg_min` / `asg_deseado` | 1 / 1 | 2 / 2 |
| `nat` | regional, uno solo | igual (ya cubre las zonas) |

## 10. Costos (precios de lista de us-east-2, API de precios de AWS, 2026-12-01)

| Componente | Precio | USD/mes (730 h) |
|---|---|---|
| NAT Gateway regional | 0,045/h + 0,045/GB | 32,85 + tráfico |
| IPv4 públicas del NAT (1–2, sin verificar) | 0,005/h c/u | 3,65 – 7,30 |
| ALB | 0,0225/h + 0,008/LCU-h | 16,43 + < 1 |
| EC2 t3.micro × 1 | 0,0104/h | 7,59 |
| EBS gp3 8 GB | precio sin consultar | < 1 |
| RDS db.t4g.micro, una zona | 0,016/h | 11,68 |
| RDS gp3 20 GB | 0,115/GB-mes | 2,30 |
| Secreto maestro de RDS en Secrets Manager (`manage_master_user_password`) | 0,40/secreto-mes | 0,40 |
| S3, ECR, CloudFront, CloudWatch, SSM, SNS, Budgets | dentro de las cuotas gratuitas o con uso mínimo | ≈ 1 – 2 |
| **Total opción A** | | **≈ 78 – 83** |
| Opción B (agrega RDS en dos zonas y un segundo EC2) | | ≈ 102 |

- **Hasta el 12/12** (≈ 11 días, 264 h): ≈ USD 29 de los 100 de créditos.
- Los créditos alcanzan para **≈ 37 días** desde el despliegue. Si se despliega el 2026-12-02, se acaban hacia el **2027-01-07**.
- Qué pasa al acabarse: en el plan gratuito AWS restringe la cuenta en lugar de cobrar (página de créditos de la consola de facturación; confirmar ahí). Antes de esa fecha hay que hacer `terraform destroy` o pasar la cuenta al plan pagado (GOV-PRIN-021).
- Si alguno de estos servicios no está permitido en el plan gratuito, `terraform apply` fallará en ese recurso: **sin verificar** hasta el primer `plan`/`apply`.

## 11. Seguridad (resumen; actualizar `docs/security/threat-model.md`)
- **Agente de WhatsApp (P-5):** Make llama a `https://<dominio de CloudFront>/api/agente/*` con el encabezado `X-Agente-Key` (`AGENTE_KEY` en SSM). Es la segunda entrada pública de la API, junto con la interfaz. El comportamiento `/api/*` usa un tiempo de espera hacia el origen de 60 s, por las llamadas a Gemini. `docs/make-agente.md` se actualiza con la nueva URL.
- **Superficie pública:** solo CloudFront. El ALB es interno, la base no tiene ruta a Internet, los buckets son privados.
- **Grupos de seguridad:** ALB solo desde el prefijo administrado de CloudFront VPC origins; EC2 solo desde el ALB en el 8000; RDS solo desde EC2 en el 5432. Salida de EC2 por el NAT.
- **Datos personales:** fotos de empleados privadas, URL de lectura de 15 minutos, eliminación auditada.
- **Subidas:** tipo, tamaño y firma del formato validados por la API. S3 no ejecuta nada. El navegador nunca recibe credenciales de AWS, solo URL de un solo objeto que vencen en minutos.
- **Secretos:** solo en SSM, nunca en Terraform, imágenes, GitHub ni el navegador.
- **Tras la calificación:** `terraform destroy` o reducir; revocar las claves de Gemini y Make (SEC-14).

## 12. Cambios en el código que implica este diseño
1. Encabezados de seguridad en CloudFront y CSP con el bucket de imágenes (5.4).
2. `--forwarded-allow-ips` y prueba de la IP del cliente (5.5).
3. Paquete de CA de RDS en la imagen y `sslmode=verify-full` (5.6).
4. Partes específicas de Supabase condicionadas (5.6).
4b. **Aplicación adaptada al modelo v3** (`feat/app-sobre-v3`): SQL con los nombres de v3, arranque sin DDL contra v3, migración v4 como paso aparte.
5. API, tabla e interfaz de imágenes (5.7), con su aprobación nombrada de esquema (fase 2).
5b. Seguridad con varios procesos: bloqueo para los recordatorios y límites de peticiones en PostgreSQL (5.5). Implica una tabla nueva para los límites, con su aprobación nombrada de esquema.
6. Despliegue en `ci.yml` (7).
7. `docs/despliegue.md`, el modelo de amenazas, ADR-002 y ADR-005 marcados como reemplazados en lo que corresponda.

## 13. Decisiones del dueño (2026-12-01)

| # | Pregunta | Decisión |
|---|---|---|
| P-1 | ¿Qué registros llevan fotos? | **`productos`, `usuarios` (personal), `vendedores`, `clientes` y `solicitudes`.** |
| P-2 | Tamaño máximo y cantidad | Sin respuesta; se aplica el valor por defecto: 5 MB por foto, 1 por `usuarios` y `vendedores`, hasta 5 por `productos`, `clientes` y `solicitudes`. *Decisión del diseñador, el dueño puede cambiarla.* |
| P-3 | ¿Migrar los datos de Supabase? | **Sí: RDS recibe el modelo v3 con sus datos** (2026-12-01, ADR-007). |
| P-4 | ¿Dos servidores a la vez? | **(a) Cambiar el código** para que sea seguro con varios procesos (sección 5.5). |
| P-5 | ¿El agente de WhatsApp en AWS? | **Sí.** |
| P-6 | ¿Cuánto vive el despliegue? | **Se destruye después de la calificación.** |
| — | ¿Las fotos deben estar el 12/12? | **No: se hacen después (fase 2).** |

## Fases

- **Fase 1 (antes del 12/12):** toda la infraestructura salvo el bucket de imágenes; los cambios de código 1–4, **4b**, 5b, 6 y 7 de la sección 12; v3 migrado a RDS; el agente de WhatsApp publicado. **La API no se despliega hasta que 4b esté aprobado y fusionado.**
- **Fase 2 (después):** bucket de imágenes, tabla `imagenes`, API e interfaz de fotos (sección 5.7), con la aprobación nombrada del cambio de esquema (GOV-AUTH-008).

## 14. Lo que queda a criterio de quien implemente
Nombres exactos de recursos, rangos /24, versión menor de PostgreSQL 17, umbrales de las alarmas, estructura interna de los módulos de Terraform y la forma de pasar parámetros al contenedor (archivo de entorno generado en el arranque o lectura desde la aplicación).
