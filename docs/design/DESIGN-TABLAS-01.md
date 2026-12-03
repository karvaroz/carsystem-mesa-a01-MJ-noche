# DESIGN-TABLAS-01 · Pantallas para las tablas sin interfaz

**Estado:** aprobado por la dueña el 2026-12-03; registro APR-TABLAS-01 (sección 14) · **Fecha:** 2026-12-03 · **Playbook:** K083 (diseño, modo brownfield-feature)
**Código:** este repositorio, sobre `main` en el commit `eb7ec82` (migración v8). Este documento no contiene código.
**Origen:** conversación con la dueña del 2026-12-03.

## 1. Para qué

De las 41 tablas de la base, 15 no tienen pantalla ni API y otras 2 (`vendedores` y `mensajes_whatsapp`) las usa la API pero no tienen pantalla propia. La dueña quiere que las 17 se puedan usar en el **trabajo diario**.

**Quién las usa:** gerencia. Los asesores usan además PQR.

**Resultado esperado:** gerencia administra vendedores, personal, proceso, proveedores y festivos sin pedir cambios en la base; el equipo registra y cierra PQR; lo histórico se consulta sin riesgo de alterarlo.

### Qué no incluye
- Editar o borrar el histórico de julio a septiembre (`hist_*`) o las entrevistas.
- Editar las instrucciones de la IA: siguen en un archivo versionado (NEG-06).
- Registrar publicaciones nuevas.
- Crear o borrar vendedores. Hoy se cargan de la configuración (`VENDEDOR_n_*`) cuando la API arranca con la tabla vacía, y la API solo los activa o desactiva.
- Escribirle al cliente desde la pantalla de conversación o avisarle por correo el estado de su PQR.
- Unir `empleados`, `vendedores` y `usuarios`. La aplicación las maneja por separado y lo sigue haciendo. `usuarios.empleado_id` existe en la base, pero nada lo usa.
- Usar las 9 vistas que la aplicación no usa. `v_empleados`, por ejemplo, calcula la antigüedad con el año 2026 fijo.

### Qué sería un fracaso aunque funcione
- Que alguien pueda cambiar la línea base con la que se compara el tablero.
- Que un asesor lea las entrevistas o las conversaciones de WhatsApp.
- Que datos personales queden copiados en la auditoría, que no se puede borrar.
- Mostrar códigos como `E04` donde la persona espera un nombre.

## 2. Decisiones

| # | Decisión | De quién |
|---|---|---|
| D1 | Todas las tablas tienen dónde verse, para trabajo diario | Dueña, 2026-12-03 |
| D2 | El histórico no se edita; las PQR nuevas van en una tabla nueva | Dueña, 2026-12-03 |
| D3 | Solo gerencia, excepto PQR, que también usan los asesores | Propuesta, presentada a la dueña |
| D4 | El personal se desactiva, nunca se borra | Propuesta, presentada a la dueña |
| D5 | El horario del agente descuenta los festivos | Propuesta, presentada a la dueña |
| D6 | El indicador de horas hábiles también los descuenta, para que los dos horarios coincidan | Propuesta nueva (ver 6.3) |
| D7 | Una PQR histórica abierta se continúa con una PQR nueva enlazada | Propuesta nueva (ver 5.2) |
| D8 | La conversación solo se ve mientras la solicitud está abierta, igual que el correo del cliente (SR-18) | Propuesta nueva |
| D9 | Se entrega en cuatro partes, cada una útil por sí sola | Propuesta, presentada a la dueña |
| D10 | El vendedor se cambia desde la bandeja solo después de que el cliente confirma la compra | Propuesta nueva (ver 5.1) |
| D11 | Una PQR puede ser de alguien que no es cliente registrado: se registra ahí mismo, con su autorización de datos | Dueña, 2026-12-03 |
| D12 | Una PQR que continúa una histórica conserva la antigüedad de la original | Propuesta nueva (ver 5.2) |

## 3. Enfoques considerados

| Enfoque | A favor | En contra |
|---|---|---|
| **Cada tabla según su uso: lo vivo se edita, lo histórico se consulta (elegido)** | Protege la línea base; formularios con nombres y validaciones propias | Más pantallas y tres migraciones |
| Editar todas las tablas | Una sola regla, fácil de explicar | Permite reescribir el histórico, y una PQR nueva no podría enlazar una venta de la aplicación: `hist_pqr` solo enlaza ventas históricas y sus códigos llegan a PQR-99 |
| Un editor genérico para cualquier tabla | Lo más rápido de construir | La gente trabajaría con códigos, con validaciones débiles |

