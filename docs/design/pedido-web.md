# Ficha de producto y pedido en la web

**Estado:** Implementado en el código, **sin desplegar**: falta publicarlo con la [guía](../despliegue-operacion.md#publicar-el-pedido-web). Aprobado por el dueño en la conversación del 2026-12-02 (`DESIGN-FICHA-01`, `DESIGN-PEDIDO-WEB-01` y las propuestas PD-01 a PD-08); registro de aprobación APR-PEDIDO-WEB-01 (K088), firmado por el dueño en el [plan](../superpowers/plans/2026-12-02-ficha-y-pedido-web.md) · **Fecha:** 2026-12-02 · **Playbook:** K083
**Dos entregas que se aprueban por separado:** `DESIGN-FICHA-01` (ficha de producto, sin cambios en la base) y `DESIGN-PEDIDO-WEB-01` (pedido en la web, con migración v14; se aprobó como v9 y cambió de número porque *Productos* tomó la 9, *PQR* la 10, *Proveedores y festivos* la 11, *Equipo* y *Proceso* la 12 y *Diagnóstico* la 13).
**Decisión de arquitectura:** [ADR-009](../architecture/decisions/ADR-009-pedido-web.md)

El texto conserva el tiempo de la propuesta («hoy» es antes de implementarla). El contrato, los datos y las pantallas vigentes están en los demás documentos de esta carpeta.
Marcas: **[H]** hecho verificado en el código o los datos · **[S]** supuesto del autor, por confirmar · **[PD-xx]** decisión del dueño (§10).

## 1. Qué se busca

Hoy el cliente arma una cesta y recibe un precio, pero para comprar debe escribir por WhatsApp, responder el correo o ir al mostrador [H: `frontend/app/solicitud/page.tsx`]. Se propone que pueda:
1. ver la ficha completa de un repuesto antes de agregarlo, y
2. convertir su cotización en un pedido sin salir de la web.

**Motivo [S]:** perder menos ventas entre el precio y la compra, sin quitarle al asesor el control. El dueño no indicó el motivo; si es otro, revise §3.

**Fuera de alcance:** pago en línea, cuentas de cliente o de taller, historial de compras, cancelar o editar el pedido desde la web, facturación y cambios en el precio o los descuentos.

## 2. Requisitos y criterios de aceptación

| ID | Requisito | Se acepta cuando | Prueba |
|---|---|---|---|
| RF-01 | Cada repuesto tiene una ficha pública con fotos, precio de lista, disponibilidad, especificación, garantía y vehículos compatibles | `/repuesto/?sku=FR-101` muestra esos datos; un SKU que no existe muestra «Referencia no encontrada» y un enlace al catálogo | API e interfaz |
| RF-02 | Desde la ficha se agrega una cantidad de 1 a 50 | Elegir 4 deja 4 unidades en la cesta; si ya había 2, quedan 6; nunca más de 50 ni más de 5 referencias | Interfaz |
| RP-01 | Un cliente con precio vigente confirma su pedido en la web | `POST /api/pedido` con enlace válido → 201 y el pedido aparece primero en la bandeja | API |
| RP-02 | Quien recibe el precio después, por un asesor, también puede pedir | El correo `respuesta` trae `pedido_url` y ese enlace abre su cotización | API y Make |
| RP-03 | El pedido aparta las unidades | Con 1 unidad, dos pedidos a la vez: uno 201 y otro 409 | Concurrencia |
| RP-04 | Se paga exactamente el total que se mostró | Si el total cambió, 409 y no se crea el pedido | API |
| RP-05 | El cliente ve el estado de su pedido | El mismo enlace muestra Recibido, Confirmado, Entregado o Cancelado | API |
| RP-06 | El asesor confirma el pedido y después lo cierra | Confirmar conserva la reserva hasta el cierre; solo el cierre descuenta existencias | API |
| RP-07 | Una cotización se compra por un solo canal | Con pedido web, el agente de WhatsApp no la modifica ni la confirma, y al revés | API |
| RP-08 | Teléfono y dirección se guardan con autorización y se borran en el plazo [PD-04] | Sin autorización, 422; cumplido el plazo, quedan en `NULL` | API |

## 3. Opciones consideradas

| Opción | A favor | En contra |
|---|---|---|
| **A. Confirmar la cotización (propuesta)** | Reutiliza cesta, motor de precio, bandeja y cierre. El pedido siempre parte de un precio oficial y de compatibilidad revisada | Dos pasos: pedir precio y confirmar |
| B. Carrito con pago directo | Un solo paso | Duplica el precio y la revisión de compatibilidad. Los repuestos por confirmar no podrían comprarse así |
| C. Solo mejorar el paso a WhatsApp | Casi sin cambios | No resuelve lo pedido; depende del agente y de Make |

## 4. Dominio

**Pedido:** la decisión de compra del cliente sobre una cotización con precio. Solicitud 1—0..1 Pedido. Los productos, cantidades y precios siguen en `solicitud_items`.

El estado que ve el cliente **se calcula**, no se guarda aparte:

```mermaid
stateDiagram-v2
    [*] --> Recibido: cliente confirma (aparta unidades hasta reservado_hasta)
    Recibido --> Confirmado: asesor habla con el cliente y confirma
    Recibido --> Cancelado: asesor cierra como perdida
    Confirmado --> Entregado: asesor cierra como ganada (descuenta existencias)
    Confirmado --> Cancelado: asesor cierra como perdida
    Recibido --> Entregado: venta inmediata en el mostrador
```

| Estado | Condición |
|---|---|
| Recibido | hay pedido, `confirmado_en` nulo y solicitud en `precio_enviado` |
| Confirmado | `confirmado_en` con valor y solicitud en `precio_enviado` |
| Entregado | solicitud `ganada` |
| Cancelado | solicitud `perdida` |

**Por qué existe «Confirmado»:** cerrar como ganada descuenta existencias y no se puede deshacer [H: diálogo de cierre de la bandeja]. Sin este paso, el asesor tendría que cerrar antes de entregar o perder la reserva.

### Reglas

| ID | Regla |
|---|---|
| BR-11 | Solo se pide una cotización en `precio_enviado`, vigente y sin compra confirmada por WhatsApp |
| BR-12 | **Disponible = saldo − reservado.** Reservado es la suma de los pedidos abiertos que están confirmados o cuya `reservado_hasta` no ha pasado. Nunca se muestra menos de 0 |
| BR-13 | La reserva sin confirmar dura hasta [PD-03]. Al vencer libera las unidades, pero **no cancela el pedido**: sigue en la bandeja con aviso |
| BR-14 | Confirmar un pedido revisa **siempre** las unidades de todos sus productos, aunque la reserva siga activa: hacen falta saldo − lo apartado por **otros pedidos confirmados**. Lo que apartan otros pedidos sin confirmar no lo impide. Si no alcanza, 409 con el producto y las unidades que quedan. Cambió con BR-19 (2026-12-02) |
| BR-15 | Cerrar una venta, propia o de mostrador, no puede usar unidades apartadas por **otros** pedidos confirmados. Las de pedidos sin confirmar, solo con BR-19, salvo para entregar las unidades de un pedido propio ya confirmado |
| BR-16 | Al crear el pedido se cancelan los recordatorios pendientes |
| BR-17 | Domicilio solo en Medellín, Bello, Itagüí, Envigado y Sabaneta [H: `data/conocimiento.csv`]. Los demás recogen en el local |
| BR-18 | WhatsApp no prepara ni confirma una compra si algún producto no alcanza, contando lo que apartan otros pedidos (la misma cuenta de BR-15). Se le dice al cliente qué producto y cuántas unidades quedan, no se asigna vendedor y la conversación vuelve a `abierta`: hace falta otro resumen para comprar. Decisión del dueño del 2026-12-02, posterior a la aprobación de este diseño |
| BR-19 | Al cerrar una venta, el personal puede usar unidades apartadas por **otros** pedidos **sin confirmar**, después de un aviso que dice cuántas usaría, de cuántas apartadas y de qué producto. La aceptación vale solo por las unidades de cada producto que decía el aviso: si al cerrar harían falta más, o de otro producto, no se vende nada y se avisa otra vez; si hacen falta esas o menos, la venta sigue. Las unidades de un pedido propio confirmado no necesitan aviso; las que se agreguen al cerrarlo, sí. La auditoría del cierre guarda los productos, las unidades usadas y las solicitudes afectadas. Esos pedidos no se cancelan: siguen en la bandeja y confirmarlos vuelve a revisar las unidades (BR-14). Solo vale para el cierre del personal: el catálogo, el precio automático, WhatsApp y los pedidos web nuevos siguen respetando lo apartado. Decisión del dueño del 2026-12-02, posterior a la aprobación de este diseño; modifica BR-15. El alcance de la aceptación es decisión del dueño del 2026-12-03 |
| BR-20 | Desde una misma conexión se crean como máximo 3 pedidos web en 24 horas. Conexión: la IPv4 completa o la red /64 en IPv6. Solo cuentan los pedidos creados: repetir uno que ya existe o fallar no gasta el límite. Las direcciones de más de 25 horas las borra el ciclo de seguimiento (§5). Decisión del dueño del 2026-12-02, posterior a la aprobación de este diseño |
| BR-21 | Un pedido web guarda el nombre de cada producto en el momento de hacerlo. El enlace del cliente y la bandeja muestran ese nombre aunque gerencia lo cambie después, con la solicitud abierta o cerrada; en una solicitud abierta, la bandeja agrega el de hoy si es otro. El aviso de que no alcanzan las unidades para confirmar también dice el nombre guardado. Lo que se agrega al cerrar no tiene nombre guardado: se usa el de hoy. Repetir el pedido conserva los primeros nombres. Cotizaciones, correos, WhatsApp y catálogo no cambian: usan el de hoy. Decisión del dueño del 2026-12-03, posterior a la aprobación de este diseño |

**Cuál se puede confirmar cuando no alcanza para todos (BR-14):** el primero que confirme el personal. Ejemplo: hay 12 unidades, los pedidos A y B apartan 6 cada uno y el mostrador vende 6 (BR-19). Quedan 6 para dos pedidos.

1. Se confirma B: 6 de saldo − 0 confirmadas por otros ≥ 6. La reserva de A, sin confirmar, no lo impide.
2. Confirmar A da 409, «quedan 0»: 6 de saldo − 6 de B. B ya no puede perder sus unidades en otro cierre.
3. A sigue en la bandeja. Se puede confirmar si B se cancela o entra mercancía; si no, se cierra como perdida.

Si se descontara lo que apartan todos, A y B se bloquearían entre sí aunque alcance para uno. Como el cierre y la confirmación usan el mismo bloqueo global, ninguna venta ni confirmación promete dos veces una unidad. Solo un conteo físico, que registra lo que hay, puede dejar menos unidades que las confirmadas (ver casos borde).

### Casos borde

| Caso | Comportamiento |
|---|---|
| Cuarto pedido del día desde la misma conexión (también de otro cliente que la comparte) | 429 con la invitación a escribir o ir al mostrador; no se crea nada ni se apartan unidades |
| Doble clic o reintento | La llave es `solicitud_id`: se devuelve el pedido que ya existe, sin cambiarlo |
| La cotización vence con la página abierta | 409: «Su cotización venció. Pida el precio de nuevo» |
| Se agotó una referencia entre el precio y el pedido | 409 con las referencias que faltan; no se crea un pedido parcial |
| El agente de WhatsApp cambia el carrito mientras el cliente confirma | Bloqueo de la fila y comparación de `total_esperado`: gana uno y el otro recibe un mensaje claro |
| Un conteo físico deja el saldo por debajo de lo reservado | Disponible = 0; la bandeja marca el faltante |
| Ese conteo deja menos unidades que las de los pedidos **confirmados** | Ninguno de esos pedidos se puede cerrar como venta (BR-15: las unidades de cada uno están apartadas por los otros) hasta que el personal cancele alguno o registre una entrada |
| Se cierra la venta de un pedido confirmado mientras otro sin confirmar aparta las mismas unidades | Se entrega sin aviso: sus unidades ya son suyas. Si al cerrar se agregan otras que están apartadas, sale el aviso de BR-19 solo por esas. Ejemplo: saldo 12, pedido propio confirmado de 5 y otro sin confirmar de 7; cerrar 5 no avisa y cerrar 6 avisa por 1. El otro pedido queda en la bandeja |
| Se agregan productos al cerrar un pedido | Rige la regla de volumen de [DESIGN-MKT-01](DESIGN-MKT-01.md) §4.2: el tramo de lo agregado sale solo de lo agregado, y lo ya pedido conserva su precio, también si se suman unidades. El valor de la venta es la suma de todo y es el total que muestra el enlace; `total_cop` sigue siendo lo que aceptó el cliente |
| Gerencia cambia un tramo, un precio o el margen con la cotización vigente | El total no cambia y el pedido se acepta con el que se mostró. Cambia solo si el cliente modifica el carrito por WhatsApp o si vence y WhatsApp la renueva: entonces la página responde que el total cambió |
| Hay más de 100 solicitudes en una lista de la bandeja | La lista se corta en 100 filas. En `abiertas` van primero los pedidos web confirmados, después las compras por WhatsApp y después los pedidos web que todavía apartan unidades; en `pendientes`, solo estos últimos van primero. Así, muchos pedidos falsos vencidos no tapan una solicitud urgente ni una compra por WhatsApp. La página lo avisa |
| El total de la cotización cambia después del pedido (la versión anterior, durante un despliegue) | 409 al confirmar y al cerrar como venta, con el total aceptado y el actual; no cambia nada. Un pedido ya confirmado sigue respondiendo 200 al repetir la confirmación, pero tampoco se cierra como venta. Cerrar como perdida siempre se puede. Los productos agregados al cerrar no cuentan como cambio |
| Llega otro pedido, cambia la cantidad o se vende en otro cierre mientras el mostrador lee el aviso de BR-19 | El cierre vuelve a contar con el bloqueo global tomado. Si usaría más unidades que las aceptadas de algún producto, 409 con el aviso nuevo y sin cambios; repetir la aceptación vieja da lo mismo |
| Alguien confirma un pedido mientras el mostrador lee el aviso de BR-19 | El cierre vuelve a revisar: esas unidades ya están protegidas y da 409 sin ofrecer la opción |
| Make caído | El pedido queda guardado y visible en la bandeja. La página no afirma que salió un correo |
| `SECRET_KEY` cambia | Los enlaces anteriores dejan de servir (ya pasa con los de baja) |

## 5. Datos (migración v14, solo agrega)

### Tabla `pedidos`

| Columna | Tipo y restricción |
|---|---|
| `solicitud_id` | bigint PK, FK a `solicitudes` |
| `entrega` | text, `recoger` o `domicilio` |
| `telefono` | text nulo, 10 dígitos que empiezan por 3 o por 60 |
| `municipio` | text nulo, uno de los 5 de BR-17 |
| `direccion` | text nulo, máximo 160 |
| `notas` | text nulo, máximo 300 |
| `total_cop` | integer > 0: el total que aceptó el cliente |
| `nombres_productos` | jsonb obligatorio, objeto no vacío `{sku: nombre}`: cada producto de la solicitud al hacer el pedido (BR-21). No es un dato personal: el borrado de los 30 días lo deja |
| `autoriza_datos_en` | timestamptz, obligatorio |
| `creado_en` | timestamptz, `now()` |
| `reservado_hasta` | timestamptz, obligatorio |
| `confirmado_en`, `confirmado_por` | nulos a la vez o con valor a la vez; FK a `usuarios` |
| `datos_borrados_en` | timestamptz nulo |

- **CHECK:** mientras `datos_borrados_en` sea nulo, `telefono` es obligatorio y, si `entrega = 'domicilio'`, también `municipio` y `direccion`.
- **Índices:** solo la PK. Con el volumen actual no se justifica otro.
- **Acceso:** RLS con la política `api`. `carsystem_api` recibe `SELECT, INSERT, UPDATE`, sin `DELETE`. Por la API: el cliente con su enlace (sin datos personales), asesor y gerencia.
- **Auditoría:** **sin** el trigger `fn_auditar`, que copia la fila completa a una tabla que no se puede borrar. Se usa `registrar_evento` con `pedido_web`, `confirmar_pedido` y `borrar_datos_pedido`, sin teléfono ni dirección. Es el mismo criterio de `conversaciones_whatsapp` [H: `db/migraciones/v4.sql`].

### Vista `disponible_actual`

`sku, saldo, reservado, disponible` según BR-12, con `security_invoker`. `saldo_actual` no cambia. Usos:

| Lugar | Hoy | Propuesto |
|---|---|---|
| Catálogo y ficha (`disponible`) | `saldo_actual` | `disponible_actual` |
| Precio automático (`_motivo_bandeja`) | `saldo_actual` | `disponible_actual` |
| Agente de WhatsApp (carrito, alternativas, existencias que muestra) | saldo | `disponible_actual` |
| Cierre ganado | saldo | saldo − reservado por **otros** pedidos, salvo las unidades de un pedido propio confirmado; con el aviso aceptado, saldo − reservado por otros **confirmados**, hasta las unidades aceptadas (BR-19) |
| Confirmar un pedido | — | saldo − reservado por otros **confirmados** (BR-14) |
| Bandeja y Existencias | saldo | saldo y, aparte, reservado |
| Reorden (BR-05) | saldo | sin cambio |

**Concurrencia:** crear y confirmar un pedido usan `transaccion(inmediata=True)`, el mismo bloqueo global del cierre, y después bloquean la fila de la solicitud (`FOR UPDATE`), como el agente.

### Datos personales (Ley 1581, PRIV-DATA-002)

| Dato | Para qué | Quién lo ve | Terceros | Conservación |
|---|---|---|---|---|
| Teléfono, municipio, dirección, notas | Confirmar y entregar el pedido | Asesor y gerencia, solo con la solicitud abierta (SR-18) | Ninguno: no van a Make ni a Gemini | [PD-04] |

El borrado corre en el ciclo de seguimiento (`seguimiento.ciclo`, que el bucle repite cada 20 segundos), **antes** de la salida sin webhook de Make: funciona aunque `MAKE_WEBHOOK_URL` esté vacío. Para no mirar la tabla cada 20 segundos, el bucle lo pide una vez cada 10 minutos (`INTERVALO_BORRADO_S`). Lo hace `pedidos.borrar_datos_vencidos`: deja en `NULL` teléfono, municipio, dirección y notas, y pone `datos_borrados_en`, de los pedidos cuya solicitud tiene un cierre (ganada o perdida) de hace más de `DIAS_CONSERVACION` = 30 días; nada más cambia. En la misma transacción registra un evento `borrar_datos_pedido` por pedido, sin usuario ni datos, así nunca queda una fila borrada sin su evento ni un evento sin su fila. Con dos servidores a la vez cada pedido se borra y se registra una sola vez (`FOR UPDATE SKIP LOCKED`). Un fallo se registra solo con el tipo de error y no detiene los recordatorios.

**Direcciones del límite diario (BR-20):** `eventos_limite` guarda la conexión de cada pedido con la clave `pedido24h:`. El mismo ciclo borra las filas de más de 25 horas de **todos** los límites (`seguridad.borrar_eventos_vencidos`; ver [modelo de datos](data-model.md)): una hora más que la ventana más larga, para no borrar una que todavía cuenta; ya no se borran al crear un pedido, para no recorrer la tabla con el bloqueo global tomado. El conteo sigue mirando solo las últimas 24 horas.

**Otros lugares con estos datos (revisado):** la auditoría solo guarda la forma de entrega (`pedido_web`), nada en `confirmar_pedido` ni en `borrar_datos_pedido`; Make y Gemini no los reciben; los registros no los llevan (`test_datos_personales_no_salen`); las respuestas de `/api/` no se guardan en caché (`no-store`); la bandeja solo los lee mientras la solicitud está abierta. **Los respaldos de la base hechos antes del borrado conservan el dato, por diseño**, hasta que ese respaldo se elimine según su propia retención.

**Lo que este borrado no cubre:**
- **Archivos de `scripts/respaldo.py`.** Cada respaldo queda en `respaldos/`, en el equipo de quien lo ejecuta, con teléfono, dirección y notas en texto legible. Nada los borra: conservan los datos hasta que una persona elimine el archivo. **Quién lo hace y en qué plazo lo decide el dueño** [PD-08]. Restaurar uno trae los datos de vuelta, y el ciclo los borra otra vez si ya pasaron los 30 días.
- **Textos libres.** Si alguien escribe el teléfono, la dirección o las notas en una PQR (`pqr.descripcion` o `pqr.respuesta`), quedan ahí: la API no puede borrar una PQR (SR-28) y ningún plazo la cubre. Una PQR enlazada a la venta no lee `pedidos` ni impide este borrado (`test_una_pqr_no_muestra_los_datos_de_entrega_ni_impide_borrarlos`).
- **Sin servidor no hay borrado.** Corre dentro de la aplicación: si no hay ningún servidor encendido, o si se vuelve a la versión anterior (que no conoce `pedidos`), no se borra nada. Al encender de nuevo esta versión, la primera pasada borra lo vencido.

### Despliegue y regreso

Los pasos, con lo que se comprueba en cada uno, están en [despliegue-operacion.md](../despliegue-operacion.md#publicar-el-pedido-web). El orden es:

1. Respaldo y migraciones (las ejecuta el dueño). `python -m app.db.cargar` aplica las que falten en orden: si la base sigue en v7, también la v8 (marketing), que **cambia precios** ([ADR-010](../architecture/decisions/ADR-010-volumen-y-margen.md)). La versión anterior de la aplicación funciona con la base migrada.
2. `terraform apply` con las páginas `/repuesto` y `/pedido` en `rutas.js`, **antes** de publicar la interfaz [H: comentario de `rutas.js`].
3. En Make, la ruta `pedido` y la llave de duplicados de `aviso_asesor`, antes de que la API las use.
4. *Desplegar*: publica la interfaz y después los servidores. Así la página existe antes de que salga el primer enlace.
5. En Make, el botón «Confirmar pedido» del correo `respuesta`, que necesita el `pedido_url` de la API nueva.

**Mientras las dos versiones corren a la vez** (durante el paso 4, y al regresar), la anterior no conoce los pedidos: no respeta sus reservas y WhatsApp puede cambiar una cotización que ya tiene pedido. Si el total cambió, el personal ve un 409 con los dos totales al confirmar o al cerrar como venta; el personal no lo confirma ni lo entrega: acuerda el nuevo total con el cliente (si tiene crédito, solo con un contacto que ya esté en los registros de la empresa), cierra la solicitud como perdida y registra una nueva.

- **Ese 409 solo existe en la versión nueva.** Si la petición llega a un servidor anterior, la venta se cierra con un total que el cliente no aceptó. El personal **no cierra pedidos web** hasta que la anterior esté apagada del todo.
- **El agente de WhatsApp de la versión anterior** también puede confirmar una compra en una solicitud que ya tiene un pedido web. La solicitud queda con las dos marcas: es un solo pedido, y el personal lo aclara con el cliente.

Para regresar, se publica la versión anterior; la tabla queda sin uso y no se borra. Los pedidos abiertos deben atenderse antes, porque la versión anterior no los muestra ni respeta sus reservas. Tampoco borra los datos de entrega a los 30 días: hay que hacerlo a mano ([guía](../despliegue-operacion.md#volver-a-la-versión-anterior-al-pedido-web)).

## 6. API

Se mantienen las reglas comunes de [api-contract.md](api-contract.md). La fuente del contrato siguen siendo los modelos Pydantic.

### Ficha (`DESIGN-FICHA-01`)

`GET /api/catalogo/{sku}` · público · agrega `especificacion` y `referencia_fabricante` a lo que ya devuelve. No expone proveedor, costo ni cantidades. Sin cambio de esquema.

### Pedido (`DESIGN-PEDIDO-WEB-01`)

El enlace es `{APP_URL}/pedido/#<token>`, con token `firmar("pedido:<solicitud_id>")`, el mismo mecanismo de los enlaces de baja. Va después de `#` para que el navegador no lo envíe en la dirección, y a la API viaja en el encabezado `X-Cotizacion-Token`: así no queda en los registros.

| Ruta | Quién | Entrada → Salida | Errores |
|---|---|---|---|
| `GET /api/pedido` | Quien tenga el enlace | → `{codigo, estado, items[], total, vigencia_hasta, puede_pedir, motivo?, pedido?: {estado, entrega, creado_en, reservado_hasta}}`. **Sin** nombre, correo, teléfono ni dirección | 404 con token inválido |
| `POST /api/pedido` | Quien tenga el enlace | `{entrega, telefono, municipio?, direccion?, notas?, total_esperado, acepta_datos: true}` → 201, o 200 si ya existía: lo mismo que el `GET`, más `plazo` de contacto mientras el pedido esté `recibido` | 404 · 409 (vencida, ya comprada por WhatsApp, total distinto, sin unidades) · 422 · 429 |
| `POST /api/solicitudes/{id}/pedido/confirmar` | asesor, gerencia (con CSRF) | → `{confirmado_en}`; repetirlo no cambia nada | 404 (sin pedido) · 409 (cerrada, total distinto del que aceptó el cliente, o sin unidades: BR-14) |

- **Límite:** `POST /api/pedido` usa el valor actual de `LIMITE_SOLICITUDES_10MIN`, con su propia clave por IP. Además, 3 pedidos creados por conexión en 24 horas (BR-20): el siguiente da 429.
- **`plazo`:** sale de `horario.texto_plazo`, que ya usa el agente. Salta los domingos y los festivos que registra gerencia, como la reserva. Solo va mientras el pedido esté `recibido`: confirmado, entregado o cancelado, no se promete otra llamada.

| Ruta que cambia | Cambio |
|---|---|
| `POST /api/solicitudes` | Con precio, agrega `pedido_url` |
| `GET /api/bandeja` | Cada solicitud agrega `condicion_pago` y `dias_credito` del cliente, y `pedido` con los datos de entrega y `telefono_verificado` (`null` si no hay pedido o está cerrada). Cada producto agrega `reservado_otros` y `reservado_otros_confirmado`. Los pedidos por confirmar salen en `pendientes`, primero si la reserva sigue activa; `abiertas` va en este orden: 1) pedidos web confirmados, 2) compras confirmadas por WhatsApp, 3) pedidos web sin confirmar con la reserva activa y 4) el resto, incluidos los pedidos web vencidos; dentro de cada grupo, urgencia y antigüedad. Máximo 100 filas por lista |
| `POST /api/solicitudes/{id}/cierre` | Aplica BR-15; el 409 dice cuántas unidades están reservadas. Agrega `usar_apartadas_sin_confirmar: {sku: unidades}` (BR-19). Con pedido web, 409 si el total de la cotización ya no es el que aceptó el cliente |
| Todas las de `/api/` | `Cache-Control: no-store`, salvo que la ruta fije su propio valor |
| `GET /api/existencias` | Agrega `reservado` |
| `/api/agente/*` | `modificar_carrito`, `preparar_compra` y `confirmar_compra` responden 409 si hay pedido web |

