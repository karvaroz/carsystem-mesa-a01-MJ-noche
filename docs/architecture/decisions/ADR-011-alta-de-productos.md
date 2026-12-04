# ADR-011 · Gerencia crea y edita productos desde la aplicación

**Estado:** Aprobado (APR-PROD-01) · **Fecha:** 2026-12-03 · **Decide:** la dueña, con APR-PROD-01 · **Diseño:** [DESIGN-PROD-01](../../design/DESIGN-PROD-01.md) · **Cambia:** los permisos de `carsystem_api` del [modelo de datos](../../design/data-model.md)

## Aprobación
La dueña aprobó el diseño y pidió construir en la conversación del 2026-12-03. El registro **APR-PROD-01** (aprobadora Karina Vargas Rios; alcance DESIGN-PROD-01, TASK-PROD-01, TASK-PROD-02 y TASK-PROD-03; concedido el 2026-12-03; vence el 2026-12-13) lo transcribió Claude por instrucción expresa de la dueña; el texto está en la sección 13 de [DESIGN-PROD-01](../../design/DESIGN-PROD-01.md). El plazo de 10 días lo puso Claude y la dueña puede cambiarlo.

**No autoriza** fusionar en `main`, migrar producción, aplicar Terraform ni desplegar: eso lo hace la dueña con los pasos de «Publicar la página Productos» en [despliegue.md](../../despliegue-operacion.md#publicar-la-página-productos) (GOV-AUTH-006). Hoy el código está construido en una rama y **no está publicado**.

## Contexto
Los productos solo entran con la carga inicial. La API puede insertar en `productos`, `existencias` y `compatibilidades`, pero no crear proveedores ni borrar compatibilidades. El trigger del margen mínimo actúa al actualizar el precio, no al insertar.

## Decisión
1. **Un solo guardado.** Producto, existencias, vehículos y proveedor nuevo van en una transacción. Las fotos se suben después, con el flujo de ADR-008, porque necesitan un SKU que exista.
2. **Dos permisos nuevos (v9):** `INSERT (nombre)` en `proveedores` y `DELETE` en `compatibilidades`, ambos auditados por trigger. La API sigue sin poder borrar productos.
3. **El margen al crear lo comprueba la API** con la función `precio_minimo()` de la base, en la misma transacción. Al editar, la API **bloquea la fila del producto** (`FOR UPDATE`) mientras guarda y revisa el margen si cambia el costo, para que un cambio de precio simultáneo no deje un producto por debajo del mínimo.
4. **El precio se sigue editando solo en *Precios y reglas*.**

## Alternativas descartadas
| Alternativa | Por qué no |
|---|---|
| Ampliar el trigger del margen a `INSERT` en `productos` | Las existencias, que tienen el costo, se insertan después por la llave foránea: el trigger no encontraría costo y no revisaría nada |
| Proveedores solo por SQL | Un producto nuevo suele traer un proveedor nuevo y obligaría a pedir ayuda técnica |
| Marcar vehículos como inactivos en lugar de borrarlos | Agrega una columna y un filtro a cada consulta; la auditoría ya conserva la fila borrada |

## Consecuencias
- La aplicación exigía la versión 9 de la base (hoy una mayor: la indica `VERSION` en `app/db/conexion.py`): se migra antes de desplegar.
- El catálogo deja de tener un número fijo de productos. `app.db.cargar` trata 12 como mínimo en `productos`, `existencias` y `clientes`, y por eso ya no termina con `ERR clientes`.
- Un producto creado por error no se puede ocultar ni borrar desde la aplicación.
- **Resuelto (2026-12-03):** esta se fusionó como v9, PQR es la v10, Proveedores y festivos es la v11, Equipo y Proceso es la v12, Diagnóstico es la v13 y el pedido web, que también traía una v9, es la v14 (ver «Publicar todo lo pendiente»).
- Dos personas que editan el mismo producto a la vez: gana el último guardado. Un producto con el precio exactamente en el mínimo puede cotizarse hasta 100 pesos sobre su precio de lista, porque el piso de la cotización se redondea hacia arriba a la centena.
- Sin servicios, dependencias ni costos nuevos.

## Cómo se revierte
Retirar los dos permisos y los dos triggers. Los productos creados se conservan y la aplicación anterior los muestra.
