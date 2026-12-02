"""Respaldo y restauración de la base PostgreSQL (SEC-07, SR-13, ADR-005).

No necesita pg_dump: exporta cada tabla del esquema a un archivo JSON con Python.

  python -m scripts.respaldo                              crea respaldos/carsystem-AAAAMMDD-HHMMSS.json
  python -m scripts.respaldo --restaurar F --esquema E    restaura F en el esquema E (vacío o inexistente)
  python -m scripts.respaldo --restaurar F --reemplazar   borra el esquema configurado y restaura F (detenga la app)
  python -m scripts.respaldo --probar                     respalda, restaura en un esquema temporal y compara conteos
"""
import argparse
import dataclasses
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

from psycopg import sql

from app.config import RAIZ, Config, cargar_config
from app.db.conexion import SCHEMA, conectar, crear_esquema, transaccion

# Orden de creación del esquema = orden válido para insertar respetando las llaves foráneas.
TABLAS = re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA.read_text(encoding="utf-8"))


def respaldar(cfg: Config, destino_dir: Path) -> Path:
    destino_dir.mkdir(exist_ok=True)
    destino = destino_dir / f"carsystem-{datetime.now():%Y%m%d-%H%M%S}.json"
    conn = conectar(cfg)
    try:
        # Una sola transacción REPEATABLE READ: copia consistente aunque la aplicación esté escribiendo.
        conn.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        datos = {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}").fetchall()] for t in TABLAS}  # nombres fijos
        conn.execute("COMMIT")
    finally:
        conn.close()
    destino.write_text(json.dumps({"tablas": datos}, ensure_ascii=False), encoding="utf-8")
    return destino


def _esquema_con_datos(cfg: Config) -> bool:
    conn = conectar(cfg)
    try:
        existe = conn.execute("SELECT 1 FROM pg_tables WHERE schemaname = ? AND tablename = 'meta'", (cfg.db_schema,)).fetchone()
        return bool(existe and conn.execute("SELECT 1 FROM meta LIMIT 1").fetchone())
    finally:
        conn.close()


def restaurar(respaldo: Path, cfg: Config, reemplazar: bool = False) -> None:
    datos = json.loads(respaldo.read_text(encoding="utf-8"))["tablas"]
    conn = conectar(cfg)
    try:
        if not reemplazar and _esquema_con_datos(cfg):
            raise SystemExit(f"El esquema {cfg.db_schema} ya tiene datos: use --esquema con uno nuevo o --reemplazar.")
        # Todo en una transacción (el DDL de PostgreSQL es transaccional): si algo falla, el esquema anterior queda intacto.
        with transaccion(conn):
            if reemplazar:
                conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(cfg.db_schema)))
            crear_esquema(conn, cfg.db_schema)
            conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(sql.Identifier(cfg.db_schema)))
            conn.execute("DELETE FROM meta")  # crear_esquema ya anotó la versión; el respaldo trae la suya
            for tabla in TABLAS:
                filas = datos.get(tabla, [])
                if not filas:
                    continue
                columnas = list(filas[0])
                conn.executemany(
                    f"INSERT INTO {tabla} ({', '.join(columnas)}) OVERRIDING SYSTEM VALUE"
                    f" VALUES ({', '.join('?' for _ in columnas)})",
                    [[f[c] for c in columnas] for f in filas])
                if "id" in columnas:  # la identidad sigue desde el mayor id restaurado
                    conn.execute(f"SELECT setval(pg_get_serial_sequence('{tabla}', 'id'), (SELECT MAX(id) FROM {tabla}))")
    finally:
        conn.close()


def conteos(cfg: Config) -> dict:
    conn = conectar(cfg)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}
    finally:
        conn.close()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--restaurar", type=Path)
    p.add_argument("--esquema")
    p.add_argument("--reemplazar", action="store_true")
    p.add_argument("--probar", action="store_true")
    a = p.parse_args()
    cfg = cargar_config()
    if a.restaurar:
        destino = dataclasses.replace(cfg, db_schema=a.esquema) if a.esquema else cfg
        restaurar(a.restaurar, destino, reemplazar=a.reemplazar)
        print(f"Restaurado {a.restaurar} → esquema {destino.db_schema}")
        return 0
    copia = respaldar(cfg, RAIZ / "respaldos")
    print(f"Respaldo creado: {copia}")
    if a.probar:
        prueba = dataclasses.replace(cfg, db_schema=f"respaldo_prueba_{uuid.uuid4().hex[:8]}")
        try:
            restaurar(copia, prueba)
            iguales = conteos(prueba) == conteos(cfg)
            print("Prueba de restauración:", "OK, mismos conteos" if iguales else "ERROR, conteos distintos", conteos(prueba))
        finally:
            c = conectar(cfg)
            c.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(prueba.db_schema)))
            c.close()
        return 0 if iguales else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
