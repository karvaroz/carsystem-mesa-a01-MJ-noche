"""Fotos de productos y solicitudes con subida directa a S3 (ADR-008). S3 se reemplaza por un doble en memoria;
las URL las firma boto3 de verdad, con credenciales ficticias."""
import dataclasses
import io
from urllib.parse import parse_qs, urlsplit

import boto3
import psycopg
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from fastapi.testclient import TestClient

from app.config import cargar_config
from app.db.conexion import conectar
from app.integraciones import fotos_s3
from app.main import crear_app
from tests.conftest import entrar, solicitud

JPG = b"\xff\xd8\xff\xe0" + b"0" * 96
BUCKET = "carsystem-imagenes-prueba"


class S3Falso:
    """Solo las operaciones que usa fotos_s3."""

    def __init__(self, real):
        self.generate_presigned_url = real.generate_presigned_url
        self.exceptions = real.exceptions
        self.objetos: dict[str, tuple[bytes, str]] = {}
        self.caido = False
        self.al_copiar = lambda: None

    def _comprobar(self):
        if self.caido:
            raise EndpointConnectionError(endpoint_url="https://s3.invalid")

    def get_object(self, Bucket, Key, Range):
        self._comprobar()
        if Key not in self.objetos:
            raise self.exceptions.NoSuchKey({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        datos, tipo = self.objetos[Key]
        return {"Body": io.BytesIO(datos[:16]), "ContentRange": f"bytes 0-15/{len(datos)}", "ContentType": tipo, "ETag": str(hash(datos))}

    def copy_object(self, Bucket, Key, CopySource, CopySourceIfMatch, MetadataDirective, ContentType):
        self._comprobar()
        self.al_copiar()
        datos, _ = self.objetos[CopySource["Key"]]
        if str(hash(datos)) != CopySourceIfMatch:
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "CopyObject")
        self.objetos[Key] = (datos, ContentType)

    def delete_object(self, Bucket, Key):
        self._comprobar()
        self.objetos.pop(Key, None)


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "prueba")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "prueba")
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    fotos_s3.cliente.cache_clear()
    falso = S3Falso(fotos_s3.cliente("us-east-2"))
    monkeypatch.setattr(fotos_s3, "cliente", lambda region: falso)
    return falso


@pytest.fixture
def c(cliente, cfg, s3):
    """La aplicación con bucket; reutiliza la base y los usuarios de `cliente`."""
    with TestClient(crear_app(dataclasses.replace(cfg, imagenes_bucket=BUCKET), seguimiento_activo=False)) as t:
        yield t


def pedir(c, h, entidad="productos", entidad_id="FR-101", tipo="image/jpeg", n=len(JPG)):
    return c.post("/api/imagenes/subida", headers=h,
                  json={"entidad": entidad, "entidad_id": entidad_id, "tipo_contenido": tipo, "bytes": n})


def llave(url):
    return urlsplit(url).path.lstrip("/")


def subir(c, s3, h, datos=JPG, **k):
    r = pedir(c, h, **k)
    assert r.status_code == 201, r.text
    s3.objetos[llave(r.json()["url"])] = (datos, k.get("tipo", "image/jpeg"))  # lo que hace el navegador
    return r.json()["id"]


def confirmar(c, h, i):
    return c.post(f"/api/imagenes/{i}/confirmar", headers=h)


def test_foto_de_producto_llega_al_catalogo_publico(c, s3):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    publico = lambda: {p["sku"]: p["fotos"] for p in c.get("/api/catalogo").json()}  # noqa: E731
    assert publico()["FR-101"] == []  # pendiente: todavía no se ve
    assert confirmar(c, h, i).status_code == 200
    assert confirmar(c, h, i).status_code == 200  # repetible
    c.cookies.clear()
    fotos = publico()
    assert [f["id"] for f in fotos["FR-101"]] == [i] and fotos["FI-601"] == []
    url = urlsplit(fotos["FR-101"][0]["url"])
    assert f"{url.scheme}://{url.netloc}" == f"https://{BUCKET}.s3.us-east-2.amazonaws.com"
    assert parse_qs(url.query)["X-Amz-Expires"] == ["900"]
    assert list(s3.objetos) == [url.path.lstrip("/")] and url.path.startswith("/imagenes/productos/FR-101/")
    assert c.get("/api/catalogo/FR-101").json()["fotos"][0]["id"] == i


