# Despliegue: manual de operación (solo el dueño)

> Resumen para el jurado: [despliegue.md](despliegue.md). Este archivo tiene los pasos de despliegue, publicación y retiro.

**Dónde corre:** en AWS, región `us-east-2` (ADR-006, que reemplaza a ADR-002). También se puede ejecutar en local (sección «Ejecución local»).

**URL pública:** `https://di7x59mz5tbyq.cloudfront.net` (`terraform output dominio_cloudfront`).

## Dónde corre y por qué
El MVP se publica solo en AWS porque el dueño así lo pidió (frontend separado del backend, Terraform) y porque la organización de la cuenta solo permite servicios regionales en `us-east-2` y niega CloudFormation (ADR-006). El jurado lo usa hasta el 12/12/2026. El despliegue se destruye después de la calificación (ver «Retiro»).

## Arquitectura (resumen)
CloudFront es la única entrada pública: sirve la interfaz exportada desde un bucket S3 privado y envía `/api/*` a un ALB interno (VPC origin) que reparte entre 1 y 2 servidores EC2 con Docker (FastAPI, imagen en ECR), en subredes privadas. La API se conecta a RDS PostgreSQL 17 (una zona, privada, TLS verificado) y lee sus secretos de SSM Parameter Store; el acceso de operación es por Session Manager, sin SSH. Detalle y diagrama: [diseño de arquitectura](architecture/2026-12-01-aws-architecture-design.md) y [ADR-006](architecture/decisions/ADR-006-aws-terraform.md).

Nota: el bucle de recordatorios usa bloqueos de sesión de PostgreSQL (`pg_try_advisory_lock`), así que **no** debe haber un agrupador de conexiones en modo transacción delante de la base; la conexión directa a RDS es correcta.

## Cómo entra el personal
Abra `https://di7x59mz5tbyq.cloudfront.net/login/` con el usuario y la contraseña que gerencia creó para usted (se crean con `scripts.crear_usuario`, ver el paso 10 del runbook). No hay usuarios ni contraseñas por defecto (SR-15). La documentación interactiva de la API (`/api/docs`) solo está disponible en la ejecución local: con `HTTPS=1` la API no publica `/api/docs` ni `/openapi.json` (SR-30), porque en producción solo serviría de mapa a un atacante.

## Controles activos
| Control | Cómo |
|---|---|
| Única entrada pública | Solo CloudFront. El ALB es interno (VPC origin), la base no tiene ruta a Internet y los buckets son privados |
| Claves fuera del código | SSM Parameter Store (`SecureString`) bajo `/carsystem/prod/`; Terraform crea los parámetros con `pendiente` mediante argumentos de solo escritura (`value_wo`), así que nunca lee ni guarda los valores reales en el estado ni en un plan guardado; `.env.example` sin valores para uso local |
| Servidores sin acceso a lo administrativo | El rol de las instancias lee `/carsystem/prod/app/*`; la clave de `carsystem_owner` (`/carsystem/prod/admin/*`) no es legible por ellas |
| Base no expuesta | Solo la API se conecta, con el rol `carsystem_api` (permisos mínimos, RLS, sin DDL) y TLS `verify-full` con el paquete de CA de RDS (`certs/`); las migraciones usan `DATABASE_URL_ADMIN` con `carsystem_owner` desde Session Manager (ADR-005, ADR-007) |
| HTTPS | CloudFront, con `HTTPS=1` en la API (cookie `Secure` + HSTS). CloudFront → ALB va por HTTP 80 dentro de la red de AWS (riesgo residual aceptado en el diseño, §5.3) |
| Despliegue sin claves de larga duración | GitHub Actions asume un rol por OIDC ligado al entorno `produccion`; el flujo `desplegar` es manual y solo corre desde `main` |
| IP del cliente | `CloudFront-Viewer-Address` solo se acepta si la conexión viene de `REDES_PROXY` (subredes del ALB) |
| Límites de peticiones compartidos | Tabla `eventos_limite` en PostgreSQL (migración v5): los límites valen aunque haya 2 servidores |
| Un solo envío de recordatorios | Bloqueo de sesión de PostgreSQL: solo un proceso envía |
| Respaldo | RDS con respaldos automáticos de 1 día en el plan gratuito de AWS (rechaza 7 con `FreeTierRestrictionError`; con plan pagado ponga `rds_dias_respaldo = 7`) y `python -m scripts.respaldo --probar` (JSON por tabla; restaura en un esquema temporal y compara conteos) |
| Alarmas y presupuesto | CloudWatch → SNS → correo del dueño; presupuesto de USD 100 con avisos al 50 %, 80 % y 100 % |
| Tras la calificación | Ver «Retiro»: respaldo, `terraform destroy`, revocar las claves de Gemini y Make (SEC-14) |

## Primer despliegue (runbook, solo el dueño)
Requisitos: AWS CLI con sesión iniciada (`aws login`), Terraform 1.17.x, `gh` o acceso a la configuración del repositorio en GitHub, y `main` con el CI en verde. Ningún agente ejecuta estos pasos (GOV-AUTH-006). Todo se ejecuta desde la raíz del repositorio.

1. **Región de la CLI.** La SCP solo permite `us-east-2` para los servicios regionales:
   ```
   aws configure set region us-east-2
   ```
2. **Estado remoto (una sola vez).**
   ```
   cd infra/bootstrap
   terraform init
   terraform apply
   ```
   Anote la salida `bucket_estado`. Luego, en `infra/prod`, copie `backend.hcl.example` a `backend.hcl` (no versionado), ponga el nombre del bucket y copie `terraform.tfvars.example` a `terraform.tfvars` con `correo_alertas`:
   ```
   cd ../prod
   cp backend.hcl.example backend.hcl
   cp terraform.tfvars.example terraform.tfvars
   terraform init -backend-config=backend.hcl
   ```
3. **Primer `apply` con 0 servidores.** Todavía no existe ninguna imagen ni secretos: una instancia fallaría al arrancar y se reemplazaría sin parar. Agregue en `terraform.tfvars`:
   ```
   asg_min     = 0
   asg_deseado = 0
   ```
   y ejecute:
   ```
   terraform plan -out plan.bin
   terraform apply plan.bin
   rm plan.bin
   ```
   Revise el plan antes de aplicar y borre `plan.bin` después (está en `.gitignore`, pero un plan guardado puede contener valores de recursos). Riesgos conocidos del primer `apply` (**sin verificar** hasta que ocurran):
   - El *data source* del grupo de seguridad `CloudFront-VPCOrigins-Service-SG` puede no resolverse. Alternativa: permitir el puerto 80 del ALB desde la lista de prefijos administrada `com.amazonaws.global.cloudfront.origin-facing` (cambio en `infra/modules/backend`, a revisar antes de aplicar).
   - El alias de KMS administrado `aws/ssm` puede no existir en una cuenta nueva (se crea la primera vez que se usa un `SecureString`). Si falla, cree y borre un parámetro desechable fuera de las rutas que administra Terraform (`aws ssm put-parameter --name /carsystem/tmp/kms-init --type SecureString --value x`, luego `aws ssm delete-parameter --name /carsystem/tmp/kms-init`) y repita el `apply` después de cargar los secretos.
4. **Confirmar la suscripción de alarmas.** SNS envía un correo de confirmación a `correo_alertas`: abra el enlace de confirmación. Sin eso no llegan las alarmas.
5. **Cargar los secretos en SSM.** **Atajo probado (2026-12-02):** `bash infra/prod/cargar-secretos.sh` genera `SECRET_KEY`, `KPI_TOKEN`, `AGENTE_KEY` y las claves de `carsystem_api` y `carsystem_owner` (estas se guardan en `/carsystem/prod/admin/`), arma `DATABASE_URL` y pide los opcionales sin mostrarlos. Los comandos de abajo explican lo que hace. Terraform creó estos parámetros `SecureString` con el valor `pendiente` bajo `/carsystem/prod/app/`: `DATABASE_URL`, `SECRET_KEY`, `GEMINI_API_KEY`, `MAKE_WEBHOOK_URL`, `KPI_TOKEN`, `AGENTE_KEY`, `WHATSAPP_NUMERO`, `VENDEDOR_1_NOMBRE`, `VENDEDOR_1_CORREO`, `VENDEDOR_2_NOMBRE`, `VENDEDOR_2_CORREO` (más `imagen`, que escribe el despliegue, y `/carsystem/prod/admin/CARSYSTEM_OWNER_CLAVE`, la clave del rol `carsystem_owner`). **Obligatorios:** `DATABASE_URL`, `SECRET_KEY` y `KPI_TOKEN`; el servidor se niega a arrancar si alguno sigue en `pendiente` (sin `KPI_TOKEN`, `/api/kpi` quedaría abierto). Un parámetro opcional en `pendiente` no se pasa al contenedor. Cargue cada valor sin mostrarlo en pantalla ni en el historial:
   ```
   read -rs VALOR
   aws ssm put-parameter --name /carsystem/prod/app/GEMINI_API_KEY --type SecureString --overwrite --value "$VALOR"
   unset VALOR
   ```
   Para `SECRET_KEY`, `KPI_TOKEN` y `AGENTE_KEY` genere el valor así (`.env.example`) y cárguelo con `put-parameter` desde la variable, sin imprimirlo:
   ```
   SECRET_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
   aws ssm put-parameter --name /carsystem/prod/app/SECRET_KEY --type SecureString --overwrite --value "$SECRET_KEY"
   unset SECRET_KEY
   ```
   Power BI envía `KPI_TOKEN` como parámetro de consulta: `https://<dominio>.cloudfront.net/api/kpi?token=<KPI_TOKEN>` (también `/api/kpi/solicitudes?token=…`, `app/api/kpi.py`); sin token o con uno distinto la API responde 401.

   `DATABASE_URL` es la del rol de la API: `postgresql://carsystem_api:<clave>@<endpoint_rds>:5432/carsystem?sslmode=verify-full&sslrootcert=/app/certs/rds-global-bundle.pem`, con `<endpoint_rds>` de `terraform output endpoint_rds`. Elija ahora la `<clave>` de `carsystem_api` (se usa de nuevo en el paso 9) y la de `carsystem_owner` (guárdela en `/carsystem/prod/admin/CARSYSTEM_OWNER_CLAVE` con el mismo comando). Si la clave tiene caracteres especiales, codifíquela como URL.

   **Estado de Terraform y secretos.** Con argumentos de solo escritura Terraform no guarda estos valores. Pero si alguna vez se ejecutó `terraform plan` o `apply` con la versión anterior del módulo (que usaba `value` con `ignore_changes`) **después** de cargar secretos reales, el estado del bucket (versionado) y cualquier `plan.bin` guardado contienen esos valores en claro: borre `plan.bin`, elimine las versiones antiguas del objeto de estado en el bucket de estado (`bucket_estado`) y rote los secretos afectados. Ojo también al pasar de esa versión a esta sobre parámetros ya cargados: el primer `apply` escribe `pendiente` encima (cambia `value_wo_version`); vuelva a cargar los valores después de ese `apply` (y lance de nuevo *Desplegar* para que el CI reescriba `imagen`).
6. **GitHub.** En Settings → Environments cree el entorno `produccion` y restrinja sus ramas de despliegue a `main` (el rol OIDC solo confía en ese entorno; opcionalmente agregue aprobadores). En Settings → Secrets and variables → Actions → Variables cree estas variables del repositorio con los valores de `terraform output`:
   | Variable | Salida de Terraform |
   |---|---|
   | `AWS_ROLE_ARN` | `arn_rol_despliegue` |
   | `ECR_URL` | `url_ecr` |
   | `BUCKET_FRONTEND` | `bucket_frontend` |
   | `CLOUDFRONT_ID` | `id_distribucion` |
   | `ASG_NOMBRE` | `nombre_asg` |
