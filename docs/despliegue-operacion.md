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
8. **Encender los servidores.** En `terraform.tfvars` ponga `asg_min = 1` y `asg_deseado = 1` (o quite las dos líneas: son los valores por defecto), y ejecute `terraform plan -out plan.bin`, `terraform apply plan.bin` y `rm plan.bin`. La instancia lee SSM y levanta el contenedor `carsystem-api`; **hasta completar el paso 9 la API no arranca** (se niega a correr con una versión de esquema menor que la que exige, hoy la 13, `app/main.py`), el destino del ALB queda no saludable y, pasado el periodo de gracia (300 s), el Auto Scaling group reemplazaría la instancia. Por eso, **en cuanto termine el `apply`** (antes de que pasen los 300 s), suspenda esas acciones con el comando del paso 9.1.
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
Diseño: [DESIGN-TABLAS-01](design/DESIGN-TABLAS-01.md), partes 1 a 4, y [DESIGN-PROD-01](design/DESIGN-PROD-01.md). Los pasos los ejecuta la dueña, en este orden: ningún agente fusiona, migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-TABLAS-01 no los autoriza. Nada de esta sección se ha ejecutado en AWS.

**Esta sección publica todo lo que está en `main` desde la v8:** Vendedores, Productos (migración v9), PQR (migración v10), Proveedores y festivos (migración v11), Equipo y Proceso (migración v12), y Diagnóstico, las publicaciones y las instrucciones de la IA (migración v13). *Desplegar* publica siempre todo `main` y la API nueva no arranca con una base menor que la 13, así que sale junto todo lo que falte. Los pasos son los mismos si la producción está en la versión 8 (lo último que se sabe: la aplicación del commit `eb7ec82`) o si antes se publicó hasta la 11 o hasta la 12: el punto 3 de «Antes de empezar» lo aclara. Los detalles de Productos (mensajes normales, cuándo detenerse y comprobaciones) están en «Publicar la página Productos».

### Antes de empezar
1. **Código.** Su copia local está en `main`, con el CI en verde. `ls db/migraciones` incluye de `v9.sql` a `v13.sql`, y `MIGRACIONES` en `app/db/conexion.py` va de la 4 a la 13 sin saltos. La primera línea de `v13.sql` dice que es la de los problemas de datos (DESIGN-TABLAS-01, parte 4): `feat/pedido-web` también usa ese número, y si se fusionó antes, la v13 es la suya y esta es la v14. Si es así, o si ya hay una `v14.sql`, esta sección quedó atrás: deténgase y siga la de esa versión.
2. **Conexión.** Túnel, `DATABASE_URL_ADMIN`, `DATABASE_URL` y la función `consulta`, como en los puntos 2 y 3 de «Antes de empezar» de «Publicar el descuento por volumen y la página Marketing».
3. **Versión de producción.**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   ```
   - **8:** siga. El paso 2 aplica de la v9 a la v13 en una sola transacción.
   - **De la 9 a la 12:** siga. El paso 2 aplica solo las que falten: desde la 11, la v12 y la v13; desde la 12, solo la v13. Haga después todos los demás pasos.
   - **Menor que 8:** deténgase y pregunte. `cargar` aplicaría también la v8, que cambia precios. Los cuidados están en «Si la producción está por debajo de la versión 8», en la sección de Productos; con la v13 en `main`, la versión final es 13.
   - **13:** las migraciones ya se aplicaron, o el 13 es de la otra rama. No repita nada: haga las comprobaciones del paso 2. Si todas coinciden, siga con el paso 3; si alguna falla, deténgase y pregunte.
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
   y el SQL de ese mismo paso 2 de Productos: `True | True | False | False` y dos triggers (la versión ahí es 13, no 9). El último `False` es correcto también desde la v11: la API puede cambiar el nombre de un proveedor, no la fila entera. Si algo no coincide, deténgase. Al terminar, `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel.
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica las rutas `/pqr`, `/gerencia/productos`, `/gerencia/vendedores`, `/gerencia/listas`, `/gerencia/equipo`, `/gerencia/proceso` y `/gerencia/diagnostico` en la función `carsystem-rutas`; sin este paso, esas páginas responden «Página no encontrada». Si ya publicó hasta la v11, las cuatro primeras ya están; si publicó hasta la v12, ya están todas menos `/gerencia/diagnostico`. En los dos casos **el paso sigue siendo obligatorio** por las que faltan. El plan debe cambiar esa función, salvo que ya lo haya aplicado con este `main`. No aplique si el plan borra o reemplaza algo o toca RDS.
4. **Desplegar** la aplicación y la interfaz, como en «Despliegue de rutina». La interfaz se publica antes que los servidores: hasta que termine el reemplazo, *Diagnóstico*, «Publicaciones de julio a septiembre» (en *Marketing*) e «Instrucciones de la IA» (en *Preguntas de la IA*) muestran un error; el resto de esas dos páginas funciona. Si la versión anterior es la 11 o menor, también *Equipo* y *Proceso* muestran un error. Si es la 8, además *PQR* y *Proveedores y festivos* muestran un error, *Productos* se ve incompleta (no cree ni edite productos) y «Ver conversación» no aparece.
5. **Comprobar.** Lo que ya comprobó al publicar una versión anterior no hace falta repetirlo; lo de *Diagnóstico*, siempre.
   - **PQR:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/pqr` responde 401 (sin sesión). Con un asesor y con gerencia, *PQR* abre y, con el estado «Todas», muestra las 10 históricas. No registre una PQR de prueba: no se puede borrar, solo cerrar.
   - **Productos:** la lista «Cómo comprobarlo, con *Desplegar* en verde» de su sección, incluidas la foto real y Make.
   - **Vendedores:** el punto 3 de «Publicar la página Vendedores y las conversaciones de WhatsApp».
   - **Proveedores y festivos:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/festivos` responde 401 (sin sesión); si responde 404, todavía atiende la versión anterior. Con gerencia, *Gerencia › Proveedores y festivos* muestra los festivos, y en la pestaña *Proveedores*, cada uno con sus referencias. Con un asesor, la página dice que no está disponible para su rol.
   - **Equipo y Proceso:** `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/empleados` responde 401 (sin sesión); si responde 404, todavía atiende la versión anterior. Con gerencia, *Gerencia › Equipo* muestra las 9 personas del expediente, las cinco áreas y las herramientas, y *Gerencia › Proceso*, las 9 etapas con sus responsables. Con un asesor, las dos páginas dicen que no están disponibles para su rol. No agregue una persona ni una herramienta de prueba: no se pueden borrar.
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