### Make

| `tipo` | Para | Contenido |
|---|---|---|
| `respuesta` (existe) | Cliente | Agrega `pedido_url`; en la plantilla, botón «Confirmar pedido» |
| `pedido` (**nuevo**) | Cliente | `correo, nombre, solicitud_id, codigo, items[], total, entrega, plazo, pedido_url`. Sin teléfono ni dirección |
| `aviso_asesor` (existe) | Personal | Se reutiliza con `motivo: "Pedido web por confirmar"` |

Si `pedido` falla no se reintenta: la página ya mostró la confirmación y el código.

## 7. Seguridad

Continúa la numeración de [threat-model.md](../security/threat-model.md). Nivel ASVS: el propuesto allí (L1), pendiente de DD-10.

| ID | Amenaza | Prob. / Impacto |
|---|---|---|
| TH-15 | Pedidos falsos que apartan todo el inventario (hay referencias con pocas unidades) | Media / Media |
| TH-16 | Adivinar o reutilizar un enlace para ver o pedir la cotización de otra persona | Baja / Media |
| TH-17 | Exposición de teléfonos y direcciones | Baja / Alta |
| TH-18 | Cambiar el precio o la cantidad al confirmar | Media / Alta |
| TH-19 | Declararse «Taller» para obtener el descuento. **Ya existe** en la cotización [H: `_crear`]; con pedidos pesa más | Alta / Baja |
| TH-20 | Quien sabe el correo de un cliente cotiza y pide a su nombre con otro teléfono; con un cliente de crédito, se lleva la mercancía y la deuda queda a nombre del cliente. Gerencia ya puede crear clientes con crédito y correo, y agregar o corregir el correo de los que ya existen, así que hay más cuentas expuestas | Alta / Alta |

