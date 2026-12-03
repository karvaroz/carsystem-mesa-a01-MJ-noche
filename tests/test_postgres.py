"""Garantías propias de la versión PostgreSQL (ADR-005, ADR-007)."""
from pathlib import Path

import pytest
import threading
import time

from app.db.cargar import cargar
from app.db.conexion import _a_psycopg, conectar, transaccion


def test_marcadores_y_porcentajes():
    assert _a_psycopg("SELECT ? WHERE a LIKE lower(?) || '%'") == "SELECT %s WHERE a LIKE lower(%s) || '%%'"
    assert _a_psycopg("SELECT '¿qué?' , ?") == "SELECT '¿qué?' , %s"  # ? dentro de un literal no es marcador
    assert _a_psycopg("SELECT 'it''s ?', ?") == "SELECT 'it''s ?', %s"


def test_filas_por_nombre_y_posicion(cfg):
    r = conectar(cfg).execute("SELECT 7 AS siete, 'x' AS equis").fetchone()
    assert r[0] == 7 and r["equis"] == "x" and dict(r) == {"siete": 7, "equis": "x"}


def test_tablas_con_rls_y_fuera_de_public(cfg):
    conn = conectar(cfg)
    tablas = conn.execute("SELECT tablename, rowsecurity FROM pg_tables WHERE schemaname = ?", (cfg.db_schema,)).fetchall()
    assert len(tablas) >= 20 and all(t["rowsecurity"] for t in tablas)
    assert not conn.execute("SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'usuarios'").fetchone()


def test_auditoria_solo_insercion(cfg):
    conn = conectar(cfg)
    conn.execute("SELECT registrar_evento(NULL, 'x', 'y', NULL, NULL, NULL)")  # la vía de la API
    for sentencia in ("UPDATE auditoria SET accion = 'w'", "DELETE FROM auditoria"):
        try:
            conn.execute(sentencia)
        except Exception as e:
            assert "solo inserción" in str(e) or "permission denied" in str(e)  # trigger de v3 o permisos de la API
        else:
            raise AssertionError(f"{sentencia} debió fallar")


def test_transaccion_inmediata_serializa_escrituras(cfg):
    """Equivalente a BEGIN IMMEDIATE: un segundo cierre espera a que termine el primero."""
    a, b = conectar(cfg), conectar(cfg)
    orden = []

    def segundo():
        with transaccion(b, inmediata=True):
            orden.append("b")

    with transaccion(a, inmediata=True):
        hilo = threading.Thread(target=segundo)
        hilo.start()
        time.sleep(0.5)
        orden.append("a")
    hilo.join(5)
    assert orden == ["a", "b"]


def test_respaldo_y_restauracion(cliente, cfg, tmp_path, base_vacia):
    from scripts import respaldo
    from tests.conftest import entrar, solicitud

    cliente.post("/api/solicitudes", json=solicitud())  # filas con boolean, timestamptz y llaves de identidad
    copia = respaldo.respaldar(cfg, tmp_path)
    respaldo.restaurar(copia, cfg, base_vacia)
    assert respaldo.conteos(cfg, base_vacia) == respaldo.conteos(cfg)
    origen, destino = conectar(cfg), conectar(cfg, base_vacia)
    consulta = "SELECT solicitud_id, respuesta_automatica, first_message_at, autoriza_seguimiento FROM solicitudes ORDER BY 1"
    assert origen.execute(consulta).fetchall() == destino.execute(consulta).fetchall()
    # La identidad continúa después del mayor valor restaurado.
    nuevo = destino.execute("INSERT INTO conocimiento (pregunta, respuesta) VALUES ('p', 'r') RETURNING conocimiento_id").fetchone()[0]
    assert nuevo > destino.execute("SELECT MAX(conocimiento_id) FROM conocimiento WHERE pregunta <> 'p'").fetchone()[0]
    with pytest.raises(SystemExit):
        respaldo.restaurar(copia, cfg, base_vacia)  # nunca restaura sobre una base que ya tiene carsystem


