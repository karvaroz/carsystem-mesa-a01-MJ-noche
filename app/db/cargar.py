"""Prepara la base en el modelo carsystem v3 + migraciones y completa los datos propios de la aplicación (ADR-007).

Lo ejecuta el dueño de las tablas (python -m app.db.cargar), con DATABASE_URL_ADMIN si la API usa otro rol.
Es idempotente: sobre una base que ya tiene v3 (p. ej. Supabase) solo aplica lo que falte.
Los CSV oficiales vienen en UTF-8 con BOM: se leen con utf-8-sig. No se cargan teléfonos ni personas de contacto (SEC-05).
"""
import csv
import sys

from app.config import Config, cargar_config
from app.db.conexion import conectar, preparar_base, transaccion

ESPERADO = {
    "productos": 12,
    "existencias": 12,
    "clientes": 12,
    "hist_cotizaciones": 96,
    "hist_ventas": 44,
    "hist_interacciones": 204,
    "hist_pqr": 10,
    "hist_publicaciones": 22,
}

# Pueden crecer cuando gerencia agrega productos o clientes: el conteo de la carga es un mínimo. Las demás tablas son exactas.
MINIMOS = {"productos", "existencias", "clientes"}


def conteo_correcto(tabla: str, real: int, esperado: int) -> bool:
    return real >= esperado if tabla in MINIMOS else real == esperado


def _leer(cfg: Config, nombre: str) -> list[dict]:
    with open(cfg.data_dir / nombre, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _num(valor: str | None):
    valor = (valor or "").strip()
    return int(valor) if valor else None


def _completar_datos_app(conn, cfg: Config) -> None:
    """Datos que la aplicación necesita y v3 no trae. Cada paso solo inserta o completa lo que falta."""
    # Descuento por segmento (DD-01, 2026-12-01): Taller 5 %, Particular 0 %.
    if not conn.execute("SELECT 1 FROM reglas_precio WHERE tipo = 'segmento' AND segmento = 'Taller'").fetchone():
        conn.execute("INSERT INTO reglas_precio (tipo, segmento, porcentaje, vigente_desde)"
                     " VALUES ('segmento', 'Taller', 5, '2026-01-01T00:00:00Z')")
    # Margen mínimo: la base lo exige con precio_minimo(). Lo siembra la migración v8; MARGEN_MINIMO_PCT solo si no hay regla activa.
    if not conn.execute("SELECT 1 FROM reglas_precio WHERE tipo = 'margen_minimo' AND activo").fetchone():
        conn.execute("INSERT INTO reglas_precio (tipo, porcentaje, vigente_desde) VALUES ('margen_minimo', ?, '2026-01-01T00:00:00Z')",
                     (cfg.margen_minimo_pct,))
    if not conn.execute("SELECT 1 FROM conocimiento LIMIT 1").fetchone():
        conn.executemany("INSERT INTO conocimiento (pregunta, respuesta) VALUES (?, ?)",
                         [(k["pregunta"], k["respuesta"]) for k in _leer(cfg, "conocimiento.csv")])
    # Cifras del embudo por campaña (campanas.csv): columnas agregadas en v4.
    for c in _leer(cfg, "campanas.csv"):
        conn.execute(
            "UPDATE campanas SET contactos_registrados = COALESCE(contactos_registrados, ?),"
            " cotizaciones_con_origen = COALESCE(cotizaciones_con_origen, ?), ventas_con_origen = COALESCE(ventas_con_origen, ?),"
            " valor_ventas_con_origen_cop = COALESCE(valor_ventas_con_origen_cop, ?) WHERE campana_id = ?",
            (_num(c.get("contactos_registrados")), _num(c.get("cotizaciones_con_origen")), _num(c.get("ventas_con_origen")),
             _num(c.get("valor_ventas_con_origen_cop")), c["campana_id"]))
    for c in _leer(cfg, "campanas_propias.csv"):
        conn.execute(
            "INSERT INTO campanas (campana_id, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado, inversion_cop)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (campana_id) DO NOTHING",
            (c["campana_id"], c["nombre"], c["canal"], c["tipo"], c["fecha_inicio"], c["fecha_fin"],
             c["objetivo_declarado"], int(c["inversion_cop"] or 0)))


def cargar(cfg: Config) -> bool:
    """Devuelve True si creó la base v3 desde cero, False si ya existía (solo se aplicó lo que faltaba)."""
    conn = conectar(cfg, cfg.database_url_admin or cfg.database_url)
    try:
        nueva = preparar_base(conn)
        with transaccion(conn):
            _completar_datos_app(conn, cfg)
        return nueva
    finally:
        conn.close()


def verificar(cfg: Config) -> dict[str, tuple[int, int]]:
    conn = conectar(cfg)
    try:
        return {t: (conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], n) for t, n in ESPERADO.items()}
    finally:
        conn.close()


if __name__ == "__main__":
    config = cargar_config()
    creada = cargar(config)
    print("Base v3 creada y migrada." if creada else "La base ya tenía v3; se aplicó solo lo que faltaba.")
    errores = 0
    for tabla, (real, esperado) in verificar(config).items():
        ok = conteo_correcto(tabla, real, esperado)
        errores += not ok
        meta = f"esperado {esperado} o más" if tabla in MINIMOS else f"esperado {esperado}"
        print(f"  {'OK ' if ok else 'ERR'} {tabla}: {real} ({meta})")
    sys.exit(1 if errores else 0)