def test_la_url_de_subida_firma_tipo_y_tamano(c, s3):
    q = parse_qs(urlsplit(pedir(c, entrar(c, "gerente1")).json()["url"]).query)
    assert q["X-Amz-Expires"] == ["300"]
    assert q["X-Amz-SignedHeaders"] == ["content-length;content-type;host"]
    assert not [k for k in q if "checksum" in k.lower()]  # el navegador no la calcula


def test_fotos_de_solicitud_solo_para_el_personal(c, s3):
    sid = str(c.post("/api/solicitudes", json=solicitud()).json()["id"])
    assert pedir(c, {}, "solicitudes", sid).status_code == 401
    assert c.get(f"/api/imagenes?entidad=solicitudes&entidad_id={sid}").status_code == 401
    h = entrar(c, "asesor1")
    i = subir(c, s3, h, entidad="solicitudes", entidad_id=sid)
    assert confirmar(c, h, i).status_code == 200
    assert [f["id"] for f in c.get(f"/api/imagenes?entidad=solicitudes&entidad_id={sid}").json()] == [i]
    abiertas = c.get("/api/bandeja?estado=abiertas").json()
    assert [f["id"] for s in abiertas if str(s["id"]) == sid for f in s["fotos"]] == [i]


def test_solicitud_cerrada_no_firma_fotos(c, s3, cfg):
    sid = c.post("/api/solicitudes", json=solicitud()).json()["id"]
    h = entrar(c, "asesor1")
    assert confirmar(c, h, subir(c, s3, h, entidad="solicitudes", entidad_id=str(sid))).status_code == 200
    assert c.post(f"/api/solicitudes/{sid}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201
    cerradas = c.get("/api/bandeja?estado=cerradas").json()
    assert [s["fotos"] for s in cerradas if s["id"] == sid] == [[]]


def test_solicitud_cerrada_no_admite_fotos_nuevas_pero_gerencia_las_ve_y_borra(c, s3):
    sid = str(c.post("/api/solicitudes", json=solicitud()).json()["id"])
    h = entrar(c, "asesor1")
    i = subir(c, s3, h, entidad="solicitudes", entidad_id=sid)
    en_curso = subir(c, s3, h, entidad="solicitudes", entidad_id=sid)
    confirmar(c, h, i)
    assert c.post(f"/api/solicitudes/{sid}/cierre", headers=h, json={"resultado": "perdida", "motivo": "Precio"}).status_code == 201
    r = pedir(c, h, "solicitudes", sid)
    assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]
    assert confirmar(c, h, en_curso).status_code == 200  # ya estaba subiendo cuando se cerró
    h = entrar(c, "gerente1")
    assert [f["id"] for f in c.get(f"/api/imagenes?entidad=solicitudes&entidad_id={sid}").json()] == [i, en_curso]
    assert c.delete(f"/api/imagenes/{i}", headers=h).status_code == 200


def test_auditoria_una_entrada_por_accion(c, s3, cfg):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    confirmar(c, h, i)
    c.delete(f"/api/imagenes/{i}", headers=h)
    confirmar(c, h, subir(c, s3, h, b"<html>" + b" " * 94))  # rechazada
    subir(c, s3, h)  # abandonada
    de_fotos = lambda q="": [(f["accion"], f["usuario"]) for f in c.get("/api/auditoria" + q).json() if f["tabla"] == "imagenes"]  # noqa: E731
    assert de_fotos() == [("eliminar_foto", "gerente1"), ("subir_foto", "gerente1")]
    assert all('"FR-101"' in f["despues"] for f in c.get("/api/auditoria").json() if f["tabla"] == "imagenes")  # dice de qué era
    assert len(de_fotos("?detalle=true")) == 8  # nada se pierde: 2 eventos + 6 cambios de fila
    # Una foto visible cambiada por fuera de la aplicación sí aparece.
    j = subir(c, s3, h)
    confirmar(c, h, j)
    conn = conectar(cfg)
    conn.execute("UPDATE imagenes SET estado = 'rechazada' WHERE imagen_id = ?", (j,))
    conn.close()
    assert de_fotos()[0] == ("UPDATE", None)


