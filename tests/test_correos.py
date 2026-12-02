"""Correo del personal, invitaciones, olvido y restablecimiento de contraseña (SR-16) y avisos por Make."""
import sqlite3
from urllib.parse import parse_qs, urlparse

from app.db.conexion import conectar, crear_esquema
from tests.conftest import CONTRASENA, entrar, solicitud


def _token(enlace: str) -> str:
    return parse_qs(urlparse(enlace).query)["token"][0]


def _ultimo(enviados, tipo):
    return [d for t, d in enviados if t == tipo][-1]


def test_migracion_agrega_correo_a_base_antigua(tmp_path):
    db = tmp_path / "vieja.db"
    c = sqlite3.connect(db)
    c.executescript("CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);"
                    "CREATE TABLE usuarios (id INTEGER PRIMARY KEY, usuario TEXT UNIQUE, hash_contrasena TEXT, rol TEXT,"
                    " activo INTEGER DEFAULT 1, intentos_fallidos INTEGER DEFAULT 0, bloqueado_hasta TEXT, creado_en TEXT, actualizado_en TEXT);"
                    "INSERT INTO usuarios (usuario, hash_contrasena, rol) VALUES ('viejo', 'x', 'asesor');")
    c.commit()
    crear_esquema(c)
    columnas = {r[1] for r in c.execute("PRAGMA table_info(usuarios)")}
    assert "correo" in columnas
    assert c.execute("SELECT usuario FROM usuarios").fetchone()[0] == "viejo"  # sin pérdida de datos
    assert c.execute("SELECT valor FROM meta WHERE clave = 'version_esquema'").fetchone()[0] == "2"


def test_solo_gerencia_crea_usuarios(cliente):
    h = entrar(cliente, "asesor1")
    assert cliente.post("/api/usuarios", headers=h, json={"usuario": "nuevo", "rol": "asesor", "correo": "n@example.com"}).status_code == 403


def test_invitacion_sin_contrasena_y_enlace_de_un_solo_uso(cliente, enviados, cfg):
    h = entrar(cliente, "gerente1")
    r = cliente.post("/api/usuarios", headers=h, json={"usuario": "ana.ventas", "rol": "asesor", "correo": "Ana@Example.com"})
    assert r.status_code == 201 and r.json()["invitacion_enviada"] is True
    inv = _ultimo(enviados, "invitacion")
    assert inv["correo"] == "ana@example.com" and inv["enlace"].startswith(cfg.app_url + "/restablecer/?token=")
    assert "contrasena" not in inv
    token = _token(inv["enlace"])
    ok = cliente.post("/api/auth/restablecer", json={"token": token, "contrasena": "nueva-clave-segura"})
    assert ok.status_code == 200
    assert cliente.post("/api/auth/restablecer", json={"token": token, "contrasena": "otra-clave-segura"}).status_code == 400
    cliente.cookies.clear()
    assert cliente.post("/api/auth/login", json={"usuario": "ana.ventas", "contrasena": "nueva-clave-segura"}).status_code == 200
    assert _ultimo(enviados, "contrasena_cambiada")["correo"] == "ana@example.com"


def test_crear_sin_contrasena_ni_correo_y_correo_repetido(cliente):
    h = entrar(cliente, "gerente1")
    assert cliente.post("/api/usuarios", headers=h, json={"usuario": "usr1", "rol": "asesor"}).status_code == 422
    assert cliente.post("/api/usuarios", headers=h, json={"usuario": "usr2", "rol": "asesor", "correo": "dup@example.com"}).status_code == 201
    assert cliente.post("/api/usuarios", headers=h, json={"usuario": "usr3", "rol": "asesor", "correo": "DUP@example.com"}).status_code == 409


def test_bienvenida_no_incluye_la_contrasena(cliente, enviados):
    h = entrar(cliente, "gerente1")
    cliente.post("/api/usuarios", headers=h, json={"usuario": "luis", "rol": "asesor", "correo": "luis@example.com", "contrasena": "clave-de-luis-1"})
    b = _ultimo(enviados, "bienvenida")
    assert b["correo"] == "luis@example.com" and "clave-de-luis-1" not in str(b)


