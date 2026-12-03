"""Horario de atención y plazo de llamada al cliente (automatizacion_ia_make.md §5.4).

Lun–vie 7:30–18:00 y sáb 7:30–13:00, hora de Bogotá; domingos y festivos, cerrado. Es la única copia del horario: también la
usa el indicador de horas hábiles. Los festivos son un parámetro obligatorio: quien los olvide falla, en vez de ignorarlos.
"""
from datetime import date, datetime, timedelta, timezone

BOGOTA = timezone(timedelta(hours=-5))
HORARIO = {0: (7.5, 18), 1: (7.5, 18), 2: (7.5, 18), 3: (7.5, 18), 4: (7.5, 18), 5: (7.5, 13)}
MINUTOS_PARA_LLAMAR = 15
DIAS_DE_BUSQUEDA = 30
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")

Festivos = frozenset[date]


def festivos_de(conn) -> Festivos:
    """Todos los de la base. Es la única función de este módulo que la lee; las demás son puras."""
    return frozenset(date.fromisoformat(f["fecha"]) for f in conn.execute("SELECT fecha FROM festivos").fetchall())


def turno(dia: date, festivos: Festivos) -> tuple[float, float] | None:
    """Horas de apertura y cierre de ese día de Bogotá, o None si está cerrado."""
    return None if dia in festivos else HORARIO.get(dia.weekday())


def en_horario(momento: datetime, festivos: Festivos) -> bool:
    local = momento.astimezone(BOGOTA)
    horas = turno(local.date(), festivos)
    return horas is not None and horas[0] <= local.hour + local.minute / 60 < horas[1]


def siguiente_apertura(momento: datetime, festivos: Festivos) -> datetime:
    local = momento.astimezone(BOGOTA)
    dia = local.replace(hour=0, minute=0, second=0, microsecond=0)
    for _ in range(DIAS_DE_BUSQUEDA + 1):  # hoy y los 30 días que siguen
        horas = turno(dia.date(), festivos)
        if horas:
            abre = dia + timedelta(hours=horas[0])
            if abre > local:
                return abre
        dia += timedelta(days=1)
    raise RuntimeError("Horario sin días hábiles")


def cierre_siguiente_dia(momento: datetime, festivos: Festivos) -> datetime:
    """Hora de cierre del siguiente día de atención: hasta cuándo se apartan las unidades de un pedido web (PD-03)."""
    dia = momento.astimezone(BOGOTA).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while not (horas := turno(dia.date(), festivos)):  # termina: los festivos son un conjunto finito
        dia += timedelta(days=1)
    return dia + timedelta(hours=horas[1])


def llamar_antes_de(momento: datetime, festivos: Festivos) -> datetime:
    """En horario: 15 minutos después. Fuera de horario: la siguiente apertura (7:30)."""
    if en_horario(momento, festivos):
        return momento.astimezone(BOGOTA) + timedelta(minutes=MINUTOS_PARA_LLAMAR)
    return siguiente_apertura(momento, festivos)


def texto_plazo(momento: datetime, festivos: Festivos) -> str:
    """Frase para el cliente, p. ej. «en los próximos 15 minutos» o «el lunes desde las 7:30 a. m.»."""
    if en_horario(momento, festivos):
        return f"en los próximos {MINUTOS_PARA_LLAMAR} minutos"
    apertura = siguiente_apertura(momento, festivos)
    faltan = (apertura.date() - momento.astimezone(BOGOTA).date()).days
    cuando = "mañana" if faltan == 1 else f"el {DIAS[apertura.weekday()]}"
    if faltan >= 7:  # el día de la semana solo se entendería como el más cercano
        cuando += f" {apertura.day} de {MESES[apertura.month - 1]}"
    return f"{cuando} desde las 7:30 a. m."
