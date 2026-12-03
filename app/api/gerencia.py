"""Funciones solo de gerencia: precios, reglas, RFM, usuarios y auditoría (SEC-02, SEC-13)."""
from contextlib import contextmanager
from datetime import date
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.auth import restablecer
from app.auth.seguridad import ContrasenaNueva, hash_contrasena, requiere_rol
from app.db.conexion import ahora, auditar, filas, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.integraciones import make
from app.reglas import auditoria as consulta_auditoria
from app.reglas import precio, rfm

router = APIRouter(prefix="/api", tags=["gerencia"])
gerencia = requiere_rol("gerencia")


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


@router.get("/productos")
def productos(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(
        "SELECT p.sku, p.nombre AS producto, p.categoria, p.marca, p.precio_cop, e.costo_promedio_cop,"
        " (SELECT COUNT(*) FROM imagenes i WHERE i.entidad = 'productos' AND i.entidad_id = p.sku AND i.estado = 'activa') AS fotos"
        " FROM productos p JOIN existencias e ON e.sku = p.sku ORDER BY p.sku").fetchall())


class Precio(Estricto):
    precio_cop: int = Field(gt=0, le=50_000_000)


@router.put("/productos/{sku}/precio")
def cambiar_precio(sku: str, datos: Precio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, usuario_id=u["id"]):
        p = conn.execute("SELECT precio_cop FROM productos WHERE sku = ?", (sku,)).fetchone()
        if p is None:
            raise HTTPException(404, "Referencia no encontrada.")
        conn.execute("UPDATE productos SET precio_cop = ?, actualizado_en = ?, actualizado_por = ? WHERE sku = ?",
                     (datos.precio_cop, ahora(), u["id"], sku))
        auditar(conn, u["id"], "cambiar_precio", "productos", sku, {"precio_cop": p["precio_cop"]}, {"precio_cop": datos.precio_cop})
    return {"sku": sku, "precio_cop": datos.precio_cop}


class Regla(Estricto):
    tipo: Literal["segmento", "oferta", "volumen"]
    segmento: Literal["Taller", "Particular"] | None = None
    sku: str | None = Field(None, pattern=r"^[A-Z]{2}-\d{3}$")
    subtotal_minimo_cop: int | None = Field(None, ge=1, le=2_000_000_000)  # solo volumen: pedidos desde este valor de lista
    porcentaje: float = Field(ge=0, le=100)
    vigente_desde: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    vigente_hasta: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    activo: bool = True

    @field_validator("vigente_desde", "vigente_hasta")
    @classmethod
    def _dia_real(cls, v: str | None) -> str | None:
        if v:
            try:
                date.fromisoformat(v)
            except ValueError:
                raise ValueError("Esa fecha no existe.") from None
        return v


def _regla_valida(conn, datos) -> None:
    """Segmento con segmento, volumen solo con su valor de pedido, referencia que existe y, si la oferta queda activa, con fecha final.
    hasta ≥ desde (o ≥ hoy si no hay desde): v3 exige vigente_hasta > vigente_desde."""
    from datetime import datetime, timezone
    if datos.tipo == "segmento" and not datos.segmento:
        raise HTTPException(422, "Una regla de segmento necesita el segmento.")
    if datos.tipo == "volumen":
        if datos.subtotal_minimo_cop is None:
            raise HTTPException(422, "Un descuento por volumen necesita el valor del pedido desde el que aplica.")
        if datos.segmento or datos.sku:
            raise HTTPException(422, "Un descuento por volumen aplica a todos los clientes y referencias: quite el segmento y el SKU.")
    elif datos.subtotal_minimo_cop is not None:
        raise HTTPException(422, "Solo un descuento por volumen lleva el valor mínimo del pedido.")
    if datos.sku and conn.execute("SELECT 1 FROM productos WHERE sku = ?", (datos.sku,)).fetchone() is None:
        raise HTTPException(422, f"La referencia {datos.sku} no existe. Revise el SKU.")
    if datos.tipo == "oferta" and datos.activo and not datos.vigente_hasta:
        raise HTTPException(422, "Una oferta es temporal: indique hasta qué día aplica.")
    desde = datos.vigente_desde or datetime.now(timezone.utc).date().isoformat()
    if datos.vigente_hasta and datos.vigente_hasta < desde:
        raise HTTPException(422, "La fecha final de la vigencia es anterior a la inicial (o ya pasó).")


@contextmanager
def _tramo_unico():
    """Va por fuera de transaccion(): la base ya deshizo todo. El índice único, y no una consulta previa, cubre también
    dos envíos simultáneos."""
    try:
        yield
    except psycopg.errors.UniqueViolation as e:
        if e.diag.constraint_name != "reglas_precio_tramo_activo":
            raise
        raise HTTPException(409, "Ya hay un tramo activo desde ese valor. Edítelo o desactívelo primero.") from None