def test_montos_que_no_caben_se_rechazan(cliente):
    """v3 guarda dinero en integer de 32 bits (ADR-007, P-1 a): 50 M × 50 = 2.500 M se rechaza con 422, sin error 500."""
    from tests.conftest import entrar, solicitud

    h = entrar(cliente, "gerente1")
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 50_000_000}, headers=h).status_code == 200
    r = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 50}])).json()
    h = entrar(cliente, "asesor1")
    rechazo = cliente.post(f"/api/solicitudes/{r['id']}/confirmar", json={"borrador": "Precio especial."}, headers=h)
    assert rechazo.status_code == 422, rechazo.text
    assert "máximo" in rechazo.json()["error"]["mensaje"]


def test_tls_por_defecto_fuera_de_la_maquina(monkeypatch, cfg):
    import dataclasses

    import psycopg

    from app.db import conexion

    vistos = []

    def falso(url, **kw):
        vistos.append(kw.get("sslmode"))
        raise OSError

    with monkeypatch.context() as m:  # se deshace antes de que cfg borre su esquema con la conexión real
        m.setattr(psycopg, "connect", falso)
        for url, esperado in (("postgresql://u:p@aws-0-x.pooler.supabase.com:5432/postgres", "require"),
                              ("postgresql://u:p@db.example.com/postgres?sslmode=verify-full", None),
                              ("postgresql://u:p@127.0.0.1:5432/postgres", None)):
            try:
                conexion.conectar(dataclasses.replace(cfg, database_url=url))
            except OSError:
                pass
            assert vistos.pop() == esperado, url


def test_esquema_invalido(monkeypatch):
    import pytest

    from app.config import cargar_config

    monkeypatch.setenv("DB_SCHEMA", "x$$; DROP TABLE y")
    with pytest.raises(ValueError):
        cargar_config()


def test_restauracion_fallida_no_deja_nada(cfg, tmp_path, base_vacia):
    import json

    from scripts import respaldo

    malo = tmp_path / "malo.json"
    malo.write_text(json.dumps({"tablas": {"productos": [{"sku": "XX-001", "nombre": None}]}}), encoding="utf-8")
    with pytest.raises(Exception):
        respaldo.restaurar(malo, cfg, base_vacia)
    destino = conectar(cfg, base_vacia)
    assert not destino.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'carsystem'").fetchone()


def test_tipos_de_v3_llegan_como_antes_a_la_api(cfg):
    r = conectar(cfg).execute("SELECT true AS b, now() AS t, current_date AS d, 5.25::numeric AS n").fetchone()
    assert r["b"] == 1 and isinstance(r["n"], float)
    assert len(r["t"]) == 20 and r["t"].endswith("Z") and len(r["d"]) == 10


def test_regla_de_la_base_responde_409(cliente):
    """El trigger de v3 impide un precio por debajo del mínimo aunque la API no lo validara."""
    from tests.conftest import entrar

    h = entrar(cliente, "gerente1")
    r = cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 100}, headers=h)
    assert r.status_code == 409 and "mínimo" in r.json()["error"]["mensaje"]


def test_la_api_no_fabrica_filas_de_trigger_en_la_auditoria(cfg):
    """Revisión N6: la API registra eventos con registrar_evento; no puede insertar ni imitar un cambio de fila."""
    conn = conectar(cfg)
    with pytest.raises(Exception, match="no permitida"):
        conn.execute("SELECT registrar_evento(1, 'UPDATE', 'productos', 'FR-101', NULL, NULL)")
    with pytest.raises(Exception, match="permission denied"):
        conn.execute("INSERT INTO auditoria (accion, tabla) VALUES ('UPDATE', 'productos')")


