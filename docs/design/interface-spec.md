# Especificación de interfaz — DESIGN-MVP-01

**Estado:** PROPUESTO · Páginas HTML servidas por la API, sin framework de frontend ([ADR-001](adr/ADR-001-stack-fastapi-sqlite.md)). El estilo visual y las plantillas los entrega Contenidos (B-02, NEG-08).

## Recorridos

1. **Cliente:** catálogo → filtra por marca, línea y año → ve disponibilidad → "Solicitar precio" → formulario → confirmación con precio y vigencia (rama con existencias) o "un asesor te responde" (rama sin existencias) → correo.
2. **Asesor:** login → bandeja ordenada por urgencia y antigüedad → abre la solicitud → edita el borrador → confirma (sale el precio) → más tarde cierra con resultado y motivo.
3. **Gerencia:** login → lo mismo que el asesor, más precios y reglas, RFM, usuarios y auditoría.

## Pantallas

| Pantalla | Ruta | Rol | Operaciones | Estados (carga · vacío · error · éxito) | Validación y mensajes |
|---|---|---|---|---|---|
| Catálogo | `/?marca=&linea=&anio=&c=` | público | `GET /api/catalogo`, `GET /api/catalogo/vehiculos` | "Buscando…" · "No encontramos esa combinación; pide ayuda a un asesor" · "No pudimos cargar el catálogo" · lista | Año numérico de 4 dígitos. La búsqueda por vehículo queda en la dirección (sin entradas nuevas en el historial) y se restaura al volver de la ficha o recargar; lo que no coincida con la lista de vehículos se ignora |
| Ficha de repuesto | `/repuesto/?sku=&marca=&linea=&anio=&c=` | público | `GET /api/catalogo/{sku}` | Tarjetas de carga · «Referencia no encontrada» (SKU ausente o 404) · mensaje y «Reintentar» · «Agregado a su cotización» con enlace «Ver cotización» | Cantidad de 1 a 50 con botones de 44 px; avisa que 50 es el máximo si se tecleó más; «Su cotización ya tiene 5 referencias»; «Un asesor lo confirma» en compatibilidades por confirmar; bajo pedido avisa que un asesor responde |
| Solicitud | `/solicitud?sku=&c=` | público | `POST /api/solicitudes` | Botón deshabilitado al enviar · — · mensajes por campo · confirmación | Nombre, correo y casilla Ley 1581 obligatorios; autorización de seguimiento como casilla aparte, sin marcar por defecto; texto de la política de datos visible |
| Confirmación | `/solicitud/{id}/ok` | público | (respuesta de `POST`) | — · — · — · precio y vigencia, o "Un asesor te responde pronto" | Sin datos de otros clientes |
| Botón flotante de WhatsApp | en `/`, `/repuesto/` y `/solicitud/` | público (oculto con sesión del equipo) | `GET /api/contacto` | Sin número o si la API falla, no sale · con una cotización con precio en esa pestaña, abre el chat con su código; si no, «Hola, quiero cotizar un repuesto» | — |
| Baja | `/baja?token=` | público | `POST /api/seguimiento/baja` | — · — · "Enlace inválido o vencido" · "Listo, no te escribiremos más" | — |
| Login | `/login` | público | `POST /api/auth/login` | — · — · "Usuario o contraseña incorrectos" (mismo mensaje para ambos casos) · redirige a bandeja | Bloqueo tras intentos fallidos |
| Bandeja | `/bandeja` | asesor, gerencia | `GET /api/bandeja`, `PATCH …/borrador`, `POST …/confirmar`, `/api/imagenes` (fotos de la solicitud; en *Cerradas*, «Ver fotos» solo para gerencia: ver y eliminar) | "Cargando" · "Sin solicitudes pendientes" · "Gemini no disponible: escribe la respuesta tú" · "Precio enviado" · "Compra confirmada por WhatsApp" (va primero en *Por cerrar*), con código de cotización y vendedor | El borrador no puede quedar vacío al confirmar. Solo gerencia ve «Ver conversación» (en *Requieren acción* y *Por cerrar*, si hay mensajes) y «Cambiar vendedor» (si la compra está confirmada por WhatsApp y sin cerrar) |
| Cambiar vendedor | diálogo en bandeja | gerencia | `GET /api/vendedores`, `PATCH /api/solicitudes/{id}/vendedor` | … · «No hay otro vendedor activo.» con enlace a *Vendedores* · el mensaje de la API queda en el diálogo · «#{id}: ahora la atiende {nombre}.» y se recarga la bandeja | Ofrece los vendedores activos, sin el actual. «Cambiar» se habilita al elegir uno. Avisa que la aplicación no le informa al nuevo vendedor |
| Conversación | diálogo en bandeja | gerencia | `GET /api/solicitudes/{id}/conversacion` | … · «Aún no hay mensajes.» · error con reintento · resumen de la IA y objeciones, si existen, y los mensajes en orden, con «Cliente» o «Agente» y la hora | Solo lectura, sin el número de WhatsApp. «Corregido por el sistema» marca los mensajes del agente que la API reemplazó. Con 200 mensajes: «Se muestran los 200 mensajes más recientes.» La lista se recorre con teclado |
| Cierre | modal en bandeja | asesor, gerencia | `POST …/cierre` | — · — · "No hay existencias suficientes" (409) · "Cerrada" | Motivo obligatorio si es perdida (lista cerrada) |
| Registrar pedido | `/cotizar` | asesor, gerencia | `GET /api/clientes`, `POST /api/solicitudes/equipo` | … · «No está registrado» · … · precio en pantalla, o «Quedó en la bandeja» | Cliente, repuesto, canal y autorización Ley 1581 obligatorios |
| PQR | `/pqr/` | asesor, gerencia | `GET /api/pqr` | … · «No hay PQR abiertas» o, con un filtro, «Nada coincide con la búsqueda» · error con reintento · lista con código, tipo, cliente, responsable («Sin responsable»), estado y días abierta («Desde hoy», «Hace 1 día», «Hace 12 días») | Filtros: búsqueda, estado («Abiertas» al entrar) y tipo. Las del expediente llevan la marca «Histórica»; las continuadas dicen «Continúa en PQR-1001». «Ver» en todas; «Continuar» solo en una histórica abierta sin continuar. Con 100 filas: «Las 100 primeras; busque para ver otras». Se abre desde la barra del equipo; en el teléfono, desde la bandeja |
| Registrar o continuar PQR | diálogo en PQR | asesor, gerencia | `GET /api/clientes`, `GET /api/pqr/opciones`, `POST /api/pqr` | … · «Este cliente no tiene ventas registradas en la aplicación.» · el mensaje de la API queda en el formulario y no se pierde lo escrito · «{codigo} registrada.» | Cliente conocido, o nuevo con nombre, tipo y correo opcional. Autorización Ley 1581 obligatoria siempre, también al continuar. Tipo, canal y descripción (5 a 1000, con contador) obligatorios; venta, referencia y responsable opcionales. «Continuar PQR-07» trae los datos de la histórica, con el cliente fijo, y dice «Se crea una PQR nueva enlazada. La histórica no cambia.» Cerrar el diálogo con cambios pide confirmación |
| Ver PQR | diálogo en PQR | asesor, gerencia | `GET /api/pqr/opciones`, `PATCH /api/pqr/{id}`, `POST …/cerrar`, `POST …/reabrir` | — · — · con un 409 muestra el mensaje y recarga la lista · los cambios se ven en la lista | Abierta: edita tipo, referencia, descripción y responsable («Guardar cambios»), o «Cerrar PQR», que exige «Respuesta que se le dio al cliente». Cerrada: muestra la respuesta, quién la cerró y cuándo; «Reabrir», con confirmación, solo para gerencia. Histórica: solo lectura («Es del expediente de julio a septiembre y no se edita.») |
| Existencias | `/existencias` | asesor, gerencia | `GET /api/existencias` | … · — · … · tabla con reorden resaltado | — |
| Precios y reglas | `/gerencia/precios` | gerencia | `PUT /api/productos/{sku}/precio`, `/api/reglas-precio`, `GET /api/margen-minimo`, `/api/imagenes` (botón «Fotos» por referencia) | … · … · … · "Guardado"; un tramo repetido muestra en el formulario el mensaje de la API (409) | Precio > 0; porcentaje 0–100; el tipo «Volumen» pide «Pedido desde ($)» (1 a 2.000.000.000) y oculta segmento y SKU. El margen se muestra como «27 % del precio con IVA (36,99 % sobre el costo)», sin editarlo |
| RFM | `/gerencia/rfm` | gerencia | `GET /api/rfm` | … | — |
| Clientes | `/gerencia/clientes` | gerencia | `GET, POST, PUT /api/clientes` | … · «Ningún cliente coincide» · … · «Cliente creado» o «Cliente actualizado» | Al crear, autorización Ley 1581 obligatoria; cambiar el tipo pide confirmación. El correo se cambia o se quita sin mostrar el registrado (SR-18). Si no hubo respuesta al crear, pide buscar al cliente antes de reintentar |
| Campañas | `/gerencia/campanas` | gerencia | `/api/campanas` | … · — · … · código y enlace para copiar | Fecha final ≥ inicial; inversión ≥ 0 |
| Vendedores | `/gerencia/vendedores/` | gerencia | `GET /api/vendedores`, `PATCH /api/vendedores/{id}` | … · «No hay vendedores cargados» · error con reintento; sin permiso para el asesor · «{nombre} ya no recibe compras.» o «{nombre} vuelve a recibir compras.» | Desactivar pide confirmación y dice que las compras nuevas irán a los demás activos; si es el único activo, avisa que el agente no podrá confirmar compras por WhatsApp. Activar no pide confirmación. No se crean ni se borran vendedores |
| Preguntas de la IA | `/gerencia/conocimiento` | gerencia | `/api/conocimiento` | … · «Aún no hay preguntas» · … · «Pregunta actualizada» | Sin precios ni descuentos |
| Usuarios | `/gerencia/usuarios` | gerencia | `/api/usuarios` | … | Contraseña con la política de [DD-07] |
| Auditoría | `/gerencia/auditoria` | gerencia | `GET /api/auditoria` | … | — |
| Resultados | `/gerencia/` | gerencia | `GET /api/resultados` | … | La tabla de campañas colorea el ROAS con `roas_umbral`; si es nulo, va sin color |
| Marketing | `/marketing/` | gerencia | `GET /api/marketing?corte=` | Tarjetas de carga · «Aún no hay campañas», «Sin clientes hasta esa fecha» y «Sin referencias» por sección · error con reintento; sin permiso para el asesor · tablas y escenario | Solo lectura. Corte «Hoy» o «30 sep 2026» |
| Indicadores | `/indicadores/` | gerencia (menú de Gerencia) | `GET /api/kpi/publico` | Tarjetas de carga · «Sin datos» por indicador · mensaje y reintento · tarjetas y tablas | Sin datos personales. Sin sesión lleva al ingreso; el asesor ve «no disponible para su rol». El ROAS va sin color |
| Cambiar mi contraseña | `/cuenta` | asesor, gerencia | `POST /api/auth/contrasena` | … · … · … · "Contraseña actualizada" | Contraseña con la política de [DD-07] |

