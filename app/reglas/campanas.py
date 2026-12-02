"""ROAS, costo por venta y embudo por campaña (KPI-08, NEG-02) y alerta de ROAS por Make (NEG-03, BR-10).

ROAS = valor vendido con origen en la campaña / inversión. Con inversión 0 el ROAS no se define (RD-13).
Se suman las ventas del histórico (MKT-01) y las ganadas en el MVP con ese código de campaña.
Conversión = ventas / cotizaciones. Talleres = talleres distintos que escribieron por la campaña.
Venta recuperada = venta atribuida a la campaña de un cliente que ya había comprado antes de que la campaña empezara.
"""
from app.db.conexion import ahora
from app.integraciones import make


TALLERES = ("SELECT x.campana_id, COUNT(DISTINCT x.cliente_id) AS n FROM (SELECT campana_id, cliente_id FROM hist_interacciones"
            " UNION ALL SELECT campana_id, cliente_id FROM solicitudes) x JOIN clientes c ON c.cliente_id = x.cliente_id"
            " WHERE c.segmento = 'Taller' AND x.campana_id IS NOT NULL GROUP BY x.campana_id")
# La campaña de una venta histórica está en la interacción de su cotización (INT-01), no en VTA-01.
RECUPERADAS = (
    "WITH ventas AS (SELECT v.cliente_id, v.fecha, i.campana_id FROM hist_ventas v LEFT JOIN (SELECT DISTINCT cotizacion_id, campana_id"
    " FROM hist_interacciones WHERE campana_id IS NOT NULL) i ON i.cotizacion_id = v.cotizacion_id"
    " UNION ALL SELECT s.cliente_id, (ci.creado_en AT TIME ZONE 'America/Bogota')::date, s.campana_id FROM cierres ci"
    " JOIN solicitudes s ON s.solicitud_id = ci.solicitud_id WHERE ci.resultado = 'ganada')"
    " SELECT v.campana_id, COUNT(*) AS n FROM ventas v JOIN campanas k ON k.campana_id = v.campana_id"
    " WHERE EXISTS (SELECT 1 FROM ventas a WHERE a.cliente_id = v.cliente_id AND a.fecha < k.fecha_inicio AND a.fecha < v.fecha) GROUP BY v.campana_id")


def metricas(conn) -> list[dict]:
    talleres = {r["campana_id"]: r["n"] for r in conn.execute(TALLERES).fetchall()}
    recuperadas = {r["campana_id"]: r["n"] for r in conn.execute(RECUPERADAS).fetchall()}
    resultado = []
    for c in conn.execute("SELECT * FROM campanas ORDER BY campana_id").fetchall():
        mvp = conn.execute(
            "SELECT COUNT(*) AS solicitudes, SUM(CASE WHEN s.estado = 'ganada' THEN 1 ELSE 0 END) AS ventas, COALESCE(SUM(ci.valor_cop), 0)::BIGINT AS valor"
            " FROM solicitudes s LEFT JOIN cierres ci ON ci.solicitud_id = s.solicitud_id AND ci.resultado = 'ganada'"
            " WHERE s.campana_id = ?", (c["campana_id"],)).fetchone()
        contactos = (c["contactos_registrados"] or 0) + (mvp["solicitudes"] or 0)
        cotizaciones = (c["cotizaciones_con_origen"] or 0) + (mvp["solicitudes"] or 0)
        ventas = (c["ventas_con_origen"] or 0) + (mvp["ventas"] or 0)
        valor = (c["valor_ventas_con_origen_cop"] or 0) + (mvp["valor"] or 0)
        inversion = c["inversion_cop"] or 0
        resultado.append({
            "campana_id": c["campana_id"], "nombre": c["nombre"], "tipo": c["tipo"], "inversion_cop": inversion,
            "embudo": {"contactos": contactos, "cotizaciones": cotizaciones, "ventas": ventas},
            "talleres": talleres.get(c["campana_id"], 0),
            "conversion_pct": round(100.0 * ventas / cotizaciones, 1) if cotizaciones else None,
            "ventas_recuperadas": recuperadas.get(c["campana_id"], 0),
            "valor_ventas_cop": valor,
            "roas": round(valor / inversion, 2) if inversion > 0 else None,
            "costo_por_venta_cop": round(inversion / ventas) if inversion > 0 and ventas else None,
        })
    return resultado


def revisar_alertas(conn, cfg) -> list[str]:
    """Avisa a Make una vez por campaña de pauta cuyo ROAS quede bajo el umbral (ROAS_UMBRAL)."""
    if cfg.roas_umbral is None:
        return []
    avisadas = []
    # Una campaña en curso que aún no vende no es una alerta: el aviso sale una sola vez y se gastaría el primer día.
    en_curso = {r[0] for r in conn.execute("SELECT campana_id FROM campanas WHERE fecha_fin >= (now() AT TIME ZONE 'America/Bogota')::date")}
    for m in metricas(conn):
        if m["roas"] is None or m["roas"] >= cfg.roas_umbral or (m["campana_id"] in en_curso and not m["embudo"]["ventas"]):
            continue
        clave = f"alerta_roas:{m['campana_id']}"
        if conn.execute("SELECT 1 FROM meta WHERE clave = ?", (clave,)).fetchone():
            continue
        if make.enviar(cfg, "alerta_roas", {"campana": m["campana_id"], "nombre": m["nombre"], "roas": m["roas"],
                                            "umbral": cfg.roas_umbral}):
            conn.execute("INSERT INTO meta (clave, valor) VALUES (?, ?)", (clave, ahora()))
            avisadas.append(m["campana_id"])
    return avisadas
