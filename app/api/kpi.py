"""Indicadores para Power BI (R2-11, KPI-01…09). Solo lectura y sin datos personales (SR-07).

Si KPI_TOKEN está configurado se exige ?token=… (DD-11); si no, el endpoint es abierto (uso local).
/api/kpi/publico alimenta la página /indicadores/ y solo lo lee gerencia (decisión del dueño, 2026-12-03; antes era abierto).
"""
import csv
import hmac
import statistics
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.agente.horario import BOGOTA, Festivos, festivos_de, turno
from app.auth.seguridad import requiere_rol
from app.db.conexion import filas
from app.deps import obtener_cfg, obtener_conn
from app.reglas import campanas

router = APIRouter(prefix="/api/kpi", tags=["indicadores"])
gerencia = requiere_rol("gerencia")

CAMPOS_PUBLICOS = ("id", "nombre", "linea_base", "valor_actual", "meta", "sentido", "n")
CAMPANA_PUBLICA = ("campana_id", "nombre", "tipo", "inversion_cop", "embudo", "valor_ventas_cop", "roas", "costo_por_venta_cop",
                   "conversion_pct", "talleres", "ventas_recuperadas")
INDICADORES_PUBLICOS = ("KPI-01", "KPI-02", "KPI-03", "KPI-04", "KPI-05", "KPI-06")
SEGUNDOS_PUBLICO = 60
_reloj = time.monotonic


def _dt(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def horas_habiles(inicio: datetime, fin: datetime, festivos: Festivos) -> float:
    """Horas dentro del horario de atención entre dos instantes; un festivo cuenta como un domingo."""
    if fin <= inicio:
        return 0.0
    a, b = inicio.astimezone(BOGOTA), fin.astimezone(BOGOTA)
    total = 0.0
    dia = a.replace(hour=0, minute=0, second=0, microsecond=0)
    while dia <= b:
        horas = turno(dia.date(), festivos)
        if horas:
            h0, h1 = horas
            apertura = dia + timedelta(hours=h0)
            cierre = dia + timedelta(hours=h1)
            ini, fi = max(a, apertura), min(b, cierre)
            if fi > ini:
                total += (fi - ini).total_seconds() / 3600
        dia += timedelta(days=1)
    return total


def _pct(num, den):
    return round(100.0 * num / den, 1) if den else None


def _metas(cfg) -> dict:
    try:
        with open(cfg.data_dir / "metas.csv", encoding="utf-8-sig", newline="") as f:
            return {r["kpi"]: r for r in csv.DictReader(f)}
    except FileNotFoundError:
        return {}


def _autorizar(cfg, token: str | None):
    if cfg.kpi_token and not (token and hmac.compare_digest(token, cfg.kpi_token)):
        raise HTTPException(401, "Token de indicadores inválido.")


def calcular(conn, cfg) -> dict:
    hist = conn.execute("SELECT horas_respuesta, estado FROM hist_cotizaciones").fetchall()
    base_horas = statistics.median(r["horas_respuesta"] for r in hist)
    base_cierre = _pct(sum(r["estado"] == "Ganada" for r in hist), len(hist))
    pedidos = conn.execute("SELECT origen_contacto FROM hist_interacciones WHERE motivo = 'Solicitud de cotización'").fetchall()
    base_origen = _pct(sum(r["origen_contacto"] not in ("", None, "No registrado") for r in pedidos), len(pedidos))

    sols = filas(conn.execute(
        "SELECT s.solicitud_id AS id, s.estado, s.respuesta_automatica AS automatica, s.origen, s.campana_id, s.first_message_at, s.price_sent_at, c.segmento"
        " FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id").fetchall())
    con_precio = [s for s in sols if s["price_sent_at"]]
    corridas = [(_dt(s["price_sent_at"]) - _dt(s["first_message_at"])).total_seconds() / 3600 for s in con_precio]
    festivos = festivos_de(conn)
    habiles = [horas_habiles(_dt(s["first_message_at"]), _dt(s["price_sent_at"]), festivos) for s in con_precio]
    cerradas = [s for s in sols if s["estado"] in ("ganada", "perdida")]
    ganadas = [s for s in cerradas if s["estado"] == "ganada"]

    rec = filas(conn.execute(
        "SELECT r.solicitud_id, r.version_ab, MAX(r.recuperada::int) AS recuperada, s.estado FROM recordatorios r"
        " JOIN solicitudes s ON s.solicitud_id = r.solicitud_id WHERE r.enviado_en IS NOT NULL"
        " GROUP BY r.solicitud_id, r.version_ab, s.estado").fetchall())
    cruzada = {r[0] for r in conn.execute("SELECT DISTINCT solicitud_id FROM solicitud_items WHERE es_venta_cruzada")}

    segmentos = {}
    for seg in ("Taller", "Particular"):
        h = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN h.estado = 'Ganada' THEN 1 ELSE 0 END) FROM hist_cotizaciones h JOIN clientes c ON c.cliente_id = h.cliente_id"
            " WHERE c.segmento = ?", (seg,)).fetchone()
        cs = [s for s in cerradas if s["segmento"] == seg]
        segmentos[seg] = {"linea_base": _pct(h[1] or 0, h[0]), "valor_actual": _pct(sum(s["estado"] == "ganada" for s in cs), len(cs)),
                          "cerradas": len(cs)}
    ab = {}
    for v in ("A", "B"):
        rv = [r for r in rec if r["version_ab"] == v]
        ab[v] = {"enviadas": len(rv), "conversion": _pct(sum(r["estado"] == "ganada" for r in rv), len(rv))}

    metas = _metas(cfg)

    def ind(kpi, nombre, base, actual, **extra):
        m = metas.get(kpi, {})
        return {"id": kpi, "nombre": nombre, "linea_base": base, "valor_actual": actual,
                "meta": float(m["meta"]) if m.get("meta") else None, "sentido": m.get("sentido"), **extra}

    return {
        "generado_en": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "indicadores": [
            ind("KPI-01", "Tiempo hasta el precio (mediana, horas corridas)", base_horas,
                round(statistics.median(corridas), 2) if corridas else None,
                horas_habiles=round(statistics.median(habiles), 2) if habiles else None, n=len(corridas)),
            ind("KPI-02", "Respuestas automáticas (%)", 0.0, _pct(sum(s["automatica"] for s in sols), len(sols)), n=len(sols)),
            ind("KPI-03", "Tasa de cierre (%)", base_cierre, _pct(len(ganadas), len(cerradas)), n=len(cerradas)),
            ind("KPI-04", "Cotizaciones con origen registrado (%)", base_origen,
                _pct(sum(bool(s["origen"] or s["campana_id"]) for s in sols), len(sols)), n=len(sols)),
            ind("KPI-05", "Recuperadas tras recordatorio (%)", None, _pct(sum(r["recuperada"] for r in rec), len(rec)), n=len(rec)),
            ind("KPI-06", "Ventas con venta cruzada (%)", None, _pct(sum(s["id"] in cruzada for s in ganadas), len(ganadas)),
                n=len(ganadas)),
            ind("KPI-07", "Conversión por segmento (%)", None, None, por_segmento=segmentos),
            ind("KPI-08", "ROAS por campaña", None, None, por_campana=campanas.metricas(conn)),
            ind("KPI-09", "Conversión por versión A/B del recordatorio (%)", None, None, por_version=ab),
        ],
    }


