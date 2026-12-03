"""Gestión de productos por gerencia: migración v9 y conteos de la carga inicial."""
import pytest

from app.db.cargar import ESPERADO, conteo_correcto
from app.api.productos import Vehiculo, texto_compatibilidad
from app.db.conexion import conectar, preparar_base, version_esquema
from tests.conftest import entrar, solicitud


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


# ---------- Crear y leer productos ----------

def nuevo(**cambios) -> dict:
    datos = {
        "sku": "FR-103", "nombre": "Líquido de frenos DOT 4", "categoria": "Frenos", "marca": "Frenotec",
        "referencia_fabricante": "FT-DOT4", "especificacion": None, "garantia_meses": 6,
        "proveedor": "Distribuidora Andina de Frenos", "costo_promedio_cop": 24000, "precio_cop": 38000,
        "ubicacion": "Estantería A-3", "stock_minimo": 10, "tiempo_reposicion_dias": 3,
        "vehiculos": [{"marca": "Toyota", "linea": "Corolla", "anio_desde": 2014, "anio_hasta": 2019, "motor": None, "nota": None}],
    }
    return datos | cambios


def vehiculo(**cambios) -> dict:
    return {"marca": "Toyota", "linea": "Corolla", "anio_desde": 2014, "anio_hasta": 2019, "motor": None, "nota": None} | cambios


def crear(cliente, **cambios):
    return cliente.post("/api/productos", json=nuevo(**cambios), headers=entrar(cliente, "gerente1"))


def sku_de(cliente, sku="FR-103"):
    return next((p for p in cliente.get("/api/catalogo").json() if p["sku"] == sku), None)


def test_crear_aparece_en_todas_partes(cliente):
    r = crear(cliente)
    assert r.status_code == 201 and r.json() == {"sku": "FR-103"}
    p = sku_de(cliente)
    assert p is not None and p["disponible"] is False
    for anio, esperado in ((2014, True), (2019, True), (2020, False)):
        lista = cliente.get(f"/api/catalogo?marca=Toyota&linea=Corolla&anio={anio}").json()
        assert any(x["sku"] == "FR-103" for x in lista) is esperado
    assert any(m["marca"] == "Toyota" for m in cliente.get("/api/catalogo/vehiculos").json())
    h = entrar(cliente, "gerente1")
    ex = next(e for e in cliente.get("/api/existencias", headers=h).json() if e["sku"] == "FR-103")
    assert ex["existencias"] == 0
    pr = next(x for x in cliente.get("/api/productos", headers=h).json() if x["sku"] == "FR-103")
    assert pr["fotos"] == 0 and pr["categoria"] == "Frenos" and pr["marca"] == "Frenotec"


def test_con_entrada_se_puede_cotizar(cliente):
    assert crear(cliente).status_code == 201
    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/existencias/FR-103/movimientos", json={"tipo": "entrada", "cantidad": 5, "nota": "Primera compra"}, headers=h)
    assert r.status_code == 201, r.text
    assert sku_de(cliente)["disponible"] is True
    s = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-103", "cantidad": 1}],
                                                        vehiculo={"marca": "Toyota", "linea": "Corolla", "anio": 2016}))
    assert s.status_code == 201, s.text
    assert s.json()["estado"] == "precio_enviado" and s.json()["precio_total"] == 38000


def _filas(cfg, sku="FR-103"):
    conn = conectar(cfg, cfg.database_url_admin)
    return [conn.execute(f"SELECT COUNT(*) FROM {t}{w}", ((sku,) if w else ())).fetchone()[0]
            for t, w in (("productos", " WHERE sku = ?"), ("existencias", " WHERE sku = ?"), ("compatibilidades", " WHERE sku = ?"),
                         ("proveedores", ""))]


def test_margen_minimo_exacto(cliente, cfg):
    antes = _filas(cfg)
    r = crear(cliente, costo_promedio_cop=24000, precio_cop=32877, proveedor="Frenos del Sur")
    assert r.status_code == 409
    mensaje = r.json()["error"]["mensaje"]
    assert "mínimo" in mensaje and "32.878" in mensaje
    assert _filas(cfg) == antes  # ni producto, ni existencias, ni vehículos, ni el proveedor nuevo
    assert crear(cliente, costo_promedio_cop=24000, precio_cop=32878, proveedor="Frenos del Sur").status_code == 201


