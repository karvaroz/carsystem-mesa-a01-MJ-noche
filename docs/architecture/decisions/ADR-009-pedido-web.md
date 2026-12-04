# ADR-009 · El pedido web es una confirmación de la cotización y aparta unidades

**Estado:** Aprobado por el dueño en la conversación del 2026-12-02; registro de aprobación APR-PEDIDO-WEB-01 (K088), firmado por el dueño en el [plan](../../superpowers/plans/2026-12-02-ficha-y-pedido-web.md) · **Fecha:** 2026-12-02 · **Diseño:** [pedido-web.md](../../design/pedido-web.md) · **Relacionados:** ADR-003, ADR-004, ADR-007

## Contexto
- La web entrega una cotización, pero no permite comprar. El motor de precio, la revisión de compatibilidad, la bandeja y el cierre ya existen sobre `solicitudes`.
- Las existencias solo bajan al cerrar la venta, y ese cierre no se puede deshacer.
- El trigger de auditoría copia la fila completa de `solicitudes` a una tabla que no admite borrado. Un teléfono o una dirección guardados allí no se podrían eliminar (Ley 1581).

## Opciones
1. **Mantener lo actual** (WhatsApp, correo o mostrador). Sin costo; no resuelve la petición.
2. **Columnas nuevas en `solicitudes`.** Una tabla menos, pero los datos personales quedan para siempre en la auditoría.
3. **Pedidos independientes, con sus propios productos y precios.** Más flexible, pero duplica las reglas de precio y existencias.
4. **Tabla `pedidos` 1 a 1 con la solicitud (propuesta).** Guarda solo lo que falta: entrega, contacto, reserva y confirmación.

Para las unidades: descontarlas al pedir exigiría devoluciones por cada pedido cancelado. No apartarlas permitiría vender dos veces la última. Se propone una **reserva calculada** que vence sola.

## Decisión
1. Un pedido existe solo sobre una cotización con precio vigente. Productos, cantidades y precios viven en `solicitud_items`.
2. `pedidos` usa `solicitud_id` como llave y no lleva el trigger de auditoría; sus eventos se registran sin datos personales.
3. Disponible = saldo − reservado. Todo lo que ofrece o vende unidades usa esa cuenta; el saldo sigue saliendo de `movimientos_stock`.
4. El cliente no tiene cuenta: entra con un enlace firmado, el mismo mecanismo de los enlaces de baja.
5. No hay pago en línea.

## Consecuencias
- Se reutilizan el precio, la bandeja y el cierre, y el asesor conserva la última palabra.
- Un pedido falso aparta unidades hasta que vence la reserva o un asesor lo cancela.
- Una venta de mostrador se rechaza si las unidades que necesita son de otro pedido **confirmado**: el asesor debe cancelarlo antes. Las apartadas por pedidos **sin confirmar** no la impiden: el asesor acepta un aviso con las unidades que usaría, y queda en la auditoría cuáles fueron y qué pedidos afectan (BR-19).
- Quien tenga el enlace puede ver y confirmar esa cotización.
- Migración v14 (decidida como v9; *Productos* tomó la 9, *PQR* la 10, *Proveedores y festivos* la 11, *Equipo* y *Proceso* la 12 y *Diagnóstico* la 13), solo agrega. Al volver a la versión anterior, la tabla queda sin uso.
- Sin dependencias, infraestructura ni servicios nuevos. Make gasta un envío más al cliente y otro al personal por cada pedido.

## Historial
| Fecha | Estado | Por |
|---|---|---|
| 2026-12-02 | PROPUESTO | Claude (agente) |
| 2026-12-02 | ACEPTADO | Dueño del proyecto, en la conversación |
