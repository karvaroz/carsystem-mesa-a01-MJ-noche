"""Un solo remitente de recordatorios aunque haya varios procesos (AWS fase 1, tarea 1)."""
import dataclasses
import logging
from concurrent.futures import ThreadPoolExecutor

import pytest
from starlette.requests import Request

from app.auth.seguridad import ip_cliente
from app.config import cargar_config
from app.db.conexion import conectar
from app.integraciones import seguimiento
from tests.conftest import solicitud

CLAVE = "hashtext(current_schema() || ':seguimiento')"


def crear_recordatorio_vencido(cfg, cliente) -> int:
    """Solicitud en 'precio_enviado' con sus recordatorios; el primero queda vencido desde ya."""
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    conn = conectar(cfg)
    try:
        conn.execute("UPDATE recordatorios SET programado_para = '2000-01-01T00:00:00Z' WHERE solicitud_id = ? AND numero = 1",
                     (s["id"],))
    finally:
        conn.close()
    return s["id"]


def test_ciclo_omitido_si_otro_proceso_tiene_el_bloqueo(cliente, cfg, enviados):
    crear_recordatorio_vencido(cfg, cliente)
    enviados.clear()
    otro = conectar(cfg)  # simula el otro servidor
    otro.execute(f"SELECT pg_advisory_lock({CLAVE})")
    try:
        r = seguimiento.ciclo(cfg)
    finally:
        otro.close()
    assert r == {"recordatorios": 0, "reintentos": 0, "omitido": True}
    assert enviados == []


def test_dos_ciclos_a_la_vez_envian_una_sola_vez(cliente, cfg, enviados):
    crear_recordatorio_vencido(cfg, cliente)
    enviados.clear()
    with ThreadPoolExecutor(2) as ex:
        resultados = list(ex.map(lambda _: seguimiento.ciclo(cfg), range(2)))
    assert sum(r["recordatorios"] for r in resultados) == 1
    assert [t for t, _ in enviados].count("recordatorio") == 1


# --- Tarea 2: límites compartidos por PostgreSQL ---------------------------------------------------------------

import psycopg
import pytest

from app.auth.seguridad import LimitadorPG


def test_limite_compartido_entre_dos_servidores(cliente, cfg):
    a, b = LimitadorPG(cfg), LimitadorPG(cfg)
    assert [a.permitir("login:1.2.3.4", 3, 60) for _ in range(2)] == [True, True]
    assert b.permitir("login:1.2.3.4", 3, 60) is True
    assert a.permitir("login:1.2.3.4", 3, 60) is False


def test_eventos_viejos_no_cuentan(cliente, cfg):
    lim = LimitadorPG(cfg)
    assert lim.permitir("k", 1, 60) is True
    assert lim.permitir("k", 1, 60) is False
    # carsystem_api no tiene UPDATE a propósito: el envejecimiento se simula con el dueño de las tablas.
    with psycopg.connect(cfg.database_url_admin, autocommit=True) as admin:
        admin.execute("UPDATE carsystem.eventos_limite SET creado_en = now() - interval '61 seconds'")
    assert lim.permitir("k", 1, 60) is True


def test_claves_independientes(cliente, cfg):
    lim = LimitadorPG(cfg)
    assert lim.permitir("a", 1, 60) and lim.permitir("b", 1, 60)


def test_peticiones_simultaneas_respetan_el_maximo(cliente, cfg):
    lim = LimitadorPG(cfg)
    with ThreadPoolExecutor(8) as ex:
        r = list(ex.map(lambda _: lim.permitir("carrera", 3, 60), range(8)))
    assert r.count(True) == 3


def test_la_api_no_puede_alterar_eventos_limite(cliente, cfg):
    conn = conectar(cfg)
    try:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("ALTER TABLE eventos_limite ADD COLUMN x int")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("UPDATE eventos_limite SET clave = 'x'")
    finally:
        conn.close()


# --- IP real del cliente detrás de CloudFront y el ALB (AWS fase 1, tarea 3) ---

