"""Tramos de descuento por volumen y margen mínimo del 27 % del precio: migración v8, motor y administración (TASK-MKT-01 y 02)."""
import json
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app.db.conexion import RAIZ_DB, conectar
from app.reglas import precio
from scripts import respaldo
from tests.conftest import entrar, solicitud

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


PEDIDOS = [  # pedido, total Particular, total Taller (diseño, sección 9)
    ({"SU-301": 1, "MO-202": 1}, 698_900, 663_600),
    ({"RE-501": 2, "MO-202": 1, "FR-101": 1}, 1_468_000, 1_393_000),
    ({"SU-301": 4, "MO-202": 3, "FR-101": 1}, 2_456_000, 2_329_400),
    ({"EL-401": 2, "EL-402": 1, "MO-202": 2}, 2_254_700, 2_212_700),
    ({"FR-101": 3, "SU-302": 1}, 482_000, 457_900),  # bajo el primer tramo
]


def _items(p):
    return [{"sku": s, "cantidad": n} for s, n in p.items()]


@pytest.mark.parametrize("pedido, particular, taller", PEDIDOS)
def test_casos_de_marketing(cfg, pedido, particular, taller):
    conn = conectar(cfg)
    assert precio.cotizar(conn, cfg, "Particular", _items(pedido))[1] == particular
    assert precio.cotizar(conn, cfg, "Taller", _items(pedido))[1] == taller


@pytest.mark.parametrize("subtotal, pct", [(499_999, 0), (500_000, 1), (999_999, 1), (1_000_000, 2), (1_999_999, 2), (2_000_000, 3)])
def test_limites_de_los_tramos(cfg, subtotal, pct):
    assert precio.tramo_volumen(conectar(cfg), subtotal) == pct


def test_sin_tramos_activos_no_hay_volumen(cfg):
    conn = conectar(cfg)
    conn.execute("UPDATE reglas_precio SET activo = false WHERE tipo = 'volumen'")
    assert precio.cotizar(conn, cfg, "Particular", _items({"FR-101": 4}))[1] == 512_000


def test_comprar_mas_nunca_da_menos_descuento(cfg):
    conn = conectar(cfg)
    conn.execute("UPDATE reglas_precio SET porcentaje = 0.5 WHERE subtotal_minimo_cop = 2000000")
    assert precio.tramo_volumen(conn, 2_500_000) == 2


def test_oferta_y_volumen_no_se_suman(cfg):
    conn = conectar(cfg)
    conn.execute("INSERT INTO reglas_precio (tipo, sku, porcentaje, vigente_hasta) VALUES ('oferta', 'FR-101', 5, now() + interval '1 day')")
    linea = precio.cotizar(conn, cfg, "Taller", _items({"FR-101": 4}))[0][0]
    assert (linea.descuento_pct, linea.volumen_pct) == (10, 1)
    conn.execute("UPDATE reglas_precio SET vigente_desde = now() - interval '2 days', vigente_hasta = now() - interval '1 day' WHERE tipo = 'oferta'")
    assert precio.cotizar(conn, cfg, "Taller", _items({"FR-101": 4}))[0][0].descuento_pct == 6


def test_referencia_sin_capacidad_no_cuenta_ni_recibe_volumen(cfg):
    # Costo 503.000 → piso 689.100 sobre una lista de 690.000: capacidad de 0,13 %.
    conectar(cfg, cfg.database_url_admin).execute("UPDATE existencias SET costo_promedio_cop = 503000 WHERE sku = 'EL-402'")
    lineas, total, _ = precio.cotizar(conectar(cfg), cfg, "Particular", _items({"EL-402": 1, "RE-501": 1}))
    assert total == 1_165_000 and [l.volumen_pct for l in lineas] == [0, 0]


def test_referencia_sin_capacidad_no_frena_el_tramo_de_las_demas(cfg):
    conectar(cfg, cfg.database_url_admin).execute("UPDATE existencias SET costo_promedio_cop = 503000 WHERE sku = 'EL-402'")
    conn, pedido = conectar(cfg), _items({"EL-402": 1, "RE-501": 2})
    assert [l.volumen_pct for l in precio.cotizar(conn, cfg, "Particular", pedido)[0]] == [0, 1]
    alternador = precio.cotizar(conn, cfg, "Taller", pedido)[0][0]
    assert (alternador.precio_unitario, alternador.descuento_pct) == (689_100, 5)  # conserva su segmento, hasta el piso


@pytest.mark.parametrize("segmento", ["Taller", "Particular"])
def test_ninguna_linea_baja_del_27_por_ciento(cfg, segmento):
    conn = conectar(cfg)
    conn.execute("INSERT INTO reglas_precio (tipo, porcentaje, vigente_hasta) VALUES ('oferta', 50, now() + interval '1 day')")
    costos = dict(tuple(r.values()) for r in conn.execute("SELECT sku, costo_promedio_cop FROM existencias").fetchall())
    lineas, _, _ = precio.cotizar(conn, cfg, segmento, _items(dict.fromkeys(costos, 5)))
    assert len(lineas) == 12 and all(1 - costos[l.sku] / l.precio_unitario >= 0.27 for l in lineas)


