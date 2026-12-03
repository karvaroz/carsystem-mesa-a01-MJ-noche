# Despliegue (R2-16)

**Dónde corre:** en AWS, región `us-east-2` (ADR-006, que reemplaza a ADR-002). También se puede ejecutar en local (sección «Ejecución local»).

**URL pública:** `https://<dominio>.cloudfront.net` _(el dominio lo conoce el dueño después del primer despliegue: `terraform output dominio_cloudfront`; reemplace este marcador aquí)_.

## Dónde corre y por qué
El MVP se publica solo en AWS porque el dueño así lo pidió (frontend separado del backend, Terraform) y porque la organización de la cuenta solo permite servicios regionales en `us-east-2` y niega CloudFormation (ADR-006). El jurado lo usa hasta el 12/12/2026. El despliegue se destruye después de la calificación (ver «Retiro»).

## Arquitectura (resumen)
CloudFront es la única entrada pública: sirve la interfaz exportada desde un bucket S3 privado y envía `/api/*` a un ALB interno (VPC origin) que reparte entre 1 y 2 servidores EC2 con Docker (FastAPI, imagen en ECR), en subredes privadas. La API se conecta a RDS PostgreSQL 17 (una zona, privada, TLS verificado) y lee sus secretos de SSM Parameter Store; el acceso de operación es por Session Manager, sin SSH. Detalle y diagrama: [diseño de arquitectura](architecture/2026-12-01-aws-architecture-design.md) y [ADR-006](architecture/decisions/ADR-006-aws-terraform.md).

Nota: el bucle de recordatorios usa bloqueos de sesión de PostgreSQL (`pg_try_advisory_lock`), así que **no** debe haber un agrupador de conexiones en modo transacción delante de la base; la conexión directa a RDS es correcta.

## Cómo entra el personal
Abra `https://<dominio>.cloudfront.net/login/` con el usuario y la contraseña que gerencia creó para usted (se crean con `scripts.crear_usuario`, ver el paso 10 del runbook). No hay usuarios ni contraseñas por defecto (SR-15). La documentación interactiva de la API (`/api/docs`) solo está disponible en la ejecución local: detrás de CloudFront no funciona (la política de encabezados de CloudFront reemplaza la CSP que necesita esa página y `/openapi.json` queda fuera de `/api/*`).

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
8. **Encender los servidores.** En `terraform.tfvars` ponga `asg_min = 1` y `asg_deseado = 1` (o quite las dos líneas: son los valores por defecto), y ejecute `terraform plan -out plan.bin`, `terraform apply plan.bin` y `rm plan.bin`. La instancia lee SSM y levanta el contenedor `carsystem-api`; **hasta completar el paso 9 la API no arranca** (se niega a correr con una versión de esquema menor que 6, `app/main.py`), el destino del ALB queda no saludable y, pasado el periodo de gracia (300 s), el Auto Scaling group reemplazaría la instancia. Por eso, **en cuanto termine el `apply`** (antes de que pasen los 300 s), suspenda esas acciones con el comando del paso 9.1.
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
      Sobre una base vacía crea el modelo v3 con `db/v3` (`schema.sql`, `datos.sql` y `permisos.sql` son la exportación de Supabase del 2026-12-01, ADR-007: trae los datos tal como estaban en esa fecha) y siempre aplica las migraciones v4 y v5, que son idempotentes; luego imprime los conteos esperados por tabla. **Lo escrito en Supabase después de esa exportación no viaja por esta vía.**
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

## Publicar el descuento por volumen y la página Marketing
Decisión: [ADR-009](architecture/decisions/ADR-009-volumen-y-margen.md). Diseño: [DESIGN-MKT-01](design/DESIGN-MKT-01.md). Los pasos los ejecuta el dueño, uno después de otro y el mismo día: ningún agente migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-MKT-01 no los autoriza.

**Antes de empezar, lea dos datos de producción.** Con el túnel del paso 9 del runbook y la URL del dueño (`DATABASE_URL_ADMIN`), en `psql`:
```sql
SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
SELECT regla_id, tipo, segmento, sku, porcentaje, vigente_desde, activo
FROM carsystem.reglas_precio WHERE tipo = 'margen_minimo' ORDER BY vigente_desde;
```
La versión de la base de producción es **desconocida** hasta que lo lea. Si es 7, siga abajo. Si es menor, el mismo comando del paso 2 aplica también las migraciones que falten (v6 y v7 llevan las fotos y las campañas): siga además «Activar las fotos en un entorno ya desplegado». Anote las reglas de margen: la que rige hoy se reactiva al revertir. Si no hay ninguna activa, cree la anterior antes de revertir (sin ella, la base calcula el piso con 0 % y la API usa `MARGEN_MINIMO_PCT`).

1. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y ejecute `python -m scripts.respaldo` con `DATABASE_URL_ADMIN`. Compruebe que `respaldos/carsystem-AAAAMMDD-HHMMSS.json` existe y pese; con `python -m scripts.respaldo --probar` se prueba su restauración.
2. **Migración v8** (`python -m app.db.cargar`, con el dueño de las tablas y por el túnel, como en el paso 9.4). Solo agrega: columna `subtotal_minimo_cop`, el tipo `volumen`, una restricción y un índice. Si la base tiene productos y está en una versión menor a 8, siembra una regla `margen_minimo` de 36,99 y tres tramos (1 % desde $500.000, 2 % desde $1.000.000, 3 % desde $2.000.000), una sola vez: repetirla no pisa lo que gerencia edite. No toca secuencias.
   **Qué cambia desde este paso, aunque la aplicación anterior siga activa:** el margen mínimo pasa a 27 % del precio con IVA. La batería EL-401 de un taller sube de $365.800 a $379.500 y el alternador EL-402 de $655.500 a $680.900 (pedidos pequeños). Los tramos solo rigen cuando se despliega la aplicación nueva. La aplicación anterior sigue funcionando con la base en la versión 8.
   **Cómo comprobarlo:**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';   -- 8
   SELECT regla_id, tipo, subtotal_minimo_cop, porcentaje, activo FROM carsystem.reglas_precio
   WHERE tipo IN ('margen_minimo', 'volumen') ORDER BY regla_id;       -- 36,99 y tres tramos activos
   SELECT carsystem.precio_minimo('EL-401');                           -- 379463
   ```
3. **Terraform** (`infra/prod`, `terraform plan -out plan.bin`, revisar, `apply`, `rm plan.bin`). Publica la ruta `/marketing` en la función de rutas de CloudFront; sin este paso `/marketing/` no se resuelve. El plan también puede traer cambios de otros PR ya fusionados que aún no se hayan aplicado (la alarma de créditos excedentes de CPU y el presupuesto sin créditos): léalo entero y aplíquelo solo si todo coincide. Se comprueba después del paso 4, porque la página llega con la interfaz.
4. **Desplegar** (Actions → *Desplegar* sobre `main`, con el CI en verde) y espere el reemplazo de servidores; si falla, vea «Si *Desplegar* falla». La aplicación nueva y el agente de WhatsApp salen en la misma imagen: no la reemplace por una anterior solo en parte.
   **Cómo comprobarlo:**
   - `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/marketing` responde 401 (sin sesión).
   - `/marketing/` carga con un usuario de gerencia y muestra campañas, segmentos, margen y reorden; con un asesor, «sin permiso».
   - En *Precios y reglas* aparecen el tipo «Volumen», los tres tramos y el margen «27 % del precio con IVA».
   - Una cotización de $706.000 de lista a un particular (1 SU-301 y 1 MO-202) sale en $698.900. Crea una solicitud real: hágala con un cliente de prueba y ciérrela como perdida.

### Revertir
No hace falta tocar el código ni la columna. Con la base en la versión 8 y la aplicación nueva o la anterior, desactive la regla de margen de 36,99 y los tres tramos **por tipo y valor, no por identificador** (el identificador cambia de una base a otra). La regla de margen no se edita en la interfaz, así que este es el SQL exacto, con el dueño de las tablas:
```sql
SET search_path TO carsystem, pg_temp;
BEGIN;
UPDATE reglas_precio SET activo = false, actualizado_en = now()
 WHERE activo AND tipo = 'margen_minimo' AND porcentaje = 36.99;
UPDATE reglas_precio SET activo = false, actualizado_en = now()
 WHERE activo AND tipo = 'volumen' AND (subtotal_minimo_cop, porcentaje) IN ((500000, 1), (1000000, 2), (2000000, 3));
COMMIT;
```
- Vuelve a regir la regla de margen activa con `vigente_desde` más reciente que quede; los precios ya cotizados no cambian. Repetirlo no cambia nada.
- Si gerencia cambió el valor o el porcentaje de un tramo, esa fila no coincide y sigue activa: desactívela en *Precios y reglas*.
- Compruebe con la consulta de comprobación del paso 2: `activo` en falso para esas cuatro reglas, y `precio_minimo('EL-401')` con el margen anterior (con 37 %, 379490).
- Probado el 2026-12-02 en una copia de la base local (`carsystem_local`, con una regla anterior de 37 agregada en la copia): las cuatro reglas pasaron a inactivas, la de 37 quedó activa y la segunda ejecución no cambió nada.
- Para volver también a la aplicación anterior, escriba el SHA anotado en `/carsystem/prod/app/imagen` («Si *Desplegar* falla», paso 2).

## Retiro (después de la calificación)
1. Copia local de la base: `python -m scripts.respaldo` con `DATABASE_URL_ADMIN` apuntando a RDS por el túnel (misma URL del paso 9.4; deja un JSON en `respaldos/`; compruébelo con `--probar` si es necesario).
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
6. **Migraciones v6 (fotos, ADR-008) y v7 (campañas y preguntas de la IA).** La versión actual exige la 7: el mismo comando aplica las que falten.
