"""Consulta de la auditoría para personas. La tabla guarda dos cosas: eventos de negocio (registrar_evento, p. ej.
cambiar_precio) y el detalle técnico de cada fila (triggers de v3: INSERT/UPDATE/DELETE). La vista normal muestra una
entrada por acción; detalle=True devuelve todo. Aquí solo se filtra al leer: nada se borra ni se cambia (SR-09).
"""
TECNICAS = "('INSERT', 'UPDATE', 'DELETE')"
# Campos de trabajo interno: un cambio que solo toca estos no es una acción de nadie.
CAMPOS_INTERNOS = ["actualizado_en", "actualizado_por", "intentos_fallidos", "bloqueado_hasta", "envio_pendiente",
                   "urgencia", "borrador_ia", "datos_faltantes", "idempotency_key"]

# now() es el mismo instante en toda una transacción: las filas de trigger con el creado_en exacto (microsegundos) de un
# evento de negocio son el detalle de esa misma acción.
_VISIBLE = f"""(a.accion NOT IN {TECNICAS} OR (
  NOT EXISTS (SELECT 1 FROM auditoria e WHERE e.creado_en = a.creado_en AND e.accion NOT IN {TECNICAS})
  AND (a.accion <> 'UPDATE' OR (
    EXISTS (SELECT 1 FROM jsonb_each(a.despues) d WHERE d.value IS DISTINCT FROM a.antes -> d.key AND d.key <> ALL(?::text[]))
    AND NOT EXISTS (SELECT 1 FROM auditoria n WHERE n.creado_en = a.creado_en AND n.accion = 'INSERT'
                    AND n.tabla = a.tabla AND n.registro_id = a.registro_id)))))"""


def consultar(conn, limite: int, desde_id: int | None = None, accion: str | None = None, usuario: str | None = None,
              dia_desde: str | None = None, dia_hasta: str | None = None, detalle: bool = False):
    cond, params = [], []
    if not detalle:
        cond.append(_VISIBLE)
        params.append(CAMPOS_INTERNOS)
    if desde_id:
        cond.append("a.auditoria_id < ?")
        params.append(desde_id)
    if accion:
        cond.append("a.accion = ?")
        params.append(accion)
    if usuario == "sistema":
        cond.append("a.usuario_id IS NULL")
    elif usuario:
        cond.append("us.usuario = ?")
        params.append(usuario)
    if dia_desde:  # días calendario de Bogotá, como los ve la gerencia
        cond.append("a.creado_en >= (?::date)::timestamp AT TIME ZONE 'America/Bogota'")
        params.append(dia_desde)
    if dia_hasta:
        cond.append("a.creado_en < (?::date + 1)::timestamp AT TIME ZONE 'America/Bogota'")
        params.append(dia_hasta)
    return conn.execute(
        "SELECT a.auditoria_id AS id, a.usuario_id, a.accion, a.tabla, a.registro_id, a.antes::text AS antes,"
        " a.despues::text AS despues, a.creado_en, us.usuario FROM auditoria a LEFT JOIN usuarios us ON us.usuario_id = a.usuario_id"
        + (" WHERE " + " AND ".join(cond) if cond else "") + " ORDER BY a.auditoria_id DESC LIMIT ?", (*params, limite)).fetchall()
