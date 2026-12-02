"""Crea un usuario del equipo. La contraseña se pide sin mostrarla y nunca se guarda en el repositorio (SR-15).

Uso:  python -m scripts.crear_usuario --usuario gerente --rol gerencia
      python -m scripts.crear_usuario --si-no-hay      (lo usa el script de arranque)
"""
import argparse
import getpass
import sys

from app.auth.seguridad import MIN_LONGITUD_CONTRASENA, hash_contrasena
from app.config import cargar_config
from app.db.cargar import cargar
from app.db.conexion import ahora, auditar, conectar


def crear(conn, usuario: str, rol: str, contrasena: str, correo: str | None = None) -> None:
    t = ahora()
    cur = conn.execute("INSERT INTO usuarios (usuario, hash_contrasena, rol, correo, creado_en, actualizado_en) VALUES (?, ?, ?, ?, ?, ?)"
                       " RETURNING id",
                       (usuario, hash_contrasena(contrasena), rol, correo.lower() if correo else None, t, t))
    auditar(conn, None, "crear_usuario_consola", "usuarios", cur.fetchone()["id"], None, {"usuario": usuario, "rol": rol})


def pedir_contrasena(usuario: str) -> str:
    while True:
        c1 = getpass.getpass(f"Contraseña para '{usuario}' (mínimo {MIN_LONGITUD_CONTRASENA} caracteres): ")
        if len(c1) < MIN_LONGITUD_CONTRASENA:
            print("Muy corta.")
            continue
        if c1 != getpass.getpass("Repítala: "):
            print("No coinciden.")
            continue
        return c1


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--usuario")
    p.add_argument("--rol", choices=["asesor", "gerencia"])
    p.add_argument("--correo", help="Correo para recuperar la contraseña y recibir avisos (opcional)")
    p.add_argument("--si-no-hay", action="store_true", help="Crea gerencia y asesor solo si no hay usuarios")
    a = p.parse_args()
    cfg = cargar_config()
    cargar(cfg)
    conn = conectar(cfg)
    if a.si_no_hay:
        if conn.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]:
            return 0
        print("No hay usuarios. Cree uno de gerencia y uno de asesor (entregue las claves por el formulario docente).")
        for usuario, rol in (("gerencia", "gerencia"), ("asesor", "asesor")):
            crear(conn, usuario, rol, pedir_contrasena(usuario))
            print(f"  Usuario '{usuario}' ({rol}) creado.")
        return 0
    if not a.usuario or not a.rol:
        p.error("Indique --usuario y --rol, o use --si-no-hay")
    if conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (a.usuario,)).fetchone():
        print("Ese usuario ya existe.")
        return 1
    crear(conn, a.usuario.lower(), a.rol, pedir_contrasena(a.usuario), a.correo)
    print("Usuario creado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
