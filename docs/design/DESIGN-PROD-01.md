# DESIGN-PROD-01 · Página Productos: crear y editar referencias con sus fotos

**Estado:** aprobado por la dueña en la conversación del 2026-12-03; registro APR-PROD-01, transcrito por su instrucción (sección 13). **Construido en la rama, sin fusionar ni publicar** (diferencias en la sección 14) · **Fecha:** 2026-12-03 · **Playbook:** K083 (diseño, modo brownfield-feature)
**Código base:** `main` en el commit `eb7ec82` (migración v8). Implementado en la rama `claude/gerencia-product-image-management-142024` (commits `a573253` a `44598f6` y los de la documentación); no está fusionado en `main` ni publicado. Este documento no contiene código.
**Decisión:** [ADR-011](../architecture/decisions/ADR-011-alta-de-productos.md) (aprobada con APR-PROD-01)

## 1. Para qué

Gerencia necesita sobre todo **agregar productos nuevos con sus fotos**. Hoy un producto solo entra con la carga inicial de la base. La aplicación permite cambiar el precio y las fotos de las 12 referencias existentes, y nada más.

**Quién la usa:** gerencia. El asesor y el cliente ven el resultado en el catálogo.

**Resultado esperado:** gerencia llena un formulario, elige las fotos y guarda. El producto queda en el catálogo, en *Existencias* y en *Precios y reglas* sin ayuda técnica.

### Qué incluye
1. Página `/gerencia/productos/` con la lista, **Nuevo producto** y **Editar**.
2. Alta de datos, costo, precio, inventario y vehículos en un solo guardado, seguida de la subida de fotos.
3. Proveedor nuevo desde el mismo formulario.
4. Migración v9 (permisos y auditoría).
5. Ajuste del conteo de `app.db.cargar`, que hoy exige exactamente 12 productos.

### Qué no incluye
- Eliminar u ocultar productos. Un producto creado por error se corrige con **Editar**, salvo su SKU.
- Importar desde una hoja de cálculo.
- Categorías nuevas: la base admite seis.
- Reordenar fotos: la primera que se sube es la portada, como hoy.
- Registrar unidades: sigue en *Existencias*.
- Editar o eliminar proveedores.

### Qué sería un fracaso aunque funcione
- Un producto a medias: en el catálogo pero no en *Existencias*, o invisible al buscar por vehículo sin que gerencia lo sepa.
- Perder lo escrito porque falló una foto.
- Crear un producto por debajo del margen mínimo.
- Mostrar el costo o el proveedor a asesores o clientes.

## 2. Decisiones

| # | Decisión | De quién |
|---|---|---|
| D1 | El objetivo principal es agregar productos con sus fotos | Dueña, 2026-12-03 |
| D2 | Página nueva *Productos* en el menú Gerencia | Dueña, 2026-12-03 |
| D3 | Se puede escribir un proveedor nuevo en el formulario | Propuesta, presentada a la dueña |
| D4 | El producto nace con cero unidades y sale «no disponible» hasta registrar la entrada en *Existencias* | Propuesta, presentada a la dueña |
| D5 | Las fotos son opcionales, hasta 5. Sin foto se ve la ilustración actual | Propuesta, presentada a la dueña |
| D6 | No se crea un producto con precio menor que el mínimo | Propuesta, presentada a la dueña |
| D7 | El producto se publica en el catálogo al guardarlo: no hay borrador | Propuesta. **Se confirma al aprobar** |
| D8 | Al editar, el precio se muestra pero se cambia en *Precios y reglas*; el costo sí se corrige aquí, porque hoy no se puede en ninguna pantalla | Propuesta. **Se confirma al aprobar** |
| D9 | El SKU lo escribe gerencia, con una sugerencia, y no se puede cambiar después | Propuesta. **Se confirma al aprobar** |
| D10 | El costo se escribe **con IVA incluido**, igual que el precio | Dueña, 2026-12-03 |
| D11 | Un vehículo da precio automático solo con marca, línea y años; si falta alguno, lo confirma un asesor (4.3) | Propuesta, según los datos actuales y ADR-007. **Se confirma al aprobar** |

