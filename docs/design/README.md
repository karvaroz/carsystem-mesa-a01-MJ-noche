# T-01 · Juego de diseño del MVP — DESIGN-MVP-01

**Estado:** PROPUESTO, pendiente de aprobación · **Fecha:** 2026-12-01 · **Playbook:** K083 (diseño de sistema)
Es preparación previa al bootcamp, permitida por la decisión K-2: **no contiene código del MVP**. El día del bootcamp estos archivos se copian a `docs/` del repositorio `carsystem-mesa-aNN`.

## Contenido

| Documento | Qué define | Destino en el repo del MVP |
|---|---|---|
| [domain-model.md](domain-model.md) | Roles, entidades, estados de la solicitud, reglas de negocio, casos borde y la **comprobación cruzada** | `docs/design/domain-model.md` |
| [data-model.md](data-model.md) | Tablas SQLite, restricciones, índices, acceso por rol y conteos de carga | `docs/design/data-model.md` |
| [api-contract.md](api-contract.md) | Endpoints, roles, errores, límites, Gemini y Make | `docs/design/api-contract.md` |
| [interface-spec.md](interface-spec.md) | Recorridos, pantallas, estados y accesibilidad | `docs/design/interface-spec.md` |
| [threat-model.md](threat-model.md) | 14 amenazas, 15 requisitos de seguridad y relación con los 8 controles | `docs/security/threat-model.md` |
| [adr/ADR-001](adr/ADR-001-stack-fastapi-sqlite.md) | Stack FastAPI + SQLite (**aceptado**) | `docs/architecture/decisions/` |
| [adr/ADR-002](adr/ADR-002-publicacion.md) | Dónde se publica (propuesto: local + OCI opcional) | ídem |
| [adr/ADR-003](adr/ADR-003-integraciones-salientes.md) | Gemini y Make solo desde la API, con un webhook y un router | ídem |

**Propuesta posterior:** [pedido-web.md](pedido-web.md) (`DESIGN-FICHA-01` y `DESIGN-PEDIDO-WEB-01`, 2026-12-02): ficha de producto y pedido en la web. Aprobada por el dueño (APR-PEDIDO-WEB-01) e implementada en el código; **sin desplegar** ([guía](../despliegue-operacion.md#publicar-el-pedido-web)).

## Comprobación cruzada (ARC-DES-011)

Las 5 comprobaciones **cumplen**. El detalle está en [domain-model.md §6](domain-model.md#6-comprobación-cruzada-arc-des-011). Lo único abierto son las decisiones de abajo.

## Decisiones que solo puede tomar el dueño o el negocio

Ningún valor de esta tabla viene de las fuentes; se completa antes del día o al inicio del bloque correspondiente.

| ID | Decisión | Quién | Valor por defecto si no llega a tiempo |
|---|---|---|---|
| DD-01 | Descuento por segmento (taller, particular, crédito) | E-Commerce (B-03) | 0 % (precio de lista) |
| DD-02 | Días de vigencia de la cotización | E-Commerce | Pendiente: sin valor por defecto, se necesita una cifra |
| DD-03 | Oferta de inauguración: porcentaje, referencias y fechas | E-Commerce | Sin oferta |
| DD-04 | Margen mínimo sobre `costo_promedio_cop` | E-Commerce | Pendiente: sin valor por defecto |
| DD-05 | Umbral de ROAS para la alerta de Make | Marketing (B-01) | Pendiente |
| DD-06 | Plazo del recordatorio fuera de la prueba del jurado | Negocio | Configurable; 2 min para el jurado (R4-02) |
| DD-07 | Política de contraseñas, intentos antes de bloquear y duración de la sesión | Dueño | Pendiente |
| DD-08 | Retención de datos de clientes reales | Dueño | No aplica mientras los datos sean ficticios |
| DD-09 | Límite de peticiones por IP | Dueño | Pendiente |
| DD-10 | Nivel ASVS 5.0.0 (propuesto L1), con nombre y fecha | Dueño | — |
| DD-11 | ¿`/api/kpi` sin autenticación (solo agregados, sin datos personales) o con token de solo lectura? | Dueño | Sin autenticación en local; con token si es pública |
| K-4 | Publicación (ADR-002) | Dueño | Local |

## Solicitud de aprobación (GOV-AUTH-012, K088)

Para aprobar, una persona con nombre registra:

```yaml
approval_id: APR-MVP-01
approver: "<nombre>"
date: "<AAAA-MM-DD>"
scope:
  - DESIGN-MVP-01   # requisitos (REQUIREMENTS.md) + los 4 documentos de diseño + threat-model + ADR-001…003
decisions: { ASVS: L1, ADR-002: "<A local | A + B OCI>" }
expires: 2026-12-12
notes: "Aprobación de diseño. La implementación (T-02…T-27) se ejecuta el día del bootcamp, según K-2."
```
