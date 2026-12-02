"""Existencias (asesor y gerencia) y funciones solo de gerencia: precios, reglas, RFM, usuarios y auditoría (SEC-02, SEC-13)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.auth import restablecer
from app.auth.seguridad import hash_contrasena, requiere_rol
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.integraciones import make
from app.reglas import rfm

router = APIRouter(prefix="/api", tags=["gerencia"])
personal = requiere_rol("asesor", "gerencia")
gerencia = requiere_rol("gerencia")


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


@router.get("/existencias")
def existencias(conn=Depends(obtener_conn), u=Depends(personal)):
    rows = filas(conn.execute(
        "SELECT p.sku, p.producto, p.categoria, p.marca, p.precio_cop, e.ubicacion, COALESCE(s.unidades, 0) AS existencias,"
        " e.stock_minimo, e.tiempo_reposicion_dias FROM productos p JOIN existencias e ON e.sku = p.sku"
        " LEFT JOIN saldo_actual s ON s.sku = p.sku ORDER BY p.sku").fetchall())
    for r in rows:
        r["reorden"] = r["existencias"] <= r["stock_minimo"]  # NEG-14, BR-05
    return rows


@router.get("/productos")
def productos(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(
        "SELECT p.sku, p.producto, p.precio_cop, e.costo_promedio_cop FROM productos p JOIN existencias e ON e.sku = p.sku"
        " ORDER BY p.sku").fetchall())


class Precio(Estricto):
    precio_cop: int = Field(gt=0, le=50_000_000)


@router.put("/productos/{sku}/precio")
def cambiar_precio(sku: str, datos: Precio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn):
        p = conn.execute("SELECT precio_cop FROM productos WHERE sku = ?", (sku,)).fetchone()
        if p is None:
            raise HTTPException(404, "Referencia no encontrada.")
        conn.execute("UPDATE productos SET precio_cop = ?, actualizado_en = ?, actualizado_por = ? WHERE sku = ?",
                     (datos.precio_cop, ahora(), u["id"], sku))
        auditar(conn, u["id"], "cambiar_precio", "productos", sku, {"precio_cop": p["precio_cop"]}, {"precio_cop": datos.precio_cop})
    return {"sku": sku, "precio_cop": datos.precio_cop}


class Regla(Estricto):
    tipo: Literal["segmento", "oferta"]
    segmento: Literal["Taller", "Particular"] | None = None
    sku: str | None = Field(None, pattern=r"^[A-Z]{2}-\d{3}$")
    porcentaje: float = Field(ge=0, le=100)
    vigente_desde: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    vigente_hasta: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    activo: bool = True


@router.get("/reglas-precio")
def reglas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute("SELECT * FROM reglas_precio ORDER BY id").fetchall())


@router.post("/reglas-precio", status_code=201)
def crear_regla(datos: Regla, conn=Depends(obtener_conn), u=Depends(gerencia)):
    if datos.tipo == "segmento" and not datos.segmento:
        raise HTTPException(422, "Una regla de segmento necesita el segmento.")
    t = ahora()
    with transaccion(conn):
        cur = conn.execute(
            "INSERT INTO reglas_precio (tipo, segmento, sku, porcentaje, vigente_desde, vigente_hasta, activo, creado_en,"
            " actualizado_en, actualizado_por) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (datos.tipo, datos.segmento, datos.sku, datos.porcentaje, datos.vigente_desde, datos.vigente_hasta,
             int(datos.activo), t, t, u["id"]))
        regla_id = cur.fetchone()["id"]
        auditar(conn, u["id"], "crear_regla", "reglas_precio", regla_id, None, datos.model_dump())
    return {"id": regla_id}


@router.put("/reglas-precio/{rid}")
def editar_regla(rid: int, datos: Regla, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn):
        antes = conn.execute("SELECT * FROM reglas_precio WHERE id = ?", (rid,)).fetchone()
        if antes is None:
            raise HTTPException(404, "Regla no encontrada.")
        conn.execute(
            "UPDATE reglas_precio SET tipo = ?, segmento = ?, sku = ?, porcentaje = ?, vigente_desde = ?, vigente_hasta = ?,"
            " activo = ?, actualizado_en = ?, actualizado_por = ? WHERE id = ?",
            (datos.tipo, datos.segmento, datos.sku, datos.porcentaje, datos.vigente_desde, datos.vigente_hasta,
             int(datos.activo), ahora(), u["id"], rid))
        auditar(conn, u["id"], "editar_regla", "reglas_precio", rid, dict(antes), datos.model_dump())
    return {"id": rid}


@router.get("/rfm")
def cartera_rfm(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return rfm.calcular(conn)


CORREO = r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$"


class UsuarioIn(Estricto):
    usuario: str = Field(pattern=r"^[a-z0-9._-]{3,30}$")
    rol: Literal["asesor", "gerencia"]
    correo: str | None = Field(None, max_length=120, pattern=CORREO)
    # Sin contraseña y con correo: se envía una invitación para que el usuario la fije (24 h).
    contrasena: str | None = Field(None, min_length=10, max_length=128)


class UsuarioCambio(Estricto):
    rol: Literal["asesor", "gerencia"] | None = None
    activo: bool | None = None
    correo: str | None = Field(None, max_length=120, pattern=CORREO)
    contrasena: str | None = Field(None, min_length=10, max_length=128)


class Restablecer(Estricto):
    modo: Literal["enlace", "temporal"]
    contrasena: str | None = Field(None, min_length=10, max_length=128)


def _correo_libre(conn, correo: str | None, excepto: int | None = None) -> None:
    if correo and conn.execute("SELECT 1 FROM usuarios WHERE correo = ? AND id IS DISTINCT FROM ?", (correo, excepto)).fetchone():
        raise HTTPException(409, "Ese correo ya pertenece a otro usuario.")


@router.get("/usuarios")
def usuarios(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute("SELECT id, usuario, rol, correo, activo, bloqueado_hasta, creado_en FROM usuarios ORDER BY id").fetchall())


@router.post("/usuarios", status_code=201)
def crear_usuario(datos: UsuarioIn, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    """Solo gerencia crea cuentas: no hay registro abierto."""
    if not datos.contrasena and not datos.correo:
        raise HTTPException(422, "Indique una contraseña o un correo para enviar la invitación.")
    correo = datos.correo.lower() if datos.correo else None
    t = ahora()
    with transaccion(conn):
        if conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (datos.usuario,)).fetchone():
            raise HTTPException(409, "Ese usuario ya existe.")
        _correo_libre(conn, correo)
        clave = hash_contrasena(datos.contrasena) if datos.contrasena else restablecer.contrasena_inutilizable()
        cur = conn.execute(
            "INSERT INTO usuarios (usuario, hash_contrasena, rol, correo, creado_en, actualizado_en) VALUES (?, ?, ?, ?, ?, ?)"
            " RETURNING id",
            (datos.usuario, clave, datos.rol, correo, t, t))
        usuario_id = cur.fetchone()["id"]
        nuevo = {"id": usuario_id, "usuario": datos.usuario, "correo": correo}
        auditar(conn, u["id"], "crear_usuario", "usuarios", usuario_id, None,
                {"usuario": datos.usuario, "rol": datos.rol, "correo": correo, "invitacion": not datos.contrasena})
        envio = None if datos.contrasena else restablecer.preparar_envio(conn, cfg, nuevo, "invitacion")
    invitado = restablecer.enviar(cfg, envio)
    if datos.contrasena and correo:
        # Bienvenida sin la contraseña: esa se entrega por otro canal (formulario docente).
        make.enviar(cfg, "bienvenida", {"correo": correo, "usuario": datos.usuario, "rol": datos.rol, "enlace": f"{cfg.app_url}/login/"})
    return {"id": usuario_id, "usuario": datos.usuario, "rol": datos.rol, "correo": correo, "invitacion_enviada": bool(invitado)}


@router.patch("/usuarios/{uid}")
def cambiar_usuario(uid: int, datos: UsuarioCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn):
        antes = conn.execute("SELECT usuario, rol, activo, correo FROM usuarios WHERE id = ?", (uid,)).fetchone()
        if antes is None:
            raise HTTPException(404, "Usuario no encontrado.")
        if uid == u["id"] and (datos.activo is False or datos.rol == "asesor"):
            raise HTTPException(409, "No puede desactivarse ni quitarse el rol de gerencia a sí mismo.")
        cambios = {}
        if datos.rol:
            cambios["rol"] = datos.rol
        if datos.activo is not None:
            cambios["activo"] = int(datos.activo)
        if datos.correo is not None:
            cambios["correo"] = datos.correo.lower()
            _correo_libre(conn, cambios["correo"], uid)
        if datos.contrasena:
            cambios["hash_contrasena"] = hash_contrasena(datos.contrasena)
        if cambios:
            sets = ", ".join(f"{k} = ?" for k in cambios)  # claves fijas del código
            conn.execute(f"UPDATE usuarios SET {sets}, actualizado_en = ? WHERE id = ?", (*cambios.values(), ahora(), uid))
            if ("activo" in cambios and not cambios["activo"]) or "hash_contrasena" in cambios:
                conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
            auditar(conn, u["id"], "cambiar_usuario", "usuarios", uid, dict(antes),
                    {k: v for k, v in cambios.items() if k != "hash_contrasena"} | ({"contrasena": "cambiada"} if datos.contrasena else {}))
    return {"id": uid}


@router.post("/usuarios/{uid}/restablecer")
def restablecer_usuario(uid: int, datos: Restablecer, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    """Gerencia envía un enlace al correo del usuario o fija una contraseña temporal. Cierra sus sesiones."""
    with transaccion(conn):
        objetivo = conn.execute("SELECT id, usuario, correo, activo FROM usuarios WHERE id = ?", (uid,)).fetchone()
        if objetivo is None:
            raise HTTPException(404, "Usuario no encontrado.")
        if datos.modo == "enlace":
            if not objetivo["correo"]:
                raise HTTPException(409, "Ese usuario no tiene correo. Agregue uno o fije una contraseña temporal.")
            envio = restablecer.preparar_envio(conn, cfg, dict(objetivo), "gerencia")
            auditar(conn, u["id"], "enviar_restablecimiento", "usuarios", uid)
        else:
            if not datos.contrasena:
                raise HTTPException(422, "Escriba la contraseña temporal (mínimo 10 caracteres).")
            conn.execute("UPDATE usuarios SET hash_contrasena = ?, intentos_fallidos = 0, bloqueado_hasta = NULL, actualizado_en = ? WHERE id = ?",
                         (hash_contrasena(datos.contrasena), ahora(), uid))
            auditar(conn, u["id"], "contrasena_temporal", "usuarios", uid, None, {"contrasena": "cambiada"})
            envio = ("contrasena_cambiada", {"correo": objetivo["correo"], "usuario": objetivo["usuario"]}) if objetivo["correo"] else None
        conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
    return {"modo": datos.modo, "enviado": restablecer.enviar(cfg, envio)}


@router.get("/auditoria")
def auditoria(limite: int = Query(50, ge=1, le=200), desde: int | None = Query(None, ge=1),
              conn=Depends(obtener_conn), u=Depends(gerencia)):
    sql = "SELECT a.*, us.usuario FROM auditoria a LEFT JOIN usuarios us ON us.id = a.usuario_id"
    params: list = []
    if desde:
        sql += " WHERE a.id < ?"
        params.append(desde)
    return filas(conn.execute(sql + " ORDER BY a.id DESC LIMIT ?", (*params, limite)).fetchall())
