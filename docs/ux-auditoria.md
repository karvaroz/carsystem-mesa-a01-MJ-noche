# Auditoría UX/UI — Carsystem 360 (2026-12-01)

Revisión de todas las rutas de la exportación de Next.js, con la aplicación corriendo sobre una base de prueba, como cliente (sin sesión), `asesor` y `gerencia`. Las capturas "antes" se tomaron en Chrome a 1536 px.

## 1. Inventario de pantallas

| Ruta | Rol | Propósito | Datos (API) | Elementos secundarios |
|---|---|---|---|---|
| `/` | público | Catálogo: buscar por vehículo, filtrar, armar cotización | `GET /api/catalogo`, `/api/catalogo/vehiculos` | Guía Driver.js, aviso flotante |
| `/solicitud/` | público | Cesta de cotización + datos del cliente → precio | `POST /api/solicitudes` | Pantalla de confirmación (mismo archivo) |
| `/baja/?token=` | público (enlace del correo) | Darse de baja del seguimiento | `POST /api/seguimiento/baja` | — |
| `/login/` | público | Ingreso del equipo | `POST /api/auth/login` | — |
| `/bandeja/` | asesor, gerencia | Atender solicitudes sin precio automático y cerrar ventas | `/api/bandeja`, `…/borrador`, `…/confirmar`, `…/cierre` | Pestañas, diálogo de cierre |
| `/existencias/` | asesor, gerencia | Inventario y reorden | `GET /api/existencias` | — |
| `/gerencia/precios/` | gerencia | Precios de lista y reglas de descuento | `/api/productos`, `/api/reglas-precio` | — |
| `/gerencia/rfm/` | gerencia | Cartera RFM | `GET /api/rfm` | — |
| `/gerencia/usuarios/` | gerencia | Alta, activación y rol de usuarios | `/api/usuarios` | — |
| `/gerencia/auditoria/` | gerencia | Quién cambió qué y cuándo | `GET /api/auditoria` | — |
| `/_not-found` | — | 404 | — | Página por defecto de Next.js (en inglés) |
| `/api/docs` | — | Documentación de la API (Swagger, para el jurado). Solo en la ejecución local: con HTTPS (AWS) no se publica (SR-30) | — | Fuera de la interfaz |

## 2. Hallazgos priorizados

| Página o ruta | Problema UX | Severidad | Mejora recomendada |
|---|---|---|---|
| Global (encabezado, gerencia) | Con 8 enlaces, "Cotización" y "Salir" bajan a una segunda línea a 1536 px; el encabezado se ve roto | Alta | Agrupar las pantallas de gerencia en un menú "Gerencia"; separar la navegación del equipo de la del cliente |
| `/bandeja/` | Una solicitud con precio ya enviado (correo pendiente) sigue mostrando el motivo viejo de bandeja ("compatibilidad por confirmar") | Alta | Mostrar el motivo solo mientras está en bandeja; estado claro por tarjeta |
| `/bandeja/` | "Cerrar como perdida" se ejecuta sin confirmación y sin resumen; no hay conteos por pestaña ni búsqueda | Alta | Conteos en pestañas, búsqueda, resumen del estado, confirmación al cerrar |
| `/existencias/` | Tabla plana: el estado depende del color (OK negro y Reordenar rojo claro); sin búsqueda, filtro ni orden; sin resumen; ilegible en móvil | Alta | KPIs, barra de existencias frente al mínimo, búsqueda, filtro y orden (urgencia primero), filas en tarjeta en móvil, exportar CSV, "+ Cotizar" |
| Global (401/403) | Sin sesión se redirige a login y luego siempre a `/bandeja/`, perdiendo la página pedida; un 403 se muestra como aviso genérico sobre una tabla vacía | Alta | Volver a la página pedida (`?siguiente=`); estado "Sin permiso" con salida clara |
| `/login/` | Muestra el formulario aunque ya haya sesión; no se puede ver la contraseña; el foco no va al primer campo | Media | Si hay sesión, redirigir; botón mostrar/ocultar; foco inicial |
| `/gerencia/auditoria/` | JSON crudo y códigos internos (`cierre_ganada`, `crear_usuario_consola`); sin filtro | Media | Etiquetas legibles, diferencias campo por campo, filtro por acción o usuario |
| `/gerencia/precios/` | Guardar un precio no pide confirmación ni muestra el cambio; sin aviso de margen; ofertas sin explicación | Media | Confirmación con precio anterior y nuevo, aviso si baja del piso de margen, ayuda de cada tipo de regla |
| `/gerencia/usuarios/` | Desactivar a alguien no pide confirmación; los requisitos de usuario y contraseña solo aparecen al fallar | Media | Diálogo de confirmación; ayudas visibles; mostrar la última actividad |
| `/gerencia/rfm/` | Códigos "333" sin leyenda; sin filtro por grupo ni resumen | Media | Leyenda de R, F y M, resumen por grupo, filtro |
| Tablas (todas) | No se adaptan en móvil: desplazamiento horizontal en 375 px | Media | Componente de tabla que pasa a tarjetas bajo 768 px |
| Estados (todas) | "Cargando…" en texto y sin forma; errores de red genéricos; sin botón de reintento | Media | Esqueletos de carga, estado de error con "Reintentar", estado vacío con acción |
| `/solicitud/` | Los obligatorios no se marcan; tras enviar solo se ve un mensaje (no se dice qué sigue) | Media | Marcar obligatorios, pasos 1-2-3, confirmación con "qué sigue" |
| `/baja/` | Sin estado de éxito o error visual ni enlace de salida | Baja | Tarjeta con resultado y vuelta al catálogo |
| `/_not-found` | Página por defecto en inglés y sin marca | Baja | 404 propio en español con salida |
| Global (tokens) | Colores `#hex` repetidos en clases; dos sistemas de aviso (Alert en página y aviso flotante) | Baja | Tokens de marca en `globals.css`; un solo proveedor de avisos |
| Código (lint) | 5 errores de `react-hooks/set-state-in-effect` y 4 advertencias (navegación con `window.location`) | Baja | Corregir al rehacer cada página |

