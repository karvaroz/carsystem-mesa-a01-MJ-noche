"""Piezas del agente de WhatsApp sin base de datos: montos, códigos, horario y correo al vendedor."""
from datetime import date, datetime, timezone

import pytest

from app.agente import codigos, correo_vendedor, horario, montos


# ---------- Revisión de montos (§5.3) ----------

def _valores(texto):
    return [(m.tipo, m.valor) for m in montos.extraer(texto)]


def test_reconoce_formatos_de_dinero():
    assert ("dinero", 1234000) in _valores("Total $1.234.000")
    assert ("dinero", 128000) in _valores("cada una a $ 128.000")
    assert ("dinero", 128000) in _valores("son 128000 pesos")
    assert ("dinero", 59000) in _valores("unos 59 mil")
    assert ("dinero", 1200000) in _valores("como 1,2 millones")
    assert ("dinero", 296150) in _valores("296.150 COP")


def test_reconoce_porcentajes():
    assert ("porcentaje", 5.0) in _valores("tienes 5 % de descuento")
    assert ("porcentaje", 2.5) in _valores("un 2,5% menos")


def test_no_confunde_cantidades_anios_ni_referencias():
    texto = "Tu Logan 2016 lleva 3 filtros FI-601 y la cotización COT-7F3K2; te llamamos en 15 minutos a las 7:30"
    assert montos.extraer(texto) == []


def test_monto_inventado_se_detecta():
    oficiales = {121600, 128000}
    assert montos.no_oficiales("Te queda en $121.600", oficiales, set()) == []
    malos = montos.no_oficiales("Listo, te queda en $1.000", oficiales, set())
    assert [m.valor for m in malos] == [1000]


def test_porcentaje_no_oficial_se_detecta():
    assert montos.no_oficiales("Tienes 5 % por ser taller", set(), {5.0}) == []
    assert [m.valor for m in montos.no_oficiales("Te doy 50 % de descuento", set(), {5.0})] == [50.0]


def test_ataque_con_varias_cifras():
    malos = montos.no_oficiales("Ok: 3 x $1 = $3, total 10 mil", {121600}, set())
    assert {m.valor for m in malos} >= {1, 3, 10000}


# ---------- Códigos COT-XXXXX ----------

def test_codigo_nuevo_cumple_formato_y_varia():
    vistos = {codigos.nuevo() for _ in range(200)}
    assert all(codigos.FORMATO.match(c) for c in vistos)
    assert len(vistos) == 200
    assert not any(ch in c[4:] for c in vistos for ch in "01OIL")


def test_buscar_codigo_en_texto():
    assert codigos.buscar("Hola, quiero continuar con mi cotización cot-7f3k2 gracias") == "COT-7F3K2"
    assert codigos.buscar("Hola, ¿tienen pastillas?") is None
    assert codigos.buscar("COT-7F3K2X") is None  # 6 caracteres no es un código


# ---------- Horario y plazo de llamada ----------

def _utc(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=timezone.utc)


NADA = frozenset()
DIC_8 = frozenset({date(2026, 12, 8)})


def test_en_horario_llama_en_15_minutos():
    martes_10am = _utc(2026, 12, 1, 15, 0)  # 10:00 Bogotá
    assert horario.en_horario(martes_10am, NADA)
    assert horario.llamar_antes_de(martes_10am, NADA).strftime("%H:%M") == "10:15"
    assert horario.texto_plazo(martes_10am, NADA) == "en los próximos 15 minutos"


def test_fuera_de_horario_va_a_la_siguiente_apertura():
    martes_9pm = _utc(2026, 12, 2, 2, 0)  # martes 21:00 Bogotá
    assert not horario.en_horario(martes_9pm, NADA)
    assert horario.llamar_antes_de(martes_9pm, NADA).strftime("%a %H:%M") == "Wed 07:30"
    assert horario.texto_plazo(martes_9pm, NADA) == "mañana desde las 7:30 a. m."


def test_sabado_tarde_pasa_al_lunes():
    sabado_2pm = _utc(2026, 12, 5, 19, 0)  # sábado 14:00 Bogotá (cierra 13:00)
    assert horario.llamar_antes_de(sabado_2pm, NADA).strftime("%a %H:%M") == "Mon 07:30"
    assert horario.texto_plazo(sabado_2pm, NADA) == "el lunes desde las 7:30 a. m."


def test_un_festivo_es_como_un_domingo():  # CA-10
    martes_festivo_10am = _utc(2026, 12, 8, 15, 0)
    assert not horario.en_horario(martes_festivo_10am, DIC_8) and horario.en_horario(martes_festivo_10am, NADA)
    assert horario.llamar_antes_de(martes_festivo_10am, DIC_8).isoformat() == "2026-12-09T07:30:00-05:00"
    assert horario.texto_plazo(martes_festivo_10am, DIC_8) == "mañana desde las 7:30 a. m."


def test_la_vispera_despues_de_cerrar_salta_el_festivo():
    lunes_7pm = _utc(2026, 12, 8, 0, 0)
    assert horario.texto_plazo(lunes_7pm, DIC_8) == "el miércoles desde las 7:30 a. m."


def test_sabado_tarde_con_lunes_festivo_pasa_al_martes():
    sabado_2pm = _utc(2026, 10, 10, 19, 0)
    assert horario.texto_plazo(sabado_2pm, frozenset({date(2026, 10, 12)})) == "el martes desde las 7:30 a. m."


