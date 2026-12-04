# Carsystem 360 · MVP (Bootcamp 2, nivel alto)

Catálogo de repuestos con cotización automática, descuento por volumen (1, 2 y 3 % desde $500.000, $1.000.000 y $2.000.000) y margen mínimo del 27 % del precio, bandeja del asesor con borrador de IA, cierre que descuenta existencias, tablero de indicadores, página *Marketing* para gerencia (campañas, segmentos de clientes, margen y punto de reorden) y ocho controles de seguridad. Objetivo: **reducir el tiempo de respuesta en la venta** (mediana actual 4 h).

**MVP publicado:** https://di7x59mz5tbyq.cloudfront.net · equipo: `/login/` · resumen del despliegue: [docs/despliegue.md](docs/despliegue.md)

## Arranque (un solo comando)
| Sistema | Comando |
|---|---|
| Windows | `iniciar.bat` |
| Linux / macOS | `./iniciar.sh` |

Requisitos: Python 3.11 o superior. **No hace falta Node.js**: la interfaz ya está compilada en `frontend/out/`.
Base de datos PostgreSQL ([ADR-005](docs/architecture/decisions/ADR-005-postgres-supabase.md)): ponga en `.env` la `DATABASE_URL` de Supabase (Connect → Session pooler). Sin ella, el script levanta un PostgreSQL local con Docker.
La primera vez el script crea `.env` desde `.env.example` y pide las contraseñas de los usuarios `gerencia` y `asesor`.
Luego abra **http://127.0.0.1:8000** (equipo: `/login/`, documentación de la API: `/api/docs`).

Publicación en AWS: [docs/despliegue.md](docs/despliegue.md) (resumen para el jurado). Alternativa con Docker, pasos de despliegue y retiro: [docs/despliegue-operacion.md](docs/despliegue-operacion.md).

## Cómo probarlo (jurado)
1. **Rama con existencias (H2):** en el catálogo elija Mazda · 3 · 2016 → "Solicitar precio" en FR-101 → complete el formulario → el precio aparece en segundos y Make envía el correo.
2. **Rama sin existencias (H3):** pida 13 unidades de FR-101 (hay 12) o la batería EL-401 → entre como `asesor` → **Bandeja** → revise el borrador → "Confirmar y enviar precio" → "Cerrar solicitud".
3. **Seguridad:** como `asesor`, intente `PUT /api/productos/FR-101/precio` → **403**; busque la marca `' OR 1=1 --` → no devuelve todo el catálogo.
4. **Tablero (H4):** Power BI → Obtener datos → Web → `http://127.0.0.1:8000/api/kpi/solicitudes` → Actualizar tras una cotización nueva.
5. **Guías:** cada pantalla tiene un botón **Guía** (en el catálogo, "¿Cómo funciona?") que hace un recorrido en vivo sobre la página. En el catálogo y la bandeja se abre solo la primera vez.
6. **Cuentas del equipo:** no hay registro abierto. Gerencia crea usuarios en *Gerencia › Usuarios*, con invitación por correo o contraseña; cada usuario puede recuperar su contraseña desde "¿Olvidó su contraseña?".

## Qué decide la IA y qué no
- Gemini clasifica la urgencia y redacta el borrador de la bandeja. El asesor lo revisa antes de enviarlo.
- El precio siempre lo calcula la API. Un borrador que contenga cifras de dinero se descarta.
- A Gemini no se le envían los campos de nombre, correo ni teléfono. Los correos y teléfonos que el cliente escriba en el mensaje se ocultan; un nombre escrito ahí sí llega.
- Si Gemini falla, la bandeja sigue funcionando sin borrador.

Más detalle en la [nota de IA](docs/nota-ia.md).

## Tecnología

| Capa | Herramientas |
|---|---|
| Interfaz | Next.js, React, TypeScript, Tailwind CSS y shadcn/ui, exportada como sitio estático |
| API | Python, FastAPI, psycopg 3, Docker |
| Base de datos | PostgreSQL 17, con reglas de negocio, auditoría y seguridad por fila (RLS) en la propia base |
| IA y automatización | Gemini, Make (correos y WhatsApp) |
| Infraestructura | AWS `us-east-2`, Terraform, GitHub Actions |
| Pruebas | pytest, lint y tipos de la interfaz, `terraform validate` y tflint |