## 4. Pantallas

| Pantalla | Ruta | Rol | Tablas | Parte |
|---|---|---|---|---|
| Vendedores | `/gerencia/vendedores/` | gerencia | `vendedores` | 1 |
| Conversación y cambio de vendedor | diálogos en `/bandeja/` | gerencia | `mensajes_whatsapp`, `conversaciones_whatsapp` | 1 |
| PQR | `/pqr/` | asesor, gerencia | `pqr` (nueva), `hist_pqr` | 2 |
| Equipo | `/gerencia/equipo/`, pestañas Personas, Áreas y Herramientas | gerencia | `empleados`, `areas`, `responsabilidades`, `herramientas`, `empleado_herramientas`, `accesos` | 3 |
| Proceso | `/gerencia/proceso/` | gerencia | `etapas_proceso`, `etapa_responsables` | 3 |
| Proveedores y festivos | `/gerencia/listas/`, dos pestañas | gerencia | `proveedores`, `festivos` | 3 |
| Diagnóstico | `/gerencia/diagnostico/`, pestañas Problemas de datos y Entrevistas | gerencia | `calidad_datos`, `testimonios` | 4 |
| Publicaciones | sección nueva en `/marketing/` | gerencia | `hist_publicaciones` | 4 |
| Instrucciones de la IA | sección nueva en `/gerencia/conocimiento/` | gerencia | ninguna: muestra el archivo en uso | 4 |

La tabla `prompts` está vacía y nada la lee. Se queda así: su pantalla muestra `app/ia/prompts/borrador_v1.md`, las instrucciones con las que la IA sugiere respuestas en la bandeja. Las del agente de WhatsApp no se muestran: se pegan a mano en Make, y la aplicación no puede saber cuál versión está puesta.

**Navegación**
- El menú *Gerencia* pasaría de 10 a 15 enlaces. Se agrupa con títulos: **Resultados** (Resultados, Indicadores, Marketing), **Ventas** (Precios y reglas, Clientes, Cartera RFM, Campañas, Vendedores), **Empresa** (Equipo, Proceso, Proveedores y festivos) y **Sistema** (Preguntas de la IA, Usuarios, Auditoría, Diagnóstico).
- *PQR* va en la barra del equipo. En el teléfono no cabe un enlace más: se abre desde la bandeja, como *Registrar pedido*.

**Estados comunes.** Las pantallas reutilizan `Pagina`, `TablaDatos`, `BarraHerramientas`, `Insignia`, `Dialog` y `useRecurso`, sin bibliotecas nuevas. Todas tienen: carga (`CargandoTabla`), error con «Reintentar», vacío con texto propio, «sin permiso» y aviso de éxito. Un error de la API se muestra dentro del formulario sin perder lo escrito.

**Accesibilidad.** Etiqueta en cada campo, manejo con teclado, foco visible, estados con texto además de color, y tarjetas en el teléfono sin desplazamiento horizontal (UX-A11Y-001).

## 5. Comportamiento

### 5.1 Parte 1: vendedores y conversaciones

```text
Gerencia › Vendedores
Vendedor            Correo              Última asignación     Estado
Nombre Apellido     correo@ejemplo      hoy 10:14             Activo    [Desactivar]
Nombre Apellido     correo@ejemplo      Sin asignaciones      Inactivo  [Activar]
```

- **Desactivar** pide confirmación y dice que las compras nuevas irán a los demás. Si es el último activo, avisa: «El agente no podrá confirmar compras». Se permite: puede ser intencional.
- **Vacío:** «No hay vendedores cargados. Se toman de la configuración al arrancar la aplicación».
- **Cambiar vendedor** aparece en la bandeja, para gerencia, solo en las solicitudes con compra confirmada por WhatsApp. Antes de eso el cambio se perdería: al confirmar, el agente asigna al siguiente en turno y reemplaza al anterior. Ofrece solo los activos. El diálogo aclara que la aplicación no le avisa al nuevo vendedor.
- **Ver conversación** aparece en la bandeja, para gerencia, si la solicitud tiene mensajes y está abierta. Muestra los mensajes en orden (cliente y agente, con hora), el resumen y las objeciones que guardó la IA. Un mensaje del agente con `requiere_revision` lleva la marca «Corregido por el sistema». No muestra el número de WhatsApp.

### 5.2 Parte 2: PQR

