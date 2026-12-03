"""Proveedores y festivos, que mantiene gerencia (DESIGN-TABLAS-01, parte 3)."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db.conexion import conectar, transaccion
from tests.conftest import entrar
from tests.test_productos import _esperar_bloqueo


def test_permisos_de_listas(cfg):
    conn = conectar(cfg)  # rol carsystem_api
    conn.execute("UPDATE proveedores SET nombre = 'Motrix S.A.S.' WHERE proveedor_id = 3")
    assert conn.execute("SELECT nombre FROM proveedores WHERE proveedor_id = 3").fetchone()[0] == "Motrix S.A.S."
    for consulta in ("UPDATE proveedores SET proveedor_id = DEFAULT", "DELETE FROM proveedores"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(consulta)
    conn.execute("INSERT INTO festivos (fecha, nombre) VALUES ('2030-01-01', 'Año Nuevo')")
    conn.execute("UPDATE festivos SET fecha = '2030-01-02', nombre = 'Otro' WHERE fecha = '2030-01-01'")
    assert conn.execute("DELETE FROM festivos WHERE fecha = '2030-01-02' RETURNING nombre").fetchone()[0] == "Otro"


def test_los_festivos_quedan_auditados(cfg):
    conn = conectar(cfg)
    ultimo = conn.execute("SELECT MAX(auditoria_id) FROM auditoria").fetchone()[0]
    conn.execute("INSERT INTO festivos (fecha, nombre) VALUES ('2030-01-01', 'Año Nuevo')")
    conn.execute("UPDATE festivos SET nombre = 'Otro' WHERE fecha = '2030-01-01'")
    conn.execute("DELETE FROM festivos WHERE fecha = '2030-01-01'")
    filas = conn.execute("SELECT accion, tabla, registro_id FROM auditoria WHERE auditoria_id > ? ORDER BY auditoria_id", (ultimo,)).fetchall()
    assert [tuple(f.values()) for f in filas] == [(a, "festivos", "2030-01-01") for a in ("INSERT", "UPDATE", "DELETE")]


# ---------- API ----------

PASADO = "Este festivo ya pasó o es hoy: no se cambia, porque ya afectó plazos e indicadores."
DESDE_MANANA = "Solo se registran festivos desde mañana."


def _hoy():
    return datetime.now(ZoneInfo("America/Bogota")).date()


def _error(r, estado):
    assert r.status_code == estado, r.text
    return r.json()["error"]["mensaje"]


def _festivos(c):
    r = c.get("/api/festivos")
    assert r.status_code == 200, r.text
    return r.json()


def _festivo(c, fecha):
    return next((f for f in _festivos(c)["festivos"] if f["fecha"] == str(fecha)), None)


def _poner(cfg, fecha, nombre):
    """Como si ya estuviera en la base: la API no deja crear uno de hoy ni pasado."""
    conectar(cfg, cfg.database_url_admin).execute(
        "INSERT INTO festivos (fecha, nombre) VALUES (?, ?) ON CONFLICT (fecha) DO UPDATE SET nombre = EXCLUDED.nombre", (fecha, nombre))


def test_gerencia_mantiene_los_festivos(cliente):
    h, sigue = entrar(cliente, "gerente1"), _hoy().year + 1
    uno, otro = f"{sigue}-01-01", f"{sigue}-01-12"
    d = _festivos(cliente)
    assert set(d) == {"hoy", "sin_cargar", "festivos"} and d["hoy"] == _hoy().isoformat() and d["sin_cargar"] == sigue
    assert [f["fecha"] for f in d["festivos"]] == sorted(f["fecha"] for f in d["festivos"]) and len(d["festivos"]) == 8
    r = cliente.post("/api/festivos", headers=h, json={"fecha": uno, "nombre": "  Año nuevo "})
    assert r.status_code == 201 and r.json() == {"fecha": uno}
    assert _festivo(cliente, uno) == {"fecha": uno, "nombre": "Año nuevo", "editable": 1} and _festivos(cliente)["sin_cargar"] is None
    r = cliente.put(f"/api/festivos/{uno}", headers=h, json={"fecha": uno, "nombre": "Año Nuevo"})
    assert r.status_code == 200 and r.json() == {"fecha": uno} and _festivo(cliente, uno)["nombre"] == "Año Nuevo"
    r = cliente.put(f"/api/festivos/{uno}", headers=h, json={"fecha": otro, "nombre": "Reyes Magos"})
    assert r.status_code == 200 and r.json() == {"fecha": otro}
    assert _festivo(cliente, uno) is None and _festivo(cliente, otro)["nombre"] == "Reyes Magos"
    r = cliente.delete(f"/api/festivos/{otro}", headers=h)
    assert r.status_code == 204 and not r.content
    assert _festivos(cliente) == d


def test_hoy_y_el_pasado_no_se_tocan(cliente, cfg):  # CA-11
    h, hoy = entrar(cliente, "gerente1"), _hoy()
    futuro = f"{hoy.year + 1}-01-01"
    _poner(cfg, hoy, "Festivo de hoy")
    _poner(cfg, futuro, "Año Nuevo")
    for fecha, nombre in (("2026-07-20", "Día de la Independencia"), (hoy.isoformat(), "Festivo de hoy")):
        fila = {"fecha": fecha, "nombre": nombre, "editable": 0}
        assert _festivo(cliente, fecha) == fila
        for cuerpo in ({"fecha": fecha, "nombre": "Otro nombre"}, {"fecha": f"{hoy.year + 1}-05-01", "nombre": nombre}):
            assert _error(cliente.put(f"/api/festivos/{fecha}", headers=h, json=cuerpo), 409) == PASADO
        assert _error(cliente.delete(f"/api/festivos/{fecha}", headers=h), 409) == PASADO
        assert _festivo(cliente, fecha) == fila
    for fecha in (hoy, hoy - timedelta(days=1), date(2026, 7, 21)):
        cuerpo = {"fecha": fecha.isoformat(), "nombre": "Muy tarde"}
        assert _error(cliente.post("/api/festivos", headers=h, json=cuerpo), 422) == DESDE_MANANA
        assert _error(cliente.put(f"/api/festivos/{futuro}", headers=h, json=cuerpo), 422) == DESDE_MANANA
    assert _festivo(cliente, futuro) == {"fecha": futuro, "nombre": "Año Nuevo", "editable": 1}
    assert len(_festivos(cliente)["festivos"]) in (9, 10)  # 8 del expediente, el futuro y el de hoy (si no estaba ya)


def test_el_dia_se_cuenta_en_bogota(cliente, monkeypatch):
    from app.api import listas

    h = entrar(cliente, "gerente1")
    monkeypatch.setattr(listas, "_reloj", lambda: datetime(2026, 12, 9, 1, 0, tzinfo=timezone.utc))  # martes 8, 8 p. m. en Bogotá
    assert _festivos(cliente)["hoy"] == "2026-12-08" and _festivo(cliente, "2026-12-08")["editable"] == 0
    assert _error(cliente.delete("/api/festivos/2026-12-08", headers=h), 409) == PASADO
    assert cliente.post("/api/festivos", headers=h, json={"fecha": "2026-12-09", "nombre": "Mañana"}).status_code == 201
    assert _festivo(cliente, "2026-12-09")["editable"] == 1
    r = cliente.put("/api/festivos/2026-12-09", headers=h, json={"fecha": "2026-12-09", "nombre": "Mañana también"})
    assert r.status_code == 200 and cliente.delete("/api/festivos/2026-12-09", headers=h).status_code == 204


def test_fecha_repetida(cliente):
    h, sigue = entrar(cliente, "gerente1"), _hoy().year + 1
    for dia, nombre in (("01-01", "Año Nuevo"), ("05-01", "Día del Trabajo")):
        assert cliente.post("/api/festivos", headers=h, json={"fecha": f"{sigue}-{dia}", "nombre": nombre}).status_code == 201
    antes, cuerpo = _festivos(cliente), {"fecha": f"{sigue}-05-01", "nombre": "Repetido"}
    for r in (cliente.post("/api/festivos", headers=h, json=cuerpo), cliente.put(f"/api/festivos/{sigue}-01-01", headers=h, json=cuerpo)):
        assert _error(r, 409) == "Ya hay un festivo el 1 de mayo: Día del Trabajo."
    assert _festivos(cliente) == antes


def test_datos_que_no_se_aceptan(cliente):
    h, anio = entrar(cliente, "gerente1"), _hoy().year
    limite, lejos = f"{anio + 2}-12-31", f"{anio + 3}-01-01"
    assert _error(cliente.post("/api/festivos", headers=h, json={"fecha": lejos, "nombre": "Año Nuevo"}), 422) == "Revise el año de la fecha."
    assert cliente.post("/api/festivos", headers=h, json={"fecha": limite, "nombre": "Fin de año"}).status_code == 201
    r = cliente.put(f"/api/festivos/{limite}", headers=h, json={"fecha": lejos, "nombre": "Fin de año"})
    assert _error(r, 422) == "Revise el año de la fecha."
    antes = _festivos(cliente), cliente.get("/api/proveedores/referencias").json()
    for nombre in ("ab", "x" * 81, "   ", "Uno\nDos", "Uno\u202eDos"):
        assert cliente.post("/api/festivos", headers=h, json={"fecha": f"{anio + 1}-03-03", "nombre": nombre}).status_code == 422, nombre
        assert cliente.put(f"/api/festivos/{limite}", headers=h, json={"fecha": limite, "nombre": nombre}).status_code == 422, nombre
    for nombre in ("a", "x" * 81, "   ", "Uno\nDos", "Uno\u202eDos"):
        assert cliente.post("/api/proveedores", headers=h, json={"nombre": nombre}).status_code == 422, nombre
        assert cliente.put("/api/proveedores/3", headers=h, json={"nombre": nombre}).status_code == 422, nombre
    assert cliente.post("/api/festivos", headers=h, json={"fecha": "2027-02-30", "nombre": "No existe"}).status_code == 422
    for r in (cliente.put(f"/api/festivos/{anio + 1}-03-03", headers=h, json={"fecha": f"{anio + 1}-03-04", "nombre": "Otro"}),
              cliente.delete(f"/api/festivos/{anio + 1}-03-03", headers=h)):
        assert _error(r, 404) == "Festivo no encontrado."
    assert _error(cliente.put("/api/proveedores/999", headers=h, json={"nombre": "Otro"}), 404) == "Proveedor no encontrado."
    assert (_festivos(cliente), cliente.get("/api/proveedores/referencias").json()) == antes


def test_gerencia_agrega_y_renombra_proveedores(cliente, cfg):
    h = entrar(cliente, "gerente1")
    lista = lambda: cliente.get("/api/proveedores/referencias").json()
    skus = [f[0] for f in conectar(cfg).execute("SELECT sku FROM productos WHERE proveedor_id = 1 ORDER BY sku").fetchall()]
    assert "FR-101" in skus and lista()[0] == {"id": 1, "nombre": "Distribuidora Andina de Frenos", "referencias": skus}
    r = cliente.post("/api/proveedores", headers=h, json={"nombre": " Aceites del Sur "})
    assert r.status_code == 201 and set(r.json()) == {"id", "nombre"} and r.json()["nombre"] == "Aceites del Sur"
    assert lista()[0] == {**r.json(), "referencias": []} and len(lista()) == 7  # por nombre
    r = cliente.put("/api/proveedores/1", headers=h, json={"nombre": "Frenos Andina S.A.S."})
    assert r.status_code == 200 and r.json() == {"id": 1, "nombre": "Frenos Andina S.A.S."}
    nombres = cliente.get("/api/proveedores").json()
    assert "Frenos Andina S.A.S." in nombres and "Distribuidora Andina de Frenos" not in nombres
    producto = cliente.get("/api/productos/FR-101").json()
    assert producto["proveedor"] == "Frenos Andina S.A.S."
    cuerpo = {k: v for k, v in producto.items() if k not in ("sku", "precio_cop")} | {"nombre": "Pastillas delanteras"}
    assert cliente.put("/api/productos/FR-101", headers=h, json=cuerpo).status_code == 200
    assert cliente.get("/api/proveedores").json() == nombres
    assert next(p for p in lista() if p["id"] == 1)["referencias"] == skus


def test_proveedor_repetido(cliente):
    h = entrar(cliente, "gerente1")
    antes = cliente.get("/api/proveedores").json()
    for r in (cliente.post("/api/proveedores", headers=h, json={"nombre": "motrix colombia"}),
              cliente.put("/api/proveedores/1", headers=h, json={"nombre": "motrix colombia"})):
        assert _error(r, 409) == "Ya existe el proveedor Motrix Colombia."
    assert cliente.get("/api/proveedores").json() == antes
    r = cliente.put("/api/proveedores/3", headers=h, json={"nombre": "MOTRIX Colombia"})
    assert r.status_code == 200 and r.json() == {"id": 3, "nombre": "MOTRIX Colombia"}


def test_dos_altas_del_mismo_proveedor_a_la_vez(cliente, cfg):
    """La prueba retiene el bloqueo global hasta que las dos altas lo esperan: así se cruzan siempre, no por suerte."""
    def alta(nombre):
        c = TestClient(cliente.app)  # sesión propia
        h = entrar(c, "gerente1")
        return lambda: c.post("/api/proveedores", headers=h, json={"nombre": nombre})

    pedidos = [alta("Nuevo S.A."), alta("NUEVO S.A.")]
    conn = conectar(cfg)
    with ThreadPoolExecutor(2) as hilos:
        with transaccion(conn, inmediata=True):
            futuros = [hilos.submit(p) for p in pedidos]
            _esperar_bloqueo(cfg, esperados=2)
        respuestas = [f.result(30) for f in futuros]
    assert sorted(r.status_code for r in respuestas) == [201, 409]
    assert conn.execute("SELECT COUNT(*) FROM proveedores WHERE lower(nombre) = 'nuevo s.a.'").fetchone()[0] == 1


def test_una_accion_un_evento(cliente):
    h, sigue = entrar(cliente, "gerente1"), _hoy().year + 1
    uno, otro = f"{sigue}-01-01", f"{sigue}-01-12"
    ultimo = cliente.get("/api/auditoria", params={"detalle": True}).json()[0]["id"]

    def evento(metodo, ruta, cuerpo=None):
        nonlocal ultimo
        r = cliente.request(metodo, ruta, headers=h, json=cuerpo)
        assert r.status_code < 300, r.text
        nuevos = [e for e in cliente.get("/api/auditoria").json() if e["id"] > ultimo]
        detalle = cliente.get("/api/auditoria", params={"detalle": True}).json()
        if not nuevos:
            assert detalle[0]["id"] == ultimo  # tampoco hubo un UPDATE sin cambios
            return None
        ultimo = detalle[0]["id"]
        e, = nuevos
        assert e["usuario"] == "gerente1"
        return e["accion"], e["tabla"], e["registro_id"], json.loads(e["antes"] or "null"), json.loads(e["despues"] or "null")

    nuevo, movido = {"fecha": uno, "nombre": "Año Nuevo"}, {"fecha": otro, "nombre": "Reyes Magos"}
    assert evento("POST", "/api/festivos", nuevo) == ("crear_festivo", "festivos", uno, None, nuevo)
    assert evento("PUT", f"/api/festivos/{uno}", nuevo) is None
    assert evento("PUT", f"/api/festivos/{uno}", movido) == ("editar_festivo", "festivos", otro, nuevo, movido)
    assert evento("DELETE", f"/api/festivos/{otro}") == ("eliminar_festivo", "festivos", otro, movido, None)
    accion, tabla, pid, antes, despues = evento("POST", "/api/proveedores", {"nombre": "Aceites del Sur"})
    assert (accion, tabla, antes, despues) == ("crear_proveedor", "proveedores", None, {"nombre": "Aceites del Sur"})
    assert evento("PUT", f"/api/proveedores/{pid}", {"nombre": "Aceites del Sur"}) is None
    assert evento("PUT", f"/api/proveedores/{pid}", {"nombre": "Aceites S.A."}) == (
        "editar_proveedor", "proveedores", pid, {"nombre": "Aceites del Sur"}, {"nombre": "Aceites S.A."})


def test_solo_gerencia_en_listas(cliente, cfg):
    festivo, proveedor = {"fecha": f"{_hoy().year + 1}-01-01", "nombre": "Año Nuevo"}, {"nombre": "Aceites del Sur"}
    ruta = "/api/festivos/" + festivo["fecha"]
    _poner(cfg, festivo["fecha"], "Sin cambios")
    rutas = [("GET", "/api/festivos", None), ("GET", "/api/proveedores/referencias", None),
             ("POST", "/api/festivos", festivo | {"fecha": f"{_hoy().year + 1}-05-01"}), ("PUT", ruta, festivo), ("DELETE", ruta, None),
             ("POST", "/api/proveedores", proveedor), ("PUT", "/api/proveedores/1", proveedor)]
    datos = lambda: [conectar(cfg).execute(f"SELECT * FROM {t} ORDER BY 1").fetchall() for t in ("festivos", "proveedores")]
    antes = datos()
    for metodo, r, cuerpo in rutas:
        assert cliente.request(metodo, r, json=cuerpo).status_code == 401, (metodo, r)
    h = entrar(cliente, "asesor1")
    for metodo, r, cuerpo in rutas:
        assert cliente.request(metodo, r, json=cuerpo, headers=h).status_code == 403, (metodo, r)
    entrar(cliente, "gerente1")
    for metodo, r, cuerpo in rutas[2:]:  # sin el token CSRF
        assert cliente.request(metodo, r, json=cuerpo).status_code == 403, (metodo, r)
    assert datos() == antes