7. **Primer despliegue.** En GitHub: Actions → *Desplegar* → Run workflow, sobre `main`. Sube la imagen a ECR, escribe la etiqueta en `/carsystem/prod/app/imagen`, sincroniza `frontend/out/` con el bucket, invalida CloudFront e intenta un *instance refresh* (con 0 servidores no hay nada que reemplazar; si solo ese último paso queda en rojo, siga con el paso 8: la imagen y la interfaz ya se publicaron).
8. **Encender los servidores.** En `terraform.tfvars` ponga `asg_min = 1` y `asg_deseado = 1` (o quite las dos líneas: son los valores por defecto), y ejecute `terraform plan -out plan.bin`, `terraform apply plan.bin` y `rm plan.bin`. La instancia lee SSM y levanta el contenedor `carsystem-api`; **hasta completar el paso 9 la API no arranca** (se niega a correr con una versión de esquema menor que la que exige: `VERSION` en `app/db/conexion.py`), el destino del ALB queda no saludable y, pasado el periodo de gracia (300 s), el Auto Scaling group reemplazaría la instancia. Por eso, **en cuanto termine el `apply`** (antes de que pasen los 300 s), suspenda esas acciones con el comando del paso 9.1.
9. **Base de datos.** **Atajo probado (2026-12-02):** con los procesos suspendidos (9.1), `bash infra/prod/migrar-base.sh [ruta/al/python]` abre el túnel, crea los roles con las claves que dejó `cargar-secretos.sh`, concede y retira `rds_superuser` y ejecuta `python -m app.db.cargar`. Corre todo en la máquina local con el Python del proyecto (`psycopg`): no use Docker para conectarse al túnel, porque en Docker Desktop `--network host` no ve los puertos de WSL. Después siga con 9.6. Los pasos de abajo detallan lo mismo a mano. Hace falta una instancia en marcha (paso 8) para el túnel. Nota de orden: el diseño (§8) la describe como un paso de Session Manager; aquí se hace después de encender el servidor porque el túnel necesita un destino.
   1. **Evite que el Auto Scaling group reemplace la instancia mientras trabaja** (cortaría el túnel y cambiaría el identificador). No ejecute `terraform apply` mientras esté suspendido (cómo trata el proveedor de AWS los procesos suspendidos: **sin verificar**):
      ```
      aws autoscaling suspend-processes --auto-scaling-group-name <nombre_asg> --scaling-processes HealthCheck ReplaceUnhealthy
      ```
      Ejecútelo justo después del `apply` del paso 8. Al terminar este paso (9.6) se reanudan con `aws autoscaling resume-processes --auto-scaling-group-name <nombre_asg> --scaling-processes HealthCheck ReplaceUnhealthy`.
   2. Abra el túnel por Session Manager hacia RDS (necesita el *plugin* de Session Manager para la CLI). El identificador de instancia sale de `aws autoscaling describe-auto-scaling-groups --auto-scaling-group-names <nombre_asg>`. El puerto local (aquí 5433) debe ser el mismo en todos los comandos siguientes:
      ```
      aws ssm start-session --target <id-instancia> \
        --document-name AWS-StartPortForwardingSessionToRemoteHost \
        --parameters '{"host":["<endpoint_rds>"],"portNumber":["5432"],"localPortNumber":["5433"]}'
      ```
   3. En otra terminal, conéctese como usuario maestro (`carsystem_master`, base `carsystem`; su clave la administra RDS en Secrets Manager, ARN en `terraform output arn_secreto_maestro_rds`) y cree los roles. Con `psql` (`hostaddr` fuerza la conexión por el túnel y deja que el nombre del certificado se verifique contra el endpoint):
      ```
      psql "host=<endpoint_rds> hostaddr=127.0.0.1 port=5433 dbname=carsystem user=carsystem_master sslmode=verify-full sslrootcert=certs/rds-global-bundle.pem"
      ```
      Las claves se ponen con `\password` de `psql`, que las pide sin mostrarlas y no las deja en el texto SQL ni en el historial:
      ```
      CREATE ROLE carsystem_owner LOGIN;
      \password carsystem_owner
      GRANT CREATE ON DATABASE carsystem TO carsystem_owner;
      CREATE ROLE carsystem_api LOGIN;
      \password carsystem_api
      GRANT rds_superuser TO carsystem_owner;
      ```
      El esquema, su propiedad y los permisos que `db/v3/permisos.sql` da a `carsystem_api` los crea el paso siguiente. **Permiso temporal:** la carga de v3 (`python -m app.db.cargar`) y `scripts.respaldo --restaurar` usan `session_replication_role`, que solo puede fijar un superusuario; en RDS eso exige que `carsystem_owner` sea miembro de `rds_superuser`. Esa membresía amplía mucho el rol (va contra el mínimo privilegio), por eso es temporal: se quita en 9.6 con `REVOKE rds_superuser FROM carsystem_owner;`, antes de cerrar el túnel. Deje abierta esta sesión de `psql` o vuelva a abrirla con el mismo comando.
   4. Con el entorno de Python del repositorio (`pip install -r requirements.txt`), en esa misma terminal y sin escribir las claves en el repositorio, exporte la URL del dueño en **las dos** variables (solo para estos comandos): `cargar` aplica el esquema con `DATABASE_URL_ADMIN`, pero su verificación final de conteos lee `DATABASE_URL`; sin ella mostraría conteos de otra base o fallaría con «Falta DATABASE_URL». (Si existe un `.env` local, `cargar_config` completa con él las variables que falten.)
      La clave se lee con `read -rs` (no se muestra ni queda en el historial; escríbala codificada como URL si tiene caracteres especiales):
      ```
      read -rs CLAVE_OWNER
      export DATABASE_URL_ADMIN="postgresql://carsystem_owner:${CLAVE_OWNER}@<endpoint_rds>:5433/carsystem?hostaddr=127.0.0.1&sslmode=verify-full&sslrootcert=certs/rds-global-bundle.pem"
      export DATABASE_URL="$DATABASE_URL_ADMIN"
      unset CLAVE_OWNER
      python -m app.db.cargar
      unset DATABASE_URL_ADMIN DATABASE_URL
      ```
      Si va a seguir el camino opcional 9.5, **no** ejecute aquí las líneas de `cargar` ni el último `unset`: 9.5 las reemplaza.
      Sobre una base vacía crea el modelo v3 con `db/v3` (`schema.sql`, `datos.sql` y `permisos.sql` son la exportación de Supabase del 2026-12-01, ADR-007: trae los datos tal como estaban en esa fecha) y aplica las migraciones que falten (`db/migraciones`), que son idempotentes; luego imprime los conteos esperados por tabla. **Lo escrito en Supabase después de esa exportación no viaja por esta vía.**
   5. **Opcional, datos actuales de Supabase** (**sin verificar en RDS**). Este camino **reemplaza** el `python -m app.db.cargar` de 9.4 (no ejecute los dos) y necesita una RDS aún sin el esquema `carsystem`. Primero genere la copia JSON con la URL del dueño en Supabase (pooler de sesión), y después vuelva a exportar **las dos** variables con la URL del dueño en RDS por el túnel (la de 9.4) antes de restaurar y de `cargar`:
      ```
      read -rs URL_SUPABASE_OWNER
      DATABASE_URL_ADMIN="$URL_SUPABASE_OWNER" python -m scripts.respaldo
      unset URL_SUPABASE_OWNER
      read -rs CLAVE_OWNER
      export DATABASE_URL_ADMIN="postgresql://carsystem_owner:${CLAVE_OWNER}@<endpoint_rds>:5433/carsystem?hostaddr=127.0.0.1&sslmode=verify-full&sslrootcert=certs/rds-global-bundle.pem"
      export DATABASE_URL="$DATABASE_URL_ADMIN"
      unset CLAVE_OWNER
      python -m scripts.respaldo --restaurar respaldos/<archivo>.json --destino "$DATABASE_URL_ADMIN"
      python -m app.db.cargar
      unset DATABASE_URL_ADMIN DATABASE_URL
      ```
      `scripts.respaldo` crea `respaldos/carsystem-AAAAMMDD-HHMMSS.json`. `--restaurar` se niega si la base destino ya tiene el esquema `carsystem`; crea v3 vacío, carga las filas del JSON en una sola transacción (si falla no queda nada a medias) y reaplica las migraciones. También usa `session_replication_role` (`scripts/respaldo.py`), por eso necesita el permiso temporal de 9.3. Después `cargar` completa los datos propios de la aplicación; sus conteos esperados pueden mostrar `ERR` porque los datos difieren de la exportación, y en ese caso `cargar` termina con código de salida distinto de cero: es esperado en este camino.
   6. Quite el permiso temporal desde la sesión de `psql` del usuario maestro (9.3): `REVOKE rds_superuser FROM carsystem_owner;`. Cierre el túnel (Ctrl+C), reanude los procesos (`aws autoscaling resume-processes --auto-scaling-group-name <nombre_asg> --scaling-processes HealthCheck ReplaceUnhealthy`) y, si el contenedor no se recupera solo, reemplace el servidor con un *instance refresh* (`aws autoscaling start-instance-refresh --auto-scaling-group-name <nombre_asg> --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}'`). Recuerde que la `<clave de la API>` creada en 9.3 es la que va en `DATABASE_URL` (paso 5).
10. **Usuarios del equipo (Session Manager).** La contraseña se pide de forma interactiva, por eso no se usa Run Command:
    ```
    aws ssm start-session --target <id-instancia>
    sudo docker exec -it carsystem-api python -m scripts.crear_usuario --usuario <nombre> --rol gerencia
    sudo docker exec -it carsystem-api python -m scripts.crear_usuario --usuario <nombre> --rol asesor
    ```
    Con `--si-no-hay` crea gerencia y asesor solo si no hay usuarios. (La API se conecta como `carsystem_api`; si `crear_usuario` fallara por permisos de ese rol, es un hallazgo a registrar: **sin verificar**.)
11. **Prueba de humo.**
    - `https://<dominio>.cloudfront.net/api/salud` responde 200.
    - `/login/` carga (enlace directo: lo resuelve la función de rutas de CloudFront) e inicia sesión con un usuario del paso 10.
    - Crear una solicitud desde la interfaz pública y verla en la bandeja.
    - El agente de Make: `POST /api/agente/entrada` con `X-Agente-Key` responde (401 con clave mala, 503 si `AGENTE_KEY` sigue en `pendiente`).
    - El límite de inicio de sesión no se salta falsificando la IP: 11 intentos seguidos con un `CloudFront-Viewer-Address` distinto en cada uno; los 10 primeros responden 401 y el 11.º, 429 (límite de 10 por minuto por IP, `app/api/auth.py`; CloudFront pone su propio valor en ese encabezado). Use un usuario que no exista para no bloquear una cuenta real:
      ```
      for i in $(seq 1 11); do
        curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<dominio>.cloudfront.net/api/auth/login \
          -H 'Content-Type: application/json' -H "CloudFront-Viewer-Address: 203.0.113.$i:443" \
          -d '{"usuario":"prueba-humo","contrasena":"x"}'
      done
      ```
    - Los indicadores no están abiertos: `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/kpi` responde 401 (sin `?token=`); con `?token=<KPI_TOKEN>` responde 200.
    - Los logs aparecen en el grupo `/carsystem/prod/api` de CloudWatch.
12. **Make.** Apunte el escenario del agente a `https://<dominio>.cloudfront.net/api/agente/` (ver [make-agente.md](make-agente.md)). Clic por clic: [Meta](meta-whatsapp-paso-a-paso.md) y [Make](make-paso-a-paso.md).
13. **Anote la URL** en este documento (marcador `<dominio>`) y avise al jurado.

## Despliegue de rutina
Una persona lanza Actions → *Desplegar* → Run workflow sobre `main` con el CI en verde para ese commit: sube la imagen con el SHA, escribe `/carsystem/prod/app/imagen`, sincroniza la interfaz, invalida CloudFront, reemplaza los servidores (*instance refresh*) y **espera hasta 30 minutos a que terminen**: solo queda en verde si los servidores nuevos funcionan. Si ya hay otro reemplazo en curso, se detiene antes de publicar nada. **Si el cambio trae una migración nueva**, antes del despliegue abra el túnel (paso 9.2) y, en esa terminal, exporte `DATABASE_URL_ADMIN` y `DATABASE_URL` con la URL del dueño por el túnel (paso 9.4; la verificación de `cargar` lee `DATABASE_URL`) y ejecute `python -m app.db.cargar`. No suspenda procesos del Auto Scaling group para esto: la API actual sigue sirviendo mientras la migración es aditiva. **Si el cambio agrega una página a la interfaz**, la ruta va en `PAGINAS` de `infra/modules/frontend/rutas.js` (el CI falla si falta) y hay que aplicar Terraform antes de publicar: si no, CloudFront responde 404 en esa página. Los cambios de infraestructura los aplica el dueño a mano con `terraform plan` y `terraform apply` (nunca desde CI); si guarda el plan (`-out plan.bin`), bórrelo después de aplicarlo (`rm plan.bin`).

**Antes de desplegar, anote la versión que funciona.** Compruebe que el sitio responde y que el último reemplazo terminó en `Successful` (paso 1 de la sección siguiente), y guarde el SHA de 40 caracteres que muestra este comando. Es al que volvería si el despliegue falla:
```bash
aws ssm get-parameter --region us-east-2 --name /carsystem/prod/app/imagen --query Parameter.Value --output text
```

### Si *Desplegar* falla
Mire en Actions qué paso falló (o en cuál se canceló):
- **Antes de «Etiqueta de la imagen en SSM»** (CI, otro reemplazo en curso, construcción de la imagen): nada cambió para los usuarios. Corrija y vuelva a lanzarlo.
- **En «Etiqueta de la imagen en SSM» o después:** la etiqueta ya puede ser la nueva, y la interfaz también. El servidor anterior debería seguir atendiendo, pero **no lo deje así**: si ese servidor se cae, AWS arranca uno con la imagen nueva. Siga estos pasos.

1. **Mire el último reemplazo** y compruebe por la hora (UTC) que sea el de este despliegue:
   ```bash
   aws autoscaling describe-instance-refreshes --region us-east-2 --auto-scaling-group-name carsystem-api --max-records 1 --query 'InstanceRefreshes[0].[StartTime,Status,StatusReason]' --output text
   ```
   Si no hay uno de este despliegue (falló o se canceló antes de iniciarlo, o AWS lo rechazó porque había otro), espere a que termine el que esté en curso y vuelva a lanzar *Desplegar*.
   Si el de este despliegue ya dice `Successful` (terminó después del límite de espera) y no volvió a la imagen anterior, los servidores tienen la versión nueva: compruebe el sitio; no hace falta desplegar otra vez.
2. **Proteja el servicio si no va a corregirlo enseguida:** vuelva a la imagen anterior. `<SHA>` es el commit **completo, de 40 caracteres** (GitHub suele mostrar solo 7: ábralo y cópielo entero) de un despliegue cuyos servidores funcionaron: el que anotó antes de desplegar. Si no lo anotó, `aws ssm get-parameter-history --region us-east-2 --name /carsystem/prod/app/imagen --query 'Parameters[].[LastModifiedDate,Value]' --output text` muestra los anteriores, pero no cuáles funcionaron. Un *Desplegar* en verde solo lo prueba si incluye el paso «Reemplazar los servidores y esperar»; los anteriores quedaban en verde sin comprobarlo.
   Primero compruebe que la imagen existe (ECR guarda las 10 más recientes). Si responde `ImageNotFoundException`, no siga con ese SHA:
   ```bash
   aws ecr describe-images --region us-east-2 --repository-name carsystem-api --image-ids imageTag=<SHA> --query 'imageDetails[0].[imagePushedAt,imageTags]' --output text
   ```
   Después, escríbala:
   ```bash
   aws ssm put-parameter --region us-east-2 --name /carsystem/prod/app/imagen --type String --overwrite --value <SHA>
   ```
   Desde ese momento, los servidores que AWS arranque usan esa versión. La interfaz sigue siendo la nueva hasta el próximo despliegue.
3. **Busque la causa** en los logs del servidor (`/carsystem/prod/api` en CloudWatch). «La base está en la versión…» significa que falta una migración: aplíquela.
4. **Si el reemplazo sigue `InProgress`,** AWS reintenta hasta una hora, y *Desplegar* no arranca mientras tanto. Si solo faltaba la migración, espere: puede terminar bien. Si hay que publicar código nuevo, cancélelo y repita el paso 1 hasta ver `Cancelled`. Cancelar no devuelve los servidores que ya se reemplazaron:
   ```bash
   aws autoscaling cancel-instance-refresh --region us-east-2 --auto-scaling-group-name carsystem-api
   ```
5. **Con la causa corregida,** vuelva a lanzar *Desplegar* y espere a que quede en verde.

### Activar las fotos en un entorno ya desplegado (ADR-008)
El orden importa: con la imagen nueva y la base en una versión anterior a la 7, la API no arranca.
1. **Versión actual y respaldo:** anote el SHA que está funcionando («Despliegue de rutina») y respalde la base: `python -m scripts.respaldo`.
2. **Migraciones v6 y v7** (un solo comando) con el dueño de las tablas (`python -m app.db.cargar`, por el túnel del paso 9 del runbook). La API anterior sigue funcionando con la versión 7.
3. **Terraform (antes de *Desplegar*):** también publica las rutas `/cotizar/`, `/gerencia/clientes/`, `/gerencia/campanas/` y `/gerencia/conocimiento/`; sin este paso CloudFront responde 404 en ellas. `terraform plan -out plan.bin`; debe crear el bucket, su política y el permiso del rol, y cambiar la CSP de CloudFront y la plantilla de lanzamiento (dos variables y el límite de saltos de IMDS), y la espera del reemplazo en el Auto Scaling group (`instance_warmup`). No debe tocar RDS. Si no ha aplicado Terraform desde los cambios de gerencia (PR 17), también cambia la función de rutas de CloudFront (`carsystem-rutas`): es esperado. Luego `terraform apply plan.bin` y `rm plan.bin`: los servidores se reemplazan solos. **Espere a que termine ese reemplazo** antes de seguir; mientras esté en curso, *Desplegar* se detiene sin publicar nada. Repita hasta ver `Successful` y compruebe que el sitio responde. Si muestra `Failed`, `Cancelled` o un estado `Rollback…`, **no despliegue**: revise el motivo (sale junto al estado) y los logs del servidor, corrija y repita este paso:
   ```bash
   aws autoscaling describe-instance-refreshes --region us-east-2 --auto-scaling-group-name carsystem-api --max-records 1 --query 'InstanceRefreshes[0].[Status,StatusReason]' --output text
   ```
   Si la causa no estaba en Terraform (por ejemplo, un valor de SSM), el nuevo `plan` no muestra cambios y nadie inicia otro reemplazo. Inícielo con estas preferencias, que conservan el servidor anterior hasta que el nuevo pase sus comprobaciones, y vuelva a esperar `Successful`:
   ```bash
   aws autoscaling start-instance-refresh --region us-east-2 --auto-scaling-group-name carsystem-api --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}'
   ```