def test_duplicados(cliente):
    r = crear(cliente, sku="FR-101", referencia_fabricante="ZZ-NUEVA")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == "Ya existe el SKU FR-101"
    r = crear(cliente, referencia_fabricante="FT-D1729")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == "Otra referencia ya usa ese código de fabricante"


def test_proveedor_nuevo_se_crea_una_vez(cliente, cfg):
    base = _filas(cfg)[3]
    assert crear(cliente, proveedor="Frenos del Sur").status_code == 201
    assert crear(cliente, sku="FR-104", referencia_fabricante="FT-OTRA", proveedor="frenos del sur").status_code == 201
    assert _filas(cfg)[3] == base + 1
    conn = conectar(cfg)
    ids = conn.execute("SELECT DISTINCT proveedor_id FROM productos WHERE sku IN ('FR-103', 'FR-104')").fetchall()
    assert len(ids) == 1


@pytest.mark.parametrize("vehiculos", [
    [],
    [vehiculo(marca=None)],
    [vehiculo(linea=None)],
    [vehiculo(anio_hasta=None)],
    [vehiculo(anio_desde=None)],
    [vehiculo(anio_desde=2020, anio_hasta=2014)],
    [vehiculo(), vehiculo(marca="TOYOTA", linea="corolla")],
    [vehiculo(linea=f"L{i}") for i in range(51)],
], ids=["vacia", "linea_sin_marca", "marca_nueva_sin_linea", "solo_desde", "solo_hasta", "invertido", "repetido", "51"])
def test_vehiculos_invalidos(cliente, vehiculos):
    assert crear(cliente, vehiculos=vehiculos).status_code == 422


def test_marca_existente_sin_linea(cliente):
    r = crear(cliente, vehiculos=[{"marca": "Renault"}])
    assert r.status_code == 201, r.text


def test_marca_nueva_sin_linea_acepta_linea_del_mismo_formulario(cliente):
    assert crear(cliente, vehiculos=[vehiculo(), {"marca": "Toyota"}]).status_code == 201


def test_se_conserva_la_escritura_existente(cliente, cfg):
    r = crear(cliente, vehiculos=[{"marca": "mazda", "linea": "cx-30", "anio_desde": 2020, "anio_hasta": 2022}])
    assert r.status_code == 201, r.text
    f = conectar(cfg).execute("SELECT marca_vehiculo, linea FROM compatibilidades WHERE sku = 'FR-103'").fetchone()
    assert (f["marca_vehiculo"], f["linea"]) == ("Mazda", "CX-30")


@pytest.mark.parametrize("v, esperado", [
    ({"marca": None, "linea": None}, True),
    ({"marca": "Mazda", "linea": None}, True),
    ({"marca": "Mazda", "linea": "3", "anio_desde": None, "anio_hasta": None}, True),
    ({"marca": "Mazda", "linea": "3"}, False),
], ids=["sin_marca", "sin_linea", "sin_anios", "completa"])
def test_requiere_asesor(cliente, cfg, v, esperado):
    assert crear(cliente, vehiculos=[vehiculo(**v)]).status_code == 201
    f = conectar(cfg).execute("SELECT requiere_asesor FROM compatibilidades WHERE sku = 'FR-103'").fetchone()
    assert bool(f[0]) is esperado


def test_vacios_se_guardan_como_nulos(cliente, cfg):
    r = crear(cliente, especificacion="  ", vehiculos=[vehiculo(linea="Corolla", motor="  ", nota="  ")])
    assert r.status_code == 201, r.text
    conn = conectar(cfg)
    assert conn.execute("SELECT especificacion FROM productos WHERE sku = 'FR-103'").fetchone()[0] is None
    c = conn.execute("SELECT linea, motor, nota FROM compatibilidades WHERE sku = 'FR-103'").fetchone()
    assert c["linea"] == "Corolla" and c["motor"] is None and c["nota"] is None
    # Una línea en blanco también es nula (marca existente: se acepta sin línea).
    assert crear(cliente, sku="FR-104", referencia_fabricante="FT-OTRA", vehiculos=[{"marca": "Renault", "linea": "  "}]).status_code == 201
    assert conn.execute("SELECT linea FROM compatibilidades WHERE sku = 'FR-104'").fetchone()[0] is None


