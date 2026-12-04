# ADR-010 · Descuento por volumen en `reglas_precio` y margen mínimo del 27 % del precio

**Estado:** Aprobado por la dueña; registro APR-MKT-01 firmado el 2026-12-02 (Karina Vargas Rios; alcance DESIGN-MKT-01 y TASK-MKT-01 a 04; vence el 2026-12-12). La aprobación no autoriza fusionar, migrar producción, aplicar Terraform ni desplegar · **Fecha:** 2026-12-02 · **Diseño:** [DESIGN-MKT-01](../../design/DESIGN-MKT-01.md) · **Cambia:** BR-01 del [modelo de dominio](../../design/domain-model.md) y la tabla `reglas_precio` del [modelo de datos](../../design/data-model.md)

## Decisión
1. **Tramos de volumen como reglas.** `reglas_precio` admite el tipo `volumen`, con la columna nueva `subtotal_minimo_cop` (migración v8, solo agrega). Gerencia los edita en *Precios y reglas*; la auditoría registra cada cambio. Los tramos iniciales son 1 % desde $500.000, 2 % desde $1.000.000 y 3 % desde $2.000.000 (propuesta de Marketing para el piloto).
2. **El tramo se suma al segmento.** Descuento de la línea = segmento + el mayor entre la oferta vigente y el tramo. Volumen y oferta no se suman entre sí (regla de no acumulación de Marketing). El 5 % de los talleres sí se suma al tramo (decisión de la dueña, 2026-12-02).
3. **Cómo se elige el tramo.** Con la suma de *precio de lista × cantidad* de las referencias elegibles de la cotización, una sola vez por cotización. Una referencia es elegible si su piso admite al menos 1 % de descuento sobre la lista; una no elegible no suma ni recibe el tramo. Si un tramo alto diera menos que uno bajo, se aplica el mayor alcanzado.
4. **Margen mínimo del 27 % del precio, medido con IVA.** El sistema guarda el margen sobre el costo, así que se guarda `36,99` (1 ÷ 0,73 − 1). La migración agrega esa regla de `margen_minimo`; la anterior se conserva y deja de regir porque la nueva tiene `vigente_desde` más reciente (la base y la API toman la regla activa más reciente). `MARGEN_MINIMO_PCT` queda como respaldo si no hay regla, con 37 por defecto (antes 20). El margen no se edita en la interfaz: solo se muestra.
5. **Un tramo activo por valor.** Un índice único parcial (`reglas_precio_tramo_activo`) impide dos tramos activos con el mismo `subtotal_minimo_cop`. La API lo traduce en 409, también cuando el tramo existente ya pasó su fecha final pero sigue activo.
6. **La cotización de WhatsApp conserva su precio** mientras esté vigente y sin cambios; si venció, la confirmación se rechaza y el agente muestra el total nuevo. Las alternativas del agente se cotizan una por una y el cliente no lee «Precio mínimo».
7. **Página `/marketing/`**, solo lectura y solo para gerencia, con `GET /api/marketing`. El umbral de ROAS sale de `ROAS_UMBRAL` o, si falta, de 1 ÷ margen mínimo (3,70).

## Alternativas descartadas
| Alternativa | Por qué no |
|---|---|
| Tramos fijos en el código | Cada cambio exige desplegar y no queda auditado |
| Publicar el HTML de Marketing | Cifras congeladas, y expone costos, márgenes y clientes |
| Combinar descuentos con «gana el mayor» | En talleres el 5 % siempre supera al 3 %: el volumen no tendría efecto |
| Combinar descuentos con «el volumen reemplaza al segmento» | Sube el precio a todos los talleres |
| Exigir 27 % sobre un costo sin IVA | Sin saber si el costo incluye IVA, el piso quedaría sobre el precio de lista en 10 de las 12 referencias: subirían casi todos los precios |
| Reescribir las cotizaciones ya enviadas | La base rechazaría un precio bajo el piso nuevo; además cambiaría un precio ya enviado |

