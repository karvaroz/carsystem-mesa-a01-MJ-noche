-- v8 sobre v7: descuento por volumen (tramos por subtotal) y margen mínimo del 27 % del precio.
-- Agrega la columna subtotal_minimo_cop y el tipo 'volumen' a reglas_precio, y siembra los tramos y el margen.
-- Idempotente: se puede aplicar varias veces sin pisar lo que gerencia haya editado.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

ALTER TABLE reglas_precio ADD COLUMN IF NOT EXISTS subtotal_minimo_cop integer;

ALTER TABLE reglas_precio DROP CONSTRAINT IF EXISTS reglas_precio_tipo_check;
ALTER TABLE reglas_precio ADD CONSTRAINT reglas_precio_tipo_check
  CHECK (tipo = ANY (ARRAY['segmento', 'oferta', 'margen_minimo', 'volumen']));

-- Un tramo de volumen no depende de segmento ni de referencia; las demás reglas no llevan subtotal.
ALTER TABLE reglas_precio DROP CONSTRAINT IF EXISTS reglas_precio_volumen_check;
ALTER TABLE reglas_precio ADD CONSTRAINT reglas_precio_volumen_check CHECK (
  CASE WHEN tipo = 'volumen'
       THEN subtotal_minimo_cop IS NOT NULL AND subtotal_minimo_cop > 0 AND segmento IS NULL AND sku IS NULL
       ELSE subtotal_minimo_cop IS NULL END);

-- Dos tramos activos no pueden empezar en el mismo subtotal: la API traduce la violación en un conflicto.
CREATE UNIQUE INDEX IF NOT EXISTS reglas_precio_tramo_activo ON reglas_precio (subtotal_minimo_cop)
  WHERE tipo = 'volumen' AND activo;

DO $$
BEGIN
  -- Base vacía: la restauración de un respaldo crea el esquema antes de cargar sus filas, y estas chocarían.
  IF NOT EXISTS (SELECT 1 FROM productos)
     OR EXISTS (SELECT 1 FROM meta WHERE clave = 'version_esquema' AND valor::int >= 8) THEN RETURN; END IF;
  -- Al restaurar un respaldo anterior a v8, las filas llegan con su id y las secuencias siguen en 1: las nuevas filas
  -- (y su registro en auditoria, por trigger) chocarían.
  PERFORM setval(pg_get_serial_sequence('carsystem.reglas_precio', 'regla_id'),
                 GREATEST((SELECT MAX(regla_id) FROM reglas_precio), 1), EXISTS (SELECT 1 FROM reglas_precio));
  PERFORM setval(pg_get_serial_sequence('carsystem.auditoria', 'auditoria_id'),
                 GREATEST((SELECT MAX(auditoria_id) FROM auditoria), 1), EXISTS (SELECT 1 FROM auditoria));
  IF NOT EXISTS (SELECT 1 FROM reglas_precio WHERE tipo = 'margen_minimo' AND porcentaje = 36.99) THEN
    INSERT INTO reglas_precio (tipo, porcentaje) VALUES ('margen_minimo', 36.99);  -- 27 % del precio = 1/0,73 − 1
  END IF;
  IF NOT EXISTS (SELECT 1 FROM reglas_precio WHERE tipo = 'volumen') THEN
    INSERT INTO reglas_precio (tipo, porcentaje, subtotal_minimo_cop)
      VALUES ('volumen', 1, 500000), ('volumen', 2, 1000000), ('volumen', 3, 2000000);
  END IF;
END $$;

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '8')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 8;
