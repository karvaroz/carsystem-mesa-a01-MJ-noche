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
| Bandeja | `/bandeja` | asesor, gerencia | `GET /api/bandeja`, `PATCH …/borrador`, `POST …/confirmar`, `/api/imagenes` (fotos de la solicitud; en *Cerradas*, «Ver fotos» solo para gerencia: ver y eliminar) | "Cargando" · "Sin solicitudes pendientes" · "Gemini no disponible: escribe la respuesta tú" · "Precio enviado" · "Compra confirmada por WhatsApp" (va primero en *Por cerrar*), con código de cotización y vendedor | El borrador no puede quedar vacío al confirmar |
| Cierre | modal en bandeja | asesor, gerencia | `POST …/cierre` | — · — · "No hay existencias suficientes" (409) · "Cerrada" | Motivo obligatorio si es perdida (lista cerrada) |
| Registrar pedido | `/cotizar` | asesor, gerencia | `GET /api/clientes`, `POST /api/solicitudes/equipo` | … · «No está registrado» · … · precio en pantalla, o «Quedó en la bandeja» | Cliente, repuesto, canal y autorización Ley 1581 obligatorios |
| Existencias | `/existencias` | asesor, gerencia | `GET /api/existencias` | … · — · … · tabla con reorden resaltado | — |
| Precios y reglas | `/gerencia/precios` | gerencia | `PUT /api/productos/{sku}/precio`, `/api/reglas-precio`, `/api/imagenes` (botón «Fotos» por referencia) | … · … · … · "Guardado" | Precio > 0; porcentaje 0–100 |
| RFM | `/gerencia/rfm` | gerencia | `GET /api/rfm` | … | — |
| Clientes | `/gerencia/clientes` | gerencia | `GET, POST, PUT /api/clientes` | … · «Ningún cliente coincide» · … · «Cliente creado» o «Cliente actualizado» | Al crear, autorización Ley 1581 obligatoria; cambiar el tipo pide confirmación |
| Campañas | `/gerencia/campanas` | gerencia | `/api/campanas` | … · — · … · código y enlace para copiar | Fecha final ≥ inicial; inversión ≥ 0 |
| Preguntas de la IA | `/gerencia/conocimiento` | gerencia | `/api/conocimiento` | … · «Aún no hay preguntas» · … · «Pregunta actualizada» | Sin precios ni descuentos |
| Usuarios | `/gerencia/usuarios` | gerencia | `/api/usuarios` | … | Contraseña con la política de [DD-07] |
| Auditoría | `/gerencia/auditoria` | gerencia | `GET /api/auditoria` | … | — |
| Resultados | `/gerencia/` | gerencia | `GET /api/resultados` | … | — |
| Indicadores | `/indicadores/` | público (también en el menú de Gerencia) | `GET /api/kpi/publico` | Tarjetas de carga · «Sin datos» por indicador · mensaje y reintento · tarjetas y tablas | Sin datos personales |
| Cambiar mi contraseña | `/cuenta` | asesor, gerencia | `POST /api/auth/contrasena` | … · … · … · "Contraseña actualizada" | Contraseña con la política de [DD-07] |

Un asesor que abre una ruta de `/gerencia/*` recibe 403 de la API; la interfaz muestra "No tienes permiso".

## Accesibilidad y diseño adaptable (UX-A11Y-001)

- Etiquetas `<label>` en todos los campos; errores asociados con `aria-describedby`; foco visible.
- Contraste AA; ningún estado se indica solo con color (la urgencia lleva texto: Alta, Media, Baja).
- Formularios usables en celular (el 58 % de las cotizaciones entra por WhatsApp [H: 56/96]): una columna bajo 600 px, sin desplazamiento horizontal.
- Navegable con teclado (bandeja y modal de cierre).
