# Especificación de interfaz — DESIGN-MVP-01

**Estado:** PROPUESTO · Páginas HTML servidas por la API, sin framework de frontend ([ADR-001](adr/ADR-001-stack-fastapi-sqlite.md)). El estilo visual y las plantillas los entrega Contenidos (B-02, NEG-08).

## Recorridos

1. **Cliente:** catálogo → filtra por marca, línea y año → ve disponibilidad → "Solicitar precio" → formulario → confirmación con precio y vigencia (rama con existencias) o "un asesor te responde" (rama sin existencias) → correo.
2. **Asesor:** login → bandeja ordenada por urgencia y antigüedad → abre la solicitud → edita el borrador → confirma (sale el precio) → más tarde cierra con resultado y motivo.
   Con un pedido web: abre «Requieren acción», habla con el cliente y confirma el pedido → al entregarlo, lo cierra como venta en «Por cerrar».
3. **Gerencia:** login → lo mismo que el asesor, más precios y reglas, RFM, usuarios y auditoría.

## Pantallas

| Pantalla | Ruta | Rol | Operaciones | Estados (carga · vacío · error · éxito) | Validación y mensajes |
|---|---|---|---|---|---|
| Catálogo | `/?marca=&linea=&anio=&c=` | público | `GET /api/catalogo`, `GET /api/catalogo/vehiculos` | "Buscando…" · "No encontramos esa combinación; pide ayuda a un asesor" · "No pudimos cargar el catálogo" · lista | Año numérico de 4 dígitos. La búsqueda por vehículo queda en la dirección (sin entradas nuevas en el historial) y se restaura al volver de la ficha o recargar; lo que no coincida con la lista de vehículos se ignora |
| Ficha de repuesto | `/repuesto/?sku=&marca=&linea=&anio=&c=` | público | `GET /api/catalogo/{sku}` | Tarjetas de carga · «Referencia no encontrada» (SKU ausente o 404) · mensaje y «Reintentar» · «Agregado a su cotización» con enlace «Ver cotización» | Cantidad de 1 a 50 con botones de 44 px; avisa que 50 es el máximo si se tecleó más; «Su cotización ya tiene 5 referencias»; «Un asesor lo confirma» en compatibilidades por confirmar; bajo pedido avisa que un asesor responde |
| Solicitud | `/solicitud?sku=&c=` | público | `POST /api/solicitudes` | Botón deshabilitado al enviar · — · mensajes por campo · confirmación | Nombre, correo y casilla Ley 1581 obligatorios; autorización de seguimiento como casilla aparte, sin marcar por defecto; texto de la política de datos visible |
| Confirmación | `/solicitud/{id}/ok` | público | (respuesta de `POST`) | — · — · — · precio, vigencia y «Confirmar pedido» como primer paso (lleva a `/pedido/`; WhatsApp, correo y mostrador quedan como alternativas), o "Un asesor te responde pronto" | Sin datos de otros clientes |
| Pedido del cliente | `/pedido/#<token>` | quien tenga el enlace | `GET /api/pedido`, `POST /api/pedido` (token solo en `X-Cotizacion-Token`), `GET /api/contacto` | Tarjetas de carga · — · enlace no válido, o mensaje y «Reintentar» si falla la conexión · pedido Recibido, Confirmado, Entregado o Cancelado, o por qué no se puede pedir (estados en [pedido-web.md](pedido-web.md) §8) | Teléfono y autorización obligatorios; con domicilio, también municipio y dirección. El botón dice el total y ese es el que se envía. Si la cotización cambió, se muestra el total nuevo, se conserva lo escrito y hace falta otro clic. Sin respuesta en 30 segundos no dice que falló: el pedido puede existir. Si ya existía, valen los datos del primer envío. No se indexa |
| Botón flotante de WhatsApp | en `/`, `/repuesto/` y `/solicitud/`; no sale en `/pedido/` | público (oculto con sesión del equipo) | `GET /api/contacto` | Sin número o si la API falla, no sale · con una cotización con precio en esa pestaña, abre el chat con su código, hasta que se pide en `/pedido/`; si no, «Hola, quiero cotizar un repuesto» | — |
| Baja | `/baja?token=` | público | `POST /api/seguimiento/baja` | — · — · "Enlace inválido o vencido" · "Listo, no te escribiremos más" | — |
| Login | `/login` | público | `POST /api/auth/login` | — · — · "Usuario o contraseña incorrectos" (mismo mensaje para ambos casos) · redirige a bandeja | Bloqueo tras intentos fallidos |
| Bandeja | `/bandeja` | asesor, gerencia | `GET /api/bandeja`, `PATCH …/borrador`, `POST …/confirmar`, `POST …/pedido/confirmar`, `/api/imagenes` (fotos de la solicitud; en *Cerradas*, «Ver fotos» solo para gerencia: ver y eliminar) | "Cargando" · "Sin solicitudes pendientes" · "Gemini no disponible: escribe la respuesta tú" · "Precio enviado" · "Compra confirmada por WhatsApp", con código de cotización y vendedor · con 100 filas: «Se muestran las primeras 100 solicitudes y puede haber más» | El borrador no puede quedar vacío al confirmar. Solo gerencia ve «Ver conversación» (en *Requieren acción* y *Por cerrar*, si hay mensajes) y «Cambiar vendedor» (si la compra está confirmada por WhatsApp y sin cerrar; nunca en un pedido web) |
| Confirmar pedido | diálogo en bandeja | asesor, gerencia | `POST …/pedido/confirmar` | «Confirmando…» · la solicitud ya no aparece (listas completas), o el pedido ya está confirmado: lo dice y no deja seguir. Con una lista cortada en 100, avisa y deja enviar con los últimos datos · el mensaje de la API queda en el diálogo, tal como llega y con el foco · «#{id}: pedido confirmado» y pasa a *Por cerrar* | Con crédito, el recordatorio de SR-34, y pide hablar con un contacto registrado o acordar pago de contado, no «con el cliente». Con la reserva vencida, lo dice. Muestra los datos de la última carga |
| Cambiar vendedor | diálogo en bandeja | gerencia | `GET /api/vendedores`, `PATCH /api/solicitudes/{id}/vendedor` | … · «No hay otro vendedor activo.» con enlace a *Vendedores* · el mensaje de la API queda en el diálogo · «#{id}: ahora la atiende {nombre}.» y se recarga la bandeja | Ofrece los vendedores activos, sin el actual. «Cambiar» se habilita al elegir uno. Avisa que la aplicación no le informa al nuevo vendedor |
| Conversación | diálogo en bandeja | gerencia | `GET /api/solicitudes/{id}/conversacion` | … · «Aún no hay mensajes.» · error con reintento · resumen de la IA y objeciones, si existen, y los mensajes en orden, con «Cliente» o «Agente» y la hora | Solo lectura, sin el número de WhatsApp. «Corregido por el sistema» marca los mensajes del agente que la API reemplazó. Con 200 mensajes: «Se muestran los 200 mensajes más recientes.» La lista se recorre con teclado |
| Cierre | modal en bandeja | asesor, gerencia | `POST …/cierre` | — · la solicitud ya no aparece (listas completas): lo dice y no deja seguir. Con una lista cortada en 100, avisa y deja enviar con los últimos datos · el mensaje de la API queda en el diálogo, tal como llega y con el foco (existencias, total cambiado) · "Cerrada" | Motivo obligatorio si es perdida (lista cerrada). Si la venta usaría unidades apartadas por pedidos sin confirmar, muestra el aviso de la API y la casilla «Acepto usar esas unidades», sin marcar; hasta marcarla no se puede registrar. La casilla acepta las unidades de ese aviso. Si la venta o los datos cambian, si la API avisa otra vez o si se cierra el diálogo, vuelve a empezar vacía; lo escrito se conserva. Muestra los datos de la última carga. En un pedido web de un cliente con crédito, el recordatorio de SR-34 |
| Registrar pedido | `/cotizar` | asesor, gerencia | `GET /api/clientes`, `POST /api/solicitudes/equipo` | … · «No está registrado» · … · precio en pantalla, o «Quedó en la bandeja» | Cliente, repuesto, canal y autorización Ley 1581 obligatorios |
| PQR | `/pqr/` | asesor, gerencia | `GET /api/pqr` | … · «No hay PQR abiertas» o, con un filtro, «Nada coincide con la búsqueda» · error con reintento · lista con código, tipo, cliente, responsable («Sin responsable», o «{nombre} (Inactivo)» si ya no trabaja en la empresa), estado y días abierta («Desde hoy», «Hace 1 día», «Hace 12 días») | Filtros: búsqueda, estado («Abiertas» al entrar) y tipo. Las del expediente llevan la marca «Histórica»; las continuadas dicen «Continúa en PQR-1001». «Ver» en todas; «Continuar» solo en una histórica abierta sin continuar. Con 100 filas: «Las 100 primeras; busque para ver otras». Se abre desde la barra del equipo; en el teléfono, desde la bandeja |
| Registrar o continuar PQR | diálogo en PQR | asesor, gerencia | `GET /api/clientes`, `GET /api/pqr/opciones`, `POST /api/pqr` | … · «Este cliente no tiene ventas registradas en la aplicación.» · el mensaje de la API queda en el formulario y no se pierde lo escrito · «{codigo} registrada.» | Cliente conocido, o nuevo con nombre, tipo y correo opcional. Autorización Ley 1581 obligatoria siempre, también al continuar. Tipo, canal y descripción (5 a 1000, con contador) obligatorios; venta, referencia y responsable opcionales; solo se ofrecen personas activas. «Continuar PQR-07» trae los datos de la histórica, con el cliente fijo (si su responsable está inactivo, el campo empieza en «Sin responsable»), y dice «Se crea una PQR nueva enlazada. La histórica no cambia.» Cerrar el diálogo con cambios pide confirmación |
| Ver PQR | diálogo en PQR | asesor, gerencia | `GET /api/pqr/opciones`, `PATCH /api/pqr/{id}`, `POST …/cerrar`, `POST …/reabrir` | — · — · con un 409 muestra el mensaje y recarga la lista · los cambios se ven en la lista | Abierta: edita tipo, referencia, descripción y responsable («Guardar cambios»; un responsable inactivo se puede conservar, con su marca, pero no elegir de nuevo), o «Cerrar PQR», que exige «Respuesta que se le dio al cliente». Cerrada: muestra la respuesta, quién la cerró y cuándo; «Reabrir», con confirmación, solo para gerencia. Histórica: solo lectura («Es del expediente de julio a septiembre y no se edita.») |
| Existencias | `/existencias` | asesor, gerencia | `GET /api/existencias` | … · — · … · tabla con reorden resaltado; debajo del saldo, «5 reservadas» si hay unidades apartadas por pedidos web | El CSV trae la columna «Reservado» |
| Precios y reglas | `/gerencia/precios` | gerencia | `PUT /api/productos/{sku}/precio`, `/api/reglas-precio`, `GET /api/margen-minimo`, `/api/imagenes` (botón «Fotos» por referencia) | … · … · … · "Guardado"; un tramo repetido muestra en el formulario el mensaje de la API (409) | Precio > 0; porcentaje 0–100; el tipo «Volumen» pide «Pedido desde ($)» (1 a 2.000.000.000) y oculta segmento y SKU. El margen se muestra como «27 % del precio con IVA (36,99 % sobre el costo)», sin editarlo |
| RFM | `/gerencia/rfm` | gerencia | `GET /api/rfm` | … | — |
| Clientes | `/gerencia/clientes` | gerencia | `GET, POST, PUT /api/clientes` | … · «Ningún cliente coincide» · … · «Cliente creado» o «Cliente actualizado» | Al crear, autorización Ley 1581 obligatoria; cambiar el tipo pide confirmación. El correo se cambia o se quita sin mostrar el registrado (SR-18). Si no hubo respuesta al crear, pide buscar al cliente antes de reintentar |
| Productos | `/gerencia/productos` | gerencia | `GET /api/productos`, `GET /api/productos/{sku}`, `POST` y `PUT /api/productos`, `GET /api/proveedores`, `GET /api/margen-minimo`, `GET /api/catalogo/vehiculos`, `/api/imagenes` | Tabla de carga · «Ningún producto coincide» · error con reintento; el asesor ve «sin permiso» · lista y aviso «FR-103 creado. Registre las unidades en Existencias…» | Ver «Página Productos» abajo |
| Campañas | `/gerencia/campanas` | gerencia | `/api/campanas` | … · — · … · código y enlace para copiar | Fecha final ≥ inicial; inversión ≥ 0 |
| Vendedores | `/gerencia/vendedores/` | gerencia | `GET /api/vendedores`, `PATCH /api/vendedores/{id}` | … · «No hay vendedores cargados» · error con reintento; sin permiso para el asesor · «{nombre} ya no recibe compras.» o «{nombre} vuelve a recibir compras.» | Desactivar pide confirmación y dice que las compras nuevas irán a los demás activos; si es el único activo, avisa que el agente no podrá confirmar compras por WhatsApp. Activar no pide confirmación. No se crean ni se borran vendedores |
| Equipo › Personas | `/gerencia/equipo/` | gerencia | `GET, POST /api/empleados`, `GET, PUT /api/empleados/{id}`, `GET /api/herramientas` | … · «Ninguna persona coincide con el filtro» · error con reintento; sin permiso para el asesor · «Persona agregada.» o «Persona actualizada.» | Ver «Páginas Equipo y Proceso» abajo |
| Equipo › Áreas | `/gerencia/equipo/#areas` | gerencia | `GET /api/areas`, `PUT /api/areas/{area}` | … · — · error con reintento; sin permiso para el asesor · «Área actualizada.» | Nombre, responsabilidad y personas activas, con «Editar». «Las cinco áreas son fijas.» El error queda en el formulario y no se pierde lo escrito; cerrar con cambios pide confirmación |
| Equipo › Herramientas | `/gerencia/equipo/#herramientas` | gerencia | `GET, POST /api/herramientas`, `PUT /api/herramientas/{id}` | … · «Aún no hay herramientas» · error con reintento; sin permiso para el asesor · «Herramienta agregada.» o «Herramienta actualizada.» | Nombre, tipo, «Personal» («Sí», «No», «Sin dato»), riesgo («Sin riesgo anotado»), quién la usa y quién tiene acceso, con su nivel; las personas inactivas van marcadas. Al editar, el nombre es de solo lectura: «El nombre no se cambia después de crearla.» No se borran. El error y el cierre con cambios, igual que en Áreas |
| Proceso | `/gerencia/proceso/` | gerencia | `GET /api/proceso`, `PUT /api/proceso/{etapa}`, `GET /api/empleados` | … · «Sin responsables» en una etapa · error con reintento; sin permiso para el asesor · «Etapa actualizada.» | Ver «Páginas Equipo y Proceso» abajo |
| Proveedores y festivos › Festivos | `/gerencia/listas/` | gerencia | `GET, POST /api/festivos`, `PUT, DELETE /api/festivos/{fecha}` | … · «No hay festivos próximos» · error con reintento; sin permiso para el asesor · «Festivo agregado.», «Festivo actualizado.» o «Festivo eliminado.» | Primera pestaña. Próximos, del más cercano al más lejano, con «Editar» y «Eliminar»; los de hoy y los pasados, del más reciente al más antiguo, plegados en «Festivos anteriores ({n})» y sin botones. Si el año siguiente no tiene ninguno: «Faltan los festivos de {año}. Sin ellos, el agente prometerá llamadas en esos días.» Eliminar pide confirmación: «El {día} volverá a ser un día de atención normal.» El error queda en el formulario y no se pierde lo escrito; cerrar con cambios pide confirmación |
| Proveedores y festivos › Proveedores | `/gerencia/listas/#proveedores` | gerencia | `GET /api/proveedores/referencias`, `POST /api/proveedores`, `PUT /api/proveedores/{id}` | … · «Aún no hay proveedores» · error con reintento; sin permiso para el asesor · «Proveedor agregado.» o «Proveedor actualizado.» | Segunda pestaña. Nombre y referencias que surte cada uno («Sin referencias» si no hay), con «Cambiar nombre». No se borran; el de un producto se cambia en *Productos*, con enlace. El error queda en el formulario y no se pierde lo escrito; cerrar con cambios pide confirmación |
| Preguntas de la IA | `/gerencia/conocimiento` | gerencia | `/api/conocimiento`, `GET /api/instrucciones-ia` | … · «Aún no hay preguntas» · … · «Pregunta actualizada» | Sin precios ni descuentos. Debajo, «Instrucciones de la IA», de solo lectura: ver «Página Diagnóstico…» abajo |
| Usuarios | `/gerencia/usuarios` | gerencia | `/api/usuarios` | … | Contraseña con la política de [DD-07] |
| Auditoría | `/gerencia/auditoria` | gerencia | `GET /api/auditoria` | … | Los eventos del pedido web tienen nombre propio. En una venta que usó unidades apartadas dice cuántas, de qué producto y qué solicitudes afecta |
| Diagnóstico › Problemas de datos | `/gerencia/diagnostico/` | gerencia | `GET /api/calidad-datos`, `PATCH /api/calidad-datos/{id}` | … · «No hay problemas pendientes» o «Aún no hay problemas resueltos», según el filtro · error con reintento; sin permiso para el asesor · «Problema resuelto.» o «Problema pendiente otra vez.» | Ver «Página Diagnóstico…» abajo |
| Diagnóstico › Entrevistas | `/gerencia/diagnostico/#entrevistas` | gerencia | `GET /api/testimonios` | … · «No hay entrevistas» · error con reintento; sin permiso para el asesor · tabla | Solo lectura. Persona (con su cargo, y «Inactivo» si ya no trabaja en la empresa), fecha, tema y «Evidencias del expediente», o «Sin evidencias» |
| Resultados | `/gerencia/` | gerencia | `GET /api/resultados` | … | La tabla de campañas colorea el ROAS con `roas_umbral`; si es nulo, va sin color |
| Marketing | `/marketing/` | gerencia | `GET /api/marketing?corte=`, `GET /api/publicaciones` | Tarjetas de carga · «Aún no hay campañas», «Sin clientes hasta esa fecha» y «Sin referencias» por sección · error con reintento; sin permiso para el asesor · tablas y escenario | Solo lectura. Corte «Hoy» o «30 sep 2026». Las publicaciones cargan aparte: si una parte falla, la otra funciona |
| Indicadores | `/indicadores/` | gerencia (menú de Gerencia) | `GET /api/kpi/publico` | Tarjetas de carga · «Sin datos» por indicador · mensaje y reintento · tarjetas y tablas | Sin datos personales. Sin sesión lleva al ingreso; el asesor ve «no disponible para su rol». El ROAS va sin color. Una gráfica por indicador (KPI-01…09) con Recharts: donas para los porcentajes y barras para el resto; sin valor: «Sin datos» |
| Cambiar mi contraseña | `/cuenta` | asesor, gerencia | `POST /api/auth/contrasena` | … · … · … · "Contraseña actualizada" | Contraseña con la política de [DD-07] |

