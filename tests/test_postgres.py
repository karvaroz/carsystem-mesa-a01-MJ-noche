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
    assert destino.execute("SELECT valor FROM meta WHERE clave = 'version_esquema'").fetchone()[0] == "14"


def test_las_migraciones_van_seguidas_hasta_la_version():
    """Un número que falta no se aplicaría nunca: preparar_base solo aplica los mayores que la versión de la base."""
    from app.db.conexion import MIGRACIONES, RAIZ_DB, VERSION

    assert [n for n, _ in MIGRACIONES] == list(range(4, VERSION + 1))
    assert [a for _, a in MIGRACIONES] == [RAIZ_DB / "migraciones" / f"v{n}.sql" for n in range(4, VERSION + 1)]
    assert {a for _, a in MIGRACIONES} == set((RAIZ_DB / "migraciones").glob("*.sql"))  # ningún archivo queda sin aplicar
    for n, archivo in MIGRACIONES:
        assert f"VALUES ('version_esquema', '{n}')" in archivo.read_text(encoding="utf-8")


def base_en(monkeypatch, cfg, url, version):
    """Una base real de esa versión, hecha solo con sus migraciones (no una de hoy a la que se le quitan cosas)."""
    from app.db import conexion

    conn = conectar(cfg, url)
    with monkeypatch.context() as m:
        m.setattr(conexion, "MIGRACIONES", [x for x in conexion.MIGRACIONES if x[0] <= version])
        assert conexion.preparar_base(conn) is True
    assert conexion.version_esquema(conn) == version
    return conn


COLUMNAS = ["volumen", "productos", "pqr", "festivos", "equipo", "diagnostico", "pedidos", "nombres"]  # las de la consulta y las de la tabla, en este orden


def consulta_de_la_guia(conn) -> tuple:
    """La consulta del paso 1 de «Publicar el pedido web» (docs/despliegue-operacion.md), tal como la copia el dueño."""
    from app.config import RAIZ

    guia = (RAIZ / "docs" / "despliegue-operacion.md").read_text(encoding="utf-8").split("## Publicar el pedido web")[1]
    fin = guia.index("AS nombres;")
    conn.execute("SET search_path TO public")  # la función `consulta` de la guía no fija esquema
    f = conn.execute(guia[guia.rindex("```sql", 0, fin) + 6:guia.index(";", fin)]).fetchone()
    conn.execute("SET search_path TO carsystem, pg_temp")
    assert list(f) == COLUMNAS
    return tuple(bool(v) if isinstance(v, int) else v for v in f.values())


COMPLETA = (True, True, "carsystem.pqr", True, True, True, "carsystem.pedidos", True)


def la_guia_dice(conn) -> str | None:
    """«Qué hacer» en la fila de la tabla del paso 1 que coincide con la base. None: ninguna, y la guía manda detenerse."""
    from app.config import RAIZ
    from app.db.conexion import version_esquema

    guia = (RAIZ / "docs" / "despliegue-operacion.md").read_text(encoding="utf-8").split("## Publicar el pedido web")[1].split("\n2. **Respaldo.**")[0]
    tabla = [[celda.strip(" `") for celda in linea.strip().strip("|").split("|")] for linea in guia.splitlines() if linea.startswith("   |")]
    assert tabla[0] == ["Versión", *COLUMNAS, "Qué hacer"] and len(tabla) == 10
    assert "**Con cualquier otra combinación, deténgase y pregunte.**" in guia
    version = version_esquema(conn)
    leido = ["Menor que 8" if version < 8 else str(version), *map(str, consulta_de_la_guia(conn))]
    return next((fila[-1] for fila in tabla[2:] if fila[:-1] == leido), None)


def productos_de_v9(conn) -> tuple:
    """Los dos permisos y los triggers de la v9 de Productos: una base en 14 sin ellos no podría editar productos."""
    return tuple(conn.execute(
        "SELECT has_column_privilege('carsystem_api', 'carsystem.proveedores', 'nombre', 'INSERT') AS a,"
        " has_table_privilege('carsystem_api', 'carsystem.compatibilidades', 'DELETE') AS b, (SELECT COUNT(*) FROM pg_trigger"
        " WHERE tgname = 'auditar' AND tgrelid IN ('carsystem.proveedores'::regclass, 'carsystem.compatibilidades'::regclass)) AS c"
    ).fetchone().values())


