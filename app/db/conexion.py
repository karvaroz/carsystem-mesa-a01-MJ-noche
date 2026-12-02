"""Acceso a SQLite. Solo la API abre la base (R2-05); todas las consultas son parametrizadas (SR-04)."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.config import Config

SCHEMA = Path(__file__).with_name("schema.sql")


def ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def conectar(cfg: Config) -> sqlite3.Connection:
    # Una conexión por petición; FastAPI puede abrirla en un hilo del pool y usarla en otro,
    # pero nunca en dos a la vez, por eso se desactiva la verificación de hilo.
    conn = sqlite3.connect(cfg.db_path, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


@contextmanager
def transaccion(conn: sqlite3.Connection, inmediata: bool = False):
    """BEGIN IMMEDIATE toma el bloqueo de escritura al inicio: evita que dos cierres
    descuenten las mismas existencias a la vez."""
    conn.execute("BEGIN IMMEDIATE" if inmediata else "BEGIN")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def crear_esquema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA.read_text(encoding="utf-8"))
    migrar(conn)


def migrar(conn: sqlite3.Connection) -> None:
    """Migraciones aditivas para bases creadas con una versión anterior (sin pérdida de datos)."""
    columnas = {c[1] for c in conn.execute("PRAGMA table_info(usuarios)")}
    if "correo" not in columnas:  # versión 1 → 2: correo del personal
        conn.execute("ALTER TABLE usuarios ADD COLUMN correo TEXT")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_usuarios_correo ON usuarios (correo) WHERE correo IS NOT NULL")
    conn.execute("INSERT OR REPLACE INTO meta (clave, valor) VALUES ('version_esquema', '2')")


def auditar(conn, usuario_id, accion: str, tabla: str, registro_id, antes=None, despues=None) -> None:
    conn.execute(
        "INSERT INTO auditoria (usuario_id, accion, tabla, registro_id, antes, despues, creado_en)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            usuario_id,
            accion,
            tabla,
            None if registro_id is None else str(registro_id),
            None if antes is None else json.dumps(antes, ensure_ascii=False, default=str),
            None if despues is None else json.dumps(despues, ensure_ascii=False, default=str),
            ahora(),
        ),
    )


def fila(row) -> dict | None:
    return None if row is None else dict(row)


def filas(rows) -> list[dict]:
    return [dict(r) for r in rows]
