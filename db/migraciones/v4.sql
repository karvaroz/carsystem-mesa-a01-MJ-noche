-- v4 sobre el modelo carsystem v3 (ADR-006): lo que la aplicación y el agente de WhatsApp necesitan y v3 no tiene.
-- Solo agrega; nunca renombra ni borra nada de v3. Idempotente: se puede aplicar varias veces.
-- Convenciones de v3: llaves <tabla>_id, boolean, timestamptz, RLS con política "api" para carsystem_api.
-- La ejecuta el dueño de las tablas (python -m app.db.cargar), no la API.

SET search_path TO carsystem, pg_temp;

-- Personal: correo para invitaciones y restablecimiento de contraseña.
ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS correo text
  CONSTRAINT usuarios_correo_valido CHECK (correo IS NULL OR (char_length(correo) <= 254 AND correo ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'));
CREATE UNIQUE INDEX IF NOT EXISTS usuarios_correo ON usuarios (lower(correo)) WHERE correo IS NOT NULL;

-- Sesiones: token CSRF de doble envío.
ALTER TABLE sesiones ADD COLUMN IF NOT EXISTS csrf text;

-- Enlaces de restablecimiento o invitación: solo el hash del token, de un solo uso y con vencimiento.
CREATE TABLE IF NOT EXISTS restablecimientos (
  token_hash text PRIMARY KEY,
  usuario_id bigint NOT NULL REFERENCES usuarios (usuario_id),
  motivo text NOT NULL CHECK (motivo IN ('olvido', 'invitacion', 'gerencia')),
  creado_en timestamptz NOT NULL DEFAULT now(),
  expira_en timestamptz NOT NULL,
  usado_en timestamptz,
  CHECK (expira_en > creado_en)
);
CREATE INDEX IF NOT EXISTS restablecimientos_usuario ON restablecimientos (usuario_id, creado_en);

-- Campañas: cifras del expediente que el tablero usa para ROAS y embudo (campanas.csv).
ALTER TABLE campanas ADD COLUMN IF NOT EXISTS contactos_registrados integer;
ALTER TABLE campanas ADD COLUMN IF NOT EXISTS cotizaciones_con_origen integer;
ALTER TABLE campanas ADD COLUMN IF NOT EXISTS ventas_con_origen integer;
ALTER TABLE campanas ADD COLUMN IF NOT EXISTS valor_ventas_con_origen_cop bigint;

-- Agente de WhatsApp: vendedores con asignación por turnos.
CREATE TABLE IF NOT EXISTS vendedores (
  vendedor_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  nombre text NOT NULL CHECK (char_length(nombre) <= 120),
  correo text NOT NULL UNIQUE CHECK (char_length(correo) <= 254 AND correo ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
  activo boolean NOT NULL DEFAULT true,
  ultima_asignacion timestamptz,
  creado_en timestamptz NOT NULL DEFAULT now()
);

-- Solicitudes: datos de la bandeja y del agente.
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS origen text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS motivo_bandeja text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS datos_faltantes text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS actualizado_por bigint REFERENCES usuarios (usuario_id);
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS codigo text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS wa_id text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS vendedor_id bigint REFERENCES vendedores (vendedor_id);
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS compra_solicitada_en timestamptz;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS vendedor_avisado_en timestamptz;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS resumen_ia text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS objeciones_ia text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS cambios_chat text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS montos_oficiales text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS pct_oficiales text;
ALTER TABLE solicitudes ADD COLUMN IF NOT EXISTS estado_conversacion text NOT NULL DEFAULT 'sin_whatsapp'
  CONSTRAINT solicitudes_estado_conversacion_check
  CHECK (estado_conversacion IN ('sin_whatsapp', 'abierta', 'confirmando', 'compra_confirmada'));
CREATE UNIQUE INDEX IF NOT EXISTS solicitudes_codigo ON solicitudes (codigo) WHERE codigo IS NOT NULL;
CREATE INDEX IF NOT EXISTS solicitudes_wa ON solicitudes (wa_id) WHERE wa_id IS NOT NULL;

ALTER TABLE solicitud_items ADD COLUMN IF NOT EXISTS origen text NOT NULL DEFAULT 'web'
  CONSTRAINT solicitud_items_origen_check CHECK (origen IN ('web', 'agente'));
ALTER TABLE solicitud_items ADD COLUMN IF NOT EXISTS regla text;

-- Recordatorios cancelados por baja o por cierre.
ALTER TABLE recordatorios ADD COLUMN IF NOT EXISTS cancelado boolean NOT NULL DEFAULT false;

-- Conversación de WhatsApp.
CREATE TABLE IF NOT EXISTS mensajes_whatsapp (
  mensaje_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  solicitud_id bigint NOT NULL REFERENCES solicitudes (solicitud_id),
  wa_id text NOT NULL,
  rol text NOT NULL CHECK (rol IN ('cliente', 'agente')),
  mensaje_meta_id text,
  respuesta_a text,
  texto text NOT NULL CHECK (char_length(texto) <= 4000),
  requiere_revision boolean NOT NULL DEFAULT false,
  creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS mensajes_whatsapp_solicitud ON mensajes_whatsapp (solicitud_id, creado_en);
CREATE UNIQUE INDEX IF NOT EXISTS mensajes_whatsapp_meta ON mensajes_whatsapp (mensaje_meta_id) WHERE mensaje_meta_id IS NOT NULL;

-- Seguridad de las tablas nuevas, igual que v3: RLS con política para la API y auditoría por trigger.
ALTER TABLE restablecimientos ENABLE ROW LEVEL SECURITY;
ALTER TABLE vendedores ENABLE ROW LEVEL SECURITY;
ALTER TABLE mensajes_whatsapp ENABLE ROW LEVEL SECURITY;
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['restablecimientos', 'vendedores', 'mensajes_whatsapp'] LOOP
    IF NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'carsystem' AND tablename = t AND policyname = 'api') THEN
      EXECUTE format('CREATE POLICY api ON carsystem.%I TO carsystem_api USING (true) WITH CHECK (true)', t);
    END IF;
  END LOOP;
END $$;
DROP TRIGGER IF EXISTS auditar ON vendedores;
CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON vendedores FOR EACH ROW EXECUTE FUNCTION fn_auditar('vendedor_id');

-- Permisos de la API: los de v3 más lo nuevo. La auditoría de eventos sin fila (inicio de sesión, bloqueo, envío
-- de enlaces) la inserta la API; el trigger fn_auditoria_inmutable impide modificarla o borrarla.
GRANT INSERT ON auditoria TO carsystem_api;
GRANT SELECT, INSERT, UPDATE ON restablecimientos, vendedores, mensajes_whatsapp TO carsystem_api;
-- El agente quita productos del carrito de una cotización abierta (app/agente/servicio.py, modificar_carrito).
GRANT DELETE ON solicitud_items TO carsystem_api;

INSERT INTO meta (clave, valor) VALUES ('version_esquema', '4')
  ON CONFLICT (clave) DO UPDATE SET valor = EXCLUDED.valor WHERE meta.valor::int < 4;
