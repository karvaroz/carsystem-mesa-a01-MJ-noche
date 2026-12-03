"""Personas, áreas, herramientas y etapas del proceso, que mantiene gerencia (DESIGN-TABLAS-01, parte 3)."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db.conexion import conectar, transaccion
from tests.conftest import entrar
from tests.test_productos import _esperar_bloqueo


def test_permisos_de_equipo(cfg):
    conn = conectar(cfg)  # rol carsystem_api
    conn.execute("INSERT INTO empleados (empleado_id, nombre, cargo, area, desde, reporta_a, externo, horas_semana, activo)"
                 " VALUES ('E10', 'Persona Nueva', 'Auxiliar', 'Operaciones', 2026, 'E06', false, 48, true)")
    conn.execute("UPDATE empleados SET nombre = 'Otra', cargo = 'Otro', area = 'Comercial', desde = NULL, reporta_a = NULL,"
                 " externo = true, horas_semana = 12, activo = false WHERE empleado_id = 'E10'")
    for tabla, columnas, valores in (("responsabilidades", "empleado_id, orden, descripcion", "'E10', 1, 'Algo'"),
                                     ("empleado_herramientas", "empleado_id, herramienta_id, detalle", "'E10', 1, 'Consulta'"),
                                     ("accesos", "empleado_id, herramienta_id, nivel", "'E10', 1, 'Consulta'"),
                                     ("etapa_responsables", "etapa, empleado_id, via_grupo", "1, 'E10', true")):
        conn.execute(f"INSERT INTO {tabla} ({columnas}) VALUES ({valores})")
        assert len(conn.execute(f"DELETE FROM {tabla} WHERE empleado_id = 'E10' RETURNING 1").fetchall()) == 1
    conn.execute("UPDATE areas SET responsabilidad = 'Otra' WHERE area = 'Comercial'")
    conn.execute("INSERT INTO herramientas (nombre, tipo, es_personal, riesgo) VALUES ('Nueva', 'Equipo', NULL, NULL)")
    conn.execute("UPDATE herramientas SET tipo = 'Cuenta', es_personal = true, riesgo = 'Alguno' WHERE nombre = 'Nueva'")
    conn.execute("UPDATE etapas_proceso SET nombre = 'Otra', participa_cliente = true WHERE etapa = 3")
    for consulta in ("DELETE FROM empleados", "DELETE FROM areas", "DELETE FROM herramientas", "DELETE FROM etapas_proceso",
                     "UPDATE empleados SET empleado_id = 'E11' WHERE empleado_id = 'E10'", "UPDATE herramientas SET nombre = 'Otra'",
                     "UPDATE areas SET area = 'Otra'", "INSERT INTO areas (area, responsabilidad) VALUES ('Otra', 'Otra')",
                     "INSERT INTO etapas_proceso (etapa, nombre, participa_cliente) VALUES (1, 'Otra', true)",
                     "UPDATE accesos SET nivel = 'Consulta'"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(consulta)


def test_que_se_audita_por_trigger(cfg):
    conn = conectar(cfg)
    ultimo = conn.execute("SELECT MAX(auditoria_id) FROM auditoria").fetchone()[0]
    conn.execute("INSERT INTO empleados (empleado_id, nombre, cargo, area) VALUES ('E10', 'Persona Nueva', 'Auxiliar', 'Operaciones')")
    conn.execute("UPDATE empleados SET nombre = 'Otra' WHERE empleado_id = 'E10'")
    conn.execute("INSERT INTO responsabilidades (empleado_id, orden, descripcion) VALUES ('E10', 1, 'Algo')")
    conn.execute("INSERT INTO empleado_herramientas (empleado_id, herramienta_id) VALUES ('E10', 1)")
    conn.execute("INSERT INTO accesos (empleado_id, herramienta_id, nivel) VALUES ('E10', 1, 'Consulta')")
    conn.execute("INSERT INTO etapa_responsables (etapa, empleado_id) VALUES (1, 'E10')")
    for tabla in ("responsabilidades", "empleado_herramientas", "accesos", "etapa_responsables"):
        conn.execute(f"DELETE FROM {tabla} WHERE empleado_id = 'E10'")
    conn.execute("UPDATE areas SET responsabilidad = 'Otra' WHERE area = 'Administración'")
    conn.execute("UPDATE herramientas SET riesgo = 'Otro' WHERE herramienta_id = 20")
    conn.execute("UPDATE etapas_proceso SET nombre = 'Otra' WHERE etapa = 3")
    filas = conn.execute("SELECT accion, tabla, registro_id FROM auditoria WHERE auditoria_id > ? ORDER BY auditoria_id", (ultimo,)).fetchall()
    assert [tuple(f.values()) for f in filas] == [
        ("UPDATE", "areas", "Administración"), ("UPDATE", "herramientas", "20"), ("UPDATE", "etapas_proceso", "3")]


def test_todos_empiezan_activos(cfg):
    assert conectar(cfg).execute("SELECT COUNT(*), bool_and(activo) FROM empleados").fetchone() == {"count": 9, "bool_and": 1}


# ---------- Personas ----------

CONFLICTO = "Otra persona cambió estos datos. Cierre esta ventana y ábrala de nuevo para ver los actuales."
NUEVA = {"nombre": "Marta Gil", "cargo": "Auxiliar de ventas", "area": "Comercial", "desde": 2020, "reporta_a": "E02", "externo": False,
         "horas_semana": None, "responsabilidades": ["Responder correos", "Archivar facturas"],
         "herramientas": [{"id": 6, "detalle": "Solo lectura"}, {"id": 14, "detalle": None}],
         "accesos": [{"id": 4, "nivel": "Consulta"}, {"id": 6, "nivel": "Compartido"}]}


def _error(r, estado):
    assert r.status_code == estado, r.text
    return r.json()["error"]["mensaje"]


def _leer(c, ruta):
    r = c.get(ruta)
    assert r.status_code == 200, r.text
    return r.json()


def _lista(c):
    return {p["id"]: p for p in _leer(c, "/api/empleados")}


def _cuerpo(c, eid, **cambios):
    """Lo que enviaría el formulario: la ficha, sin el código ni los nombres de las herramientas, con los cambios."""
    f = _leer(c, f"/api/empleados/{eid}")
    f.pop("id")
    for k in ("herramientas", "accesos"):
        f[k] = [{n: v for n, v in h.items() if n != "nombre"} for h in f[k]]
    return f | cambios


def _guardar(c, h, eid, **cambios):
    return c.put(f"/api/empleados/{eid}", headers=h, json=_cuerpo(c, eid, **cambios))


def _guardado(c, h, eid, **cambios):
    r = _guardar(c, h, eid, **cambios)
    assert r.status_code == 200, r.text
    assert r.json() == {"id": eid, "version": _leer(c, f"/api/empleados/{eid}")["version"]}


def _auditadas(cfg):
    return conectar(cfg).execute("SELECT COUNT(*) FROM auditoria").fetchone()[0]


def _a_la_vez(cliente, cfg, *pedidos):
    """La prueba retiene el bloqueo global hasta que todos los PUT lo esperan: así se cruzan siempre, no por suerte."""
    def preparar(ruta, cuerpo):
        c = TestClient(cliente.app)  # sesión propia
        h = entrar(c, "gerente1")
        return lambda: c.put(ruta, headers=h, json=cuerpo)

    listos, conn = [preparar(*p) for p in pedidos], conectar(cfg)
    with ThreadPoolExecutor(len(listos)) as hilos:
        with transaccion(conn, inmediata=True):
            futuros = [hilos.submit(p) for p in listos]
            _esperar_bloqueo(cfg, esperados=len(listos))
        return sorted((f.result(30) for f in futuros), key=lambda r: r.status_code)


def test_lista_y_ficha(cliente, monkeypatch):
    from app.api import listas

    entrar(cliente, "gerente1")
    monkeypatch.setattr(listas, "_reloj", lambda: datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc))  # todavía 2026 en Bogotá
    personas = _lista(cliente)
    assert len(personas) == 9 and all(p["activo"] for p in personas.values())
    assert personas["E04"] == {"id": "E04", "nombre": "Valentina Ríos", "cargo": "Asesora comercial · WhatsApp y redes", "area": "Comercial",
                               "jefe_id": "E02", "jefe": "Patricia Londoño", "anios": 4, "externo": 0, "activo": 1}
    assert (personas["E01"]["jefe_id"], personas["E01"]["jefe"], personas["E09"]["externo"]) == (None, None, 1)
    f = _leer(cliente, "/api/empleados/E04")
    assert set(f) == set(NUEVA) | {"id", "activo", "version"} and (f["id"], f["reporta_a"], f["desde"], f["activo"]) == ("E04", "E02", 2022, 1)
    assert f["responsabilidades"] == ["WhatsApp del mostrador", "Mensajes que llegan de Instagram", "Seguimiento de pedidos"]
    assert {(x["id"], x["nombre"], x["detalle"]) for x in f["herramientas"]} == {
        (4, "Hoja de cotizaciones", None), (9, "WhatsApp Web", None), (16, "Celular de mostrador", None), (17, "Celular personal", None)}
    assert {(x["id"], x["nombre"], x["nivel"]) for x in f["accesos"]} == {
        (4, "Hoja de cotizaciones", "Edición"), (5, "Hoja de inventario", "Edición"), (6, "Correo ventas", "Compartido"),
        (8, "WhatsApp Business", "Compartido")}
    assert _leer(cliente, "/api/empleados/E04") == f and len(f["version"]) == 16
    assert _error(cliente.get("/api/empleados/E98"), 404) == "Persona no encontrada."


def test_crear_persona(cliente, cfg):
    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/empleados", headers=h, json=NUEVA)
    assert r.status_code == 201 and r.json() == {"id": "E10"}
    f = _cuerpo(cliente, "E10")
    assert (f.pop("activo"), len(f.pop("version"))) == (1, 16) and f == NUEVA
    sola = NUEVA | {"nombre": "  Ana Paz ", "desde": None, "reporta_a": None, "externo": True, "horas_semana": 12, "responsabilidades": [],
                    "herramientas": [{"id": 1, "detalle": "  "}], "accesos": []}
    assert cliente.post("/api/empleados", headers=h, json=sola).json() == {"id": "E11"}
    f = _cuerpo(cliente, "E11")
    assert f["nombre"] == "Ana Paz" and f["herramientas"] == [{"id": 1, "detalle": None}] and _lista(cliente)["E11"]["anios"] is None
    conectar(cfg).execute("INSERT INTO empleados (empleado_id, nombre, cargo, area) VALUES ('E99', 'La Última', 'Auxiliar', 'Comercial')")
    assert _error(cliente.post("/api/empleados", headers=h, json=NUEVA), 409) == "No quedan códigos para más personas."
    assert len(_lista(cliente)) == 12


def test_guardar_reemplaza_todo(cliente):
    h = entrar(cliente, "gerente1")
    antes = _cuerpo(cliente, "E04")
    cambio = antes | {"cargo": "Asesora de redes", "responsabilidades": antes["responsabilidades"][::-1],
                      "herramientas": antes["herramientas"][1:], "accesos": [{"id": 11, "nivel": "Administradora"}, *antes["accesos"]]}
    r = cliente.put("/api/empleados/E04", headers=h, json=cambio)
    assert r.status_code == 200 and r.json()["id"] == "E04" and r.json()["version"] != antes["version"]
    cambio["accesos"].sort(key=lambda a: a["id"])
    assert _cuerpo(cliente, "E04") == cambio | {"version": r.json()["version"]}
    # La versión nueva sirve para guardar otra vez sin volver a leer.
    r = cliente.put("/api/empleados/E04", headers=h, json=antes | {"version": r.json()["version"]})
    assert r.status_code == 200 and r.json()["version"] == antes["version"] and _cuerpo(cliente, "E04") == antes


def test_si_falla_una_parte_no_cambia_nada(cliente, cfg):  # CA-07
    h = entrar(cliente, "gerente1")
    antes, eventos = _cuerpo(cliente, "E04"), _auditadas(cfg)
    for malo in ({"accesos": [{"id": 999, "nivel": "Edición"}]}, {"herramientas": [{"id": 999, "detalle": None}]}):
        cambio = {"nombre": "Valentina Ríos Gil", "responsabilidades": ["Otra"], **malo}
        assert _error(_guardar(cliente, h, "E04", **cambio), 422) == "Esa herramienta no existe."
        assert _error(cliente.post("/api/empleados", headers=h, json=NUEVA | malo), 422) == "Esa herramienta no existe."
    assert _cuerpo(cliente, "E04") == antes and _auditadas(cfg) == eventos and len(_lista(cliente)) == 9


def test_circulos_de_jefes(cliente):  # CA-08
    h = entrar(cliente, "gerente1")
    for jefe, mensaje in (("E01", "Nadie puede reportarse a sí mismo."), ("E99", "Ese jefe no existe."),
                          ("E02", "Patricia Londoño ya depende de Hernán Castaño: elija otro jefe."),
                          ("E04", "Valentina Ríos ya depende de Hernán Castaño: elija otro jefe.")):
        assert _error(_guardar(cliente, h, "E01", reporta_a=jefe), 422) == mensaje
    assert _error(cliente.post("/api/empleados", headers=h, json=NUEVA | {"reporta_a": "E99"}), 422) == "Ese jefe no existe."
    assert _lista(cliente)["E01"]["jefe_id"] is None


def test_un_circulo_que_ya_estaba_no_detiene_el_servidor(cliente, cfg):
    """La API no los forma, pero la base los admite: revisar el jefe de otra persona debe terminar."""
    h = entrar(cliente, "gerente1")
    conectar(cfg).execute("UPDATE empleados SET reporta_a = 'E07' WHERE empleado_id = 'E06'")
    _guardado(cliente, h, "E08", reporta_a="E07")


def test_dos_cambios_cruzados_no_forman_un_circulo(cliente, cfg):
    entrar(cliente, "gerente1")
    bien, mal = _a_la_vez(cliente, cfg, ("/api/empleados/E03", _cuerpo(cliente, "E03", reporta_a="E04")),
                          ("/api/empleados/E04", _cuerpo(cliente, "E04", reporta_a="E03")))
    assert (bien.status_code, mal.status_code) == (200, 422) and "ya depende de" in _error(mal, 422)
    jefes = {i: p["jefe_id"] for i, p in _lista(cliente).items()}
    assert sorted((jefes["E03"], jefes["E04"])) in (["E02", "E03"], ["E02", "E04"])


def _retirar_a_e02(c, h):
    """Deja inactivas a E04 y a su jefa, E02; las otras dos personas de E02 pasan a E01."""
    _guardado(c, h, "E04", activo=False)
    for eid in ("E03", "E05"):
        _guardado(c, h, eid, reporta_a="E01")
    _guardado(c, h, "E02", activo=False)  # E04 sigue a su cargo, pero está inactiva


def test_desactivar(cliente):  # CA-08
    h = entrar(cliente, "gerente1")
    assert _error(_guardar(cliente, h, "E02", activo=False), 409) == (
        "Patricia Londoño tiene personas activas a cargo: Andrés Muñoz, Jhon Fredy Ospina, Valentina Ríos. Asígneles otro jefe primero.")
    assert _lista(cliente)["E02"]["activo"] == 1
    _retirar_a_e02(cliente, h)
    personas = _lista(cliente)
    assert (personas["E02"]["activo"], personas["E04"]["activo"], personas["E04"]["jefe"]) == (0, 0, "Patricia Londoño")
    assert {p["id"] for p in _leer(cliente, "/api/empleados")[-2:]} == {"E02", "E04"}  # los inactivos, al final


def test_reactivar_con_jefe_inactivo(cliente):
    """Reactivar a alguien cuyo jefe se fue pide otro jefe; mientras siga inactiva puede conservarlo."""
    h = entrar(cliente, "gerente1")
    _retirar_a_e02(cliente, h)
    inactivo = "Patricia Londoño está inactivo: elija otro jefe."
    assert _error(_guardar(cliente, h, "E04", activo=True), 422) == inactivo
    assert _error(_guardar(cliente, h, "E03", reporta_a="E02"), 422) == inactivo
    assert _error(cliente.post("/api/empleados", headers=h, json=NUEVA), 422) == inactivo
    _guardado(cliente, h, "E04", cargo="Asesora comercial")
    _guardado(cliente, h, "E04", activo=True, reporta_a="E01")
    assert _lista(cliente)["E04"]["activo"] == 1
    _guardado(cliente, h, "E04", activo=False)
    assert _error(_guardar(cliente, h, "E04", reporta_a="E02"), 422) == inactivo  # elegirlo de nuevo no es conservarlo


def test_dos_ediciones_a_la_vez(cliente, cfg):  # CA-09
    h = entrar(cliente, "gerente1")
    cuerpo = _cuerpo(cliente, "E04")
    bien, mal = _a_la_vez(cliente, cfg, ("/api/empleados/E04", cuerpo | {"cargo": "Uno de los dos"}),
                          ("/api/empleados/E04", cuerpo | {"responsabilidades": ["La otra persona"]}))
    assert (bien.status_code, _error(mal, 409)) == (200, CONFLICTO)
    despues = _cuerpo(cliente, "E04")
    assert (despues["cargo"] == "Uno de los dos") != (despues["responsabilidades"] == ["La otra persona"])
    # Renombrar al jefe no cambia nada de esta persona.
    _guardado(cliente, h, "E02", nombre="Patricia Londoño Gil")
    r = cliente.put("/api/empleados/E04", headers=h, json=despues | {"cargo": "Asesora"})
    assert r.status_code == 200 and _lista(cliente)["E04"]["jefe"] == "Patricia Londoño Gil"


def test_la_auditoria_no_guarda_datos_del_personal(cliente, cfg):  # SR-TAB-03
    h = entrar(cliente, "gerente1")
    nueva = NUEVA | {"nombre": "Zutano Uno", "cargo": "Zutanocargo", "area": "Operaciones", "responsabilidades": ["Zutanotarea"],
                     "herramientas": [{"id": 6, "detalle": "Zutanodetalle"}]}
    assert cliente.post("/api/empleados", headers=h, json=nueva).status_code == 201
    _guardado(cliente, h, "E10", nombre="Zutano Dos", cargo="Zutanocambio", area="Comercial", responsabilidades=["Zutanootra"], activo=False,
              herramientas=[{"id": 6, "detalle": "Zutanonuevo"}], accesos=[{"id": 6, "nivel": "Ocasional"}])
    _guardado(cliente, h, "E10", nombre="Zutano Tres")
    _guardado(cliente, h, "E10", accesos=[], horas_semana=20)
    _guardado(cliente, h, "E10")  # sin cambios: no deja evento
    todo = conectar(cfg).execute("SELECT accion, tabla, registro_id, antes, despues FROM auditoria ORDER BY auditoria_id").fetchall()
    texto = json.dumps([dict(f) for f in todo], ensure_ascii=False).lower()
    assert "zutano" not in texto and "ocasional" not in texto
    eventos = [(f["accion"], f["tabla"], f["registro_id"], json.loads(f["antes"] or "null"), json.loads(f["despues"]))
               for f in todo if f["tabla"] in ("empleados", "responsabilidades", "empleado_herramientas", "accesos")]
    assert eventos == [
        ("crear_empleado", "empleados", "E10", None, {"area": "Operaciones", "estado": "Activo"}),
        ("editar_empleado", "empleados", "E10", {"area": "Operaciones", "estado": "Activo"},
         {"area": "Comercial", "estado": "Inactivo", "nombre": "corregido", "secciones": "datos, responsabilidades, herramientas, accesos"}),
        ("editar_empleado", "empleados", "E10", {}, {"nombre": "corregido"}),
        ("editar_empleado", "empleados", "E10", {}, {"secciones": "datos, accesos"})]


def test_validaciones_de_persona(cliente, cfg):
    h, anio = entrar(cliente, "gerente1"), datetime.now(timezone.utc).year
    cuerpo, antes, eventos = _cuerpo(cliente, "E04"), _leer(cliente, "/api/empleados"), _auditadas(cfg)

    def rechazado(cambio):
        for r in (cliente.post("/api/empleados", headers=h, json=NUEVA | cambio), cliente.put("/api/empleados/E04", headers=h, json=cuerpo | cambio)):
            mensaje = _error(r, 422)
            yield mensaje, {c.split(".")[0] for c in r.json()["error"].get("campos", {})}

    usa, entra = (lambda i, d=None: {"id": i, "detalle": d}), (lambda i, n="Edición": {"id": i, "nivel": n})
    for campo, valores in {
            "nombre": ("ab", "x" * 81, "    ", "Uno\nDos", "Uno\u202eDos", None), "cargo": ("a", "x" * 81, "Uno\nDos"), "area": ("Otra", None),
            "desde": (1949, anio + 2), "externo": (None,), "horas_semana": (0, 61),
            "responsabilidades": (["ab"], ["x" * 201], ["Uno\nDos"], ["Una tarea"] * 21, None),
            "herramientas": ([usa(1, "x" * 121)], [usa(1, "Uno\nDos")], [usa(i) for i in range(1, 42)], [{"id": 1}], [usa(1) | {"nombre": "Moto"}]),
            "accesos": ([entra(1, "Otro")], [entra(i) for i in range(1, 42)], [{"id": 1}]), "otro": (1,)}.items():
        for valor in valores:
            for _, campos in rechazado({campo: valor}):
                assert campos == {campo}, (campo, valor)
    for repetida in ({"herramientas": [usa(1), usa(1, "Otra vez")]}, {"accesos": [entra(1), entra(1, "Consulta")]}):
        assert {m for m, _ in rechazado(repetida)} == {"No repita la misma herramienta."}
    for campo in cuerpo:  # todos obligatorios, aunque valgan null
        assert cliente.put("/api/empleados/E04", headers=h, json={k: v for k, v in cuerpo.items() if k != campo}).status_code == 422, campo
    assert _error(cliente.put("/api/empleados/E98", headers=h, json=cuerpo), 404) == "Persona no encontrada."
    assert _error(cliente.put("/api/empleados/E04", headers=h, json=cuerpo | {"version": "otra"}), 409) == CONFLICTO
    assert _leer(cliente, "/api/empleados") == antes and _cuerpo(cliente, "E04") == cuerpo and _auditadas(cfg) == eventos
    # Los límites exactos sí se aceptan.
    justos = {"nombre": "x" * 80, "cargo": "ab", "desde": 1950, "horas_semana": 60, "responsabilidades": ["abc", "x" * 200] * 10,
              "herramientas": [usa(1, "x" * 120)]}
    assert cliente.post("/api/empleados", headers=h, json=NUEVA | justos).status_code == 201


def test_el_anio_actual_es_el_de_bogota(cliente, monkeypatch):
    from app.api import listas

    h = entrar(cliente, "gerente1")
    monkeypatch.setattr(listas, "_reloj", lambda: datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc))  # 31 de diciembre, 8 p. m. en Bogotá
    assert cliente.post("/api/empleados", headers=h, json=NUEVA | {"desde": 2027}).status_code == 422
    assert cliente.post("/api/empleados", headers=h, json=NUEVA | {"desde": 2026}).status_code == 201 and _lista(cliente)["E10"]["anios"] == 0


# ---------- Áreas, herramientas y proceso ----------

def _etapa(c, etapa):
    return next(e for e in _leer(c, "/api/proceso") if e["etapa"] == etapa)


def _cuerpo_etapa(c, etapa, **cambios):
    e = _etapa(c, etapa)
    return {"nombre": e["nombre"], "participa_cliente": e["participa_cliente"], "version": e["version"],
            "responsables": [{"id": r["id"], "via_grupo": r["via_grupo"]} for r in e["responsables"]]} | cambios


def test_areas(cliente):
    h = entrar(cliente, "gerente1")
    areas = _leer(cliente, "/api/areas")
    assert [(a["area"], a["personas"]) for a in areas] == [
        ("Administración", 1), ("Comercial", 4), ("Gerencia", 1), ("Mercadeo", 1), ("Operaciones", 2)]
    r = cliente.put("/api/areas/Administración", headers=h, json={"responsabilidad": " Facturación y cartera. "})
    assert r.status_code == 200 and r.json() == {"area": "Administración"}
    _guardado(cliente, h, "E08", activo=False)
    assert _leer(cliente, "/api/areas") == [{"area": "Administración", "responsabilidad": "Facturación y cartera.", "personas": 0}, *areas[1:]]
    assert _error(cliente.put("/api/areas/Otra", headers=h, json={"responsabilidad": "Facturación"}), 404) == "Área no encontrada."
    for malo in ({"responsabilidad": "abcd"}, {"responsabilidad": "x" * 301}, {"responsabilidad": "Una cosa\nOtra"}, {},
                 {"responsabilidad": "Facturación", "area": "Otra"}):
        assert cliente.put("/api/areas/Gerencia", headers=h, json=malo).status_code == 422, malo


def test_herramientas(cliente):
    h = entrar(cliente, "gerente1")
    lista = lambda: {x["nombre"]: x for x in _leer(cliente, "/api/herramientas")}
    antes = lista()
    w = antes["WhatsApp Business"]
    assert len(antes) == 23 and set(w) == {"id", "nombre", "tipo", "es_personal", "riesgo", "usan", "acceso"}
    assert (w["id"], w["tipo"], w["es_personal"], w["usan"]) == (8, "Cuenta", 0, []) and antes["Moto"]["es_personal"] is None
    assert w["acceso"] == [{"id": "E03", "nombre": "Andrés Muñoz", "activo": 1, "nivel": "Compartido"},
                           {"id": "E05", "nombre": "Jhon Fredy Ospina", "activo": 1, "nivel": "Compartido"},
                           {"id": "E02", "nombre": "Patricia Londoño", "activo": 1, "nivel": "Ocasional"},
                           {"id": "E04", "nombre": "Valentina Ríos", "activo": 1, "nivel": "Compartido"}]
    _guardado(cliente, h, "E07", activo=False)
    assert lista()["Moto"]["usan"] == [{"id": "E07", "nombre": "Kevin Arango", "activo": 0}]
    r = cliente.post("/api/herramientas", headers=h, json={"nombre": " Escáner ", "tipo": "Equipo", "es_personal": None, "riesgo": "  "})
    assert r.status_code == 201 and set(r.json()) == {"id"}
    ruta = f"/api/herramientas/{r.json()['id']}"
    nueva = {"id": r.json()["id"], "nombre": "Escáner", "tipo": "Equipo", "es_personal": None, "riesgo": None, "usan": [], "acceso": []}
    assert lista()["Escáner"] == nueva
    for cambio in ({"tipo": "Software", "es_personal": True, "riesgo": "Es prestado."}, {"tipo": "Software", "es_personal": None, "riesgo": None}):
        r = cliente.put(ruta, headers=h, json=cambio)
        assert r.status_code == 200 and r.json() == {"id": nueva["id"]} and lista()["Escáner"] == nueva | cambio
    assert cliente.put(ruta, headers=h, json=cambio | {"nombre": "Otra"}).status_code == 422
    for nombre in ("moto", "MOTO"):
        assert _error(cliente.post("/api/herramientas", headers=h, json=cambio | {"nombre": nombre}), 409) == "Ya existe la herramienta Moto."
    for malo in ({"nombre": "a"}, {"nombre": "x" * 81}, {"nombre": "Uno\nDos"}, {"nombre": "Otra", "tipo": "Otro"},
                 {"nombre": "Otra", "riesgo": "x" * 301}, {"nombre": "Otra", "riesgo": "Uno\nDos"}):
        assert cliente.post("/api/herramientas", headers=h, json=cambio | malo).status_code == 422, malo
    assert _error(cliente.put("/api/herramientas/999", headers=h, json=cambio), 404) == "Herramienta no encontrada."
    assert len(lista()) == 24


def test_proceso(cliente):
    h = entrar(cliente, "gerente1")
    etapas = _leer(cliente, "/api/proceso")
    assert [e["etapa"] for e in etapas] == list(range(1, 10)) and etapas[0]["responsables"] == [] and etapas[0]["participa_cliente"] == 1
    assert set(etapas[0]) == {"etapa", "nombre", "participa_cliente", "responsables", "version"}
    assert {"id": "E02", "nombre": "Patricia Londoño", "activo": 1, "via_grupo": 0} in etapas[2]["responsables"]
    cambio = _cuerpo_etapa(cliente, 3, nombre=" Se recibe la solicitud ", participa_cliente=True,
                           responsables=[{"id": "E08", "via_grupo": False}, {"id": "E04", "via_grupo": True}])
    r = cliente.put("/api/proceso/3", headers=h, json=cambio)
    e = _etapa(cliente, 3)
    assert r.status_code == 200 and r.json() == {"etapa": 3, "version": e["version"]} and e["version"] != cambio["version"]
    assert (e["nombre"], e["participa_cliente"]) == ("Se recibe la solicitud", 1)
    assert sorted((p["id"], p["via_grupo"]) for p in e["responsables"]) == [("E04", 1), ("E08", 0)]
    r = cliente.put("/api/proceso/8", headers=h, json=_cuerpo_etapa(cliente, 8, responsables=[]))
    assert r.status_code == 200 and _etapa(cliente, 8)["responsables"] == []
    quedan, uno = _leer(cliente, "/api/proceso"), {"id": "E04", "via_grupo": False}
    assert [e for e in quedan if e["etapa"] not in (3, 8)] == [e for e in etapas if e["etapa"] not in (3, 8)]
    for etapa in (0, 10):
        assert _error(cliente.put(f"/api/proceso/{etapa}", headers=h, json=cambio), 404) == "Etapa no encontrada."
    for personas, mensaje in (([uno, uno | {"via_grupo": True}], "No repita la misma persona."), ([uno | {"id": "E98"}], "Esa persona no existe.")):
        assert _error(cliente.put("/api/proceso/3", headers=h, json=_cuerpo_etapa(cliente, 3, responsables=personas)), 422) == mensaje
    for malo in ({"nombre": "ab"}, {"nombre": "x" * 121}, {"nombre": "Uno\nDos"}, {"participa_cliente": None}, {"etapa": 4},
                 {"responsables": [uno | {"id": f"E{i}"} for i in range(10, 51)]}, {"responsables": [{"id": "E04"}]}):
        r = cliente.put("/api/proceso/3", headers=h, json=_cuerpo_etapa(cliente, 3) | malo)
        assert r.status_code == 422 and {c.split(".")[0] for c in r.json()["error"]["campos"]} == {*malo}, malo
    assert _leer(cliente, "/api/proceso") == quedan


def test_un_inactivo_en_una_etapa(cliente):
    h = entrar(cliente, "gerente1")
    _guardado(cliente, h, "E04", activo=False)
    r = cliente.put("/api/proceso/3", headers=h, json=_cuerpo_etapa(cliente, 3, nombre="Se recibe la solicitud"))
    assert r.status_code == 200, r.text
    assert {"id": "E04", "nombre": "Valentina Ríos", "activo": 0, "via_grupo": 0} in _etapa(cliente, 3)["responsables"]
    cuerpo = _cuerpo_etapa(cliente, 8)
    cuerpo["responsables"].append({"id": "E04", "via_grupo": False})
    assert _error(cliente.put("/api/proceso/8", headers=h, json=cuerpo), 422) == "Valentina Ríos está inactivo: elija a otra persona."


def test_dos_ediciones_de_la_misma_etapa(cliente, cfg):
    h = entrar(cliente, "gerente1")
    cuerpo = _cuerpo_etapa(cliente, 3)
    bien, mal = _a_la_vez(cliente, cfg, ("/api/proceso/3", cuerpo | {"nombre": "Uno de los dos"}), ("/api/proceso/3", cuerpo | {"responsables": []}))
    assert (bien.status_code, _error(mal, 409)) == (200, CONFLICTO)
    e = _etapa(cliente, 3)
    assert (e["nombre"] == "Uno de los dos") != (e["responsables"] == [])
    cuerpo = _cuerpo_etapa(cliente, 4)
    _guardado(cliente, h, "E04", nombre="Valentina Ríos Gil")  # renombrar a una responsable no cambia la etapa
    assert cliente.put("/api/proceso/4", headers=h, json=cuerpo | {"nombre": "Otra"}).status_code == 200


def test_una_accion_un_evento_en_equipo(cliente):
    h = entrar(cliente, "gerente1")
    ultimo = _leer(cliente, "/api/auditoria?detalle=true")[0]["id"]

    def evento(metodo, ruta, cuerpo):
        nonlocal ultimo
        r = cliente.request(metodo, ruta, headers=h, json=cuerpo)
        assert r.status_code < 300, r.text
        nuevos = [e for e in _leer(cliente, "/api/auditoria") if e["id"] > ultimo]
        detalle = _leer(cliente, "/api/auditoria?detalle=true")
        if not nuevos:
            assert detalle[0]["id"] == ultimo  # tampoco hubo un UPDATE sin cambios
            return None
        ultimo = detalle[0]["id"]
        e, = nuevos
        assert e["usuario"] == "gerente1"
        return e["accion"], e["tabla"], e["registro_id"], json.loads(e["antes"] or "null"), json.loads(e["despues"] or "null")

    area = {"responsabilidad": "Facturación y cartera."}
    assert evento("PUT", "/api/areas/Administración", area) == (
        "editar_area", "areas", "Administración",
        {"responsabilidad": "Facturación electrónica, cartera, pagos y copias de seguridad."}, area)
    assert evento("PUT", "/api/areas/Administración", area) is None
    datos, otros = {"tipo": "Equipo", "es_personal": False, "riesgo": None}, {"tipo": "Equipo", "es_personal": True, "riesgo": "Es prestado."}
    accion, tabla, hid, antes, despues = evento("POST", "/api/herramientas", {"nombre": "Escáner", **datos})
    assert (accion, tabla, antes, despues) == ("crear_herramienta", "herramientas", None, {"nombre": "Escáner", **datos})
    assert evento("PUT", f"/api/herramientas/{hid}", datos) is None
    assert evento("PUT", f"/api/herramientas/{hid}", otros) == ("editar_herramienta", "herramientas", hid, datos, otros)
    etapa = lambda **cambios: evento("PUT", "/api/proceso/3", _cuerpo_etapa(cliente, 3, **cambios))
    assert etapa() is None
    assert etapa(responsables=_cuerpo_etapa(cliente, 3)["responsables"][::-1]) is None  # el orden no importa
    assert etapa(nombre="Se recibe la solicitud", participa_cliente=True) == (
        "editar_etapa", "etapas_proceso", "3", {"nombre": "Un asesor recibe la solicitud", "participa_cliente": False},
        {"nombre": "Se recibe la solicitud", "participa_cliente": True})
    assert etapa(responsables=[{"id": "E04", "via_grupo": False}]) == ("editar_etapa", "etapas_proceso", "3", {}, {"secciones": "responsables"})
    assert etapa(responsables=[{"id": "E04", "via_grupo": True}], nombre="Se recibe")[3:] == (
        {"nombre": "Se recibe la solicitud"}, {"nombre": "Se recibe", "secciones": "responsables"})


def test_solo_gerencia_en_equipo(cliente, cfg):
    entrar(cliente, "gerente1")
    herramienta = {"tipo": "Equipo", "es_personal": None, "riesgo": "Otro"}
    rutas = [("GET", "/api/empleados", None), ("GET", "/api/empleados/E04", None), ("GET", "/api/areas", None),
             ("GET", "/api/herramientas", None), ("GET", "/api/proceso", None),
             ("POST", "/api/empleados", NUEVA), ("PUT", "/api/empleados/E04", _cuerpo(cliente, "E04", cargo="Otro")),
             ("PUT", "/api/areas/Comercial", {"responsabilidad": "Otra cosa"}), ("POST", "/api/herramientas", {"nombre": "Escáner", **herramienta}),
             ("PUT", "/api/herramientas/20", herramienta), ("PUT", "/api/proceso/3", _cuerpo_etapa(cliente, 3, nombre="Otra"))]
    tablas = ("empleados", "responsabilidades", "empleado_herramientas", "accesos", "areas", "herramientas", "etapas_proceso", "etapa_responsables")
    datos = lambda: [conectar(cfg).execute(f"SELECT * FROM {t} ORDER BY 1, 2").fetchall() for t in tablas]
    antes = datos()
    for metodo, r, cuerpo in rutas[5:]:  # sin el token CSRF
        assert cliente.request(metodo, r, json=cuerpo).status_code == 403, (metodo, r)
    cliente.cookies.clear()
    for metodo, r, cuerpo in rutas:
        assert cliente.request(metodo, r, json=cuerpo).status_code == 401, (metodo, r)
    h = entrar(cliente, "asesor1")
    for metodo, r, cuerpo in rutas:
        assert cliente.request(metodo, r, json=cuerpo, headers=h).status_code == 403, (metodo, r)
    assert datos() == antes
