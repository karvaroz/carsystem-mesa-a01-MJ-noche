"""Consulta de la auditoría para personas. La tabla guarda dos cosas: eventos de negocio (registrar_evento, p. ej.
cambiar_precio) y el detalle técnico de cada fila (triggers de v3: INSERT/UPDATE/DELETE). La vista normal muestra una
entrada por acción; detalle=True devuelve todo. Aquí solo se filtra al leer: nada se borra ni se cambia (SR-09).
"""
TECNICAS = "('INSERT', 'UPDATE', 'DELETE')"
# Campos de trabajo interno: un cambio que solo toca estos no es una acción de nadie.
CAMPOS_INTERNOS = ["actualizado_en", "actualizado_por", "intentos_fallidos", "bloqueado_hasta", "envio_pendiente",
                   "urgencia", "borrador_ia", "datos_faltantes", "idempotency_key", "ultima_asignacion"]

# now() es el mismo instante en toda una transacción: una fila de trigger con el creado_en exacto (microsegundos) de un
# evento de negocio Y sobre el mismo registro (o su cierre, conteo o usuario) es el detalle de esa acción. Un cambio en
# otro registro se muestra aunque comparta transacción.
# usuarios: el trigger quita hash_contrasena, así que una contraseña cambiada por fuera de la aplicación se ve como un
# UPDATE sin diferencias. En esa tabla solo se oculta el intento fallido de acceso: sube el contador y nada más cambia.
# borrador_ia: la IA lo escribe una vez, sobre vacío; reemplazar un texto existente sí es un cambio.
# imagenes: una subida que nunca llegó a ser una foto visible (pendiente, rechazada o abandonada) no es una acción.
# Las comparaciones van con IN sobre subconsultas independientes: PostgreSQL las resuelve con una tabla hash, sin recorrer
# la auditoría una vez por fila. COALESCE evita que un registro_id nulo vuelva nula (y oculte) la condición.
# crear_producto y cambiar_producto también esconden las filas de existencias y compatibilidades del mismo SKU (el
# trigger de cada tabla usa el SKU como registro_id). No esconden las de proveedores: un proveedor nuevo se ve.
_EVENTOS = (f"SELECT creado_en, tabla, COALESCE(registro_id, '') FROM auditoria WHERE accion NOT IN {TECNICAS}"
            " UNION ALL SELECT a.creado_en, t.tabla, COALESCE(a.registro_id, '') FROM auditoria a"
            " CROSS JOIN (VALUES ('existencias'), ('compatibilidades')) AS t (tabla)"
            " WHERE a.accion IN ('crear_producto', 'cambiar_producto')")
_VISIBLE = f"""(a.accion NOT IN {TECNICAS} OR (
  (a.creado_en,
   CASE a.tabla WHEN 'cierres' THEN 'solicitudes' WHEN 'conteos_inventario' THEN 'existencias' ELSE a.tabla END,
   COALESCE(CASE a.tabla WHEN 'cierres' THEN a.despues ->> 'solicitud_id' WHEN 'conteos_inventario' THEN a.despues ->> 'sku'
            ELSE a.registro_id END, ''))
  NOT IN ({_EVENTOS} UNION ALL
          SELECT creado_en, 'usuarios', COALESCE(registro_id, '') FROM auditoria WHERE accion = 'login' AND tabla = 'sesiones')
  AND (a.tabla <> 'imagenes' OR a.antes ->> 'estado' IS NOT DISTINCT FROM 'activa' OR a.despues ->> 'estado' IS NOT DISTINCT FROM 'activa')
  AND (a.accion <> 'UPDATE' OR (
    CASE WHEN a.tabla = 'usuarios' THEN NOT COALESCE(
      (a.despues ->> 'intentos_fallidos')::int > (a.antes ->> 'intentos_fallidos')::int
      AND a.despues - 'intentos_fallidos' = a.antes - 'intentos_fallidos', false)
    ELSE EXISTS (SELECT 1 FROM jsonb_each(a.despues) d WHERE d.value IS DISTINCT FROM a.antes -> d.key
      AND (d.key <> ALL(?::text[]) OR (d.key = 'borrador_ia' AND a.antes ->> 'borrador_ia' IS NOT NULL))) END
    AND (a.creado_en, a.tabla, COALESCE(a.registro_id, '')) NOT IN (
      SELECT creado_en, tabla, COALESCE(registro_id, '') FROM auditoria WHERE accion = 'INSERT')))))"""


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