## Publicar la página Vendedores y las conversaciones de WhatsApp
Por sí sola no cambia la base, pero *Desplegar* publica todo `main`, que ya incluye las migraciones v9 (Productos), v10 (PQR), v11 (Proveedores y festivos), v12 (Equipo y Proceso) y v13 (Diagnóstico): la API nueva no arranca con la base en una versión menor que la 13. Siga «Publicar todo lo pendiente», que explica cómo publicar todas las páginas a la vez, y haga también la comprobación del punto 3 de aquí.
1. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/gerencia/vendedores`; sin este paso, la página responde «Página no encontrada».
2. **Desplegar,** como en «Despliegue de rutina». Mientras se reemplazan los servidores, la interfaz nueva trabaja con la API anterior: «Ver conversación» no aparece hasta que terminen.
3. **Comprobar** con un usuario de gerencia: *Gerencia › Vendedores* muestra los vendedores, y la bandeja muestra «Ver conversación» en una solicitud abierta con mensajes. Con un asesor, la página dice que no está disponible para su rol.

Para revertir, publique la versión anterior: no hay datos que deshacer.

## Publicar el descuento por volumen y la página Marketing
Decisión: [ADR-010](architecture/decisions/ADR-010-volumen-y-margen.md). Diseño: [DESIGN-MKT-01](design/DESIGN-MKT-01.md). Los pasos los ejecuta el dueño, uno después de otro y el mismo día: ningún agente migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-MKT-01 no los autoriza.

Los comandos y el SQL se ensayaron el 2026-12-02 en copias locales, con un dueño sin permisos de superusuario como el de RDS. Lo que depende de AWS o de GitHub no se ha ejecutado para esta versión.

**Esta sección es para un `main` cuya última migración es la v8.** El actual incluye de la v9 a la v13: `cargar` aplica todas las que falten y deja la versión en 13, no en 8, y la aplicación exige la 13. Use «Publicar todo lo pendiente»; si la producción está por debajo de la 8, deténgase y pregunte antes de migrar.

### Antes de empezar
1. **Código.** El cambio está fusionado en `main` con el CI en verde, y su copia local está en ese `main` (`git switch main && git pull`). Fusionar no publica nada. Trabaje en la raíz del repositorio con el entorno de Python activo. **Con el `main` actual (de la v9 a la v13), no use esta sección sola:** el paso 2 aplicaría también esas cinco y dejaría la versión en 13. Siga «Publicar todo lo pendiente».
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
   - **7:** siga solo con código cuya última migración es la v8. Con el `main` actual, deténgase y pregunte: el paso 2 aplicaría de la v8 a la v13 juntas.
   - **Menor que 7:** el paso 2 aplica también las migraciones que falten (v6 y v7 llevan las fotos y las campañas). Siga además «Activar las fotos en un entorno ya desplegado».
   - **8, con código cuya última migración es la v8:** la migración ya se aplicó. No la repita: haga las comprobaciones del paso 2 y siga con el paso 3.
   - **8, con el `main` actual:** la v8 ya se aplicó, pero **no siga con el paso 3 ni lance *Desplegar***: la aplicación nueva no arranca con una base menor que la 13. Siga «Publicar todo lo pendiente»; su Terraform y su *Desplegar* publican también *Marketing*. Si *Marketing* aún no estaba publicada, haga al final además la lista «Cómo comprobarlo, con *Desplegar* en verde» del paso 4 de esta sección.
   - **De la 9 a la 13, con el `main` actual:** son versiones correctas (no es «otra base»). Siga «Publicar todo lo pendiente», que dice qué hacer con cada una.
   - **Mayor que 8 con código cuya última migración es la v8, mayor que 13, o un error como «relation … does not exist»:** deténgase y pregunte. Puede ser otra base.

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

   En una base local donde sí es superusuario, `--probar` compara los conteos. Con un respaldo de la versión 7 el resultado correcto es este, porque restaurar aplica la v8, que agrega cuatro reglas y su auditoría:
   ```
   Prueba de restauración: OK, no falta ninguna fila. El respaldo es de la versión 7 y la copia quedó en la 8: las migraciones agregaron
     auditoria: 4 más (47 → 51)
     reglas_precio: 4 más (2 → 6)
   ```
   Los totales cambian según la base. Con un respaldo de la versión 8 dice `OK, mismos conteos`. Con el `main` actual, la copia de un respaldo de la versión 7 u 8 queda en la 13 (de la v9 a la v13 no se agregan filas; `pqr` sale como tabla nueva con 0 filas): donde esta guía dice 8 para la versión de la copia, lea 13. `ERROR, conteos distintos` lista las tablas que no cuadran: si nadie estaba usando la base en ese momento, no confíe en ese respaldo.
2. **Migración v8.** En la misma terminal:
   ```bash
   python -m app.db.cargar
   ```
   Solo agrega: columna `subtotal_minimo_cop`, el tipo `volumen`, dos restricciones y un índice. Si la base tiene productos y está en una versión menor a 8, siembra una regla `margen_minimo` de 36,99 y tres tramos (1 % desde $500.000, 2 % desde $1.000.000, 3 % desde $2.000.000), una sola vez: repetirla no pisa lo que gerencia edite. No toca secuencias.

   **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.` y una lista de conteos.
   **Es normal aunque parezca un error, con el código de esta publicación (v8, anterior a la v9):** la línea `ERR clientes: 13 (esperado 12)`, con el número de clientes que tenga, y que el comando termine con código 1. Compara con los datos originales, y una base en uso ya tiene más clientes. Cuando sale esa lista, la migración **ya se aplicó**. La comprobación que vale es el SQL de abajo. *Desde la v9 esa línea ya no sale:* `productos`, `existencias` y `clientes` se comparan como mínimos (`esperado 12 o más`) y `cargar` termina con código 0; un `ERR` en ellas significa que hay menos filas que las iniciales.
   **Deténgase** si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale `ERR` en una tabla distinta de `clientes` (con el código de la v9, en una distinta de `productos`, `existencias` y `clientes`): la aplicación no agrega filas en las demás;
   - sale `Traceback`. Las migraciones van en una sola transacción: lea la versión con el SQL de abajo. Si sigue en la anterior, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.

   **Con el atajo** `bash infra/prod/migrar-base.sh` (cierre antes el túnel manual) pasa lo mismo (con el código anterior a la v9): si hay un `ERR` en `clientes`, termina con `cargar terminó con código 1` en vez de `Base lista`. Después muestra `permiso temporal rds_superuser retirado`; si en su lugar sale `ATENCIÓN`, ejecute el `REVOKE` que indica. Para el SQL de abajo hay que volver a abrir el túnel manual.

   **Cómo comprobarlo:**
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';   -- 8 (13 con el main actual)
   SELECT regla_id, tipo, subtotal_minimo_cop, porcentaje, activo FROM carsystem.reglas_precio
   WHERE tipo IN ('margen_minimo', 'volumen') ORDER BY regla_id;       -- 36,99 y tres tramos, activos
   SELECT carsystem.precio_minimo('EL-401');                           -- 379463 si su costo sigue en $277.000
   ```
   La regla de margen anterior también sale activa: es normal, rige la más reciente. Los porcentajes se ven con punto (`36.99`). **Deténgase** si la versión no es 8 (con el `main` actual, debe ser 13) o falta alguna de las cuatro reglas: no siga con el paso 4.

   **Qué cambia desde este paso, aunque la aplicación anterior siga activa:**
   - El margen mínimo pasa a 27 % del precio con IVA. Si antes regía 20, con los precios y costos iniciales, la batería EL-401 de un taller sube de $365.800 a $379.500 y el alternador EL-402 de $655.500 a $680.900 (pedidos pequeños).
   - Los tramos todavía no rigen: la aplicación anterior no los aplica.
   - En *Precios y reglas*, la aplicación anterior muestra los tres tramos como «Oferta · Todos los clientes · todo el catálogo». **No son ofertas y no se aplican.** Desactivarlos desde ahí da un error («Revise los datos enviados», 422), y editarlos también («Los datos no cumplen una regla del negocio», 409). No los toque; si hace falta desactivarlos, use el SQL de «Revertir».

   **Al terminar las comprobaciones**, ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel (Ctrl+C). Así ningún comando posterior usa la base de producción por error.
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/marketing`; sin este paso, `/marketing/` responde «Página no encontrada».
   **Si sale bien**, el plan cambia la función `carsystem-rutas` de CloudFront y el `apply` termina en `Apply complete!`.
   **Es normal** que también traiga cambios de otros PR ya fusionados que aún no se hayan aplicado: la alarma de créditos excedentes de CPU y el presupuesto sin créditos.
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