| ID | Propiedad | Mitiga | ASVS 5.0.0 (sección) | Elemento | Prueba |
|---|---|---|---|---|---|
| SR-37 | (Antes SR-21 y después SR-30.) El enlace lleva una firma HMAC de 128 bits y el prefijo `pedido:`. No sirve uno de baja, ni al revés, y no aparece en registros | TH-16 | 8.2, 14.2 | §6 | Token alterado, de otro tipo o ajeno → 404 |
| SR-31 | (Antes SR-22.) El cliente no envía productos, cantidades ni precios. `total_esperado` solo se compara. No se confirma ni se cierra como venta un pedido si el total de la cotización ya no es el que aceptó el cliente | TH-18 | 2.2, 2.3 | `POST /api/pedido`, `…/pedido/confirmar`, `…/cierre` | Campo extra → 422; total distinto al pedir, al confirmar o al cerrar como venta → 409; cerrar como perdida → 201 |
| SR-32 | (Antes SR-23.) La reserva vence, hay límite de peticiones por IP y de 3 pedidos por conexión en 24 horas, el asesor puede cancelar y un pedido sin confirmar no impide vender en el mostrador | TH-15 | 2.4 | BR-13, BR-19, BR-20, §6 | Vencida → unidades disponibles; petición N+1 → 429; cuarto pedido → 429 sin apartar nada |
| SR-33 | (Antes SR-24.) Teléfono y dirección no salen por el enlace, Make, Gemini, KPI ni auditoría; el personal los ve solo con la solicitud abierta, y se borran en el plazo | TH-17 | 14.2 | §5 | Buscar el teléfono en cada salida y en `auditoria` → no aparece |
| SR-34 | (Antes SR-25.) La bandeja marca el teléfono del pedido como no verificado y muestra la condición de pago del cliente | TH-20 | 2.3 | `GET /api/bandeja`, procedimiento de abajo | Pedido de un cliente con crédito → `telefono_verificado: false`, `Crédito` y los días |