## 3. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **Página Productos (elegido por la dueña)** | Igual a *Clientes*; un lugar claro para el catálogo | Una opción más en el menú |
| Formulario dentro de *Precios y reglas* | Sin menú nuevo | La página ya tiene precios y reglas; nadie buscaría ahí un producto nuevo |
| Importar una hoja de cálculo | Rápido para decenas de productos | Las fotos seguirían una por una y los vehículos son difíciles de escribir en filas |

## 4. Página /gerencia/productos/

Usa los componentes actuales (`Pagina`, `TablaDatos`, `BarraHerramientas`, `Dialog`, `useRecurso`, `Fotos`) y ninguna biblioteca nueva. Sigue el patrón de `frontend/app/gerencia/clientes/page.tsx`.

### 4.1 Lista

```text
Gerencia › Productos                                  [Nuevo producto]
[Buscar por SKU, producto o marca…]                      13 productos
 SKU     Producto                      Categoría  Precio     Fotos
 FR-101  Pastillas de freno · Frenotec Frenos     $128.000   3       [Editar]
 FR-103  Líquido de frenos · Frenotec  Frenos     $38.000    Sin fotos [Editar]
```

La búsqueda filtra en el navegador, como en *Precios y reglas*. «Sin fotos» sale como insignia para encontrar lo que falta.

### 4.2 Formulario

| Grupo | Campo | Regla |
|---|---|---|
| Producto | SKU | `AA-000`. Al elegir categoría se sugiere el siguiente número del prefijo más usado en ella (Frenos: `FR-103`); se puede cambiar. Solo lectura al editar |
| | Nombre | 3 a 80 caracteres |
| | Categoría | Frenos, Motor, Suspensión, Eléctrico, Refrigeración o Filtros |
| | Marca | 2 a 40 |
| | Referencia del fabricante | 2 a 40; única |
| | Especificación | Opcional, hasta 200 |
| | Garantía (meses) | 0 a 120 |
| | Proveedor | Lista de los existentes, más «Otro proveedor…», que abre un campo de 2 a 80. Ayuda: «Use el nombre comercial» |
| Precio | Costo promedio, IVA incluido | 1 a 50.000.000, pesos enteros. Ayuda: «Lo que paga al proveedor por unidad, con IVA». El sistema no suma el IVA |
| | Precio de lista, IVA incluido | 1 a 50.000.000. Muestra en vivo el margen y el mínimo, como *Precios y reglas*. Al editar: solo lectura, con enlace a esa página |
| Inventario | Ubicación | 2 a 40 |
| | Stock mínimo | 0 a 10.000 |
| | Días de reposición | 1 a 365 |
| Vehículos | Filas de marca, línea, año desde, año hasta, motor y nota | Ver 4.3 |
| Fotos | Miniaturas y **Agregar foto** | Opcional, hasta 5. La primera es la portada |

Los límites de longitud y los máximos son propuestas de este diseño; la base solo exige los que ya tiene (valores positivos, formato del SKU, categoría).

### 4.3 Vehículos

- Se exige **al menos una fila**: sin filas, el producto no sale al buscar por vehículo.
- Marca, línea, motor y nota son opcionales, pero una línea exige marca. Años de 1950 a 2030, como la API del catálogo, con «desde» menor o igual que «hasta»: **van los dos o ninguno**, porque el selector público ignora un rango abierto y no ofrecería sus años. Marca, línea y motor hasta 40 caracteres; nota hasta 120. Hasta 50 filas, sin repetidas.
- Marca y línea sugieren las que ya existen (`GET /api/catalogo/vehiculos`). Si la marca o la línea ya existe con otras mayúsculas, la API guarda la escritura existente: «mazda» no crea una segunda Mazda en el buscador.
- **Marca sin línea:** solo si esa marca ya tiene alguna línea registrada, en la base o en el mismo formulario. El selector público solo muestra marcas con línea: una marca nueva sin línea no se podría buscar. Si no, 422 «Agregue al menos una línea de Toyota».
- **Cualquier vehículo:** una fila sin marca. El formulario la ofrece como casilla «Sirve para varios modelos: lo confirma un asesor».
- `requiere_asesor` no se pregunta. La API lo calcula: es verdadero si falta la marca, la línea o los años. Coincide con las 26 filas de la base (`db/v3/datos.sql`), incluida FI-601, que la dueña decidió mantener con asesor (ADR-007). Así, editar una fila actual no cambia ese valor.
- El formulario lo explica en cada fila: «Precio automático» si están marca, línea y años; si no, «Lo confirma un asesor».