4. **Desplegar** la aplicación (Actions → *Desplegar*) y esperar a que quede en verde. Si falla, vea «Si *Desplegar* falla». La interfaz se publica antes que la API: hasta que termine el reemplazo, el catálogo se ve sin fotos. Si los servidores aún no tienen los cambios de gerencia (PR 17), tampoco funcionan durante ese rato *Cerradas*, la revisión del precio antes de enviar ni *Resultados*.
5. **Probar:** suba una foto en *Precios y reglas* → *Fotos*, véala en el catálogo sin sesión y elimínela.

## Publicar todo lo pendiente
*Desplegar* publica siempre **todo** lo que hay en `main`, y la API no arranca con una base menor que la versión que exige ese `main`. Qué guía seguir depende de una sola cosa: si el pedido web ya está fusionado. Actualice su copia (`git switch main && git pull`) y mire `ls db/migraciones`:

| Su `main` | Pedido web | Siga |
|---|---|---|
| Tiene `v14.sql` | Ya está dentro: **toda publicación lo incluye** | «Publicar el pedido web». Sirve desde cualquier versión de la base y termina en la 14 |
| Llega hasta `v13.sql` | No está | «Publicar hasta la v13, sin el pedido web». Termina en la 13 |

**Si quiere los festivos antes que el pedido web, publique antes de fusionarlo.** El 8 de diciembre de 2026 es festivo: hasta que se publique la v11, el agente de WhatsApp promete llamar ese día en 15 minutos. El orden es: publique `main` hasta la v13 (incluye la v11), compruebe, fusione el pedido web y después publíquelo con su guía.

**Una vez fusionado, no se puede publicar nada sin él.** Un *Desplegar* nuevo toma siempre el `main` de ese momento. Migrar desde una copia anterior tampoco sirve: la base quedaría en la 13 y la API de `main`, que exige la 14, no arrancaría. La única salida es revertir la fusión con un PR y esperar el CI en verde. Por eso, fusiónelo solo cuando estén completas las «Decisiones del dueño antes de empezar» de su guía.

## Publicar hasta la v13, sin el pedido web
**Ya se publicó (2026-12-03).** *Desplegar* terminó con éxito sobre el commit `527da88`, y la dueña informó que migró la base de producción a la versión 13. Para publicar el pedido web, siga «Publicar el pedido web» desde la fila de la 13, después de leer la versión como indica su paso 1.

**Solo si su `main` no tiene `db/migraciones/v14.sql`.** Si la tiene, el pedido web ya está incluido: siga «Publicar el pedido web». Cómo elegir: «Publicar todo lo pendiente», arriba.

Diseño: [DESIGN-TABLAS-01](design/DESIGN-TABLAS-01.md), partes 1 a 4, y [DESIGN-PROD-01](design/DESIGN-PROD-01.md). Los pasos los ejecuta la dueña, en este orden: ningún agente fusiona, migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-TABLAS-01 no los autoriza. Nada de esta sección se ha ejecutado en AWS.

**Esta sección publica todo lo que tenía `main` desde la v8 antes del pedido web:** Vendedores, Productos (migración v9), PQR (migración v10), Proveedores y festivos (migración v11), Equipo y Proceso (migración v12), y Diagnóstico, las publicaciones y las instrucciones de la IA (migración v13). *Desplegar* publica siempre todo `main` y la API de ese `main` no arranca con una base menor que la 13, así que sale junto todo lo que falte. Los pasos son los mismos si la producción está en la versión 8 (lo último que se sabe: la aplicación del commit `eb7ec82`) o si antes se publicó hasta la 11 o hasta la 12: el punto 3 de «Antes de empezar» lo aclara. Los detalles de Productos (mensajes normales, cuándo detenerse y comprobaciones) están en «Publicar la página Productos».

### Antes de empezar
1. **Código.** Su copia local está en `main`, con el CI en verde. `ls db/migraciones` incluye de `v9.sql` a `v13.sql`, y `MIGRACIONES` en `app/db/conexion.py` va de la 4 a la 13 sin saltos. La primera línea de `v13.sql` dice que es la de los problemas de datos (DESIGN-TABLAS-01, parte 4); si habla del pedido web, es una copia vieja de otra rama: deténgase. **Si ya hay una `v14.sql`, deténgase y siga «Publicar el pedido web».**
2. **Conexión.** Túnel, `DATABASE_URL_ADMIN`, `DATABASE_URL` y la función `consulta`, como en los puntos 2 y 3 de «Antes de empezar» de «Publicar el descuento por volumen y la página Marketing».
3. **Versión de producción.**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   ```
   - **8:** siga. El paso 2 aplica de la v9 a la v13 en una sola transacción.
   - **De la 9 a la 12:** siga. El paso 2 aplica solo las que falten: desde la 11, la v12 y la v13; desde la 12, solo la v13. Haga después todos los demás pasos.
   - **Menor que 8:** deténgase y pregunte. `cargar` aplicaría también la v8, que cambia precios. Los cuidados están en «Si la producción está por debajo de la versión 8», en «Publicar el pedido web»; con este `main`, la versión final es 13.
   - **13:** las migraciones ya se aplicaron, o es una base de desarrollo de la rama del pedido web, que también usó ese número. No repita nada: haga las comprobaciones del paso 2. Si todas coinciden, siga con el paso 3; si alguna falla, deténgase y pregunte.
   - **Mayor que 13, o un error:** deténgase y pregunte. Puede ser otra base.

### Pasos
1. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y ejecute `python -m scripts.respaldo`. No migre sin respaldo.
2. **Migraciones v9 a v13 (las que falten),** en la misma terminal: `python -m app.db.cargar`. La v9 agrega dos permisos y dos triggers; la v10, la tabla `pqr`, vacía, con sus permisos; la v11, el permiso de cambiar el nombre de un proveedor, los de agregar, cambiar y borrar festivos, y un trigger de auditoría en `festivos`; la v12, la columna `activo` en `empleados`, con todas las personas activas, los permisos para mantener el equipo y el proceso, y tres triggers de auditoría; la v13, tres columnas vacías en `calidad_datos`, con su restricción y el permiso de escribir solo en ellas. No cambian otros datos y la aplicación anterior sigue funcionando. Qué mensajes son normales y cuándo detenerse: paso 2 de «Publicar la página Productos». Compruebe:
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';            -- 13
   SELECT has_table_privilege('carsystem_api', 'carsystem.pqr', 'INSERT'),
          has_table_privilege('carsystem_api', 'carsystem.pqr', 'DELETE');      -- True | False
   SELECT has_column_privilege('carsystem_api', 'carsystem.proveedores', 'nombre', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.proveedores', 'proveedor_id', 'UPDATE'),
          has_table_privilege('carsystem_api', 'carsystem.festivos', 'INSERT'),
          has_table_privilege('carsystem_api', 'carsystem.festivos', 'UPDATE'),
          has_table_privilege('carsystem_api', 'carsystem.festivos', 'DELETE'); -- True | False | True | True | True
   SELECT COUNT(*) FROM pg_trigger
   WHERE tgname = 'auditar' AND tgrelid = 'carsystem.festivos'::regclass;       -- 1
   ```
   Las de la v12, recién aplicada (si *Equipo* ya se usa, el primer resultado puede ser otro):
   ```sql
   SELECT COUNT(*), bool_and(activo) FROM carsystem.empleados;                  -- 9 | True
   SELECT has_table_privilege('carsystem_api', 'carsystem.empleados', 'INSERT'),
          has_column_privilege('carsystem_api', 'carsystem.empleados', 'activo', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.empleados', 'empleado_id', 'UPDATE'),
          has_table_privilege('carsystem_api', 'carsystem.empleados', 'DELETE');           -- True | True | False | False
   SELECT t, has_table_privilege('carsystem_api', 'carsystem.' || t, 'INSERT'),
          has_table_privilege('carsystem_api', 'carsystem.' || t, 'DELETE'),
          has_table_privilege('carsystem_api', 'carsystem.' || t, 'UPDATE')
   FROM unnest(ARRAY['accesos', 'empleado_herramientas', 'etapa_responsables', 'responsabilidades']) AS t;
                                                                                -- cuatro filas: True | True | False
   SELECT has_column_privilege('carsystem_api', 'carsystem.areas', 'responsabilidad', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.etapas_proceso', 'nombre', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.herramientas', 'nombre', 'INSERT'),
          has_column_privilege('carsystem_api', 'carsystem.herramientas', 'riesgo', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.herramientas', 'nombre', 'UPDATE'); -- True | True | True | True | False
   SELECT tgrelid::regclass AS tabla FROM pg_trigger
   WHERE tgname = 'auditar' AND tgrelid IN ('carsystem.areas'::regclass, 'carsystem.empleados'::regclass,
     'carsystem.herramientas'::regclass, 'carsystem.etapas_proceso'::regclass) ORDER BY 1;
                                                                                -- tres: areas, herramientas y etapas_proceso, en cualquier orden; nunca empleados
   ```
   Las de la v13, recién aplicada (si en *Diagnóstico* ya se resolvió algo, el segundo número del primer resultado puede ser otro):
   ```sql
   SELECT COUNT(*), COUNT(resuelto_en) FROM carsystem.calidad_datos;            -- 46 | 0
   SELECT has_column_privilege('carsystem_api', 'carsystem.calidad_datos', 'resuelto_en', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.calidad_datos', 'resuelto_por', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.calidad_datos', 'nota_resolucion', 'UPDATE'),
          has_column_privilege('carsystem_api', 'carsystem.calidad_datos', 'detalle', 'UPDATE'),
          has_table_privilege('carsystem_api', 'carsystem.calidad_datos', 'INSERT, DELETE');   -- True | True | True | False | False
   SELECT t, has_table_privilege('carsystem_api', 'carsystem.' || t, 'SELECT'),
          has_any_column_privilege('carsystem_api', 'carsystem.' || t, 'INSERT, UPDATE'),
          has_table_privilege('carsystem_api', 'carsystem.' || t, 'DELETE')
   FROM unnest(ARRAY['hist_pqr', 'hist_publicaciones', 'prompts', 'testimonios']) AS t;
                                                                                -- cuatro filas: True | False | False
   SELECT (SELECT COUNT(*) FROM pg_constraint WHERE conname = 'calidad_resuelta' AND conrelid = 'carsystem.calidad_datos'::regclass),
          (SELECT COUNT(*) FROM pg_trigger WHERE tgname = 'auditar' AND tgrelid = 'carsystem.calidad_datos'::regclass);
                                                                                -- 1 | 0: con la restricción y sin trigger de auditoría
   ```
   y el SQL de ese mismo paso 2 de Productos: `True | True | False | False` y dos triggers (esa sección habla de la versión que exige el código: con este `main`, la 13). El último `False` es correcto también desde la v11: la API puede cambiar el nombre de un proveedor, no la fila entera. Si algo no coincide, deténgase. Al terminar, `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel.
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica las rutas `/pqr`, `/gerencia/productos`, `/gerencia/vendedores`, `/gerencia/listas`, `/gerencia/equipo`, `/gerencia/proceso` y `/gerencia/diagnostico` en la función `carsystem-rutas`; sin este paso, esas páginas responden «Página no encontrada». Si ya publicó hasta la v11, las cuatro primeras ya están; si publicó hasta la v12, ya están todas menos `/gerencia/diagnostico`. En los dos casos **el paso sigue siendo obligatorio** por las que faltan. El plan debe cambiar esa función, salvo que ya lo haya aplicado con este `main`. **El plan cambia también la política de encabezados `carsystem-seguridad` de CloudFront:** agrega dos, `Permissions-Policy` y `Cross-Origin-Opener-Policy` (SR-30). Es un cambio en el mismo recurso, no un reemplazo. No aplique si el plan borra o reemplaza algo o toca RDS.
4. **Desplegar** la aplicación y la interfaz, como en «Despliegue de rutina». La interfaz se publica antes que los servidores: hasta que termine el reemplazo, *Diagnóstico*, «Publicaciones de julio a septiembre» (en *Marketing*) e «Instrucciones de la IA» (en *Preguntas de la IA*) muestran un error; el resto de esas dos páginas funciona. Si la versión anterior es la 11 o menor, también *Equipo* y *Proceso* muestran un error. Si es la 8, además *PQR* y *Proveedores y festivos* muestran un error, *Productos* se ve incompleta (no cree ni edite productos) y «Ver conversación» no aparece.
5. **Comprobar.** Lo que ya comprobó al publicar una versión anterior no hace falta repetirlo; lo de *Diagnóstico*, siempre.
   - **PQR:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/pqr` responde 401 (sin sesión). Con un asesor y con gerencia, *PQR* abre y, con el estado «Todas», muestra las 10 históricas. No registre una PQR de prueba: no se puede borrar, solo cerrar.
   - **Productos:** la lista «Cómo comprobarlo, con *Desplegar* en verde» de su sección, incluidas la foto real y Make.
   - **Vendedores:** el punto 3 de «Publicar la página Vendedores y las conversaciones de WhatsApp».
   - **Proveedores y festivos:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/festivos` responde 401 (sin sesión); si responde 404, todavía atiende la versión anterior. Con gerencia, *Gerencia › Proveedores y festivos* muestra los festivos, y en la pestaña *Proveedores*, cada uno con sus referencias. Con un asesor, la página dice que no está disponible para su rol.
   - **Equipo y Proceso:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/empleados` responde 401 (sin sesión); si responde 404, todavía atiende la versión anterior. Con gerencia, *Gerencia › Equipo* muestra las 9 personas del expediente, las cinco áreas y las herramientas, y *Gerencia › Proceso*, las 9 etapas con sus responsables. Con un asesor, las dos páginas dicen que no están disponibles para su rol. No agregue una persona ni una herramienta de prueba: no se pueden borrar.
   - **Encabezados:** `curl -sI https://<dominio>.cloudfront.net/ | grep -iE 'permissions-policy|cross-origin-opener'` muestra los dos, y `https://<dominio>.cloudfront.net/api/docs` responde 404: con HTTPS la API ya no publica su documentación.
   - **Diagnóstico, publicaciones e instrucciones:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/calidad-datos` responde 401 (sin sesión); si responde 404, todavía atiende la versión anterior. Con gerencia, *Gerencia › Diagnóstico* muestra «46 pendientes de 46» y, en la pestaña *Entrevistas*, 9 personas; *Marketing*, al final, «22 publicaciones»; y *Preguntas de la IA*, debajo de las preguntas, «Archivo en uso: borrador_v1.md». Con un asesor, las tres páginas dicen que no están disponibles para su rol. No marque un problema como resuelto solo para probar: se puede deshacer, pero los dos eventos quedan en la auditoría, que no se borra.
   - **Desactive en *Equipo* a quien ya no trabaje en la empresa,** si hay alguien. Su cuenta de acceso se desactiva aparte, en *Usuarios*, y si recibe compras por WhatsApp, también en *Vendedores*.
   - **Cargue los festivos que falten.** La base trae los de julio a diciembre de 2026, hasta el 25 de diciembre, y la página avisa «Faltan los festivos de 2027…» hasta que haya uno de ese año. El aviso desaparece con el primero: cárguelos todos. Un festivo se registra a más tardar el día anterior.

**Qué cambia para los clientes y los indicadores:** desde que los servidores usan la versión nueva, en un festivo el agente de WhatsApp promete llamar el siguiente día de atención, no en 15 minutos. El 8 de diciembre de 2026 es festivo y ya está en la base: si para entonces no está publicada la v11 o una posterior, ese día el agente promete llamar en 15 minutos. Las horas hábiles de KPI-01 pueden bajar, porque ya no cuentan los festivos, tampoco los pasados; las horas corridas no cambian. Si la v11 ya estaba publicada, todo eso ya rige: la v12 y la v13 no cambian nada para los clientes ni para los indicadores. Desde la v12, una persona inactiva en *Equipo* no se puede elegir como responsable de una PQR.

**Para revertir,** publique la versión anterior (nivel 1 de «Revertir», en la sección de Productos), la del SHA que anotó. Funciona con la base en la versión 13, que no se baja: las columnas, los permisos y los triggers pueden quedarse. Los datos guardados se conservan.
- **En cualquier caso,** desaparecen *Diagnóstico*, las publicaciones de *Marketing* y las instrucciones de *Preguntas de la IA*. Los problemas resueltos y sus notas siguen en la base y vuelven a verse con la versión nueva.
- **Si vuelve a la aplicación de la v12,** todo lo demás sigue.
- **Si vuelve a la aplicación de la v11 o una anterior,** desaparecen también *Equipo* y *Proceso*. Lo que se cambió en ellas sigue en la base y vuelve a verse con la versión nueva.
- **Si vuelve a la aplicación de la v11,** *PQR* y *Proveedores y festivos* siguen. Esa versión no conoce `activo`: ofrece otra vez como responsables de una PQR a las personas inactivas.
- **Si vuelve a la aplicación de la v8,** vuelve también a prometer llamadas en festivos; los festivos y los nombres de proveedor ya cambiados se conservan. La tabla `pqr` queda sin uso y **no se borra**: las PQR registradas no se ven hasta volver a la versión nueva.

**Respaldos.** Un respaldo con PQR registradas solo se restaura con código que incluya la v10. Uno tomado con la base en la versión 13 se restaura con código que incluya la v13: el código anterior no crea las tres columnas de `calidad_datos`, así que se pierde qué problemas estaban resueltos, con sus notas, y la copia queda marcada con la versión 13 sin tenerla. Con uno de la versión 12 y código anterior a la v12 pasa lo mismo con la columna `activo`: se pierde quién estaba inactivo. Al revés sí: uno anterior se restaura con el código nuevo, con todos los problemas pendientes y, si es anterior a la v12, con todas las personas activas.

**Después, para publicar el pedido web:** fusiónelo en `main` y siga «Publicar el pedido web» desde la fila de la versión 13. Solo aplica la v14.

## Publicar la página Vendedores y las conversaciones de WhatsApp
Por sí sola no cambia la base, pero *Desplegar* publica todo `main`, que ya incluye las migraciones v9 (*Productos*), v10 (*PQR*), v11 (*Proveedores y festivos*), v12 (*Equipo* y *Proceso*), v13 (*Diagnóstico*) y v14 (pedido web): la API nueva no arranca con una base menor que la 14. Empiece por «Publicar todo lo pendiente», que dice qué guía seguir para publicar todo a la vez, y haga también la comprobación del punto 3 de aquí.
1. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/gerencia/vendedores`; sin este paso, la página responde «Página no encontrada».
2. **Desplegar,** como en «Despliegue de rutina». Mientras se reemplazan los servidores, la interfaz nueva trabaja con la API anterior: «Ver conversación» no aparece hasta que terminen.
3. **Comprobar** con un usuario de gerencia: *Gerencia › Vendedores* muestra los vendedores, y la bandeja muestra «Ver conversación» en una solicitud abierta con mensajes. Con un asesor, la página dice que no está disponible para su rol.

