-- v14 sobre v13: pedido web (TASK-PEDIDO-01) y vista de existencias disponibles (docs/design/pedido-web.md §5).
-- Va después de la v8 (marketing), la v9 (productos), la v10 (PQR), la v11 (proveedores y festivos), la v12 (equipo y proceso) y la v13 (diagnóstico): con la base en 14, preparar_base ya no las aplicaría. MIGRACIONES las aplica en ese orden.
-- Solo agrega; nunca renombra ni borra nada. Idempotente: se puede aplicar varias veces.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.
-- pedidos guarda teléfono y dirección (Ley 1581): NO lleva el trigger fn_auditar, que copia la fila completa
-- a una tabla que no se puede borrar. Los eventos se registran con registrar_evento, sin datos personales.

SET search_path TO carsystem, pg_temp;

CREATE TABLE IF NOT EXISTS pedidos (
  solicitud_id bigint PRIMARY KEY REFERENCES solicitudes (solicitud_id),
  entrega text NOT NULL CHECK (entrega IN ('recoger', 'domicilio')),
  telefono text CHECK (telefono ~ '^(3[0-9]{9}|60[0-9]{8})$'),
  municipio text CHECK (municipio IN ('Medellín', 'Bello', 'Itagüí', 'Envigado', 'Sabaneta')),
  direccion text CHECK (char_length(direccion) <= 160),
  notas text CHECK (char_length(notas) <= 300),
  total_cop integer NOT NULL CHECK (total_cop > 0),
  -- SKU → nombre de cada producto al hacer el pedido (BR-21). No es un dato personal: no se borra con los de entrega.
  nombres_productos jsonb NOT NULL CHECK (jsonb_typeof(nombres_productos) = 'object' AND nombres_productos <> '{}'),
  autoriza_datos_en timestamptz NOT NULL,
  creado_en timestamptz NOT NULL DEFAULT now(),
  reservado_hasta timestamptz NOT NULL,
  confirmado_en timestamptz,
  confirmado_por bigint REFERENCES usuarios (usuario_id),
  datos_borrados_en timestamptz,
  -- Un CHECK pasa si su expresión es NULL: cada término es booleano no nulo (IS [NOT] NULL), así que faltar falla.
  CONSTRAINT pedidos_telefono_requerido CHECK (datos_borrados_en IS NOT NULL OR telefono IS NOT NULL),
  CONSTRAINT pedidos_domicilio_requerido CHECK (datos_borrados_en IS NOT NULL OR entrega <> 'domicilio'
    OR (municipio IS NOT NULL AND COALESCE(btrim(direccion), '') <> '')),
  -- Un pedido marcado como borrado no conserva ningún dato personal.
  CONSTRAINT pedidos_borrado_sin_datos CHECK (datos_borrados_en IS NULL
    OR (telefono IS NULL AND municipio IS NULL AND direccion IS NULL AND notas IS NULL)),
  CONSTRAINT pedidos_confirmacion_completa CHECK ((confirmado_en IS NULL) = (confirmado_por IS NULL))
);

ALTER TABLE pedidos ENABLE ROW LEVEL SECURITY;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'carsystem' AND tablename = 'pedidos' AND policyname = 'api') THEN
    CREATE POLICY api ON carsystem.pedidos TO carsystem_api USING (true) WITH CHECK (true);
  END IF;
END $$;
GRANT SELECT, INSERT, UPDATE ON pedidos TO carsystem_api;

CREATE OR REPLACE VIEW disponible_actual WITH (security_invoker = 'true') AS
SELECT s.sku, s.saldo, COALESCE(r.reservado, 0)::integer AS reservado,
       GREATEST(s.saldo - COALESCE(r.reservado, 0), 0)::integer AS disponible
FROM saldo_actual s
LEFT JOIN (SELECT i.sku, SUM(i.cantidad) AS reservado
           FROM pedidos p JOIN solicitudes q ON q.solicitud_id = p.solicitud_id
           JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id
           WHERE q.estado = 'precio_enviado' AND (p.confirmado_en IS NOT NULL OR p.reservado_hasta > now())
           GROUP BY i.sku) r ON r.sku = s.sku;
GRANT SELECT ON disponible_actual TO carsystem_api;

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '14')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 14;
