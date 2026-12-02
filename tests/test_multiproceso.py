"""Un solo remitente de recordatorios aunque haya varios procesos (AWS fase 1, tarea 1)."""
from concurrent.futures import ThreadPoolExecutor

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