def test_las_subidas_abandonadas_se_limpian(c, s3, cfg):
    h = entrar(c, "gerente1")
    vieja, reciente, activa = (subir(c, s3, h) for _ in range(3))
    confirmar(c, h, activa)
    conn = conectar(cfg)
    llave_vieja = conn.execute("SELECT llave_s3 FROM imagenes WHERE imagen_id = ?", (vieja,)).fetchone()[0]
    copia = "imagenes/productos/FR-101/" + llave_vieja.removeprefix("pendientes/")
    s3.objetos[copia] = s3.objetos[llave_vieja]  # el servidor murió después de copiar
    conn.execute("UPDATE imagenes SET creada_en = now() - interval '25 hours' WHERE imagen_id IN (?, ?)", (vieja, activa))
    ids = lambda: {f[0] for f in conn.execute("SELECT imagen_id FROM imagenes").fetchall()}  # noqa: E731
    s3.caido = True
    assert pedir(c, h, entidad_id="FI-601").status_code == 201  # la limpieza falla sin afectar la subida
    assert vieja in ids()
    s3.caido = False
    assert pedir(c, h, entidad_id="FI-601").status_code == 201
    assert vieja not in ids() and {reciente, activa} <= ids()
    assert copia not in s3.objetos and llave_vieja not in s3.objetos and len(s3.objetos) == 2
    conn.close()


def test_permisos_y_csrf(c, s3):
    ha = entrar(c, "asesor1")
    assert pedir(c, ha).status_code == 403  # las de productos, solo gerencia
    assert pedir(c, {}, "solicitudes", "1").status_code == 403  # sin CSRF
    hg = entrar(c, "gerente1")
    i = subir(c, s3, hg)
    ha = entrar(c, "asesor1")
    assert confirmar(c, ha, i).status_code == 403
    assert c.delete(f"/api/imagenes/{i}", headers=ha).status_code == 403


@pytest.mark.parametrize("cambio", [{"tipo": "image/svg+xml"}, {"tipo": "text/html"}, {"n": 0}, {"n": 5 * 1024 * 1024 + 1},
                                    {"entidad": "usuarios"}, {"entidad_id": "../x"},
                                    {"entidad": "solicitudes", "entidad_id": "2٣"}])  # int("2٣") == 23: sería otro cupo
def test_subida_invalida(c, s3, cambio):
    assert pedir(c, entrar(c, "gerente1"), **cambio).status_code == 422


@pytest.mark.parametrize("entidad,eid", [("productos", "ZZ-999"), ("productos", "1"), ("solicitudes", "999999"),
                                         ("solicitudes", "FR-101"), ("solicitudes", "9" * 18)])
def test_entidad_inexistente(c, s3, entidad, eid):
    assert pedir(c, entrar(c, "gerente1"), entidad, eid).status_code == 404


@pytest.mark.parametrize("datos", [b"<html><script>alert(1)</script>" + b" " * 69, b"\x89PNG\r\n\x1a\n" + b"0" * 92, JPG + b"0"])
def test_archivo_que_no_es_lo_declarado_se_rechaza_y_se_borra(c, s3, datos):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h, datos)
    assert confirmar(c, h, i).status_code == 422
    assert s3.objetos == {}
    assert confirmar(c, h, i).status_code == 409  # rechazada: no revive


def test_reemplazo_despues_de_la_comprobacion_no_se_publica(c, s3):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    temporal = next(iter(s3.objetos))
    s3.al_copiar = lambda: s3.objetos.update({temporal: (b"<html>", "image/jpeg")})
    assert confirmar(c, h, i).status_code == 409
    assert list(s3.objetos) == [temporal]


def test_confirmar_sin_haber_subido(c, s3):
    h = entrar(c, "gerente1")
    assert confirmar(c, h, pedir(c, h).json()["id"]).status_code == 409
    assert confirmar(c, h, 999999).status_code == 404


def test_maximo_cinco_fotos_aunque_la_confirmacion_llegue_tarde(c, s3, cfg):
    h = entrar(c, "gerente1")
    tardia = subir(c, s3, h)
    conn = conectar(cfg)
    conn.execute("UPDATE imagenes SET creada_en = now() - interval '6 minutes' WHERE imagen_id = ?", (tardia,))
    conn.close()
    ids = [subir(c, s3, h) for _ in range(5)]  # la vencida ya no ocupa cupo
    assert pedir(c, h).status_code == 409
    assert all(confirmar(c, h, i).status_code == 200 for i in ids)
    assert confirmar(c, h, tardia).status_code == 409
    assert len([k for k in s3.objetos if k.startswith("imagenes/")]) == 5


def test_eliminar_borra_archivo_y_fila_y_queda_en_auditoria(c, s3, cfg):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    confirmar(c, h, i)
    s3.caido = True
    assert c.delete(f"/api/imagenes/{i}", headers=h).status_code == 503
    s3.caido = False
    assert len(c.get("/api/catalogo/FR-101").json()["fotos"]) == 1  # se puede reintentar
    assert c.delete(f"/api/imagenes/{i}", headers=h).status_code == 200
    assert s3.objetos == {} and c.get("/api/catalogo/FR-101").json()["fotos"] == []
    conn = conectar(cfg)
    e = conn.execute("SELECT a.usuario_id, u.usuario FROM auditoria a JOIN usuarios u ON u.usuario_id = a.usuario_id"
                     " WHERE tabla = 'imagenes' AND accion = 'DELETE' AND registro_id = ?", (str(i),)).fetchone()
    conn.close()
    assert e["usuario"] == "gerente1"


