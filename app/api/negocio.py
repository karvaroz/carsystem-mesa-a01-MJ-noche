"""Datos del negocio que se administran desde la interfaz: clientes, campañas y preguntas de la IA.

Escribe solo gerencia. El personal busca clientes para cotizarles; el correo del cliente nunca sale por aquí (SR-18)."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.api.solicitudes import bloquear_altas, correo_de_otro, exigir_ley_1581, insertar_cliente, validar_correo
from app.auth.seguridad import requiere_rol
from app.db.conexion import auditar, fila, filas, transaccion
from app.deps import obtener_cfg, obtener_conn
from app.ia import gemini
from app.ia.gemini import menciona_precio
from app.integraciones import seguimiento

router = APIRouter(prefix="/api", tags=["negocio"])
personal = requiere_rol("asesor", "gerencia")
gerencia = requiere_rol("gerencia")


class Estricto(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------- Clientes ----------

CLIENTE = ("SELECT cliente_id AS id, nombre, segmento, ciudad, condicion_pago, dias_credito, correo IS NOT NULL AS tiene_correo"
           " FROM clientes")


@router.get("/clientes")
def clientes(q: str | None = Query(None, max_length=80), conn=Depends(obtener_conn), u=Depends(personal)):
    """Hasta 100 clientes por nombre, código o ciudad."""
    patron = "%" + (q or "").strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return filas(conn.execute(CLIENTE + " WHERE nombre ILIKE ? OR cliente_id ILIKE ? OR ciudad ILIKE ? ORDER BY nombre, cliente_id LIMIT 100",
                              (patron, patron, patron)).fetchall())


class ClienteCambio(Estricto):
    nombre: str = Field(min_length=2, max_length=80)
    segmento: Literal["Taller", "Particular"]
    ciudad: str | None = Field(None, max_length=60)
    dias_credito: int = Field(ge=0, le=120)  # 0 = contado
    correo: str | None = Field(None, max_length=120)  # al corregir: sin el campo se conserva; null lo quita

    @field_validator("correo")
    @classmethod
    def _correo(cls, v: str | None) -> str | None:
        return validar_correo(v)


class ClienteNuevo(ClienteCambio):
    acepta_ley_1581: bool

    @field_validator("acepta_ley_1581")
    @classmethod
    def _ley(cls, v: bool) -> bool:
        return exigir_ley_1581(v)


@router.post("/clientes", status_code=201)
def crear_cliente(datos: ClienteNuevo, conn=Depends(obtener_conn), u=Depends(gerencia)):
    """Alta sin cotización. El asesor sigue creando clientes al registrar un pedido."""
    with transaccion(conn, usuario_id=u["id"]):
        correo_de_otro(conn, datos.correo)
        cid = insertar_cliente(conn, datos.nombre, datos.segmento, datos.correo, datos.ciudad or None, datos.dias_credito)
        # Sin nombre ni correo: la auditoría no se puede borrar (Ley 1581).
        auditar(conn, u["id"], "crear_cliente", "clientes", cid, None,
                {"segmento": datos.segmento, "ciudad": datos.ciudad or None, "dias_credito": datos.dias_credito})
    return {"id": cid}


@router.put("/clientes/{cliente_id}")
def cambiar_cliente(cliente_id: str, datos: ClienteCambio, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    trae_correo = "correo" in datos.model_fields_set
    with transaccion(conn, usuario_id=u["id"]):
        if trae_correo:
            bloquear_altas(conn)
        antes = fila(conn.execute("SELECT nombre, segmento, ciudad, dias_credito, correo FROM clientes WHERE cliente_id = ? FOR UPDATE",
                                  (cliente_id,)).fetchone())
        if antes is None:
            raise HTTPException(404, "Cliente no encontrado.")
        nuevo = datos.model_dump() | {"ciudad": datos.ciudad or None}
        if not trae_correo or datos.correo == (antes["correo"] or "").lower():
            nuevo["correo"] = antes["correo"]
        cambios = {k: v for k, v in nuevo.items() if v != antes[k]}
        if "correo" in cambios:
            correo_de_otro(conn, nuevo["correo"])
        if cambios:
            conn.execute("UPDATE clientes SET nombre = ?, segmento = ?, ciudad = ?, dias_credito = ?, condicion_pago = ?, correo = ?"
                         " WHERE cliente_id = ?",
                         (nuevo["nombre"], nuevo["segmento"], nuevo["ciudad"], nuevo["dias_credito"],
                          "Crédito" if nuevo["dias_credito"] else "Contado", nuevo["correo"], cliente_id))
            if nuevo["correo"] and not antes["correo"]:
                seguimiento.reprogramar_cliente(conn, cfg, cliente_id)
            # La auditoría no se puede borrar: del nombre y del correo solo queda qué pasó, no el dato personal (Ley 1581).
            de, a = {k: antes[k] for k in cambios if k != "nombre"}, dict(cambios)
            if "nombre" in a:
                a["nombre"] = "corregido"
            if "correo" in a:
                de["correo"] = "registrado" if antes["correo"] else None
                a["correo"] = "quitado" if not nuevo["correo"] else "corregido" if antes["correo"] else "agregado"
            auditar(conn, u["id"], "cambiar_cliente", "clientes", cliente_id, de, a)
    return {"id": cliente_id}


# ---------- Campañas ----------

# Las del expediente traen contactos_registrados: son la línea base del tablero y no se editan.
CAMPANA = ("SELECT campana_id AS id, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado AS objetivo, inversion_cop,"
           " contactos_registrados IS NULL AS editable FROM campanas")


class Campana(Estricto):
    nombre: str = Field(min_length=3, max_length=80)
    canal: str = Field(min_length=2, max_length=40)
    tipo: Literal["Pauta", "Orgánico", "Difusión", "Perfil local"]
    fecha_inicio: date
    fecha_fin: date
    objetivo: str | None = Field(None, max_length=200)
    inversion_cop: int = Field(ge=0, le=1_000_000_000)

    @model_validator(mode="after")
    def _fechas(self):
        if self.fecha_fin < self.fecha_inicio:
            raise ValueError("La fecha final es anterior a la inicial.")
        return self

    def valores(self) -> tuple:
        return (self.nombre, self.canal, self.tipo, self.fecha_inicio, self.fecha_fin, self.objetivo or None, self.inversion_cop)


@router.get("/campanas")
def campanas(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(CAMPANA + " ORDER BY campana_id DESC").fetchall())


@router.post("/campanas", status_code=201)
def crear_campana(datos: Campana, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):  # bloqueo: dos altas a la vez no toman el mismo código
        numero = conn.execute("SELECT COALESCE(MAX(substr(campana_id, 5)::int), 0) + 1 FROM campanas WHERE campana_id ~ '^CMP-[0-9]{2}$'").fetchone()[0]
        if numero > 99:
            raise HTTPException(409, "No hay más códigos de campaña disponibles.")
        cid = f"CMP-{numero:02d}"
        conn.execute("INSERT INTO campanas (campana_id, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado, inversion_cop)"
                     " VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (cid, *datos.valores()))
        auditar(conn, u["id"], "crear_campana", "campanas", cid, None, datos.model_dump(mode="json"))
    return {"id": cid}


@router.put("/campanas/{cid}")
def editar_campana(cid: str, datos: Campana, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = fila(conn.execute(CAMPANA + " WHERE campana_id = ?", (cid,)).fetchone())
        if antes is None:
            raise HTTPException(404, "Campaña no encontrada.")
        if not antes["editable"]:
            raise HTTPException(409, "Esta campaña es del expediente: es la línea base del tablero y no se edita.")
        conn.execute("UPDATE campanas SET nombre = ?, canal = ?, tipo = ?, fecha_inicio = ?, fecha_fin = ?, objetivo_declarado = ?,"
                     " inversion_cop = ? WHERE campana_id = ?", (*datos.valores(), cid))
        auditar(conn, u["id"], "editar_campana", "campanas", cid, antes, datos.model_dump(mode="json"))
    return {"id": cid}


# ---------- Preguntas de la IA (base de conocimiento, NEG-05) ----------

MAX_ACTIVAS = 40  # todas las activas viajan en cada consulta a Gemini
PREGUNTA = "SELECT conocimiento_id AS id, pregunta, respuesta, version, activo FROM conocimiento"


class Pregunta(Estricto):
    pregunta: str = Field(min_length=5, max_length=200)
    respuesta: str = Field(min_length=5, max_length=600)
    activo: bool = True

    @field_validator("pregunta", "respuesta")
    @classmethod
    def _sin_precios(cls, v: str) -> str:
        """La IA no recibe precios (SR-05); además, un borrador que los repita se descarta."""
        if menciona_precio(v):
            raise ValueError("No escriba precios, descuentos ni números largos: el precio siempre lo calcula el sistema.")
        return v


def _cupo(conn, datos: Pregunta, excepto: int | None = None) -> None:
    activas = conn.execute("SELECT COUNT(*) FROM conocimiento WHERE activo AND conocimiento_id IS DISTINCT FROM ?", (excepto,)).fetchone()[0]
    if datos.activo and activas >= MAX_ACTIVAS:
        raise HTTPException(409, f"Ya hay {MAX_ACTIVAS} preguntas activas, el máximo. Desactive una primero.")


@router.get("/conocimiento")
def conocimiento(conn=Depends(obtener_conn), u=Depends(gerencia)):
    return filas(conn.execute(PREGUNTA + " ORDER BY conocimiento_id").fetchall())


@router.post("/conocimiento", status_code=201)
def crear_pregunta(datos: Pregunta, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        _cupo(conn, datos)
        pid = conn.execute("INSERT INTO conocimiento (pregunta, respuesta, activo) VALUES (?, ?, ?) RETURNING conocimiento_id",
                           (datos.pregunta, datos.respuesta, datos.activo)).fetchone()["conocimiento_id"]
        auditar(conn, u["id"], "crear_pregunta", "conocimiento", pid, None, datos.model_dump())
    return {"id": pid}


@router.put("/conocimiento/{pid}")
def editar_pregunta(pid: int, datos: Pregunta, conn=Depends(obtener_conn), u=Depends(gerencia)):
    with transaccion(conn, inmediata=True, usuario_id=u["id"]):
        antes = fila(conn.execute(PREGUNTA + " WHERE conocimiento_id = ?", (pid,)).fetchone())
        if antes is None:
            raise HTTPException(404, "Pregunta no encontrada.")
        _cupo(conn, datos, pid)
        texto_nuevo = (datos.pregunta, datos.respuesta) != (antes["pregunta"], antes["respuesta"])
        conn.execute("UPDATE conocimiento SET pregunta = ?, respuesta = ?, activo = ?, version = version + ? WHERE conocimiento_id = ?",
                     (datos.pregunta, datos.respuesta, datos.activo, int(texto_nuevo), pid))
        auditar(conn, u["id"], "editar_pregunta", "conocimiento", pid, antes, datos.model_dump())
    return {"id": pid}


@router.get("/instrucciones-ia")
def instrucciones(u=Depends(gerencia)):
    """Las de las respuestas sugeridas en la bandeja. Se lee el mismo archivo que usa la IA, en cada petición."""
    return {"archivo": gemini.PROMPT.name, "texto": gemini.PROMPT.read_text(encoding="utf-8")}