def listas_de_v11(conn) -> tuple:
    """Cambiar el nombre de un proveedor (no la fila entera), los tres permisos de festivos y su trigger de auditoría."""
    return tuple(conn.execute(
        "SELECT has_column_privilege('carsystem_api', 'carsystem.proveedores', 'nombre', 'UPDATE') AS a,"
        " has_column_privilege('carsystem_api', 'carsystem.proveedores', 'proveedor_id', 'UPDATE') AS b,"
        " has_table_privilege('carsystem_api', 'carsystem.festivos', 'INSERT') AS c,"
        " has_table_privilege('carsystem_api', 'carsystem.festivos', 'UPDATE') AS d,"
        " has_table_privilege('carsystem_api', 'carsystem.festivos', 'DELETE') AS e, (SELECT COUNT(*) FROM pg_trigger"
        " WHERE tgname = 'auditar' AND tgrelid = 'carsystem.festivos'::regclass) AS f").fetchone().values())


def equipo_de_v12(conn) -> tuple | None:
    """Permisos de Equipo y Proceso y sus triggers (nunca en empleados). None: la base no tiene la columna empleados.activo."""
    if conn.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'empleados' AND column_name = 'activo'").fetchone() is None:
        return None
    tabla = lambda t, p: conn.execute("SELECT has_table_privilege('carsystem_api', ?, ?)", (f"carsystem.{t}", p)).fetchone()[0]
    columna = lambda t, c, p: conn.execute("SELECT has_column_privilege('carsystem_api', ?, ?, ?)", (f"carsystem.{t}", c, p)).fetchone()[0]
    return (
        tabla("empleados", "INSERT"), columna("empleados", "activo", "UPDATE"), columna("empleados", "empleado_id", "UPDATE"), tabla("empleados", "DELETE"),
        [(tabla(t, "INSERT"), tabla(t, "DELETE"), tabla(t, "UPDATE")) for t in ("accesos", "empleado_herramientas", "etapa_responsables", "responsabilidades")],
        columna("areas", "responsabilidad", "UPDATE"), columna("etapas_proceso", "nombre", "UPDATE"),
        columna("herramientas", "riesgo", "UPDATE"), columna("herramientas", "nombre", "UPDATE"),
        [f[0] for f in conn.execute("SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE g.tgname = 'auditar' AND c.relname = ANY("
                                    "ARRAY['areas', 'empleados', 'herramientas', 'etapas_proceso', 'accesos', 'empleado_herramientas',"
                                    " 'etapa_responsables', 'responsabilidades']) ORDER BY 1").fetchall()])


EQUIPO = (1, 1, 0, 0, [(1, 1, 0)] * 4, 1, 1, 1, 0, ["areas", "etapas_proceso", "herramientas"])


def diagnostico_de_v13(conn) -> tuple | None:
    """Las tres columnas y su permiso, la restricción, ningún trigger, los 46 problemas pendientes y el histórico de solo lectura.
    None: la base no tiene las columnas."""
    if conn.execute("SELECT 1 FROM information_schema.columns WHERE table_name = 'calidad_datos' AND column_name = 'resuelto_en'").fetchone() is None:
        return None
    columna = lambda c: conn.execute("SELECT has_column_privilege('carsystem_api', 'carsystem.calidad_datos', ?, 'UPDATE')", (c,)).fetchone()[0]
    return (
        [columna(c) for c in ("resuelto_en", "resuelto_por", "nota_resolucion", "detalle", "regla")],
        conn.execute("SELECT has_table_privilege('carsystem_api', 'carsystem.calidad_datos', 'INSERT, DELETE')").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM pg_constraint WHERE conname = 'calidad_resuelta' AND conrelid = 'carsystem.calidad_datos'::regclass").fetchone()[0],
        conn.execute("SELECT COUNT(*) FROM pg_trigger WHERE tgrelid = 'carsystem.calidad_datos'::regclass AND NOT tgisinternal").fetchone()[0],
        tuple(conn.execute("SELECT COUNT(*) AS n, COUNT(resuelto_en) AS r FROM calidad_datos").fetchone().values()),
        [tuple(f.values()) for f in conn.execute(
            "SELECT has_table_privilege('carsystem_api', 'carsystem.' || t, 'SELECT') AS lee, has_any_column_privilege('carsystem_api',"
            " 'carsystem.' || t, 'INSERT, UPDATE') AS escribe, has_table_privilege('carsystem_api', 'carsystem.' || t, 'DELETE') AS borra"
            " FROM unnest(ARRAY['hist_pqr', 'hist_publicaciones', 'prompts', 'testimonios']) AS t").fetchall()])


DIAGNOSTICO = ([1, 1, 1, 0, 0], 0, 1, 0, (46, 0), [(1, 0, 0)] * 4)