### 4.4 Guardar un producto nuevo

```text
Crear producto ─▶ POST /api/productos (todo o nada)
   error ─▶ el formulario sigue abierto con lo escrito y las fotos elegidas
   bien  ─▶ sube las fotos en orden, una por una: «Subiendo foto 1 de 3…»
              todas bien ─▶ cierra y avisa
              alguna falla ─▶ el producto queda creado; pasa a «Editar FR-103»
                              con las fotos que sí subieron y el botón para reintentar
```

- La foto necesita un SKU que exista, por eso va después. Se usa `subirFoto` sin cambios.
- Tras crear el producto, el formulario nunca repite el `POST`.
- Mientras guarda o sube, no se puede cerrar el diálogo.
- Aviso final: «FR-103 creado. Registre las unidades en Existencias para que salga disponible», con enlace.
- Si el servidor no tiene bucket de fotos, se muestra el mensaje actual de la API y el producto queda creado sin fotos.

### 4.5 Editar

Mismo formulario con los datos actuales. Las fotos usan el componente `Fotos` (agregar y eliminar al instante, igual que hoy). Los demás campos se guardan con **Guardar**. El botón «Fotos» de *Precios y reglas* se conserva.

### 4.6 Estados, roles y accesibilidad

- **Lista:** cargando, error con reintento, vacío («Ningún producto coincide») y sin permiso, con los componentes actuales. El asesor ve «sin permiso».
- **Errores de campo:** la API devuelve `campos`; el mensaje se muestra en el formulario con `role="alert"`.
- Cerrar con cambios sin guardar pide confirmación.
- Cada campo tiene etiqueta; cada botón de fila dice qué quita («Quitar Mazda 3»); el progreso de las fotos se anuncia (`aria-live`); todo funciona con teclado.
- En teléfono el formulario va en una columna, cada vehículo es una tarjeta y no hay desplazamiento horizontal.

## 5. Datos: migración v9

Solo permisos y auditoría: no cambia tablas ni filas. La ejecuta el dueño de las tablas; la aplicación pasa a exigir la versión 9.

| Cambio | Para qué |
|---|---|
| `GRANT INSERT (nombre) ON proveedores` a `carsystem_api` | Proveedor nuevo. Sin `UPDATE` ni `DELETE` |
| `GRANT DELETE ON compatibilidades` a `carsystem_api` | Quitar un vehículo equivocado |
| Trigger `auditar` en `proveedores` y `compatibilidades` | Hoy ninguna de las dos se audita |

- `productos` y `existencias` ya tienen permisos y auditoría.
- La API no recibe permiso de borrar productos, existencias ni proveedores.
- `compatibilidad_texto` es obligatorio en la base y la API no lo lee. Se genera con los vehículos al crear, y de nuevo al editar solo si los vehículos cambiaron. Ejemplo: «Mazda 3 (2014–2019); Renault». Una fila sin marca se escribe «Varios modelos».
- **Retención:** son datos del negocio, sin fecha de borrado. El nombre de un proveedor queda en la auditoría, que no se puede borrar; por eso se pide el nombre comercial.

**Reversa:** retirar los dos permisos y los dos triggers. La aplicación anterior funciona con la base en la versión 9.

### Conteo de `app.db.cargar`

`verificar` compara con 12 y termina en error si hay más. Con el primer producto nuevo, la próxima migración parecería fallida aunque se hubiera aplicado; con `clientes` ya pasa. `productos`, `existencias` y `clientes` pasan a ser **mínimos**. Las tablas históricas siguen exigiendo el número exacto. Se actualiza el mensaje de `infra/prod/migrar-base.sh`, que advierte sobre `clientes`.

