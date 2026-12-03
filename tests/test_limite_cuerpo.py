"""Ninguna petición se acumula completa en memoria: más de MAX_CUERPO bytes recibidos da 413 (TH-21, SR-27)."""
import asyncio
import dataclasses
import http.client
import json
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient

from app.auth.seguridad import firmar
from app.main import crear_app
from tests.conftest import solicitud

MAX_CUERPO = 65_536  # el valor del contrato (docs/design/api-contract.md)
TROZO = 16_384
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def servidor(cfg, enviados):
    """La API en un uvicorn real: TestClient entrega el cuerpo de una vez y no prueba la conexión ni el envío por partes."""
    recibidos = []
    app = crear_app(cfg, seguimiento_activo=False)

    async def contada(scope, receive, send):
        async def recibir():
            m = await receive()
            recibidos.append(len(m.get("body", b"")))
            return m
        await app(scope, recibir, send)

    s = uvicorn.Server(uvicorn.Config(contada, host="127.0.0.1", port=0, log_level="warning", log_config=None))
    hilo = threading.Thread(target=s.run, daemon=True)
    hilo.start()
    limite = time.monotonic() + 20
    while not s.started:
        assert hilo.is_alive() and time.monotonic() < limite, "uvicorn no arrancó"
        time.sleep(0.02)
    s.recibidos = recibidos
    s.puerto = s.servers[0].sockets[0].getsockname()[1]
    yield s
    s.should_exit = True
    hilo.join(10)


@pytest.fixture
def conexion(servidor):
    c = http.client.HTTPConnection("127.0.0.1", servidor.puerto, timeout=20)
    yield c
    c.close()


def _partes(cuerpo: bytes):
    return (cuerpo[i:i + TROZO] for i in range(0, len(cuerpo), TROZO))


def _enviar(c, cuerpo: bytes, por_partes: bool, ruta="/api/solicitudes", encabezados=JSON):
    """por_partes: Transfer-Encoding: chunked, sin Content-Length."""
    if por_partes:
        c.request("POST", ruta, _partes(cuerpo), encabezados, encode_chunked=True)
    else:
        c.request("POST", ruta, cuerpo, encabezados)
    r = c.getresponse()
    return r, json.loads(r.read())


def _de_tamano(n: int) -> bytes:
    """Una solicitud válida rellenada con espacios (JSON los ignora) hasta n bytes."""
    return json.dumps(solicitud()).encode().ljust(n)


def _es_413(r, datos):
    assert r.status == 413
    assert datos == {"error": {"codigo": "CUERPO_DEMASIADO_GRANDE", "mensaje": "La solicitud es demasiado grande."}}
    assert r.getheader("X-Content-Type-Options") == "nosniff" and r.getheader("Content-Security-Policy")


@pytest.mark.parametrize("por_partes", [False, True])
def test_cuerpo_normal_y_justo_en_el_limite(conexion, por_partes):
    for cuerpo in (json.dumps(solicitud()).encode(), _de_tamano(MAX_CUERPO)):
        r, datos = _enviar(conexion, cuerpo, por_partes)
        assert r.status == 201, datos


@pytest.mark.parametrize("por_partes", [False, True])
def test_un_byte_de_mas_da_413(conexion, por_partes):
    _es_413(*_enviar(conexion, _de_tamano(MAX_CUERPO + 1), por_partes))


@pytest.mark.parametrize("por_partes", [False, True])
def test_40_mb_no_se_acumulan_y_la_conexion_sigue(servidor, conexion, por_partes):
    r, datos = _enviar(conexion, _de_tamano(40 * 1024 * 1024), por_partes)
    _es_413(r, datos)
    # Lo que la aplicación alcanzó a leer: el límite más, como mucho, una lectura del servidor.
    assert sum(servidor.recibidos) < MAX_CUERPO + 512 * 1024
    enchufe = conexion.sock
    assert enchufe is not None
    r, datos = _enviar(conexion, json.dumps(solicitud()).encode(), por_partes)
    assert r.status == 201, datos
    assert conexion.sock is enchufe  # la misma conexión, sin reconectar


