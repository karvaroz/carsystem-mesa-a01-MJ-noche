-- v7 sobre v6: gerencia administra campañas y preguntas de la IA desde la interfaz.
-- Solo agrega permisos y auditoría; no cambia tablas ni datos. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

-- Por columnas: la API no puede tocar las métricas del expediente (alcance, contactos, ventas…), que son la línea base.
GRANT INSERT (campana_id, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado, inversion_cop),
      UPDATE (nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado, inversion_cop) ON campanas TO carsystem_api;
GRANT INSERT (pregunta, respuesta, activo), UPDATE (pregunta, respuesta, version, activo) ON conocimiento TO carsystem_api;

-- Auditoría por trigger, como las demás tablas que escribe la API. La carga inicial repite UPDATE sin cambios: no se registran.
DROP TRIGGER IF EXISTS auditar ON campanas;
CREATE TRIGGER auditar AFTER INSERT OR DELETE ON campanas FOR EACH ROW EXECUTE FUNCTION fn_auditar('campana_id');
DROP TRIGGER IF EXISTS auditar_cambio ON campanas;
CREATE TRIGGER auditar_cambio AFTER UPDATE ON campanas FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
  EXECUTE FUNCTION fn_auditar('campana_id');
DROP TRIGGER IF EXISTS auditar ON conocimiento;
CREATE TRIGGER auditar AFTER INSERT OR DELETE ON conocimiento FOR EACH ROW EXECUTE FUNCTION fn_auditar('conocimiento_id');
DROP TRIGGER IF EXISTS auditar_cambio ON conocimiento;
CREATE TRIGGER auditar_cambio AFTER UPDATE ON conocimiento FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)
  EXECUTE FUNCTION fn_auditar('conocimiento_id');

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '7')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 7;