Un asesor que abre una ruta de `/gerencia/*` recibe 403 de la API; la interfaz muestra "No tienes permiso".

## Pedidos web en la bandeja

La página conserva el orden de la API; no ordena por su cuenta:
- *Requieren acción:* primero los pedidos web por confirmar con la reserva activa. El resto va por urgencia y antigüedad.
- *Por cerrar:* 1) pedidos web confirmados, 2) compras confirmadas por WhatsApp, 3) pedidos web sin confirmar con la reserva activa, 4) el resto, incluidos los pedidos con la reserva vencida.

| Elemento | Qué muestra |
|---|---|
| Insignias | «Pedido web», con «Por confirmar» o «Confirmado» |
| Bloque del pedido | Entrega, dirección y municipio si es a domicilio, teléfono como enlace de llamada con «teléfono sin verificar» y, si el cliente tiene crédito, el recordatorio de SR-34 al lado, y notas. Lo que escribió el cliente sale como texto, nunca como HTML |
| Reserva | «Unidades apartadas hasta …», «Reserva vencida: revise existencias» o, si está confirmado, «… hasta que cierre la solicitud» |
| Pago | «Contado» o «Crédito a 30 días», en todas las solicitudes |
| Nombre del repuesto | El que aceptó el cliente. Si hoy es otro: «Pastillas (hoy se llama «Pastillas cerámicas»)», en la tarjeta, en los diálogos de confirmar y cerrar y en *Cerradas*. Siempre como texto (BR-21) |
| Repuestos | «hay 12 (5 reservadas para otros: 2 confirmadas, que no se pueden usar, y 3 sin confirmar)» |
| Botones | «Confirmar pedido» es el principal mientras esté por confirmar; «Cerrar solicitud» sigue disponible |
| Indicadores | Una solicitud que está en las dos listas cuenta una vez: en *Requieren acción*, no en *Por cerrar*; el detalle cuenta las mismas que el número. Con la lista cortada en 100, el número lleva «+» |