```text
PQR                                                        [Registrar PQR]
Buscar…   [Abiertas v]  [Todos los tipos v]
PQR-1001  Garantía   Cliente · FR-101   Responsable: nombre    Abierta, 3 días  [Ver]
PQR-07    Garantía   Cliente · EL-401   Responsable: nombre    Histórica, abierta  [Continuar]
```

- **Lista:** primero las abiertas, de la más antigua a la más reciente; luego las cerradas, de la más reciente a la más antigua. Las 10 históricas salen en la misma lista con la marca «Histórica».
- **Registrar:** cliente (búsqueda que ya existe, o uno nuevo con nombre, tipo, correo opcional y autorización de datos obligatoria, como en *Registrar pedido*), tipo, canal, descripción y, opcionales, venta, referencia y responsable. La venta se elige entre las ventas ganadas de ese cliente en la aplicación. Una compra de julio a septiembre se menciona en la descripción.
- **Actualizar** (abierta): tipo, referencia, descripción y responsable. El cliente, el canal y la venta no cambian.
- **Cerrar:** exige escribir la respuesta que se le dio al cliente.
- **Reabrir:** solo gerencia. Conserva la respuesta anterior como texto editable.
- **Continuar** (D7): las históricas PQR-07 y PQR-08 siguen abiertas y no se editan. Este botón abre el formulario con sus datos y crea una PQR enlazada. La histórica pasa a mostrar «Continúa en PQR-1001» y deja de contarse como abierta. La nueva cuenta los días y se ordena desde la fecha de la histórica: continuarla no la hace parecer reciente. Solo se continúa una vez, y solo si está abierta.
- **Sin plazo límite:** la lista muestra los días calendario que lleva abierta, sin alerta de vencimiento. El plazo lo define la dueña ([TD-02]).

| Estado | Pasa a | Quién | Condición |
|---|---|---|---|
| (nueva) | Abierta | asesor, gerencia | Cliente, tipo, canal y descripción |
| Abierta | Cerrada | asesor, gerencia | Respuesta escrita |
| Cerrada | Abierta | gerencia | Ninguna |

### 5.3 Parte 3: equipo, proceso, proveedores y festivos

**Equipo › Personas**
- Lista con nombre, cargo, área, jefe, años en la empresa y estado. Muestra los activos por defecto.
- Al abrir una persona se ven y editan sus datos, responsabilidades (lista ordenada), herramientas (con detalle) y accesos (con nivel). Todo se guarda junto: o queda completo o no cambia nada.
- Una persona nueva recibe el siguiente código libre, de `E10` a `E99`.
- Nadie puede reportarse a sí mismo ni formar un círculo de jefes.
- No se desactiva a quien tenga personas activas a cargo: primero se les asigna otro jefe.
- Al desactivar se aclara que su cuenta de acceso se desactiva aparte, en *Usuarios*.
- Un inactivo no se ofrece como jefe ni como responsable, pero sigue apareciendo donde ya estaba, con la marca «Inactivo».

**Equipo › Áreas.** Se edita la responsabilidad de cada una. Las cinco áreas son fijas: la base no admite otras.

**Equipo › Herramientas.** Se agregan, y se editan tipo, si es personal y riesgo. El nombre no cambia después de creada: la vista `v_matriz_accesos` las busca por nombre. Muestra quién tiene cada una.

**Proceso.** Las 9 etapas en orden, con sus responsables. Se edita el nombre de la etapa, si participa el cliente y sus responsables, con la marca «Por grupo» (`via_grupo`). No se agregan, quitan ni reordenan etapas.

**Proveedores.** Se agregan y se corrige el nombre, que no se repite. Muestra qué referencias surte cada uno. No se borran.

**Festivos.** Se agregan, corrigen y borran **solo fechas futuras**. Los pasados y el de hoy quedan fijos, porque ya afectaron plazos e indicadores. Si el año siguiente no tiene festivos, la pestaña lo avisa: hoy solo están cargados hasta el 25 de diciembre de 2026.

### 5.4 Parte 4: consulta y diagnóstico

- **Problemas de datos:** los 46 registros de `calidad_datos`, agrupados por regla, con filtro de pendientes. Gerencia marca uno como resuelto con una nota obligatoria y puede deshacerlo. Marcarlo no cambia el dato original.
- **Entrevistas:** las 9 de `testimonios`, con persona, fecha, tema y evidencias. Solo lectura.
- **Publicaciones:** las 22 de `hist_publicaciones`, con red, formato, tema, campaña, alcance, interacciones, clics y mensajes; se ordenan por fecha y se filtran por campaña. Título: «Publicaciones de julio a septiembre». Solo lectura.
- **Instrucciones de la IA:** el texto del archivo en uso y su nombre, con la nota «Son las de las respuestas sugeridas en la bandeja. Se cambian en el código, con revisión. Las del agente de WhatsApp están en Make».