def test_otras_peticiones_responden_durante_un_envio_grande(servidor, conexion):
    """Un envío por partes que pasó el límite y sigue abierto no detiene a los demás."""
    conexion.putrequest("POST", "/api/solicitudes")
    conexion.putheader("Content-Type", "application/json")
    conexion.putheader("Transfer-Encoding", "chunked")
    conexion.endheaders()
    parte = b" " * TROZO
    for _ in range(MAX_CUERPO // TROZO + 1):
        conexion.send(b"%x\r\n%s\r\n" % (len(parte), parte))
    otra = http.client.HTTPConnection("127.0.0.1", servidor.puerto, timeout=20)
    r, datos = _enviar(otra, json.dumps(solicitud()).encode(), False)
    assert r.status == 201, datos
    otra.close()
    r = conexion.getresponse()  # el 413 llega sin esperar el final del cuerpo
    _es_413(r, json.loads(r.read()))


@pytest.mark.parametrize("declarado", ["10", "0"])
def test_content_length_falso_no_evita_el_limite(cfg, enviados, declarado):
    """Un servidor o proxy que no hiciera cumplir Content-Length: la aplicación cuenta lo que llega."""
    app = crear_app(cfg, seguimiento_activo=False)
    enviado = []

    trozos = _partes(_de_tamano(MAX_CUERPO + 1))
    faltan = MAX_CUERPO + 1

    async def recibir():
        nonlocal faltan
        trozo = next(trozos, b"")
        faltan -= len(trozo)
        return {"type": "http.request", "body": trozo, "more_body": faltan > 0}

    async def enviar(m):
        enviado.append(m)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": "/api/solicitudes", "raw_path": b"/api/solicitudes", "query_string": b"", "root_path": "",
             "headers": [(b"content-type", b"application/json"), (b"content-length", declarado.encode())],
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80)}
    asyncio.run(asyncio.wait_for(app(scope, recibir, enviar), 20))
    assert enviado[0]["status"] == 413


def test_el_agente_conserva_su_tope_de_20000(cfg, enviados):
    with TestClient(crear_app(dataclasses.replace(cfg, agente_key="clave-de-prueba"), seguimiento_activo=False)) as c:
        h = {"X-Agente-Key": "clave-de-prueba", **JSON}
        r = c.post("/api/agente/salida", content=b" " * 20_001, headers=h)
        assert r.status_code == 413 and r.json()["error"] == {"codigo": "CUERPO_DEMASIADO_GRANDE", "mensaje": "Cuerpo demasiado grande."}
        r = c.post("/api/agente/salida", content=b" " * (MAX_CUERPO + 1), headers=h)
        assert r.status_code == 413 and r.json()["error"]["mensaje"] == "La solicitud es demasiado grande."
        # El texto válido más largo de la API cabe: 2 × 4.000 caracteres de 4 bytes. 409: la cotización no existe.
        texto = json.dumps({"resumen_conversacion": "🚗" * 4000, "objeciones": "🚗" * 4000}, ensure_ascii=False).encode()
        assert len(texto) > 32_000
        assert c.post("/api/agente/compra/COT-AAAAA/confirmar", content=texto, headers=h).status_code == 409


def test_un_pedido_web_cabe_y_uno_enorme_no_se_guarda(cfg, enviados):
    """El pedido más largo que admite la página pasa; con más de MAX_CUERPO bytes da 413 y no aparta nada."""
    with TestClient(crear_app(cfg, seguimiento_activo=False)) as c:
        cot = c.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 1}])).json()
        h = {"X-Cotizacion-Token": firmar(cfg, f"pedido:{cot['id']}"), **JSON}
        cuerpo = json.dumps({"entrega": "domicilio", "telefono": "3001112233", "municipio": "Medellín", "direccion": "Ñ" * 160,
                             "notas": "🚗" * 300, "total_esperado": c.get("/api/pedido", headers=h).json()["total"], "acepta_datos": True}).encode()
        r = c.post("/api/pedido", content=cuerpo.ljust(MAX_CUERPO + 1), headers=h)
        assert r.status_code == 413 and r.json()["error"]["codigo"] == "CUERPO_DEMASIADO_GRANDE"
        assert r.headers["Cache-Control"] == "no-store"
        assert "pedido" not in c.get("/api/pedido", headers=h).json()
        assert c.post("/api/pedido", content=cuerpo, headers=h).status_code == 201