El teléfono, la dirección y las notas solo salen en la bandeja y con la solicitud abierta. No van a la dirección de la página, al almacenamiento del navegador, a la consola, a la búsqueda ni al CSV.

## Menú *Gerencia*

Solo lo ve gerencia. Los enlaces van en grupos con título y un separador entre grupos:

| Grupo | Enlaces, en orden |
|---|---|
| Resultados | Resultados, Indicadores, Marketing |
| Ventas | Productos, Precios y reglas, Clientes, Cartera RFM, Campañas, Vendedores |
| Empresa | Equipo, Proceso, Proveedores y festivos |
| Sistema | Preguntas de la IA, Usuarios, Auditoría, Diagnóstico |

## Página Marketing (`/marketing/`, DESIGN-MKT-01 §5)

Está en el menú *Gerencia* como «Marketing». Usa los componentes de las demás páginas de gerencia. De arriba abajo:

1. **Resumen:** inversión, ventas atribuidas, ROAS de pauta frente al umbral, con el mismo color que la tabla, y margen mínimo (27 % del precio con IVA). Botón *Actualizar*.
2. **Campañas:** tabla con costo por venta y su máximo, y ROAS con color y texto («Sobre 3,70», «Igual a 3,70», «Bajo 3,70», «N/A» sin inversión). Si hay menos de tres campañas con ROAS lo dice («2 de 3 campañas con ROAS»). Enlace a *Administrar campañas*.
3. **¿Y si se invierte menos?:** control de 0 a 50 % en pasos de 5, que empieza en 20 %. Se calcula en el navegador con los datos de la API y no guarda nada. Nota visible: «Simulación proporcional, no un pronóstico».
4. **Segmentos:** corte «Hoy» (inicial) o «30 sep 2026»; tabla por grupo con total y lista de clientes con su grupo. Cambiar el corte conserva los datos visibles y dice de qué fecha son mientras llegan los nuevos; si falla, ofrece «Reintentar» junto al corte.
5. **Margen y descuento máximo** por referencia, y **Punto de reorden** («Propuesta de Marketing, por confirmar con Operaciones»), con su fórmula.
6. **Pendiente de aprobar:** oferta de inauguración (con enlace a *Precios y reglas*), Carsystem Puntos y margen definitivo.
7. **Publicaciones de julio a septiembre** (DESIGN-TABLAS-01 §5.4): «Histórico de redes sociales. No se edita ni se agregan publicaciones.» Filtro por campaña («Todas las campañas» al entrar; solo las que tienen publicaciones) y «{n} publicaciones». Columnas: fecha; publicación (tema y, debajo, el texto); red y formato, con la marca «Pagada»; campaña; alcance; interacciones; clics («Sin dato» si la publicación no lo trae, no 0); y mensajes. Tiene su propia carga y su propio error con reintento.

