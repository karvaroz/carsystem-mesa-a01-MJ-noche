"""Horario de atención y plazo de llamada al cliente (automatizacion_ia_make.md §5.4).

Lun–vie 7:30–18:00 y sáb 7:30–13:00, hora de Bogotá; domingo cerrado. Festivos no se descuentan
(igual que el indicador de horas hábiles).
"""
from datetime import datetime, timedelta, timezone

BOGOTA = timezone(timedelta(hours=-5))
HORARIO = {0: (7.5, 18), 1: (7.5, 18), 2: (7.5, 18), 3: (7.5, 18), 4: (7.5, 18), 5: (7.5, 13)}
MINUTOS_PARA_LLAMAR = 15


def en_horario(momento: datetime) -> bool:
    local = momento.astimezone(BOGOTA)
    if local.weekday() not in HORARIO:
        return False
    abre, cierra = HORARIO[local.weekday()]
    hora = local.hour + local.minute / 60
    return abre <= hora < cierra


def siguiente_apertura(momento: datetime) -> datetime:
    local = momento.astimezone(BOGOTA)
    dia = local.replace(hour=0, minute=0, second=0, microsecond=0)
    for _ in range(8):
        if dia.weekday() in HORARIO:
            abre = dia + timedelta(hours=HORARIO[dia.weekday()][0])
            if abre > local:
                return abre
        dia += timedelta(days=1)
    raise RuntimeError("Horario sin días hábiles")


def cierre_siguiente_dia(momento: datetime) -> datetime:
    """Hora de cierre del siguiente día de atención: hasta cuándo se apartan las unidades de un pedido web (PD-03)."""
    dia = momento.astimezone(BOGOTA).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while dia.weekday() not in HORARIO:
        dia += timedelta(days=1)
    return dia + timedelta(hours=HORARIO[dia.weekday()][1])


def llamar_antes_de(momento: datetime) -> datetime:
    """En horario: 15 minutos después. Fuera de horario: la siguiente apertura (7:30)."""
    if en_horario(momento):
        return momento.astimezone(BOGOTA) + timedelta(minutes=MINUTOS_PARA_LLAMAR)
    return siguiente_apertura(momento)


def texto_plazo(momento: datetime) -> str:
    """Frase para el cliente, p. ej. «en los próximos 15 minutos» o «el lunes desde las 7:30 a. m.»."""
    if en_horario(momento):
        return f"en los próximos {MINUTOS_PARA_LLAMAR} minutos"
    apertura = siguiente_apertura(momento)
    local = momento.astimezone(BOGOTA)
    dias = ["el lunes", "el martes", "el miércoles", "el jueves", "el viernes", "el sábado", "el domingo"]
    cuando = "mañana" if (apertura.date() - local.date()).days == 1 else dias[apertura.weekday()]
    return f"{cuando} desde las 7:30 a. m."
