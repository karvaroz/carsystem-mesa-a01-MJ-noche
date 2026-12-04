# DESIGN-MKT-01 · Página /marketing y reglas de precio de E-Commerce

**Estado:** aprobado por la dueña; registro APR-MKT-01 firmado el 2026-12-02 (sección 13) · **Fecha:** 2026-12-02 · **Playbook:** K083 (diseño, modo brownfield-feature)
**Código:** este repositorio, sobre `main` en el commit `b3a5bc2` (migración v7). El diseño no contiene código; lo que se construyó está en la rama `feat/marketing-precios` y su decisión en [ADR-010](../architecture/decisions/ADR-010-volumen-y-margen.md).
**Origen:** entregable de Marketing, E-Commerce y Coordinación, versión 3.0 (2026-12-02).

## 1. Para qué

Marketing entregó un documento con cifras fijas. Se quiere que sus análisis vivan dentro de Carsystem 360 con datos de la base, y que sus reglas de precio las aplique la API en todas las cotizaciones.

**Quién lo usa:** gerencia. La página muestra costos, márgenes y clientes con nombre, y la guía reserva la cartera RFM a gerencia.

**Resultado esperado:** cubre NEG-02 (panel), NEG-03 (costo máximo por venta y escenario −20 %), NEG-11 (segmentos y regla por segmento) y NEG-14 (margen mínimo, pruebas de precio y punto de reorden).

### Qué incluye
1. Página `/marketing/`, solo lectura, con datos de la API.
2. Margen mínimo del 27 % del precio en todas las cotizaciones.
3. Descuento por volumen de 1, 2 y 3 %, editable por gerencia.

### Qué no incluye
- Carsystem Puntos y los valores de la oferta de inauguración: Marketing los marca como no aprobados. La oferta ya se puede crear en *Precios y reglas*.
- Negociaciones especiales con autorización de gerencia.
- Diagramas y tarjeta de producto: la guía pide hacerlos a mano.
- Cambiar el aviso de reorden de *Existencias* o los cinco grupos de *Cartera RFM*.
- Crear las campañas WA-TAL: se hace en *Gerencia › Campañas* cuando haya fechas e inversión real.

### Qué sería un fracaso aunque funcione
- Publicar costos, márgenes o clientes en una página abierta.
- Inventar inversiones para llegar a tres campañas con ROAS.
- Dos pantallas que califiquen distinto la misma campaña.
- Cambiar el precio de una cotización ya enviada.

## 2. Decisiones

| # | Decisión | De quién |
|---|---|---|
| D1 | Página y precios reales, no solo la página | Dueña, 2026-12-02 |
| D2 | El descuento por volumen **se suma** al 5 % de los talleres | Dueña, 2026-12-02 |
| D3 | Tramos: 1 % desde $500.000, 2 % desde $1.000.000, 3 % desde $2.000.000 | Marketing, piloto |
| D4 | Margen mínimo: 27 % **del precio** | Marketing, provisional. **Se confirma al aprobar este diseño** |
| D4.1 | El 27 % se mide sobre el precio **con IVA**, como en el documento de Marketing (ver 4.5) | Dueña, 2026-12-02 |
| D5 | Volumen y oferta no se suman entre sí en una referencia: se aplica el mayor | Propuesta, según la regla de no acumulación de Marketing |
| D6 | Los tramos se guardan con las demás reglas de precio, no en el código | Propuesta, presentada a la dueña |
| D7 | Una cotización de WhatsApp vigente y sin cambios conserva su precio al confirmar la compra | Propuesta (ver 4.2) |
| D8 | La página agrega dos grupos de clientes a los tres de Marketing: «Sin compras recientes» y «Sin compras» | Propuesta (ver 5.3) |

## 3. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **Tramos en `reglas_precio` (elegido)** | Gerencia los edita sin desplegar; la auditoría registra cada cambio | Requiere la migración v8 |
| Tramos fijos en el código | Sin cambios en la tabla de reglas | Cada cambio exige desplegar y no queda auditado |
| Publicar el HTML de Marketing | Inmediato | Cifras congeladas, y expone clientes y márgenes |

Para combinar los descuentos se compararon tres opciones. «Gana el mayor» deja el volumen sin efecto en talleres (5 % siempre supera a 3 %) y «reemplaza» les sube el precio a todos. La dueña eligió sumar.