**1. Solo los precios.** No hace falta tocar el código ni la columna. Con la base en una versión de la 8 a la 13 y la aplicación nueva o la anterior, desactive la regla de margen de 36,99 y los tres tramos **por tipo y valor, no por identificador** (el identificador cambia de una base a otra). La regla de margen no se edita en la interfaz, así que este es el SQL exacto. Prepare la conexión y `consulta` como en «Antes de empezar»:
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
- **Compruebe** con el SQL del paso 2: `activo` en `False` para esas cuatro reglas, y `precio_minimo('EL-401')` con el margen anterior (332400 si era 20 %). La versión no cambia (de la 8 a la 13): es correcto.

**2. También los servidores.** Compruebe que la imagen existe y escriba el SHA anotado en `/carsystem/prod/app/imagen` («Si *Desplegar* falla», paso 2). Eso solo cambia los servidores que arranquen después. Para reemplazar los que ya están funcionando, inicie un reemplazo con el comando de abajo y espere `Successful`, que se consulta con el comando del paso 1 de esa sección. Sin probar en este repositorio:
```bash
aws autoscaling start-instance-refresh --region us-east-2 --auto-scaling-group-name carsystem-api --preferences '{"MinHealthyPercentage":100,"MaxHealthyPercentage":200,"InstanceWarmup":420}'
```
La aplicación anterior funciona con la base en la versión 8 (o de la 9 a la 13) y no aplica los tramos, pero el margen de 36,99 sigue rigiendo si no hizo el nivel 1. **La interfaz sigue siendo la nueva:** *Marketing* muestra un error, *Precios y reglas* muestra el margen solo «sobre el costo» y los tramos como «Pedidos desde $0», y no se pueden crear ni editar reglas. No lo deje así más de lo necesario: siga con el nivel 3.