Para revertir, publique la versión anterior: no hay datos que deshacer.

## Publicar el pedido web
Decisión: [ADR-009](architecture/decisions/ADR-009-pedido-web.md). Diseño: [pedido-web.md](design/pedido-web.md). Los pasos los ejecuta el dueño, en este orden y el mismo día: ningún agente migra producción, aplica Terraform, edita Make ni despliega (GOV-AUTH-006). APR-PEDIDO-WEB-01 no los autoriza.

**Esta guía publica todo lo que falte en producción,** porque `python -m app.db.cargar` aplica juntas las migraciones pendientes y *Desplegar* publica todo `main`:

| Migración | Qué trae | Qué cambia en la base | Sección con el detalle |
|---|---|---|---|
| v6 y v7 | Fotos, campañas y preguntas de la IA | Tablas y permisos | «Activar las fotos en un entorno ya desplegado» |
| v8 | Descuento por volumen y *Marketing* | **Cambia precios** | «Publicar el descuento por volumen y la página Marketing» |
| v9 | *Productos* | Dos permisos y dos triggers | «Publicar la página Productos» |
| v10 | *PQR* | Tabla `pqr`, vacía | «Publicar la página PQR» |
| v11 | *Proveedores y festivos* | Permisos y un trigger | «Publicar hasta la v13, sin el pedido web» |
| v12 | *Equipo* y *Proceso* | Una columna, permisos y tres triggers | «Publicar hasta la v13, sin el pedido web» |
| v13 | *Diagnóstico*, publicaciones e instrucciones de la IA | Tres columnas vacías, una restricción y un permiso | «Publicar hasta la v13, sin el pedido web» |
| v14 | Pedido web | Tabla `pedidos` y vista `disponible_actual` | Esta |
| — | *Vendedores* y conversaciones de WhatsApp | Nada | «Publicar la página Vendedores…» |

Todo se hace **una sola vez**, en el orden de los pasos: un respaldo, una migración, un Terraform y un *Desplegar*. La aplicación nueva no arranca con una base menor que la 14; la anterior sí funciona con la base en 14.

Las consultas SQL, la salida de `--probar` y la restauración con el código anterior se ensayaron el 2026-12-03 en copias locales con datos sintéticos y un superusuario. Lo que depende de AWS, GitHub, Make o WhatsApp **no se ha ejecutado**.

### Decisiones del dueño antes de empezar
No empiece si falta alguna:
- [ ] **Costo del domicilio (PD-02).** Hoy la página dice que el asesor lo informa al llamar. Decida si se publica así.
- [ ] **Texto de la autorización de datos (PD-08):** lo revisa quien responda por la Ley 1581. Anote qué versión aprobó y cuándo: la base guarda la fecha de cada autorización, no el texto.
- [ ] **Archivos de `respaldos/`:** quién los borra y en qué plazo. Desde esta versión traen teléfonos y direcciones en texto legible, y nada los borra solo.
- [ ] **Riesgos residuales** TH-15, TH-16, TH-19 y TH-20 ([modelo de amenazas](security/threat-model.md)): aceptados, con nombre y fecha.
- [ ] **Procedimiento de crédito (SR-34):** el personal lo conoce. Antes de confirmar un pedido web de un cliente con crédito, o de cerrarlo como venta, llama a un contacto que ya estaba en los registros de la empresa, **nunca al teléfono del pedido**, o exige pago de contado.
- [ ] **Festivos cargados.** La reserva sin confirmar dura hasta el cierre del siguiente día de atención y salta los domingos y los festivos registrados (PD-03): un pedido del lunes 2026-12-07 aparta hasta el miércoles 9, a las 6:00 p. m. Uno que falte cuenta como día normal, y registrarlo después no cambia las reservas que ya existen. La base trae los de 2026. Los de 2027 se registran **antes del primer pedido del 2026-12-31**, porque el 1 de enero es festivo, y cada uno, a más tardar el día anterior. Se registran en *Proveedores y festivos*, al terminar el paso 6.
- [ ] **Cuentas de quienes ya no trabajan:** desactívelas en *Usuarios* antes de publicar. Desactivar a la persona en *Equipo* no cierra su cuenta: seguiría viendo el teléfono y la dirección de los pedidos abiertos y recibiría sus avisos por correo.
- [ ] **Aviso al personal:** no cerrar pedidos web, ni registrar PQR, ni crear o editar productos, proveedores, festivos o personas del equipo, desde que empieza *Desplegar* hasta que quede en verde y recarguen la página. El servidor anterior no comprueba que el total sea el que aceptó el cliente.

### Pasos
1. **Código y conexión.** Haga «Antes de empezar» de la sección siguiente (Marketing): `main` con el CI en verde, túnel, las dos variables, la función `consulta` y la lectura de la versión y del margen. Las paradas sobre el **margen** valen aquí: si la base está en una versión menor que 8, esta publicación también cambia precios. Para la **versión** no use la lista de esa sección, sino esta comparación con la que exige el código (al escribir esta guía, **14**):
   ```bash
   python -c 'from app.db.conexion import VERSION; print(VERSION)'
   ```
   **Si da más de 14 o `ls db/migraciones` muestra una `v15.sql`, esta guía quedó atrás: deténgase y siga la de esa versión. Si da 13, su `main` no tiene el pedido web: siga «Publicar hasta la v13, sin el pedido web».** `MIGRACIONES`, en el mismo archivo, va de 4 a 14 sin saltos.
   Mire también qué hay en la base. El número solo no basta:
   ```sql
   SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'
                  AND table_name = 'reglas_precio' AND column_name = 'subtotal_minimo_cop') AS volumen,
          has_table_privilege('carsystem_api', 'carsystem.compatibilidades', 'DELETE') AS productos,
          to_regclass('carsystem.pqr') AS pqr,
          has_table_privilege('carsystem_api', 'carsystem.festivos', 'INSERT') AS festivos,
          EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'
                  AND table_name = 'empleados' AND column_name = 'activo') AS equipo,
          EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'
                  AND table_name = 'calidad_datos' AND column_name = 'resuelto_en') AS diagnostico,
          to_regclass('carsystem.pedidos') AS pedidos,
          EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'
                  AND table_name = 'pedidos' AND column_name = 'nombres_productos') AS nombres;
   ```
   Compare la versión y estos ocho datos, que salen en el mismo orden, con la tabla:

   | Versión | `volumen` | `productos` | `pqr` | `festivos` | `equipo` | `diagnostico` | `pedidos` | `nombres` | Qué hacer |
   |---|---|---|---|---|---|---|---|---|---|
   | Menor que 8 | `False` | `False` | `None` | `False` | `False` | `False` | `None` | `False` | Siga, y haga además «Si la producción está por debajo de la versión 8», abajo: **cambian precios** |
   | 8 | `True` | `False` | `None` | `False` | `False` | `False` | `None` | `False` | Siga: el paso 3 aplica de la v9 a la v14 |
   | 9 | `True` | `True` | `None` | `False` | `False` | `False` | `None` | `False` | Siga: el paso 3 aplica de la v10 a la v14 |
   | 10 | `True` | `True` | `carsystem.pqr` | `False` | `False` | `False` | `None` | `False` | Siga: el paso 3 aplica de la v11 a la v14 |
   | 11 | `True` | `True` | `carsystem.pqr` | `True` | `False` | `False` | `None` | `False` | Siga: el paso 3 aplica la v12, la v13 y la v14 |
   | 12 | `True` | `True` | `carsystem.pqr` | `True` | `True` | `False` | `None` | `False` | Siga: el paso 3 aplica la v13 y la v14 |
   | 13 | `True` | `True` | `carsystem.pqr` | `True` | `True` | `True` | `None` | `False` | Siga: el paso 3 aplica solo la v14 |
   | 14 | `True` | `True` | `carsystem.pqr` | `True` | `True` | `True` | `carsystem.pedidos` | `True` | Las migraciones ya se aplicaron. Haga las comprobaciones del paso 3 y siga con el 4 |

   **Con cualquier otra combinación, deténgase y pregunte.** `cargar` solo mira el número y no aplicaría la migración que falta: por ejemplo, con 14 y `nombres`, `festivos`, `equipo` o `diagnostico` en `False`, con 14 y `pedidos` en `None`, o con 8 o más y `volumen` en `False`. También deténgase si la versión es mayor que la del código o sale un error como «relation … does not exist»: puede ser otra base.

   **`pedidos` en `carsystem.pedidos` en una fila que no es la de la versión 14** es una base **de desarrollo** que ya tenía los pedidos web de esta rama, cuando su migración se llamaba de v9 a v13. Puede decir de 9 a 13, o 14 si alguien ya ejecutó `cargar`, y le falta algo de *Productos*, *PQR*, *Proveedores y festivos*, *Equipo* y *Proceso*, *Diagnóstico* o la columna de los nombres. `cargar` no la arregla: no aplica las migraciones con un número que la base ya pasó, y la tabla que ya existe no recibe la columna nueva.
   - **Primero mire a qué servidor apunta `DATABASE_URL_ADMIN`.** Esto lo muestra sin la contraseña:
     ```bash
     python -c 'import os; from psycopg.conninfo import conninfo_to_dict as c; d = c(os.environ["DATABASE_URL_ADMIN"]); print(d.get("host"), d.get("hostaddr"), d.get("port"), d.get("dbname"))'
     ```
     Con el túnel de esta guía sale el nombre del servidor de AWS y `127.0.0.1`: **es producción**. Si solo sale `127.0.0.1` o `localhost`, cierre los túneles y repita la consulta del paso: si ya no conecta, no era local.
   - **Solo si es una base local de su equipo (`127.0.0.1` o `localhost`, sin túnel) y nadie usa sus datos,** créela de nuevo: borre esa base y cárguela vacía, como en «Ejecución local». Se pierde lo que tenía.
   - **Si es Supabase, cualquier otro servidor, o tiene datos que alguien usa, no la borre:** haga un respaldo (`python -m scripts.respaldo`) y pregunte.
   - **Si es la de producción, deténgase y pregunte:** nunca la cree de nuevo. Producción no ha tenido la tabla `pedidos`, así que ese estado significa que algo no es lo que parece: otra base, o un cambio que nadie registró.
2. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y siga el paso 1 de «Publicar el descuento por volumen…», con sus paradas. No migre sin respaldo.
3. **Migraciones: v8 (marketing), v9 (productos), v10 (PQR), v11 (proveedores y festivos), v12 (equipo y proceso), v13 (diagnóstico) y v14 (pedido web).** Un solo comando aplica las que falten, en ese orden y en una sola transacción:
   ```bash
   python -m app.db.cargar
   ```
   **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.`, los conteos con `OK` (para productos, existencias y clientes dice `esperado 12 o más`) y el código de salida 0. La aplicación anterior sigue funcionando.
   **Deténgase** si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale un `ERR` en cualquier tabla, también en `clientes`: hay menos filas que las iniciales, o cambió una tabla que la aplicación no toca;
   - sale `Traceback`. Lea la versión con el SQL de abajo: si sigue en la que anotó, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.

   **Cómo comprobarlo:**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   SELECT to_regclass('carsystem.pedidos') AS pedidos, to_regclass('carsystem.disponible_actual') AS vista, to_regclass('carsystem.pqr') AS pqr,
          EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'carsystem'
                  AND table_name = 'pedidos' AND column_name = 'nombres_productos') AS nombres;
   SELECT grantee, string_agg(privilege_type, ', ' ORDER BY privilege_type) AS permisos
   FROM information_schema.role_table_grants WHERE table_schema = 'carsystem' AND table_name = 'pedidos' GROUP BY grantee;
   SELECT count(*) AS triggers FROM pg_trigger WHERE tgrelid = 'carsystem.pedidos'::regclass AND NOT tgisinternal;
   SELECT pg_get_userbyid(defaclrole) AS rol, defaclnamespace::regnamespace AS esquema, defaclobjtype AS tipo, defaclacl AS permisos
   FROM pg_default_acl;
   ```
   - La versión es la que exige el código (14), existen las dos tablas y la vista, y `nombres` es `True` (la columna `pedidos.nombres_productos`). **Deténgase** si falta algo, aunque el número esté bien.
   - `triggers` es 0: con el de auditoría, el teléfono y la dirección quedarían copiados en una tabla que no se puede borrar. **Deténgase** si hay alguno.
   - En `pedidos`, `carsystem_api` tiene `INSERT, SELECT, UPDATE`, sin `DELETE`. El único otro rol es el dueño.
   - `pg_default_acl` no da permisos sobre tablas nuevas (`tipo` = `r`) del esquema `carsystem`, ni para todos los esquemas (`esquema` = `-`). **Deténgase** si aparece alguno para un rol distinto del dueño: ese rol leería teléfonos y direcciones.

   Haga también el SQL del paso 2 de «Publicar la página Productos»: los dos permisos y los dos triggers de la v9, el de «Publicar la página PQR»: `True | False`, y los dos de festivos y proveedores del paso 2 de «Publicar hasta la v13, sin el pedido web»: `True | False | True | True | True` y 1, y todas las de la v12 y la v13 de ese mismo paso. **Deténgase** si algo no coincide. Si la base estaba en una versión menor que 8, haga además las comprobaciones de precios del paso 2 de «Publicar el descuento por volumen…».

   **Al terminar, cierre la conexión:** ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel (Ctrl+C). El túnel pasa por un servidor que *Desplegar* reemplaza (y Terraform también, si cambia la plantilla de lanzamiento): se cortaría solo. Para el SQL del paso 8 se prepara otra vez («Volver a preparar la conexión», abajo).
4. **Terraform** (en `infra/prod`), **antes de publicar la interfaz**: `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Debe cambiar la función `carsystem-rutas` de CloudFront, con `/pedido` y las demás páginas que falten: `/pqr`, `/gerencia/productos`, `/gerencia/vendedores`, `/gerencia/listas`, `/gerencia/equipo`, `/gerencia/proceso`, `/gerencia/diagnostico` y `/marketing`. **Si no lo aplicó al publicar hasta la v13, el plan cambia también la política de encabezados `carsystem-seguridad` de CloudFront:** agrega dos, `Permissions-Policy` y `Cross-Origin-Opener-Policy` (SR-30). Es un cambio en el mismo recurso, no un reemplazo. Sin este paso, los enlaces de los pedidos y esas páginas muestran «Página no encontrada». **No aplique y pregunte** si el plan borra o reemplaza algo o toca RDS. Qué más es normal y cuándo no aplicar: paso 3 de la sección siguiente.
   - **IPv6 en la entrada:** debe estar apagado. El código no lo enciende (`is_ipv6_enabled` no aparece en `infra/`). Compruébelo en la distribución: `aws cloudfront get-distribution-config --id <CLOUDFRONT_ID> --query DistributionConfig.IsIPV6Enabled` responde `false`. Si responde `true`, revise BR-20 antes de seguir: el límite diario cuenta redes /64, y quien tenga una red mayor obtiene muchas.
   - **`SECRET_KEY`:** todos los servidores usan el mismo valor, el de `/carsystem/prod/app/SECRET_KEY`. No lo cambie durante la publicación: los enlaces ya enviados dejarían de servir, y con dos valores a la vez fallarían según el servidor que responda.
5. **Make, antes de *Desplegar*** ([make-correos.md](make-correos.md)). La API nueva usa estas rutas desde el primer pedido, y Make responde 200 aunque falte una:
   - **`aviso_asesor`:** agregue `motivo` a la llave de duplicados (`solicitud_id` + `tipo` + `motivo`). Sin eso, se pierde el aviso del pedido de una solicitud que ya había avisado.
   - **`pedido`:** cree la ruta, con su correo. Inserte el `nombre` **como texto** (`escapeHTML` si el correo es HTML): lo escribió quien cotizó.
   - **Nombre de los productos:** `items[].producto` lo escribe ahora gerencia y puede llevar `<` o `&`. Revise que `respuesta` y `pedido`, en el escenario que está **activo**, lo inserten con `escapeHTML()` (punto 6 del paso 12 de [make-paso-a-paso.md](make-paso-a-paso.md)). Hágalo antes de crear o renombrar productos.
   - **Historial de ejecuciones:** revise cuánto tiempo guarda Make los datos que recibe. Trae nombre, correo y el enlace del pedido, que sirve para pedir hasta que vence la cotización.
   - **Instrucciones del agente:** agregue una línea sobre `pedido_web`, por ejemplo: «Si el contexto trae `pedido_web: true`, el cliente ya pidió en la web: no ofrezcas comprar ni cambiar productos por WhatsApp; para cambiar los datos de entrega, dile que un asesor le ayuda». La API ya rechaza esos cambios; la línea evita que el agente los ofrezca.

   **Cómo comprobarlo:** envíe estos datos ficticios al webhook del escenario **activo**, desde una terminal en su equipo. Cambie solo el correo, por uno suyo. La dirección del webhook es un secreto: se pide sin mostrarla y no queda en el historial.
   ```bash
   read -rs URL_MAKE
   CORREO='<su correo>'
   ID=-1
   curl -sS -w ' %{http_code}\n' -H 'Content-Type: application/json' "$URL_MAKE" -d '{"tipo":"pedido","correo":"'"$CORREO"'","nombre":"<b>Prueba</b>","solicitud_id":'"$ID"',"codigo":"COT-AAAAA","items":[{"sku":"FR-101","producto":"Disco <i>de prueba</i> & más","cantidad":2,"precio_unitario":100000}],"total":200000,"entrega":"recoger","plazo":"en los próximos 15 minutos","pedido_url":"https://example.com/pedido/#prueba"}'
   for MOTIVO in 'Prueba: entró a la bandeja' 'Pedido web por confirmar'; do
     curl -sS -w ' %{http_code}\n' -H 'Content-Type: application/json' "$URL_MAKE" -d '{"tipo":"aviso_asesor","destinatarios":["'"$CORREO"'"],"solicitud_id":'"$ID"',"urgencia":null,"motivo":"'"$MOTIVO"'","enlace":"https://example.com"}'
   done
   ```
   - **`solicitud_id` es negativo a propósito.** Los números reales empiezan en 1 y `solicitud_id` + `tipo` es la llave de duplicados: con uno real, Make filtraría después el correo de ese cliente. Para repetir la prueba use `ID=-2`, `-3`…, porque el mismo número ya quedó registrado.
   - Las tres respuestas terminan en 200. Eso solo dice que Make recibió los datos: mire los correos.
   - Llega **un** correo `pedido` que muestra `<b>Prueba</b>` y `<i>de prueba</i>` como texto, sin negrita ni cursiva.
   - Llegan **dos** correos `aviso_asesor`. Si llega uno, falta `motivo` en la llave.
   - Repita el primer `curl` sin cambiar `ID`: no debe llegar otro correo.

   Deje esa terminal abierta para el paso 7 o ejecute `unset URL_MAKE CORREO ID`.
6. **Desplegar** (Actions → *Desplegar*, sobre `main`) y esperar a que quede en verde. Publica la interfaz, con la página `/pedido/`, y después los servidores: así la página existe antes de que la API nueva envíe el primer enlace. Mientras se reemplazan, las dos versiones responden a la vez: **nadie cierra pedidos web**. La bandeja nueva funciona con la API anterior, pero no muestra pedidos hasta que termine. Durante esos minutos también valen los avisos del paso 4 de «Publicar la página Productos» y, si *Marketing* no estaba publicada, los del paso 4 de su sección: **nadie crea ni edita productos ni reglas de precio** hasta que termine y recargue la página. *PQR*, *Proveedores y festivos*, *Equipo*, *Proceso* y *Diagnóstico* muestran un error, igual que las publicaciones de *Marketing* y las instrucciones de *Preguntas de la IA*, y «Ver conversación» no aparece hasta entonces.
   **Si queda en rojo,** siga «Si *Desplegar* falla».
   **Cómo comprobarlo, con *Desplegar* en verde:**
   - `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/pedido/` responde 200.
   - `curl -s https://<dominio>.cloudfront.net/api/pedido` responde «Este enlace no es válido.» Si dice otra cosa, todavía atiende la versión anterior.
   - Las listas «Cómo comprobarlo, con *Desplegar* en verde» de las páginas que se publican por primera vez: *Productos* (paso 4 de su sección), *PQR* («Comprobar», en la suya), los encabezados, *Proveedores y festivos*, *Equipo*, *Proceso* y *Diagnóstico* (paso 5 de «Publicar hasta la v13, sin el pedido web», con la carga de los festivos que falten), *Vendedores* (punto 3 de la suya) y *Marketing* (paso 4 de la suya).
7. **Make, después de *Desplegar*:** agregue el botón «Confirmar pedido» al correo `respuesta`, solo si `pedido_url` trae un valor. La API anterior no lo enviaba: puesto antes, el botón habría quedado sin enlace.
   **Cómo comprobarlo,** en la terminal del paso 5 (si la cerró, repita las tres primeras líneas): llegan dos correos, uno con el botón y otro sin él. Para repetirla, use otros números negativos. Al final se borran las variables:
   ```bash
   for CASO in '-101 ,"pedido_url":"https://example.com/pedido/#prueba"' '-102 '; do
     curl -sS -w ' %{http_code}\n' -H 'Content-Type: application/json' "$URL_MAKE" -d '{"tipo":"respuesta","correo":"'"$CORREO"'","nombre":"Prueba","solicitud_id":'"${CASO%% *}"',"codigo":"COT-AAAAA","precio_total":200000,"vigencia_hasta":"2026-12-31T00:00:00Z","items":[{"sku":"FR-101","producto":"Disco","cantidad":2,"precio_unitario":100000}],"mensaje":"Correo de prueba"'"${CASO#* }"'}'
   done
   unset URL_MAKE CORREO ID MOTIVO CASO
   ```
8. **Prueba con pedidos reales.** Primero haga «Volver a preparar la conexión» (abajo): los servidores son otros. Use una referencia con varias unidades y un correo suyo. Aparta unidades y cuenta en los indicadores.
   - **Antes de dar por terminada la publicación,** complete las listas del paso 6: la de *Productos* (paso 4 de su sección, con la foto real), la de *PQR*, la de *Proveedores y festivos*, la de *Equipo* y *Proceso*, la de *Diagnóstico*, la de *Vendedores* y, **si la base estaba por debajo de la 8**, la de *Marketing* (paso 4 de «Publicar el descuento por volumen…»): `/api/marketing`, las reglas y el margen en *Precios y reglas*, y el pedido de 2 MO-202 por $831.600. Solo entonces avise que ya se pueden registrar PQR y crear y editar productos y reglas de precio, con la página recargada.
   - Pida un precio en la web y confirme el pedido. Llegan el correo al cliente y el aviso al personal.
   - En la bandeja sale primero, con «Pedido web» y «teléfono sin verificar». Confírmelo: pasa a *Por cerrar*, y *Existencias* muestra las unidades reservadas.
   - Abra el enlace del cliente varias veces: siempre responde. Si a veces dice «Este enlace no es válido», los servidores tienen distinta `SECRET_KEY`.
   - **`REDES_PROXY`:** haga otro pedido desde **otra red** (por ejemplo, los datos del celular). En CloudWatch (`/carsystem/prod/api`) no debe aparecer «Una petición llegó desde una red de REDES_PROXY sin CloudFront-Viewer-Address válida». En la base debe haber dos claves distintas, una por red. Son direcciones IP: no las comparta.
     ```sql
     SELECT clave, count(*) FROM carsystem.eventos_limite WHERE clave LIKE 'pedido24h:%' GROUP BY clave;
     ```
     Una sola clave para las dos redes significa que todos los clientes comparten los 3 pedidos del día: corríjalo antes de anunciar el servicio.
   - **Dirección falsificada.** Una sola petición, contra su propio dominio:
     ```bash
     curl -s -o /dev/null -w '%{http_code}\n' -X POST https://<dominio>.cloudfront.net/api/auth/login \
       -H 'Content-Type: application/json' -H 'CloudFront-Viewer-Address: 203.0.113.7:443' -d '{"usuario":"prueba-humo","contrasena":"x"}'
     ```
     Responde 401. Antes de un minuto, `SELECT count(*) FROM carsystem.eventos_limite WHERE clave = 'login:203.0.113.7';` debe dar 0: CloudFront puso la dirección real. Si da 1, **deténgase:** cualquiera se salta los límites.
   - **Agente de WhatsApp, una vez cada una:** envíe el saludo que abre la página del pedido («Hola, tengo una pregunta sobre mi pedido o cotización COT-…») y pida cambiar la dirección de entrega. El agente no debe decir que la cambió ni ofrecer otra compra.
   - Cierre las solicitudes de prueba como perdidas: liberan las unidades. El enlace del cliente dice «Cancelado».

   Al terminar, ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel.

### Volver a preparar la conexión
Hace falta después de cada reemplazo de servidores: el del paso 6, el de Terraform si cambió la plantilla, y el de volver a la versión anterior.
1. **Busque el servidor nuevo.** El identificador que usó antes ya no existe. Elija uno que diga `InService` y `Healthy`:
   ```bash
   aws autoscaling describe-auto-scaling-groups --region us-east-2 --auto-scaling-group-names carsystem-api --query 'AutoScalingGroups[0].Instances[].[InstanceId,LifecycleState,HealthStatus]' --output text
   ```
2. **Abra el túnel** con el comando del paso 9.2 del runbook y ese identificador. Déjelo abierto.
3. **En otra terminal,** en la raíz del repositorio y con el entorno de Python activo, exporte las dos variables con las cuatro primeras líneas del paso 9.4 (de `read -rs CLAVE_OWNER` a `unset CLAVE_OWNER`). **No ejecute `cargar`.**
4. **Pegue otra vez la función `consulta`** («Antes de empezar», punto 3, de la sección siguiente): solo existe en la terminal donde se pegó.
5. **Compruebe que es la base correcta:** `SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';` da la versión del paso 3.

Al terminar, `unset DATABASE_URL_ADMIN DATABASE_URL` y Ctrl+C en el túnel.

