# Carsystem 360 · MVP (Bootcamp 2, nivel alto)

Catálogo de repuestos con cotización automática, bandeja del asesor con borrador de IA, cierre que descuenta existencias, tablero de indicadores y ocho controles de seguridad. Objetivo: **reducir el tiempo de respuesta en la venta** (mediana actual 4 h).

## Arranque (un solo comando)
| Sistema | Comando |
|---|---|
| Windows | `iniciar.bat` |
| Linux / macOS | `./iniciar.sh` |

Requisitos: Python 3.11 o superior. **No hace falta Node.js**: la interfaz ya está compilada en `frontend/out/`.
Base de datos PostgreSQL ([ADR-005](docs/architecture/decisions/ADR-005-postgres-supabase.md)): ponga en `.env` la `DATABASE_URL` de Supabase (Connect → Session pooler). Sin ella, el script levanta un PostgreSQL local con Docker.
La primera vez el script crea `.env` desde `.env.example` y pide las contraseñas de los usuarios `gerencia` y `asesor`.
Luego abra **http://127.0.0.1:8000** (equipo: `/login/`, documentación de la API: `/api/docs`).

Alternativa con Docker y despliegue en AWS (guía y retiro): ver [docs/despliegue.md](docs/despliegue.md).

## Cómo probarlo (jurado)
1. **Rama con existencias (H2):** en el catálogo elija Mazda · 3 · 2016 → "Solicitar precio" en FR-101 → complete el formulario → el precio aparece en segundos y Make envía el correo.
2. **Rama sin existencias (H3):** pida 13 unidades de FR-101 (hay 12) o la batería EL-401 → entre como `asesor` → **Bandeja** → revise el borrador → "Confirmar y enviar precio" → "Cerrar solicitud".
3. **Seguridad:** como `asesor`, intente `PUT /api/productos/FR-101/precio` → **403**; busque la marca `' OR 1=1 --` → no devuelve todo el catálogo.
4. **Tablero (H4):** Power BI → Obtener datos → Web → `http://127.0.0.1:8000/api/kpi/solicitudes` → Actualizar tras una cotización nueva.
5. **Guías:** cada pantalla tiene un botón **Guía** (el catálogo, "¿Cómo funciona?"); se abre sola la primera vez.
6. **Cuentas del equipo:** no hay registro abierto. Gerencia crea usuarios en *Gerencia › Usuarios*, con invitación por correo o contraseña; cada usuario puede recuperar su contraseña desde "¿Olvidó su contraseña?".

## Configuración (`.env`)
| Variable | Para qué |
|---|---|
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Borrador y urgencia en la bandeja (sin clave, la bandeja funciona sin IA) |
| `MAKE_WEBHOOK_URL` | Un escenario de Make con router por el campo `tipo` envía todos los correos (cotizaciones, avisos al personal, invitaciones, restablecer contraseña). Ver [docs/make-correos.md](docs/make-correos.md) |
| `APP_URL` | URL pública para los enlaces de los correos (por defecto `http://127.0.0.1:8000`) |
| `VIGENCIA_DIAS` (7), `MARGEN_MINIMO_PCT` (20), `ROAS_UMBRAL`, `SEGUIMIENTO_MINUTOS` (2) | Reglas de negocio |
| `KPI_TOKEN` | Si se define, `/api/kpi` exige `?token=` |

## Estructura
| Ruta | Contenido |
|---|---|
| `app/` | API FastAPI: `api/` (endpoints), `reglas/` (precio, RFM, campañas), `integraciones/` (Make, seguimiento), `ia/` (Gemini), `auth/`, `db/` |
| `frontend/` | Next.js + TypeScript + shadcn/ui; `out/` es la exportación que sirve la API |
| `data/` | Los 9 CSV oficiales del expediente + compatibilidades normalizadas, conocimiento, campañas propias y metas |
| `tests/` | `pytest`: flujo, seguridad, precio e indicadores |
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