## 3. Problemas transversales

- **Sistema de diseño:** encabezado de página, tarjetas de KPI, barra de herramientas, insignias de estado y estados vacíos se resuelven distinto en cada página.
- **Componentes repetidos:** `TablaDatos` sin versión móvil; avisos duplicados.
- **Navegación:** clientes y equipo comparten la misma barra; gerencia satura el encabezado.
- **Accesibilidad:** el estado se comunica solo por color en existencias y RFM; falta foco inicial en login; las tablas no tienen `caption`.
- **Flujos:** el asesor no ve cuántas solicitudes tiene pendientes ni su antigüedad; la gerencia no tiene confirmación en acciones de alto impacto (precio, desactivar usuario).

## 4. Fuera de alcance o por confirmar con la dueña

- "Mis solicitudes" del prototipo: no existe cuenta de cliente en el MVP; **no se agrega** (inventaría una regla de negocio).
- "+ Cotizar" desde existencias (prototipo): se implementa sobre la misma cesta de cotización; el canal sigue siendo "Web".

## 5. Implementación (rama `ux/auditoria-completa`)

### Sistema de diseño
| Pieza | Archivo | Uso |
|---|---|---|
| Tokens de marca (azul marino, ámbar, línea, ok) | `frontend/app/globals.css` | Colores, radio, anillo de foco ámbar |
| Botón `acento` y objetivos táctiles de 40 px | `components/ui/button.tsx` | Acción principal de cada pantalla |
| `Pagina` (migas, título, descripción, acciones) | `components/pagina.tsx` | Todas las pantallas |
| `Kpis`, `Kpi`, `BarraHerramientas`, `claseCampo` | `components/kpi.tsx` | Resúmenes y filtros |
| `Insignia` (punto + texto, nunca solo color) | `components/insignia.tsx` | Estados |
| `TablaDatos` (tabla → tarjetas bajo 768 px, `caption`) | `components/tabla-datos.tsx` | Todas las tablas |
| `CargandoTabla`, `CargandoTarjetas`, `EstadoVacio`, `EstadoError` (Reintentar), `SinPermiso` | `components/estados.tsx` | Estados del sistema |
| `ProveedorAvisos` / `useAvisos` (un solo sistema de avisos) | `components/avisos.tsx` | Éxito y error tras cada acción |
| `useRecurso`, `useManejarError` (401 → login con `?siguiente=`, 403 → sin permiso) | `components/recurso.ts` | Carga de datos y errores |
| `useConfirmar` | `components/confirmar.tsx` | Precio, reglas, usuarios |