## Consecuencias
- **El costo podría no incluir IVA.** El expediente define el costo como «costo unitario promedio de compra» y no dice si lo incluye. Si no lo incluye (con IVA del 19 %), el 27 % medido aquí vale cerca de 13 % real en el piso. La dueña decidió conservar el criterio de Marketing; las pantallas rotulan el margen «sobre el precio con IVA». Corregirlo es cambiar el porcentaje de una regla, con una nueva regla de `margen_minimo` de `vigente_desde` más reciente; no requiere código ni migración. **Sin verificar** hasta que el equipo confirme el costo.
- **Suben dos precios de talleres, con pedidos pequeños.** La batería EL-401 pasa de $365.800 a $379.500 y el alternador EL-402 de $655.500 a $680.900, porque su piso con el 27 % queda por encima del precio con el 5 % del taller. Las otras diez referencias y los particulares no cambian. Los pedidos desde $500.000 bajan según el tramo. El tope por referencia lo da el piso: 1,43 % en la batería y 1,32 % en el alternador.
- **El 27 % rige desde la migración, y los tramos desde el despliegue.** v8 cambia el margen aunque la aplicación anterior siga activa, porque esa aplicación lee la misma regla. La aplicación nueva exige la versión 8 y se niega a arrancar con una menor.
- **La aplicación anterior sobre v8 muestra los tramos como ofertas.** Su pantalla de reglas los lista como «Oferta · Todos los clientes · todo el catálogo»; desactivarlos ahí da 422 y editarlos, 409. No se aplican a ningún precio y se desactivan con SQL.
- **No se publica el motor de precios sin el cambio del agente.** Sin él, el agente de WhatsApp recalcularía el precio al confirmar una cotización vigente, cotizaría juntas las alternativas (un tramo que nadie pidió) y mostraría al cliente el texto «Precio mínimo». Ambos cambios salen en la misma imagen: `app/reglas/precio.py` y `app/agente/servicio.py` no se despliegan por separado.
- **Las cotizaciones ya enviadas no cambian.** Se recalculan solo si el cliente cambia el carrito o si vencen.
- **Revertir no toca los precios ya cotizados.**
- **La lista de porcentajes oficiales del agente se reemplaza** en cada consulta: tras reducir el carrito, el porcentaje del tramo anterior deja de ser oficial. Un «Descuento 5 %» guardado puede seguir mostrándose después de que cambien las reglas, aunque la guarda lo rechace.
- **Costo.** Sin servicios ni dependencias nuevos: la página usa los componentes existentes.

## Cómo se revierte
1. **Reglas, por tipo y valor y no por identificador:** desactive la regla de `margen_minimo` de 36,99 (vuelve a regir la anterior, si existe) y los tres tramos de `volumen`. El SQL exacto y su comprobación están en [despliegue](../../despliegue-operacion.md#publicar-el-descuento-por-volumen-y-la-página-marketing). La regla de margen no se edita en la interfaz; los tramos sí se pueden desactivar en *Precios y reglas*.
2. **La columna y el índice pueden quedarse:** no cambian ningún precio. La versión del esquema sigue en 8 y la migración no vuelve a sembrar datos.
3. **Si hay que volver a la aplicación anterior,** siga los niveles 2 y 3 de «Revertir» en [despliegue](../../despliegue-operacion.md#revertir). La aplicación anterior funciona con la base en la versión 8. Volver solo la imagen deja la interfaz nueva sobre la API anterior.
4. **Un respaldo anterior a v8 sigue siendo restaurable:** `scripts/respaldo.py` reaplica las migraciones y deja la base en la versión 8, con las reglas nuevas.
5. **Límite conocido:** un respaldo tomado después de v8 no se restaura con código anterior a v8. Las filas de `volumen` violan su `reglas_precio_tipo_check`, la restauración falla y no queda nada a medias.

## Dependencias (GOV-PRIN-005)
Ninguna nueva.
