# ADR-001 · Stack: FastAPI + SQLite + páginas servidas por la API

**Estado:** Aceptado por el dueño el 2026-12-01 (respuesta K-3); **la base SQLite queda reemplazada por PostgreSQL en [ADR-005](ADR-005-postgres-supabase.md)** · **Contexto:** DESIGN-MVP-01

## Contexto
La guía pide FastAPI (o Express), SQLite, una interfaz servida por la API, un solo proceso y arranque con un comando en un portátil Windows que ya tendrá Python y Power BI Desktop (2.md, 5.md).

## Decisión
- **FastAPI** con Uvicorn; modelos **Pydantic**, que son la fuente única del contrato (OpenAPI generado).
- **SQLite** con el módulo `sqlite3` de la librería estándar, sin ORM, con consultas parametrizadas.
- Interfaz con plantillas **Jinja2** (escape automático) y JavaScript mínimo, sin framework de frontend.
- Hash de contraseñas con una sola librería mantenida (bcrypt o argon2-cffi; se elige al instalar y se registra su justificación).
- Cliente HTTP para Gemini y Make: `httpx`, que FastAPI ya usa en sus pruebas.
- Pruebas con `pytest` y el `TestClient` de FastAPI.
- Dependencias fijadas en `requirements.txt` (GOV-PRIN-005).

## Alternativas descartadas
- **Express:** requiere instalar Node.js además de Python.
- **ORM (SQLAlchemy):** más superficie para 6 horas; `sqlite3` basta para unas 15 tablas.
- **Frontend SPA (React):** más herramientas y paso de compilación; la guía no lo pide.

## Consecuencias
- Un solo proceso, sin paso de compilación: `iniciar.bat` crea el venv, instala, crea la base y lanza Uvicorn.
- SQLite admite un solo escritor a la vez: suficiente para el MVP (WAL activado).