## 4. Reglas de precio

### 4.1 Fórmula

```text
descuento de la línea = segmento + max(oferta vigente, tramo de volumen)
precio unitario       = max(lista × (1 − descuento), piso), a la centena
piso                  = costo × (1 + 36,99 %), hacia arriba a la centena
```

- **27 % del precio equivale a 36,99 % sobre el costo** (1 ÷ 0,73 − 1). El sistema guarda el margen sobre el costo, tanto en la API como en la función `precio_minimo()` de la base, así que se guarda `36,99`. Las pantallas muestran «27 % del precio».
- **El tramo** se elige con la suma de *precio de lista × cantidad* de las referencias elegibles de la cotización.
- **Referencia elegible:** su piso permite al menos 1 % de descuento sobre la lista. Una no elegible no suma al subtotal ni recibe descuento por volumen; conserva el de segmento u oferta hasta su piso. Hoy las 12 son elegibles.
- **Tope por referencia:** lo da el piso. Batería: 1,43 %. Alternador: 1,32 %. Ninguna referencia subsidia a otra.
- Si un tramo alto tuviera menos porcentaje que uno bajo, se aplica el mayor alcanzado: comprar más nunca da menos descuento.
- Si dos tramos activos tuvieran el mismo subtotal mínimo, la API rechaza el segundo con 409.

### 4.2 Dónde aplica

Todas las cotizaciones pasan por `cotizar()` en `app/reglas/precio.py`. Ahí se calcula el tramo, una vez por cotización.

| Lugar | Comportamiento |
|---|---|
| Respuesta automática de la web, pedido registrado por el personal, confirmación en la bandeja | Tramo del pedido completo |
| WhatsApp, al cambiar el carrito | Se recalcula todo el pedido con las reglas del momento, como hoy. El agente muestra el total nuevo antes de confirmar |
| WhatsApp, al confirmar sin cambios (`preparar_compra`) | **Cambia:** hoy recalcula siempre. Si la cotización está vigente, conserva precios, total y vigencia. Si venció, recalcula y muestra el total nuevo |
| Alternativas que sugiere el agente | **Cada una se cotiza por separado.** Hoy van juntas en una llamada: sumarían un subtotal que nadie pidió y darían un tramo falso |
| Referencias agregadas al cerrar la venta | El tramo usa solo lo agregado. Lo ya cotizado conserva su precio |
| Cotizaciones ya enviadas | No cambian, salvo que el cliente cambie el carrito o la cotización venza. No se reescriben sus precios: la base rechazaría uno bajo el piso nuevo |

### 4.3 Lo que el agente de WhatsApp puede decir

El agente solo puede escribir porcentajes oficiales.
- Al ver la cotización se calcula `cotizar()` sobre el carrito actual. El descuento total de una línea («7 %») es oficial solo si su precio calculado es igual al guardado y no quedó en el piso.
- Esa lista **reemplaza** la anterior. Hoy se acumula, y un tramo seguiría siendo oficial después de reducir el pedido. Los montos en pesos se siguen acumulando.
- No hace falta guardar el descuento por línea ni más columnas.
- El cliente no recibe el texto «Precio mínimo»: la regla de esa línea dice «Descuento ajustado».
- Una oferta menor que el tramo no se anuncia como «Ya está aplicada».

### 4.4 Efecto en los precios

- **Talleres, pedido pequeño:** la batería pasa de $365.800 a $379.500 y el alternador de $655.500 a $680.900. Las otras diez no cambian.
- **Particulares, pedido pequeño:** sin cambios.
- **Pedidos desde $500.000:** bajan según el tramo.

### 4.5 El IVA y el 27 %

Los precios incluyen IVA. El expediente define el costo solo como «costo unitario promedio de compra» y **no dice si lo incluye**. El documento de Marketing compara ambos directamente y no menciona el IVA.

| Si el costo… | El 27 % de este diseño significa |
|---|---|
| Incluye IVA | 27 % real |
| No incluye IVA (con tarifa del 19 %) | Cerca de 13 % real en el piso |

Exigir un 27 % sin IVA, si el costo no lo incluye, dejaría el piso por encima del precio de lista actual en 10 de las 12 referencias: subirían casi todos los precios. Por eso la dueña decidió (2026-12-02) conservar el criterio de Marketing. Se rotula el margen «sobre el precio con IVA» en las pantallas, hasta que el equipo confirme el costo. Cambiarlo después es cambiar el porcentaje de una regla.

