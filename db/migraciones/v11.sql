-- v11 sobre v10: gerencia mantiene proveedores y festivos desde la interfaz (DESIGN-TABLAS-01, parte 3, primera mitad).
-- Solo agrega permisos y auditoría; no cambia tablas ni datos. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

-- De un proveedor solo se corrige el nombre (agregarlo se permite desde v9): nunca se borra, porque los productos lo usan.
-- Un festivo sí se borra. Que sea futuro lo exige la API (app/api/listas.py).
GRANT UPDATE (nombre) ON proveedores TO carsystem_api;
GRANT INSERT, UPDATE, DELETE ON festivos TO carsystem_api;

-- Auditoría por trigger, como las demás tablas que escribe la API. Al mover un festivo, el registro es la fecha nueva.
DROP TRIGGER IF EXISTS auditar ON festivos;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON festivos FOR EACH ROW EXECUTE FUNCTION fn_auditar('fecha');

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '11')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 11;
