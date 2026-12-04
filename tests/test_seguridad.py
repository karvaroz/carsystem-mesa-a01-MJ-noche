"""Controles de seguridad verificables (threat-model SR-01…SR-15)."""
import pytest
from fastapi import Response

from app.db.conexion import conectar
from app.ia import gemini
from tests.conftest import CONTRASENA, entrar, solicitud


def test_sr01_hash_no_sale_por_api(cliente, cfg):
    h = entrar(cliente, "gerente1")
    r = cliente.get("/api/usuarios", headers=h).json()
    assert all("hash_contrasena" not in u for u in r)
    guardado = conectar(cfg).execute("SELECT hash_contrasena FROM usuarios WHERE usuario = 'asesor1'").fetchone()[0]
    assert guardado.startswith("$2") and CONTRASENA not in guardado


def test_sr02_bloqueo_tras_intentos_fallidos(cliente):
    for _ in range(5):
        assert cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": "mala-contrasena"}).status_code == 401
    # Bloqueado: incluso la contraseña correcta falla, con el mismo mensaje
    r = cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": CONTRASENA})
    assert r.status_code == 401
    assert r.json()["error"]["mensaje"] == "Usuario o contraseña incorrectos."


def test_sr03_asesor_no_cambia_precios_ni_ve_rfm(cliente):
    h = entrar(cliente, "asesor1")
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 1000}, headers=h).status_code == 403
    assert cliente.get("/api/rfm").status_code == 403
    assert cliente.get("/api/usuarios").status_code == 403


def test_sr03_gerencia_cambia_precio_y_queda_auditado(cliente, cfg):
    h = entrar(cliente, "gerente1")
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 130000}, headers=h).status_code == 200
    fila = conectar(cfg).execute("SELECT * FROM auditoria WHERE accion = 'cambiar_precio'").fetchone()
    assert fila["registro_id"] == "FR-101" and "128000" in fila["antes"] and "130000" in fila["despues"]


def test_sin_sesion_401(cliente):
    assert cliente.get("/api/bandeja").status_code == 401


def test_sr04_inyeccion_sql_en_catalogo(cliente):
    todo = cliente.get("/api/catalogo").json()
    r = cliente.get("/api/catalogo", params={"marca": "' OR 1=1 --"})
    assert r.status_code == 200
    assert len(r.json()) < len(todo)  # solo EL-401 (aplica a cualquier marca), no todo el catálogo


def test_sr05_borrador_con_precio_se_descarta():
    assert gemini.validar_salida({"urgencia": "alta", "borrador": "Te lo dejo en $120.000", "datos_faltantes": []}) is None
    assert gemini.validar_salida({"urgencia": "alta", "borrador": "Te damos 90% de descuento", "datos_faltantes": []}) is None
    ok = gemini.validar_salida({"urgencia": "media", "borrador": "Hola, ¿nos confirmas el año?", "datos_faltantes": ["año"]})
    assert ok and ok["urgencia"] == "media"


@pytest.mark.parametrize("borrador", [
    "Estamos confirmando las pastillas para su Mazda 3 2016.",
    "Para su Renault Logan 2015, ¿nos confirma el motor?",
    "Sirve para modelos 2014-2019.",
    "Mil gracias por escribirnos.",
    "La garantía vale 12 meses.",
    "Atendemos a cientos de talleres.",
    "Para su Mazda 3 2016, envíenos una copia de la tarjeta de propiedad.",
])
def test_sr05_borrador_con_anio_del_vehiculo_se_conserva(borrador):
    assert gemini.validar_salida({"urgencia": "alta", "borrador": borrador, "datos_faltantes": []})


@pytest.mark.parametrize("borrador", [
    "Se la dejo en 90 mil.", "Le sale en 90k.", "Le sale en ciento veinte mil.", "Vale 1,2 millones.", "Cuesta un millón.",
    "Le damos 10 por ciento.", "Le queda en 9500.", "Le queda en 128000.", "Le queda en 128.000.", "Le queda en 50 pesos.",
    "128.000COP", "COP128.000,00", "128.000,00", "1.234.000c/u", "-128.000cop", "2000COP", "2000,00", "2000 c/u", "2000mil", "2000k", "Cuesta 500.", "Cuesta 2000.", "Vale 1990.", "Son 8'000.", "Cuesta ochocientos.",
    "128,000", "128 000", "10 porciento", "90 dólares", "90 lucas",
    "USD 2000", "2000 USD", "€2000", "2000/u", "2000 la unidad",
])
def test_sr05_otras_formas_de_escribir_un_precio_se_descartan(borrador):
    assert gemini.validar_salida({"urgencia": "alta", "borrador": borrador, "datos_faltantes": []}) is None


def test_sr08_gemini_no_recibe_correo_ni_telefono():
    entrada = gemini.construir_entrada("Escríbeme a ana@example.com o al 300 123 4567", {"marca": "Mazda"},
                                       [{"sku": "FR-101", "producto": "Pastillas", "cantidad": 1, "motivo": "x"}], [])
    assert "ana@example.com" not in entrada and "300 123 4567" not in entrada