def test_vigencia_de_un_solo_dia(cliente):
    """Revisión N4: una oferta de un día (desde = hasta) se acepta y se ve igual al volver a leerla."""
    from tests.conftest import entrar

    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/reglas-precio", headers=h, json={"tipo": "oferta", "sku": "FR-101", "porcentaje": 5,
                                                          "vigente_desde": "2026-12-24", "vigente_hasta": "2026-12-24"})
    assert r.status_code == 201, r.text
    regla = [x for x in cliente.get("/api/reglas-precio", headers=h).json() if x["id"] == r.json()["id"]][0]
    assert (regla["vigente_desde"], regla["vigente_hasta"]) == ("2026-12-24", "2026-12-24")


def test_margen_minimo_no_se_edita_desde_precios(cliente, cfg):
    """Revisión N5."""
    from tests.conftest import entrar

    rid = conectar(cfg).execute("SELECT regla_id FROM reglas_precio WHERE tipo = 'margen_minimo'").fetchone()[0]
    h = entrar(cliente, "gerente1")
    r = cliente.put(f"/api/reglas-precio/{rid}", headers=h, json={"tipo": "oferta", "porcentaje": 0})
    assert r.status_code == 404


def test_respaldo_anterior_a_v4_se_restaura(cliente, cfg, tmp_path, base_vacia):
    """Revisión N2: el respaldo de Supabase se toma en v3; las columnas que v4 agregó toman su valor por defecto."""
    import json

    from scripts import respaldo
    from tests.conftest import solicitud

    cliente.post("/api/solicitudes", json=solicitud())
    copia = respaldo.respaldar(cfg, tmp_path)
    datos = json.loads(copia.read_text(encoding="utf-8"))
    for f in datos["tablas"]["solicitud_items"]:
        f.pop("origen"), f.pop("regla")  # como si el respaldo fuera de v3
    datos["tablas"].pop("conversaciones_whatsapp", None)
    for f in datos["tablas"]["meta"]:
        if f["clave"] == "version_esquema":
            f["valor"] = "3"
    copia.write_text(json.dumps(datos), encoding="utf-8")
    respaldo.restaurar(copia, cfg, base_vacia)
    destino = conectar(cfg, base_vacia)
    assert destino.execute("SELECT DISTINCT origen FROM solicitud_items").fetchall() == [{"origen": "web"}]
    assert destino.execute("SELECT valor FROM meta WHERE clave = 'version_esquema'").fetchone()[0] == "13"


@pytest.mark.parametrize("origen, destino, version, ok, textos", [
    ({"a": 2, "b": 5}, {"a": 2, "b": 5}, 13, True, ["mismos conteos"]),
    ({"a": 2, "b": 5}, {"a": 2, "b": 6}, 13, False, ["b: 5 en la base, 6 en la copia"]),
    ({"a": 2}, {"a": 2, "c": 0}, 13, False, ["c: no está en la base, 0 en la copia"]),
    ({"a": 2, "b": 5}, {"a": 2, "b": 9}, 7, True, ["b: 4 más (5 → 9)", "migraciones"]),
    ({"a": 2, "b": 5}, {"a": 2, "b": 5, "c": 3}, 7, True, ["c: tabla nueva, 3 filas", "migraciones"]),
    ({"a": 2, "b": 5}, {"a": 2, "b": 5}, 7, True, ["mismos conteos"]),
    ({"a": 2, "b": 5}, {"a": 1, "b": 9}, 7, False, ["a: 2 en la base, 1 en la copia"]),
    ({"a": 2, "b": 0}, {"a": 2}, 7, False, ["b: 0 en la base, no está en la copia"]),
], ids=["igual", "misma_version_fila_de_mas", "misma_version_tabla_de_mas", "anterior_crece", "anterior_tabla_nueva",
        "anterior_sin_cambios", "anterior_pierde_una_fila", "anterior_pierde_una_tabla"])
