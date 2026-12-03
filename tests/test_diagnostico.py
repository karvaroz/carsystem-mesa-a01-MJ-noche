"""Problemas de datos, entrevistas, publicaciones e instrucciones de la IA, para gerencia (DESIGN-TABLAS-01, parte 4)."""
import json
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.db.conexion import conectar, transaccion
from tests.conftest import entrar
from tests.test_equipo import _auditadas, _error, _leer
from tests.test_productos import _esperar_bloqueo

NOTA = "Se corrigió en la hoja."


def test_permisos_de_diagnostico(cfg):  # SR-TAB-02
    admin = conectar(cfg, cfg.database_url_admin)
    uid = admin.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol) VALUES ('g', 'x', 'gerencia') RETURNING usuario_id").fetchone()[0]
    conn = conectar(cfg)  # rol carsystem_api
    assert len(conn.execute("UPDATE calidad_datos SET resuelto_en = now(), resuelto_por = ?, nota_resolucion = ? WHERE calidad_id = 1 RETURNING 1",
                            (uid, NOTA)).fetchall()) == 1
    prohibidas = ["INSERT INTO calidad_datos (regla, tabla, detalle) VALUES ('D-1', 'clientes', 'Otro')", "DELETE FROM calidad_datos"]
    prohibidas += [f"UPDATE calidad_datos SET {c} = {c}" for c in ("regla", "tabla", "registro_id", "detalle", "creado_en")]
    for tabla, columna in (("testimonios", "tema"), ("hist_publicaciones", "texto"), ("hist_pqr", "descripcion"), ("prompts", "texto")):
        prohibidas += [f"UPDATE {tabla} SET {columna} = 'Otro'", f"INSERT INTO {tabla} ({columna}) VALUES ('Otro')", f"DELETE FROM {tabla}"]
        assert conn.execute("SELECT has_any_column_privilege(?, 'UPDATE') OR has_any_column_privilege(?, 'INSERT')", (tabla, tabla)).fetchone()[0] == 0
    for consulta in prohibidas:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(consulta)


def test_una_resolucion_esta_completa_o_no_esta(cfg):
    admin = conectar(cfg, cfg.database_url_admin)
    uid = admin.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol) VALUES ('g', 'x', 'gerencia') RETURNING usuario_id").fetchone()[0]
    poner = lambda *v: admin.execute("UPDATE calidad_datos SET resuelto_en = ?, resuelto_por = ?, nota_resolucion = ? WHERE calidad_id = 1", v)
    fecha = "2026-12-03T12:00:00Z"
    for valores in ((None, None, NOTA), (fecha, None, None), (None, uid, None), (fecha, uid, None), (fecha, None, NOTA), (None, uid, NOTA),
                    (fecha, uid, "Cuat"), (fecha, uid, "x" * 301)):
        with pytest.raises(psycopg.errors.CheckViolation):
            poner(*valores)
    for valores in ((fecha, uid, "Cinco"), (fecha, uid, "x" * 300), (None, None, None)):
        poner(*valores)


# ---------- Problemas de datos ----------

def _problemas(c):
    return {p["id"]: p for p in _leer(c, "/api/calidad-datos")}


def _resolver(c, h, pid, nota=NOTA):
    return c.patch(f"/api/calidad-datos/{pid}", headers=h, json={"resuelto": True, "nota": nota})


def _deshacer(c, h, pid, nota=NOTA):
    """Con la nota que se ve en pantalla: es la que se va a borrar."""
    return c.patch(f"/api/calidad-datos/{pid}", headers=h, json={"resuelto": False, "nota": nota})


def test_lista_de_problemas(cliente, cfg):
    entrar(cliente, "gerente1")
    lista = _leer(cliente, "/api/calidad-datos")
    assert [p["id"] for p in lista] == list(range(1, 47))
    assert all(p["resuelto_en"] is p["resuelto_por"] is p["nota"] is None for p in lista)
    reglas = [p["regla"] for p in lista]
    assert len(set(reglas)) == 16 and (reglas.count("D-5"), reglas.count("D-6")) == (7, 16)
    assert lista[2] == {"id": 3, "regla": "D-3", "registro": "Santiago Ruiz", "detalle": "Sin ciudad ni zona",
                        "resuelto_en": None, "resuelto_por": None, "nota": None}
    for pid, registro in {44: "Jhon Fredy Ospina", 1: "Camila Pérez", 36: "Descuentos por volumen para talleres", 38: "MO-201 · Filtro de aceite",
                          30: "Promoción frenos, 2/7/2026", 5: "Cotización Q004", 12: "Contacto I0033", 28: "PQR-08", 46: "Correo ventas",
                          4: None}.items():
        assert lista[pid - 1]["registro"] == registro, pid
    # Un registro que ya no existe se lista con su código: nunca desaparece de la lista.
    admin = conectar(cfg, cfg.database_url_admin)
    perdidos = [("clientes", "C999"), ("campanas", "CMP-99"), ("accesos", "E99"), ("conteos_inventario", "XX-999"),
                ("hist_publicaciones", "P99"), ("hist_cotizaciones", "Q999"), ("hist_interacciones", "I9999")]
    admin.executemany("INSERT INTO calidad_datos (regla, tabla, registro_id, detalle) VALUES ('D-99', ?, ?, 'Otro')", perdidos)
    admin.execute("UPDATE hist_publicaciones SET tema = NULL WHERE post_id = 'P01'")
    lista = _leer(cliente, "/api/calidad-datos")
    assert [p["registro"] for p in lista[46:]] == [codigo for _, codigo in perdidos] and lista[29]["registro"] == "P01"