**Antes de confirmar un pedido de un cliente con crédito, o de cerrarlo como venta** (se puede cerrar sin confirmar), el personal **llama a un contacto que ya estaba en el registro de la empresa**, nunca al teléfono del pedido, o exige **pago de contado**. El sistema no guarda un teléfono del cliente: ese contacto se busca fuera de él.

**Riesgos residuales:**
- **TH-15:** el límite por conexión (BR-20) frena a quien usa una sola, pero con varias conexiones (2 bastarían si 4 pedidos apartan todo) todavía se puede apartar el inventario hasta que venza la reserva o un asesor cancele. Eso ya no detiene el mostrador (BR-19), pero sí las ventas por la web y por WhatsApp. A cambio, los clientes que comparten una conexión (un taller, una red celular) comparten los 3 pedidos.
- **TH-16:** quien reciba el enlace reenviado puede ver la cotización y confirmarla. También quien lo recibió en un correo que después se corrigió: ese enlace sigue sirviendo para ver la cotización y pedir hasta que venza. El asesor llama antes de entregar y, si el cliente tiene crédito, sigue SR-34.
- **TH-19:** lo cubre la llamada del asesor [PD-07].
- **TH-20:** la API avisa, no impide: depende de que el personal siga el procedimiento.

## 8. Interfaz

