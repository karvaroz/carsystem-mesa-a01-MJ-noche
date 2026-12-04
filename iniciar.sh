#!/usr/bin/env bash
# Arranque con un solo comando (R1-04): crea el entorno, instala, crea la base, carga los CSV y levanta la API.
set -euo pipefail
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
if [ ! -d .venv ]; then
  if ! "$PY" -m venv .venv 2>/dev/null; then
    # El intento fallido deja .venv a medias: uv lo reemplaza y, si tampoco puede, se borra para poder reintentar.
    command -v uv >/dev/null && uv venv --clear .venv || { rm -rf .venv; echo "No se pudo crear el entorno: instale python3-venv o uv."; exit 1; }
  fi
fi
if [ -x .venv/bin/pip ]; then .venv/bin/pip install -q -r requirements.txt; else uv pip install -q --python .venv/bin/python -r requirements.txt; fi
[ -f .env ] || { cp .env.example .env; echo "Se creó .env desde .env.example: complete GEMINI_API_KEY y MAKE_WEBHOOK_URL."; }
# Base PostgreSQL (ADR-005): la de DATABASE_URL (Supabase) o, si no hay, un PostgreSQL local con Docker.
if [ -z "${DATABASE_URL:-}" ] && ! grep -qE '^[[:space:]]*DATABASE_URL[[:space:]]*=[[:space:]]*[a-zA-Z]' .env; then
  command -v docker >/dev/null || { echo "Falta DATABASE_URL en .env (Supabase: Connect → Session pooler) y no hay Docker para una base local."; exit 1; }
  docker compose up -d --wait postgres
  export DATABASE_URL=postgresql://carsystem:carsystem@127.0.0.1:54320/carsystem
  echo "Usando PostgreSQL local en Docker (sin DATABASE_URL en .env)."
fi
if [ ! -f frontend/out/index.html ]; then
  if command -v npm >/dev/null; then (cd frontend && npm ci && npm run build)
  else echo "Aviso: falta frontend/out y no hay npm; solo funcionará la API."; fi
fi
.venv/bin/python -m app.db.cargar
.venv/bin/python -m scripts.crear_usuario --si-no-hay
echo "Abra http://127.0.0.1:8000  (equipo: http://127.0.0.1:8000/login)"
exec .venv/bin/python -m uvicorn app.main:app --host "${HOST:-127.0.0.1}" --port "${PORT:-8000}"
