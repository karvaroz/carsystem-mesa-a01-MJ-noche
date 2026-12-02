# Backend: API FastAPI + SQLite. La interfaz la sirve el contenedor frontend (nginx).
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    CARSYSTEM_DB=/datos/carsystem.db CARSYSTEM_FRONTEND=/no-existe
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY data ./data
RUN useradd --system --uid 10001 carsystem && mkdir -p /datos && chown carsystem /datos
USER carsystem
VOLUME ["/datos"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/salud')"
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
