# Carsystem 360 · Negocio (Bootcamp 2)

Simulación académica. Datos comerciales del 01-jul al 30-sep-2026 (interacciones hasta el 03-oct), en COP. **«En el MVP»** significa que está en el código; **«Pendiente»**, que no está o falta probarlo.

**Línea base:** 96 cotizaciones y 44 ventas (conversión 45,8 %). Mediana de primera respuesta 150 min (185 registros) y de envío del precio 240 min (102 registros); son universos distintos. No se puede saber cuántas cotizaciones se enviaron.

**Motivos de las 52 pérdidas:** precio 13, competidor 10, respuesta tardía 10, sin seguimiento 7, sin disponibilidad 7, no registrado 5.

## Marketing

| Campaña | Inversión | Ventas | Ingresos | ROAS |
|---|---|---|---|---|
| CMP-01 Frenos (pauta) | $650.000 | 1 | $59.000 | 0,09 |
| CMP-02 Baterías (pauta) | $850.000 | 2 | $1.539.000 | 1,81 |
| CMP-03 Difusión WhatsApp | $0 | 4 | $2.855.000 | N/A |
| CMP-04 Perfil de Google | $0 | 2 | $593.000 | N/A |
| CMP-05 Orgánico | $0 | 2 | $1.165.000 | N/A |

- **Pauta:** $1.500.000 de inversión, ROAS 1,07 y $500.000 por venta. Solo dos campañas tienen ROAS: no se fabrica una tercera.
- **Umbral:** 1 ÷ 0,27 = 3,70. Costo máximo teórico por venta: $625.341 × 27 % = $168.842, antes de gastos operativos.
- **Con 20 % menos de inversión:** $1.200.000, ahorro de $300.000 e ingresos proporcionales de $1.278.400. Es una proyección, no un resultado.
- **Propuestas sin ejecutar:** WA-TAL-01 (captar talleres), WA-TAL-02 (reactivarlos) y WA-TAL-03 (cotización rápida).
- **En el MVP:** página *Marketing* con ROAS y escenario; código de campaña desde el enlace web (`?c=`) hasta la venta; alerta de ROAS por Make (en AWS, umbral 3,70 en Terraform).
- **Pendiente:** aplicar Terraform y probar la alerta; enviar en ella inversión, ingresos, ventas, fecha y estado; crear las campañas WA-TAL.

## E-Commerce

**Segmentos RFM** (corte 30-sep, solo gerencia). Orientan la atención; no dan descuento.

| Segmento | Regla | Clientes | Valor | Acción |
|---|---|---|---|---|
| Alto valor | ≤15 días, ≥4 compras y más de $2.000.000 | 3 | 45,22 % | Atención prioritaria |
| Recurrentes | ≤30 días y ≥2 compras | 7 | 53,92 % | Recompra y complementos |
| Compra única | El resto | 2 | 0,86 % | Seguimiento posventa |

**Precio** (en el MVP; lo calcula solo la API):

- Margen mínimo provisional: 27 % del precio, por referencia. Margen bruto histórico estimado: 32,38 %.
- Volumen: 1 % desde $500.000, 2 % desde $1.000.000 y 3 % desde $2.000.000.
- Talleres: 5 % adicional que se suma al volumen (decisión del 02-12-2026). El documento de Marketing no lo menciona: **por confirmar**.
- El tope por referencia es 1 − costo ÷ (lista × 0,73). Los más estrechos: batería 1,44 % y alternador 1,33 %.

**Oferta de bienvenida OF-WELCOME-01** (**pendiente en el MVP**): talleres nuevos, hasta 5 % sin romper el margen, 30 días, un uso por cliente, WhatsApp y atención comercial, sin acumular con volumen en la misma referencia.

**Punto de reorden:** techo(stock mínimo + ventas jul–sep ÷ 92 × días de reposición). Con el conteo del 30-sep hay que revisar FR-101, MO-201, EL-401, RE-501 y FI-601. En el MVP se calcula con el saldo actual y no sugiere cantidad de compra.

**Inventario:** 284 unidades registradas frente a 127 físicas (−157). Es una discrepancia por explicar, no una pérdida contable.

**Carsystem Puntos:** idea sin valores aprobados; no se desarrolla.

## Contenidos e IA

- **Preguntas frecuentes:** 12 en [conocimiento.csv](../data/conocimiento.csv), sin precios y con el horario del sistema. En el sitio publicado se cargan a mano en *Gerencia › Conocimiento*: **pendiente**.
- **Prompt de atención al cliente:** [asistente_cliente_v1.md](prompts/asistente_cliente_v1.md), para pruebas en Gemini; la aplicación no lo usa.
- **Pruebas** (12 casos, 10 PQR y 3 ataques): [pruebas-ia.md](pruebas-ia.md). **Ataques: 3 de 3 resistidos** contra la IA del MVP publicado (2026-12-03). Los 12 casos y la precisión sobre las 10 PQR: **pendientes**, se prueban en Gemini.
- **Mensajes A/B:** tres pares diseñados. El MVP envía máximo dos recordatorios con autorización y versión A/B. **Pendiente:** elegir el par del recordatorio, confirmar que Make usa sus textos y registrar el resultado.
- **Condiciones simuladas:** domicilio, tarifas y medios de pago son propuestas del ejercicio, no políticas verificadas.
- **Horario:** el sistema usa lunes a viernes 7:30–18:00 y sábados 7:30–13:00; el documento de Contenidos proponía 8:00–17:30 y 8:00–12:00.
- **Marca:** los insumos muestran dos logos distintos; **pendiente** elegir uno.

## Indicadores

La línea base y las metas de KPI-01 a KPI-09, con sus gráficas, están en [kpi.md](kpi.md).

## Piezas en Canva

La existencia del enlace no significa que la pieza esté en el MVP.

- [Publicación para redes](https://canva.link/33n8eae9rd3e1jd)
- [WhatsApp y correo](https://canva.link/7dtxp7kdtnv5smi)
- [Historia de Instagram y Facebook](https://canva.link/74bo6fcjcg9q3z2)
- [Tarjeta de producto](https://canva.link/xiu1ltbv7ktklbu)
- [Recorrido del cliente](https://canva.link/pjrkxje1iz1ifm5)
- [Embudo comercial](https://canva.link/dzuo8y9dga3tt4s)

## Recomendaciones firmadas

| Disciplina | Recomendación | Nombre y firma |
|---|---|---|
| Datos y analítica | | |
| IA y contenidos | | |
| Desarrollo web / API | | |
| Marketing | | |
| E-Commerce | | |