## 5. Página /marketing/

Ruta exportada `/marketing/`, en el menú *Gerencia* como «Marketing». Usa los componentes existentes (`Pagina`, `Kpis`, `TablaDatos`, `Insignia`, `useRecurso`) y ninguna biblioteca nueva.

```text
Gerencia › Marketing                                [Actualizar]
Inversión $1.500.000 | Ventas atribuidas $6.211.000 | ROAS pauta 1,07 | Margen mínimo 27 %

Campañas                                     [Administrar campañas]
  CMP-02 Baterías   9 → 5 → 2   $425.000 por venta   1,81  Rojo
  CMP-03 Talleres   6 → 6 → 4   sin inversión        N/A

¿Y si se invierte menos?   [-----o-------] −20 %
  $1.500.000 → $1.200.000 · ahorro $300.000 · ventas estimadas $1.278.400

Segmentos      Corte: (•) Hoy  ( ) 30 sep 2026
Margen y descuento máximo por referencia
Punto de reorden
Pendiente de aprobar
```

### 5.1 Campañas
- Reutiliza `campanas.metricas()` y la tabla actual.
- **Umbral de ROAS:** `ROAS_UMBRAL` si está configurado; si no, 1 ÷ margen mínimo = 3,70.
- Si `ROAS_UMBRAL` está configurado, la página lo respeta: es el mismo que usa la alerta.
- **Colores:** verde sobre el umbral, amarillo igual (a dos decimales), rojo debajo, «N/A» sin inversión.
- **Resultados** (gerencia) pasa a usar el mismo umbral; hoy muestra verde desde 1.
- **Indicadores** (público al aprobar este diseño; solo gerencia desde el 2026-12-03) muestra el ROAS sin color: el umbral revelaría el margen.
- **Costo máximo por venta** = valor promedio por venta de la campaña × 27 %. Es una propuesta coherente con el umbral; el documento de Marketing no lo define.
- Los avisos de Make no cambian: siguen apagados si `ROAS_UMBRAL` está vacío.
- **Cambio del 2026-12-03 (aprobado por la dueña):** producción define `ROAS_UMBRAL=3.70` en Terraform, así que allí los avisos quedan activos al aplicarlo.
- Si hay menos de tres campañas con ROAS, la página lo dice: «2 de 3 campañas con ROAS».

### 5.2 Escenario de inversión
- Control de 0 a 50 % de reducción, en pasos de 5, que empieza en 20 %.
- Usa solo campañas con inversión y mantiene su ROAS combinado sin redondear. No guarda nada.
- Nota visible: «Simulación proporcional, no un pronóstico».

### 5.3 Segmentos
Reglas de Marketing, en este orden, con ventas y cotizaciones hasta la fecha de corte:

| Grupo | Regla |
|---|---|
| Alto valor | Última compra hace 15 días o menos, 4 compras o más y más de $2.000.000 |
| Recurrentes | 2 compras o más y última hace 30 días o menos |
| Compra única | Una compra |
| **Sin compras recientes** (nuevo) | 2 compras o más y última hace más de 30 días |
| **Sin compras** (nuevo) | Cotizó y todavía no compra. Cuenta en la conversión total, para no inflarla |

«Sin compras recientes» hace falta porque las reglas de Marketing no cubren ese caso. Con las ventas del expediente y la fecha de hoy, 10 de los 12 clientes quedarían sin grupo. También es el público natural de WA-TAL-02, reactivación.

- Dos cortes: **Hoy** (inicial) y **30 sep 2026**, que reproduce el documento.
- Por grupo: clientes, compras, valor, % del valor, cotizaciones, ganadas y conversión. Debajo, la lista de clientes con su grupo.
- Las cotizaciones del sistema cuentan en la conversión cuando están cerradas, como en KPI-07.

### 5.4 Margen y reorden
- **Margen:** margen a precio de lista y descuento máximo hasta el piso, por referencia, con el costo vigente.
- **Reorden propuesto** = techo(unidades vendidas jul–sep ÷ 92 × días de reposición + stock mínimo). Se marca si el saldo actual es menor o igual.
- El saldo es el actual. La demanda es la de julio a septiembre, la ventana del documento.
- Se rotula «Propuesta de Marketing, por confirmar con Operaciones», porque *Existencias* sigue avisando con el stock mínimo. Con el conteo del 30 de septiembre difieren en el radiador (RE-501).

