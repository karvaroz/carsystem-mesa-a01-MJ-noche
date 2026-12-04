# Despliegue del MVP

Este documento responde las cuatro preguntas de la guía del bootcamp: dónde quedó el MVP, por qué se eligió ese lugar, cómo se entra y qué controles se activaron. Los pasos para desplegar, publicar cambios y retirar el entorno están en el [manual de operación](despliegue-operacion.md).

## 1. Dónde quedó

| | |
|---|---|
| **URL pública (HTTPS)** | https://di7x59mz5tbyq.cloudfront.net |
| **Ingreso del equipo** | https://di7x59mz5tbyq.cloudfront.net/login/ |
| **API** | https://di7x59mz5tbyq.cloudfront.net/api/ (mismo dominio que la interfaz) |
| **Tablero de indicadores** | https://di7x59mz5tbyq.cloudfront.net/indicadores/ (página del MVP para gerencia, con línea base y meta) |
| **Endpoint de solo lectura** | `https://di7x59mz5tbyq.cloudfront.net/api/kpi/solicitudes?token=<KPI_TOKEN>` (para el conector Web de Power BI, si se usa) |
| **Proveedor y región** | AWS, `us-east-2` (Ohio) |
| **Disponible** | Hasta el 12 de diciembre de 2026. Después se retira (sección 5) |

**Arquitectura.** CloudFront es la única entrada pública:
- Las rutas `/*` sirven la interfaz desde un bucket S3 privado.
- Las rutas `/api/*` van a un balanceador interno (ALB) que no tiene dirección pública.
- La API corre en Docker (FastAPI) en 1 a 2 servidores EC2, en subredes privadas.
- La API es la única que se conecta a la base: RDS PostgreSQL 17, privada y sin ruta a Internet.
- Gemini y Make se llaman solo desde la API.

```mermaid
flowchart LR
    U["Navegador<br/>clientes, asesor y gerencia"] -->|HTTPS| CF["CloudFront"]
    PBI["Make y conector Web"] -->|"HTTPS /api/*"| CF
    CF -->|"/*"| S3[("S3 privado<br/>interfaz")]
    CF -->|"/api/*"| ALB["ALB interno"]
    ALB --> API["API FastAPI<br/>EC2 privado"]
    API -->|"TLS"| DB[("RDS PostgreSQL<br/>privada")]
    API --> EXT["Gemini · Make"]
```

