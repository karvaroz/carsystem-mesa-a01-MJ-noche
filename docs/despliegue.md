# Despliegue (R2-16)

**Dónde quedó:** local, en el portátil de la mesa (ADR-002, opción A). URL pública: _pendiente de decisión (OCI opcional)_.

## Opción oficial: un comando
- Windows: doble clic en `iniciar.bat` (o `iniciar.bat` en una terminal).
- Linux/macOS: `./iniciar.sh`.

El script crea el entorno de Python, instala `requirements.txt`, prepara la base con el modelo carsystem v3 y sus migraciones (`db/v3`, `db/migraciones`; ADR-007) en la `DATABASE_URL` de `.env` o, si no hay, en un PostgreSQL local en Docker, pide crear los usuarios de gerencia y asesor si no existen y levanta la aplicación en http://127.0.0.1:8000 (equipo: `/login/`). No necesita Node.js: la interfaz ya viene compilada en `frontend/out/`.

## Opción con contenedores (no exigida por la guía)
```
docker compose up --build
docker compose exec backend python -m scripts.crear_usuario --si-no-hay
```
Abre http://127.0.0.1:8080. Con `DATABASE_URL` en `.env` el backend usa Supabase; si no, el PostgreSQL local, con sus datos en el volumen `pgdatos`.

## Controles activos
| Control | Cómo |
|---|---|
| Claves fuera del código | `.env` (ignorado por git); `.env.example` sin valores |
| Base no expuesta | Solo la API se conecta (`DATABASE_URL`, secreto del servidor, TLS), con el rol `carsystem_api` y sus permisos mínimos; las migraciones usan `DATABASE_URL_ADMIN`. Tablas en el esquema `carsystem` con RLS (ADR-005, ADR-007) |
| HTTPS | Requerido si se publica: poner `HTTPS=1` (cookie `Secure` + HSTS) detrás de un proxy con certificado |
| Respaldo | `python -m scripts.respaldo --probar` (JSON por tabla; restaura en un esquema temporal y compara conteos) |
| Tras la calificación | Retirar la publicación, revocar las claves de Gemini y Make y cambiar la contraseña de la base en Supabase (SEC-14) |

## Base en Supabase (modelo v3, ADR-007)
1. **Respaldo antes de tocar nada:** `python -m scripts.respaldo` con `DATABASE_URL_ADMIN` apuntando al dueño (usuario `postgres.<ref>` en el pooler de sesión).
2. **Migración v4**, que solo agrega: `DATABASE_URL_ADMIN=… python -m app.db.cargar`.
3. **Contraseña del rol de la API.** En el editor SQL de Supabase: `ALTER ROLE carsystem_api WITH LOGIN PASSWORD '…';`.
4. **Conexión de la API:** en `.env`, `DATABASE_URL=postgresql://carsystem_api.<ref>:<contraseña>@aws-0-us-west-2.pooler.supabase.com:5432/postgres?sslmode=require`.