## 6. Datos

Ninguna migración renombra ni borra columnas o filas. Todas son idempotentes y la versión anterior de la aplicación sigue funcionando con ellas.

### 6.1 Numeración

La rama `feat/pedido-web` ya usa la **v9** y no está en `main`. Este diseño toma v10, v11 y v12, y las partes 2 a 4 **esperan a que v9 esté en `main`**: si una base queda en 10 sin haber pasado por la 9, `preparar_base` ya no aplicaría la 9. La parte 1 no necesita migración y puede empezar antes.

### 6.2 v10 (parte 2): tabla `pqr`

| Columna | Tipo y restricción |
|---|---|
| `pqr_id` | bigint, identidad, PK |
| `cliente_id` | text, obligatorio, FK a `clientes` |
| `solicitud_id` | bigint nulo, FK a `solicitudes` |
| `hist_pqr_id` | text nulo, **único**, FK a `hist_pqr`: la histórica que continúa |
| `sku` | text nulo, FK a `productos` |
| `tipo` | text: `Petición`, `Queja`, `Reclamo` o `Garantía` |
| `canal` | text: los 7 canales que admite `solicitudes` |
| `descripcion` | text obligatorio, de 5 a 1000 caracteres |
| `responsable` | text nulo, FK a `empleados` |
| `estado` | text, `Abierta` (por defecto) o `Cerrada` |
| `respuesta` | text nulo, máximo 1000 |
| `creado_en`, `creado_por` | `now()`; FK a `usuarios`, obligatorio |
| `cerrada_en`, `cerrada_por` | nulos si está abierta, con valor si está cerrada; FK a `usuarios` |
| `actualizado_en`, `actualizado_por` | `now()`; FK a `usuarios` nulo |

- **CHECK:** `Cerrada` exige `respuesta`, `cerrada_en` y `cerrada_por`; `Abierta` exige que los dos últimos sean nulos.
- **Código visible:** `PQR-` más `1000 + pqr_id`. Así nunca coincide con las históricas, PQR-01 a PQR-99. No se guarda: lo calcula la API.
- **Índices:** PK y el único de `hist_pqr_id`. Con el volumen actual no se justifica otro.
- **Permisos de la API:** `SELECT`, `INSERT` y `UPDATE`, sin `DELETE`. RLS con la política `api`.

### 6.3 v11 (parte 3): edición de las tablas de la empresa

| Tabla | Cambio de estructura | Permisos nuevos para la API |
|---|---|---|
| `empleados` | Columna `activo boolean NOT NULL DEFAULT true` | `INSERT`, `UPDATE` |
| `responsabilidades`, `empleado_herramientas`, `accesos`, `etapa_responsables` | — | `INSERT`, `UPDATE`, `DELETE` |
| `areas` | — | `UPDATE (responsabilidad)` |
| `herramientas` | — | `INSERT`, `UPDATE (tipo, es_personal, riesgo)` |
| `etapas_proceso` | — | `UPDATE (nombre, participa_cliente)` |
| `proveedores` | — | `INSERT`, `UPDATE (nombre)` |
| `festivos` | — | `INSERT`, `UPDATE`, `DELETE` |

El `DELETE` sirve para quitar una responsabilidad, una herramienta o un acceso de una persona, un responsable de una etapa o un festivo futuro. No se puede borrar una persona, una herramienta, un proveedor ni una etapa.

**Festivos en los horarios (D5 y D6).** `app/agente/horario.py` y `horas_habiles` en `app/api/kpi.py` reciben el conjunto de festivos, que se lee de la base una vez por petición; siguen siendo funciones puras.
- Un festivo cuenta como domingo: cerrado todo el día.
- Afecta el plazo que el agente promete al cliente y el correo al vendedor. También debe afectar `cierre_siguiente_dia`, que agrega `feat/pedido-web` para reservar unidades.
- La búsqueda de la siguiente apertura hoy se rinde a los 8 días. Con festivos se amplía a 30.
- **Efecto visible:** las horas hábiles de KPI-01 bajan en solicitudes que cruzan un festivo. La mediana en horas corridas, que es la que se compara con la línea base, no cambia.