Se usan los componentes actuales (`Pagina`, `Portada`, `Insignia`, `Paso`, estados y avisos).

### Ficha · `/repuesto/?sku=FR-101`

Se abre desde el nombre del repuesto en el catálogo y conserva el vehículo buscado y el código de campaña. Es una página con parámetro, no una por producto, porque la interfaz se exporta como archivos estáticos (ADR-004).

```
Catálogo / Pastillas de freno delanteras
┌───────────────────┐  FRENOS · Ref. FR-101        [Disponible]
│      foto         │  Pastillas de freno delanteras
│                   │  Marca: Frenotec
└───────────────────┘  $ 128.000  precio de lista, IVA incluido
[▫][▫][▫]              Los talleres reciben su descuento al cotizar.

                       Cantidad [–] 4 [+]   [Agregar a la cotización]

¿Le sirve a su vehículo?
  Mazda 3      2014–2019
  Mazda 2      2015–2020
Especificación · Garantía · Referencia del fabricante
```

| Estado | Qué se ve |
|---|---|
| Carga | Tarjetas de carga |
| No existe, o sin `sku` | «Referencia no encontrada» y enlace al catálogo |
| Error | Mensaje y «Reintentar» |
| Sin fotos | Ilustración actual |
| Bajo pedido | Se puede agregar; avisa que un asesor responde |
| Compatibilidad por confirmar | «Un asesor lo confirma», con texto y no solo color |
| Cesta llena | «Su cotización ya tiene 5 referencias» |