## 6. API

Todas exigen rol gerencia. Errores y validación con el formato actual (`{"error": {"codigo", "mensaje", "campos"}}`). Los modelos Pydantic son la fuente del contrato.

| Método y ruta | Cambio |
|---|---|
| `GET /api/productos` | Agrega `categoria`, `marca` y `fotos` (número de fotos activas). No quita campos |
| `GET /api/productos/{sku}` | Nuevo. Todos los datos del formulario, con `proveedor` (nombre) y `vehiculos`. 404 si no existe |
| `POST /api/productos` | Nuevo → 201 `{sku}` |
| `PUT /api/productos/{sku}` | Nuevo. Mismo cuerpo, sin `sku` ni `precio_cop` → 200 `{sku}` |
| `GET /api/proveedores` | Nuevo → nombres en orden alfabético |
| `PUT /api/productos/{sku}/precio` | Sin cambios |
| `/api/imagenes` | Sin cambios |

```json
{
  "sku": "FR-103", "nombre": "Líquido de frenos DOT 4", "categoria": "Frenos", "marca": "Frenotec",
  "referencia_fabricante": "FT-DOT4", "especificacion": null, "garantia_meses": 6,
  "proveedor": "Distribuidora Andina de Frenos",
  "costo_promedio_cop": 24000, "precio_cop": 38000,
  "ubicacion": "Estantería A-3", "stock_minimo": 10, "tiempo_reposicion_dias": 3,
  "vehiculos": [{"marca": "Mazda", "linea": "3", "anio_desde": 2014, "anio_hasta": 2019, "motor": null, "nota": null}]
}
```

**Reglas del guardado**
- Una sola transacción: proveedor (si es nuevo), producto, existencias y vehículos.
- **Margen:** el trigger de la base revisa el precio al actualizarlo, no al insertarlo. Después de guardar las existencias, y en la misma transacción, la API compara el precio con `precio_minimo(sku)`. Si es menor, revierte todo: 409 «El precio queda por debajo del mínimo permitido», con el valor mínimo. Al editar se hace lo mismo si cambia el costo: un costo mayor puede exigir subir antes el precio.
- **Proveedor:** se busca sin distinguir mayúsculas y, si no existe, se crea. Dos altas simultáneas del mismo proveedor no fallan ni lo duplican.
- **Duplicados:** 409 «Ya existe el SKU FR-103» o «Otra referencia ya usa ese código de fabricante». Lo decide la restricción única de la base, así que cubre dos envíos a la vez.
- **Vehículos al editar:** la lista enviada es la lista final. Se borran los que ya no están y se insertan los nuevos; los iguales no se tocan.
- Dos ediciones a la vez: se serializan y queda la última, como en *Clientes*.
- Un cambio de costo rige en las cotizaciones siguientes. Las enviadas no se reescriben.
- Los cambios de fila los registran los triggers con el usuario de la sesión. Además se registran los eventos `crear_producto` y `cambiar_producto`, con etiquetas en la página de *Auditoría*.

## 7. Seguridad

El modelo de amenazas se actualiza con **SR-22**. No hay límites de confianza, roles ni datos sensibles nuevos, y no aparece ninguna entrada pública.

| Requisito (SR-22) | Cómo se cumple | Verificación |
|---|---|---|
| Solo gerencia crea y edita productos y ve proveedores y costos | `requiere_rol("gerencia")` en cada endpoint | Sin sesión 401; asesor 403, en los cinco |
| Costo y proveedor no salen al catálogo ni a *Existencias* | Esos endpoints no cambian sus campos | Prueba de campos |
| La API no puede borrar productos ni cambiar proveedores | Permisos de v9 | Prueba de permisos con `carsystem_api` |
| Entradas validadas, consultas parametrizadas y texto escapado | Modelos estrictos y React | `<script>` en el nombre se ve como texto; campos extra dan 422 |
| Cada cambio deja usuario y hora | Triggers y eventos | Prueba de auditoría de las cuatro tablas |

Las fotos conservan SR-19.

## 8. Pruebas de aceptación