def _fin_exclusivo(dia: str | None) -> str | None:
    """'Hasta el 31' incluye todo el 31: se guarda el instante 1 a las 00:00 UTC (v3 exige vigente_hasta > vigente_desde)."""
    if not dia:
        return None
    from datetime import timedelta
    return (date.fromisoformat(dia) + timedelta(days=1)).isoformat() + "T00:00:00Z"


# Vigencias como 'AAAA-MM-DD' (la interfaz las reenvía al editar). El margen mínimo es otra regla de la base
# (la siembra la migración v8; MARGEN_MINIMO_PCT solo si no hay una activa): aquí se muestra (GET /margen-minimo) pero no se edita.
REGLAS = ("SELECT regla_id AS id, tipo, segmento, sku, subtotal_minimo_cop, porcentaje, (vigente_desde AT TIME ZONE 'UTC')::date AS vigente_desde,"
          " ((vigente_hasta AT TIME ZONE 'UTC') - interval '1 day')::date AS vigente_hasta, activo, actualizado_en, actualizado_por"
          " FROM reglas_precio WHERE tipo <> 'margen_minimo'")


@router.get("/reglas-precio")
def reglas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(REGLAS + " ORDER BY regla_id").fetchall())


@router.get("/margen-minimo")
def margen_minimo(conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    margen = precio.margen_minimo(conn, cfg)
    return {"porcentaje": margen, "del_precio_pct": precio.margen_del_precio(margen)}


@router.post("/reglas-precio", status_code=201)
def crear_regla(datos: Regla, conn=Depends(obtener_conn), u=Depends(gerencia)):
    _regla_valida(conn, datos)
    t = ahora()
    with _tramo_unico(), transaccion(conn, usuario_id=u["id"]):
        cur = conn.execute(
            "INSERT INTO reglas_precio (tipo, segmento, sku, subtotal_minimo_cop, porcentaje, vigente_desde, vigente_hasta, activo,"
            " actualizado_en, actualizado_por) VALUES (?, ?, ?, ?, ?, COALESCE(?::date::timestamptz, now()), ?, ?, ?, ?) RETURNING regla_id",
            (datos.tipo, datos.segmento, datos.sku, datos.subtotal_minimo_cop, datos.porcentaje, datos.vigente_desde,
             _fin_exclusivo(datos.vigente_hasta), datos.activo, t, u["id"]))
        regla_id = cur.fetchone()["regla_id"]
        auditar(conn, u["id"], "crear_regla", "reglas_precio", regla_id, None, datos.model_dump())
    return {"id": regla_id}


@router.put("/reglas-precio/{rid}")
def editar_regla(rid: int, datos: Regla, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with _tramo_unico(), transaccion(conn, usuario_id=u["id"]):
        # El margen mínimo no se edita desde esta pantalla (es una regla de la base que siembra la migración v8).
        antes = conn.execute(REGLAS + " AND regla_id = ?", (rid,)).fetchone()
        if antes is None:
            raise HTTPException(404, "Regla no encontrada.")
        _regla_valida(conn, datos)
        conn.execute(
            "UPDATE reglas_precio SET tipo = ?, segmento = ?, sku = ?, subtotal_minimo_cop = ?, porcentaje = ?,"
            " vigente_desde = COALESCE(?::date::timestamptz, vigente_desde), vigente_hasta = ?,"
            " activo = ?, actualizado_en = ?, actualizado_por = ? WHERE regla_id = ?",
            (datos.tipo, datos.segmento, datos.sku, datos.subtotal_minimo_cop, datos.porcentaje, datos.vigente_desde,
             _fin_exclusivo(datos.vigente_hasta), datos.activo, ahora(), u["id"], rid))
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
    contrasena: ContrasenaNueva | None = None


class UsuarioCambio(Estricto):
    rol: Literal["asesor", "gerencia"] | None = None
    activo: bool | None = None
    correo: str | None = Field(None, max_length=120, pattern=CORREO)
    contrasena: ContrasenaNueva | None = None


class Restablecer(Estricto):
    modo: Literal["enlace", "temporal"]
    contrasena: ContrasenaNueva | None = None


def _correo_libre(conn, correo: str | None, excepto: int | None = None) -> None:
    if correo and conn.execute("SELECT 1 FROM usuarios WHERE lower(correo) = lower(?) AND usuario_id IS DISTINCT FROM ?", (correo, excepto)).fetchone():
        raise HTTPException(409, "Ese correo ya pertenece a otro usuario.")


@router.get("/usuarios")
def usuarios(conn=Depends(obtener_conn), u=Depends(gerencia)):
    # Invitación pendiente: se creó con enlace y nadie ha fijado todavía una contraseña (enlace usado, temporal o cambio propio).
    return filas(conn.execute(
        "SELECT u.usuario_id AS id, u.usuario, u.rol, u.correo, u.activo, u.bloqueado_hasta, u.creado_en,"
        " (EXISTS (SELECT 1 FROM restablecimientos r WHERE r.usuario_id = u.usuario_id AND r.motivo = 'invitacion')"
        "  AND NOT EXISTS (SELECT 1 FROM auditoria a WHERE a.tabla = 'usuarios' AND a.registro_id = u.usuario_id::text"
        "   AND (a.accion IN ('restablecer_contrasena', 'contrasena_temporal', 'cambiar_contrasena') OR jsonb_exists(a.despues, 'contrasena'))))"
        " AS invitacion_pendiente FROM usuarios u ORDER BY u.usuario_id").fetchall())


@router.post("/usuarios", status_code=201)
def crear_usuario(datos: UsuarioIn, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    """Solo gerencia crea cuentas: no hay registro abierto."""
    if not datos.contrasena and not datos.correo:
        raise HTTPException(422, "Indique una contraseña o un correo para enviar la invitación.")
    correo = datos.correo.lower() if datos.correo else None
    t = ahora()
    with transaccion(conn, usuario_id=u["id"]):
        if conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (datos.usuario,)).fetchone():
            raise HTTPException(409, "Ese usuario ya existe.")
        _correo_libre(conn, correo)
        clave = hash_contrasena(datos.contrasena) if datos.contrasena else restablecer.contrasena_inutilizable()
        cur = conn.execute(
            "INSERT INTO usuarios (usuario, hash_contrasena, rol, correo, creado_en) VALUES (?, ?, ?, ?, ?)"
            " RETURNING usuario_id",
            (datos.usuario, clave, datos.rol, correo, t))
        usuario_id = cur.fetchone()["usuario_id"]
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
    with transaccion(conn, usuario_id=u["id"]):
        antes = conn.execute("SELECT usuario, rol, activo, correo FROM usuarios WHERE usuario_id = ?", (uid,)).fetchone()
        if antes is None:
            raise HTTPException(404, "Usuario no encontrado.")
        if uid == u["id"] and (datos.activo is False or datos.rol == "asesor"):
            raise HTTPException(409, "No puede desactivarse ni quitarse el rol de gerencia a sí mismo.")
        cambios = {}
        if datos.rol:
            cambios["rol"] = datos.rol
        if datos.activo is not None:
            cambios["activo"] = datos.activo
        if datos.correo is not None:
            cambios["correo"] = datos.correo.lower()
            _correo_libre(conn, cambios["correo"], uid)
        if datos.contrasena:
            cambios["hash_contrasena"] = hash_contrasena(datos.contrasena)
        if cambios:
            sets = ", ".join(f"{k} = ?" for k in cambios)  # claves fijas del código
            conn.execute(f"UPDATE usuarios SET {sets} WHERE usuario_id = ?", (*cambios.values(), uid))
            if ("activo" in cambios and not cambios["activo"]) or "hash_contrasena" in cambios:
                conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
            if "hash_contrasena" in cambios:
                restablecer.anular_enlaces(conn, uid)
            auditar(conn, u["id"], "cambiar_usuario", "usuarios", uid, dict(antes),
                    {k: v for k, v in cambios.items() if k != "hash_contrasena"} | ({"contrasena": "cambiada"} if datos.contrasena else {}))
    return {"id": uid}


@router.post("/usuarios/{uid}/restablecer")
def restablecer_usuario(uid: int, datos: Restablecer, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    """Gerencia envía un enlace al correo del usuario o fija una contraseña temporal. Cierra sus sesiones."""
    with transaccion(conn, usuario_id=u["id"]):
        objetivo = conn.execute("SELECT usuario_id AS id, usuario, correo, activo FROM usuarios WHERE usuario_id = ?",
                                (uid,)).fetchone()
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
            conn.execute("UPDATE usuarios SET hash_contrasena = ?, intentos_fallidos = 0, bloqueado_hasta = NULL WHERE usuario_id = ?",
                         (hash_contrasena(datos.contrasena), uid))
            restablecer.anular_enlaces(conn, uid)
            auditar(conn, u["id"], "contrasena_temporal", "usuarios", uid, None, {"contrasena": "cambiada"})
            envio = ("contrasena_cambiada", {"correo": objetivo["correo"], "usuario": objetivo["usuario"]}) if objetivo["correo"] else None
        conn.execute("DELETE FROM sesiones WHERE usuario_id = ?", (uid,))
    return {"modo": datos.modo, "enviado": restablecer.enviar(cfg, envio)}


@router.get("/auditoria")
def auditoria(limite: int = Query(50, ge=1, le=200), desde: int | None = Query(None, ge=1),
              accion: str | None = Query(None, max_length=60), usuario: str | None = Query(None, max_length=60),
              dia_desde: date | None = None, dia_hasta: date | None = None, detalle: bool = False,
              conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Una entrada por acción; detalle=true agrega el registro técnico fila por fila."""
    return filas(consulta_auditoria.consultar(
        conn, limite, desde, accion, usuario, dia_desde.isoformat() if dia_desde else None,
        dia_hasta.isoformat() if dia_hasta else None, detalle))