### Pedido · `/pedido/#<token>`

Se llega con el botón **Confirmar pedido** de la pantalla de cotización lista o del correo.

```
Cotización COT-7K2QX · válida hasta 9 dic
  4 × Pastillas de freno delanteras      $ 486.400
  Total con IVA                          $ 486.400

¿Cómo lo recibe?   (•) Recoger en el local   ( ) Domicilio
Celular o teléfono *   [____________]
  (domicilio) Municipio * [Elija… ▾]   Dirección * [__________]
Notas (opcional)       [____________]
[ ] Autorizo usar mi teléfono y dirección para entregar este pedido *
Usted paga al recibir. Un asesor lo llama para confirmar.
                               [Confirmar pedido por $ 486.400]
```

El ejemplo usa el descuento de 5 % para taller [H: `app/db/cargar.py`].

| Estado | Qué se ve |
|---|---|
| Carga | Tarjetas de carga |
| Enlace inválido | «Este enlace no es válido» y enlace al catálogo |
| Sin conexión al cargar | Mensaje y «Reintentar» |
| Vencida | «Su cotización venció» y enlace para pedir el precio de nuevo |
| Cerrada | «Esta cotización ya está cerrada» y el mismo enlace |
| Sin precio | «Un asesor todavía está revisando su solicitud» y «Revisar de nuevo» |
| Comprada por WhatsApp | «Ya confirmó esta compra por WhatsApp» |
| Sin unidades | Mensaje con la referencia y «Revisar de nuevo»; conserva lo escrito |
| Total distinto, al enviar o con «Revisar de nuevo» | El total de antes y el nuevo; conserva lo escrito. El botón vuelve después de 1 segundo |
| Enviando | Campos y botón deshabilitados |
| Se corta el envío, pasan 30 segundos sin respuesta, o error 5xx | «No sabemos si su pedido llegó. Intente de nuevo: no se duplicará» |
| Límite de pedidos (429) | El mensaje de la API; conserva lo escrito. Si un envío anterior quedó sin respuesta, primero consulta si el pedido existe y, si existe, lo muestra |
| Pedido creado | Estado, código, productos, total, forma de entrega y cuándo lo llaman. Al recargar no se repite el plazo de la llamada |
| El pedido ya existía (200, o la consulta anterior) | El pedido, que valen los datos de entrega del primer envío y cómo cambiarlos |
| Recibido con la reserva vencida | Hasta cuándo se apartaron las unidades y que el pedido sigue abierto |
| Confirmado, entregado o cancelado | El estado, sin prometer otra llamada |