def peticion(origen, cabecera):
    """Request de Starlette armado desde un scope ASGI crudo."""
    cabeceras = [(b"cloudfront-viewer-address", cabecera.encode())] if cabecera is not None else []
    cliente = (origen, 40000) if origen is not None else None
    return Request({"type": "http", "method": "GET", "path": "/", "client": cliente, "headers": cabeceras})


REDES = ("10.20.10.0/24", "10.20.11.0/24")


@pytest.mark.parametrize("origen, cabecera, esperado", [
    ("10.20.10.5", "203.0.113.7:51234", "203.0.113.7"),      # a través del ALB
    ("10.20.11.9", "2001:db8::1:443", "2001:db8::1"),        # visitante IPv6 (sin corchetes)
    ("198.51.100.9", "203.0.113.7:51234", "198.51.100.9"),   # cabecera falsificada fuera de las subredes del ALB
    ("10.20.10.5", None, "10.20.10.5"),                      # salto de confianza sin la cabecera
    ("10.20.10.5", "no-es-ip", "10.20.10.5"),                # valor mal formado: cae a la IP de la conexión
    ("10.20.10.5", "no-es-ip:443", "10.20.10.5"),
    (None, "203.0.113.7:1", "?"),                            # sin cliente
])
def test_ip_cliente(cfg, origen, cabecera, esperado):
    cfg2 = dataclasses.replace(cfg, redes_proxy=REDES)
    assert ip_cliente(peticion(origen, cabecera), cfg2) == esperado


def test_sin_redes_proxy_nunca_se_confia(cfg):
    assert ip_cliente(peticion("10.20.10.5", "203.0.113.7:1"), cfg) == "10.20.10.5"


def test_redes_proxy_se_lee_del_entorno(monkeypatch):
    monkeypatch.setenv("REDES_PROXY", "10.20.10.0/24, 10.20.11.0/24")
    assert cargar_config().redes_proxy == REDES


def test_redes_proxy_invalida_falla_al_arrancar(monkeypatch):
    monkeypatch.setenv("REDES_PROXY", "10.20.10.0/24,no-es-cidr")
    with pytest.raises(ValueError, match="REDES_PROXY"):
        cargar_config()


# --- Aviso si el ALB no entrega la dirección del visitante (TASK-PEDIDO-05, ítem C) ---

@pytest.fixture
def aviso_nuevo(monkeypatch):
    from app.auth import seguridad
    monkeypatch.setattr(seguridad, "_aviso_proxy_emitido", False)


def avisos_de(caplog):
    return [x for x in caplog.records if x.levelno == logging.WARNING and x.name == "carsystem.seguridad"]


def test_avisa_una_vez_si_el_proxy_no_entrega_la_direccion(cfg, caplog, aviso_nuevo):
    cfg2 = dataclasses.replace(cfg, redes_proxy=REDES)
    for cabecera in (None, "no-es-ip:443", None):
        assert ip_cliente(peticion("10.20.10.5", cabecera), cfg2) == "10.20.10.5"
    avisos = avisos_de(caplog)
    assert len(avisos) == 1
    texto = avisos[0].getMessage() + str(avisos[0].args)
    assert "10.20.10" not in texto and "no-es-ip" not in texto


@pytest.mark.parametrize("origen, cabecera", [
    ("10.20.10.5", "203.0.113.7:51234"),   # llega bien
    ("198.51.100.9", None),                # no viene del proxy: no es un fallo del proxy
    ("198.51.100.9", "203.0.113.7:1"),
    (None, None)])
def test_no_avisa_si_no_hace_falta(cfg, caplog, aviso_nuevo, origen, cabecera):
    ip_cliente(peticion(origen, cabecera), dataclasses.replace(cfg, redes_proxy=REDES))
    assert avisos_de(caplog) == []


def test_no_avisa_sin_redes_proxy(cfg, caplog, aviso_nuevo):
    ip_cliente(peticion("10.20.10.5", None), cfg)
    assert avisos_de(caplog) == []


def test_la_salud_del_balanceador_no_pasa_por_ip_cliente(cliente, monkeypatch):
    from app.auth import seguridad
    monkeypatch.setattr(seguridad, "ip_cliente", lambda *a: 1 / 0)
    assert cliente.get("/api/salud").status_code == 200