Diagrama completo: [README](../README.md#infraestructura-en-la-nube). Diseño: [arquitectura AWS](architecture/2026-12-01-aws-architecture-design.md).

## 2. Por qué se eligió

La guía deja la publicación a decisión del equipo y pide justificarla. Elegimos AWS porque:

1. **Cumple las reglas de publicación de la guía:**
   - La URL es pública y tiene HTTPS.
   - La API, la base y las claves nunca llegan al navegador.
   - El bucket solo tiene la interfaz compilada, sin claves.
2. **Mantiene lo que pide la guía:** la interfaz y la API están en el mismo dominio. Por eso la sesión y la protección CSRF funcionan sin abrir CORS, como cuando la API sirve la interfaz en local.
3. **Sirve como producción real para Carsystem:** la base y los servidores quedan en red privada, y el entorno puede crecer cambiando variables de Terraform.
4. **Cuesta poco y tiene fin:** usamos los créditos del plan gratuito de AWS (unos 80 USD al mes a precio de lista), con alerta de presupuesto. El entorno se destruye después de la calificación.

**Diferencias con la propuesta de la guía, y por qué:**

| La guía propone | Usamos | Por qué |
|---|---|---|
| SQLite en el portátil | PostgreSQL 17 (RDS en la nube; Docker o Supabase en local) | Varios servidores necesitan una base compartida. PostgreSQL también aplica en la propia base el margen mínimo, la auditoría que no se puede borrar y la seguridad por fila ([ADR-005](architecture/decisions/ADR-005-postgres-supabase.md), [ADR-007](architecture/decisions/ADR-007-modelo-v3.md)) |
| Sin contenedores, integración continua ni balanceadores (fuera de alcance, no prohibidos) | Docker, GitHub Actions y un ALB interno | Docker empaqueta la misma API que corre en local. La integración continua ejecuta las pruebas antes de cada despliegue. El ALB permite que CloudFront llegue a la API sin exponerla a Internet ([ADR-006](architecture/decisions/ADR-006-aws-terraform.md)) |
| Respaldo copiando el archivo SQLite | Respaldos automáticos de RDS y `python -m scripts.respaldo --probar` | El script exporta cada tabla, la restaura en un esquema temporal y compara los conteos |

**Alternativa local (un solo comando):** si la URL pública no estuviera disponible, `iniciar.bat` (Windows) o `./iniciar.sh` (Linux o macOS) levantan el MVP en http://127.0.0.1:8000, siguiendo el [README](../README.md#arranque-un-solo-comando).

## 3. Cómo se entra

| Quién | Cómo |
|---|---|
| **Cliente** (taller o particular) | Abre la URL pública, busca por marca, línea y año, y pide precio. No necesita cuenta. Se puede entrar con el código de campaña, por ejemplo `https://di7x59mz5tbyq.cloudfront.net/?c=WA-CMP01` |
| **Asesor y gerencia** | Entran en `/login/` con el usuario y la contraseña que gerencia les creó. Los **usuarios de prueba** (uno por rol) van en el formulario docente, **nunca en el repositorio**. No hay registro abierto ni contraseñas por defecto. Quien olvide la contraseña la recupera desde «¿Olvidó su contraseña?» |
| **Tablero** | El tablero está integrado en el MVP, en la página *Indicadores*, en lugar de un archivo `.pbix`, como se acordó. Se actualiza con cada cotización nueva. El endpoint de solo lectura (sección 1) sigue disponible para el conector Web de Power BI. Su `KPI_TOKEN` se entrega con los usuarios de prueba, nunca en el repositorio |
| **Operación** (solo el dueño) | Session Manager de AWS, sin SSH ni puertos abiertos. El despliegue es manual con el flujo *Desplegar* de GitHub Actions |

La documentación interactiva de la API (`/api/docs`) solo funciona en la ejecución local. En la URL pública, CloudFront no publica `/openapi.json`.

## 4. Controles activados

### Al publicar (guía §4)

| Control | Cómo está activado | Cómo se comprueba |
|---|---|---|
| Solo HTTPS | CloudFront redirige HTTP → HTTPS. HSTS de un año, cookie de sesión `Secure` | `curl -I http://di7x59mz5tbyq.cloudfront.net/` responde **301** a `https://` |
| Base sin exponer | RDS en subredes privadas sin ruta a Internet. Solo la API se conecta, con el rol `carsystem_api` (permisos mínimos, sin cambios de esquema) y TLS verificado | La base no tiene dirección pública. Solo existe la entrada de CloudFront |
| Claves nunca en el bucket ni en el navegador | Los secretos (Gemini, Make, base, sesión, `KPI_TOKEN`) están en SSM Parameter Store cifrado. El bucket solo tiene la interfaz compilada. `.env` está en `.gitignore` | `/.env` responde 404. No hay claves en `frontend/out/` ni en el repositorio |
| Usuarios de prueba sin contraseñas por defecto | Los usuarios se crean con `scripts/crear_usuario.py`, que pide la contraseña. El código no trae usuarios | Sin sesión, `/api/rfm`, `/api/auditoria` y `/api/usuarios` responden **401** |
| Dos pasos (MFA) | MFA en la cuenta raíz de AWS y en los usuarios con acceso a la consola. El despliegue usa OIDC, sin claves de acceso permanentes | **Pendiente de confirmar por el dueño de la cuenta** (consola IAM → Security credentials) |
| Alerta de presupuesto | AWS Budgets de 100 USD, con avisos por correo al 50, 80 y 100 %. Alarmas de CloudWatch para el balanceador, los servidores y la base | `infra/modules/observabilidad/main.tf` |

### Los ocho controles de seguridad en la versión publicada

| # | Control | Dónde | Cómo lo verifica el jurado |
|---|---|---|---|
| 1 | Autenticación con contraseña en hash | bcrypt, en `app/auth/seguridad.py` | La tabla de usuarios solo guarda el hash |
| 2 | El rol se verifica en la API y solo gerencia cambia precios | `app/deps.py` y `app/api/gerencia.py` | Como `asesor`, `PUT /api/productos/FR-101/precio` → **403**. Sin sesión → **401** |
| 3 | Validación de entradas y consultas parametrizadas | Pydantic y SQL con parámetros (psycopg) | Buscar la marca `' OR 1=1 --` no devuelve el catálogo. Una solicitud vacía → **422** con los campos que faltan |
| 4 | Claves en variables de entorno | `.env` local y SSM en la nube; `.env.example` sin valores | El repositorio no tiene secretos |
| 5 | Solo datos del caso | Los CSV del expediente en `data/` | Sin datos personales reales fuera del expediente |
| 6 | Usuario y hora de cada cambio | Tabla `auditoria` con trigger en la base. La API no puede borrarla | Gerencia › Auditoría |
| 7 | Respaldo y restauración | Respaldos automáticos de RDS y `scripts/respaldo.py --probar` | El script restaura en un esquema temporal y compara conteos |
| 8 | La clave de Gemini solo está en la API y el asesor confirma | `app/ia/gemini.py`. Se descarta un borrador con cifras de dinero | Bandeja: el borrador no se envía hasta que el asesor lo confirma |

### Gobierno de datos

- **Seguimiento:** pide una autorización aparte de la Ley 1581, permite darse de baja (`/baja`) y envía máximo dos recordatorios.
- **Gemini:** recibe la solicitud sin nombre, correo ni teléfono.
- **Cartera RFM:** solo la ve gerencia.

## 5. Retiro después de la calificación

Después del 12 de diciembre de 2026 se hace, en este orden:
1. Respaldo de la base.
2. `terraform destroy`.
3. Revocar las claves de Gemini y Make.
4. Borrar los parámetros de SSM y las variables de GitHub.

Pasos exactos: [manual de operación, «Retiro»](despliegue-operacion.md#retiro-después-de-la-calificación).