| # | Dado / cuando | Entonces |
|---|---|---|
| 1 | Gerencia crea FR-103 para una marca nueva, con línea y años | 201. Sale en el catálogo, en el selector y la búsqueda de ese vehículo (primer y último año), en *Existencias* con 0 y en *Precios* |
| 2 | Se registra una entrada de 5 en *Existencias* | El catálogo lo muestra disponible y se puede cotizar |
| 3 | El precio es un peso menor que `precio_minimo`; luego, igual | 409 y ninguna fila guardada, ni el proveedor nuevo; luego, 201 |
| 4 | SKU repetido; código de fabricante repetido | 409 con su mensaje |
| 5 | Proveedor nuevo; el mismo en minúsculas | Se crea una vez y se reutiliza |
| 6 | Sin vehículos; línea sin marca; marca nueva sin línea; un solo año; desde > hasta; filas repetidas | 422 |
| 7 | «mazda» como marca | Se guarda «Mazda» |
| 8 | Fila sin marca; sin línea; sin años; completa | `requiere_asesor` verdadero en las tres primeras y falso en la completa. Corregir la nota de una fila de FI-601 lo conserva verdadero |
| 9 | Editar: quitar un vehículo y agregar otro | Solo cambian esas dos filas, y quedan auditadas |
| 10 | Editar: subir el costo hasta romper el margen | 409 y nada cambia |
| 11 | `PUT` con `sku` o `precio_cop` | 422 |
| 12 | Falla la segunda de tres fotos | El producto existe con dos fotos; se reintenta la que falta sin crear otro producto |
| 13 | v9 sobre una base v8, sobre una vacía y repetida | Queda en la versión 9, sin datos cambiados |
| 14 | `app.db.cargar` con 13 productos; con 11 | Termina bien; termina en error |
| 15 | Restaurar un respaldo con productos y proveedores nuevos | Se restaura y el siguiente proveedor se crea sin choque de identidad |

Las pruebas 1 a 11 y 13 a 15 son de la API y la base (`pytest`). La 12 se comprueba en el navegador, junto con teclado y ancho de teléfono. Las pruebas actuales deben seguir en verde; las que fijan la versión 8 pasan a 9.

## 9. Entregas y publicación

| Tarea | Contenido | Depende de |
|---|---|---|
| TASK-PROD-01 | Migración v9, endpoints, conteo de `cargar` y pruebas | — |
| TASK-PROD-02 | Página, menú, etiquetas de auditoría, `frontend/out`, ruta en `infra/modules/frontend/rutas.js` y en el arranque del CI | 01 |
| TASK-PROD-03 | Contrato de API, modelo de datos, dominio, interfaz, modelo de amenazas (SR-22), despliegue y README | 01 y 02 |

Cada tarea es un cambio separado, con revisión de una sesión distinta a la del autor.

**Orden para publicar, a cargo de la dueña:** respaldo → migración v9 → Terraform (ruta `/gerencia/productos`) → Desplegar.

## 10. Lo que queda a criterio de quien construye
Nombres internos, división de componentes, módulo de los endpoints, textos menores y estilo visual dentro del diseño actual.

## 11. Comprobación cruzada (ARC-DES-011)

| Comprobación | Resultado |
|---|---|
| Cada requisito tiene un elemento de diseño | Alta, edición, fotos, proveedor y vehículos: secciones 4 a 6. El origen es la conversación con la dueña del 2026-12-03; no hay un ID en los requisitos de la guía |
| Cada entidad tiene regla de acceso | Secciones 5 y 7 |
| Cada endpoint usa entidades del modelo y nombra quién lo llama | Sección 6 |
| Cada pantalla usa solo operaciones del contrato | Lista: `GET /api/productos`. Formulario: los de la sección 6, `GET /api/margen-minimo`, `GET /api/catalogo/vehiculos` y `/api/imagenes` |
| Cada mitigación tiene un elemento de diseño | Sección 7 |

