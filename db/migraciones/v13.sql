-- v13 sobre v12: gerencia marca como resueltos los problemas de datos del diagnóstico (DESIGN-TABLAS-01, parte 4).
-- Agrega tres columnas vacías, una restricción y un permiso; ninguna fila cambia. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

ALTER TABLE calidad_datos ADD COLUMN IF NOT EXISTS resuelto_en timestamptz;
ALTER TABLE calidad_datos ADD COLUMN IF NOT EXISTS resuelto_por bigint REFERENCES usuarios (usuario_id);
ALTER TABLE calidad_datos ADD COLUMN IF NOT EXISTS nota_resolucion text;

-- Pendiente: las tres vacías. Resuelto: las tres con valor.
ALTER TABLE calidad_datos DROP CONSTRAINT IF EXISTS calidad_resuelta;
ALTER TABLE calidad_datos ADD CONSTRAINT calidad_resuelta CHECK (
  CASE num_nonnulls(resuelto_en, resuelto_por, nota_resolucion)
       WHEN 0 THEN true
       WHEN 3 THEN char_length(nota_resolucion) BETWEEN 5 AND 300
       ELSE false END);

-- Solo estas tres: lo que encontró el diagnóstico no se edita. testimonios, hist_publicaciones, hist_pqr y prompts siguen de solo lectura.
GRANT UPDATE (resuelto_en, resuelto_por, nota_resolucion) ON calidad_datos TO carsystem_api;

-- Sin trigger de auditoría, a propósito: copiaría el detalle y la nota, que pueden decir qué hace una persona con nombre, a una tabla
-- que no se puede borrar (Ley 1581, SR-TAB-03). La API registra un evento por acción, sin esos textos (app/api/diagnostico.py).

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '13')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 13;