### 6.4 v12 (parte 4): problemas resueltos

`calidad_datos` recibe `resuelto_en` (timestamptz nulo), `resuelto_por` (FK a `usuarios`, nulo) y `nota_resolucion` (text nulo, máximo 300), con un CHECK: los tres nulos o los tres con valor. La API recibe `UPDATE` solo de esas tres columnas.

`testimonios`, `hist_publicaciones`, `hist_pqr` y `prompts` conservan solo `SELECT`: la base misma impide editarlos desde la API.

### 6.5 Auditoría

Cada acción deja **un evento** con `registrar_evento`, dentro de la misma transacción. Las acciones nuevas se agregan a los textos de la pantalla de Auditoría.

| Datos | Trigger `fn_auditar` | Evento |
|---|---|---|
| `pqr` | **No:** copiaría textos con datos personales a una tabla que no se puede borrar | Sin descripción ni respuesta: solo tipo, estado, responsable y qué cambió |
| `empleados`, `responsabilidades`, `empleado_herramientas`, `accesos`, `etapa_responsables` | **No**, por lo mismo | Código, área, estado y secciones cambiadas; del nombre solo «corregido», como en `clientes` |
| `calidad_datos` | **No:** algunos detalles describen lo que hace una persona con nombre | Código de la regla y si quedó resuelto, sin detalle ni nota |
| `areas`, `herramientas`, `etapas_proceso`, `proveedores`, `festivos` | **Sí**, para registrar también cambios hechos por fuera | Valor anterior y nuevo |
| `vendedores` (parte 1) | Ya lo tiene desde v4 y no cambia | El actual, `cambiar_vendedor` |

**Excepción conocida:** el trigger de `vendedores` ya copia su nombre y correo a la auditoría en cada cambio, también cuando el agente asigna una compra. Este diseño no lo agrega ni lo corrige; corregirlo exige otra migración y otra aprobación.

### 6.6 Datos personales (Ley 1581, PRIV-DATA-002)

| Dato | Para qué | Quién lo ve | Terceros | Conservación |
|---|---|---|---|---|
| Mensajes de WhatsApp | Atender la compra | Gerencia, con la solicitud abierta | Los que ya intervienen en el canal; esta pantalla no agrega ninguno | [TD-01] |
| Descripción y respuesta de una PQR | Resolver el caso | Asesor y gerencia | Ninguno: no van a Make ni a Gemini | [TD-01] |
| Personal: nombre, cargo, jefe, accesos | Organizar el trabajo | Gerencia. El asesor solo ve nombres, para elegir responsable | Ninguno | Mientras exista el registro |
| Entrevistas | Diagnóstico del caso | Gerencia | Ninguno | [TD-01] |

## 7. API

Se mantienen las reglas comunes de [api-contract.md](api-contract.md): sesión, CSRF en las escrituras, errores y modelos Pydantic estrictos como fuente del contrato. Sin sesión, 401; con un rol no permitido, 403.

| Ruta | Rol | Parte | Notas |
|---|---|---|---|
| `GET /api/vendedores`, `PATCH /api/vendedores/{id}`, `PATCH /api/solicitudes/{id}/vendedor` | gerencia | 1 | Ya existen. La última pasa a responder 409 si el vendedor está inactivo, la solicitud está cerrada o la compra no está confirmada |
| `GET /api/solicitudes/{id}/conversacion` | gerencia | 1 | `{resumen, objeciones, mensajes:[{id, rol, texto, corregido, creado_en}]}`. Los 200 más recientes, en orden. 409 si está cerrada |
| `GET /api/bandeja` | asesor, gerencia | 1 | Agrega `vendedor_id` y `tiene_conversacion` |
| `GET /api/pqr?estado=&tipo=&q=` | asesor, gerencia | 2 | Nuevas e históricas, hasta 100, con `historica`, `codigo`, `dias_abierta` y `continua_en` |
| `POST /api/pqr` | asesor, gerencia | 2 | Cliente conocido (`cliente_id`) o nuevo, con las mismas reglas de `POST /api/solicitudes/equipo`. 422 si el cliente, la referencia o el responsable no existen, o la venta no es de ese cliente; 409 si la histórica ya se continuó o está cerrada |
| `PATCH /api/pqr/{id}` | asesor, gerencia | 2 | Editar una abierta; 409 si está cerrada |
| `POST /api/pqr/{id}/cerrar`, `POST /api/pqr/{id}/reabrir` | asesor y gerencia; **reabrir solo gerencia** | 2 | 409 si ya está en ese estado |
| `GET /api/pqr/opciones?cliente_id=` | asesor, gerencia | 2 | Responsables (código y nombre) y, con cliente, sus ventas ganadas |
| `GET, POST /api/empleados`, `GET, PUT /api/empleados/{id}` | gerencia | 3 | El `PUT` reemplaza datos, responsabilidades, herramientas y accesos en una transacción |
| `GET /api/areas`, `PUT /api/areas/{area}` | gerencia | 3 | |
| `GET, POST /api/herramientas`, `PUT /api/herramientas/{id}` | gerencia | 3 | |
| `GET /api/proceso`, `PUT /api/proceso/{etapa}` | gerencia | 3 | El `PUT` reemplaza los responsables de la etapa |
| `GET, POST /api/proveedores`, `PUT /api/proveedores/{id}` | gerencia | 3 | 409 si el nombre ya existe |
| `GET, POST /api/festivos`, `PUT, DELETE /api/festivos/{fecha}` | gerencia | 3 | 409 si la fecha ya existe, o si es hoy o pasada |
| `GET /api/calidad-datos`, `PATCH /api/calidad-datos/{id}` | gerencia | 4 | `{resuelto, nota}` |
| `GET /api/testimonios`, `GET /api/publicaciones`, `GET /api/instrucciones-ia` | gerencia | 4 | Solo lectura |