**3. Servidores e interfaz.** *Desplegar* publica la imagen y la interfaz del mismo commit, así que repetir el despliegue anterior devuelve las dos. En GitHub: Actions → *Desplegar* → abra la ejecución en verde del SHA que anotó → «Re-run all jobs». GitHub usa el commit de esa ejecución, no el `main` actual, y lo permite hasta 30 días después de la ejecución original. No hace falta el nivel 2. **Sin probar en este repositorio.**
- **Si sale bien** queda en verde, el enlace *Marketing* desaparece y `/api/marketing` responde 404.
- Si no permite repetirla, revierta la fusión en `main` con un PR, espere el CI en verde y lance *Desplegar*.
- La aplicación anterior vuelve a mostrar los tramos como «Oferta · Todos los clientes · todo el catálogo», activos o inactivos según el nivel 1. No se aplican, y solo se desactivan con el SQL del nivel 1.
- Para publicar otra vez la versión nueva, lance *Desplegar* sobre `main` con el cambio incluido.

**Respaldos.** Un respaldo tomado después de la v8 **no** se restaura con código anterior a la v8: falla con `reglas_precio_tipo_check` y no queda nada a medias. Restáurelo con el código de `main` que incluye `db/migraciones/v8.sql`. Al revés sí funciona: un respaldo anterior a la v8 se restaura con el código nuevo y queda en la versión 8, con las reglas nuevas.

## Publicar la página Productos
**`main` ya incluye también la v10 (PQR), la v11 (Proveedores y festivos), la v12 (Equipo y Proceso) y la v13 (Diagnóstico): empiece por «Publicar todo lo pendiente»,** que las publica juntas y remite aquí para los detalles. Donde esta sección espera la versión **9** al final, hoy es la **13**, y la API nueva no arranca con una base menor que la 13.

Decisión: [ADR-011](architecture/decisions/ADR-011-alta-de-productos.md). Diseño: [DESIGN-PROD-01](design/DESIGN-PROD-01.md). Los pasos los ejecuta el dueño, uno después de otro y el mismo día: ningún agente fusiona, migra producción, aplica Terraform ni despliega (GOV-AUTH-006). La aprobación APR-PROD-01 no los autoriza.

Los comandos y el SQL se ensayaron el 2026-12-03 en una base local desechable (PostgreSQL 17, con el usuario `postgres`, que a diferencia del dueño de RDS es superusuario). Lo que depende de AWS, de GitHub, de S3 real, de un teléfono o de un lector de pantalla **no se ha probado** para esta versión: las pruebas automáticas simulan S3.

