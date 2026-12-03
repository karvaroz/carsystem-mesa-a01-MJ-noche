"""Gestión de productos por gerencia: migración v9 y conteos de la carga inicial."""
import json
import os
import subprocess
import sys

import pytest

from app.db.cargar import ESPERADO, conteo_correcto
from app.config import RAIZ
from app.api.productos import ProductoCambio, Vehiculo, texto_compatibilidad
from app.db.conexion import VERSION, conectar, preparar_base, version_esquema
from app.limite_cuerpo import MAX_CUERPO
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
        assert version_esquema(conn) == VERSION and datos() == antes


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
    token = cliente.cookies.get("carsystem_csrf")
    return cliente.post("/api/productos", json=nuevo(**cambios), headers={"X-CSRF-Token": token} if token else entrar(cliente, "gerente1"))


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
    toyota = next(m for m in cliente.get("/api/catalogo/vehiculos").json() if m["marca"] == "Toyota")
    assert toyota["lineas"] == [{"linea": "Corolla", "anio_desde": 2014, "anio_hasta": 2019}]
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
             ("post", "/api/productos", nuevo()), ("put", "/api/productos/FR-101", cambio())]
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


@pytest.mark.parametrize("letra", ["ñ", "🚗"], ids=["tildes", "4_bytes"])
def test_el_producto_mas_largo_cabe_en_el_limite_del_cuerpo(cliente, letra):
    """50 vehículos y todos los textos en su máximo, en UTF-8 como los envía el navegador, caben en los 64 KiB (SR-27)."""
    largo = lambda n, prefijo="": prefijo + letra * (n - len(prefijo))
    cuerpo = nuevo(
        nombre=largo(80), categoria="Refrigeración", marca=largo(40), referencia_fabricante=largo(40), especificacion=largo(200),
        garantia_meses=120, proveedor=largo(80), costo_promedio_cop=30_000_000, precio_cop=50_000_000, ubicacion=largo(40),
        stock_minimo=10_000, tiempo_reposicion_dias=365,
        vehiculos=[vehiculo(marca=largo(40), linea=largo(40, f"{i:02}"), motor=largo(40), nota=largo(120)) for i in range(50)])
    datos = json.dumps(cuerpo, ensure_ascii=False).encode()
    r = cliente.post("/api/productos", content=datos, headers=entrar(cliente, "gerente1") | {"Content-Type": "application/json"})
    assert r.status_code == 201, (len(datos), r.text)
    assert len(datos) <= MAX_CUERPO
    assert cliente.get("/api/productos/FR-103").json() == cuerpo


def test_detalle(cliente):
    cuerpo = nuevo(especificacion="Botella de 500 ml", vehiculos=[vehiculo(motor="1.8", nota="Solo sedán"), vehiculo(linea="Yaris")])
    assert cliente.post("/api/productos", json=cuerpo, headers=entrar(cliente, "gerente1")).status_code == 201
    r = cliente.get("/api/productos/FR-103")
    assert r.status_code == 200 and r.json() == cuerpo
    assert cliente.get("/api/productos/ZZ-999").status_code == 404
    assert cliente.get("/api/proveedores").json() == sorted(cliente.get("/api/proveedores").json())
    assert "Distribuidora Andina de Frenos" in cliente.get("/api/proveedores").json()


def _comando_cargar(cfg):
    """python -m app.db.cargar, como en la publicación: otro proceso, con la URL del dueño en las dos variables."""
    return subprocess.run([sys.executable, "-m", "app.db.cargar"], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8",
                          timeout=120, env=os.environ | {"DATABASE_URL": cfg.database_url_admin, "DATABASE_URL_ADMIN": cfg.database_url_admin,
                                                         "DB_SCHEMA": cfg.db_schema, "PYTHONIOENCODING": "utf-8"})