def esperar_las_reglas_recien_sembradas(conn) -> None:
    """Una regla de precio rige desde el now() en que se sembró. En WSL el reloj retrocede unas décimas cada tanto: justo después de
    migrar, la regla puede quedar por un instante en el futuro y precio_minimo no la ve."""
    for _ in range(100):
        if conn.execute("SELECT 1 FROM reglas_precio WHERE vigente_desde > clock_timestamp()").fetchone() is None:
            return
        time.sleep(0.05)
    raise AssertionError("las reglas sembradas siguen en el futuro después de 5 segundos")


def efectos_de_v8_a_v14(conn) -> None:
    from app.db.conexion import version_esquema

    assert version_esquema(conn) == 14
    tramos = conn.execute("SELECT subtotal_minimo_cop, porcentaje FROM reglas_precio WHERE tipo = 'volumen' AND activo ORDER BY 1").fetchall()
    assert [tuple(t.values()) for t in tramos] == [(500_000, 1), (1_000_000, 2), (2_000_000, 3)]
    assert conn.execute("SELECT COUNT(*) FROM reglas_precio WHERE tipo = 'margen_minimo' AND porcentaje = 36.99").fetchone()[0] == 1
    esperar_las_reglas_recien_sembradas(conn)
    assert conn.execute("SELECT precio_minimo('EL-401')").fetchone()[0] == 379_463  # 27 % del precio, en la base
    assert conn.execute("SELECT 1 FROM pg_indexes WHERE indexname = 'reglas_precio_tramo_activo'").fetchone()
    assert conn.execute("SELECT saldo, reservado, disponible FROM disponible_actual WHERE sku = 'FR-101'").fetchone() == {
        "saldo": 12, "reservado": 0, "disponible": 12}
    assert conn.execute("SELECT has_table_privilege('carsystem_api', 'carsystem.disponible_actual', 'SELECT')").fetchone()[0]
    for tabla in ("pedidos", "pqr"):  # RLS con su política, sin DELETE y sin fn_auditar: guardan datos personales (Ley 1581)
        assert conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0] == 0
        permisos = conn.execute("SELECT privilege_type FROM information_schema.role_table_grants WHERE grantee = 'carsystem_api'"
                                " AND table_name = ? ORDER BY 1", (tabla,)).fetchall()
        assert [p[0] for p in permisos] == ["INSERT", "SELECT", "UPDATE"], tabla
        assert conn.execute("SELECT relrowsecurity FROM pg_class WHERE oid = ?::regclass", (f"carsystem.{tabla}",)).fetchone()[0], tabla
        politica = conn.execute("SELECT policyname, roles::text, cmd, qual, with_check FROM pg_policies WHERE tablename = ?", (tabla,)).fetchall()
        assert [tuple(p.values()) for p in politica] == [("api", "{carsystem_api}", "ALL", "true", "true")], tabla
        assert conn.execute("SELECT 1 FROM pg_trigger WHERE tgrelid = ?::regclass AND NOT tgisinternal", (f"carsystem.{tabla}",)).fetchone() is None
    nombres = conn.execute("SELECT data_type, is_nullable FROM information_schema.columns WHERE table_name = 'pedidos'"
                           " AND column_name = 'nombres_productos'").fetchone()
    assert nombres and tuple(nombres.values()) == ("jsonb", "NO")  # BR-21
    reglas_pqr = {f[0] for f in conn.execute("SELECT conname FROM pg_constraint WHERE conrelid = 'carsystem.pqr'::regclass").fetchall()}
    assert {"pqr_hist_unica", "pqr_cierre_completo"} <= reglas_pqr
    assert conn.execute("SELECT COUNT(*) FROM hist_pqr").fetchone()[0] == 10
    assert productos_de_v9(conn) == (1, 1, 2) and listas_de_v11(conn) == (1, 0, 1, 1, 1, 1) and equipo_de_v12(conn) == EQUIPO
    assert diagnostico_de_v13(conn) == DIAGNOSTICO
    assert tuple(conn.execute("SELECT COUNT(*) AS n, bool_and(activo) AS todos FROM empleados").fetchone().values()) == (9, 1)
    assert conn.execute("SELECT nombre FROM festivos WHERE fecha = '2026-12-08'").fetchone()[0] == "Inmaculada Concepción"


