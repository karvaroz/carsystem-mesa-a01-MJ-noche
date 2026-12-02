@echo off
rem Arranque con un solo comando en Windows (R1-04).
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 ( echo No se pudo crear el entorno. Instale Python 3.11 o superior. & exit /b 1 )
)
.venv\Scripts\python -m pip install -q -r requirements.txt || exit /b 1
if not exist .env ( copy .env.example .env >nul & echo Se creo .env: complete GEMINI_API_KEY y MAKE_WEBHOOK_URL. )
.venv\Scripts\python -m app.db.cargar || exit /b 1
.venv\Scripts\python -m scripts.crear_usuario --si-no-hay || exit /b 1
echo Abra http://127.0.0.1:8000  (equipo: http://127.0.0.1:8000/login)
.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
