"""Existencias (asesor y gerencia) y funciones solo de gerencia: precios, reglas, RFM, usuarios y auditoría (SEC-02, SEC-13)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.auth.seguridad import hash_contrasena, requiere_rol
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_conn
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
            " actualizado_en, actualizado_por) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datos.tipo, datos.segmento, datos.sku, datos.porcentaje, datos.vigente_desde, datos.vigente_hasta,
             int(datos.activo), t, t, u["id"]))
        auditar(conn, u["id"], "crear_regla", "reglas_precio", cur.lastrowid, None, datos.model_dump())
    return {"id": cur.lastrowid}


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


class UsuarioIn(Estricto):
    usuario: str = Field(pattern=r"^[a-z0-9._-]{3,30}$")
    contrasena: str = Field(min_length=10, max_length=128)
    rol: Literal["asesor", "gerencia"]


class UsuarioCambio(Estricto):
    rol: Literal["asesor", "gerencia"] | None = None
    activo: bool | None = None
    contrasena: str | None = Field(None, min_length=10, max_length=128)


@router.get("/usuarios")
def usuarios(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute("SELECT id, usuario, rol, activo, bloqueado_hasta, creado_en FROM usuarios ORDER BY id").fetchall())


@router.post("/usuarios", status_code=201)
def crear_usuario(datos: UsuarioIn, conn=Depends(obtener_conn), u=Depends(gerencia)):
    t = ahora()
    with transaccion(conn):
        if conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (datos.usuario,)).fetchone():
            raise HTTPException(409, "Ese usuario ya existe.")
        cur = conn.execute(
            "INSERT INTO usuarios (usuario, hash_contrasena, rol, creado_en, actualizado_en) VALUES (?, ?, ?, ?, ?)",
            (datos.usuario, hash_contrasena(datos.contrasena), datos.rol, t, t))
        auditar(conn, u["id"], "crear_usuario", "usuarios", cur.lastrowid, None, {"usuario": datos.usuario, "rol": datos.rol})
    return {"id": cur.lastrowid, "usuario": datos.usuario, "rol": datos.rol}


@router.patch("/usuarios/{uid}")
def cambiar_usuario(uid: int, datos: UsuarioCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn):
        antes = conn.execute("SELECT usuario, rol, activo FROM usuarios WHERE id = ?", (uid,)).fetchone()
        if antes is None:
            raise HTTPException(404, "Usuario no encontrado.")
        if uid == u["id"] and (datos.activo is False or datos.rol == "asesor"):
            raise HTTPException(409, "No puede desactivarse ni quitarse el rol de gerencia a sí mismo.")
        cambios = {}
        if datos.rol:
            cambios["rol"] = datos.rol
        if datos.activo is not None:
            cambios["activo"] = int(datos.activo)
        if datos.contrasena:
            cambios["hash_contrasena"] = hash_contrasena(datos.contrasena)
        if cambios:
            sets = ", ".join(f"{k} = ?" for k in cambios)  # claves fijas del código
            conn.execute(f"UPDATE usuarios SET {sets}, actualizado_en = ? WHERE id = ?", (*cambios.values(), ahora(), uid))
            if "activo" in cambios and not cambios["activo"]:
                conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
            auditar(conn, u["id"], "cambiar_usuario", "usuarios", uid, dict(antes),
                    {k: v for k, v in cambios.items() if k != "hash_contrasena"} | ({"contrasena": "cambiada"} if datos.contrasena else {}))
    return {"id": uid}


@router.get("/auditoria")
def auditoria(limite: int = Query(50, ge=1, le=200), desde: int | None = Query(None, ge=1),
              conn=Depends(obtener_conn), u=Depends(gerencia)):
    sql = "SELECT a.*, us.usuario FROM auditoria a LEFT JOIN usuarios us ON us.id = a.usuario_id"
    params: list = []
    if desde:
        sql += " WHERE a.id < ?"
        params.append(desde)
    return filas(conn.execute(sql + " ORDER BY a.id DESC LIMIT ?", (*params, limite)).fetchall())