def test_comando_cargar_con_13_y_con_11_productos(cliente, cfg):
    assert crear(cliente).status_code == 201
    r = _comando_cargar(cfg)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK  productos: 13 (esperado 12 o más)" in r.stdout and "ERR" not in r.stdout

    admin = conectar(cfg, cfg.database_url_admin)
    admin.execute("SET session_replication_role = replica")  # sin llaves foráneas: solo importa el conteo
    admin.execute("DELETE FROM productos WHERE sku IN ('FR-103', 'FI-601')")
    admin.close()
    r = _comando_cargar(cfg)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "ERR productos: 11 (esperado 12 o más)" in r.stdout and r.stdout.count("ERR") == 1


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


# ---------- Campos de texto ----------

@pytest.mark.parametrize("campo", ["nombre", "marca", "referencia_fabricante", "especificacion", "proveedor", "ubicacion"])
@pytest.mark.parametrize("malo", ["Uno\nDos", "Uno\u202eDos", "Uno\u200bDos", "Uno\tDos", "Uno\u2028Dos", "Uno\u2029Dos"])
def test_texto_rechaza_caracteres_de_control(cliente, campo, malo):
    assert crear(cliente, **{campo: f"Abc {malo}"}).status_code == 422


@pytest.mark.parametrize("campo", ["marca", "linea", "motor", "nota"])
def test_vehiculo_rechaza_caracteres_de_control(cliente, campo):
    assert crear(cliente, vehiculos=[vehiculo(**{campo: "Ab\u202ec"})]).status_code == 422
    assert crear(cliente, vehiculos=[vehiculo(**{campo: "Ab\ncd"})]).status_code == 422


def test_los_espacios_de_los_extremos_se_recortan_primero(cliente, cfg):
    assert crear(cliente, nombre="  Líquido de frenos \n").status_code == 201
    assert conectar(cfg).execute("SELECT nombre FROM productos WHERE sku = 'FR-103'").fetchone()[0] == "Líquido de frenos"


@pytest.mark.parametrize("nombre", ["Filtro $ 50.000", "Filtro 128000", "Filtro 59 mil", "Filtro 1,2 millones", "Filtro 5.000 COP",
                                    "Refrigerante 50 %", "Refrigerante 2,5%"])
def test_nombre_con_monto(cliente, nombre):
    r = crear(cliente, nombre=nombre)
    assert r.status_code == 422
    assert r.json()["error"]["campos"]["nombre"] == "No escriba precios, porcentajes ni cifras grandes en el nombre."


def test_nombre_con_medidas_es_valido(cliente):
    assert crear(cliente, nombre="Batería 12 V 1000 A").status_code == 201


def test_los_nombres_actuales_siguen_siendo_validos(cliente):
    nombres = [p["producto"] for p in cliente.get("/api/catalogo").json()]
    assert len(nombres) == 12
    for nombre in nombres:
        assert ProductoCambio(**cambio(nombre=nombre)).nombre == nombre


@pytest.mark.parametrize("linea", ["100%", "C_rolla", "Co\\rolla"])
def test_linea_con_comodines_de_like(cliente, linea):
    assert crear(cliente, vehiculos=[vehiculo(linea=linea)]).status_code == 422


# ---------- Mensajes, fotos y auditoría de la alta ----------

def test_marca_nueva_sin_linea_dice_que_linea_falta(cliente):
    r = crear(cliente, vehiculos=[{"marca": "Toyota"}])
    assert r.status_code == 422 and "Agregue al menos una línea de Toyota" in r.json()["error"]["mensaje"]


def test_dos_escrituras_de_una_marca_nueva_se_guardan_con_una(cliente, cfg):
    r = crear(cliente, vehiculos=[vehiculo(marca="Nissan", linea="Versa"), vehiculo(marca="NISSAN", linea="Sentra")])
    assert r.status_code == 201, r.text
    marcas = conectar(cfg).execute("SELECT DISTINCT marca_vehiculo FROM compatibilidades WHERE sku = 'FR-103'").fetchall()
    assert [m[0] for m in marcas] == ["Nissan"]