### 5.5 Pendiente de aprobar
Texto fijo y breve: oferta de inauguración (con enlace a *Precios y reglas*), Carsystem Puntos y margen definitivo.

### 5.6 Estados y accesibilidad
- Cargando, error con reintento y sin permiso, como las demás páginas de gerencia. El asesor ve «sin permiso».
- El color siempre va con texto. El control deslizante tiene etiqueta, se usa con teclado y anuncia su valor.
- En teléfono, las tablas usan la vista por tarjetas de `TablaDatos`, sin desplazamiento horizontal de la página.

### 5.7 Precios y reglas
- El formulario agrega el tipo «Volumen», con *Pedido desde ($)* y *Descuento %*, sin segmento ni referencia.
- La ayuda explica: «Segmento se suma a la mayor entre oferta y volumen».
- El margen se muestra como «27 % del precio (36,99 % sobre el costo)».

## 6. Datos: migración v8

Solo agrega. La ejecuta el dueño de las tablas; la aplicación pasa a exigir la versión 8.

| Cambio | Detalle |
|---|---|
| `reglas_precio.subtotal_minimo_cop` | `integer`, nulo salvo en volumen |
| Tipo `volumen` | Se amplía `reglas_precio_tipo_check` |
| Restricción nueva | `volumen` exige `subtotal_minimo_cop > 0`, sin segmento ni SKU; los demás tipos lo dejan nulo |
| Índice único parcial | Un solo tramo activo por `subtotal_minimo_cop` |
| Datos | Los tres tramos de D3 y una regla nueva `margen_minimo` de 36,99 desde la fecha de la migración. La anterior se conserva |

- Los datos se insertan **una sola vez**, al pasar de una versión menor a 8, para no pisar cambios de gerencia.
- En una base todavía sin productos no se insertan: restaurar un respaldo crea primero el esquema vacío, y las reglas nuevas chocarían con las guardadas.
- No cambian `precio_minimo()`, los permisos, la auditoría ni la seguridad por fila de la tabla.
- `MARGEN_MINIMO_PCT` queda como respaldo si no hay regla; su valor por defecto pasa de 20 a 37.

**Reversa:** desactivar la regla de 36,99 (vuelve a regir la anterior) y los tres tramos. La columna puede quedarse. Los precios ya cotizados no se tocan.

## 7. API

| Método y ruta | Rol | Cambio |
|---|---|---|
| `GET /api/marketing?corte=AAAA-MM-DD` | gerencia | Nuevo, solo lectura. `corte` es opcional (hoy, Bogotá); una fecha futura o inválida da 422 |
| `GET /api/reglas-precio` | gerencia | Agrega `subtotal_minimo_cop` |
| `POST` y `PUT /api/reglas-precio` | gerencia | Aceptan `tipo: "volumen"`. 422 si falta el subtotal o trae segmento o SKU; 409 si el tramo ya existe |
| `GET /api/resultados` | gerencia | Agrega `roas_umbral` |

Respuesta de `/api/marketing`:

```json
{
  "corte": "2026-12-02",
  "margen": { "sobre_costo_pct": 36.99, "del_precio_pct": 27.0 },
  "roas_umbral": 3.7,
  "campanas": [{ "…campos de campanas.metricas": "", "costo_maximo_venta_cop": 207765, "estado": "rojo" }],
  "segmentos": [{ "grupo": "Alto valor", "clientes": 3, "compras": 17, "valor_cop": 12443000, "valor_pct": 45.2, "cotizaciones": 35, "ganadas": 17, "conversion_pct": 48.6 }],
  "clientes": [{ "cliente_id": "C001", "nombre": "Taller La 80", "segmento": "Taller", "compras": 4, "valor_cop": 2975000, "dias": 7, "grupo": "Alto valor" }],
  "referencias": [{ "sku": "EL-401", "producto": "Batería 12V 60Ah", "margen_lista_pct": 28.05, "descuento_maximo_pct": 1.43, "existencias": 7, "punto_reorden": 11, "reponer": true }]
}
```

Los cálculos van en `app/reglas/marketing.py`. Reutilizan `campanas.metricas`, `precio.margen_minimo` y la consulta de ventas que hoy está en `app/api/resultados.py`.