@pytest.mark.parametrize("version", [6, 7, 8, 9, 10, 11, 12, 13])
def test_una_base_anterior_recibe_lo_que_falta_en_orden(cfg, base_vacia, monkeypatch, version):
    from app.db.conexion import preparar_base

    conn = base_en(monkeypatch, cfg, base_vacia, version)
    tabla = lambda: conn.execute("SELECT 1 FROM information_schema.tables WHERE table_name = 'pedidos'").fetchone()
    volumen = lambda: conn.execute("SELECT 1 FROM information_schema.columns WHERE column_name = 'subtotal_minimo_cop'").fetchone()
    assert tabla() is None and (volumen() is None) == (version < 8) and productos_de_v9(conn) == ((1, 1, 2) if version >= 9 else (0, 0, 0))
    assert listas_de_v11(conn) == ((1, 0, 1, 1, 1, 1) if version >= 11 else (0, 0, 0, 0, 0, 0))
    assert consulta_de_la_guia(conn) == (version >= 8, version >= 9, "carsystem.pqr" if version >= 10 else None, version >= 11, version >= 12, version >= 13, None, False)
    assert equipo_de_v12(conn) == (EQUIPO if version >= 12 else None) and diagnostico_de_v13(conn) == (DIAGNOSTICO if version >= 13 else None)
    assert la_guia_dice(conn).startswith("Siga")
    assert preparar_base(conn) is False
    efectos_de_v8_a_v14(conn)
    reglas = conn.execute("SELECT COUNT(*) FROM reglas_precio").fetchone()[0]
    assert preparar_base(conn) is False  # repetirlo no cambia nada
    efectos_de_v8_a_v14(conn)
    assert conn.execute("SELECT COUNT(*) FROM reglas_precio").fetchone()[0] == reglas
    assert consulta_de_la_guia(conn) == COMPLETA and la_guia_dice(conn).startswith("Las migraciones ya se aplicaron")


@pytest.mark.parametrize("cargar_antes", [False, True])
@pytest.mark.parametrize("base, dice, nombres", [(8, "9", False), (8, "10", False), (9, "10", False), (10, "11", False), (10, "11", True), (11, "12", True), (12, "13", True)])
def test_una_base_de_desarrollo_de_la_rama_se_reconoce_y_se_crea_de_nuevo(cfg, base_vacia, monkeypatch, base, dice, nombres, cargar_antes):
    """El pedido web se llamó de v9 a v13 mientras se desarrolló, y al principio su tabla no tenía nombres_productos. (8, "9"): pedidos
    sin los permisos de Productos ni PQR; (8, "10"): la misma después de otro `cargar` de la rama; (9, "10"): pedidos con Productos y sin
    PQR; (10, "11"): pedidos sin Proveedores y festivos, con la columna o sin ella;
    (11, "12"): pedidos sin Equipo y Proceso; (12, "13"): pedidos sin Diagnóstico. Ninguna se arregla con `cargar`: CREATE TABLE IF NOT
    EXISTS no agrega la columna, y las migraciones con un número que la base ya pasó no se aplican."""
    from app.db.conexion import RAIZ_DB, preparar_base, version_esquema

    hoy = (RAIZ_DB / "migraciones" / "v14.sql").read_text(encoding="utf-8")
    vieja = hoy if nombres else "".join(linea for linea in hoy.splitlines(keepends=True) if "nombres_productos" not in linea)
    assert vieja.count("\n") == hoy.count("\n") - (not nombres)
    conn = base_en(monkeypatch, cfg, base_vacia, base)
    conn.executescript(vieja.replace("'14'", f"'{dice}'"))
    assert version_esquema(conn) == int(dice)
    assert consulta_de_la_guia(conn) == (True, base >= 9, "carsystem.pqr" if base >= 10 else None, base >= 11, base >= 12, False, "carsystem.pedidos", nombres)
    assert la_guia_dice(conn) is None
    if cargar_antes:  # quien no leyó la guía: queda en 14 con algo menos, y la guía también manda detenerse
        preparar_base(conn)
        assert version_esquema(conn) == 14 and consulta_de_la_guia(conn) != COMPLETA and la_guia_dice(conn) is None
        assert consulta_de_la_guia(conn)[6:] == ("carsystem.pedidos", nombres)
    conn.execute("DROP SCHEMA carsystem CASCADE")  # el remedio de la guía, solo en desarrollo
    assert preparar_base(conn) is True
    efectos_de_v8_a_v14(conn)
    assert consulta_de_la_guia(conn) == COMPLETA and la_guia_dice(conn).startswith("Las migraciones ya se aplicaron")