@router.get("")
def indicadores(token: str | None = Query(None, max_length=128), conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    _autorizar(cfg, token)
    return calcular(conn, cfg)


@router.get("/publico")
def publico(request: Request, conn=Depends(obtener_conn), cfg=Depends(obtener_cfg), u=Depends(gerencia)):
    """Resumen para gerencia. Se calcula como máximo una vez por minuto, sin importar cuántas visitas haya."""
    guardado = getattr(request.app.state, "kpi_publico", None)
    if guardado and _reloj() - guardado[0] < SEGUNDOS_PUBLICO:
        return guardado[1]
    d = calcular(conn, cfg)
    por_id = {i["id"]: i for i in d["indicadores"]}
    datos = {
        "generado_en": d["generado_en"],
        # Lista cerrada de campos: un dato nuevo en calcular() no sale solo.
        "indicadores": [{c: por_id[k][c] for c in CAMPOS_PUBLICOS} for k in INDICADORES_PUBLICOS],
        "segmentos": [{"segmento": s, **v} for s, v in por_id["KPI-07"]["por_segmento"].items()],
        "campanas": [{c: x[c] for c in CAMPANA_PUBLICA} for x in por_id["KPI-08"]["por_campana"]],
        "versiones": [{"version": v, "enviadas": x["enviadas"], "conversion": x["conversion"]} for v, x in por_id["KPI-09"]["por_version"].items()],
    }
    request.app.state.kpi_publico = (_reloj(), datos)
    return datos


@router.get("/solicitudes")
def solicitudes(token: str | None = Query(None, max_length=128), conn=Depends(obtener_conn), cfg=Depends(obtener_cfg)):
    """Filas para Power BI, sin nombre, correo ni mensaje."""
    _autorizar(cfg, token)
    rows = filas(conn.execute(
        "SELECT s.solicitud_id AS id, s.canal, c.segmento, s.campana_id, s.origen, s.estado, s.respuesta_automatica AS automatica,"
        " s.first_message_at,"
        " s.price_sent_at, s.valor_cotizado, ci.valor_cop AS valor_venta, ci.motivo AS motivo_perdida"
        " FROM solicitudes s JOIN clientes c ON c.cliente_id = s.cliente_id LEFT JOIN cierres ci ON ci.solicitud_id = s.solicitud_id"
        " ORDER BY s.solicitud_id").fetchall())
    for r in rows:
        if r["price_sent_at"]:
            r["horas_hasta_precio"] = round((_dt(r["price_sent_at"]) - _dt(r["first_message_at"])).total_seconds() / 3600, 3)
    return rows