### Si la producción está por debajo de la versión 8
`cargar` aplica también la v8, que cambia precios, y, por debajo de la 7, las de las fotos y las campañas. Publicar primero la v8 sola ya no es posible: `main` trae todas. Siga los mismos pasos y, además:
1. **Antes del respaldo:** la regla de **margen** de «Publicar el descuento por volumen…», «Antes de empezar», punto 4. Si es mayor que 36,99, no hay ninguna o hay duda, **deténgase y pregunte:** la v8 bajaría el precio mínimo.
2. **Por debajo de la 7,** siga también «Activar las fotos en un entorno ya desplegado». Su migración y su Terraform son los mismos de los pasos 3 y 4: hágalos una sola vez. El plan trae el bucket de fotos y el reemplazo de los servidores: espere `Successful` antes del paso 6.
3. **Desde el paso 3 rige el margen del 27 %,** aunque la aplicación anterior siga activa («Qué cambia desde este paso», en el paso 2 de la sección del descuento). Avise al personal.
4. **Después del paso 3:** 36,99 y tres tramos activos, y `precio_minimo('EL-401')`, con el SQL del paso 2 de esa sección. **Deténgase** si falta alguna regla.
5. **Durante el paso 6:** nadie crea ni edita reglas de precio hasta que termine y recargue la página. *Precios y reglas* muestra unos minutos los tramos como «Pedidos desde $0»: no los corrija, están bien («Es normal durante esos minutos», paso 4 de la sección del descuento).
6. **Después del paso 6:** la lista «Cómo comprobarlo, con *Desplegar* en verde» de ese mismo paso 4, completa.

### Volver a la versión anterior al pedido web
La versión anterior funciona con la base migrada: no deshaga las migraciones ni borre la tabla. La base se queda en 14. Pero **no muestra los pedidos, no respeta sus reservas, no abre los enlaces de los clientes y no borra los datos de entrega.**

1. **Atienda los pedidos abiertos antes de volver.** Mientras la bandeja nueva funcione, hable con cada cliente y cierre la solicitud: como venta si ya se entregó, o como perdida si no. **Si el cliente tiene crédito, no llame al teléfono del pedido** (SR-34): hable con un contacto que ya esté en los registros de la empresa, o exija pago de contado antes de entregar. Si no alcanza a cerrar alguno, avísele al cliente y anote dónde corresponda el número de la solicitud: en la versión anterior sale como una cotización más, y otra persona puede vender sus unidades. Esta consulta los lista sin datos de contacto, y dice quién tiene crédito. Prepare antes la conexión («Volver a preparar la conexión», arriba):
   ```sql
   SELECT s.solicitud_id, s.codigo, c.dias_credito, p.entrega, p.confirmado_en IS NOT NULL AS confirmado, p.reservado_hasta
   FROM carsystem.pedidos p JOIN carsystem.solicitudes s USING (solicitud_id) JOIN carsystem.clientes c USING (cliente_id)
   WHERE s.estado = 'precio_enviado' ORDER BY s.solicitud_id;
   ```
   **Guarde los números.** Los pedidos que entren después se atienden en el paso 4.
2. **En Make,** quite el botón «Confirmar pedido» del correo `respuesta`. Los correos ya enviados conservan un enlace que dejará de abrir.
3. **Publique la versión anterior** con los niveles 2 y 3 de «Revertir» (sección siguiente). Los precios no cambian con esto: si también quiere los anteriores, haga el nivel 1. Si esa versión tampoco incluía *Productos*, desaparece la página, pero los productos creados siguen en el catálogo; sus permisos pueden quedarse («Revertir» de su sección). Si tampoco incluía *PQR*, las PQR registradas no se ven hasta publicar de nuevo esta versión; la tabla `pqr` **no se borra**. Si tampoco incluía *Proveedores y festivos*, el agente vuelve a prometer llamadas en festivos; los que se registraron se conservan. Si tampoco incluía *Equipo* y *Proceso*, esas páginas desaparecen, sus datos se conservan y las PQR vuelven a ofrecer a las personas inactivas. Si tampoco incluía *Diagnóstico*, desaparecen esa página, las publicaciones y las instrucciones; los problemas resueltos y sus notas se conservan.
4. **Atienda los pedidos que llegaron durante el regreso.** Pueden entrar hasta que se apague el último servidor nuevo, y la bandeja anterior no muestra su teléfono ni su dirección.
   - Prepare la conexión otra vez: el paso 3 reemplazó los servidores. Repita la consulta del paso 1 y separe los números que no estaban.
   - **Con crédito (`dias_credito` mayor que 0):** no necesita el teléfono del pedido. Hable con un contacto que ya esté en los registros de la empresa.
   - **Sin crédito:** si la solicitud tiene correo, la bandeja anterior lo muestra; escríbale. Si no tiene, o es urgente, lea los datos de **ese** pedido, uno a la vez, y llámelo:
     ```sql
     SELECT telefono, entrega, municipio, direccion, notas FROM carsystem.pedidos WHERE solicitud_id = <número>
       AND EXISTS (SELECT 1 FROM carsystem.solicitudes s WHERE s.solicitud_id = pedidos.solicitud_id AND s.estado = 'precio_enviado');
     ```
     Son datos personales: no los guarde en un archivo, no los pegue en un chat ni haga capturas, y limpie la pantalla al terminar (`clear`). Solo salen los de una solicitud abierta: si no sale ninguna fila, ya está cerrada o el número no es. **Anote cada consulta** (número de la solicitud, fecha y motivo), **nunca los datos**: la base no registra quién los leyó. El teléfono no está verificado.
   - Después, cierre la solicitud en la bandeja anterior como venta o como perdida. Esa versión no respeta la reserva: antes de prometer la entrega, revise que haya unidades. Tampoco compara los totales: si el que muestra la bandeja no es el que aceptó el cliente (`SELECT total_cop FROM carsystem.pedidos WHERE solicitud_id = <número>;`), no la cierre como venta; acuerde el total, ciérrela como perdida y registre una nueva.
5. **Borre los datos de entrega a mano,** porque la versión anterior no lo hace. Use la misma preparación de la conexión. Ejecútelo el mismo día y después **una vez por semana**, hasta publicar de nuevo esta versión o hasta que dé 0 y no queden pedidos con datos. Borra lo mismo que el sistema (teléfono, municipio, dirección y notas de las solicitudes cerradas hace más de 30 días) y deja un evento por pedido. No se puede deshacer:
   ```sql
   SET search_path TO carsystem, pg_temp;
   WITH borrados AS (
     UPDATE pedidos p SET telefono = NULL, municipio = NULL, direccion = NULL, notas = NULL, datos_borrados_en = now()
     WHERE p.datos_borrados_en IS NULL
       AND EXISTS (SELECT 1 FROM cierres c WHERE c.solicitud_id = p.solicitud_id AND c.creado_en < now() - interval '30 days')
     RETURNING p.solicitud_id)
   SELECT count(registrar_evento(NULL, 'borrar_datos_pedido', 'solicitudes', solicitud_id::text, NULL, NULL)) AS borrados FROM borrados;
   SELECT count(*) AS con_datos FROM pedidos WHERE datos_borrados_en IS NULL;
   ```
   Un pedido que nadie cierra conserva sus datos: ciérrelo.

**Respaldos.** Un respaldo con pedidos **no** se restaura con el código anterior: falla con `syntax error` en `INSERT INTO "pedidos" ()` y no queda nada a medias. Restáurelo con el código que incluye el pedido web. Esto se suma a la nota de [ADR-010](architecture/decisions/ADR-010-volumen-y-margen.md) sobre la v8. Al revés sí funciona: un respaldo anterior se restaura con el código nuevo y queda con la tabla `pedidos` vacía. Restaurar un respaldo trae de vuelta datos de entrega ya borrados; esta versión los borra otra vez en su primera pasada.

## Publicar el descuento por volumen y la página Marketing
**`main` ya incluye *Productos* (v9), *PQR* (v10), *Proveedores y festivos* (v11), *Equipo* y *Proceso* (v12), *Diagnóstico* (v13) y el pedido web (v14): siga «Publicar el pedido web»** y use esta sección solo donde aquella la cita. El mismo `cargar` aplica todas las migraciones que falten y la base queda en la versión que exige el código, hoy la 14, no en la 8.

Decisión: [ADR-010](architecture/decisions/ADR-010-volumen-y-margen.md). Diseño: [DESIGN-MKT-01](design/DESIGN-MKT-01.md). Los pasos los ejecuta el dueño, uno después de otro y el mismo día: ningún agente migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-MKT-01 no los autoriza.

Los comandos y el SQL se ensayaron el 2026-12-02 en copias locales, con un dueño sin permisos de superusuario como el de RDS. Lo que depende de AWS o de GitHub no se ha ejecutado para esta versión.

### Antes de empezar
1. **Código.** El cambio está fusionado en `main` con el CI en verde, y su copia local está en ese `main` (`git switch main && git pull`). Fusionar no publica nada. Trabaje en la raíz del repositorio con el entorno de Python activo.
2. **Conexión.** Abra el túnel (paso 9.2 del runbook) y déjelo abierto. No suspenda procesos del Auto Scaling group. En otra terminal exporte `DATABASE_URL_ADMIN` **y** `DATABASE_URL` con la URL del dueño, como en el paso 9.4, pero sin ejecutar `cargar` ni el último `unset`. Use esa misma terminal hasta terminar el paso 2.
3. **Para ejecutar el SQL de esta guía** sin instalar `psql`, pegue esto una vez en esa terminal:

```bash
consulta() {
  python -c '
import os, sys, psycopg
with psycopg.connect(os.environ["DATABASE_URL_ADMIN"], autocommit=True) as c:
    cur = c.execute(sys.stdin.read())
    while True:
        print(cur.statusmessage)
        if cur.description:
            print(" | ".join(d.name for d in cur.description))
            for fila in cur: print(" | ".join(map(str, fila)))
        if not cur.nextset(): break
'
}
```

Cada bloque de SQL se ejecuta así: escriba `consulta <<'FIN'`, pegue el SQL y termine con una línea que diga solo `FIN`.

4. **Lea dos datos de producción** y guarde el resultado:
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   SELECT regla_id, tipo, porcentaje, vigente_desde, vigente_hasta, activo
   FROM carsystem.reglas_precio WHERE tipo = 'margen_minimo' ORDER BY vigente_desde;
   ```
   **Versión.** Es desconocida hasta que la lea.
   - **7:** siga. El paso 2 deja la versión en la que exige el código (hoy, **14**), no en 8.
   - **Menor que 7:** el paso 2 aplica también las migraciones que falten (v6 y v7 llevan las fotos y las campañas). Siga además «Activar las fotos en un entorno ya desplegado».
   - **8, con código que exige una versión mayor (hoy `main` exige la 14):** la v8 ya se aplicó, pero **no siga con el paso 3 ni lance *Desplegar***: la aplicación nueva no arranca con la base en 8. Siga «Publicar el pedido web»; su Terraform y su *Desplegar* publican también *Marketing*. Si *Marketing* aún no estaba publicada, haga al final además la lista «Cómo comprobarlo, con *Desplegar* en verde» del paso 4 de esta sección.
   - **De la 9 a la 14:** siga «Publicar el pedido web», que dice qué comprobar en cada caso.
   - **Mayor que la que exige el código, o un error como «relation … does not exist»:** deténgase y pregunte. Puede ser otra base.

   **Margen.** Rige la regla activa con el `vigente_desde` más reciente que ya empezó y no ha terminado. Es la que vuelve a regir si revierte.
   - **36,99 o menos (por ejemplo, 20):** siga.
   - **Más de 36,99 (también 37):** deténgase y pregunte. La migración pondría 36,99 encima y **bajaría** el precio mínimo. En el ensayo con 40, el de la batería EL-401 bajó de $387.800 a $379.463.
   - **Ninguna regla activa:** deténgase y pregunte. No habría una regla anterior a la cual volver.

### Pasos
1. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y ejecute:
   ```bash
   python -m scripts.respaldo
   ```
   **Si sale bien** verá `Respaldo creado: …/respaldos/carsystem-AAAAMMDD-HHMMSS.json`. Compruebe que el archivo pesa (`ls -lh respaldos`; una base con los datos iniciales ocupa unos 240 KB). Tiene datos de clientes: no lo comparta ni lo suba al repositorio.
   **Deténgase** si sale `Traceback` o el archivo no aparece: no migre sin respaldo.

   **No use `--probar` contra producción:** necesita un superusuario, y el dueño de RDS no lo es. Crea otro respaldo y termina con `permission denied to create database`; no daña la base. Para probar el archivo, restáurelo en una base local vacía:
   ```bash
   docker compose --profile pruebas up -d postgres-pruebas
   docker compose exec postgres-pruebas createdb -U postgres prueba_respaldo
   python -m scripts.respaldo --restaurar respaldos/<archivo>.json --destino postgresql://postgres:pruebas@127.0.0.1:54333/prueba_respaldo
   docker compose exec postgres-pruebas dropdb -U postgres prueba_respaldo
   ```
   La última línea borra la copia, que trae datos de producción: ejecútela aunque la restauración falle.
   Si `createdb` dice que no puede conectarse, la base local todavía está arrancando: espere unos segundos y repítalo.
   **Si sale bien** verá `Restaurado respaldos/<archivo>.json`. Todas las filas entran en una sola transacción: si una falla, sale `Traceback` y no queda nada. En ese caso, deténgase.

   En una base local donde sí es superusuario, `--probar` compara los conteos. Con un respaldo de la versión 7 el resultado correcto es como este, porque restaurar aplica las migraciones que faltan: la v8 agrega cuatro reglas y su auditoría, y la del pedido web, una tabla vacía. Cada migración posterior puede agregar más líneas:
   ```
   Prueba de restauración: OK, no falta ninguna fila. El respaldo es de la versión 7 y la copia quedó en la 14: las migraciones agregaron
     auditoria: 4 más (36 → 40)
     pedidos: tabla nueva, 0 filas
     pqr: tabla nueva, 0 filas
     reglas_precio: 4 más (0 → 4)
   ```
   Los totales cambian según la base. Con un respaldo de la versión que exige el código dice `OK, mismos conteos`. `ERROR, conteos distintos` lista las tablas que no cuadran: si nadie estaba usando la base en ese momento, no confíe en ese respaldo. Las cuatro líneas de arriba salen de una base recién creada; la v9 no agrega filas.
2. **Migración v8.** En la misma terminal:
   ```bash
   python -m app.db.cargar
   ```
   Solo agrega: columna `subtotal_minimo_cop`, el tipo `volumen`, dos restricciones y un índice. Si la base tiene productos y está en una versión menor a 8, siembra una regla `margen_minimo` de 36,99 y tres tramos (1 % desde $500.000, 2 % desde $1.000.000, 3 % desde $2.000.000), una sola vez: repetirla no pisa lo que gerencia edite. No toca secuencias.

   **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.` y una lista de conteos.
   **Solo con código anterior a la v9 es normal, aunque parezca un error:** la línea `ERR clientes: 13 (esperado 12)`, con el número de clientes que tenga, y que el comando termine con código 1. Compara con los datos originales, y una base en uso ya tiene más clientes. Cuando sale esa lista, la migración **ya se aplicó**. La comprobación que vale es el SQL de abajo. *Desde la v9 esa línea ya no sale:* `productos`, `existencias` y `clientes` se comparan como mínimos (`esperado 12 o más`) y `cargar` termina con código 0; un `ERR` en ellas significa que hay menos filas que las iniciales.
   **Deténgase** si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale `ERR` en una tabla distinta de `clientes` (con el código de la v9, en una distinta de `productos`, `existencias` y `clientes`): la aplicación no agrega filas en las demás;
   - sale `Traceback`. Las migraciones van en una sola transacción: lea la versión con el SQL de abajo. Si sigue en la anterior, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.

   **Con el atajo** `bash infra/prod/migrar-base.sh` (cierre antes el túnel manual) pasa lo mismo (con el código anterior a la v9): si hay un `ERR` en `clientes`, termina con `cargar terminó con código 1` en vez de `Base lista`. Después muestra `permiso temporal rds_superuser retirado`; si en su lugar sale `ATENCIÓN`, ejecute el `REVOKE` que indica. Para el SQL de abajo hay que volver a abrir el túnel manual.

   **Cómo comprobarlo:**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';   -- la que exige el código
   SELECT regla_id, tipo, subtotal_minimo_cop, porcentaje, activo FROM carsystem.reglas_precio
   WHERE tipo IN ('margen_minimo', 'volumen') ORDER BY regla_id;       -- 36,99 y tres tramos, activos
   SELECT carsystem.precio_minimo('EL-401');                           -- 379463 si su costo sigue en $277.000
   ```
   La regla de margen anterior también sale activa: es normal, rige la más reciente. Los porcentajes se ven con punto (`36.99`). **Deténgase** si la versión es menor que la que exige el código o falta alguna de las cuatro reglas: no siga con el paso 4.

   **Qué cambia desde este paso, aunque la aplicación anterior siga activa:**
   - El margen mínimo pasa a 27 % del precio con IVA. Si antes regía 20, con los precios y costos iniciales, la batería EL-401 de un taller sube de $365.800 a $379.500 y el alternador EL-402 de $655.500 a $680.900 (pedidos pequeños).
   - Los tramos todavía no rigen: la aplicación anterior no los aplica.
   - En *Precios y reglas*, la aplicación anterior muestra los tres tramos como «Oferta · Todos los clientes · todo el catálogo». **No son ofertas y no se aplican.** Desactivarlos desde ahí da un error («Revise los datos enviados», 422), y editarlos también («Los datos no cumplen una regla del negocio», 409). No los toque; si hace falta desactivarlos, use el SQL de «Revertir».

   **Al terminar las comprobaciones**, ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel (Ctrl+C). Así ningún comando posterior usa la base de producción por error.
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/marketing`; sin este paso, `/marketing/` responde «Página no encontrada».
   **Si sale bien**, el plan cambia la función `carsystem-rutas` de CloudFront y el `apply` termina en `Apply complete!`.
   **Es normal** que también traiga cambios de otros PR ya fusionados que aún no se hayan aplicado: la alarma de créditos excedentes de CPU, el presupuesto sin créditos y los dos encabezados nuevos de la política `carsystem-seguridad` (`Permissions-Policy` y `Cross-Origin-Opener-Policy`).
   **No aplique y pregunte** si el plan borra o reemplaza algo, si toca RDS o si cambia algo que no esté en esta lista. Si cambia la plantilla de lanzamiento, faltaba aplicar lo de las fotos: los servidores se reemplazan y hay que esperar `Successful`, como en el paso 3 de «Activar las fotos en un entorno ya desplegado».
   La página se comprueba después del paso 4, porque llega con la interfaz. Hasta entonces, `/marketing/` muestra un error.