**Cambios al construirla:** el municipio empieza sin elegir, para que nadie pida a Medellín por descuido. La pausa de 1 segundo evita que el segundo clic de un doble clic acepte un total que el cliente no leyó. «Saltar al contenido» mueve el foco sin cambiar la dirección, porque borraría el enlace.

**WhatsApp:** «escríbanos» es un enlace solo si hay un número configurado; el mensaje lleva el código de la cotización, nunca el token ni los datos de entrega. Cuando la página muestra un pedido y la pestaña recuerda el enlace de esa misma cotización (código exacto), lo olvida, y el botón flotante de las demás páginas vuelve al saludo general. Si recuerda otra cotización, la conserva.

**Mensajes:** «Escriba un teléfono de 10 dígitos» · «Elija el municipio» · «Escriba la dirección de entrega» · «Necesitamos su autorización para entregar el pedido».

### Bandeja

El pedido aparece primero en «Requieren acción» mientras su reserva siga activa, con la etiqueta **Pedido web**. Muestra entrega, teléfono, dirección, notas y hasta cuándo están apartadas las unidades. Botones: **Confirmar pedido**, **Cerrar solicitud** (venta entregada o perdida). Una vez confirmado pasa a «Por cerrar», que va en este orden (decisión del dueño del 2026-12-03): 1) pedidos web confirmados, 2) compras confirmadas por WhatsApp, 3) pedidos web sin confirmar con la reserva activa y 4) el resto, incluidos los pedidos web vencidos; dentro de cada grupo, urgencia y antigüedad. Con la reserva vencida muestra «Reserva vencida: revise existencias». Junto al teléfono dice que no está verificado y, si el cliente tiene crédito, recuerda el procedimiento de §7. Si el cierre responde con `campos.usar_apartadas_sin_confirmar`, muestra ese texto y ofrece vender esas unidades, que vienen en `campos` por producto (BR-19).

**Cómo quedó:**
- **Aceptar el aviso de BR-19** es una casilla. Vale para un solo envío: se descarta si la venta cambia, si cambian los datos de la solicitud, si la API la rechaza o si se cierra el diálogo. Manda las unidades del aviso; la página no acepta por su cuenta.
- **Crédito:** el recordatorio de SR-34 sale junto al teléfono del pedido y en los dos diálogos.
- **Diálogos de confirmar y cerrar:** leen la solicitud de la última carga, y la lista se vuelve a pedir después de cada rechazo. Conservan lo escrito. Si la solicitud ya no aparece y las listas están completas, lo dicen y no dejan seguir. Si una lista está cortada en 100 y la solicitud no aparece, dicen que puede estar fuera de las primeras 100, muestran los últimos datos y dejan enviar: decide la API.
- **Nombres (BR-21):** si el producto cambió de nombre, la tarjeta, los dos diálogos y *Cerradas* dicen «Nombre aceptado (hoy se llama «Nombre de hoy»)».
- **Unidades apartadas:** cada repuesto separa las confirmadas («no se pueden usar») de las que están sin confirmar.
- **Indicadores:** una solicitud que está en las dos listas cuenta una sola vez: en «Requieren acción», no en «Por cerrar», ni en el número ni en el detalle. Si la lista de la que sale está cortada, el número lleva «+».
- **Lista cortada:** con 100 filas dice que puede haber más y que la búsqueda solo revisa esas.

### Accesibilidad y celular

- Etiqueta en cada campo, errores con `aria-describedby` y foco en el primer error.
- La cantidad se escribe o se cambia con botones de al menos 44 px que tienen nombre accesible.
- El cambio de entrega se anuncia; ningún estado se indica solo con color.
- Una columna bajo 600 px, sin desplazamiento horizontal, y todo se usa con teclado.

