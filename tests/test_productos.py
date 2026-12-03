"""Gestión de productos por gerencia: migración v9 y conteos de la carga inicial."""
import pytest

from app.db.cargar import ESPERADO, conteo_correcto
from app.db.conexion import conectar, preparar_base, version_esquema


def test_v9_da_solo_los_permisos_necesarios(cfg):
    conn = conectar(cfg)  # rol carsystem_api
    p = lambda t, q: conn.execute("SELECT has_table_privilege(?, ?)", (f"carsystem.{t}", q)).fetchone()[0]
    assert p("compatibilidades", "DELETE")
    assert conn.execute("SELECT has_column_privilege('carsystem.proveedores', 'nombre', 'INSERT')").fetchone()[0]
    assert not any(p(t, q) for t, q in (("productos", "DELETE"), ("existencias", "DELETE"),
                                        ("proveedores", "UPDATE"), ("proveedores", "DELETE")))


def test_v9_sobre_v8_no_cambia_datos_y_es_repetible(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    datos = lambda: [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in ("productos", "proveedores", "compatibilidades", "auditoria")]
    antes = datos()
    for _ in range(2):
        conn.execute("UPDATE meta SET valor = '8' WHERE clave = 'version_esquema'")
        preparar_base(conn)
        assert version_esquema(conn) == 9 and datos() == antes


def test_proveedores_y_compatibilidades_quedan_auditados(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("INSERT INTO proveedores (nombre) VALUES ('Prueba S.A.S.')")
    conn.execute("DELETE FROM compatibilidades WHERE compatibilidad_id = 1")
    filas = conn.execute("SELECT tabla, accion, registro_id FROM auditoria ORDER BY auditoria_id DESC LIMIT 2").fetchall()
    assert [(f["tabla"], f["accion"]) for f in filas] == [("compatibilidades", "DELETE"), ("proveedores", "INSERT")]
    assert filas[0]["registro_id"] == "FR-101"


@pytest.mark.parametrize("tabla, real, ok", [("productos", 13, True), ("productos", 11, False), ("existencias", 13, True),
                                             ("clientes", 40, True), ("hist_ventas", 45, False), ("hist_ventas", 44, True)])
def test_conteo_de_la_carga(tabla, real, ok):
    assert conteo_correcto(tabla, real, ESPERADO[tabla]) is ok