def test_la_guia_manda_crear_de_nuevo_solo_las_bases_de_desarrollo():
    from app.config import RAIZ

    paso = (RAIZ / "docs" / "despliegue-operacion.md").read_text(encoding="utf-8").split("## Publicar el pedido web")[1].split("\n2. **Respaldo.**")[0]
    assert "**Si es la de producción, deténgase y pregunte:** nunca la cree de nuevo" in paso and "créela de nuevo" in paso
    assert paso.index("Primero mire a qué servidor apunta `DATABASE_URL_ADMIN`") < paso.index("créela de nuevo") and "127.0.0.1" in paso
    assert "**Si es Supabase, cualquier otro servidor, o tiene datos que alguien usa, no la borre:**" in paso
    assert "consulta < db/migraciones" not in paso and "python -m app.db.cargar\n" not in paso  # nada que ejecutar a mano
    comprobar = (RAIZ / "docs" / "despliegue-operacion.md").read_text(encoding="utf-8").split("## Publicar el pedido web")[1].split("\n3. **Migraciones")[1].split("\n4. **Terraform")[0]
    assert "nombres_productos" in comprobar


@pytest.mark.parametrize("version", [6, 7, 8, 9, 10, 11, 12, 13])
def test_un_respaldo_anterior_a_los_pedidos_se_restaura_con_lo_que_falta(cfg, base_vacia, tmp_path, monkeypatch, version):
    import dataclasses

    from scripts import respaldo

    base_en(monkeypatch, cfg, base_vacia, version).close()
    origen = dataclasses.replace(cfg, database_url=base_vacia, database_url_admin=base_vacia)
    copia, antes = respaldo.respaldar(origen, tmp_path), respaldo.conteos(origen)
    conn = conectar(cfg, base_vacia)
    conn.execute("DROP SCHEMA carsystem CASCADE")
    conn.close()
    respaldo.restaurar(copia, cfg, base_vacia)
    efectos_de_v8_a_v14(conectar(cfg, base_vacia))
    bien, lineas = respaldo.comparar(antes, respaldo.conteos(cfg, base_vacia), version)
    assert bien and "  pedidos: tabla nueva, 0 filas" in lineas, lineas
    assert ("  pqr: tabla nueva, 0 filas" in lineas) == (version < 10), lineas


def test_respaldo_con_pedidos_y_tramos(cliente, cfg, tmp_path, base_vacia):
    """Lo apartado, el total aceptado y un tramo editado quedan iguales en la copia, y la copia admite datos nuevos."""
    from app.reglas import precio
    from scripts import respaldo
    from tests.conftest import entrar, solicitud

    conn = conectar(cfg)
    conn.execute("UPDATE reglas_precio SET porcentaje = 2.5 WHERE subtotal_minimo_cop = 500000")
    cot = cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "FR-101", "cantidad": 4}])).json()
    datos = {"entrega": "domicilio", "telefono": "3001112233", "municipio": "Bello", "direccion": "Calle 10 # 20-30",
             "notas": "Portería", "total_esperado": cot["precio_total"], "acepta_datos": True}
    token = {"X-Cotizacion-Token": cot["pedido_url"].split("#")[1]}
    assert cliente.post("/api/pedido", headers=token, json=datos).status_code == 201
    h = entrar(cliente, "asesor1")
    assert cliente.post(f"/api/solicitudes/{cot['id']}/pedido/confirmar", headers=h).status_code == 200
    copia = respaldo.respaldar(cfg, tmp_path)
    respaldo.restaurar(copia, cfg, base_vacia)
    assert respaldo.comparar(respaldo.conteos(cfg), respaldo.conteos(cfg, base_vacia), 14) == (True, ["OK, mismos conteos"])
    destino = conectar(cfg, base_vacia)
    for consulta in ("SELECT * FROM pedidos", "SELECT * FROM disponible_actual ORDER BY sku", "SELECT * FROM solicitud_items ORDER BY item_id",
                     "SELECT * FROM reglas_precio ORDER BY regla_id"):
        assert destino.execute(consulta).fetchall() == conn.execute(consulta).fetchall(), consulta
    assert destino.execute("SELECT reservado FROM disponible_actual WHERE sku = 'FR-101'").fetchone()[0] == 4
    assert precio.tramo_volumen(destino, 600_000) == 2.5
    destino.execute("INSERT INTO reglas_precio (tipo, porcentaje, subtotal_minimo_cop) VALUES ('volumen', 4, 5000000)")  # sin chocar ids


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


@pytest.mark.parametrize("version, perder, codigo", [(14, False, 0), (7, False, 0), (7, True, 1)])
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