## 12. Límites
- **Sin verificar:** la versión de la base y la configuración de fotos que hay hoy en producción.
- **Sin confirmar:** si el costo de las 12 referencias actuales incluye IVA (DESIGN-MKT-01, 4.5). Los productos nuevos sí lo incluyen (D10). Si los actuales no, su margen no es comparable hasta corregir el costo con **Editar**; este diseño no los cambia.

## 13. Solicitud de aprobación (GOV-AUTH-012, GOV-AUTH-008, K088)

Aprobar autoriza a escribir y probar el código en una rama: la migración v9 con los dos permisos y los dos triggers de la sección 5, los endpoints de la sección 6 y las reglas D3 a D11. **No** autoriza a fusionar, migrar producción, aplicar Terraform ni desplegar.

La dueña aprobó el diseño («Approve design») y pidió empezar a construir («Yes, start building») en la conversación del 2026-12-03. **Claude transcribió este registro por instrucción expresa de la dueña** («you do it»); el plazo de 10 días lo puso Claude, igual al de APR-MKT-01, y la dueña puede cambiarlo:

```json
{
  "id": "APR-PROD-01",
  "approver": "Karina Vargas Rios",
  "scope": ["DESIGN-PROD-01", "TASK-PROD-01", "TASK-PROD-02", "TASK-PROD-03"],
  "granted_at": "2026-12-03T01:12:57-05:00",
  "expires_at": "2026-12-13T23:59:00-05:00",
  "conditions": ""
}
```

## 14. Cambios durante la construcción

Las secciones 1 a 13 quedan como se aprobaron. Esto es lo que el código hace de otra manera o además, comprobado en el código y en sus pruebas (`app/api/productos.py`, `frontend/lib/formulario-producto.ts`, `tests/test_productos.py`). Ninguno cambia permisos, tablas ni roles.

