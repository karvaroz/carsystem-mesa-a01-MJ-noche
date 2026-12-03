# ADR-011 · Gerencia crea y edita productos desde la aplicación

**Estado:** Propuesto · **Fecha:** 2026-12-03 · **Decide:** la dueña, con APR-PROD-01 · **Diseño:** [DESIGN-PROD-01](../../design/DESIGN-PROD-01.md) · **Cambia:** los permisos de `carsystem_api` del [modelo de datos](../../design/data-model.md)

## Contexto
Los productos solo entran con la carga inicial. La API puede insertar en `productos`, `existencias` y `compatibilidades`, pero no crear proveedores ni borrar compatibilidades. El trigger del margen mínimo actúa al actualizar el precio, no al insertar.

## Decisión
1. **Un solo guardado.** Producto, existencias, vehículos y proveedor nuevo van en una transacción. Las fotos se suben después, con el flujo de ADR-008, porque necesitan un SKU que exista.
2. **Dos permisos nuevos (v9):** `INSERT (nombre)` en `proveedores` y `DELETE` en `compatibilidades`, ambos auditados por trigger. La API sigue sin poder borrar productos.
3. **El margen al crear lo comprueba la API** con la función `precio_minimo()` de la base, en la misma transacción.
4. **El precio se sigue editando solo en *Precios y reglas*.**

## Alternativas descartadas
| Alternativa | Por qué no |
|---|---|
| Ampliar el trigger del margen a `INSERT` en `productos` | Las existencias, que tienen el costo, se insertan después por la llave foránea: el trigger no encontraría costo y no revisaría nada |
| Proveedores solo por SQL | Un producto nuevo suele traer un proveedor nuevo y obligaría a pedir ayuda técnica |
| Marcar vehículos como inactivos en lugar de borrarlos | Agrega una columna y un filtro a cada consulta; la auditoría ya conserva la fila borrada |

## Consecuencias
- La aplicación exige la versión 9 de la base: se migra antes de desplegar.
- El catálogo deja de tener un número fijo de productos. `app.db.cargar` trata 12 como mínimo.
- Un producto creado por error no se puede ocultar ni borrar desde la aplicación.
- Sin servicios, dependencias ni costos nuevos.

## Cómo se revierte
Retirar los dos permisos y los dos triggers. Los productos creados se conservan y la aplicación anterior los muestra.