## 9. Comprobación cruzada (ARC-DES-011)

| # | Comprobación | Resultado |
|---|---|---|
| 1 | Cada requisito está cubierto | **CUMPLE.** RF-01, RF-02 → §6 y §8 Ficha. RP-01, RP-04, RP-05 → `/api/pedido`. RP-02 → `pedido_url`. RP-03 → BR-12 y bloqueo. RP-06 → `…/pedido/confirmar`, BR-14, BR-15, BR-19. RP-07 → BR-11 y `/api/agente/*`. RP-08 → §5 |
| 2 | Cada entidad tiene regla de acceso | **CUMPLE.** `pedidos` y `disponible_actual`, §5 |
| 3 | Cada endpoint usa entidades del modelo y dice quién lo llama | **CUMPLE.** §6 |
| 4 | Cada pantalla usa operaciones del contrato | **CUMPLE.** Ficha: `GET /api/catalogo/{sku}`. Pedido: `GET` y `POST /api/pedido`. Bandeja: `GET /api/bandeja`, `…/pedido/confirmar`, `…/cierre` |
| 5 | Cada mitigación apunta a un elemento | **CUMPLE con observación.** TH-19 no tiene control técnico: depende de PD-07. TH-20 depende de que el personal siga el procedimiento de §7 |

## 10. Decisiones que solo puede tomar el dueño

Ningún valor de «Propuesta» viene de las fuentes. El dueño aceptó las ocho propuestas en la conversación del 2026-12-02. Siguen abiertos el costo del domicilio (PD-02) y la revisión legal del texto (PD-08).

| ID | Decisión | Propuesta |
|---|---|---|
| PD-01 | Cómo se paga un pedido web | Al recibir o en el mostrador. Los clientes con crédito, según su condición registrada |
| PD-02 | Costo del domicilio | Desconocido. Hasta tener una cifra, el asesor lo informa al llamar y la página lo dice |
| PD-03 | Cuánto dura la reserva sin confirmar | Hasta el cierre del siguiente día de atención. Desde que gerencia mantiene los festivos, los salta igual que los domingos: un pedido del lunes 2026-12-07 aparta hasta el miércoles 9, a las 6:00 p. m. |
| PD-04 | Cuándo se borran teléfono, dirección y notas | 30 días después de cerrar la solicitud. Un pedido que nadie cierra los conserva |
| PD-05 | Pedido mínimo | Ninguno |
| PD-06 | Motivo al cancelar un pedido falso o sin respuesta | Usar los 5 actuales. Ninguno describe bien este caso y puede distorsionar el informe de pérdidas; agregar uno cambia una restricción de la base |
| PD-07 | Descuento de taller sin verificar | Aceptarlo por ahora; el asesor lo revisa al llamar |
| PD-08 | Texto de la autorización de datos | El de §8, revisado por quien responda por la Ley 1581. **Abierto:** quién borra los archivos de `respaldos/` y en qué plazo (§5) |

## 11. Solicitud de aprobación (GOV-AUTH-012, GOV-AUTH-008)

| Alcance | Autoriza a planear | Cambios que nombra |
|---|---|---|
| `DESIGN-FICHA-01` | La ficha de producto | 2 campos nuevos en `GET /api/catalogo/{sku}`; página `/repuesto` |
| `DESIGN-PEDIDO-WEB-01` | El pedido en la web | Migración v14, aprobada como v9 (`pedidos`, `disponible_actual`); rutas de §6; reglas BR-11 a BR-17; página `/pedido`; 1 tipo nuevo de correo en Make; ADR-009 |

```yaml
approval_id: APR-PEDIDO-WEB-01
approver: "<nombre>"
granted_at: "<fecha y hora>"
expires_at: "<fecha y hora>"
scope: [DESIGN-FICHA-01, DESIGN-PEDIDO-WEB-01]   # quite el que no apruebe
conditions: "PD-01 … PD-08: <aceptadas como se proponen | cambios>"
```

Aprobar el diseño **no** autoriza a programar ni a desplegar: después viene el plan de tareas, con su propia aprobación.

## 12. Limitaciones

- Se diseñó leyendo el código; no se ejecutó la aplicación ni se consultó producción.
- No se sabe si en producción están configurados Make, el número de WhatsApp y el agente. RP-02 depende de Make.
- Las compras confirmadas por WhatsApp siguen **sin** apartar unidades, como hoy: BR-18 solo comprueba que haya al preparar y al confirmar. Incluirlas es otro cambio.
- El pedido compara el total, no los productos; la confirmación y el cierre, también. Si el mismo cliente cambia por WhatsApp unos productos por otros con **exactamente** el mismo total mientras tiene abierta la página, el cambio no se detecta y se piden los productos nuevos. Siempre se usan los precios oficiales, y el asesor llama antes de entregar.
- **El nombre que se guarda es el del momento del pedido,** no el que mostraba la página abierta. Si gerencia lo cambia entre las dos cosas, el total no cambia, el pedido se acepta y la página muestra enseguida el nombre guardado. Igual que con los productos, no se compara.
- **Festivos:** la reserva y el plazo usan los que están registrados en *Proveedores y festivos* al hacer el pedido. Uno que falte cuenta como día normal. La fecha se guarda con el pedido: agregar o quitar un festivo después no cambia las reservas que ya existen, así que una puede vencer en un festivo registrado tarde. El pedido sigue en la bandeja y se puede confirmar si hay unidades (`test_un_festivo_registrado_despues_no_cambia_las_reservas_que_ya_existen`).
- Los requisitos de §2 los redactó el autor a partir de la petición del dueño; se aprueban junto con el diseño.
