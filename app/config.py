"""Configuración leída de variables de entorno o de un archivo .env (nunca versionado)."""
import ipaddress
import os
import re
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


def _esquema(nombre: str) -> str:
    """El esquema se usa como identificador SQL: solo minúsculas, dígitos y guion bajo (ADR-005)."""
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", nombre):
        raise ValueError(f"DB_SCHEMA inválido: {nombre!r} (use minúsculas, dígitos y _; p. ej. carsystem)")
    return nombre


def _int(nombre: str, defecto: int) -> int:
    valor = os.environ.get(nombre, "").strip()
    return int(valor) if valor else defecto


def _float_o_none(nombre: str) -> float | None:
    valor = os.environ.get(nombre, "").strip()
    return float(valor) if valor else None


def _nombre_s3(nombre: str, defecto: str = "") -> str:
    """Bucket o región: van en la política de contenido (CSP), así que solo se aceptan minúsculas, dígitos y guiones."""
    valor = os.environ.get(nombre, "").strip() or defecto
    if valor and not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", valor):
        raise ValueError(f"{nombre} inválido: {valor!r} (solo minúsculas, dígitos y guiones)")
    return valor


def _redes(nombre: str) -> tuple[str, ...]:
    """CIDR separados por coma. Se validan al arrancar: un valor inválido impide iniciar la aplicación."""
    redes = []
    for trozo in os.environ.get(nombre, "").split(","):
        trozo = trozo.strip()
        if not trozo:
            continue
        try:
            redes.append(str(ipaddress.ip_network(trozo)))
        except ValueError:
            raise ValueError(f"{nombre} inválido: {trozo!r} (use redes CIDR separadas por coma; p. ej. 10.20.10.0/24,10.20.11.0/24)") from None
    return tuple(redes)


@dataclass(frozen=True)
class Config:
    database_url: str
    database_url_admin: str
    db_schema: str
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
    agente_key: str = ""
    whatsapp_numero: str = ""
    vendedores: tuple = ()
    # Redes de los saltos de confianza (ALB). Vacío = no se confía en ninguna cabecera de cliente.
    redes_proxy: tuple[str, ...] = ()
    # Bucket privado de fotos. Vacío = sin fotos: el resto de la aplicación funciona igual.
    imagenes_bucket: str = ""
    imagenes_region: str = "us-east-2"


def cargar_config() -> Config:
    _cargar_env(RAIZ / ".env")
    secret = os.environ.get("SECRET_KEY", "").strip()
    if not secret:
        # Sin clave configurada se genera una por proceso: los enlaces de baja dejan de
        # valer al reiniciar, pero nunca se usa una clave por defecto conocida.
        import secrets

        secret = secrets.token_urlsafe(32)
    return Config(
        # PostgreSQL (Supabase u otro). Secreto del servidor: nunca con prefijo NEXT_PUBLIC_ (ADR-005).
        database_url=os.environ.get("DATABASE_URL", "").strip(),
        # Dueño de las tablas, solo para python -m app.db.cargar (migraciones). Vacío = la misma DATABASE_URL.
        database_url_admin=os.environ.get("DATABASE_URL_ADMIN", "").strip(),
        # Esquema propio, fuera de "public", que la Data API de Supabase expone a la clave publicable.
        db_schema=_esquema(os.environ.get("DB_SCHEMA", "").strip() or "carsystem"),
        data_dir=Path(os.environ.get("CARSYSTEM_DATA", str(RAIZ / "data"))),
        secret_key=secret,
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        make_webhook_url=os.environ.get("MAKE_WEBHOOK_URL", "").strip(),
        vigencia_dias=_int("VIGENCIA_DIAS", 7),
        margen_minimo_pct=_int("MARGEN_MINIMO_PCT", 37),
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
        # Agente de WhatsApp (automatizacion_ia_make.md): clave que Make envía en X-Agente-Key; sin ella, apagado.
        agente_key=os.environ.get("AGENTE_KEY", "").strip(),
        whatsapp_numero="".join(ch for ch in os.environ.get("WHATSAPP_NUMERO", "") if ch.isdigit()),
        redes_proxy=_redes("REDES_PROXY"),
        # Las credenciales de AWS no se configuran aquí: boto3 usa el rol del servidor (o el perfil local).
        imagenes_bucket=_nombre_s3("IMAGENES_BUCKET"),
        imagenes_region=_nombre_s3("IMAGENES_REGION", "us-east-2"),
        # Vendedores desde .env (personas del equipo, nunca en el repositorio): VENDEDOR_1_NOMBRE, VENDEDOR_1_CORREO, ...
        vendedores=tuple(
            (os.environ[f"VENDEDOR_{n}_NOMBRE"].strip(), os.environ.get(f"VENDEDOR_{n}_CORREO", "").strip().lower())
            for n in range(1, 10) if os.environ.get(f"VENDEDOR_{n}_NOMBRE", "").strip()),
    )
