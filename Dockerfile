# Backend: API FastAPI + PostgreSQL (DATABASE_URL, ADR-005). La interfaz la sirve el contenedor frontend (nginx).
# --timeout-keep-alive 80: mayor que el idle_timeout del ALB (75 s); si el servidor
# cerrara antes una conexión que el ALB reutiliza, el ALB respondería 502.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CARSYSTEM_FRONTEND=/no-existe
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY data ./data
COPY certs ./certs
RUN useradd --system --uid 10001 carsystem
USER carsystem
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/salud')"
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-keep-alive", "80", "--no-server-header"]
