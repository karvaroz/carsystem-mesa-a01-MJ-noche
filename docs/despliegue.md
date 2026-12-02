# Despliegue (R2-16)

**Dónde quedó:** local, en el portátil de la mesa (ADR-002, opción A). URL pública: _pendiente de decisión (OCI opcional)_.

## Opción oficial: un comando
- Windows: doble clic en `iniciar.bat` (o `iniciar.bat` en una terminal).
- Linux/macOS: `./iniciar.sh`.

El script crea el entorno de Python, instala `requirements.txt`, crea `carsystem.db`, carga los 9 CSV, pide crear los usuarios de gerencia y asesor si no existen y levanta la aplicación en http://127.0.0.1:8000 (equipo: `/login/`). No necesita Node.js: la interfaz ya viene compilada en `frontend/out/`.

## Opción con contenedores (no exigida por la guía)
```
docker compose up --build
docker compose exec backend python -m scripts.crear_usuario --si-no-hay
```
Abre http://127.0.0.1:8080. La base queda en el volumen `datos`.

## Controles activos
| Control | Cómo |
|---|---|
| Claves fuera del código | `.env` (ignorado por git); `.env.example` sin valores |
| Base no expuesta | Solo la API abre `carsystem.db`; no se sirve como archivo |
| HTTPS | Requerido si se publica: poner `HTTPS=1` (cookie `Secure` + HSTS) detrás de un proxy con certificado |
| Respaldo | `python -m scripts.respaldo --probar` |
| Tras la calificación | Retirar la publicación y revocar las claves de Gemini y Make (SEC-14) |
