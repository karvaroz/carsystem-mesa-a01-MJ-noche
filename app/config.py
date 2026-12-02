"""Configuración leída de variables de entorno o de un archivo .env (nunca versionado)."""
import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env(ruta: Path) -> None:
    """Carga KEY=VALUE de .env sin pisar variables ya definidas en el entorno."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip())


def _int(nombre: str, defecto: int) -> int:
    valor = os.environ.get(nombre, "").strip()
    return int(valor) if valor else defecto


def _float_o_none(nombre: str) -> float | None:
    valor = os.environ.get(nombre, "").strip()
    return float(valor) if valor else None


@dataclass(frozen=True)
class Config:
    db_path: Path
    data_dir: Path
    secret_key: str
    gemini_api_key: str
    gemini_model: str
    make_webhook_url: str
    vigencia_dias: int
    margen_minimo_pct: int
    roas_umbral: float | None
    seguimiento_minutos: int
    sesion_horas: int
    intentos_login: int
    bloqueo_minutos: int
    limite_solicitudes_10min: int
    kpi_token: str
    https: bool
    app_url: str


def cargar_config() -> Config:
    _cargar_env(RAIZ / ".env")
    secret = os.environ.get("SECRET_KEY", "").strip()
    if not secret:
        # Sin clave configurada se genera una por proceso: los enlaces de baja dejan de
        # valer al reiniciar, pero nunca se usa una clave por defecto conocida.
        import secrets

        secret = secrets.token_urlsafe(32)
    return Config(
        db_path=Path(os.environ.get("CARSYSTEM_DB", str(RAIZ / "carsystem.db"))),
        data_dir=Path(os.environ.get("CARSYSTEM_DATA", str(RAIZ / "data"))),
        secret_key=secret,
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip(),
        make_webhook_url=os.environ.get("MAKE_WEBHOOK_URL", "").strip(),
        vigencia_dias=_int("VIGENCIA_DIAS", 7),
        margen_minimo_pct=_int("MARGEN_MINIMO_PCT", 20),
        roas_umbral=_float_o_none("ROAS_UMBRAL"),
        seguimiento_minutos=_int("SEGUIMIENTO_MINUTOS", 2),
        sesion_horas=_int("SESION_HORAS", 8),
        intentos_login=_int("INTENTOS_LOGIN", 5),
        bloqueo_minutos=_int("BLOQUEO_MINUTOS", 15),
        limite_solicitudes_10min=_int("LIMITE_SOLICITUDES_10MIN", 20),
        kpi_token=os.environ.get("KPI_TOKEN", "").strip(),
        https=os.environ.get("HTTPS", "0").strip() == "1",
        # URL pública con la que se arman los enlaces de los correos (restablecer, baja).
        # Nunca se toma del encabezado Host de la petición.
        app_url=os.environ.get("APP_URL", "http://127.0.0.1:8000").strip().rstrip("/"),
    )