## 8. Seguridad

No hay límites de confianza, roles ni datos personales nuevos.

| Requisito | Verificación |
|---|---|
| `/api/marketing` exige rol gerencia en la API, no solo en el menú | Sin sesión 401; asesor 403 |
| El costo y el porcentaje de margen no salen a asesores, clientes ni páginas públicas. El asesor sigue viendo «ajustado al precio mínimo», porque Marketing pide mostrarle el motivo del tope | `/api/kpi/publico`, `/api/catalogo` y `/api/existencias` no cambian sus campos; el agente no recibe «Precio mínimo» |
| Solo gerencia crea o cambia tramos, con usuario y hora | Prueba de rol y de auditoría |
| Entradas validadas y consultas parametrizadas | `corte`, subtotal y porcentaje fuera de rango dan 422 |
| La IA no fija precios ni porcentajes | El agente rechaza un porcentaje no aplicado |

## 9. Pruebas de aceptación

**Precio** (precios y costos del expediente; «Taller» incluye su 5 %):

| # | Pedido | Subtotal | Tramo | Particular | Taller |
|---|---|---|---|---|---|
| 1 | 1 SU-301 + 1 MO-202 | $706.000 | 1 % | $698.900 | $663.600 |
| 2 | 2 RE-501 + 1 MO-202 + 1 FR-101 | $1.498.000 | 2 % | $1.468.000 | $1.393.000 |
| 3 | 4 SU-301 + 3 MO-202 + 1 FR-101 | $2.532.000 | 3 % | $2.456.000 | $2.329.400 |
| 4 | Oferta de prueba de 5 %, vigente y vencida | — | — | Aplica solo dentro de la vigencia; con tramo, gana el mayor | Igual, más 5 % |
| 5 | 2 EL-401 + 1 EL-402 + 2 MO-202 | $2.300.000 | 3 % | $2.254.700 | $2.212.700 |

La oferta de la prueba 4 es un dato de prueba, no una condición comercial.

Además:
- Los límites exactos: $499.999, $500.000, $999.999, $1.000.000, $1.999.999 y $2.000.000.
- Ninguna línea queda bajo el 27 % del precio, con cualquier combinación de reglas.
- Una referencia sin capacidad de 1 % no suma al subtotal ni recibe volumen.
- Las alternativas del agente no reciben un tramo por sumarse entre sí.
- Una cotización enviada antes de v8 conserva su precio al cerrarla el asesor y al confirmarla por WhatsApp si está vigente; vencida, se recalcula.
- Tras reducir el carrito, el porcentaje del tramo anterior deja de ser oficial.
- v8 sobre una base v7 y sobre una base vacía; repetirla no pisa un tramo editado.

**Página:**
- Con `corte=2026-09-30` y solo los datos del expediente, los segmentos son los del documento: 3, 7 y 2 clientes; $12.443.000, $14.836.000 y $236.000; conversión de 48,6, 47,2 y 25,0 %.
- Con `corte=2026-12-02` y solo esos datos: 2 de compra única y 10 sin compras recientes.
- El escenario de −20 % da $1.200.000 y $1.278.400.
- Con el conteo del 30 de septiembre hay cinco referencias por reponer: FR-101, MO-201, EL-401, RE-501 y FI-601.
- Con `ROAS_UMBRAL` vacío, CMP-02 sale en rojo en *Marketing* y en *Resultados*.
- Un cliente con cotizaciones perdidas y sin compras aparece en «Sin compras» y baja la conversión total.

Las pruebas existentes deben seguir en verde. Si una fija el margen de 20 % como regla vigente, se actualiza por D4 y se declara en el informe.

## 10. Entregas y publicación

| Tarea | Contenido | Depende de |
|---|---|---|
| TASK-MKT-01 | Migración v8, cálculo de precio, agente de WhatsApp y pruebas de precio | `feat/pantallas-gestion` en `main` |
| TASK-MKT-02 | Tipo «Volumen» y margen del 27 % en *Precios y reglas* | 01 |
| TASK-MKT-03 | `GET /api/marketing`, página, menú, ruta de CloudFront, y ROAS en *Resultados* e *Indicadores* | 01 |
| TASK-MKT-04 | ADR-010 (reglas por volumen y margen del 27 %), contrato, modelo de datos, interfaz y README | 01 a 03 |