### Antes de fusionar: la versión de producción
**Léala antes de fusionar,** con el SQL del punto 3 de «Antes de empezar», abajo. Ese SQL necesita el túnel, la variable `DATABASE_URL_ADMIN` y la función `consulta`: se preparan en la sección anterior, «Publicar el descuento por volumen y la página Marketing» → «Antes de empezar», punto 2 (túnel y variables) y punto 3 (`consulta`). *Desplegar* publica solo `main`: una vez fusionado este cambio, la v8 ya no se puede publicar sola, porque `python -m app.db.cargar` aplica la v8 y la v9 juntas y deja la versión en 9.
- **8:** no hay nada especial; siga esta sección.
- **9:** puede que ya esté aplicada, o que el 9 sea de otra rama: vea «Antes de empezar», punto 3.
- **Menor que 8** (por ejemplo, 6 o 7): elija **antes de fusionar**:
  - **(a) Publicar primero la v8,** con un `main` que todavía no tenga este cambio, siguiendo «Publicar el descuento por volumen y la página Marketing» hasta el final. Después fusione esto y siga esta sección desde la versión 8. Es lo más sencillo, porque cada publicación se comprueba por separado.
  - **(b) Publicar las dos juntas,** con este cambio ya en `main`: siga «Si la producción está por debajo de la versión 8», más abajo. Una sola migración, un solo Terraform y un solo *Desplegar*.

  **Si ya fusionó** este cambio y la producción está por debajo de la 8, la opción (a) ya no está disponible: siga la (b).
- **De la 10 a la 13** (PQR, Proveedores y festivos, Equipo y Proceso, y Diagnóstico): siga «Publicar todo lo pendiente».
- **Mayor que 13, o un error como «relation … does not exist»:** deténgase y pregunte. Puede ser otra base.

### Antes de fusionar: el número de la migración
**Resuelto (2026-12-03):** Productos es la v9, PQR es la v10, Proveedores y festivos es la v11, y Equipo y Proceso es la v12 (fusionada el 2026-12-03, PR 49). Lo que sigue explica por qué y sirve para la próxima rama.

**Pendiente: la v13.** La usan dos ramas: la de Diagnóstico (`claude/diagnostico`) y `feat/pedido-web`, que la tenía como v12 y pasa a la v13 porque la v12 ya está en `main`. La que se fusione **segunda** pasa a la v14, en los cinco lugares de abajo y en los documentos. Lo más probable es que el pedido web se fusione primero y la segunda sea la de Diagnóstico. En ese caso:
- Búsquelos con `git grep -nwE "v?13" -- README.md docs/despliegue.md docs/design docs/security`. También salen otros números 13 (`TH-13`, `SR-13`, fechas): esos no cambian.
- Revise también, aunque no lleven el número, los títulos, las listas de versiones, las cuentas («esas cinco») y las condiciones para detenerse de «Publicar todo lo pendiente», que entonces debe publicar las dos migraciones, la v13 del pedido web y la v14.
- Si la producción ya está en 13, la segunda rama no puede quedarse con ese número: su migración no se aplicaría.

`feat/pedido-web` (pedido en la web) también traía una migración llamada **v9**, con otro contenido. Solo una puede llamarse v9, porque una base que ya está en la versión 9 **no vuelve a ejecutar** una segunda v9: `preparar_base` aplica una migración solo si la versión de la base es menor que su número.

La rama que se fusione **segunda** toma el número siguiente (v10) y lo cambia en cinco lugares: el nombre del archivo `db/migraciones/vN.sql`, la lista `MIGRACIONES` y `VERSION` en `app/db/conexion.py`, la fila `version_esquema` y su condición `meta.valor::int < N` al final del SQL, y las pruebas que fijan el número. Si lo olvida y una base ya está en 9, los permisos o las tablas de la otra rama **no se crean** aunque la versión diga 9: por eso el paso 2 comprueba los permisos y no solo la versión.

Si **esta** rama es la segunda, los números de esta guía también cambian: «v9» y «versión 9» pasan a v10 y versión 10 en la sección «Publicar la página Productos» (incluidos sus bloques de SQL y la lectura de la versión), en el paso 8 del runbook («hoy la 9»), en la lista de Supabase y en las notas «con la v9» de la sección del descuento; también en `data-model.md`, `api-contract.md`, ADR-011, DESIGN-PROD-01, el README y el modelo de amenazas. Búsquelos con `git grep -n "v9\|versión 9\|la 9"`. Si es la otra rama la segunda, estos números no cambian.

### Antes de empezar
1. **Código.** El cambio está fusionado en `main` con el CI en verde, el número de migración está resuelto (arriba) y su copia local está en ese `main`. Fusionar no publica nada. Trabaje en la raíz del repositorio con el entorno de Python activo.
2. **Conexión.** Igual que en «Publicar el descuento por volumen…», «Antes de empezar», puntos 2 y 3: túnel abierto, `DATABASE_URL_ADMIN` y `DATABASE_URL` con la URL del dueño, y la función `consulta` para ejecutar SQL. Use esa misma terminal hasta terminar el paso 2.
3. **Lea la versión de producción** y guarde el resultado:
   ```sql
   SELECT valor FROM carsystem.meta WHERE clave = 'version_esquema';
   ```
   **Versión.** Es desconocida hasta que la lea.
   - **8:** siga.
   - **Menor que 8:** deténgase. El mismo comando aplicaría también la v8, que cambia precios. Siga «Si la producción está por debajo de la versión 8» (abajo) y no use la sección del descuento por volumen sola.
   - **9:** puede que ya esté aplicada, o que el 9 sea de otra rama. No repita nada: haga la comprobación del paso 2 y, si faltan permisos o triggers, deténgase y pregunte. **Si todo está correcto** (los permisos y triggers que da el SQL del paso 2), la migración ya está hecha: siga con el paso 3.
   - **De la 10 a la 13** (PQR, Proveedores y festivos, Equipo y Proceso, y Diagnóstico): siga «Publicar todo lo pendiente».
   - **Mayor que 13, o un error como «relation … does not exist»:** deténgase y pregunte. Puede ser otra base.