def test_eliminar_mientras_se_confirma_no_deja_archivos(c, s3, cfg):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)

    def borrar_fila():
        conn = conectar(cfg)
        conn.execute("DELETE FROM imagenes WHERE imagen_id = ?", (i,))
        conn.close()

    s3.al_copiar = borrar_fila
    assert confirmar(c, h, i).status_code == 409
    assert not [k for k in s3.objetos if k.startswith("imagenes/")]


def test_eliminar_una_pendiente_borra_tambien_la_copia_publicada(c, s3, monkeypatch):
    """La confirmación alcanzó a copiar el archivo, pero la base no guardó el cambio."""
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    real = s3.copy_object

    def copiar_y_fallar(**k):
        real(**k)
        raise EndpointConnectionError(endpoint_url="https://s3.invalid")

    monkeypatch.setattr(s3, "copy_object", copiar_y_fallar)
    assert confirmar(c, h, i).status_code == 503
    assert len(s3.objetos) == 2
    assert c.delete(f"/api/imagenes/{i}", headers=h).status_code == 200
    assert s3.objetos == {}


def test_listar_con_identificador_invalido(c, s3):
    entrar(c, "asesor1")
    assert c.get("/api/imagenes?entidad=productos&entidad_id=a%00").status_code == 422


def test_s3_caido_al_confirmar_se_puede_reintentar(c, s3):
    h = entrar(c, "gerente1")
    i = subir(c, s3, h)
    s3.caido = True
    assert confirmar(c, h, i).status_code == 503
    s3.caido = False
    assert confirmar(c, h, i).status_code == 200


def test_sin_credenciales_el_catalogo_sigue(c, s3, monkeypatch):
    h = entrar(c, "gerente1")
    confirmar(c, h, subir(c, s3, h))
    sin = boto3.Session(aws_access_key_id="x", aws_secret_access_key="x").client("s3", region_name="us-east-2")
    sin._request_signer._credentials = None
    monkeypatch.setattr(s3, "generate_presigned_url", sin.generate_presigned_url)
    r = c.get("/api/catalogo")
    assert r.status_code == 200 and all(p["fotos"] == [] for p in r.json())
    assert pedir(c, h).status_code == 503


def test_las_credenciales_se_recuperan_sin_reiniciar(cfg, monkeypatch):
    cfg = dataclasses.replace(cfg, imagenes_bucket=BUCKET)
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_PROFILE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", "/no-existe")
    monkeypatch.setenv("AWS_CONFIG_FILE", "/no-existe")
    fotos_s3.cliente.cache_clear()
    with pytest.raises(fotos_s3.ErroresS3):
        fotos_s3.url_lectura(cfg, "x")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "prueba")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "prueba")
    assert "X-Amz-Signature" in fotos_s3.url_lectura(cfg, "x")


def test_sin_bucket_la_aplicacion_funciona_sin_fotos(cliente):
    h = entrar(cliente, "gerente1")
    assert pedir(cliente, h).status_code == 503
    assert cliente.get("/api/catalogo").json()[0]["fotos"] == []


def test_csp_permite_solo_el_bucket(c):
    csp = c.get("/api/salud").headers["content-security-policy"]
    origen = f"https://{BUCKET}.s3.us-east-2.amazonaws.com"
    assert f"img-src 'self' data: {origen};" in csp and f"connect-src 'self' {origen};" in csp


def test_bucket_invalido_impide_arrancar(monkeypatch):
    monkeypatch.setenv("IMAGENES_BUCKET", "x; script-src *")
    with pytest.raises(ValueError, match="IMAGENES_BUCKET"):
        cargar_config()


def test_la_base_rechaza_otras_entidades_y_la_api_no_altera_la_tabla(c, cfg):
    with psycopg.connect(cfg.database_url, autocommit=True) as conn:
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("INSERT INTO carsystem.imagenes (entidad, entidad_id, llave_s3, tipo_contenido, bytes, subida_por)"
                         " VALUES ('usuarios', '1', 'x', 'image/jpeg', 1, 1)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("ALTER TABLE carsystem.imagenes ADD COLUMN x int")