def test_resolver_y_deshacer(cliente):  # CA-12
    h = entrar(cliente, "gerente1")
    antes = _problemas(cliente)
    r = _resolver(cliente, h, 44, f"  {NOTA} ")
    assert r.status_code == 200 and r.json() == {"id": 44}
    despues = _problemas(cliente)
    fecha = despues[44]["resuelto_en"]
    assert fecha and fecha.endswith("Z")
    assert despues == antes | {44: antes[44] | {"resuelto_en": fecha, "resuelto_por": "gerente1", "nota": NOTA}}
    r = _deshacer(cliente, h, 44)
    assert r.status_code == 200 and r.json() == {"id": 44} and _problemas(cliente) == antes


def test_resolver_dos_veces(cliente, cfg):
    h = entrar(cliente, "gerente1")

    def preparar(nota):
        c = TestClient(cliente.app)  # sesión propia
        encabezados = entrar(c, "gerente1")
        return lambda: (_resolver(c, encabezados, 5, nota), nota)

    listos, conn = [preparar(n) for n in ("Nota de la primera", "Nota de la segunda")], conectar(cfg)
    with ThreadPoolExecutor(2) as hilos:
        with transaccion(conn):  # la prueba retiene la fila hasta que los dos la esperan
            conn.execute("SELECT 1 FROM calidad_datos WHERE calidad_id = 5 FOR UPDATE")
            futuros = [hilos.submit(p) for p in listos]
            _esperar_bloqueo(cfg, esperados=2)
        (bien, nota), (mal, _) = sorted((f.result(30) for f in futuros), key=lambda r: r[0].status_code)
    assert (bien.status_code, _error(mal, 409)) == (200, "Otra persona ya lo marcó como resuelto.")
    assert _problemas(cliente)[5]["nota"] == nota
    eventos = _auditadas(cfg)
    assert _error(_deshacer(cliente, h, 6), 409) == "Este problema ya está pendiente."
    for accion in (_resolver, _deshacer):
        assert _error(accion(cliente, h, 999), 404) == "Problema no encontrado."
    assert _auditadas(cfg) == eventos


def test_deshacer_no_borra_una_nota_que_no_se_vio(cliente, cfg):
    h = entrar(cliente, "gerente1")
    assert _resolver(cliente, h, 5, "Nota vieja").status_code == 200
    assert _deshacer(cliente, h, 5, "Nota vieja").status_code == 200
    assert _resolver(cliente, h, 5, "Nota nueva").status_code == 200
    antes, eventos = _problemas(cliente), _auditadas(cfg)
    assert _error(_deshacer(cliente, h, 5, "Nota vieja"), 409) == "La nota cambió. Léala antes de deshacer."
    assert _problemas(cliente) == antes and _auditadas(cfg) == eventos
    assert _deshacer(cliente, h, 5, "Nota nueva").status_code == 200


def test_validaciones_de_resolucion(cliente, cfg):
    h = entrar(cliente, "gerente1")
    antes, eventos = _problemas(cliente), _auditadas(cfg)
    enviar = lambda cuerpo: cliente.patch("/api/calidad-datos/1", headers=h, json=cuerpo)
    for malo, campo in (({"nota": None}, "nota"), ({"nota": "Cuat"}, "nota"), ({"nota": "  Cuat  "}, "nota"), ({"nota": "x" * 301}, "nota"), ({"nota": "Uno\nDos"}, "nota"),
                        ({"nota": "Uno‮Dos"}, "nota"), ({"resuelto": None}, "resuelto"), ({"detalle": "Otro"}, "detalle")):
        r = enviar({"resuelto": True, "nota": NOTA} | malo)
        assert r.status_code == 422 and set(r.json()["error"]["campos"]) == {campo}, malo
    for cuerpo, campo in (({"resuelto": True}, "nota"), ({"resuelto": False}, "nota"), ({"nota": NOTA}, "resuelto")):
        r = enviar(cuerpo)
        assert r.status_code == 422 and set(r.json()["error"]["campos"]) == {campo}, cuerpo
    assert _problemas(cliente) == antes and _auditadas(cfg) == eventos
    for pid, nota in ((1, "Cinco"), (2, "x" * 300)):  # los límites exactos sí se aceptan
        assert _resolver(cliente, h, pid, nota).status_code == 200


