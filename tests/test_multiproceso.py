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
