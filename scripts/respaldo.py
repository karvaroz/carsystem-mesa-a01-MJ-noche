"""Respaldo y restauración de la base carsystem v3 (SEC-07, SR-13, ADR-007).

No necesita pg_dump: exporta cada tabla a JSON con el propio PostgreSQL (row_to_json) y restaura con
json_populate_recordset, que convierte cada valor a su tipo (boolean, timestamptz, jsonb…).

  python -m scripts.respaldo                       crea respaldos/carsystem-AAAAMMDD-HHMMSS.json
  python -m scripts.respaldo --restaurar F --destino URL
                                                   restaura F en la base de URL, que no debe tener el esquema carsystem
  python -m scripts.respaldo --probar              respalda, restaura en una base temporal y compara conteos
                                                   (requiere superusuario; en Supabase y en RDS no se puede)
"""
import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import conninfo, sql

from app.config import RAIZ, Config, cargar_config
from app.db.conexion import ESQUEMA, MIGRACIONES, VERSION, conectar, preparar_base, version_esquema


def _tablas(conn) -> list[str]:
    return [r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = ? AND table_type = 'BASE TABLE'"
        " ORDER BY table_name", (ESQUEMA,)).fetchall()]


def respaldar(cfg: Config, destino_dir: Path) -> Path:
    destino_dir.mkdir(exist_ok=True)
    destino = destino_dir / f"carsystem-{datetime.now():%Y%m%d-%H%M%S}.json"
    conn = conectar(cfg, cfg.database_url_admin or cfg.database_url)
    try:
        # Una sola transacción REPEATABLE READ: copia consistente aunque la aplicación esté escribiendo.
        conn.execute("BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY")
        datos = {"version_esquema": version_esquema(conn), "tablas": {}}
        for t in _tablas(conn):
            filas = conn.execute(sql.SQL("SELECT COALESCE(json_agg(row_to_json(x)), '[]')::text FROM {} x")
                                 .format(sql.Identifier(t))).fetchone()[0]
            datos["tablas"][t] = json.loads(filas)
        conn.execute("COMMIT")
    finally:
        conn.close()
    destino.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return destino


def restaurar(respaldo: Path, cfg: Config, url_destino: str) -> None:
    """Restaura en una base sin el esquema carsystem. Todo en una transacción: si falla, no queda nada a medias."""
    datos = json.loads(respaldo.read_text(encoding="utf-8"))
    conn = conectar(cfg, url_destino)
    try:
        if version_esquema(conn):
            raise SystemExit("La base destino ya tiene el esquema carsystem: restaure en una base vacía.")
        with conn._conn.transaction():
            preparar_base(conn, con_datos=False)
            conn.execute("DELETE FROM meta")  # el respaldo trae los suyos
            conn.execute("SET LOCAL session_replication_role = replica")  # sin triggers de auditoría ni orden de llaves
            for tabla, filas in datos["tablas"].items():
                if not filas:
                    continue
                # Solo las columnas que trae el respaldo: las que la base agregó después conservan su valor por defecto.
                en_respaldo = set().union(*(f.keys() for f in filas))
                columnas = [r[0] for r in conn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?"
                    " AND is_generated = 'NEVER' ORDER BY ordinal_position", (ESQUEMA, tabla)).fetchall() if r[0] in en_respaldo]
                lista = sql.SQL(", ").join(map(sql.Identifier, columnas))
                conn.execute(sql.SQL("INSERT INTO {t} ({c}) OVERRIDING SYSTEM VALUE SELECT {c} FROM json_populate_recordset(null::{t}, {j}::json)")
                             .format(t=sql.Identifier(tabla), c=lista, j=sql.Literal(json.dumps(filas))))
            conn.execute(sql.SQL("SET search_path TO {}, pg_temp").format(sql.Identifier(ESQUEMA)))
            # Las identidades siguen desde el mayor valor restaurado, antes de las migraciones: las filas que estas insertan (y su auditoría) no deben chocar.
            for r in conn.execute(
                    "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = ? AND is_identity = 'YES'",
                    (ESQUEMA,)).fetchall():
                tabla, columna = r[0], r[1]
                conn.execute(sql.SQL("SELECT setval(pg_get_serial_sequence({q}, {c}), GREATEST((SELECT MAX({col}) FROM {t}), 1),"
                                     " (SELECT MAX({col}) FROM {t}) IS NOT NULL)")
                             .format(q=sql.Literal(f"{ESQUEMA}.{tabla}"), c=sql.Literal(columna), col=sql.Identifier(columna),
                                     t=sql.Identifier(tabla)))
            # Un respaldo de una versión anterior queda en la versión actual: se reaplican las migraciones (idempotentes).
            conn.execute("SET LOCAL session_replication_role = origin")
            for _numero, migracion in MIGRACIONES:
                conn.executescript(migracion.read_text(encoding="utf-8"))
    finally:
        conn.close()