### Si la producción está por debajo de la versión 8 (v8 y v9 juntas)
Siga este camino si eligió la opción (b) de «Antes de fusionar», o si este cambio ya está fusionado en `main` y la producción está por debajo de la 8. Con este cambio en `main`, `python -m app.db.cargar` aplica en una sola transacción todo lo que falte (v6 y v7 si la versión es menor que 7, la v8 y la v9) y deja la versión en **9**. La sección del descuento por volumen sola no sirve en este caso: espera la versión 8 y dice «Deténgase si la versión no es 8». Haga esto, en este orden y el mismo día:
1. **Antes de tocar nada,** las comprobaciones previas de «Publicar el descuento por volumen y la página Marketing», «Antes de empezar»: la **versión**, la regla de **margen** (si es mayor que 36,99, ninguna o dudosa, deténgase y pregunte: la v8 bajaría el precio mínimo) y, si la versión es menor que 7, también «Activar las fotos en un entorno ya desplegado». En esta ruta, la migración de las fotos (su paso 2) y su Terraform (su paso 3) se hacen **una sola vez**, con los pasos de abajo.
2. **Respaldo,** igual que el paso 1 de esa sección, y anote el SHA que funciona.
3. **Migración, una sola vez:** `python -m app.db.cargar`. Es normal que dure un poco más. **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.`, los conteos con `OK` y el código de salida 0. Desde este momento rige el margen del 27 %, aunque la aplicación anterior siga activa (vea «Qué cambia desde este paso» en el paso 2 de esa sección).
   **Deténgase** si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale un `ERR` en cualquier tabla: pregunte. Con la v9 tampoco es normal en `clientes`;
   - sale `Traceback`. Las migraciones van en una sola transacción: lea la versión con el SQL del paso 2 de esta sección. Si sigue en la que anotó, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.
4. **Comprobaciones, las dos:**
   - La versión debe ser **9** (no 8).
   - El SQL del paso 2 de la sección del descuento por volumen: 36,99 y tres tramos activos, y `precio_minimo('EL-401')`.
   - El SQL del paso 2 de esta sección: los permisos y los dos triggers.
   **Deténgase** si la versión no es 9 o falta alguna regla, permiso o trigger.
5. **Terraform, una sola vez** (paso 3 de esta sección): el plan publica las dos rutas, `/marketing` y `/gerencia/productos`, y, si la versión era menor que 7, el bucket de fotos y el reemplazo de los servidores («Activar las fotos…», paso 3: espere `Successful` antes de seguir).
6. **Desplegar, una sola vez** (paso 4 de esta sección). Durante los minutos del reemplazo, la interfaz nueva trabaja con la API anterior: se aplican los dos avisos, el de *Marketing* y *Precios y reglas* (sección del descuento, paso 4) y el de *Productos* (abajo). Compruebe después con las dos listas: la de esa sección (`/api/marketing` responde 401, el pedido con descuento) y la de esta.
7. **Si hay que revertir,** use los dos «Revertir»: el nivel 1 de la sección del descuento (precios) y el de esta. La base se queda en 9.
No siga con el resto de esta sección salvo lo que remiten estos pasos.

### Pasos
El orden es este: respaldo, migración v9, Terraform y *Desplegar*. **La aplicación nueva se niega a arrancar con una base menor que la 9** (`app/main.py` compara la versión de la base con `VERSION` y falla al iniciar). **La aplicación anterior sí funciona con la base en la 9** (solo exige la 8 y la v9 no cambia tablas ni filas). Por eso la migración va antes de *Desplegar*, y por eso se puede migrar sin prisa por *Desplegar*.

1. **Respaldo.** Anote el SHA que funciona («Despliegue de rutina») y ejecute:
   ```bash
   python -m scripts.respaldo
   ```
   **Si sale bien** verá `Respaldo creado: …/respaldos/carsystem-AAAAMMDD-HHMMSS.json`; compruebe que el archivo pesa. Tiene datos de clientes: no lo comparta ni lo suba al repositorio. **Deténgase** si sale `Traceback` o el archivo no aparece: no migre sin respaldo. Para probar el archivo en una base local, o por qué no usar `--probar` contra producción, vea el paso 1 de la sección anterior.
2. **Migración v9.** En la misma terminal:
   ```bash
   python -m app.db.cargar
   ```
   Solo agrega permisos y auditoría: el permiso de insertar el nombre de un proveedor nuevo, el de borrar compatibilidades de vehículo (al editar un producto) y un trigger de auditoría en cada una de esas dos tablas. No cambia tablas ni filas. La API sigue sin poder borrar productos, existencias ni proveedores.

   **Si sale bien** verá `La base ya tenía v3; se aplicó solo lo que faltaba.`, una lista de conteos con `OK` (para productos, existencias y clientes dice `esperado 12 o más`) y el código de salida 0.
   **Desde la v9 ya no es normal ver `ERR clientes`:** si sale un `ERR`, deténgase y pregunte. En `productos`, `existencias` o `clientes` significa que hay menos filas que las iniciales.
   **Deténgase** también si:
   - sale `Base v3 creada y migrada.`: estaba conectado a una base vacía, no a producción;
   - sale `Traceback`. Las migraciones van en una sola transacción: lea la versión con el SQL de abajo. Si sigue en 8, no se aplicó nada. Si el mensaje dice `lock timeout`, una tabla estaba ocupada: espere un minuto y repita el comando. Con otro mensaje, pregunte.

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
   El resultado correcto es: versión `9`; `True | True | False | False`; y dos triggers, `carsystem.compatibilidades` y `carsystem.proveedores`. **Deténgase** si la versión no es 9 o cualquier otro valor es distinto: no siga con el paso 3.

   **Qué cambia desde este paso, aunque la aplicación anterior siga activa:** nada que se vea. Los permisos nuevos no los usa la aplicación anterior.

   **Al terminar las comprobaciones**, ejecute `unset DATABASE_URL_ADMIN DATABASE_URL` y cierre el túnel (Ctrl+C).
3. **Terraform** (en `infra/prod`): `terraform plan -out plan.bin`, léalo entero, `terraform apply plan.bin` y `rm plan.bin`. Publica la ruta `/gerencia/productos` en la función `carsystem-rutas` de CloudFront (`infra/modules/frontend/rutas.js`); sin este paso, `/gerencia/productos/` responde «Página no encontrada».
   **Si sale bien**, el plan cambia la función `carsystem-rutas` y el `apply` termina en `Apply complete!`.
   **Es normal** que también traiga cambios de otros PR ya fusionados que aún no se hayan aplicado, los mismos de la publicación anterior: la ruta `/marketing` (si no la aplicó), la alarma de créditos excedentes de CPU y el presupuesto sin créditos.
   **No aplique y pregunte** si el plan borra o reemplaza algo, si toca RDS o si cambia algo que no esté en esta lista. Si cambia la plantilla de lanzamiento, faltaba aplicar lo de las fotos: los servidores se reemplazan y hay que esperar `Successful`, como en el paso 3 de «Activar las fotos en un entorno ya desplegado».
4. **Desplegar** (Actions → *Desplegar* → Run workflow, sobre `main`, con el CI en verde). Espere a que quede en verde: el reemplazo de los servidores puede tardar hasta 30 minutos.
   **Si sale bien**, el último paso dice `Los servidores ya usan la versión nueva.`
   **Es normal durante esos minutos:** la interfaz se publica antes que los servidores, así que la interfaz nueva trabaja con la API anterior. En *Productos*, la lista se ve, pero sin categoría ni marca, y **todas las filas dicen «Sin fotos»**, aunque tengan fotos, porque la API anterior no envía esos datos. **Editar** muestra un error y **Nuevo producto** avisa que no se cargaron los proveedores y, al guardar, la API anterior lo rechaza: no se crea nada. No cree ni edite productos hasta que termine y recargue la página. Lo guardado no se daña. Estas descripciones salen de leer el código, no de ver la pantalla.
   **Si queda en rojo,** no lo repita a ciegas: siga «Si *Desplegar* falla». Si los servidores nuevos no llegan a estar sanos, compruebe primero la versión de la base con el SQL del paso 2: el servidor nuevo no arranca con una base menor que 9.

   **Cómo comprobarlo, con *Desplegar* en verde:**
   - `curl -s -o /dev/null -w '%{http_code}\n' https://<dominio>.cloudfront.net/api/proveedores` responde 401 (sin sesión). Es el resultado correcto. Si responde 404, todavía atiende la versión anterior, que no tiene esa ruta.
   - `/gerencia/productos/` carga con un usuario de gerencia, muestra los productos con su categoría, precio y número de fotos, y aparece como «Productos» en el menú *Gerencia*; con un asesor, «sin permiso».
   - **Una foto real.** Las pruebas automáticas simulan S3, así que falta una subida de verdad. En *Productos*, abra **Editar** en una referencia de las que dicen «Sin fotos», suba una foto en la sección *Fotos* y, sin iniciar sesión, compruebe que se ve en el catálogo. Si fue solo una prueba, elimínela en la misma sección (gerencia puede borrar fotos). No cree un producto de prueba: la aplicación no permite ocultarlo ni borrarlo.
   - **Cómo saber si las fotos están configuradas.** El bucket de fotos lo define `IMAGENES_BUCKET`, que pone Terraform en los servidores al activar las fotos («Activar las fotos en un entorno ya desplegado»). Si ya subió fotos desde *Precios y reglas* → *Fotos*, está configurado. Si no lo está, la API responde 503 con el mensaje «Las fotos no están configuradas en este servidor.»: al **Editar** sale en la sección *Fotos*, y al **crear** un producto con fotos el producto queda creado sin ellas, el formulario pasa a «Editar» y muestra ese mensaje. Es el comportamiento de ADR-008 (sin bucket, la aplicación funciona sin fotos): corrija la configuración de Terraform y vuelva a subirlas desde **Editar**. Otro mensaje, «El servicio de fotos no está disponible. Intente más tarde.», indica que S3 no respondió.
   - **Primer producto real.** Cree el primero que vaya a vender, con una foto. Debe verse en *Productos*, en el catálogo y en *Existencias* con 0 unidades. En el catálogo y en la ficha del repuesto dice «Bajo pedido» hasta registrar la entrada en *Existencias*; después, «Disponible». En *Auditoría* aparece «Creó un producto» con su usuario.
   - **Make.** Abra el escenario de correos que está **activo** en Make (no solo la guía) y compruebe que el contenido HTML usa `escapeHTML()` con `items[].producto`, además de `nombre` y `mensaje`. El nombre de un producto lo escribe ahora gerencia y puede llevar `<` o `&`. Está en el punto 6 del paso 12 de [make-paso-a-paso.md](make-paso-a-paso.md). Si no lo usa, agréguelo antes de crear productos con esos caracteres.

