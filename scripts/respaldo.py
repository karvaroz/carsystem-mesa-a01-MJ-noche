"""Respaldo y restauración de SQLite (SEC-07, SR-13).

  python -m scripts.respaldo                 crea respaldos/carsystem-AAAAMMDD-HHMMSS.db
  python -m scripts.respaldo --restaurar F   restaura F (detenga antes la aplicación)
  python -m scripts.respaldo --probar        respalda, restaura en una copia y compara conteos
"""
import argparse
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from app.config import RAIZ, cargar_config

TABLAS = ["productos", "movimientos_stock", "clientes", "solicitudes", "cierres", "usuarios", "auditoria"]


def respaldar(origen: Path, destino_dir: Path) -> Path:
    destino_dir.mkdir(exist_ok=True)
    destino = destino_dir / f"carsystem-{datetime.now():%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(origen) as src, sqlite3.connect(destino) as dst:
        src.backup(dst)  # copia consistente aunque la aplicación esté escribiendo
    return destino


def restaurar(respaldo: Path, destino: Path) -> None:
    with sqlite3.connect(respaldo) as src, sqlite3.connect(destino) as dst:
        src.backup(dst)


def conteos(db: Path) -> dict:
    with sqlite3.connect(db) as c:
        return {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLAS}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--restaurar", type=Path)
    p.add_argument("--probar", action="store_true")
    a = p.parse_args()
    db = cargar_config().db_path
    if a.restaurar:
        restaurar(a.restaurar, db)
        print(f"Restaurado {a.restaurar} → {db}")
        return 0
    copia = respaldar(db, RAIZ / "respaldos")
    print(f"Respaldo creado: {copia}")
    if a.probar:
        with tempfile.TemporaryDirectory() as d:
            prueba = Path(d) / "restaurada.db"
            restaurar(copia, prueba)
            iguales = conteos(prueba) == conteos(db)
            print("Prueba de restauración:", "OK, mismos conteos" if iguales else "ERROR, conteos distintos", conteos(prueba))
            return 0 if iguales else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
