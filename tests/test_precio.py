"""Cinco pruebas de precio con margen mínimo (NEG-14, NEG-15, T-23) y punto de reorden."""
from app.reglas.precio import calcular_unitario


def test_1_precio_de_lista_sin_descuento():
    assert calcular_unitario(128000, 82000, 0, 20) == (128000, False)


def test_2_descuento_de_taller_5_por_ciento():
    assert calcular_unitario(128000, 82000, 5, 20) == (121600, False)


def test_3_descuento_grande_queda_en_el_piso_de_margen():
    # Piso FR-101: 82.000 × 1,20 = 98.400. Un 50 % daría 64.000.
    assert calcular_unitario(128000, 82000, 50, 20) == (98400, True)


def test_4_ningun_sku_a_precio_de_lista_viola_el_margen(cliente):
    from app.db.conexion import conectar
    conn = conectar(cliente.app.state.cfg)
    for p in conn.execute("SELECT p.precio_cop, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku"):
        precio, limitado = calcular_unitario(p["precio_cop"], p["costo_promedio_cop"], 0, 20)
        assert not limitado and precio >= p["costo_promedio_cop"] * 1.2


def test_5_descuento_fuera_de_rango_se_acota():
    assert calcular_unitario(59000, 34000, 150, 20) == (40800, True)  # nunca negativo ni bajo el piso
    assert calcular_unitario(59000, 34000, -10, 20) == (59000, False)


def test_oferta_vigente_se_suma_al_segmento(cliente, cfg):
    from app.db.conexion import conectar
    from tests.conftest import entrar, solicitud
    # Precondición de estas pruebas: FI-601 con compatibilidad clara para Renault (así venía en compatibilidades.csv).
    # Los datos de v3 la marcan "confirmar con asesor" (requiere_asesor = true); eso se decide aparte (ADR-007).
    conectar(cfg).execute("UPDATE compatibilidades SET requiere_asesor = false WHERE sku = 'FI-601'")
    h = entrar(cliente, "gerente1")
    assert cliente.post("/api/reglas-precio", headers=h, json={"tipo": "oferta", "sku": "FI-601", "porcentaje": 10,
                                                               "vigente_desde": "2026-01-01", "vigente_hasta": "2030-12-31"}).status_code == 201
    r = cliente.post("/api/solicitudes", json=solicitud(tipo_cliente="Taller", items=[{"sku": "FI-601", "cantidad": 1}],
                                                        vehiculo={"marca": "Renault", "linea": "Logan", "anio": 2015})).json()
    assert r["precio_total"] == 50200  # 59.000 × (1 − 0,15) = 50.150 → 50.200 (centena)


def test_reorden_en_existencias(cliente):
    from tests.conftest import entrar
    entrar(cliente, "asesor1")
    filas = {r["sku"]: r for r in cliente.get("/api/existencias").json()}
    assert filas["FR-101"]["reorden"] is True   # 12 físicas, mínimo 15
    assert filas["FR-102"]["reorden"] is False  # 9 físicas, mínimo 6
    # Datos para la pantalla de existencias: precio de lista (público en el catálogo), no el costo
    assert filas["FR-101"]["precio_cop"] == 128000 and filas["FR-101"]["categoria"] == "Frenos"
    assert "costo_promedio_cop" not in filas["FR-101"]