## Infraestructura en la nube
Todo corre en AWS. CloudFront es la única entrada pública: el balanceador, los servidores y la base están en subredes privadas. El código está en [`infra/`](infra/), el diseño en el [documento de arquitectura](docs/architecture/2026-12-01-aws-architecture-design.md) y la decisión en [ADR-006](docs/architecture/decisions/ADR-006-aws-terraform.md).

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 320, "nodeSpacing": 35, "rankSpacing": 45}}}%%
flowchart TB
    USR["Navegador<br/>clientes, asesores y gerencia"]
    INT["Make (agente de WhatsApp)<br/>y Power BI (indicadores)"]
    CF["<b>CloudFront</b><br/>HTTPS y encabezados de seguridad"]
    S3F[("<b>S3</b> privado<br/>interfaz estática")]

    subgraph VPC["VPC · us-east-2 · zonas 2a y 2b"]
        subgraph APP["Subredes privadas de aplicación"]
            ALB["<b>ALB</b> interno"]
            EC2["<b>EC2 Auto Scaling</b> · 1 a 2 t3.micro<br/>Docker con FastAPI"]
        end
        subgraph DAT["Subredes privadas de datos"]
            RDS[("<b>RDS PostgreSQL 17</b><br/>una zona, sin ruta a Internet")]
        end
        subgraph PUB["Subredes públicas"]
            NAT["<b>NAT Gateway</b> regional"]
        end
        IGW["<b>Internet Gateway</b>"]
    end

    SRV["<b>Servicios de AWS</b><br/>ECR · imagen Docker<br/>SSM · secretos y acceso sin SSH<br/>CloudWatch · logs"]
    EXT["<b>Servicios externos</b><br/>Gemini · urgencia y borrador<br/>Make · envío de correos"]

    USR -->|HTTPS| CF
    INT -->|"HTTPS, /api/*"| CF
    CF -->|"/* con OAC"| S3F
    CF -->|"/api/* por VPC origin"| ALB
    ALB -->|"puerto 8000"| EC2
    EC2 -->|"5432, TLS verificado"| RDS
    EC2 -->|"solo salida"| NAT
    NAT --> IGW
    IGW --> SRV
    IGW --> EXT

    classDef red fill:#6D3FC4,stroke:#4A2A8A,color:#fff
    classDef computo fill:#B34A08,stroke:#7A3406,color:#fff
    classDef datos fill:#2E5FD0,stroke:#1B3C8A,color:#fff
    classDef archivos fill:#3F7A1D,stroke:#28500F,color:#fff
    classDef otros fill:#4B5563,stroke:#1F2937,color:#fff
    class CF,NAT,IGW,ALB red
    class EC2 computo
    class RDS datos
    class S3F archivos
    class USR,INT,EXT,SRV otros
```

El diagrama omite el endpoint de gateway de S3, que evita pasar por el NAT el tráfico de los servidores hacia S3.

### Despliegue y monitoreo
Un push nunca despliega. Una persona lanza el flujo [*Desplegar*](.github/workflows/desplegar.yml) sobre `main`, y este exige que el CI haya pasado para ese mismo commit. Terraform también se aplica a mano. Pasos y retiro: [docs/despliegue-operacion.md](docs/despliegue-operacion.md).

```mermaid
flowchart LR
    DEV["Una persona<br/>lanza Desplegar"] --> GHA["<b>GitHub Actions</b>"]
    GHA -->|"OIDC, sin claves permanentes"| ROL["<b>IAM</b><br/>rol de despliegue"]
    ROL -->|"1 · imagen"| ECR["<b>ECR</b>"]
    ROL -->|"2 · etiqueta"| SSM["<b>SSM</b>"]
    ROL -->|"3 · interfaz"| S3["<b>S3</b> + invalidar CloudFront"]
    ROL -->|"4 · instance refresh"| ASG["<b>EC2 Auto Scaling</b>"]

    TF["<b>Terraform</b><br/>aplicado a mano"] -->|"estado con bloqueo"| EST[("<b>S3</b><br/>estado")]
    CW["<b>CloudWatch</b><br/>alarmas de ALB, EC2 y RDS"] --> SNS["<b>SNS</b>"] --> MAIL["Correo del equipo"]
    BUD["<b>AWS Budgets</b><br/>avisos al 50, 80 y 100 %"] --> MAIL