def test_comparar_conteos_del_respaldo(origen, destino, version, ok, textos):
    from scripts.respaldo import comparar

    bien, lineas = comparar(origen, destino, version, 13)
    assert bien is ok
    assert lineas[0].startswith("OK" if ok else "ERROR")
    assert all(t in "\n".join(lineas) for t in textos)


@pytest.mark.parametrize("version, perder, codigo", [(13, False, 0), (7, False, 0), (7, True, 1)])
def test_probar_respaldo_segun_la_version(cfg, tmp_path, monkeypatch, capsys, version, perder, codigo):
    """Un respaldo de la versión 7 gana al restaurarse las cuatro reglas de v8 y su auditoría: no es un error."""
    from scripts import respaldo

    if version == 7:
        admin = conectar(cfg, cfg.database_url_admin)
        admin.execute("DELETE FROM reglas_precio WHERE tipo = 'volumen' OR porcentaje = 36.99")
        admin.execute("UPDATE meta SET valor = '7' WHERE clave = 'version_esquema'")
        admin.close()
    if perder:
        restaurar = respaldo.restaurar

        def con_perdida(copia, c, url):
            restaurar(copia, c, url)
            destino = conectar(c, url)
            destino.execute("DELETE FROM hist_publicaciones WHERE ctid = (SELECT min(ctid) FROM hist_publicaciones)")
            destino.close()
        monkeypatch.setattr(respaldo, "restaurar", con_perdida)
    monkeypatch.setattr(respaldo, "cargar_config", lambda: cfg)
    monkeypatch.setattr(respaldo, "RAIZ", tmp_path)
    monkeypatch.setattr("sys.argv", ["respaldo", "--probar"])
    assert respaldo.main() == codigo
    salida = capsys.readouterr().out
    if perder:
        assert "ERROR" in salida and "hist_publicaciones: 22 en la base, 21 en la copia" in salida
    elif version == 7:
        assert "OK" in salida and "reglas_precio: 4 más" in salida and "auditoria: 4 más" in salida
    else:
        assert "OK, mismos conteos" in salida


RAIZ_REPO = Path(__file__).resolve().parents[1]


def test_bundle_rds_presente():
    # El contenedor verifica el certificado de RDS (sslmode=verify-full) con este bundle de CA públicas.
    bundle = RAIZ_REPO / "certs" / "rds-global-bundle.pem"
    assert bundle.is_file()
    assert "-----BEGIN CERTIFICATE-----" in bundle.read_text(encoding="ascii")


def _capturar_connect(monkeypatch, cfg, url):
    """Reemplaza psycopg.connect por un falso que guarda los kwargs; corta antes de usar la conexión."""
    capturado = {}

    class _Corte(Exception):
        pass

    def falso(conninfo, **kwargs):
        capturado.update(kwargs)
        raise _Corte

    # psycopg.connect es el mismo objeto para toda la prueba: se restituye al salir para no romper la limpieza de cfg.
    with monkeypatch.context() as m:
        m.setattr("app.db.conexion.psycopg.connect", falso)
        m.delenv("PGSSLMODE", raising=False)
        with pytest.raises(_Corte):
            conectar(cfg, url)
    return capturado


def test_conectar_respeta_sslmode_de_la_url(monkeypatch, cfg):
    url = ("postgresql://carsystem_api:x@bd.ejemplo.us-east-2.rds.amazonaws.com:5432/carsystem"
           "?sslmode=verify-full&sslrootcert=/app/certs/rds-global-bundle.pem")
    assert "sslmode" not in _capturar_connect(monkeypatch, cfg, url)  # manda la URL: no se inyecta nada


def test_conectar_exige_tls_fuera_de_local_si_la_url_no_dice(monkeypatch, cfg):
    # Comportamiento actual, documentado: sin sslmode en la URL y con host remoto se inyecta "require".
    url = "postgresql://carsystem_api:x@bd.ejemplo.us-east-2.rds.amazonaws.com:5432/carsystem"
    assert _capturar_connect(monkeypatch, cfg, url)["sslmode"] == "require"