**Dos personas a la vez.** `PUT /api/empleados/{id}` y `PUT /api/proceso/{etapa}` reemplazan listas completas, así que quien guarda de último podría borrar lo del otro sin verlo. El `GET` entrega una `version` (huella del contenido) y el `PUT` la devuelve: si cambió, responde 409 y pide recargar. En los demás formularios gana el último, como hoy en clientes y campañas.

## 8. Seguridad

No cambia la autenticación, no hay entradas públicas nuevas ni servicios externos. Sí se exponen a la interfaz categorías de datos que antes no salían por ella, así que el modelo de amenazas se actualiza en cada parte. Los números definitivos se asignan entonces, porque `feat/pedido-web` también agrega.

| Requisito | Amenaza | Elemento del diseño | Prueba |
|---|---|---|---|
| SR-TAB-01: solo gerencia lee entrevistas, conversaciones y la ficha del personal | Un asesor lee comentarios de sus compañeros o chats de clientes | Rol verificado en la API en cada ruta | Por cada ruta: sin sesión 401, asesor 403 |
| SR-TAB-02: la API no puede modificar el histórico ni las entrevistas | Alterar la línea base | Sin permisos de escritura en la base | Como `carsystem_api`, `UPDATE`, `INSERT` y `DELETE` fallan |
| SR-TAB-03: lo que agrega este diseño no lleva a la auditoría textos de PQR, mensajes, detalles de `calidad_datos` ni nombres de `empleados` | Datos personales imborrables | Sección 6.5 | Se guarda un texto único y se comprueba que no está en `auditoria` |
| SR-TAB-04: todo texto libre se muestra escapado | Un mensaje de WhatsApp o una PQR con código | React lo escapa; sin HTML directo | `<script>` se ve como texto |
| SR-TAB-05: la conversación no se entrega si la solicitud está cerrada, ni incluye el número | Exposición mayor a la necesaria | Regla en la API, no solo en la interfaz | 409 en una cerrada; la respuesta no contiene `wa_id` |

## 9. Criterios de aceptación

Cada uno se comprueba con una prueba automática de la API o, si dice «pantalla», con una revisión en el navegador a 375 y 1366 px.