Cada tarea es un cambio separado, con revisión de una sesión distinta a la del autor.

**Orden para publicar, a cargo de la dueña:** respaldo → migración v8 → Terraform (ruta `/marketing`) → Desplegar. El 27 % rige desde la migración, aunque la aplicación anterior siga activa; los tramos, desde el despliegue. Conviene hacer los pasos seguidos.

## 11. Lo que queda a criterio de quien construye
Nombres internos, división de componentes, textos menores y estilo visual dentro del diseño actual.

## 12. Comprobación cruzada y límites

| Comprobación | Resultado |
|---|---|
| Cada requisito tiene un elemento de diseño | NEG-02, 03, 11 y 14: secciones 4 y 5. NEG-04 queda parcial: solo hay dos campañas con inversión |
| Cada dato de la pantalla sale de un endpoint | Sección 7; el escenario se calcula en el navegador con esos datos |
| Cada endpoint tiene rol y datos definidos | Secciones 6 a 8 |

- Las cifras del documento se recalcularon con los nueve CSV y coinciden.
- **Sin verificar:** el margen, el `ROAS_UMBRAL` y la versión de la base que hay hoy en producción.
- **Sin confirmar:** si el costo promedio incluye IVA (4.5).
- El margen es bruto: no incluye gastos operativos.

## 13. Solicitud de aprobación (GOV-AUTH-012, K088)

Aprobar autoriza a escribir y probar el código, incluidos el cambio de esquema v8, los endpoints de la sección 7 y las reglas de negocio D2 a D5 y D7. **No** autoriza a fusionar, migrar producción, aplicar Terraform ni desplegar.

La completa una persona con nombre; ningún agente la llena:

```json
{
  "id": "APR-MKT-01",
  "approver": "Karina Vargas Rios",
  "scope": ["DESIGN-MKT-01", "TASK-MKT-01", "TASK-MKT-02", "TASK-MKT-03", "TASK-MKT-04"],
  "granted_at": "2026-12-02T18:49:16-05:00",
  "expires_at": "2026-12-12T23:59:00-05:00",
  "conditions": ""
}
```

## 14. Cambios durante la construcción

Esta sección se agregó al copiar el diseño a este repositorio. Las secciones 1 a 13 son las aprobadas; solo cambió la línea de estado y la de código del encabezado. Donde el código y el texto de arriba difieren, vale el código.

| Tema | Diseño | Código |
|---|---|---|
| Secuencias en v8 | Sin mención; el plan pedía reiniciar la secuencia de `reglas_precio` | v8 **no toca secuencias**. Al restaurar un respaldo, `scripts/respaldo.py` avanza las identidades antes de reaplicar las migraciones, para que las filas que estas insertan no choquen con las restauradas. Una migración en vivo que reiniciara una secuencia (la revisión lo comprobó con la de `auditoria`) la haría retroceder |
| Confirmar una cotización de WhatsApp vencida (4.2) | Se recalcula y se muestra el total nuevo | `confirmar_compra` **la rechaza** con `{"ok": false, "error": …}`. El agente vuelve a mostrar el resumen con el total actualizado y pide otro «sí». Una cotización vigente conserva precios, total y vigencia |
| Textos de descuento en la cotización (4.3) | «Descuento ajustado» cuando el piso limita la línea | Igual, y además «Precio cotizado» cuando el cálculo de hoy no coincide con el precio guardado y la línea no trae texto (la web y la bandeja guardan el precio sin él). El texto «Precio mínimo» de versiones anteriores se muestra como «Descuento ajustado» |
| Tramo duplicado (4.1, sección 7) | 409 si ya existe un tramo activo con el mismo subtotal | También da 409 si el tramo activo existente ya pasó su fecha final: el índice único mira `activo`, no la vigencia. Hay que desactivarlo primero. Lo decide la base (índice `reglas_precio_tramo_activo`), así que cubre dos envíos a la vez |
| `GET /api/margen-minimo` (sección 7) | Sin cambio | Devuelve también `del_precio_pct` (por ejemplo 27,0). Es el margen sobre el costo expresado como parte del precio, con un decimal |
| Pruebas de la página | Sin mención | El cálculo del escenario de inversión vive en `frontend/lib/escenario.mjs` y el CI lo prueba con `node --test`. La lista de rutas del arranque del CI incluye `/marketing/` |