Estados: cargando, error con reintento y sin permiso (el asesor ve «Esta sección no está disponible para su rol»; la API responde 403). El color siempre va con texto. El control deslizante tiene etiqueta, se maneja con teclado, con foco visible, y anuncia su valor, la inversión nueva y las ventas estimadas. En teléfono las tablas pasan a tarjetas, sin desplazamiento horizontal de la página. Entre 768 y 1023 px la tabla de segmentos usa celdas más angostas para verse completa; la de campañas se desplaza dentro de su recuadro.

## Página Productos (`/gerencia/productos/`, DESIGN-PROD-01 §4)

Está en el menú *Gerencia* como «Productos». Usa los componentes de *Clientes* (`Pagina`, `TablaDatos`, `BarraHerramientas`, `Dialog`) y no agrega bibliotecas.

1. **Lista:** SKU, producto y marca, categoría, precio y fotos («Sin fotos» como insignia para encontrar lo que falta). Búsqueda por SKU, producto o marca, en el navegador. Botón **Nuevo producto** y **Editar** por fila. Estados: cargando, error con reintento, «Ningún producto coincide» y sin permiso.
2. **Formulario** (diálogo), en grupos: *Producto* (SKU `AA-000` con una sugerencia al elegir la categoría, nombre, categoría, marca, referencia del fabricante, especificación, garantía y proveedor, con «Otro proveedor…»), *Precio* (costo y precio de lista, ambos con IVA incluido, con el margen en vivo y el mínimo), *Inventario* (ubicación, stock mínimo, días de reposición), *Vehículos* (filas de marca, línea, años, motor y nota; casilla «Sirve para varios modelos: lo confirma un asesor»; cada fila dice «Precio automático» o «Lo confirma un asesor») y *Fotos* (hasta 5; la primera es la portada).
3. **Crear:** un solo guardado y después las fotos, una por una («Subiendo foto 1 de 3…»). Si el guardado no tiene respuesta, antes de reintentar se consulta si el producto quedó creado. Si una foto falla, el producto queda creado y el formulario pasa a «Editar» con las fotos que faltan y un botón para reintentar. El aviso final enlaza a *Existencias*: el producto nace con 0 unidades y sale «Bajo pedido» hasta registrar la entrada.
4. **Editar:** el SKU y el precio de lista van en solo lectura (el precio se cambia en *Precios y reglas*, con enlace). Las fotos se agregan y eliminan al instante; lo demás se guarda con **Guardar**.
5. **Errores y accesibilidad:** los errores de campo vienen de la API (`campos`) y se anuncian con `role="alert"`, con el lugar («Vehículo 2 (Mazda 3) · Línea»); cerrar con cambios sin guardar pide confirmación; el progreso se anuncia con `aria-live`; cada campo tiene etiqueta. En teléfono el formulario va en una columna. **Sin comprobar** con un lector de pantalla ni en un teléfono real.

