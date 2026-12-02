# ADR-002 · Dónde se publica el MVP

**Estado:** REEMPLAZADO por [ADR-006](ADR-006-aws-terraform.md) (publicación en AWS, 2026-12-01); lo anterior fue: PROPUESTO, pendiente del dueño (K-4) · **Contexto:** DESIGN-MVP-01

## Contexto
El jurado debe poder usar el MVP hasta el 12/12/2026, por URL pública con HTTPS o con arranque local de un comando (R2-13). Ningún pago es obligatorio (R2-14). La base es un archivo SQLite que debe persistir (R2-05, R2-08). Comparación detallada en la sección "Referencias técnicas" de REQUIREMENTS.md (consultada el 2026-12-01).

## Opciones

| Opción | Persistencia de SQLite | HTTPS | Riesgo principal |
|---|---|---|---|
| **A. Local** (`iniciar.bat` / `iniciar.sh`) | Sí | No hace falta | El jurado debe levantarlo; depende de la copia limpia (R5-01) |
| **B. OCI Always Free** (VM Ampere + disco en bloque) | Sí | Configurar un proxy inverso con certificado | Recuperación por inactividad; más pasos de configuración |
| C. AWS Free plan (EC2 + EBS) | Sí | Configurar | Créditos y alertas de presupuesto |
| D. Render Free | **No** (disco efímero) | Sí | Se pierde la base al dormir o redesplegar → **descartada** con SQLite |

## Propuesta
**A como base obligatoria** (siempre funciona y cuenta para el 5 % de reproducibilidad) **y B opcional** si la mesa quiere URL pública y alguien maneja Linux. En cualquier caso, la base y las claves nunca van al navegador ni a un sitio estático (R2-15), y `docs/despliegue.md` documenta la decisión (R2-16).

## Consecuencias
- Con A, el README es crítico: versión de Python, un comando, usuarios de prueba por formulario.
- Con B: 2FA y alerta de presupuesto en la cuenta (SEC-10), HTTPS (SEC-09), revisar el correo por avisos de inactividad y retirar la VM tras la calificación (SEC-14).
