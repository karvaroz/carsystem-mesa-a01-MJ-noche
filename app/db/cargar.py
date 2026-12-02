"""Crea la base y carga los CSV del expediente una sola vez (idempotente).

Los CSV oficiales vienen en UTF-8 con BOM y fin de línea CRLF: se leen con utf-8-sig.
No se cargan teléfonos ni personas de contacto (SEC-05).
"""
import csv
import sys

from app.config import Config, cargar_config
from app.db.conexion import ahora, conectar, crear_esquema, transaccion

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


def _leer(cfg: Config, nombre: str) -> list[dict]:
    with open(cfg.data_dir / nombre, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _num(valor: str, tipo=int):
    valor = (valor or "").strip()
    return tipo(valor) if valor else None


def _insertar(conn, tabla: str, filas: list[dict], columnas: list[str]) -> None:
    marcas = ", ".join("?" for _ in columnas)
    conn.executemany(
        f"INSERT INTO {tabla} ({', '.join(columnas)}) VALUES ({marcas})",  # nombres fijos del código
        # Celdas vacías del CSV → NULL (PostgreSQL no acepta '' en columnas numéricas, SQLite sí).
        [[(f.get(c) or None) for c in columnas] for f in filas],
    )


def cargar(cfg: Config) -> bool:
    """Devuelve True si cargó datos, False si ya estaban cargados."""
    conn = conectar(cfg)
    try:
        crear_esquema(conn, cfg.db_schema)
        if conn.execute("SELECT 1 FROM meta WHERE clave = 'csv_cargados'").fetchone():
            return False
        t = ahora()
        with transaccion(conn):
            productos = _leer(cfg, "productos.csv")
            for p in productos:
                conn.execute(
                    "INSERT INTO productos (sku, producto, categoria, precio_cop, marca, referencia_fabricante,"
                    " compatibilidad_texto, especificacion, garantia_meses, proveedor, creado_en, actualizado_en)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (p["sku"], p["producto"], p["categoria"], int(p["precio_cop"]), p["marca"],
                     p["referencia_fabricante"], p["compatibilidad"], p["especificacion"],
                     _num(p["garantia_meses"]), p["proveedor"], t, t),
                )
            for c in _leer(cfg, "compatibilidades.csv"):
                conn.execute(
                    "INSERT INTO compatibilidades (sku, marca, linea, anio_desde, anio_hasta, motor, nota, requiere_asesor)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (c["sku"], c["marca"], c["linea"], _num(c["anio_desde"]), _num(c["anio_hasta"]),
                     c["motor"] or None, c["nota"] or None, int(c["requiere_asesor"])),
                )
            for i in _leer(cfg, "inventario.csv"):
                conn.execute(
                    "INSERT INTO existencias (sku, ubicacion, stock_minimo, tiempo_reposicion_dias, costo_promedio_cop)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (i["sku"], i["ubicacion"], int(i["stock_minimo"]), _num(i["tiempo_reposicion_dias"]),
                     int(i["costo_promedio_cop"])),
                )
                # Saldo inicial = conteo físico del 30 de septiembre (decisión K-5).
                conn.execute(
                    "INSERT INTO movimientos_stock (sku, tipo, cantidad, creado_en) VALUES (?, 'saldo_inicial', ?, ?)",
                    (i["sku"], int(i["stock_fisico"]), t),
                )
            for c in _leer(cfg, "clientes.csv"):
                conn.execute(
                    "INSERT INTO clientes (cliente_id, nombre, segmento, condicion_pago, autoriza_datos, creado_en, actualizado_en)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (c["cliente_id"], c["nombre"], c["segmento"], c["condicion_pago"],
                     c["autoriza_tratamiento_datos"] or "No registrado", t, t),
                )
            campanas = _leer(cfg, "campanas.csv") + _leer(cfg, "campanas_propias.csv")
            for c in campanas:
                conn.execute(
                    "INSERT INTO campanas (campana_id, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado,"
                    " inversion_cop, contactos_registrados, cotizaciones_con_origen, ventas_con_origen,"
                    " valor_ventas_con_origen_cop) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (c["campana_id"], c["nombre"], c["canal"], c["tipo"], c["fecha_inicio"], c["fecha_fin"],
                     c["objetivo_declarado"], int(c["inversion_cop"] or 0), _num(c.get("contactos_registrados")),
                     _num(c.get("cotizaciones_con_origen")), _num(c.get("ventas_con_origen")),
                     _num(c.get("valor_ventas_con_origen_cop"))),
                )
            for k in _leer(cfg, "conocimiento.csv"):
                conn.execute("INSERT INTO conocimiento (pregunta, respuesta) VALUES (?, ?)", (k["pregunta"], k["respuesta"]))
            _insertar(conn, "hist_cotizaciones", _leer(cfg, "cotizaciones.csv"),
                      ["cotizacion_id", "fecha", "cliente_id", "sku", "cantidad", "canal", "horas_respuesta",
                       "estado", "motivo_perdida"])
            _insertar(conn, "hist_ventas", _leer(cfg, "ventas.csv"),
                      ["venta_id", "cotizacion_id", "fecha", "cliente_id", "sku", "cantidad", "valor_cop"])
            _insertar(conn, "hist_interacciones", _leer(cfg, "interacciones.csv"),
                      ["interaccion_id", "fecha", "hora_entrada", "canal", "cliente_id", "origen_contacto",
                       "campana_id", "asesor_id", "motivo", "cotizacion_id", "sku_consultado",
                       "minutos_primera_respuesta", "minutos_envio_precio", "resultado"])
            _insertar(conn, "hist_pqr", _leer(cfg, "pqr.csv"),
                      ["pqr_id", "fecha", "cliente_id", "venta_id", "cotizacion_id", "sku", "tipo", "canal",
                       "descripcion", "estado", "dias_resolucion", "responsable"])
            _insertar(conn, "hist_publicaciones", _leer(cfg, "publicaciones.csv"),
                      ["post_id", "fecha", "red", "formato", "tema", "campana_id", "pagada", "alcance",
                       "interacciones", "clics_enlace", "mensajes_directos"])
            # Descuento por segmento por defecto (DD-01, decidido 2026-12-01): Taller 5 %, Particular 0 %.
            conn.execute(
                "INSERT INTO reglas_precio (tipo, segmento, porcentaje, creado_en, actualizado_en)"
                " VALUES ('segmento', 'Taller', 5, ?, ?)", (t, t))
            conn.execute("INSERT INTO meta (clave, valor) VALUES ('csv_cargados', ?)", (t,))
        return True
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
    cargo = cargar(config)
    print("Datos cargados." if cargo else "La base ya tenía los datos; no se cargó nada.")
    errores = 0
    for tabla, (real, esperado) in verificar(config).items():
        ok = real == esperado
        errores += not ok
        print(f"  {'OK ' if ok else 'ERR'} {tabla}: {real} (esperado {esperado})")
    sys.exit(1 if errores else 0)