**Límites conocidos.**
- No se pueden ocultar ni borrar productos: uno creado por error se corrige con **Editar**, salvo su SKU.
- No se pueden reordenar las fotos: la primera que se sube es la portada; para cambiarla hay que eliminar y volver a subir.
- Si dos personas editan el mismo producto a la vez, queda el último guardado; la pantalla no avisa del choque.
- Un producto con el precio exactamente en el mínimo puede cotizarse hasta 100 pesos por encima de su precio de lista, porque el piso de la cotización se redondea hacia arriba a la centena.
- Los proveedores no se borran desde la aplicación. Su nombre se corrige en *Proveedores y festivos* y cambia en todos los productos que lo usan. Si alguien tenía abierto el formulario de uno de esos productos durante el cambio, al guardarlo vuelve a crear el proveedor con el nombre anterior: se corrige editando el producto, pero el proveedor sobrante queda en la lista.
- Los límites de la búsqueda por vehículo (líneas que empiezan igual, como CX-3 y CX-30, y años del selector), del borrador de la IA, de la nota de polaridad y del punto de reorden están en [DESIGN-PROD-01, sección 14](DESIGN-PROD-01.md#límites-conocidos).

## Páginas Equipo y Proceso (`/gerencia/equipo/` y `/gerencia/proceso/`, DESIGN-TABLAS-01 §5.3)

Están en el menú *Gerencia*, grupo «Empresa». Comparten los diálogos y las pestañas de *Proveedores y festivos*.

1. **Lista de personas:** nombre (con la marca «Externo»), cargo, área, jefe («Sin jefe»), años («{n} años», «Menos de un año», «Sin dato») y estado. Búsqueda por nombre o cargo y filtro «Activos» (al entrar), «Inactivos» o «Todos». Botón **Agregar persona** y **Ver y editar** por fila. El código de la persona no se muestra.
2. **Formulario de una persona** (diálogo ancho; una columna en el teléfono), con cuatro secciones que se guardan juntas: *Datos*, *Responsabilidades* (en orden, con «Subir», «Bajar» y «Quitar»), *Herramientas que usa* (herramienta y detalle) y *Accesos* (herramienta y nivel). Como jefe solo se ofrecen personas activas que no dependan de ella; si el que ya tiene está inactivo, sigue como opción, «{nombre} (Inactivo)».
3. **Desactivar,** solo al editar: casilla «Trabaja actualmente en la empresa». Al quitarla dice «No se ofrecerá como jefe ni como responsable, pero seguirá apareciendo donde ya está. Su cuenta de acceso se desactiva aparte, en Usuarios.», con enlace a *Usuarios*. Si tiene personas activas a cargo, la API no lo permite y el mensaje las nombra.
4. **Proceso:** las 9 etapas en orden, con número, nombre, «Participa el cliente» y sus responsables, cada uno con «Por grupo» e «Inactivo» si corresponde. «Así se atiende a un cliente, de la necesidad al seguimiento. Las etapas no se agregan, quitan ni reordenan.» **Editar** cambia el nombre, la casilla «Participa el cliente» y los responsables; «Agregar responsable» ofrece las personas activas que aún no están.
5. **Errores y accesibilidad:** el error queda en el formulario y no se pierde lo escrito; cerrar con cambios pide confirmación. Si otra persona guardó antes, lo dice y pide cerrar y abrir de nuevo. Cada botón de una fila lleva en su etiqueta el nombre de lo que cambia; después de «Quitar», el foco pasa al botón de agregar de esa sección.

**Límites conocidos.**
- Desactivar a una persona no cierra su cuenta de acceso ni impide que el agente de WhatsApp le asigne compras: son registros separados. La cuenta se desactiva en *Usuarios* y el vendedor, en *Vendedores*.
- Desactivarla tampoco reasigna sus PQR abiertas ni sus etapas: siguen a su nombre, con la marca «Inactivo», hasta que alguien las cambie.
- Una persona, una herramienta, un área o una etapa no se borra. Una persona creada por error se corrige o se desactiva; el nombre de una herramienta no se puede corregir.
- Caben 90 personas nuevas (códigos `E10` a `E99`), porque los códigos no se reutilizan.
- *Auditoría* dice qué sección de una persona cambió, quién y cuándo, pero no los valores anteriores ni los nuevos. Es a propósito: ese registro no se puede borrar. Para volver a un dato anterior hay que conocerlo.
- Si dos personas editan la misma área o la misma herramienta a la vez, queda el último guardado, sin aviso.

## Página Diagnóstico e instrucciones de la IA (`/gerencia/diagnostico/` y `/gerencia/conocimiento/`, DESIGN-TABLAS-01 §5.4)

*Diagnóstico* está en el menú *Gerencia*, al final del grupo «Sistema». Las publicaciones, de la misma parte del diseño, están en «Página Marketing», arriba.

1. **Problemas de datos,** primera pestaña: «Lo que encontró el diagnóstico en los datos de julio a septiembre. Marcar un problema como resuelto no cambia el dato original.» Filtro «Pendientes» (al entrar), «Resueltos» o «Todos», con «{n} pendientes de {total}».
2. **Un grupo por regla,** plegado al entrar, en orden de regla. Muestra un título legible («Contactos sin asesor»), no el código, y «{n} pendientes de {m}», o «Resuelto» si no queda ninguno. Esas cuentas son de toda la regla: no cambian con el filtro. El grupo sigue abierto después de resolver uno de sus problemas. Dentro, una tabla con el registro («General» si el problema es de toda la tabla), el detalle, el estado y la acción.
3. **Marcar resuelto** abre un diálogo con el registro, el detalle y «Qué se hizo» (de 5 a 300 caracteres). Uno resuelto muestra «Resuelto», la nota, quién lo marcó y cuándo.
4. **Deshacer** pide confirmación: «Volverá a quedar pendiente y la nota se borrará.»
5. **Errores:** al marcar, quedan en el diálogo y no se pierde lo escrito; cerrarlo con cambios pide confirmación. Si otra persona ya lo marcó, lo dice («Otra persona ya lo marcó como resuelto.») y la lista se actualiza.
6. **Entrevistas,** segunda pestaña: «Entrevistas del diagnóstico, de octubre de 2026. Solo las ve gerencia y no se editan.»
7. **Instrucciones de la IA,** en *Preguntas de la IA*, debajo de las preguntas y con su propia carga y error: «Son las de las respuestas sugeridas en la bandeja. Se cambian en el código, con revisión. Las del agente de WhatsApp están en Make.» Después, «Archivo en uso: {archivo}» y, al abrir «Ver las instrucciones», el texto tal cual, con sus saltos de línea y sin interpretar etiquetas.
8. **En *Auditoría*** cada acción sale como «Marcó un problema de datos como resuelto» o «Dejó pendiente un problema de datos», con el número y el título del problema, sin el detalle ni la nota.

**Límites conocidos.**
- Los problemas son la lista fija del diagnóstico (46). Nada busca otros nuevos, y corregir el dato original no marca el problema como resuelto: hay que hacerlo aquí.
- Deshacer borra la nota, y *Auditoría* no la guarda, a propósito: ese registro no se puede borrar y la nota puede hablar de una persona. Si la nota importa, cópiela antes.
- La nota no se edita: para corregirla hay que deshacer y marcarlo otra vez.
- Las evidencias de las entrevistas son códigos del expediente (como `COT-01`), que no está en la aplicación: no se pueden abrir desde aquí.
- Las entrevistas muestran a gerencia el nombre de quien las dio. La dueña todavía puede decidir otra cosa ([TD-03] de [DESIGN-TABLAS-01](DESIGN-TABLAS-01.md) §13).
- Las instrucciones del agente de WhatsApp no se muestran: se pegan a mano en Make, y la aplicación no puede saber cuáles están en uso.

## Accesibilidad y diseño adaptable (UX-A11Y-001)

- Etiquetas `<label>` en todos los campos; errores asociados con `aria-describedby`; foco visible.
- Contraste AA; ningún estado se indica solo con color (la urgencia lleva texto: Alta, Media, Baja).
- Formularios usables en celular (el 58 % de las cotizaciones entra por WhatsApp [H: 56/96]): una columna bajo 600 px, sin desplazamiento horizontal.
- Navegable con teclado (bandeja y modal de cierre).
