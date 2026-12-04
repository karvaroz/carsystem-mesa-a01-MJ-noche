# Preguntas de producto por WhatsApp, sin cotización (demostración)

**Estado:** aprobado por Karina Vargas Rios en el chat («Approve, build it») · 3 de diciembre de 2026 · cambio pequeño

## Para qué

En la demostración, quien escribe «¿tienen pastillas de freno?» debe recibir nombres, disponibilidad y precio de lista, y el camino para cotizar. Hoy solo recibe «arma tu cotización en la web».

**No se busca:** crear cotizaciones o pedidos desde WhatsApp, usar IA para estas preguntas, ni cambiar la conversación de quien ya tiene cotización.

## Enfoques

| Enfoque | A favor | En contra |
|---|---|---|
| **A. La API busca y arma el texto (propuesto)** | Un solo cambio en la API; Make no cambia; sin gasto de IA; ningún precio sale de la IA | Entiende palabras del catálogo, no frases libres |
| B. La IA responde con el catálogo como contexto | Conversación más natural | API, instrucciones y Make; más créditos; riesgo de datos inventados |
| C. Lista fija escrita en Make | Nada que desplegar | Precios que quedan viejos |

## Comportamiento

Solo cambia la rama de `entrada` (`app/agente/servicio.py`) para un número **sin cotización vinculada** que escribe **sin código**. La respuesta sigue siendo `modo: respuesta_fija`.

1. Sale un producto solo si el mensaje nombra su pieza (la primera palabra del nombre: pastillas, filtro, disco…), sin importar mayúsculas, tildes ni plurales. «Kit» necesita además otra palabra del nombre. De cada pieza salen los que más palabras comparten. La categoría sola («frenos», «motor») no basta: tras la revisión se vio que devolvía piezas que nadie pidió. Si pide algo trasero, no se ofrece la pieza delantera.
2. Si el mensaje nombra una marca o línea de la tabla de compatibilidades (y, si lo trae, el año), solo salen las referencias compatibles; las que exigen asesor, o cuando solo nombra la marca, dicen «un asesor confirma si le sirve». Una línea numérica solo cuenta pegada a su marca. Toda respuesta recuerda confirmar la compatibilidad al cotizar.
3. Hasta 5 resultados: nombre, referencia, «disponible» o «sin existencias» y «precio de lista $X». Sin cantidades en bodega, como en la web.
4. Cierra con: «Para tu precio final y comprar, cotiza en <web> y toca «Seguir por WhatsApp».»
5. Sin coincidencias: el texto actual, sin cambios.

Ejemplo:

> Esto encontré:
> • Pastillas de freno delanteras (FR-101): disponible, precio de lista $128.000
> Al cotizar confirma que le sirva a tu vehículo.
> Para tu precio final y comprar, cotiza en https://… y toca «Seguir por WhatsApp».

## Seguridad y límites

- Solo datos que el catálogo web ya publica (nombre, disponibilidad, precio de lista). Nada de clientes, costos ni márgenes.
- El mensaje solo se compara en memoria; no se interpola en SQL, no se guarda y no va a ninguna IA.
- No aplica descuentos: el texto dice «precio de lista».
- Cada respuesta gasta las operaciones de Make de una respuesta fija, sin el agente de IA.

## Cómo se comprueba

Pruebas en `tests/test_agente_api.py`: producto encontrado; tildes y plural; filtro por vehículo; referencia que exige asesor; sin coincidencias (texto actual, la prueba existente sigue pasando); máximo 5; sin cantidades ni costos en el texto; número con cotización vinculada, sin cambios.

## Publicación y reversión

La dueña fusiona y lanza *Desplegar*; ningún agente despliega. Para revertir, publicar la versión anterior. No hay migración.

## Para la demostración

- Preguntar desde un número **sin cotización vinculada** y que esté en la lista de destinatarios. El número que ya cotizó sigue con la conversación de su cotización.
- Ensayar después de publicar.

**Límites conocidos:** un solo vehículo y año por mensaje; «mazda3» o «cx30» sin espacio no se reconocen; una marca que no está en la tabla no filtra. No entiende sinónimos («balatas», «pastas»). Una pieza nombrada en una queja también recibe su precio. «Disco de embrague» devuelve el disco de freno, con su nombre completo. «Trasero» en cualquier parte quita todas las piezas delanteras; «de atrás» no se reconoce.

## Cambio: quien ya tiene cotización (3 de diciembre de 2026)

Aprobado por Karina Vargas Rios en el chat («Approve, build it»). El agente respondía «no hay baterías» porque la IA solo veía la cotización y sus alternativas. Ahora, si el mensaje nombra un producto que no está en la cotización, `contexto_json.notas` lo trae (regla 1 a 3 de arriba; el vehículo es el del mensaje o, si no nombra uno, el de la cotización) y su precio de lista cuenta como monto oficial. Make y las instrucciones no cambian. El carrito sigue con sus reglas: no agrega lo que exige asesor. Reemplaza el «no cambiar la conversación de quien ya tiene cotización».

## Cambio: consultas frecuentes sin IA (3 de diciembre de 2026)

Aprobado por Karina Vargas Rios en el chat («Fixed replies, no AI»; «it needs to be able to sell»). Cada producto lleva el enlace a su ficha para pedirlo. Sin cotización vinculada, un mensaje que no nombra un producto se responde por palabra clave (`preguntas._TEMAS`): garantía, horario, asesor, estado de la cotización, qué vendemos o saludo. «Garantía» junto a un producto agrega sus meses. Con la cotización en revisión o cerrada, antes del texto de siempre va el producto, la garantía o el horario preguntado. Make no cambia y no se gasta IA.

**Límites:** entiende palabras, no frases libres; no registra reclamos ni avisa a un asesor; el horario no descuenta festivos; la compra sigue pasando por la web.