4. **Desplegar** (Actions → *Desplegar* → Run workflow, sobre `main`, con el CI en verde). Espere a que quede en verde: el reemplazo de los servidores puede tardar hasta 30 minutos. La aplicación nueva y el agente de WhatsApp salen en la misma imagen.
   **Si sale bien**, el último paso dice `Los servidores ya usan la versión nueva.`
   **Es normal durante esos minutos:** la interfaz se publica antes que los servidores, así que la interfaz nueva trabaja con la API anterior. *Marketing* muestra «Ocurrió un error.» y *Precios y reglas* muestra el margen solo «sobre el costo» y los tres tramos como «Pedidos desde $0»; los valores guardados están bien. Crear o editar reglas falla con «Revise los datos enviados». No las cambie hasta que termine y después recargue la página.
   **Si queda en rojo,** no lo repita a ciegas: siga «Si *Desplegar* falla».

   **Cómo comprobarlo, con *Desplegar* en verde:**
   - `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/marketing` responde 401 (sin sesión). Es el resultado correcto. Si responde 404, todavía atiende la versión anterior.
   - `/marketing/` carga con un usuario de gerencia y muestra campañas, segmentos, margen y reorden; con un asesor, «sin permiso».
   - En *Precios y reglas* aparecen el tipo «Volumen», los tres tramos y el margen «27 % del precio con IVA (36,99 % sobre el costo)».
   - **Un pedido con descuento por volumen.** En *Existencias*, compruebe que MO-202 (kit de distribución) tenga 2 unidades o más, y en *Precios y reglas*, que su precio de lista siga en $420.000 y que no haya una oferta vigente para particulares que lo incluya. Pida en la web **2 MO-202** para un **Chevrolet Sail 2015**, como **Particular**. El total debe ser **$831.600**: $840.000 de lista menos el 1 %, es decir, $415.800 por unidad.
     Si sale «Un asesor revisa su solicitud», no es una falla del descuento: faltan existencias o algún dato del vehículo no coincide. Si el total es $840.000, el tramo no se aplicó: revise que los tres tramos estén activos y que *Desplegar* haya terminado.
     Es una solicitud real: crea un cliente, envía el correo y cuenta en los indicadores. Use un correo suyo y no autorice el seguimiento. Después, en la bandeja, pestaña *Por cerrar*, ciérrela como perdida; así no descuenta existencias.

### Revertir
Hay tres niveles. Empiece por el primero: basta para volver a los precios anteriores.

**1. Solo los precios.** No hace falta tocar el código ni la columna. Con la base en la versión 8 o mayor y la aplicación nueva o la anterior, desactive la regla de margen de 36,99 y los tres tramos **por tipo y valor, no por identificador** (el identificador cambia de una base a otra). La regla de margen no se edita en la interfaz, así que este es el SQL exacto. Prepare la conexión y `consulta` como en «Antes de empezar»:
```sql
SET search_path TO carsystem, pg_temp;
BEGIN;
UPDATE reglas_precio SET activo = false, actualizado_en = now()
 WHERE activo AND tipo = 'margen_minimo' AND porcentaje = 36.99;
UPDATE reglas_precio SET activo = false, actualizado_en = now()
 WHERE activo AND tipo = 'volumen' AND (subtotal_minimo_cop, porcentaje) IN ((500000, 1), (1000000, 2), (2000000, 3));
COMMIT;
```
- **Antes,** confirme con la consulta de «Antes de empezar» que hay otra regla de margen activa. Si no la hay, deténgase y pregunte: la base calcularía el piso con 0 %.
- **Si sale bien** verá `UPDATE 1` y `UPDATE 3`. Si lo repite, `UPDATE 0` dos veces: es normal, ya estaba hecho.
- Si el segundo `UPDATE` da menos de 3, gerencia cambió o desactivó un tramo. El que siga activo se desactiva en *Precios y reglas* de la aplicación nueva; la anterior no puede (422), y entonces hay que hacerlo con SQL.
- Vuelve a regir la regla de margen activa con `vigente_desde` más reciente que quede; los precios ya cotizados no cambian.
- **Compruebe** con el SQL del paso 2: `activo` en `False` para esas cuatro reglas, y `precio_minimo('EL-401')` con el margen anterior (332400 si era 20 %). La versión de la base no cambia: es correcto.

**2. También los servidores.** Compruebe que la imagen existe y escriba el SHA anotado en `/carsystem/prod/app/imagen` («Si *Desplegar* falla», paso 2). Eso solo cambia los servidores que arranquen después. Para reemplazar los que ya están funcionando, inicie un reemplazo con el comando de abajo y espere `Successful`, que se consulta con el comando del paso 1 de esa sección. Sin probar en este repositorio:
```bash
aws autoscaling start-instance-refresh --region us-east-2 --auto-scaling-group-name carsystem-api --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}'
```
La aplicación anterior funciona con la base en la versión 8 o mayor y no aplica los tramos, pero el margen de 36,99 sigue rigiendo si no hizo el nivel 1. **La interfaz sigue siendo la nueva:** *Marketing* muestra un error, *Precios y reglas* muestra el margen solo «sobre el costo» y los tramos como «Pedidos desde $0», y no se pueden crear ni editar reglas. No lo deje así más de lo necesario: siga con el nivel 3.

**3. Servidores e interfaz.** *Desplegar* publica la imagen y la interfaz del mismo commit, así que repetir el despliegue anterior devuelve las dos. En GitHub: Actions → *Desplegar* → abra la ejecución en verde del SHA que anotó → «Re-run all jobs». GitHub usa el commit de esa ejecución, no el `main` actual, y lo permite hasta 30 días después de la ejecución original. No hace falta el nivel 2. **Sin probar en este repositorio.**
- **Si sale bien** queda en verde, el enlace *Marketing* desaparece y `/api/marketing` responde 404.
- Si no permite repetirla, revierta la fusión en `main` con un PR, espere el CI en verde y lance *Desplegar*.
- La aplicación anterior vuelve a mostrar los tramos como «Oferta · Todos los clientes · todo el catálogo», activos o inactivos según el nivel 1. No se aplican, y solo se desactivan con el SQL del nivel 1.
- Para publicar otra vez la versión nueva, lance *Desplegar* sobre `main` con el cambio incluido.

**Respaldos.** Un respaldo tomado después de la v8 **no** se restaura con código anterior a la v8: falla con `reglas_precio_tipo_check` y no queda nada a medias. Restáurelo con el código de `main` que incluye `db/migraciones/v8.sql`. Al revés sí funciona: un respaldo anterior a la v8 se restaura con el código nuevo y queda en la versión que exige ese código, con las reglas nuevas.

## Publicar la página Productos
**`main` ya incluye también *PQR* (v10), *Proveedores y festivos* (v11), *Equipo* y *Proceso* (v12), *Diagnóstico* (v13) y el pedido web (v14): siga «Publicar el pedido web»,** que publica todo a la vez, y use esta sección solo donde aquella la cita y para revertir. Los números de las migraciones ya están resueltos: *Productos* es la **v9**, *PQR* la **v10**, *Proveedores y festivos* la **v11**, *Equipo* y *Proceso* la **v12**, *Diagnóstico* la **v13** y el pedido web, la **v14**.

Decisión: [ADR-011](architecture/decisions/ADR-011-alta-de-productos.md). Diseño: [DESIGN-PROD-01](design/DESIGN-PROD-01.md). Los pasos los ejecuta el dueño, uno después de otro y el mismo día: ningún agente fusiona, migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-PROD-01 no los autoriza.

Los comandos y el SQL se ensayaron el 2026-12-03 en una base local desechable (PostgreSQL 17, con el usuario `postgres`, que a diferencia del dueño de RDS es superusuario). Lo que depende de AWS, de GitHub, de S3 real, de un teléfono o de un lector de pantalla **no se ha probado** para esta versión: las pruebas automáticas simulan S3.

### Antes de empezar
1. **Código.** El cambio está fusionado en `main` con el CI en verde y su copia local está en ese `main`. Fusionar no publica nada. Trabaje en la raíz del repositorio con el entorno de Python activo.
2. **Conexión.** Igual que en «Publicar el descuento por volumen…», «Antes de empezar», puntos 2 y 3: túnel abierto, `DATABASE_URL_ADMIN` y `DATABASE_URL` con la URL del dueño, y la función `consulta` para ejecutar SQL. Use esa misma terminal hasta terminar el paso 2.
3. **Versión de producción.** Es desconocida hasta que la lea. Qué hacer con cada una, y cuándo detenerse, está en la tabla del paso 1 de «Publicar el pedido web». Por debajo de la 8, el mismo comando aplica también la v8, que cambia precios.

### Pasos
El orden es este: respaldo, migraciones, Terraform y *Desplegar*. **La aplicación nueva se niega a arrancar con una base menor que la que exige, hoy la 14** (`app/main.py` compara la versión de la base con `VERSION` y falla al iniciar). **La aplicación anterior sí funciona con la base en cualquiera de la 9 a la 14** (solo exige la 8; la v9 y la v11 no cambian tablas ni filas, y las demás solo agregan). Por eso la migración va antes de *Desplegar*, y por eso se puede migrar sin prisa por *Desplegar*.

1. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y ejecute:
   ```bash
   python -m scripts.respaldo
   ```
   **Si sale bien** verá `Respaldo creado: …/respaldos/carsystem-AAAAMMDD-HHMMSS.json`; compruebe que el archivo pesa. Tiene datos de clientes: no lo comparta ni lo suba al repositorio. **Deténgase** si sale `Traceback` o el archivo no aparece: no migre sin respaldo. Para probar el archivo en una base local, o por qué no usar `--probar` contra producción, vea el paso 1 de «Publicar el descuento por volumen…».
