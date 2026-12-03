"""Análisis de marketing para gerencia (DESIGN-MKT-01 §5, TASK-MKT-03): campañas con umbral de ROAS, grupos de clientes,
margen por referencia y punto de reorden. Solo lectura; reutiliza campanas.metricas y las reglas de app.reglas.precio."""
import math
from datetime import date

from app.reglas import campanas, precio
from app.reglas.ventas import VENTAS

GRUPOS = ("Alto valor", "Recurrentes", "Compra única", "Sin compras recientes", "Sin compras")
DIAS_DEMANDA = 92  # julio a septiembre, la ventana del documento de Marketing


def umbral_roas(conn, cfg) -> float | None:
    """ROAS_UMBRAL si está configurado; si no, 1 ÷ margen mínimo del precio (27 % → 3,70). Sin margen no hay umbral."""
    if cfg.roas_umbral is not None:
        return cfg.roas_umbral
    m = precio.margen_minimo(conn, cfg)  # sobre el costo y sin redondear: 20 % da 6,00, no 5,99
    return round((100 + m) / m, 2) if m > 0 else None


def estado_roas(roas: float | None, umbral: float | None) -> str:
    if roas is None or umbral is None:
        return "na"
    a, b = round(roas, 2), round(umbral, 2)
    return "verde" if a > b else "amarillo" if a == b else "rojo"


def grupo(compras: int, valor: int, dias: int | None) -> str:
    if compras == 0:
        return "Sin compras"
    if dias is not None and dias <= 15 and compras >= 4 and valor > 2_000_000:
        return "Alto valor"
    if dias is not None and dias <= 30 and compras >= 2:
        return "Recurrentes"
    if compras == 1:
        return "Compra única"
    return "Sin compras recientes"


def _pct(num, den):
    return round(100.0 * num / den, 1) if den else None


def _campanas(conn, umbral: float | None, del_precio: float) -> list[dict]:
    resultado = []
    for m in campanas.metricas(conn):
        ventas = m["embudo"]["ventas"]
        costo_maximo = round(m["valor_ventas_cop"] / ventas * del_precio / 100) if ventas else None
        resultado.append({**m, "costo_maximo_venta_cop": costo_maximo, "estado": estado_roas(m["roas"], umbral)})
    return resultado


def _clientes(conn, corte: date) -> list[dict]:
    """Compras y cotizaciones hasta el corte; quien cotizó y no compró entra con cero compras y sin días."""
    dia = corte.isoformat()
    compras = {r["cliente_id"]: r for r in conn.execute(
        f"SELECT cliente_id, COUNT(*) AS n, SUM(valor_cop)::bigint AS valor, MAX(fecha) AS ultima FROM ({VENTAS}) v"
        " WHERE fecha <= ?::date GROUP BY cliente_id", (dia,)).fetchall()}
    # Las cotizaciones del sistema cuentan cuando están cerradas (KPI-07), en el día de Bogotá del cierre.
    cotiz = {r["cliente_id"]: r for r in conn.execute(
        "SELECT cliente_id, COUNT(*) AS n, COUNT(*) FILTER (WHERE ganada) AS ganadas FROM ("
        " SELECT cliente_id, fecha, estado = 'Ganada' AS ganada FROM hist_cotizaciones"
        " UNION ALL SELECT s.cliente_id, (ci.creado_en AT TIME ZONE 'America/Bogota')::date, ci.resultado = 'ganada'"
        " FROM cierres ci JOIN solicitudes s ON s.solicitud_id = ci.solicitud_id) q"
        " WHERE fecha <= ?::date GROUP BY cliente_id", (dia,)).fetchall()}
    lista = []
    for c in conn.execute("SELECT cliente_id, nombre, segmento FROM clientes ORDER BY cliente_id").fetchall():
        v, q = compras.get(c["cliente_id"]), cotiz.get(c["cliente_id"])
        if v is None and q is None:
            continue
        n, valor = (v["n"], v["valor"]) if v else (0, 0)
        dias = (corte - date.fromisoformat(v["ultima"])).days if v else None
        lista.append({"cliente_id": c["cliente_id"], "nombre": c["nombre"], "segmento": c["segmento"], "compras": n,
                      "valor_cop": valor, "dias": dias, "grupo": grupo(n, valor, dias),
                      "_cotizaciones": q["n"] if q else 0, "_ganadas": q["ganadas"] if q else 0})
    return lista


def _segmentos(clientes: list[dict]) -> list[dict]:
    total = sum(c["valor_cop"] for c in clientes)
    salida = []
    for g in GRUPOS:
        cs = [c for c in clientes if c["grupo"] == g]
        valor, cotizaciones, ganadas = sum(c["valor_cop"] for c in cs), sum(c["_cotizaciones"] for c in cs), sum(c["_ganadas"] for c in cs)
        salida.append({"grupo": g, "clientes": len(cs), "compras": sum(c["compras"] for c in cs), "valor_cop": valor,
                       "valor_pct": _pct(valor, total) if cs else None, "cotizaciones": cotizaciones, "ganadas": ganadas,
                       "conversion_pct": _pct(ganadas, cotizaciones)})
    return salida


def _referencias(conn, margen: float) -> list[dict]:
    unidades = {r["sku"]: r["n"] for r in conn.execute("SELECT sku, SUM(cantidad)::bigint AS n FROM hist_ventas GROUP BY sku").fetchall()}
    salida = []
    for r in conn.execute(
            "SELECT p.sku, p.nombre, p.precio_cop, e.costo_promedio_cop, e.stock_minimo, e.tiempo_reposicion_dias,"
            " COALESCE(s.saldo, 0) AS existencias FROM productos p JOIN existencias e ON e.sku = p.sku"
            " LEFT JOIN saldo_actual s ON s.sku = p.sku ORDER BY p.sku").fetchall():
        # Multiplicar antes de dividir: al revés, un resultado entero puede quedar una fracción arriba y pedir una unidad más.
        reorden = math.ceil(unidades.get(r["sku"], 0) * r["tiempo_reposicion_dias"] / DIAS_DEMANDA) + r["stock_minimo"]
        salida.append({"sku": r["sku"], "producto": r["nombre"],
                       "margen_lista_pct": round(100.0 * (r["precio_cop"] - r["costo_promedio_cop"]) / r["precio_cop"], 2),
                       "descuento_maximo_pct": round(precio.capacidad_pct(r["precio_cop"], r["costo_promedio_cop"], margen), 2),
                       "existencias": r["existencias"], "punto_reorden": reorden, "reponer": r["existencias"] <= reorden})
    return salida


def resumen(conn, cfg, corte: date) -> dict:
    margen = precio.margen_minimo(conn, cfg)
    del_precio = precio.margen_del_precio(margen)
    clientes, umbral = _clientes(conn, corte), umbral_roas(conn, cfg)
    return {"corte": corte.isoformat(), "margen": {"sobre_costo_pct": margen, "del_precio_pct": del_precio},
            "roas_umbral": umbral, "campanas": _campanas(conn, umbral, del_precio),
            "segmentos": _segmentos(clientes),
            "clientes": [{k: v for k, v in c.items() if not k.startswith("_")} for c in clientes],
            "referencias": _referencias(conn, margen)}
