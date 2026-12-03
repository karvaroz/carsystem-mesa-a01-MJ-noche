"""Consulta común de ventas: las del histórico (expediente) y los cierres ganados del sistema, en días de Bogotá."""
VENTAS = ("SELECT fecha, cliente_id, valor_cop, sku || ' × ' || cantidad AS detalle, NULL::bigint AS solicitud_id FROM hist_ventas"
          " UNION ALL SELECT (ci.creado_en AT TIME ZONE 'America/Bogota')::date, s.cliente_id, ci.valor_cop,"
          " (SELECT string_agg(i.sku || ' × ' || i.cantidad, ', ' ORDER BY i.item_id) FROM solicitud_items i WHERE i.solicitud_id = s.solicitud_id),"
          " s.solicitud_id FROM cierres ci JOIN solicitudes s ON s.solicitud_id = ci.solicitud_id WHERE ci.resultado = 'ganada'")