2. **Migración v9.** En la misma terminal (aplica también las demás que falten, hasta la v14):
   ```bash
   python -m app.db.cargar
   ```
   La v9 solo agrega permisos y auditoría: el permiso de insertar el nombre de un proveedor nuevo, el de borrar compatibilidades de vehículo (al editar un producto) y un trigger de auditoría en cada una de esas dos tablas. No cambia tablas ni filas. La API sigue sin poder borrar productos, existencias ni proveedores.

   **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.`, una lista de conteos con `OK` (para productos, existencias y clientes dice `esperado 12 o más`) y el código de salida 0.
   **Desde la v9 ya no es normal ver `ERR clientes`:** si sale un `ERR`, deténgase y pregunte. En `productos`, `existencias` o `clientes` significa que hay menos filas que las iniciales.
   **Deténgase** también si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale `Traceback`. Las migraciones van en una sola transacción: lea la versión con el SQL de abajo. Si sigue en la que anotó, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.

   Con el atajo `bash infra/prod/migrar-base.sh` (cierre antes el túnel manual) termina con `Base lista: v3 con todas las migraciones.` y `permiso temporal rds_superuser retirado`; si sale `ATENCIÓN`, ejecute el `REVOKE` que indica. Para el SQL de abajo hay que volver a abrir el túnel manual.

   **Cómo comprobarlo:**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   SELECT has_column_privilege('carsystem_api', 'carsystem.proveedores', 'nombre', 'INSERT') AS insertar_proveedor,
          has_table_privilege('carsystem_api', 'carsystem.compatibilidades', 'DELETE') AS borrar_compatibilidad,
          has_table_privilege('carsystem_api', 'carsystem.productos', 'DELETE') AS borrar_producto,
          has_table_privilege('carsystem_api', 'carsystem.proveedores', 'UPDATE') AS cambiar_proveedor;
   SELECT tgrelid::regclass AS tabla FROM pg_trigger
   WHERE tgname = 'auditar' AND tgrelid IN ('carsystem.proveedores'::regclass, 'carsystem.compatibilidades'::regclass) ORDER BY 1;
   ```
   El resultado correcto es: la versión que exige el código (hoy, `14`); `True | True | False | False`; y dos triggers, `carsystem.compatibilidades` y `carsystem.proveedores`. **Deténgase** si la versión es menor que la que exige el código o cualquier otro valor es distinto: no siga con el paso 3.

   **Qué cambia desde este paso, aunque la aplicación anterior siga activa:** nada que se vea. Los permisos nuevos no los usa la aplicación anterior.

   **Al terminar las comprobaciones**, ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel (Ctrl+C).
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/gerencia/productos` en la función `carsystem-rutas` de CloudFront (`infra/modules/frontend/rutas.js`); sin este paso, `/gerencia/productos/` responde «Página no encontrada».
   **Si sale bien**, el plan cambia la función `carsystem-rutas` y el `apply` termina en `Apply complete!`.
   **Es normal** que también traiga cambios de otros PR ya fusionados que aún no se hayan aplicado, los mismos de la publicación anterior: las rutas `/pedido`, `/pqr`, `/gerencia/vendedores`, `/gerencia/listas`, `/gerencia/equipo`, `/gerencia/proceso`, `/gerencia/diagnostico` y `/marketing` (si no las aplicó), la alarma de créditos excedentes de CPU, el presupuesto sin créditos y los dos encabezados nuevos de la política `carsystem-seguridad` (`Permissions-Policy` y `Cross-Origin-Opener-Policy`).
   **No aplique y pregunte** si el plan borra o reemplaza algo, si toca RDS o si cambia algo que no esté en esta lista. Si cambia la plantilla de lanzamiento, faltaba aplicar lo de las fotos: los servidores se reemplazan y hay que esperar `Successful`, como en el paso 3 de «Activar las fotos en un entorno ya desplegado».
4. **Desplegar** (Actions → *Desplegar* → Run workflow, sobre `main`, con el CI en verde). Espere a que quede en verde: el reemplazo de los servidores puede tardar hasta 30 minutos.
   **Si sale bien**, el último paso dice `Los servidores ya usan la versión nueva.`
   **Es normal durante esos minutos:** la interfaz se publica antes que los servidores, así que la interfaz nueva trabaja con la API anterior. En *Productos*, la lista se ve, pero sin categoría ni marca, y **todas las filas dicen «Sin fotos»**, aunque tengan fotos, porque la API anterior no envía esos datos. **Editar** muestra un error y **Nuevo producto** avisa que no se cargaron los proveedores y, al guardar, la API anterior lo rechaza: no se crea nada. No cree ni edite productos hasta que termine y recargue la página. Lo guardado no se daña. Estas descripciones salen de leer el código, no de ver la pantalla.
   **Si queda en rojo,** no lo repita a ciegas: siga «Si *Desplegar* falla». Si los servidores nuevos no llegan a estar sanos, compruebe primero la versión de la base con el SQL del paso 2: el servidor nuevo no arranca con una base menor que 14.

   **Cómo comprobarlo, con *Desplegar* en verde:**
   - `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/proveedores` responde 401 (sin sesión). Es el resultado correcto. Si responde 404, todavía atiende la versión anterior, que no tiene esa ruta.
   - `/gerencia/productos/` carga con un usuario de gerencia, muestra los productos con su categoría, precio y número de fotos, y aparece como «Productos» en el menú *Gerencia*; con un asesor, «sin permiso».
   - **Una foto real.** Las pruebas automáticas simulan S3, así que falta una subida de verdad. En *Productos*, abra **Editar** en una referencia de las que dicen «Sin fotos», suba una foto en la sección *Fotos* y, sin iniciar sesión, compruebe que se ve en el catálogo. Si fue solo una prueba, elimínela en la misma sección (gerencia puede borrar fotos). No cree un producto de prueba: la aplicación no permite ocultarlo ni borrarlo.
   - **Cómo saber si las fotos están configuradas.** El bucket de fotos lo define `IMAGENES_BUCKET`, que pone Terraform en los servidores al activar las fotos («Activar las fotos en un entorno ya desplegado»). Si ya subió fotos desde *Precios y reglas* → *Fotos*, está configurado. Si no lo está, la API responde 503 con el mensaje «Las fotos no están configuradas en este servidor.»: al **Editar** sale en la sección *Fotos*, y al **crear** un producto con fotos el producto queda creado sin ellas, el formulario pasa a «Editar» y muestra ese mensaje. Es el comportamiento de ADR-008 (sin bucket, la aplicación funciona sin fotos): corrija la configuración de Terraform y vuelva a subirlas desde **Editar**. Otro mensaje, «El servicio de fotos no está disponible. Intente más tarde.», indica que S3 no respondió.
   - **Primer producto real.** Cree el primero que vaya a vender, con una foto. Debe verse en *Productos*, en el catálogo y en *Existencias* con 0 unidades. En el catálogo y en la ficha del repuesto dice «Bajo pedido» hasta registrar la entrada en *Existencias*; después, «Disponible». En *Auditoría* aparece «Creó un producto» con su usuario.
   - **Make.** Abra el escenario de correos que está **activo** en Make (no solo la guía) y compruebe que el contenido HTML usa `escapeHTML()` con `items[].producto`, además de `nombre` y `mensaje`. El nombre de un producto lo escribe ahora gerencia y puede llevar `<` o `&`. Está en el punto 6 del paso 12 de [make-paso-a-paso.md](make-paso-a-paso.md). Si no lo usa, agréguelo antes de crear productos con esos caracteres.

### Revertir
El producto creado por error no se puede ocultar ni borrar desde la aplicación: se corrige con **Editar** (menos el SKU). Revertir la publicación no borra los productos ya creados; la aplicación anterior los muestra.

**1. Servidores e interfaz.** *Desplegar* publica la imagen y la interfaz del mismo commit, así que repetir el despliegue anterior devuelve las dos. En GitHub: Actions → *Desplegar* → abra la ejecución en verde del SHA que anotó → «Re-run all jobs». GitHub usa el commit de esa ejecución, no el `main` actual, y lo permite hasta 30 días después de la ejecución original. La aplicación anterior funciona con la base en cualquiera de la 9 a la 14. La ruta de CloudFront puede quedarse. **Si la versión que publica es anterior al pedido web, siga «Volver a la versión anterior al pedido web»:** hay pedidos abiertos y datos de entrega que atender. **Sin probar en este repositorio.**
- **Si sale bien** queda en verde, *Productos* desaparece del menú *Gerencia* y `/api/proveedores` responde 404 (con el `curl` de «Cómo comprobarlo»).
- Si no permite repetirla, revierta la fusión en `main` con un PR, espere el CI en verde y lance *Desplegar*.
- Para publicar otra vez la versión nueva, lance *Desplegar* sobre `main` con el cambio incluido (y, si retiró los permisos con el nivel 2, restáurelos antes: vea abajo).

**2. Los permisos y los triggers** (solo si además quiere retirarlos; la aplicación nueva deja de poder crear proveedores y editar los vehículos de un producto). Hágalo **después** del nivel 1, porque con la aplicación nueva activa daría errores. Prepare la conexión y `consulta` como en «Antes de empezar»:
```sql
SET search_path TO carsystem, pg_temp;
BEGIN;
REVOKE INSERT (nombre) ON proveedores FROM carsystem_api;
REVOKE DELETE ON compatibilidades FROM carsystem_api;
DROP TRIGGER IF EXISTS auditar ON proveedores;
DROP TRIGGER IF EXISTS auditar ON compatibilidades;
COMMIT;
```
- **Si sale bien** verá `REVOKE` dos veces y `DROP TRIGGER` dos veces. Repetirlo da el mismo resultado: es seguro.
- **Compruebe** con el SQL del paso 2: `False | False | False | False` y ningún trigger. **La versión no cambia (9 o mayor): es correcto** y no hay que bajarla. `python -m app.db.cargar` **no** vuelve a aplicar la v9 con la base en 9 o más.
- Las filas de auditoría que los triggers ya escribieron se conservan.
- **Antes de volver a publicar la versión nueva, restaure los permisos y los triggers.** Con la base en 9 o más y sin ellos, la aplicación arranca, pero falla («Ocurrió un error») al crear un proveedor nuevo o al quitar un vehículo de un producto. Con el túnel y `consulta` preparados, ejecute el archivo de la migración, que es idempotente, y repita el SQL del paso 2 (debe dar `True | True | False | False` y los dos triggers):
  ```bash
  consulta < db/migraciones/v9.sql
  ```
  Verá `GRANT` dos veces y `DROP TRIGGER` y `CREATE TRIGGER` dos veces cada uno; la última línea, `INSERT 0 0`, es normal (la versión ya era 9 o mayor).

**Respaldos.** Un respaldo con productos y proveedores nuevos se restaura con el código nuevo y el siguiente proveedor se crea sin choque de identidad (`test_respaldo_con_productos_nuevos`). Con código anterior a la v9: sin probar.

### Lo que la página no hace
No oculta ni borra productos, no reordena fotos (la primera que se sube es la portada) y no cambia el SKU ni el precio de lista (se cambia en *Precios y reglas*). Si dos personas editan el mismo producto a la vez, queda el último guardado. Un producto con el precio exactamente en el mínimo puede cotizarse hasta 100 pesos por encima de su precio de lista, porque el piso de la cotización se redondea hacia arriba a la centena.

## Publicar la página PQR
**`main` ya incluye también *Proveedores y festivos* (v11), *Equipo* y *Proceso* (v12), *Diagnóstico* (v13) y el pedido web (v14): siga «Publicar el pedido web»,** que publica todo a la vez, y use esta sección solo donde aquella la cita y para revertir. Diseño: [DESIGN-TABLAS-01](design/DESIGN-TABLAS-01.md), parte 2. Los pasos los ejecuta la dueña: ningún agente fusiona, migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-TABLAS-01 no los autoriza. Nada de esta sección se ha ejecutado en AWS.

**Migración v10.** Agrega la tabla `pqr`, vacía, con sus permisos. No cambia filas y la aplicación anterior sigue funcionando. Compruébela después del paso 3 de «Publicar el pedido web»:
```sql
SELECT has_table_privilege('carsystem_api', 'carsystem.pqr', 'INSERT') AS registrar,
       has_table_privilege('carsystem_api', 'carsystem.pqr', 'DELETE') AS borrar;      -- True | False
```
Si no coincide, deténgase.

**Ruta.** Terraform publica `/pqr` en la función `carsystem-rutas`; sin ese paso, la página responde «Página no encontrada».

**Comprobar, con *Desplegar* en verde:**
- `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/pqr` responde 401 (sin sesión).
- Con un asesor y con gerencia, *PQR* abre y, con el estado «Todas», muestra las 10 históricas. No registre una PQR de prueba: no se puede borrar, solo cerrar.
- **Avise al personal:** no escriba en una PQR el teléfono, la dirección ni las notas de entrega de un pedido web. El pedido los borra a los 30 días del cierre; una PQR no se borra.

**Para revertir,** publique la versión anterior (nivel 1 de «Revertir», en la sección de Productos). **Si es anterior al pedido web, siga «Volver a la versión anterior al pedido web».** Funciona con la base en la versión 10 o mayor. La tabla `pqr` queda sin uso y **no se borra**: las PQR registradas no se ven hasta volver a la versión nueva. Un respaldo con PQR registradas solo se restaura con código que incluya la v10.

## Retiro (después de la calificación)
1. Copia local de la base: `python -m scripts.respaldo` con `DATABASE_URL_ADMIN` apuntando a RDS por el túnel (misma URL del paso 9.4; deja un JSON en `respaldos/`; para comprobarlo, restáurelo en una base local: paso 1 de «Publicar el descuento por volumen y la página Marketing»).
2. En `infra/prod/terraform.tfvars` ponga `proteccion_borrado = false` y ejecute `terraform apply` (RDS no se borra con la protección activa).
3. `terraform destroy` (el bucket del frontend y el repositorio de ECR se vacían solos; RDS se elimina sin instantánea final). Si falla con `DependencyViolation` en las subredes o la VPC, es porque las interfaces de red del VPC origin de CloudFront tardan en liberarse: espere unos minutos y vuelva a ejecutar `terraform destroy`.
4. Revoque las claves de Gemini y de Make y cambie la contraseña de la base en Supabase (SEC-14).
5. Borre los parámetros que creó `infra/prod/cargar-secretos.sh` fuera de Terraform: `aws ssm delete-parameter --region us-east-2 --name /carsystem/prod/admin/CARSYSTEM_API_CLAVE`.
6. Elimine las variables del repositorio en GitHub (`AWS_ROLE_ARN`, `ECR_URL`, `BUCKET_FRONTEND`, `CLOUDFRONT_ID`, `ASG_NOMBRE`) y, si ya no se usa, el entorno `produccion`.
El bucket del estado de Terraform se conserva a propósito (`prevent_destroy`); su borrado es una decisión aparte del dueño.

## Ejecución local

### Opción oficial: un comando
- Windows: doble clic en `iniciar.bat` (o `iniciar.bat` en una terminal).
- Linux/macOS: `./iniciar.sh`.

El script crea el entorno de Python, instala `requirements.txt`, prepara la base con el modelo carsystem v3 y sus migraciones (`db/v3`, `db/migraciones`; ADR-007) en la `DATABASE_URL` de `.env` o, si no hay, en un PostgreSQL local en Docker, pide crear los usuarios de gerencia y asesor si no existen y levanta la aplicación en http://127.0.0.1:8000 (equipo: `/login/`). No necesita Node.js: la interfaz ya viene compilada en `frontend/out/`.

### Opción con contenedores (no exigida por la guía)
```
docker compose up --build
docker compose exec backend python -m scripts.crear_usuario --si-no-hay
```
Abre http://127.0.0.1:8080. Con `DATABASE_URL` en `.env` el backend usa Supabase; si no, el PostgreSQL local, con sus datos en el volumen `pgdatos`.

## Base en Supabase (modelo v3, ADR-007)
1. **Respaldo antes de tocar nada:** `python -m scripts.respaldo` con `DATABASE_URL_ADMIN` apuntando al dueño (usuario `postgres.<ref>` en el pooler de sesión).
2. **Migración v4**, que solo agrega: `DATABASE_URL_ADMIN=… python -m app.db.cargar`.
3. **Contraseña del rol de la API.** En el editor SQL de Supabase: `ALTER ROLE carsystem_api WITH LOGIN PASSWORD '…';`.
4. **Conexión de la API:** en `.env`, `DATABASE_URL=postgresql://carsystem_api.<ref>:<contraseña>@aws-0-us-west-2.pooler.supabase.com:5432/postgres?sslmode=require`.
5. **Migración v5.** Esta versión de la aplicación exige la versión de esquema 5 (la API se niega a arrancar con una menor): ejecute `DATABASE_URL_ADMIN=… python -m app.db.cargar` otra vez, que aplica v4 y v5 de forma idempotente, antes de arrancar la aplicación contra Supabase.
6. **Migraciones v6 (fotos, ADR-008) y v7 (campañas y preguntas de la IA).** El mismo comando aplica las que falten.
7. **Migración v8 (descuento por volumen y margen, ADR-010).** Lea antes «Publicar el descuento por volumen y la página Marketing»: cambia precios.
8. **Migración v9 (alta y edición de productos, ADR-011).** El mismo comando la aplica. Solo agrega dos permisos y dos triggers de auditoría. Lea antes «Publicar la página Productos».
9. **Migración v10 (PQR).** Solo agrega la tabla `pqr`. Lea antes «Publicar la página PQR».
10. **Migración v11 (proveedores y festivos).** Solo agrega permisos y un trigger de auditoría. Lea antes «Publicar todo lo pendiente».
11. **Migración v12 (equipo y proceso).** Solo agrega la columna `activo` en `empleados`, permisos y tres triggers de auditoría. Lea antes «Publicar todo lo pendiente».
12. **Migración v13 (diagnóstico).** Solo agrega tres columnas vacías en `calidad_datos`, una restricción y el permiso de escribir en ellas. Lea antes «Publicar todo lo pendiente».
13. **Migración v14 (pedido web, ADR-009).** La versión actual exige la 14: el mismo comando aplica las que falten, en orden. Lea antes «Publicar el pedido web».