def test_fotos_cuenta_solo_las_activas(cliente, cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    quien = conn.execute("SELECT usuario_id FROM usuarios WHERE usuario = 'gerente1'").fetchone()[0]
    for i, estado in enumerate(("activa", "pendiente")):
        conn.execute("INSERT INTO imagenes (entidad, entidad_id, llave_s3, tipo_contenido, bytes, estado, subida_por)"
                     " VALUES ('productos', 'FR-101', ?, 'image/png', 10, ?, ?)", (f"imagenes/productos/FR-101/{i}.png", estado, quien))
    pr = next(x for x in cliente.get("/api/productos", headers=entrar(cliente, "gerente1")).json() if x["sku"] == "FR-101")
    assert pr["fotos"] == 1


def _h(cliente):
    """Encabezados de la sesión de gerencia: inicia sesión solo si aún no hay una (cada inicio deja su propia entrada)."""
    token = cliente.cookies.get("carsystem_csrf")
    return {"X-CSRF-Token": token} if token else entrar(cliente, "gerente1")


def _eventos(cliente, accion):
    return cliente.get(f"/api/auditoria?accion={accion}", headers=_h(cliente)).json()


def test_evento_crear_producto_con_usuario_y_proveedor_guardado(cliente):
    assert crear(cliente, proveedor="distribuidora andina de frenos").status_code == 201
    (e,) = _eventos(cliente, "crear_producto")
    assert e["usuario"] == "gerente1" and e["tabla"] == "productos" and e["registro_id"] == "FR-103" and e["antes"] is None
    d = json.loads(e["despues"])
    assert d["proveedor"] == "Distribuidora Andina de Frenos"  # como está guardado, no como se escribió
    assert d["nombre"] == "Líquido de frenos DOT 4" and d["precio_cop"] == 38000 and d["costo_promedio_cop"] == 24000
    assert d["compatibilidad_texto"] == "Toyota Corolla (2014–2019)"


# ---------- Editar ----------

def cambio(**cambios) -> dict:
    datos = nuevo(**cambios)
    datos.pop("sku", None)
    datos.pop("precio_cop", None)
    return datos


def editar(cliente, sku="FR-101", **cambios):
    """Parte del detalle guardado: solo cambia lo que se pide."""
    h = _h(cliente)
    base = cliente.get(f"/api/productos/{sku}").json()
    base.pop("sku"), base.pop("precio_cop")
    return cliente.put(f"/api/productos/{sku}", json=base | cambios, headers=h)


def detalle(cliente, sku="FR-101"):
    return cliente.get(f"/api/productos/{sku}").json()


def ids_compat(cfg, sku="FR-101"):
    return [f[0] for f in conectar(cfg).execute("SELECT compatibilidad_id FROM compatibilidades WHERE sku = ? ORDER BY 1", (sku,)).fetchall()]


def ultimo_id(cliente):
    return cliente.get("/api/auditoria?detalle=true", headers=_h(cliente)).json()[0]["id"]


def test_editar_datos(cliente):
    entrar(cliente, "gerente1")
    antes = detalle(cliente)
    r = editar(cliente, nombre="Pastillas delanteras", ubicacion="Estantería B-9", proveedor="Frenos del Sur")
    assert r.status_code == 200 and r.json() == {"sku": "FR-101"}
    d = detalle(cliente)
    assert (d["nombre"], d["ubicacion"], d["proveedor"]) == ("Pastillas delanteras", "Estantería B-9", "Frenos del Sur")
    assert d["precio_cop"] == antes["precio_cop"] == 128000


def test_editar_vehiculos_toca_solo_los_cambiados(cliente, cfg):
    entrar(cliente, "gerente1")
    antes = detalle(cliente)["vehiculos"]
    ids = ids_compat(cfg)
    mazda2 = next(v for v in antes if v["linea"] == "2")
    final = [v for v in antes if v is not mazda2] + [vehiculo(marca="Mazda", linea="6", anio_desde=2014, anio_hasta=2018)]
    ultimo = ultimo_id(cliente)
    assert editar(cliente, vehiculos=final).status_code == 200
    despues = ids_compat(cfg)
    conservados = [i for k, i in enumerate(ids) if antes[k] is not mazda2]
    assert despues[:2] == conservados and len(despues) == 3 and despues[2] > max(ids)
    filas = [e for e in cliente.get("/api/auditoria?detalle=true&limite=200", headers=_h(cliente)).json()
             if e["id"] > ultimo and e["tabla"] == "compatibilidades"]
    assert sorted(e["accion"] for e in filas) == ["DELETE", "INSERT"]
    assert detalle(cliente)["vehiculos"] == final
    texto = conectar(cfg).execute("SELECT compatibilidad_texto FROM productos WHERE sku = 'FR-101'").fetchone()[0]
    assert texto == "Mazda 3 (2014–2019); Mazda CX-30 (2020–2022); Mazda 6 (2014–2018)"


def test_editar_sin_vehiculos_conserva_el_texto(cliente, cfg):
    texto = lambda: conectar(cfg).execute("SELECT compatibilidad_texto FROM productos WHERE sku = 'FR-101'").fetchone()[0]
    antes = texto()
    assert editar(cliente, nombre="Otro nombre").status_code == 200
    assert texto() == antes


def test_fi601_conserva_asesor(cliente, cfg):
    entrar(cliente, "gerente1")
    vs = detalle(cliente, "FI-601")["vehiculos"]
    logan = next(i for i, v in enumerate(vs) if v["linea"] == "Logan")
    vs[logan] = vs[logan] | {"nota": "Nota corregida"}
    assert editar(cliente, "FI-601", vehiculos=vs).status_code == 200
    filas = conectar(cfg).execute("SELECT requiere_asesor, nota FROM compatibilidades WHERE sku = 'FI-601'").fetchall()
    assert len(filas) == 3 and all(f["requiere_asesor"] == 1 for f in filas)
    assert any(f["nota"] == "Nota corregida" for f in filas)


def _datos(cfg, sku="FR-101"):
    f = conectar(cfg).execute("SELECT p.nombre, e.costo_promedio_cop FROM productos p JOIN existencias e USING (sku) WHERE sku = ?", (sku,)).fetchone()
    return tuple(dict(f).values())


def test_subir_costo_sobre_el_margen(cliente, cfg):
    entrar(cliente, "gerente1")
    antes = _datos(cfg)
    r = editar(cliente, nombre="Nombre nuevo", costo_promedio_cop=100000)
    assert r.status_code == 409 and "mínimo" in r.json()["error"]["mensaje"]
    assert _datos(cfg) == antes


def test_datos_sin_cambio_de_costo_no_revisan_margen(cliente, cfg):
    admin = conectar(cfg, cfg.database_url_admin)
    admin.execute("UPDATE existencias SET costo_promedio_cop = 100000 WHERE sku = 'FR-101'")  # ya por encima del margen
    assert editar(cliente, nombre="Nombre nuevo").status_code == 200
    assert _datos(cfg) == ("Nombre nuevo", 100000)


def test_put_rechaza_sku_y_precio(cliente):
    h = entrar(cliente, "gerente1")
    assert cliente.put("/api/productos/FR-101", json=cambio() | {"sku": "FR-101"}, headers=h).status_code == 422
    assert cliente.put("/api/productos/FR-101", json=cambio() | {"precio_cop": 1000}, headers=h).status_code == 422
    assert cliente.put("/api/productos/ZZ-999", json=cambio(), headers=h).status_code == 404


def test_guardar_sin_cambios_no_audita(cliente, cfg):
    h = _h(cliente)
    skus = [p["sku"] for p in cliente.get("/api/productos", headers=h).json()]
    assert len(skus) == 12
    ultimo, ids = ultimo_id(cliente), {s: ids_compat(cfg, s) for s in skus}
    for sku in skus:
        r = editar(cliente, sku)
        assert r.status_code == 200, (sku, r.text)
    assert ultimo_id(cliente) == ultimo  # ni siquiera una fila técnica
    assert {s: ids_compat(cfg, s) for s in skus} == ids


def test_marca_que_solo_tiene_linea_en_la_fila_que_se_quita(cliente):
    assert crear(cliente).status_code == 201  # Toyota nace aquí, con Corolla
    r = editar(cliente, "FR-103", vehiculos=[{"marca": "Toyota"}])
    assert r.status_code == 422 and "Agregue al menos una línea de Toyota" in r.json()["error"]["mensaje"]


def test_una_accion_una_entrada(cliente):
    h = _h(cliente)
    ultimo = ultimo_id(cliente)
    visibles = lambda: [(e["accion"], e["tabla"]) for e in cliente.get("/api/auditoria", headers=h).json()
                        if e["id"] > ultimo and e["accion"] != "login"]
    assert crear(cliente).status_code == 201
    assert visibles() == [("crear_producto", "productos")]
    assert _eventos(cliente, "crear_producto")[0]["usuario"] == "gerente1"

    ultimo = ultimo_id(cliente)
    vs = detalle(cliente, "FR-101")["vehiculos"][1:] + [vehiculo(marca="Mazda", linea="6")]
    assert editar(cliente, nombre="Otro nombre", costo_promedio_cop=82500, vehiculos=vs).status_code == 200
    assert visibles() == [("cambiar_producto", "productos")]
    e = _eventos(cliente, "cambiar_producto")[0]
    assert e["usuario"] == "gerente1" and e["registro_id"] == "FR-101"
    antes, despues = json.loads(e["antes"]), json.loads(e["despues"])
    assert antes["nombre"] == "Pastillas de freno delanteras" and despues["nombre"] == "Otro nombre"
    assert (antes["costo_promedio_cop"], despues["costo_promedio_cop"]) == (82000, 82500)
    assert "ubicacion" not in antes and "categoria" not in despues  # solo lo que cambió

    ultimo = ultimo_id(cliente)
    assert editar(cliente, nombre="Y otro", proveedor="Proveedor Nuevo S.A.S.").status_code == 200
    assert sorted(visibles()) == [("INSERT", "proveedores"), ("cambiar_producto", "productos")]


def test_editar_con_el_codigo_de_otra_referencia(cliente, cfg):
    entrar(cliente, "gerente1")
    otro = detalle(cliente, "FR-102")["referencia_fabricante"]
    antes = _datos(cfg)
    r = editar(cliente, referencia_fabricante=otro, nombre="Nombre nuevo")
    assert r.status_code == 409 and r.json()["error"]["mensaje"] == "Otra referencia ya usa ese código de fabricante"
    assert _datos(cfg) == antes


def test_editar_corrige_las_mayusculas_de_marca_y_linea(cliente, cfg):
    assert crear(cliente, vehiculos=[vehiculo(marca="TOYOTA", linea="COROLLA")]).status_code == 201
    assert [tuple(dict(f).values()) for f in conectar(cfg).execute(
        "SELECT marca_vehiculo, linea FROM compatibilidades WHERE sku = 'FR-103'").fetchall()] == [("TOYOTA", "COROLLA")]
    assert editar(cliente, "FR-103", vehiculos=[vehiculo(marca="Toyota", linea="Corolla")]).status_code == 200
    assert detalle(cliente, "FR-103")["vehiculos"][0]["marca"] == "Toyota" and detalle(cliente, "FR-103")["vehiculos"][0]["linea"] == "Corolla"
    # La marca que otro SKU ya usa conserva la escritura de ese SKU.
    assert editar(cliente, "FR-103", vehiculos=[vehiculo(marca="mazda", linea="cx-30")]).status_code == 200
    v = detalle(cliente, "FR-103")["vehiculos"][0]
    assert (v["marca"], v["linea"]) == ("Mazda", "CX-30")


# ---------- Auditoría legible de los vehículos ----------

def test_evento_de_vehiculos_es_texto_legible(cliente):
    entrar(cliente, "gerente1")
    vs = detalle(cliente)["vehiculos"]  # Mazda 3, Mazda 2, Mazda CX-30
    nuevo_v = vehiculo(marca="Mazda", linea="6", anio_desde=2014, anio_hasta=2018, motor="2.0", nota="Solo sedán")
    assert editar(cliente, vehiculos=[vs[0], vs[2], nuevo_v]).status_code == 200
    d = json.loads(_eventos(cliente, "cambiar_producto")[0]["despues"])
    assert d["vehiculos_quitados"] == "Mazda 2 (2015–2020)"
    assert d["vehiculos_agregados"] == "Mazda 6 (2014–2018) · motor 2.0 · nota Solo sedán"
    assert "vehiculos" not in d
    assert json.loads(_eventos(cliente, "cambiar_producto")[0]["antes"]).keys() == {"compatibilidad_texto"}


def test_evento_de_solo_la_nota_distingue_lo_quitado_de_lo_agregado(cliente):
    entrar(cliente, "gerente1")
    vs = detalle(cliente)["vehiculos"]
    assert editar(cliente, vehiculos=[vs[0] | {"nota": "Revisar"}, *vs[1:]]).status_code == 200
    d = json.loads(_eventos(cliente, "cambiar_producto")[0]["despues"])
    assert d == {"vehiculos_quitados": "Mazda 3 (2014–2019)", "vehiculos_agregados": "Mazda 3 (2014–2019) · nota Revisar"}


def test_sin_filas_quitadas_se_omite_la_clave(cliente):
    entrar(cliente, "gerente1")
    vs = detalle(cliente)["vehiculos"]
    assert editar(cliente, vehiculos=[*vs, vehiculo(marca="Mazda", linea="6")]).status_code == 200
    d = json.loads(_eventos(cliente, "cambiar_producto")[0]["despues"])
    assert "vehiculos_quitados" not in d and d["vehiculos_agregados"] == "Mazda 6 (2014–2019)"


# ---------- Margen y cambio de precio simultáneos ----------

def _esperar_bloqueo(cfg, esperados=1, plazo=15.0):
    """Espera, sin dormir a ciegas, hasta que haya consultas detenidas por un bloqueo en esta base."""
    import time
    admin = conectar(cfg, cfg.database_url_admin)
    try:
        limite = time.monotonic() + plazo
        while time.monotonic() < limite:
            n = admin.execute("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()"
                              " AND wait_event_type = 'Lock'").fetchone()[0]
            if n >= esperados:
                return
            time.sleep(0.02)
    finally:
        admin.close()
    raise AssertionError("La segunda operación no quedó esperando el bloqueo de la fila")


def _en_hilo(funcion):
    import threading
    resultado = {}
    hilo = threading.Thread(target=lambda: resultado.update(r=funcion()), daemon=True)
    hilo.start()
    return hilo, resultado


def test_precio_que_baja_mientras_se_edita_el_costo(cliente, cfg, monkeypatch):
    """La edición ya leyó el precio y sube el costo; el cambio de precio debe esperar y revisar contra el costo nuevo."""
    import threading
    from app.api import productos
    h = entrar(cliente, "gerente1")
    llego, soltar = threading.Event(), threading.Event()
    original = productos._exigir_margen

    def retenida(*a, **k):
        llego.set()
        assert soltar.wait(20)
        return original(*a, **k)

    monkeypatch.setattr(productos, "_exigir_margen", retenida)
    edicion, r1 = _en_hilo(lambda: editar(cliente, costo_promedio_cop=90000))
    assert llego.wait(20)
    cambio_precio, r2 = _en_hilo(lambda: cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 120000}, headers=h))
    try:
        _esperar_bloqueo(cfg)
    finally:
        soltar.set()
    edicion.join(30), cambio_precio.join(30)
    assert r1["r"].status_code == 200, r1["r"].text
    assert r2["r"].status_code == 409, r2["r"].text
    assert detalle(cliente)["precio_cop"] == 128000


def test_edicion_de_costo_mientras_el_precio_baja(cliente, cfg):
    """El cambio de precio tiene la fila sin confirmar; la edición espera y revisa contra el precio nuevo."""
    entrar(cliente, "gerente1")
    conn = conectar(cfg)
    conn.execute("BEGIN")
    try:
        conn.execute("UPDATE productos SET precio_cop = 120000 WHERE sku = 'FR-101'")
        edicion, r = _en_hilo(lambda: editar(cliente, costo_promedio_cop=90000))
        _esperar_bloqueo(cfg)
    finally:
        conn.execute("COMMIT")
    edicion.join(30)
    assert r["r"].status_code == 409, r["r"].text
    assert detalle(cliente)["costo_promedio_cop"] == 82000