def test_la_web_aplica_el_tramo(cliente):
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 4}])).json()
    assert r["precio_total"] == 506_800


def test_piso_y_capacidad():
    assert precio.piso(503_000, 36.99) == 689_100  # 503.000 × 1,3699 = 689.049,7 → hacia arriba a la centena
    assert round(precio.capacidad_pct(690_000, 503_000, 36.99), 2) == 0.13
    assert precio.capacidad_pct(100_000, 80_000, 36.99) == 0.0  # piso 109.600 sobre la lista: nunca negativa


def test_descuento_para_toma_el_mayor_entre_oferta_y_volumen(cfg):
    conn = conectar(cfg)
    assert precio.descuento_para(conn, "Taller", "FR-101") == 5  # sin volumen, como antes
    assert precio.descuento_para(conn, "Taller", "FR-101", volumen=2) == 7


# --- Administración de los tramos (TASK-MKT-02) ----------------------------------------------------------------

NUEVO = {"tipo": "volumen", "porcentaje": 4, "subtotal_minimo_cop": 5_000_000}


def _estado(cfg):
    """Reglas y auditoría completas: un rechazo no puede dejar nada escrito a medias."""
    conn = conectar(cfg)
    return [conn.execute(q).fetchall() for q in ("SELECT * FROM reglas_precio ORDER BY regla_id", "SELECT COUNT(*) FROM auditoria")]


def test_gerencia_crea_y_edita_un_tramo_con_auditoria(cliente, cfg):
    h = entrar(cliente, "gerente1")
    rid = cliente.post("/api/reglas-precio", headers=h, json=NUEVO).json()["id"]
    assert cliente.put(f"/api/reglas-precio/{rid}", headers=h, json=NUEVO | {"porcentaje": 5}).status_code == 200
    g = next(x for x in cliente.get("/api/reglas-precio", headers=h).json() if x["id"] == rid)
    assert (g["subtotal_minimo_cop"], g["porcentaje"], g["tipo"]) == (5_000_000, 5, "volumen")
    eventos = conectar(cfg).execute("SELECT accion, usuario_id, creado_en FROM auditoria WHERE tabla = 'reglas_precio' AND registro_id = ?"
                                    " ORDER BY auditoria_id", (str(rid),)).fetchall()
    assert {"crear_regla", "editar_regla"} <= {e["accion"] for e in eventos}
    assert all(e["usuario_id"] and e["creado_en"] for e in eventos)  # quién y cuándo
    assert precio.tramo_volumen(conectar(cfg), 5_000_000) == 5  # las cotizaciones nuevas lo usan


@pytest.mark.parametrize("cambio, codigo", [
    ({"subtotal_minimo_cop": None}, 422), ({"subtotal_minimo_cop": 0}, 422), ({"subtotal_minimo_cop": 3_000_000_000}, 422),
    ({"segmento": "Taller"}, 422), ({"sku": "FR-101"}, 422), ({"tipo": "oferta", "vigente_hasta": "2099-01-01"}, 422),
    ({"subtotal_minimo_cop": 500_000}, 409),
])
def test_tramo_invalido_o_repetido(cliente, cfg, cambio, codigo):
    h = entrar(cliente, "gerente1")
    rid = cliente.post("/api/reglas-precio", headers=h, json=NUEVO).json()["id"]
    antes = _estado(cfg)
    for r in (cliente.post("/api/reglas-precio", headers=h, json=NUEVO | cambio),
              cliente.put(f"/api/reglas-precio/{rid}", headers=h, json=NUEVO | cambio)):
        assert r.status_code == codigo
        if codigo == 409:
            assert r.json()["error"]["mensaje"] == "Ya hay un tramo activo desde ese valor. Edítelo o desactívelo primero."
    assert _estado(cfg) == antes


def test_reactivar_un_tramo_repetido_da_409(cliente):
    h = entrar(cliente, "gerente1")
    rid = cliente.post("/api/reglas-precio", headers=h, json=NUEVO | {"subtotal_minimo_cop": 500_000, "activo": False}).json()["id"]
    assert cliente.put(f"/api/reglas-precio/{rid}", headers=h, json=NUEVO | {"subtotal_minimo_cop": 500_000}).status_code == 409


def test_dos_envios_simultaneos_crean_un_solo_tramo(cliente, cfg):
    h = entrar(cliente, "gerente1")
    with ThreadPoolExecutor(4) as hilos:
        codigos = list(hilos.map(lambda _: cliente.post("/api/reglas-precio", headers=h, json=NUEVO).status_code, range(4)))
    assert sorted(codigos) == [201, 409, 409, 409]
    assert _tramos(conectar(cfg)) == [*TRAMOS, (5_000_000, 4.0)]


def test_un_asesor_no_crea_tramos(cliente):
    assert cliente.post("/api/reglas-precio", headers=entrar(cliente, "asesor1"), json=NUEVO).status_code == 403
