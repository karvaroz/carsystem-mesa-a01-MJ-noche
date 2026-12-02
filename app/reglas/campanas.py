"""ROAS, costo por venta y embudo por campaña (KPI-08, NEG-02) y alerta de ROAS por Make (NEG-03, BR-10).

ROAS = valor vendido con origen en la campaña / inversión. Con inversión 0 el ROAS no se define (RD-13).
Se suman las ventas del histórico (MKT-01) y las ganadas en el MVP con ese código de campaña.
"""
from app.db.conexion import ahora
from app.integraciones import make


def metricas(conn) -> list[dict]:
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
    for m in metricas(conn):
        if m["roas"] is None or m["roas"] >= cfg.roas_umbral:
            continue
        clave = f"alerta_roas:{m['campana_id']}"
        if conn.execute("SELECT 1 FROM meta WHERE clave = ?", (clave,)).fetchone():
            continue
        if make.enviar(cfg, "alerta_roas", {"campana": m["campana_id"], "nombre": m["nombre"], "roas": m["roas"],
                                            "umbral": cfg.roas_umbral}):
            conn.execute("INSERT INTO meta (clave, valor) VALUES (?, ?)", (clave, ahora()))
            avisadas.append(m["campana_id"])
    return avisadas
