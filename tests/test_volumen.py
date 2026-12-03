"""Migración v8: tramos de descuento por volumen y margen mínimo del 27 % del precio (TASK-MKT-01)."""
import json

import psycopg
import pytest

from app.db.conexion import RAIZ_DB, conectar
from app.reglas import precio
from scripts import respaldo

V8 = RAIZ_DB / "migraciones" / "v8.sql"
TRAMOS = [(500_000, 1.0), (1_000_000, 2.0), (2_000_000, 3.0)]
CONSULTA = "SELECT subtotal_minimo_cop, porcentaje FROM reglas_precio WHERE tipo = 'volumen' AND activo ORDER BY 1"


def _tramos(conn):
    return [tuple(r.values()) for r in conn.execute(CONSULTA).fetchall()]


def test_v8_crea_los_tramos_y_el_margen(cfg):
    conn = conectar(cfg)
    assert _tramos(conn) == TRAMOS
    assert precio.margen_minimo(conn, cfg) == 36.99


@pytest.mark.parametrize("columnas, valores", [
    ("tipo, porcentaje", "'volumen', 1"),
    ("tipo, porcentaje, subtotal_minimo_cop", "'volumen', 1, 0"),
    ("tipo, porcentaje, subtotal_minimo_cop, segmento", "'volumen', 1, 300000, 'Taller'"),
    ("tipo, porcentaje, subtotal_minimo_cop, sku", "'volumen', 1, 300000, 'FR-101'"),
    ("tipo, porcentaje, subtotal_minimo_cop", "'oferta', 1, 300000"),
])
def test_v8_rechaza_reglas_mal_formadas(cfg, columnas, valores):
    with pytest.raises(psycopg.errors.CheckViolation):
        conectar(cfg).execute(f"INSERT INTO reglas_precio ({columnas}) VALUES ({valores})")


def test_v8_repetida_no_pisa_un_tramo_editado(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("UPDATE reglas_precio SET porcentaje = 4 WHERE subtotal_minimo_cop = 2000000")
    n = conn.execute("SELECT COUNT(*) FROM reglas_precio").fetchone()[0]
    conn.executescript(V8.read_text(encoding="utf-8"))
    assert _tramos(conn)[2] == (2_000_000, 4.0)
    assert conn.execute("SELECT COUNT(*) FROM reglas_precio").fetchone()[0] == n


def test_respaldo_se_restaura_con_sus_tramos(cfg, tmp_path, base_vacia):
    conectar(cfg).execute("UPDATE reglas_precio SET porcentaje = 4 WHERE subtotal_minimo_cop = 2000000")
    respaldo.restaurar(respaldo.respaldar(cfg, tmp_path), cfg, base_vacia)
    assert _tramos(conectar(cfg, base_vacia)) == [TRAMOS[0], TRAMOS[1], (2_000_000, 4.0)]


def test_respaldo_de_v7_recibe_los_tramos(cfg, tmp_path, base_vacia):
    copia = respaldo.respaldar(cfg, tmp_path)
    datos = json.loads(copia.read_text(encoding="utf-8"))
    t = datos["tablas"]
    t["reglas_precio"] = [g for g in t["reglas_precio"] if g["tipo"] != "volumen"]
    for g in t["reglas_precio"]:
        g.pop("subtotal_minimo_cop")
        if g["tipo"] == "margen_minimo":
            g["porcentaje"] = 20
    next(m for m in t["meta"] if m["clave"] == "version_esquema")["valor"] = "7"
    copia.write_text(json.dumps(datos), encoding="utf-8")
    respaldo.restaurar(copia, cfg, base_vacia)
    destino = conectar(cfg, base_vacia)
    assert _tramos(destino) == TRAMOS and precio.margen_minimo(destino, cfg) == 36.99
    assert destino.execute("SELECT COUNT(*) FROM reglas_precio WHERE tipo = 'margen_minimo'").fetchone()[0] == 2


def test_migrar_no_mueve_las_secuencias_de_una_base_en_uso(cfg):
    """Una transacción abierta de la aplicación ya tomó ids de auditoría que MAX() no ve: migrar no puede retroceder la secuencia."""
    from app.db.conexion import preparar_base

    admin = conectar(cfg, cfg.database_url_admin)
    admin.execute("DELETE FROM reglas_precio WHERE tipo = 'volumen' OR porcentaje = 36.99")
    admin.execute("UPDATE meta SET valor = '7' WHERE clave = 'version_esquema'")
    en_uso = conectar(cfg, cfg.database_url_admin)  # no toca reglas_precio ni meta: no se bloquea con la migración
    en_uso.execute("BEGIN")
    insertar = "INSERT INTO auditoria (accion, tabla) VALUES ('INSERT', 'x') RETURNING auditoria_id"
    ids = [en_uso.execute(insertar).fetchone()[0] for _ in range(3)]
    ultimo = lambda: admin.execute("SELECT last_value FROM auditoria_auditoria_id_seq").fetchone()[0]
    antes = ultimo()
    preparar_base(admin)
    assert ultimo() >= antes
    en_uso.execute("COMMIT")
    assert _tramos(admin) == TRAMOS
    assert admin.execute(insertar).fetchone()[0] > max(ids)