### Revertir
El producto creado por error no se puede ocultar ni borrar desde la aplicación: se corrige con **Editar** (menos el SKU). Revertir la publicación no borra los productos ya creados; la aplicación anterior los muestra.

**1. Servidores e interfaz.** *Desplegar* publica la imagen y la interfaz del mismo commit, así que repetir el despliegue anterior devuelve las dos. En GitHub: Actions → *Desplegar* → abra la ejecución en verde del SHA que anotó → «Re-run all jobs». GitHub usa el commit de esa ejecución, no el `main` actual, y lo permite hasta 30 días después de la ejecución original. La aplicación anterior funciona con la base en la 9. La ruta de CloudFront puede quedarse. **Sin probar en este repositorio.**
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
- **Compruebe** con el SQL del paso 2: `False | False | False | False` y ningún trigger. **La versión sigue en 9: es correcto** y no hay que bajarla. `python -m app.db.cargar` **no** vuelve a aplicar la v9 con la base en 9.
- Las filas de auditoría que los triggers ya escribieron se conservan.
- **Antes de volver a publicar la versión nueva, restaure los permisos y los triggers.** Con la base en 9 y sin ellos, la aplicación arranca, pero falla («Ocurrió un error») al crear un proveedor nuevo o al quitar un vehículo de un producto. Con el túnel y `consulta` preparados, ejecute el archivo de la migración, que es idempotente, y repita el SQL del paso 2 (debe dar `True | True | False | False` y los dos triggers):
  ```bash
  consulta < db/migraciones/v9.sql
  ```
  Verá `GRANT` dos veces y `DROP TRIGGER` y `CREATE TRIGGER` dos veces cada uno; la última línea, `INSERT 0 0`, es normal (la versión ya era 9).

