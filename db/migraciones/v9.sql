-- v9 sobre v8: gerencia crea y edita productos desde la interfaz (DESIGN-PROD-01).
-- Solo agrega permisos y auditoría; no cambia tablas ni datos. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

-- Un proveedor nuevo solo lleva el nombre: la API no lo edita ni lo borra. Las compatibilidades de un producto se
-- reemplazan al editarlo, por eso necesitan DELETE. Los productos y las existencias no se borran (se desactivan).
GRANT INSERT (nombre) ON proveedores TO carsystem_api;
GRANT DELETE ON compatibilidades TO carsystem_api;

-- Auditoría por trigger, como las demás tablas que escribe la API. Las compatibilidades se agrupan por SKU con su producto.
DROP TRIGGER IF EXISTS auditar ON proveedores;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON proveedores FOR EACH ROW EXECUTE FUNCTION fn_auditar('proveedor_id');
DROP TRIGGER IF EXISTS auditar ON compatibilidades;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON compatibilidades FOR EACH ROW EXECUTE FUNCTION fn_auditar('sku');

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '9')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 9;