def test_olvide_no_revela_si_el_usuario_existe(cliente, enviados, cfg):
    conectar(cfg).execute("UPDATE usuarios SET correo = 'asesor1@example.com' WHERE usuario = 'asesor1'")
    r1 = cliente.post("/api/auth/olvide", json={"usuario_o_correo": "no-existe"})
    r2 = cliente.post("/api/auth/olvide", json={"usuario_o_correo": "asesor1@example.com"})
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json()
    assert [t for t, _ in enviados].count("restablecer_contrasena") == 1
    # Un segundo pedido en menos de 2 minutos no envía otro correo
    cliente.post("/api/auth/olvide", json={"usuario_o_correo": "asesor1"})
    assert [t for t, _ in enviados].count("restablecer_contrasena") == 1


def test_enlace_vencido_no_sirve_y_el_host_no_cambia_el_enlace(cliente, enviados, cfg):
    conn = conectar(cfg)
    conn.execute("UPDATE usuarios SET correo = 'asesor1@example.com' WHERE usuario = 'asesor1'")
    cliente.post("/api/auth/olvide", json={"usuario_o_correo": "asesor1"}, headers={"Host": "atacante.example"})
    enlace = _ultimo(enviados, "restablecer_contrasena")["enlace"]
    assert enlace.startswith(cfg.app_url) and "atacante" not in enlace  # sin envenenamiento por Host
    conn.execute("UPDATE restablecimientos SET expira_en = '2000-01-01T00:00:00Z'")
    assert cliente.post("/api/auth/restablecer", json={"token": _token(enlace), "contrasena": "nueva-clave-segura"}).status_code == 400


def test_restablecer_cierra_sesiones_abiertas(cliente, enviados, cfg):
    conectar(cfg).execute("UPDATE usuarios SET correo = 'asesor1@example.com' WHERE usuario = 'asesor1'")
    entrar(cliente, "asesor1")
    assert cliente.get("/api/bandeja").status_code == 200
    cliente.post("/api/auth/olvide", json={"usuario_o_correo": "asesor1"})
    token = _token(_ultimo(enviados, "restablecer_contrasena")["enlace"])
    assert cliente.post("/api/auth/restablecer", json={"token": token, "contrasena": "nueva-clave-segura"}).status_code == 200
    assert cliente.get("/api/bandeja").status_code == 401  # la sesión anterior ya no vale


def test_gerencia_restablece_con_enlace_o_temporal(cliente, enviados, cfg):
    h = entrar(cliente, "gerente1")
    uid = conectar(cfg).execute("SELECT id FROM usuarios WHERE usuario = 'asesor1'").fetchone()[0]
    assert cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "enlace"}).status_code == 409  # sin correo
    assert cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "temporal"}).status_code == 422
    r = cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "temporal", "contrasena": "temporal-123456"})
    assert r.status_code == 200
    conn = conectar(cfg)
    assert conn.execute("SELECT COUNT(*) FROM auditoria WHERE accion = 'contrasena_temporal'").fetchone()[0] == 1
    cliente.patch(f"/api/usuarios/{uid}", headers=h, json={"correo": "asesor1@example.com"})
    assert cliente.post(f"/api/usuarios/{uid}/restablecer", headers=h, json={"modo": "enlace"}).json()["enviado"] is True
    assert _ultimo(enviados, "restablecer_contrasena")["correo"] == "asesor1@example.com"
    cliente.cookies.clear()
    assert cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": "temporal-123456"}).status_code == 200
    assert cliente.post("/api/auth/login", json={"usuario": "asesor1", "contrasena": CONTRASENA}).status_code == 401


def test_aviso_a_asesores_con_destinatarios(cliente, enviados, cfg):
    conectar(cfg).execute("UPDATE usuarios SET correo = 'asesor1@example.com' WHERE usuario = 'asesor1'")
    cliente.post("/api/solicitudes", json=solicitud(items=[{"sku": "EL-401", "cantidad": 1}]))
    aviso = _ultimo(enviados, "aviso_asesor")
    assert aviso["destinatarios"] == ["asesor1@example.com"]
    assert aviso["enlace"] == f"{cfg.app_url}/bandeja/"
    assert "correo" not in aviso and "nombre" not in aviso  # sin datos del cliente


def test_enlace_de_baja_usa_app_url(cliente, enviados, cfg):
    cliente.post("/api/solicitudes", json=solicitud(), headers={"Host": "atacante.example"})
    assert _ultimo(enviados, "respuesta")["enlace_baja"].startswith(cfg.app_url + "/baja/?token=")