### Pantallas rediseñadas
- **Encabezado:** navegación distinta para cliente y equipo, menú "Gerencia", menú de cuenta, enlace "Saltar al contenido", cierre de sesión sin recargar la página.
- **Existencias:** el diseño de referencia completo (KPIs, búsqueda, filtro, orden por urgencia, barra frente al mínimo, "+ Cotizar", exportar CSV a prueba de fórmulas, actualizar).
- **Bandeja:** KPIs, pestañas con conteo, búsqueda, antigüedad ("hace 2 h"), estado correcto por tarjeta (se corrigió el motivo viejo), existencias frente a lo pedido, contador del borrador, diálogo de cierre con validación.
- **Precios y reglas:** margen en vivo, confirmación con precio anterior y nuevo, aviso de margen mínimo, explicación de cada tipo de regla, validación de fechas.
- **RFM:** KPIs, filtros, puntajes con barras accesibles, leyenda.
- **Usuarios:** ayudas visibles, mostrar contraseña, confirmación al desactivar, no se puede desactivar a sí mismo, estado "bloqueado".
- **Auditoría:** acciones legibles, cambios campo por campo, filtros, "Cargar más".
- **Cotización:** pasos 1-2-3, obligatorios marcados, validación antes de enviar, "¿Qué sigue?" tras enviar.
- **Login, baja y 404:** redirección si ya hay sesión, vuelta a la página pedida, estados claros, 404 en español.
- **API (compatible):** `GET /api/existencias` agrega `categoria`, `marca` y `precio_cop` (el precio de lista ya es público en el catálogo; el costo no se expone).

### Validación ejecutada
- `pytest`: 42 pruebas pasan (incluida la nueva de `/api/existencias`).
- `tsc --noEmit` sin errores; `eslint` 0 problemas (antes 5 errores y 4 advertencias); `next build` genera las 11 rutas.
- Chromium sin interfaz (CDP), con sesión de gerencia: 11 rutas × 375/430/768/1366/1920 px = 55 vistas sin desbordamiento horizontal ni errores de consola. Esta revisión encontró y corrigió un error de hidratación en Existencias y tres problemas de diseño en móvil.
- Chrome (1536 px, a mano): búsqueda y filtro de existencias, menú Gerencia, auditoría, confirmación de precio (cancelada), bandeja, RFM, usuarios, cierre de sesión → `/login/?siguiente=/gerencia/rfm/` → vuelve a RFM tras entrar.

### Pendiente o no verificado
- No se probó en navegador: la descarga del CSV (requiere permiso para descargar), el estado "Sin permiso" con usuario asesor, ni el flujo completo de crear y desactivar usuarios (solo se abrió la pantalla).
- `'unsafe-inline'` en la CSP sigue siendo necesario por la exportación estática de Next.js (ADR-004).
- "Mis solicitudes" del prototipo no se implementó: requiere cuentas de cliente, que no existen en el MVP (decisión de la dueña).

## Recorrido de gerencia en producción (2026-12-02)

Se recorrieron en el sitio publicado todos los flujos de gerencia y una solicitud de principio a fin. Corregido:

| Hallazgo | Corrección |
|---|---|
| Los días de la cartera RFM se contaban desde la última venta registrada | Se cuentan hasta hoy. Los grupos siguen usando terciles: un "Campeón" puede llevar semanas sin comprar y la pantalla lo explica |
| "Actualizado" en Existencias mostraba la hora de la compilación | Muestra cuándo llegaron los datos |
| La auditoría mezclaba filas técnicas repetidas con las acciones | Una entrada por acción, en palabras del negocio, con filtros y fechas en el servidor. "Registro técnico" muestra todo |
| Una dirección equivocada mostraba un XML de AWS | La función de CloudFront responde el 404 del sitio; los errores de `/api/*` no cambian |
| Gerencia no tenía resultados | `/gerencia/`: indicadores, ventas por mes, motivos de pérdida y campañas |
| Las solicitudes cerradas desaparecían | Pestaña "Cerradas" con búsqueda en toda la historia |
| No se podía recibir ni ajustar mercancía | "Entrada o conteo" (solo gerencia, con motivo) y movimientos por SKU |
| Reglas sin edición ni confirmación; margen mínimo invisible | Editar, confirmar con el alcance escrito, fecha final obligatoria en ofertas activas y margen mínimo a la vista (solo lectura) |
| Se decía "enviamos la cotización a su correo" sin enviarla | El texto y la insignia dependen de si el correo salió; Resultados avisa si el envío no está configurado |
| El asesor no veía el contacto ni el precio antes de enviar | Correo con mensaje listo y revisión del precio; si cambió mientras tanto, no se envía |
| Una respuesta escrita por una persona decía "sugerida por la IA" | Se distingue la sugerencia de la IA del texto del equipo |
| Usuarios invitados sin contraseña decían "Activo"; no se podía cambiar el rol | "Sin contraseña aún", reenviar invitación y cambiar rol |
| En el teléfono el encabezado ocupaba más de un cuarto de la pantalla | Menú en una línea (107 px) y tarjetas con dos datos por fila |

**Pendiente, solo la dueña:** cargar una `GEMINI_API_KEY` válida (Google responde 401 a la actual) y `MAKE_WEBHOOK_URL` en SSM.