def test_solo_gerencia(cliente):
    rutas = [("get", "/api/productos", None), ("get", "/api/productos/FR-101", None), ("get", "/api/proveedores", None),
             ("post", "/api/productos", nuevo())]
    for metodo, ruta, cuerpo in rutas:
        assert cliente.request(metodo, ruta, json=cuerpo).status_code == 401, ruta
    h = entrar(cliente, "asesor1")
    for metodo, ruta, cuerpo in rutas:
        assert cliente.request(metodo, ruta, json=cuerpo, headers=h).status_code == 403, ruta


def test_no_se_filtra_costo_ni_proveedor(cliente):
    assert crear(cliente).status_code == 201
    asesor = entrar(cliente, "asesor1")
    cuerpos = [cliente.get("/api/catalogo").json(), [cliente.get("/api/catalogo/FR-103").json()],
               cliente.get("/api/existencias", headers=asesor).json()]
    for filas in cuerpos:
        assert filas
        for f in filas:
            assert "costo_promedio_cop" not in f and "proveedor" not in f and "proveedor_id" not in f


@pytest.mark.parametrize("cambios", [
    {"extra": 1}, {"sku": "fr-103"}, {"sku": "FR-١٠٣"}, {"precio_cop": 50_000_001}, {"categoria": "Llantas"},
    {"costo_promedio_cop": 0}, {"garantia_meses": 121}, {"stock_minimo": 10_001}, {"tiempo_reposicion_dias": 0},
    {"nombre": "ab"}, {"proveedor": "x"}, {"especificacion": "x" * 201},
])
def test_campos_extra_y_limites(cliente, cambios):
    assert crear(cliente, **cambios).status_code == 422


def test_detalle(cliente):
    cuerpo = nuevo(especificacion="Botella de 500 ml", vehiculos=[vehiculo(motor="1.8", nota="Solo sedán"), vehiculo(linea="Yaris")])
    assert cliente.post("/api/productos", json=cuerpo, headers=entrar(cliente, "gerente1")).status_code == 201
    r = cliente.get("/api/productos/FR-103")
    assert r.status_code == 200 and r.json() == cuerpo
    assert cliente.get("/api/productos/ZZ-999").status_code == 404
    assert cliente.get("/api/proveedores").json() == sorted(cliente.get("/api/proveedores").json())
    assert "Distribuidora Andina de Frenos" in cliente.get("/api/proveedores").json()


def test_respaldo_con_productos_nuevos(cliente, cfg, tmp_path, base_vacia):
    from scripts import respaldo

    assert crear(cliente, proveedor="Frenos del Sur").status_code == 201
    copia = respaldo.respaldar(cfg, tmp_path)
    respaldo.restaurar(copia, cfg, base_vacia)
    assert respaldo.conteos(cfg, base_vacia) == respaldo.conteos(cfg)
    destino = conectar(cfg, base_vacia)
    mayor = destino.execute("SELECT MAX(proveedor_id) FROM proveedores").fetchone()[0]
    nuevo_id = destino.execute("INSERT INTO proveedores (nombre) VALUES ('Otro') RETURNING proveedor_id").fetchone()[0]
    assert nuevo_id > mayor


def test_texto_compatibilidad():
    v = lambda **k: Vehiculo(**({"marca": None, "linea": None, "anio_desde": None, "anio_hasta": None} | k))
    assert texto_compatibilidad([v(marca="Mazda", linea="3", anio_desde=2014, anio_hasta=2019), v(marca="Renault"), v()]) == \
        "Mazda 3 (2014–2019); Renault; Varios modelos"