**Respaldos.** Un respaldo con productos y proveedores nuevos se restaura con el código nuevo y el siguiente proveedor se crea sin choque de identidad (`test_respaldo_con_productos_nuevos`). Con código anterior a la v9: sin probar.

### Lo que la página no hace
No oculta ni borra productos, no reordena fotos (la primera que se sube es la portada) y no cambia el SKU ni el precio de lista (se cambia en *Precios y reglas*). Si dos personas editan el mismo producto a la vez, queda el último guardado. Un producto con el precio exactamente en el mínimo puede cotizarse hasta 100 pesos por encima de su precio de lista, porque el piso de la cotización se redondea hacia arriba a la centena.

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
8. **Migración v9 (alta y edición de productos, ADR-011).** Solo agrega dos permisos y dos triggers de auditoría. Lea antes «Publicar la página Productos».
9. **Migración v10 (PQR).** Solo agrega la tabla `pqr`, con sus permisos.
10. **Migración v11 (proveedores y festivos).** Solo agrega permisos y un trigger de auditoría. Lea antes «Publicar todo lo pendiente».
11. **Migración v12 (equipo y proceso).** Solo agrega la columna `activo` en `empleados`, permisos y tres triggers de auditoría. Lea antes «Publicar todo lo pendiente».
12. **Migración v13 (diagnóstico).** La versión actual exige la 13: el mismo comando aplica las que falten. Solo agrega tres columnas vacías en `calidad_datos`, una restricción y el permiso de escribir en ellas. Lea antes «Publicar todo lo pendiente».