| ID | Criterio | Parte |
|---|---|---|
| CA-01 | Un vendedor desactivado no recibe la siguiente compra; si no queda ninguno, la pantalla lo advierte antes de confirmar (pantalla) | 1 |
| CA-02 | Gerencia reasigna una compra confirmada a un vendedor activo y la bandeja muestra el nuevo; sin compra confirmada, la API responde 409 | 1 |
| CA-03 | Gerencia lee una conversación completa y en orden; un asesor no ve el botón (pantalla) y recibe 403 | 1 |
| CA-04 | Un asesor registra, actualiza y cierra una PQR; sin respuesta no se cierra | 2 |
| CA-05 | Un asesor no puede reabrir; gerencia sí | 2 |
| CA-06 | PQR-07 se continúa una sola vez, también con dos envíos a la vez, y `hist_pqr` no cambia. La nueva conserva los días de la original | 2 |
| CA-15 | Un asesor registra una PQR de una persona nueva; sin autorización de datos se rechaza y no se crea el cliente | 2 |
| CA-07 | Si falla una parte al guardar una persona, no cambia nada | 3 |
| CA-08 | Se rechazan un círculo de jefes y desactivar a quien tiene personas activas a cargo | 3 |
| CA-09 | Con dos ediciones a la vez de la misma persona, la segunda recibe 409 | 3 |
| CA-10 | El 8 de diciembre de 2026 a las 10:00, el agente promete llamar el 9 desde las 7:30 | 3 |
| CA-11 | Un festivo de hoy o pasado no se edita ni se borra | 3 |
| CA-12 | Un problema se marca resuelto con nota y se puede deshacer | 4 |
| CA-13 | Las 17 tablas tienen su lugar en la interfaz según la sección 4 (pantalla) | 4 |
| CA-14 | La suite existente sigue en verde; solo cambian las de horario (D5 y D6) y las que fijan el número de versión del esquema (`test_guardia_v3.py` y `test_postgres.py`) | todas |

## 10. Partes y orden

| Tarea | Contenido | Depende de |
|---|---|---|
| TASK-TAB-01 | Vendedores, cambio de vendedor y conversación | Nada |
| TASK-TAB-02 | v10 y PQR | v9 en `main` |
| TASK-TAB-03 | v11, Equipo, Proceso, Proveedores y Festivos, y festivos en los horarios | TASK-TAB-02 |
| TASK-TAB-04 | v12, Diagnóstico, Publicaciones e Instrucciones de la IA | TASK-TAB-03 |

Cada parte lleva su propia PR con revisión independiente, pruebas, documentos actualizados (contrato, datos, interfaz, amenazas) y `frontend/out` recompilado. La parte 3 es la más grande y puede dividirse en dos PR: personal y proceso, y proveedores y festivos.

## 11. Despliegue y regreso

Por cada parte, y solo con autorización de la dueña:
1. Respaldo y migración, que ejecuta el dueño de las tablas.
2. Aplicación con la `VERSION` nueva.
3. `terraform apply` con las rutas nuevas en `rutas.js`, **antes** de publicar la interfaz.
4. Interfaz.

Para regresar se publica la versión anterior. Las tablas y columnas nuevas quedan sin uso y no se borran. Las PQR registradas no se verían hasta volver a la versión nueva.

## 12. Riesgos

| Riesgo | Mitigación |
|---|---|
| Choque con `feat/pedido-web` en la bandeja, el horario y la numeración | Parte 1 pequeña; partes 2 a 4 después de esa rama |
| Gerencia desactiva a todos los vendedores | Advertencia antes de confirmar |
| Nadie carga los festivos de 2027 | Aviso en la pestaña; sin festivos, el horario funciona como hoy |
| Las entrevistas incomodan a quien las dio | Solo gerencia ([TD-03]) |

## 13. Comprobación cruzada y decisiones abiertas

**Comprobación cruzada (ARC-DES-011):**

| Comprobación | Resultado |
|---|---|
| Cada requisito está cubierto | Cumple: las 17 tablas están en la sección 4, y CA-13 lo prueba |
| Cada tabla tiene regla de acceso | Cumple: secciones 4 y 6 |
| Cada endpoint usa tablas del modelo y dice quién lo llama | Cumple: sección 7 |
| Cada pantalla usa solo operaciones del contrato | Cumple: secciones 5 y 7 |
| Cada mitigación corresponde a un elemento del diseño | Cumple: sección 8 |

**Decisiones que solo puede tomar la dueña.** Ninguna impide empezar:

| ID | Decisión | Si no llega a tiempo |
|---|---|---|
| TD-01 | Cuánto se conservan mensajes, PQR y entrevistas (amplía DD-08) | No se borra nada automáticamente, como hoy; los datos actuales son ficticios |
| TD-02 | Plazo para responder una PQR | Se muestran los días, sin alerta |
| TD-03 | Si gerencia debe ver las entrevistas con nombre | Se muestran con nombre, solo a gerencia |

**Limitaciones.** El diseño se hizo leyendo el código y los archivos SQL, no la base desplegada. Los conteos son los de `db/v3/datos.sql`.

## 14. Solicitud de aprobación (GOV-AUTH-012, K088)