| Sección | El diseño decía | Lo construido |
|---|---|---|
| 4.2 | Nombre de 3 a 80 caracteres; los demás textos solo con su largo | El nombre **rechaza cifras de dinero y porcentajes** (usa el mismo detector que revisa las respuestas del agente): se copia al texto de WhatsApp y a la instrucción de la IA, donde una cifra pasaría por un precio, y la revisión de WhatsApp reemplaza toda respuesta que repita un porcentaje no oficial. «Refrigerante 50 %» da 422; la cifra va en la especificación. Las medidas, como «DOT 4», «1,8 L» o «12 V 1000 A», sí se aceptan. Además, **todos los textos** (nombre, marca, referencia, especificación, proveedor, ubicación, y marca, línea, motor y nota de cada vehículo) rechazan saltos de línea y caracteres de control o invisibles, porque se copian a mensajes y a la auditoría |
| 4.3 | Marca, línea y motor hasta 40 caracteres | La **línea** de un vehículo rechaza también `%`, `_` y `\`: el catálogo usa la línea guardada como patrón `LIKE` y esos caracteres harían coincidir otras líneas |
| 4.3 | «Si la marca o la línea ya existe con otras mayúsculas, la API guarda la escritura existente» | La escritura existente se toma de los **otros productos**, no de las filas del mismo SKU: así **Editar** puede corregir las mayúsculas de una marca o línea propias («mazda» → «Mazda»). Una marca sin línea se acepta si otro producto o el mismo formulario le dan una línea; las filas guardadas del producto que se edita no cuentan para eso |
| 6 | «Dos ediciones a la vez: se serializan y queda la última» | Además, la edición **bloquea la fila del producto** (`FOR UPDATE`) mientras guarda, para que un cambio de precio simultáneo en *Precios y reglas* no deje pasar un costo que rompe el margen; la prueba `test_precio_que_baja_mientras_se_edita_el_costo` lo cubre. El alta y la edición usan además el bloqueo global de escritura de la transacción |
| 2 (D4) y 4.4 | El producto nace con cero unidades y sale «no disponible» | El catálogo y la ficha del repuesto dicen **«Bajo pedido»**, como con cualquier referencia sin unidades: se puede agregar a la cotización y la responde un asesor. Al registrar la entrada en *Existencias* pasa a «Disponible» |
| 4.4 | Si una foto falla, «sube las fotos en orden, una por una» y el producto queda creado con las que sí subieron | Si **falla la primera y todavía no hay portada guardada**, la subida **se detiene** y las demás quedan por subir en el mismo orden, para que otra foto no se publique como portada. Con una portada ya guardada, una foto que falla no detiene a las demás |
| 4.4 | «Tras crear el producto, el formulario nunca repite el `POST`» | Antes del primer `POST` y de cualquier reintento, si un envío anterior **no tuvo respuesta** (red caída o error 5xx), el formulario consulta su SKU (`GET /api/productos/{sku}`) y, si el producto quedó creado, lo reconoce y sigue con las fotos en vez de crear otro o mostrar «Ya existe el SKU». Si el SKU es de otro producto, lo dice. Un 404 es lo único que permite enviar de nuevo |
| 6 | «Los cambios de fila los registran los triggers»; evento `cambiar_producto` | El evento `cambiar_producto` muestra los **vehículos quitados y agregados como texto** («Mazda 3 (2014–2019) · motor 1.8 · nota …») en `vehiculos_quitados` y `vehiculos_agregados`, y guarda una sola entrada por guardado; sin cambios, no escribe nada. Las filas técnicas de `existencias` y `compatibilidades` del mismo SKU se ocultan en la vista normal de *Auditoría* (no las de `proveedores`) |
| 5 | `compatibilidad_texto` «de nuevo al editar solo si los vehículos cambiaron» | Se regenera **solo si el texto generado cambia**: corregir el motor o la nota de una fila no lo toca. Se compara con el texto que dan las filas guardadas, no con el guardado, porque el de las 12 referencias iniciales se escribió a mano |

### Límites conocidos

**a. Líneas que empiezan igual (decisión de la dueña, 2026-12-03: «No, leave as is»).** Dos líneas de la misma marca coinciden cuando el nombre de una empieza con el de la otra, así que un vehículo puede recibir el precio automático de un producto de otra línea si los años se cruzan. Ejemplos: CX-3 y CX-30, «3» y «323», Spark y Spark GT. Comprobado con los datos iniciales: FR-101 sirve para Mazda CX-30 (2020–2022) y una solicitud para una CX-3 de 2021 recibe el precio automático; SU-302 sirve para Spark GT (2011–2021) y una para un Spark de 2015 también. La revisión final recomendó enviar esos casos a un asesor; la dueña decidió dejarlo como está. La regla está en `app/api/catalogo.py`, anterior a este diseño; con *Productos* puede aparecer en más líneas.

**b. Años del selector público.** El selector ofrece, por línea, del menor al mayor año escrito en sus vehículos, y sin años ofrece de 2000 a 2026. Agregar un producto con años a una línea que solo tenía filas sin años **reduce los años que se pueden elegir**. Ejemplo: Chevrolet Spark solo tiene una fila sin años (MO-201); si se crea un producto para Spark 2015–2018, el selector ofrece solo esos cuatro años, también para MO-201. Está en el mismo archivo que el punto a y tampoco se cambió.

**c. Otros.**
- **Borrador de la IA:** si el borrador repite un nombre con cuatro cifras seguidas («Batería 12 V 1000 A»), se puede descartar, porque el filtro de precios lo toma por una cifra de dinero. Los números de 1950 a 2039 pasan como años. El asesor escribe entonces la respuesta sin borrador.
- **Nota de polaridad:** en WhatsApp, el aviso de que el vendedor confirma polaridad y borne sale solo con EL-401, no con una batería nueva.
- **Punto de reorden de *Marketing*:** usa las ventas históricas del expediente (`hist_ventas`). Las ventas de un producto nuevo no cuentan y su punto de reorden es igual a su stock mínimo.
- **Marca que se queda sin líneas:** si se quita de un producto la única línea de una marca, el selector deja de mostrar esa marca. Otro producto que la tenga sin línea ya no se encuentra por ella y no se puede guardar («Agregue al menos una línea de Toyota») hasta que alguno tenga una línea de esa marca.

La prueba 12, el alta solo con teclado y el ancho de 375 px se comprobaron en Chromium con la aplicación local y S3 simulado. Falta un teléfono real, un lector de pantalla, otros navegadores y S3 real.
