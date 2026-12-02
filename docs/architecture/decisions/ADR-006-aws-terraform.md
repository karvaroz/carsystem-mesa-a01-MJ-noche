# ADR-006 · Publicación en AWS (us-east-2) con Terraform: frontend en S3 + CloudFront, API en EC2 con ALB y Auto Scaling, base en RDS

**Estado:** PROPUESTO, pendiente del dueño · **Fecha:** 2026-12-01 · **Reemplaza:** ADR-002 (dónde se publica) y, de ADR-005, el proveedor de la base (Supabase → RDS). **Mantiene:** ADR-004 (interfaz exportada en el mismo origen que la API) y el resto de ADR-005 (psycopg, esquema `carsystem`, SQL explícito). · **Diseño:** [2026-12-01-aws-architecture-design.md](../2026-12-01-aws-architecture-design.md)

## Contexto
El dueño quiere publicar el MVP solo en AWS, para el jurado hasta el 12/12/2026 y como arquitectura de producción, con el frontend separado del backend, imágenes subidas con URL prefirmada y Terraform. La cuenta es del plan gratuito (USD 100 de créditos) y una SCP de la organización solo permite servicios regionales en `us-east-2` y niega CloudFormation.

## Decisión
1. Región **us-east-2**.
2. Frontend: S3 privado + CloudFront con OAC. `/api/*` va por CloudFront hacia un **ALB interno** (VPC origin): un solo origen HTTPS, la sesión y el CSRF siguen igual.
3. API: contenedor Docker desde ECR en EC2 t3.micro, Auto Scaling 1–2, subredes privadas, salida por un NAT Gateway regional.
4. Base: RDS PostgreSQL 17 db.t4g.micro en una zona, privada, con TLS verificado.
5. Imágenes: bucket privado, subida y lectura con URL prefirmadas emitidas por la API.
6. Secretos en SSM Parameter Store; acceso a servidores con Session Manager; despliegue desde GitHub Actions con OIDC.
7. Infraestructura con **Terraform**, con estado en S3 y bloqueo nativo, aplicada a mano por el dueño.

## Alternativas descartadas
- **Alta disponibilidad completa ahora** (RDS en dos zonas, 2 servidores): ≈ USD 102/mes; queda como cambio de variables.
- **Arquitectura mínima** (un EC2 sin ALB ni NAT): más barata, pero no sería lo que se presenta como producción.
- **CDK o CloudFormation:** la SCP niega CloudFormation; además el dueño pidió Terraform.
- **ALB público con encabezado secreto:** más superficie que un ALB interno detrás de CloudFront VPC origins.
- **Aurora PostgreSQL** (Serverless v2 o provisionado): ≈ USD 44–60/mes frente a ≈ USD 14. La pausa automática ahorra, pero agrega unos 15 s de arranque en frío. El dueño eligió RDS el 2026-12-01.
- **Secrets Manager:** costo por secreto sin necesidad de rotación automática todavía.

## Consecuencias
- Costo ≈ USD 80/mes de lista; ≈ USD 29 hasta el 12/12; los créditos alcanzan ≈ 37 días. Hay que destruir o pasar a plan pagado antes de que se acaben.
- Cambios de código: encabezados de seguridad en CloudFront, IP real del cliente detrás de proxies, CA de RDS, seguridad con varios procesos (bloqueo de recordatorios y límites en PostgreSQL), y en fase 2 tabla e API de imágenes para `productos`, `usuarios`, `vendedores`, `clientes` y `solicitudes`. Los dos cambios de esquema requieren aprobación nombrada (GOV-AUTH-008).
- El agente de WhatsApp se publica en AWS: Make llama a `/api/agente/*` a través de CloudFront.
- El despliegue se destruye después de la calificación. La protección contra borrado se controla con una variable de Terraform.
- Dependencia nueva: Terraform (BSL 1.1); OpenTofu como alternativa abierta.
- `iniciar.bat` / `iniciar.sh` y `docker-compose.yml` siguen funcionando en local sin cambios.