Aprobar autoriza a escribir y probar el código de las tareas listadas, incluidos:
- **Esquema:** la tabla `pqr` (v10), `empleados.activo` (v11) y las tres columnas de `calidad_datos` (v12).
- **Permisos de la base:** los de las secciones 6.2, 6.3 y 6.4, con el `DELETE` de filas en `responsabilidades`, `empleado_herramientas`, `accesos`, `etapa_responsables` y `festivos`.
- **Contrato:** las rutas de la sección 7.
- **Reglas de negocio:** D3 a D8 y D10 a D12.

**No** autoriza a fusionar, migrar producción, aplicar Terraform ni desplegar.

La dueña aprobó el diseño en la conversación («Approve the design») y autorizó al agente a llenar este registro en su nombre, con esta fecha de vencimiento («Yes, sign and start»):

```json
{
  "id": "APR-TABLAS-01",
  "approver": "Karina Vargas Rios",
  "scope": ["DESIGN-TABLAS-01", "TASK-TAB-01", "TASK-TAB-02", "TASK-TAB-03", "TASK-TAB-04"],
  "granted_at": "2026-12-03T01:25:52-05:00",
  "expires_at": "2026-12-12T23:59:00-05:00",
  "conditions": ""
}
```

## 15. Cambios durante la construcción

Las secciones 1 a 14 son las aprobadas. En las diferencias de esta tabla vale el código; cualquier otra diferencia es un error por corregir.

| Parte | Diseño | Código |
|---|---|---|
| 1 | Columna «Última asignación» y «Sin asignaciones» en Vendedores (5.1) | «Último turno» y «Sin turnos aún»: la fecha solo cambia con el turno automático del agente, no cuando gerencia cambia el vendedor a mano |
| 1 | La conversación muestra los mensajes en orden (5.1) | Igual, y se abre en el mensaje más reciente |
| 2 | La parte 2 espera a que la v9 de `feat/pedido-web` esté en `main` (6.1 y 10) | La tabla `pqr` sigue siendo la **v10**, pero la v9 es la de Productos, y `feat/pedido-web` toma la v12, porque la v11 es la de Proveedores y festivos. PQR se construyó antes de que se fusionara ninguna de las dos (con el número provisional v11) y se fusiona antes que el pedido web. Decidido por la dueña el 2026-12-03 |
| 3 | `GET /api/proveedores` devuelve los proveedores con sus referencias (7) | Esa ruta sigue devolviendo solo nombres, porque la usa el formulario de Productos. La pantalla nueva usa `GET /api/proveedores/referencias` |
| 3 | Una sola migración para toda la parte 3 (6.3) | Dos, una por mitad: primero Proveedores y Festivos (**v11**, antes que el pedido web), después Equipo y Proceso. Esa segunda migración y la de la parte 4 toman el siguiente número libre al fusionarse. Aceptado por la dueña el 2026-12-03 |
| 3 | `UPDATE` en `responsabilidades`, `empleado_herramientas`, `accesos` y `etapa_responsables`; `INSERT` y `UPDATE` completos en `empleados` y `herramientas` (6.3) | Menos permisos: en esas cuatro solo `INSERT` y `DELETE`, porque las listas se reemplazan completas; el código de una persona no se puede cambiar ni se elige el id de una herramienta. Aceptado por la dueña el 2026-12-03 |
| 3 | Un inactivo no se ofrece como jefe ni como responsable (5.3) | Se aplica también a PQR, que se construyó antes: la API rechaza asignarle una y la lista lo marca «Inactivo». Además, una persona activa no puede tener un jefe inactivo: al reactivarla se pide otro. Aceptado por la dueña el 2026-12-03 |
| 4 | Problemas de datos agrupados por regla (5.4) | Cada regla lleva un título legible, escrito al construir: la base solo tiene códigos, de D-1 a D-16. En lugar del código del registro se muestra el nombre de la persona, el cliente, el producto o la campaña. Aceptado por la dueña el 2026-12-03 |
| 4 | En los demás formularios gana el último (7) | Resolver un problema ya resuelto, o deshacer uno pendiente, responde 409: así no se reemplaza la nota de otra persona. Aceptado por la dueña el 2026-12-03. Tras la revisión, deshacer envía la nota que se ve, y responde 409 si ya es otra: una nota borrada no se recupera |
| 4 | La migración de la parte 4 es la v12 (6.4, 10 y 14) | La v12 es la de Equipo y Proceso (PR 49). Esta es la **v13** en su rama y toma el siguiente número libre al fusionarse, porque `feat/pedido-web` también usa la v13 |