def conteos(cfg: Config, url: str | None = None) -> dict:
    conn = conectar(cfg, url)
    try:
        return {t: conn.execute(sql.SQL("SELECT COUNT(*) FROM {}").format(sql.Identifier(t))).fetchone()[0] for t in _tablas(conn)}
    finally:
        conn.close()


def comparar(origen: dict, destino: dict, version_respaldo: int, version_codigo: int = VERSION) -> tuple[bool, list[str]]:
    """(correcto, líneas para mostrar). Con la misma versión, los conteos deben ser iguales. Al restaurar un respaldo de una
    versión anterior se aplican las migraciones, que pueden agregar filas y tablas, pero nunca deben quitarlas."""
    anterior = version_respaldo < version_codigo
    errores, agregado = [], []
    for t in sorted(origen.keys() | destino.keys()):
        antes, despues = origen.get(t), destino.get(t)
        if antes == despues:
            continue
        if not anterior or despues is None or (antes is not None and despues < antes):
            errores.append(f"  {t}: {'no está' if antes is None else antes} en la base, {'no está' if despues is None else despues} en la copia")
        elif antes is None:
            agregado.append(f"  {t}: tabla nueva, {despues} filas")
        else:
            agregado.append(f"  {t}: {despues - antes} más ({antes} → {despues})")
    if errores:
        return False, ["ERROR, conteos distintos", *errores]
    if agregado:
        return True, [f"OK, no falta ninguna fila. El respaldo es de la versión {version_respaldo} y la copia quedó en la"
                      f" {version_codigo}: las migraciones agregaron", *agregado]
    return True, ["OK, mismos conteos"]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--restaurar", type=Path)
    p.add_argument("--destino", help="URL de una base sin el esquema carsystem")
    p.add_argument("--probar", action="store_true")
    a = p.parse_args()
    cfg = cargar_config()
    if a.restaurar:
        if not a.destino:
            raise SystemExit("Indique --destino con la URL de la base donde restaurar.")
        restaurar(a.restaurar, cfg, a.destino)
        print(f"Restaurado {a.restaurar}")
        return 0
    copia = respaldar(cfg, RAIZ / "respaldos")
    print(f"Respaldo creado: {copia}")
    if a.probar:
        admin_url = cfg.database_url_admin or cfg.database_url
        nombre = f"respaldo_prueba_{uuid.uuid4().hex[:8]}"
        with psycopg.connect(admin_url, autocommit=True) as c:
            c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(nombre)))
        try:
            url = conninfo.make_conninfo(admin_url, dbname=nombre)
            restaurar(copia, cfg, url)
            version = json.loads(copia.read_text(encoding="utf-8"))["version_esquema"]
            correcto, lineas = comparar(conteos(cfg, admin_url), conteos(cfg, url), version)
            print("Prueba de restauración:", "\n".join(lineas))
        finally:
            with psycopg.connect(admin_url, autocommit=True) as c:
                c.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(nombre)))
        return 0 if correcto else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
