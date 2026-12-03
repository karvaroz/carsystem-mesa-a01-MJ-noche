"""Personas, áreas, herramientas y etapas del proceso, que mantiene gerencia (DESIGN-TABLAS-01, parte 3).

Una persona y una etapa se guardan completas, en una transacción, con una huella del contenido (version) que detecta si otra persona
las cambió mientras tanto. Nadie se borra: quien se va queda inactivo. La auditoría no se puede borrar: de una persona guarda su
código, área, estado y qué sección cambió, nunca un nombre, cargo, responsabilidad, detalle ni acceso (Ley 1581, SR-TAB-03)."""
import hashlib
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AfterValidator, Field, field_validator

from app.api.listas import _hoy
from app.api.negocio import Estricto
from app.api.productos import _sin_control
from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, fila, filas, transaccion
from app.deps import obtener_conn

router = APIRouter(prefix="/api", tags=["equipo"])
gerencia = requiere_rol("gerencia")

# Opcional: un texto vacío se guarda como null.
Nota = AfterValidator(lambda v: _sin_control(v) or None)


def _version(contenido: dict) -> str:
    """Huella de lo que se edita. Se calcula siempre sobre lo leído de la base, donde un booleano es 1 o 0."""
    return hashlib.sha256(json.dumps(contenido, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _exigir_version(actual: str, recibida: str) -> None:
    if actual != recibida:
        raise HTTPException(409, "Otra persona cambió estos datos. Cierre esta ventana y ábrala de nuevo para ver los actuales.")


def _logico(v) -> bool | None:
    """Para la auditoría: true o false, como los guardan los triggers."""
    return None if v is None else bool(v)


# ---------- Personas ----------

class Usa(Estricto):
    id: int
    detalle: Annotated[str | None, Field(max_length=120), Nota]


class Acceso(Estricto):
    id: int
    nivel: Literal["Propietaria", "Administradora", "Edición", "Consulta", "Compartido", "Ocasional"]


class Persona(Estricto):
    """Todos los campos son obligatorios, aunque valgan null o una lista vacía: se guarda la ficha completa."""
    nombre: str = Field(min_length=3, max_length=80)
    cargo: str = Field(min_length=2, max_length=80)
    area: Literal["Gerencia", "Comercial", "Operaciones", "Administración", "Mercadeo"]
    desde: int | None = Field(ge=1950)
    reporta_a: str | None = Field(max_length=20)
    externo: bool
    horas_semana: int | None = Field(ge=1, le=60)
    responsabilidades: list[Annotated[str, Field(min_length=3, max_length=200), AfterValidator(_sin_control)]] = Field(max_length=20)
    herramientas: list[Usa] = Field(max_length=40)
    accesos: list[Acceso] = Field(max_length=40)

    _control = field_validator("nombre", "cargo")(_sin_control)

    @field_validator("desde")
    @classmethod
    def _no_futuro(cls, v: int | None) -> int | None:
        if v is not None and v > _hoy().year:
            raise ValueError("El año no puede ser futuro.")
        return v


class PersonaCambio(Persona):
    activo: bool
    version: str = Field(max_length=64)


DATOS = ("nombre", "cargo", "area", "desde", "reporta_a", "externo", "horas_semana")
SECCIONES = {"datos": ("cargo", "desde", "reporta_a", "externo", "horas_semana"), "responsabilidades": ("responsabilidades",),
             "herramientas": ("herramientas",), "accesos": ("accesos",)}


def _leer_persona(conn, eid: str) -> dict:
    """Lo mismo que recibe el PUT, sin version. Los nombres del jefe y de las herramientas no entran: cambiarlos no es un conflicto."""
    p = fila(conn.execute(f"SELECT {', '.join(DATOS)}, activo FROM empleados WHERE empleado_id = ?", (eid,)).fetchone())
    if p is None:
        raise HTTPException(404, "Persona no encontrada.")
    p["responsabilidades"] = [r["descripcion"] for r in conn.execute(
        "SELECT descripcion FROM responsabilidades WHERE empleado_id = ? ORDER BY orden", (eid,)).fetchall()]
    p["herramientas"] = filas(conn.execute("SELECT herramienta_id AS id, detalle FROM empleado_herramientas WHERE empleado_id = ?"
                                           " ORDER BY herramienta_id", (eid,)).fetchall())
    p["accesos"] = filas(conn.execute("SELECT herramienta_id AS id, nivel FROM accesos WHERE empleado_id = ?"
                                      " ORDER BY herramienta_id", (eid,)).fetchall())
    return p


def _nombres_herramientas(conn) -> dict[int, str]:
    return {h["id"]: h["nombre"] for h in conn.execute("SELECT herramienta_id AS id, nombre FROM herramientas").fetchall()}


def _exigir_herramientas(conn, datos: Persona) -> None:
    existen = _nombres_herramientas(conn)
    for lista in (datos.herramientas, datos.accesos):
        ids = {h.id for h in lista}
        if len(ids) < len(lista):
            raise HTTPException(422, "No repita la misma herramienta.")
        if ids - existen.keys():
            raise HTTPException(422, "Esa herramienta no existe.")


def _exigir_jefe(conn, datos: Persona, eid: str | None = None, jefe_actual: str | None = None, activo: bool = True) -> None:
    """Quien llama ya tiene el bloqueo global de escritura: dos cambios a la vez no forman un círculo entre los dos."""
    if datos.reporta_a is None:
        return
    if datos.reporta_a == eid:
        raise HTTPException(422, "Nadie puede reportarse a sí mismo.")
    personas = {p["empleado_id"]: p for p in conn.execute("SELECT empleado_id, nombre, reporta_a, activo FROM empleados").fetchall()}
    jefe = personas.get(datos.reporta_a)
    if jefe is None:
        raise HTTPException(422, "Ese jefe no existe.")
    arriba, vistos = jefe["reporta_a"], set()
    while arriba is not None and arriba not in vistos:  # termina aunque los datos ya traigan un círculo
        if arriba == eid:
            raise HTTPException(422, f"{jefe['nombre']} ya depende de {datos.nombre}: elija otro jefe.")
        vistos.add(arriba)
        arriba = personas[arriba]["reporta_a"]
    if not jefe["activo"] and (activo or datos.reporta_a != jefe_actual):
        raise HTTPException(422, f"{jefe['nombre']} está inactivo: elija otro jefe.")


def _exigir_sin_personas_a_cargo(conn, eid: str, nombre: str) -> None:
    a_cargo = conn.execute("SELECT nombre FROM empleados WHERE reporta_a = ? AND activo ORDER BY nombre, empleado_id", (eid,)).fetchall()
    if a_cargo:
        nombres = ", ".join(p["nombre"] for p in a_cargo)
        raise HTTPException(409, f"{nombre} tiene personas activas a cargo: {nombres}. Asígneles otro jefe primero.")


def _guardar_listas(conn, eid: str, datos: Persona) -> None:
    for tabla in ("responsabilidades", "empleado_herramientas", "accesos"):
        conn.execute(f"DELETE FROM {tabla} WHERE empleado_id = ?", (eid,))
    conn.executemany("INSERT INTO responsabilidades (empleado_id, orden, descripcion) VALUES (?, ?, ?)",
                     [(eid, n, texto) for n, texto in enumerate(datos.responsabilidades, 1)])
    conn.executemany("INSERT INTO empleado_herramientas (empleado_id, herramienta_id, detalle) VALUES (?, ?, ?)",
                     [(eid, h.id, h.detalle) for h in datos.herramientas])
    conn.executemany("INSERT INTO accesos (empleado_id, herramienta_id, nivel) VALUES (?, ?, ?)", [(eid, a.id, a.nivel) for a in datos.accesos])


@router.get("/empleados")
def personas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(
        "SELECT e.empleado_id AS id, e.nombre, e.cargo, e.area, e.reporta_a AS jefe_id, j.nombre AS jefe, ? - e.desde AS anios, e.externo, e.activo"
        " FROM empleados e LEFT JOIN empleados j ON j.empleado_id = e.reporta_a ORDER BY e.activo DESC, e.nombre, e.empleado_id",
        (_hoy().year,)).fetchall())


@router.get("/empleados/{eid}")
def persona(eid: str, conn=Depends(obtener_conn), u=Depends(gerencia)):
    p, nombres = _leer_persona(conn, eid), _nombres_herramientas(conn)
    con_nombre = {k: [h | {"nombre": nombres[h["id"]]} for h in p[k]] for k in ("herramientas", "accesos")}
    return {"id": eid, **p, **con_nombre, "version": _version(p)}


@router.post("/empleados", status_code=201)
def crear_persona(datos: Persona, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        _exigir_jefe(conn, datos)
        _exigir_herramientas(conn, datos)
        # Los códigos no se reutilizan. El bloqueo global evita que dos altas a la vez tomen el mismo.
        ultimo = conn.execute("SELECT MAX(substr(empleado_id, 2)::int) AS n FROM empleados").fetchone()["n"] or 0
        if ultimo >= 99:
            raise HTTPException(409, "No quedan códigos para más personas.")
        eid = f"E{max(ultimo + 1, 10)}"
        conn.execute(f"INSERT INTO empleados (empleado_id, {', '.join(DATOS)}) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                     (eid, *(getattr(datos, c) for c in DATOS)))
        _guardar_listas(conn, eid, datos)
        auditar(conn, u["id"], "crear_empleado", "empleados", eid, None, {"area": datos.area, "estado": "Activo"})
    return {"id": eid}


def _evento_persona(antes: dict, nuevo: dict) -> tuple[dict, dict]:
    """Qué cambió, sin decir los valores: solo el área y el estado."""
    resumen = lambda p: {"area": p["area"], "estado": "Activo" if p["activo"] else "Inactivo"}
    de, a = resumen(antes), resumen(nuevo)
    cambian = [k for k in de if de[k] != a[k]]
    despues = {k: a[k] for k in cambian}
    if nuevo["nombre"] != antes["nombre"]:
        despues["nombre"] = "corregido"
    secciones = [s for s, campos in SECCIONES.items() if any(nuevo[c] != antes[c] for c in campos)]
    if secciones:
        despues["secciones"] = ", ".join(secciones)
    return {k: de[k] for k in cambian}, despues


@router.put("/empleados/{eid}")
def editar_persona(eid: str, datos: PersonaCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Reemplaza la ficha completa: o queda todo o no cambia nada."""
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = _leer_persona(conn, eid)
        _exigir_version(_version(antes), datos.version)
        _exigir_jefe(conn, datos, eid, antes["reporta_a"], datos.activo)
        _exigir_herramientas(conn, datos)
        if antes["activo"] and not datos.activo:
            _exigir_sin_personas_a_cargo(conn, eid, datos.nombre)
        nuevo = datos.model_dump(exclude={"version"})
        for lista in ("herramientas", "accesos"):
            nuevo[lista].sort(key=lambda h: h["id"])
        if nuevo != antes:
            conn.execute(f"UPDATE empleados SET {', '.join(f'{c} = ?' for c in DATOS)}, activo = ? WHERE empleado_id = ?",
                         (*(nuevo[c] for c in DATOS), datos.activo, eid))
            _guardar_listas(conn, eid, datos)
            auditar(conn, u["id"], "editar_empleado", "empleados", eid, *_evento_persona(antes, nuevo))
        version = _version(_leer_persona(conn, eid))
    return {"id": eid, "version": version}


# ---------- Áreas ----------

class AreaCambio(Estricto):
    responsabilidad: str = Field(min_length=5, max_length=300)

    _control = field_validator("responsabilidad")(_sin_control)


@router.get("/areas")
def areas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    """personas cuenta solo a los activos."""
    return filas(conn.execute(
        "SELECT a.area, a.responsabilidad, (SELECT COUNT(*) FROM empleados e WHERE e.area = a.area AND e.activo) AS personas"
        " FROM areas a ORDER BY a.area").fetchall())


@router.put("/areas/{area}")
def editar_area(area: str, datos: AreaCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes, nuevo = fila(conn.execute("SELECT responsabilidad FROM areas WHERE area = ?", (area,)).fetchone()), datos.model_dump()
        if antes is None:
            raise HTTPException(404, "Área no encontrada.")
        if nuevo != antes:
            conn.execute("UPDATE areas SET responsabilidad = ? WHERE area = ?", (datos.responsabilidad, area))
            auditar(conn, u["id"], "editar_area", "areas", area, antes, nuevo)
    return {"area": area}


# ---------- Herramientas ----------

class HerramientaCambio(Estricto):
    """Sin el nombre: no cambia después de creada, porque v_matriz_accesos la busca por nombre."""
    tipo: Literal["Equipo", "Software", "Cuenta", "Registro digital", "Registro en papel"]
    es_personal: bool | None
    riesgo: Annotated[str | None, Field(max_length=300), Nota]


class Herramienta(HerramientaCambio):
    nombre: str = Field(min_length=2, max_length=80)

    _control = field_validator("nombre")(_sin_control)


@router.get("/herramientas")
def herramientas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    """usan: quienes trabajan con ella. acceso: quienes pueden entrar, con su nivel."""
    lista = filas(conn.execute("SELECT herramienta_id AS id, nombre, tipo, es_personal, riesgo FROM herramientas"
                               " ORDER BY lower(nombre), herramienta_id").fetchall())
    for h in lista:
        h["usan"], h["acceso"] = [], []
    por_id = {h["id"]: h for h in lista}
    for clave, tabla, extra in (("usan", "empleado_herramientas", ""), ("acceso", "accesos", ", x.nivel")):
        for p in filas(conn.execute(f"SELECT x.herramienta_id, e.empleado_id AS id, e.nombre, e.activo{extra} FROM {tabla} x"
                                    " JOIN empleados e USING (empleado_id) ORDER BY e.nombre, e.empleado_id").fetchall()):
            hid = p.pop("herramienta_id")
            if hid in por_id:  # otra persona pudo agregarla entre las dos consultas
                por_id[hid][clave].append(p)
    return lista


@router.post("/herramientas", status_code=201)
def crear_herramienta(datos: Herramienta, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        otra = conn.execute("SELECT nombre FROM herramientas WHERE lower(nombre) = lower(?) ORDER BY herramienta_id LIMIT 1", (datos.nombre,)).fetchone()
        if otra:
            raise HTTPException(409, f"Ya existe la herramienta {otra['nombre']}.")
        hid = conn.execute("INSERT INTO herramientas (nombre, tipo, es_personal, riesgo) VALUES (?, ?, ?, ?) RETURNING herramienta_id",
                           (datos.nombre, datos.tipo, datos.es_personal, datos.riesgo)).fetchone()["herramienta_id"]
        auditar(conn, u["id"], "crear_herramienta", "herramientas", hid, None, datos.model_dump())
    return {"id": hid}


@router.put("/herramientas/{hid}")
def editar_herramienta(hid: int, datos: HerramientaCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = fila(conn.execute("SELECT tipo, es_personal, riesgo FROM herramientas WHERE herramienta_id = ?", (hid,)).fetchone())
        if antes is None:
            raise HTTPException(404, "Herramienta no encontrada.")
        nuevo = datos.model_dump()
        if nuevo != antes:
            conn.execute("UPDATE herramientas SET tipo = ?, es_personal = ?, riesgo = ? WHERE herramienta_id = ?",
                         (datos.tipo, datos.es_personal, datos.riesgo, hid))
            auditar(conn, u["id"], "editar_herramienta", "herramientas", hid, antes | {"es_personal": _logico(antes["es_personal"])}, nuevo)
    return {"id": hid}


# ---------- Proceso ----------

class Responsable(Estricto):
    id: str = Field(max_length=20)
    via_grupo: bool


class EtapaCambio(Estricto):
    nombre: str = Field(min_length=3, max_length=120)
    participa_cliente: bool
    responsables: list[Responsable] = Field(max_length=40)
    version: str = Field(max_length=64)

    _control = field_validator("nombre")(_sin_control)


def _leer_etapas(conn, etapa: int | None = None) -> list[dict]:
    """Todas, o solo una. La huella no incluye los nombres de las personas ni si siguen activas: cambiarlos no es un conflicto."""
    donde, params = ("", ()) if etapa is None else (" WHERE etapa = ?", (etapa,))
    etapas = filas(conn.execute(f"SELECT etapa, nombre, participa_cliente FROM etapas_proceso{donde} ORDER BY etapa", params).fetchall())
    personas = filas(conn.execute(
        "SELECT r.etapa, e.empleado_id AS id, e.nombre, e.activo, r.via_grupo FROM etapa_responsables r JOIN empleados e USING (empleado_id)"
        f"{donde} ORDER BY e.nombre, e.empleado_id", params).fetchall())
    for e in etapas:
        e["responsables"] = [{k: v for k, v in p.items() if k != "etapa"} for p in personas if p["etapa"] == e["etapa"]]
        e["version"] = _version({"nombre": e["nombre"], "participa_cliente": e["participa_cliente"],
                                 "responsables": sorted([p["id"], p["via_grupo"]] for p in e["responsables"])})
    return etapas


def _leer_etapa(conn, etapa: int) -> dict:
    e = _leer_etapas(conn, etapa)
    if not e:
        raise HTTPException(404, "Etapa no encontrada.")
    return e[0]


def _exigir_responsables(conn, nuevos: dict[str, bool], cuantos: int, ya_estaban: dict[str, bool]) -> None:
    if len(nuevos) < cuantos:
        raise HTTPException(422, "No repita la misma persona.")
    personas = {p["empleado_id"]: p for p in conn.execute("SELECT empleado_id, nombre, activo FROM empleados").fetchall()}
    for eid in nuevos:
        if eid not in personas:
            raise HTTPException(422, "Esa persona no existe.")
        if not personas[eid]["activo"] and eid not in ya_estaban:
            raise HTTPException(422, f"{personas[eid]['nombre']} está inactivo: elija a otra persona.")


@router.get("/proceso")
def proceso(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return _leer_etapas(conn)


@router.put("/proceso/{etapa}")
def editar_etapa(etapa: int, datos: EtapaCambio, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Reemplaza los responsables. Las etapas no se agregan, quitan ni reordenan."""
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        actual = _leer_etapa(conn, etapa)
        _exigir_version(actual["version"], datos.version)
        habia = {p["id"]: p["via_grupo"] for p in actual["responsables"]}
        quedan = {p.id: p.via_grupo for p in datos.responsables}
        _exigir_responsables(conn, quedan, len(datos.responsables), habia)
        antes = {"nombre": actual["nombre"], "participa_cliente": bool(actual["participa_cliente"])}
        despues = {k: getattr(datos, k) for k in antes if getattr(datos, k) != antes[k]}
        antes = {k: antes[k] for k in despues}
        if despues:
            conn.execute("UPDATE etapas_proceso SET nombre = ?, participa_cliente = ? WHERE etapa = ?", (datos.nombre, datos.participa_cliente, etapa))
        if quedan != habia:
            conn.execute("DELETE FROM etapa_responsables WHERE etapa = ?", (etapa,))
            conn.executemany("INSERT INTO etapa_responsables (etapa, empleado_id, via_grupo) VALUES (?, ?, ?)",
                             [(etapa, eid, via_grupo) for eid, via_grupo in quedan.items()])
            despues["secciones"] = "responsables"
        if despues:
            auditar(conn, u["id"], "editar_etapa", "etapas_proceso", etapa, antes, despues)
        version = _leer_etapa(conn, etapa)["version"]
    return {"etapa": etapa, "version": version}