def test_la_auditoria_no_guarda_la_nota(cliente, cfg):  # SR-TAB-03
    h = entrar(cliente, "gerente1")
    detalle = _problemas(cliente)[44]["detalle"]
    ultimo = conectar(cfg).execute("SELECT MAX(auditoria_id) FROM auditoria").fetchone()[0]
    assert _resolver(cliente, h, 44, "Zutano ya usa el celular.").status_code == 200
    assert _deshacer(cliente, h, 44, "Zutano ya usa el celular.").status_code == 200
    todo = conectar(cfg).execute("SELECT auditoria_id, accion, tabla, registro_id, antes, despues FROM auditoria ORDER BY auditoria_id").fetchall()
    for f in todo:
        texto = json.dumps([json.loads(f[c] or "null") for c in ("antes", "despues")], ensure_ascii=False)
        assert "Zutano" not in texto and detalle not in texto and "TEC-01" not in texto
    assert [(f["accion"], f["tabla"], f["registro_id"], json.loads(f["antes"]), json.loads(f["despues"]))
            for f in todo if f["auditoria_id"] > ultimo] == [
        ("resolver_dato", "calidad_datos", "44", {"resuelto": False}, {"regla": "D-14", "resuelto": True}),
        ("reabrir_dato", "calidad_datos", "44", {"resuelto": True}, {"regla": "D-14", "resuelto": False})]


# ---------- Solo lectura ----------

def test_entrevistas(cliente, cfg):
    entrar(cliente, "gerente1")
    lista = _leer(cliente, "/api/testimonios")
    assert len(lista) == 9 and [(t["fecha"], t["id"]) for t in lista] == sorted((t["fecha"], t["id"]) for t in lista)
    assert lista[0] == {"id": "TES-01", "persona": "Hernán Castaño", "cargo": "Gerente general y fundador", "activo": 1, "fecha": "2026-10-20",
                        "tema": "Sabe cuánto vende, pero no cuánto deja de vender ni por qué.", "evidencias": ["COT-01", "VTA-01"]}
    admin = conectar(cfg, cfg.database_url_admin)
    admin.execute("UPDATE empleados SET activo = false WHERE empleado_id = 'E01'")
    admin.execute("UPDATE testimonios SET evidencias_relacionadas = '{}' WHERE testimonio_id = 'TES-01'")
    assert _leer(cliente, "/api/testimonios") == [lista[0] | {"activo": 0, "evidencias": []}, *lista[1:]]


def test_publicaciones(cliente):
    entrar(cliente, "gerente1")
    lista = _leer(cliente, "/api/publicaciones")
    fechas = [p["fecha"] for p in lista]
    assert len(lista) == 22 and fechas == sorted(fechas, reverse=True) and (fechas[0], fechas[-1]) == ("2026-09-28", "2026-07-02")
    campanas = [p["campana"] for p in lista]
    assert sorted(campanas.count(c) for c in set(campanas)) == [3, 4, 15] and None not in campanas
    por_id = {p["id"]: p for p in lista}
    assert por_id["P01"] == {
        "id": "P01", "fecha": "2026-07-02", "red": "Instagram", "formato": "Imagen", "tema": "Promoción frenos",
        "texto": "Temporada de vacaciones: revisa tus frenos antes de viajar. Pastillas Frenotec desde $119.000. Escríbenos.",
        "campana": por_id["P04"]["campana"], "pagada": 1, "alcance": 4856, "interacciones": 165, "clics": 58, "mensajes": 20}
    assert por_id["P13"]["clics"] is None and por_id["P13"]["pagada"] == 0 and campanas.count(por_id["P01"]["campana"]) == 3


def test_instrucciones_en_uso(cliente, monkeypatch, tmp_path):
    """Las mismas que usa la IA, leídas en cada petición: si el archivo cambia, la página no queda atrasada."""
    from app.ia import gemini

    entrar(cliente, "gerente1")
    assert _leer(cliente, "/api/instrucciones-ia") == {"archivo": gemini.PROMPT.name, "texto": gemini.PROMPT.read_text(encoding="utf-8")}
    otro = tmp_path / "borrador_v9.md"
    monkeypatch.setattr(gemini, "PROMPT", otro)
    for texto in ("Responda en español.\n<solicitud>", "Otra versión, corregida."):
        otro.write_text(texto, encoding="utf-8")
        assert _leer(cliente, "/api/instrucciones-ia") == {"archivo": "borrador_v9.md", "texto": texto}


def test_solo_gerencia_en_diagnostico(cliente):  # SR-TAB-01
    entrar(cliente, "gerente1")
    antes, cuerpo = _problemas(cliente), {"resuelto": True, "nota": NOTA}
    rutas = [("GET", "/api/calidad-datos", None), ("GET", "/api/testimonios", None), ("GET", "/api/publicaciones", None),
             ("GET", "/api/instrucciones-ia", None), ("PATCH", "/api/calidad-datos/1", cuerpo)]
    assert cliente.patch("/api/calidad-datos/1", json=cuerpo).status_code == 403  # sin el token CSRF
    cliente.cookies.clear()
    for metodo, r, c in rutas:
        assert cliente.request(metodo, r, json=c).status_code == 401, (metodo, r)
    h = entrar(cliente, "asesor1")
    for metodo, r, c in rutas:
        assert cliente.request(metodo, r, json=c, headers=h).status_code == 403, (metodo, r)
    entrar(cliente, "gerente1")
    assert _problemas(cliente) == antes
