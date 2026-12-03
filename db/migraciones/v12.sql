-- v12 sobre v11: gerencia mantiene el equipo, las herramientas y el proceso desde la interfaz (DESIGN-TABLAS-01, parte 3, segunda mitad).
-- Agrega una columna, permisos y auditoría; ninguna fila cambia de significado. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

-- Quien se va no se borra: queda inactivo y sigue apareciendo donde ya estaba.
ALTER TABLE empleados ADD COLUMN IF NOT EXISTS activo boolean NOT NULL DEFAULT true;

-- El código de una persona y el nombre de una herramienta no cambian (v_matriz_accesos busca las herramientas por nombre).
-- Las áreas son 5 y las etapas 9, fijas. Nada de esto se borra.
GRANT INSERT, UPDATE (nombre, cargo, area, desde, reporta_a, externo, horas_semana, activo) ON empleados TO carsystem_api;
GRANT INSERT (nombre, tipo, es_personal, riesgo), UPDATE (tipo, es_personal, riesgo) ON herramientas TO carsystem_api;
GRANT UPDATE (responsabilidad) ON areas TO carsystem_api;
GRANT UPDATE (nombre, participa_cliente) ON etapas_proceso TO carsystem_api;
-- Estas listas se reemplazan completas, sin corregir filas (app/api/equipo.py).
GRANT INSERT, DELETE ON responsabilidades, empleado_herramientas, accesos, etapa_responsables TO carsystem_api;

-- Auditoría por trigger solo donde no hay datos del personal. Las otras cinco tablas no lo llevan, a propósito: copiaría nombres,
-- cargos y accesos a una tabla que no se puede borrar (Ley 1581, SR-TAB-03). De ellas, la API registra un evento sin esos textos.
DROP TRIGGER IF EXISTS auditar ON areas;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON areas FOR EACH ROW EXECUTE FUNCTION fn_auditar('area');
DROP TRIGGER IF EXISTS auditar ON herramientas;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON herramientas FOR EACH ROW EXECUTE FUNCTION fn_auditar('herramienta_id');
DROP TRIGGER IF EXISTS auditar ON etapas_proceso;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON etapas_proceso FOR EACH ROW EXECUTE FUNCTION fn_auditar('etapa');

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '12')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 12;