def test_sr07_kpi_sin_datos_personales(cliente):
    cliente.post("/api/solicitudes", json=solicitud(nombre="Nombre Secreto", correo="secreto@example.com"))
    for url in ("/api/kpi", "/api/kpi/solicitudes"):
        texto = cliente.get(url).text
        assert "secreto@example.com" not in texto and "Nombre Secreto" not in texto and "@" not in texto


def test_sr09_auditoria_es_solo_insercion(cliente, cfg):
    conn = conectar(cfg)
    conn.execute("SELECT registrar_evento(NULL, 'x', 'y', NULL, NULL, NULL)")  # la vía de la API
    for sql in ("UPDATE auditoria SET accion = 'otra'", "DELETE FROM auditoria"):
        try:
            conn.execute(sql)
            raise AssertionError("la auditoría no debe admitir " + sql)
        except Exception as e:
            assert "solo inserción" in str(e) or "permission denied" in str(e)  # trigger de v3 o permisos de la API


def test_sr10_limite_de_solicitudes(cliente, cfg):
    for i in range(cfg.limite_solicitudes_10min):
        cliente.post("/api/solicitudes", json=solicitud(correo=f"c{i}@example.com"))
    assert cliente.post("/api/solicitudes", json=solicitud(correo="extra@example.com")).status_code == 429


def test_sr11_csrf_obligatorio(cliente):
    entrar(cliente, "gerente1")
    assert cliente.put("/api/productos/FR-101/precio", json={"precio_cop": 1000}).status_code == 403


def test_sr12_encabezados_de_seguridad(cliente):
    r = cliente.get("/")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_las_respuestas_de_la_api_no_se_guardan_en_cache(cliente, monkeypatch):
    from fastapi.testclient import TestClient
    from app.api import inventario

    def cache(r):
        return r.headers.get_list("cache-control")

    assert cache(cliente.get("/api/bandeja")) == ["no-store"]  # 401
    h = entrar(cliente, "asesor1")
    respuestas = [cliente.get("/api/bandeja"), cliente.get("/api/catalogo"), cliente.get("/api/catalogo/NO-EXISTE"),
                  cliente.get("/api/pedido"), cliente.post("/api/solicitudes", json={}), cliente.get("/api/no-existe"),
                  cliente.post("/api/solicitudes/1/cierre", json={}, headers=h), cliente.get("/api/contacto"),
                  cliente.get("/api/kpi/publico"), cliente.get("/api/marketing")]  # 403: son de gerencia
    h = entrar(cliente, "gerente1")
    respuestas += [cliente.get(f"/api/{r}") for r in ("marketing", "resultados", "margen-minimo", "reglas-precio", "clientes", "kpi/publico")]
    respuestas += [cliente.post("/api/clientes", headers=h, json={
        "nombre": "Cliente Nuevo", "segmento": "Taller", "ciudad": "Bello", "dias_credito": 0, "acepta_ley_1581": True})]
    assert [r.status_code for r in respuestas[-7:]] == [200] * 6 + [201]
    assert all(cache(r) == ["no-store"] for r in respuestas)
    assert "no-store" not in "".join(cache(cliente.get("/")))  # las páginas siguen como estaban

    @cliente.app.get("/api/prueba-cache")
    def con_valor_propio(response: Response):
        response.headers["Cache-Control"] = "max-age=60"
        return {}

    cliente.app.router.routes.insert(0, cliente.app.router.routes.pop())  # antes del montaje de la interfaz
    assert cache(cliente.get("/api/prueba-cache")) == ["max-age=60"]
    monkeypatch.setattr(inventario, "filas", lambda *a: 1 / 0)
    sin_lanzar = TestClient(cliente.app, raise_server_exceptions=False, cookies=dict(cliente.cookies))
    r = sin_lanzar.get("/api/existencias")
    assert r.status_code == 500 and cache(r) == ["no-store"]


def test_errores_sin_trazas(cliente):
    r = cliente.get("/api/catalogo/NO-EXISTE")
    assert r.status_code == 404 and set(r.json()["error"]) == {"codigo", "mensaje"}


def test_sr14_baja_cancela_recordatorios(cliente, cfg):
    from app.auth.seguridad import firmar
    s = cliente.post("/api/solicitudes", json=solicitud()).json()
    conn = conectar(cfg)
    assert conn.execute("SELECT COUNT(*) FROM recordatorios WHERE solicitud_id = ?", (s["id"],)).fetchone()[0] == 2
    assert cliente.post("/api/seguimiento/baja", json={"token": "baja:1.falsa"}).status_code == 400
    assert cliente.post("/api/seguimiento/baja", json={"token": firmar(cfg, f"baja:{s['id']}")}).status_code == 200
    assert conn.execute("SELECT COUNT(*) FROM recordatorios WHERE solicitud_id = ? AND NOT cancelado", (s["id"],)).fetchone()[0] == 0


def test_sin_autorizacion_no_hay_recordatorios(cliente, cfg):
    s = cliente.post("/api/solicitudes", json=solicitud(autoriza_seguimiento=False)).json()
    assert conectar(cfg).execute("SELECT COUNT(*) FROM recordatorios WHERE solicitud_id = ?", (s["id"],)).fetchone()[0] == 0
