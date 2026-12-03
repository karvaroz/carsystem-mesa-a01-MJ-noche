"""Los registros van a CloudWatch: httpx anota cada dirección en INFO y la del webhook de Make es un secreto."""
import dataclasses
import logging
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import app.main  # noqa: F401  configura los registros al importar, como hace uvicorn
from app.config import cargar_config
from app.ia import gemini
from app.integraciones import make

RUTA_SECRETA = "ruta-secreta-ficticia"
RESPUESTA_GEMINI = (b'{"candidates": [{"content": {"parts": [{"text": '
                    b'"{\\"urgencia\\": \\"alta\\", \\"borrador\\": \\"Hola, ya lo revisamos.\\", \\"datos_faltantes\\": []}"}]}}]}')


@pytest.fixture
def servidor():
    """Servidor HTTP local: httpx hace la petición real y escribe (o no) su propio registro."""
    class Manejador(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(self.server.estado)
            self.send_header("Content-Length", str(len(RESPUESTA_GEMINI)))
            self.end_headers()
            self.wfile.write(RESPUESTA_GEMINI)

        def log_message(self, *_):
            pass

    s = HTTPServer(("127.0.0.1", 0), Manejador)
    s.estado = 200
    hilo = threading.Thread(target=s.serve_forever, daemon=True)
    hilo.start()
    yield s
    s.shutdown()
    hilo.join()
    s.server_close()


@pytest.mark.parametrize("estado, enviado", [(200, True), (500, False)])
def test_make_no_registra_la_direccion_del_webhook(servidor, caplog, estado, enviado):
    servidor.estado = estado
    cfg = dataclasses.replace(cargar_config(), make_webhook_url=f"http://127.0.0.1:{servidor.server_port}/{RUTA_SECRETA}")
    caplog.set_level(logging.INFO)  # el nivel de la raíz en producción
    assert make.enviar(cfg, "respuesta", {"correo": "cliente@example.com"}) is enviado
    assert RUTA_SECRETA not in caplog.text
    assert "cliente@example.com" not in caplog.text
    # El operador sigue viendo qué envío fue y cómo terminó.
    assert [(r.name, str(estado) in r.getMessage(), "'respuesta'" in r.getMessage()) for r in caplog.records] == [("carsystem.make", True, True)]


def test_make_sin_conexion_no_registra_la_direccion_del_webhook(caplog):
    # El puerto 1 local rechaza la conexión.
    cfg = dataclasses.replace(cargar_config(), make_webhook_url=f"http://127.0.0.1:1/{RUTA_SECRETA}")
    caplog.set_level(logging.INFO)
    assert make.enviar(cfg, "respuesta", {}) is False
    assert RUTA_SECRETA not in caplog.text and "Make no disponible" in caplog.text


def test_gemini_registra_el_resultado_sin_la_peticion(servidor, monkeypatch, caplog):
    monkeypatch.setattr(gemini, "URL", f"http://127.0.0.1:{servidor.server_port}/{{modelo}}")
    cfg = dataclasses.replace(cargar_config(), gemini_api_key="clave-ficticia")
    caplog.set_level(logging.INFO)
    assert gemini.sugerir(cfg, "texto del cliente")["urgencia"] == "alta"
    assert [(r.name, r.levelname) for r in caplog.records] == [("carsystem.gemini", "INFO")]
    assert "texto del cliente" not in caplog.text and "clave-ficticia" not in caplog.text