def test_un_cierre_largo_dice_la_fecha():
    cerrado = frozenset(date(2026, 12, d) for d in range(14, 20))  # lunes 14 a sábado 19
    assert horario.texto_plazo(_utc(2026, 12, 14, 15, 0), cerrado) == "el lunes 21 de diciembre desde las 7:30 a. m."


def _fechas(*dias):
    return frozenset(date.fromisoformat(d) for d in dias)


@pytest.mark.parametrize("pedido, hasta, festivos", [
    ("2026-12-02T10:00", "2026-12-03T18:00", NADA),   # miércoles → jueves
    ("2026-12-04T17:00", "2026-12-05T13:00", NADA),   # viernes → sábado
    ("2026-12-05T12:00", "2026-12-07T18:00", NADA),   # sábado → lunes
    ("2026-12-06T09:00", "2026-12-07T18:00", NADA),   # domingo → lunes
    ("2026-12-07T10:00", "2026-12-09T18:00", DIC_8),  # lunes, víspera de festivo → miércoles
    ("2026-12-07T20:00", "2026-12-09T18:00", DIC_8),  # lo mismo, después de cerrar
    ("2026-12-08T10:00", "2026-12-09T18:00", DIC_8),  # el festivo mismo → miércoles
    ("2026-12-09T10:00", "2026-12-10T18:00", DIC_8),  # un festivo pasado no cuenta
    ("2026-10-10T12:00", "2026-10-13T18:00", _fechas("2026-10-12")),  # sábado; domingo y lunes festivo, cerrados → martes
    ("2026-10-11T12:00", "2026-10-13T18:00", _fechas("2026-10-12")),  # el domingo pegado al festivo → martes
    ("2026-12-23T10:00", "2026-12-26T13:00", _fechas("2026-12-24", "2026-12-25")),  # dos festivos seguidos → sábado, hasta la 1
    ("2026-12-24T10:00", "2026-12-28T18:00", _fechas("2026-12-25", "2026-12-26"))])  # dos festivos y un domingo → lunes
def test_cierre_siguiente_dia(pedido, hasta, festivos):
    bogota = lambda t: datetime.fromisoformat(t).replace(tzinfo=horario.BOGOTA)
    assert horario.cierre_siguiente_dia(bogota(pedido), festivos) == bogota(hasta)


def test_cierre_siguiente_dia_cuenta_los_dias_de_bogota():
    miercoles_9pm = _utc(2026, 12, 3, 2, 0)  # en UTC ya es jueves; en Bogotá sigue siendo miércoles
    assert horario.cierre_siguiente_dia(miercoles_9pm, NADA) == _utc(2026, 12, 3, 23, 0)
    lunes_9pm = _utc(2026, 12, 8, 2, 0)  # en UTC ya es el festivo
    assert horario.cierre_siguiente_dia(lunes_9pm, DIC_8) == _utc(2026, 12, 9, 23, 0)


def test_los_festivos_son_obligatorios():
    for f in (horario.cierre_siguiente_dia, horario.texto_plazo, horario.llamar_antes_de, horario.siguiente_apertura, horario.en_horario):
        with pytest.raises(TypeError):
            f(_utc(2026, 12, 1, 15, 0))


# ---------- Correo al vendedor ----------

def _datos(**cambios):
    d = dict(
        codigo="COT-7F3K2", cliente_nombre="Ana María Pérez", segmento="Taller", wa_id="573001112233",
        cliente_correo="ana@example.com", vehiculo="Renault Logan 2016",
        items=[correo_vendedor.ItemCorreo("FI-601", "Filtro de aire", 3, 56050, "Taller 5 %", 168150),
               correo_vendedor.ItemCorreo("FR-102", "Disco de freno", 1, 128000, None, 128000)],
        total=296150, vigencia_hasta=_utc(2026, 12, 8, 15, 0), llamar_antes_de=_utc(2026, 12, 1, 15, 15),
        enlace_bandeja="http://127.0.0.1:8000/bandeja/", cambios=["Agregó 2 FI-601"], promociones=["Taller 5 %"],
        resumen_ia="Pregunta por entrega hoy.", objeciones_ia="Le parece caro el disco.",
        ultimos_mensajes=[("cliente", "¿Llega hoy?"), ("agente", "Te confirma el vendedor.")])
    d.update(cambios)
    return correo_vendedor.DatosCorreo(**d)


def test_asunto_del_correo():
    c = correo_vendedor.armar(_datos())
    assert c["asunto"] == "🟢 Llamar ya · COT-7F3K2 · Taller · $296.150 · Ana (Renault Logan 2016)"


def test_cuerpo_tiene_contacto_items_y_marca_lo_de_la_ia():
    h = correo_vendedor.armar(_datos())["html"]
    assert 'href="tel:+573001112233"' in h and "https://wa.me/573001112233" in h
    assert "$168.150" in h and "$296.150" in h and "Taller 5 %" in h
    assert h.count("(resumen generado por IA)") == 2
    assert "http://127.0.0.1:8000/bandeja/" in h


def test_texto_del_cliente_se_escapa():
    h = correo_vendedor.armar(_datos(resumen_ia='<script>alert(1)</script>',
                                     ultimos_mensajes=[("cliente", '<img src=x onerror=alert(1)>')]))["html"]
    assert "<script>" not in h and "<img" not in h
    assert "&lt;script&gt;" in h


def test_asunto_sin_saltos_de_linea():
    c = correo_vendedor.armar(_datos(cliente_nombre="Ana\r\nBcc: otro@example.com"))
    assert "\n" not in c["asunto"] and "\r" not in c["asunto"]
