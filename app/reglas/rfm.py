"""Cartera RFM (NEG-11): recencia, frecuencia y valor por cliente, con ventas del histórico y del MVP.

Puntajes 1–3 por terciles. La fecha de referencia es la última venta registrada.
Solo gerencia lo ve (SEC-13).
"""
from datetime import date


def _tercil(valores: list[float], v: float, mayor_mejor: bool = True) -> int:
    orden = sorted(valores)
    n = len(orden)
    pos = sum(1 for x in orden if x < v) / max(n, 1)
    puntaje = 1 if pos < 1 / 3 else 2 if pos < 2 / 3 else 3
    return puntaje if mayor_mejor else 4 - puntaje


def _etiqueta(r: int, f: int, m: int) -> str:
    if r == 3 and f >= 2 and m >= 2:
        return "Campeón"
    if f >= 2 and m >= 2:
        return "Leal" if r >= 2 else "En riesgo"
    if r == 3:
        return "Nuevo o reciente"
    return "Por reactivar"


def calcular(conn) -> list[dict]:
    ventas = conn.execute(
        "SELECT cliente_id, fecha, valor_cop FROM hist_ventas"
        " UNION ALL SELECT s.cliente_id, (ci.creado_en AT TIME ZONE 'UTC')::date, ci.valor_cop FROM cierres ci"
        " JOIN solicitudes s ON s.solicitud_id = ci.solicitud_id WHERE ci.resultado = 'ganada'").fetchall()
    if not ventas:
        return []
    referencia = max(date.fromisoformat(v["fecha"]) for v in ventas)
    por_cliente: dict[str, dict] = {}
    for v in ventas:
        c = por_cliente.setdefault(v["cliente_id"], {"ultima": None, "frecuencia": 0, "valor": 0})
        f = date.fromisoformat(v["fecha"])
        c["ultima"] = max(c["ultima"], f) if c["ultima"] else f
        c["frecuencia"] += 1
        c["valor"] += v["valor_cop"]
    recencias = [(referencia - c["ultima"]).days for c in por_cliente.values()]
    frecs = [c["frecuencia"] for c in por_cliente.values()]
    valores = [c["valor"] for c in por_cliente.values()]
    resultado = []
    for cid, c in por_cliente.items():
        info = conn.execute("SELECT nombre, segmento, condicion_pago FROM clientes WHERE cliente_id = ?", (cid,)).fetchone()
        dias = (referencia - c["ultima"]).days
        r = _tercil(recencias, dias, mayor_mejor=False)
        f = _tercil(frecs, c["frecuencia"])
        m = _tercil(valores, c["valor"])
        resultado.append({
            "cliente_id": cid, "nombre": info["nombre"] if info else None, "segmento": info["segmento"] if info else None,
            "condicion_pago": info["condicion_pago"] if info else None, "dias_desde_ultima": dias,
            "frecuencia": c["frecuencia"], "valor_cop": c["valor"], "r": r, "f": f, "m": m, "grupo": _etiqueta(r, f, m),
        })
    return sorted(resultado, key=lambda x: (-x["valor_cop"]))