Un asesor que abre una ruta de `/gerencia/*` recibe 403 de la API; la interfaz muestra "No tienes permiso".

## Menú *Gerencia*

Solo lo ve gerencia. Los enlaces van en grupos con título y un separador entre grupos:

| Grupo | Enlaces, en orden |
|---|---|
| Resultados | Resultados, Indicadores, Marketing |
| Ventas | Precios y reglas, Clientes, Cartera RFM, Campañas, Vendedores |
| Sistema | Preguntas de la IA, Usuarios, Auditoría |

## Página Marketing (`/marketing/`, DESIGN-MKT-01 §5)

Está en el menú *Gerencia* como «Marketing». Usa los componentes de las demás páginas de gerencia. De arriba abajo:

1. **Resumen:** inversión, ventas atribuidas, ROAS de pauta frente al umbral, con el mismo color que la tabla, y margen mínimo (27 % del precio con IVA). Botón *Actualizar*.
2. **Campañas:** tabla con costo por venta y su máximo, y ROAS con color y texto («Sobre 3,70», «Igual a 3,70», «Bajo 3,70», «N/A» sin inversión). Si hay menos de tres campañas con ROAS lo dice («2 de 3 campañas con ROAS»). Enlace a *Administrar campañas*.
3. **¿Y si se invierte menos?:** control de 0 a 50 % en pasos de 5, que empieza en 20 %. Se calcula en el navegador con los datos de la API y no guarda nada. Nota visible: «Simulación proporcional, no un pronóstico».
4. **Segmentos:** corte «Hoy» (inicial) o «30 sep 2026»; tabla por grupo con total y lista de clientes con su grupo. Cambiar el corte conserva los datos visibles y dice de qué fecha son mientras llegan los nuevos; si falla, ofrece «Reintentar» junto al corte.
5. **Margen y descuento máximo** por referencia, y **Punto de reorden** («Propuesta de Marketing, por confirmar con Operaciones»), con su fórmula.
6. **Pendiente de aprobar:** oferta de inauguración (con enlace a *Precios y reglas*), Carsystem Puntos y margen definitivo.

Estados: cargando, error con reintento y sin permiso (el asesor ve «Esta sección no está disponible para su rol»; la API responde 403). El color siempre va con texto. El control deslizante tiene etiqueta, se maneja con teclado, con foco visible, y anuncia su valor, la inversión nueva y las ventas estimadas. En teléfono las tablas pasan a tarjetas, sin desplazamiento horizontal de la página.

## Accesibilidad y diseño adaptable (UX-A11Y-001)

- Etiquetas `<label>` en todos los campos; errores asociados con `aria-describedby`; foco visible.
- Contraste AA; ningún estado se indica solo con color (la urgencia lleva texto: Alta, Media, Baja).
- Formularios usables en celular (el 58 % de las cotizaciones entra por WhatsApp [H: 56/96]): una columna bajo 600 px, sin desplazamiento horizontal.
- Navegable con teclado (bandeja y modal de cierre).