```

### Decisiones y sus costos

| Decisión | Por qué | Qué se sacrifica |
|---|---|---|
| Un solo origen: CloudFront sirve la interfaz y `/api/*` | La sesión y la protección CSRF funcionan sin CORS, y nadie puede saltarse CloudFront | El tramo CloudFront → ALB va por HTTP dentro de la red de AWS hasta tener dominio y certificado propios |
| RDS en una zona y un servidor mínimo | El proyecto usa los créditos del plan gratuito | No hay alta disponibilidad. Se activa cambiando variables de Terraform |
| RDS en lugar de Aurora | Costo estimado de 14 USD al mes frente a 44 | Escalar la base exige cambiar de instancia |
| Secretos en SSM Parameter Store | No tiene costo y los valores no quedan en el estado de Terraform | No hay rotación automática |
| Reglas de negocio también en PostgreSQL | Un error de la API no puede vender por debajo del mínimo ni borrar la auditoría | Más lógica en SQL que mantener y probar |

El costo estimado es de unos 80 USD al mes a precio de lista (diciembre de 2026). El entorno es temporal: se publica para la evaluación del bootcamp, hasta el 12 de diciembre de 2026, y después se destruye.

## Configuración (`.env`)
| Variable | Para qué |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Borrador y urgencia en la bandeja (sin clave, la bandeja funciona sin IA) |
| `MAKE_WEBHOOK_URL` | Un escenario de Make con router por el campo `tipo` envía todos los correos (cotizaciones, avisos al personal, invitaciones, restablecer contraseña). Ver [docs/make-correos.md](docs/make-correos.md) |
| `APP_URL` | URL pública para los enlaces de los correos (por defecto `http://127.0.0.1:8000`) |
| `VIGENCIA_DIAS` (7), `ROAS_UMBRAL`, `SEGUIMIENTO_MINUTOS` (2) | Reglas de negocio. Sin `ROAS_UMBRAL`, el umbral es 1 ÷ margen mínimo (3,70) en pantalla y no se envía la alerta; en AWS lo fija Terraform en 3,70 |
| `MARGEN_MINIMO_PCT` (37) | Margen sobre el costo (37 % sobre el costo es 27,0 % del precio). **Solo es un respaldo:** manda la regla `margen_minimo` de la base (36,99 desde la migración v8), que gerencia no edita en la interfaz. Este valor se usa solo si no hay ninguna regla activa: `python -m app.db.cargar` crea entonces una con él |
| `KPI_TOKEN` | Si se define, `/api/kpi` exige `?token=` |

## Estructura
| Ruta | Contenido |
|---|---|
| `app/` | API FastAPI: `api/` (endpoints), `reglas/` (precio, RFM, campañas), `integraciones/` (Make, seguimiento), `ia/` (Gemini), `auth/`, `db/` |
| `frontend/` | Next.js + TypeScript + shadcn/ui; `out/` es la exportación que sirve la API |
| `data/` | Los 9 CSV oficiales del expediente + compatibilidades normalizadas, conocimiento, campañas propias y metas |
| `tests/` | `pytest`: flujo, seguridad, precio e indicadores |
| `infra/` | Terraform: `bootstrap/` (estado remoto), `modules/` y `prod/` |
| `docs/` | Diseño, ADR, modelo de amenazas, despliegue, nota de IA, aportes, evidencias |
| `scripts/` | Alta de usuarios y respaldo/restauración |

## Integración continua
Cada pull request y cada push a `main` ejecutan [.github/workflows/ci.yml](.github/workflows/ci.yml): pruebas del backend y arranque real, lint y tipos de la interfaz, verificación de que `frontend/out` corresponde al código (huella en `out/.huella`) e imágenes Docker. **No despliega:** el despliegue a producción siempre es manual y aprobado por la dueña.

## Desarrollo
```
docker compose --profile pruebas up -d postgres-pruebas  # PostgreSQL local de pruebas (puerto 54333)
.venv/bin/python -m pytest -q          # pruebas del backend (nunca contra Supabase)
cd frontend && npm ci && npm run build # recompilar la interfaz (actualiza frontend/out)
# después de cambiar la interfaz: npm run build y subir frontend/out (CI lo verifica)
python -m scripts.respaldo --probar     # respaldo + prueba de restauración (SEC-07)
```

## Seguridad
- Los secretos van en `.env` (local) o en SSM Parameter Store (AWS), nunca en el repositorio.
- La API se conecta a la base con el rol `carsystem_api`, que no puede cambiar el esquema ni borrar la auditoría.
- Amenazas y controles: [modelo de amenazas](docs/security/threat-model.md).

## Estado
- [x] Cotización automática, bandeja, tablero y agente de WhatsApp
- [x] Infraestructura en AWS con Terraform y primer despliegue
- [ ] Descuento por volumen, margen del 27 % y página *Marketing*: código listo ([ADR-010](docs/architecture/decisions/ADR-010-volumen-y-margen.md), [diseño](docs/design/DESIGN-MKT-01.md)). Antes de publicar falta: autorización de la dueña para fusionar y desplegar; respaldo, migración v8, `terraform apply` (ruta `/marketing`) y *Desplegar*, en ese orden ([guía](docs/despliegue-operacion.md#publicar-el-descuento-por-volumen-y-la-página-marketing)); leer la versión de la base de producción (hoy desconocida); y confirmar con el equipo si el costo promedio incluye IVA, porque de eso depende el 27 %. Sin verificar: el `ROAS_UMBRAL` de producción. Siguen sin aprobar la oferta de inauguración y Carsystem Puntos
- [ ] Página *Productos* (crear y editar productos con sus fotos): código listo, **no publicado** ([ADR-011](docs/architecture/decisions/ADR-011-alta-de-productos.md), [diseño](docs/design/DESIGN-PROD-01.md)). Fusionada en `main`. Se publica junto con *Vendedores*, *PQR*, *Proveedores y festivos*, *Equipo*, *Proceso* y *Diagnóstico*: respaldo, migraciones v9 a v13 (y la v14 si `main` ya incluye el pedido web), `terraform apply` y *Desplegar*, en ese orden ([guía](docs/despliegue-operacion.md#publicar-todo-lo-pendiente)); antes hay que leer la versión de la base de producción (la 8 o mayor, según el último despliegue, que exige la 8). Falta además subir una foto real, porque las pruebas simulan S3; y comprobar que el escenario de Make activo escapa `items[].producto` con `escapeHTML()`. Sin verificar: producción, un teléfono real, un lector de pantalla y S3 real
- [ ] Página *PQR* (registrar, seguir y cerrar peticiones, quejas, reclamos y garantías): código listo, **no publicado** ([diseño](docs/design/DESIGN-TABLAS-01.md), parte 2). Trae la migración v10 y se publica junto con *Vendedores*, *Productos*, *Proveedores y festivos*, *Equipo*, *Proceso* y *Diagnóstico* ([guía](docs/despliegue-operacion.md#publicar-todo-lo-pendiente)).
- [ ] Página *Proveedores y festivos*, y festivos descontados del plazo que promete el agente y de las horas hábiles: código listo, **no publicado** ([diseño](docs/design/DESIGN-TABLAS-01.md), parte 3, primera mitad). Trae la migración v11 y se publica con las anteriores ([guía](docs/despliegue-operacion.md#publicar-todo-lo-pendiente)). Hasta entonces, el agente publicado promete llamadas también en festivos
- [ ] Páginas *Equipo* (personas, áreas y herramientas) y *Proceso* (las 9 etapas y sus responsables), y personas inactivas fuera de las PQR nuevas: código listo, **no publicado** ([diseño](docs/design/DESIGN-TABLAS-01.md), parte 3, segunda mitad). Fusionadas en `main`. Traen la migración v12 y dos rutas que exigen `terraform apply` antes de *Desplegar*, y se publican con lo anterior que falte ([guía](docs/despliegue-operacion.md#publicar-todo-lo-pendiente)).
- [ ] Página *Diagnóstico* (los 46 problemas de datos, que gerencia marca como resueltos con una nota, y las 9 entrevistas), publicaciones de julio a septiembre en *Marketing* e instrucciones de la IA en *Preguntas de la IA*: código listo, **no publicado** ([diseño](docs/design/DESIGN-TABLAS-01.md), parte 4). Trae la migración v13 y una ruta que exige `terraform apply` antes de *Desplegar*, y se publica con lo anterior que falte ([guía](docs/despliegue-operacion.md#publicar-todo-lo-pendiente)).
- [ ] Fotos de productos y solicitudes, con subida directa a S3 (fase 2): código listo ([ADR-008](docs/architecture/decisions/ADR-008-fotos-s3.md)); faltan las migraciones v6 y v7, `terraform apply` y el despliegue
- [ ] Ficha de producto y pedido en la web: código listo ([ADR-009](docs/architecture/decisions/ADR-009-pedido-web.md), [diseño](docs/design/pedido-web.md)), sin desplegar. Faltan las decisiones de la dueña y los pasos de la [guía](docs/despliegue-operacion.md#publicar-el-pedido-web): respaldo, migraciones, Terraform, Make y *Desplegar*
- [ ] Retiro del entorno de AWS después de la evaluación

El análisis del caso y los datos de origen están en [bootcamp_carsystem](https://github.com/karvaroz/bootcamp_carsystem).


### Funcionalidades

El sistema tiene dos roles con cuenta, asesor y gerencia. Además hay visitantes sin cuenta y accesos automáticos. Gerencia puede hacer todo lo del asesor.

1. Visitante (sin cuenta)
Ver el catálogo, buscar por vehículo y abrir la ficha de un repuesto.
Armar y enviar una solicitud de cotización, con límite de envíos por IP.
Darse de baja del seguimiento con el enlace del correo.
Escribir por el botón de WhatsApp, si hay un número configurado.
Iniciar sesión, pedir recuperación de contraseña y restablecerla con el enlace.
2. Asesor

Cuenta

Cerrar sesión y cambiar su contraseña.

Bandeja

Ver solicitudes pendientes, abiertas y cerradas, y buscar en las cerradas.
Editar el borrador de respuesta, ver el precio y confirmar el envío al cliente.
Marcar que ya envió el correo a mano.
Cerrar una solicitud como ganada (con venta cruzada; descuenta existencias) o como perdida (con motivo).

Pedidos y clientes

Registrar pedidos que llegan por WhatsApp, teléfono o mostrador.
Buscar clientes.

Existencias

Consultar saldos y movimientos, sin modificarlos.

PQR

Ver, registrar, editar y cerrar.

Fotos

Subir fotos a solicitudes abiertas. No puede borrarlas ni cambiar las de productos.
3. Gerencia (además de lo anterior)

Resultados

Ver resultados, indicadores, marketing y publicaciones.
Ver la cartera RFM y el historial de compras de cada cliente.

Ventas

Productos: crear, editar, cambiar precio y administrar sus fotos.
Precios: ver el margen mínimo, y crear y editar reglas de precio.
Clientes: crear y editar.
Campañas: ver, crear y editar.
Vendedores: activarlos o desactivarlos y reasignar una compra confirmada.
Conversaciones: leer las de WhatsApp.

Operación

Registrar entradas o conteos de inventario.
Reabrir una PQR cerrada.
Borrar fotos.

Empresa

Equipo: empleados (crear y editar), áreas (editar) y herramientas (crear y editar).
Proceso: ver y editar las etapas.
Proveedores: ver, crear y editar.
Festivos: ver, crear, editar y eliminar.

Sistema

Preguntas de la IA: crear y editar. Las instrucciones de la IA solo se consultan.
Usuarios: crear, cambiar rol o correo, activar o desactivar y restablecer contraseñas. No puede desactivarse ni quitarse su propio rol.
Auditoría: consultar quién hizo qué.
Diagnóstico: ver y resolver problemas de calidad de datos y ver los testimonios.
4. Accesos sin usuario

Agente de WhatsApp (con clave propia)

Recibir y responder mensajes.
Consultar cotizaciones y alternativas, y modificar el carrito.
Preparar y confirmar compras.

Indicadores para Power BI (con token)

Leer los indicadores y las solicitudes sin nombre, correo ni mensaje.

Tareas automáticas

Enviar hasta 2 recordatorios a quien lo autorizó.
Reintentar correos pendientes.
Borrar a las 25 horas las direcciones IP guardadas para limitar peticiones.
