-- Esquema del MVP Carsystem 360 (docs/design/data-model.md).
-- Fechas en UTC ISO 8601; dinero en pesos enteros con IVA incluido.

CREATE TABLE IF NOT EXISTS meta (
  clave TEXT PRIMARY KEY,
  valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usuarios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  usuario TEXT NOT NULL UNIQUE,
  hash_contrasena TEXT NOT NULL,
  rol TEXT NOT NULL CHECK (rol IN ('asesor', 'gerencia')),
  correo TEXT,
  activo INTEGER NOT NULL DEFAULT 1,
  intentos_fallidos INTEGER NOT NULL DEFAULT 0,
  bloqueado_hasta TEXT,
  creado_en TEXT NOT NULL,
  actualizado_en TEXT NOT NULL
);

-- Enlaces de restablecimiento o invitación: solo se guarda el hash del token, de un solo uso y con vencimiento.
CREATE TABLE IF NOT EXISTS restablecimientos (
  token_hash TEXT PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios (id),
  motivo TEXT NOT NULL CHECK (motivo IN ('olvido', 'invitacion', 'gerencia')),
  creado_en TEXT NOT NULL,
  expira_en TEXT NOT NULL,
  usado_en TEXT
);
CREATE INDEX IF NOT EXISTS ix_restab_usuario ON restablecimientos (usuario_id, creado_en);

CREATE TABLE IF NOT EXISTS sesiones (
  token_hash TEXT PRIMARY KEY,
  usuario_id INTEGER NOT NULL REFERENCES usuarios (id),
  csrf TEXT NOT NULL,
  creada_en TEXT NOT NULL,
  expira_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS productos (
  sku TEXT PRIMARY KEY,
  producto TEXT NOT NULL,
  categoria TEXT NOT NULL,
  precio_cop INTEGER NOT NULL CHECK (precio_cop > 0),
  marca TEXT,
  referencia_fabricante TEXT,
  compatibilidad_texto TEXT,
  especificacion TEXT,
  garantia_meses INTEGER,
  proveedor TEXT,
  creado_en TEXT NOT NULL,
  actualizado_en TEXT NOT NULL,
  actualizado_por INTEGER REFERENCES usuarios (id)
);

CREATE TABLE IF NOT EXISTS compatibilidades (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sku TEXT NOT NULL REFERENCES productos (sku),
  marca TEXT NOT NULL DEFAULT '',
  linea TEXT NOT NULL DEFAULT '',
  anio_desde INTEGER,
  anio_hasta INTEGER,
  motor TEXT,
  nota TEXT,
  requiere_asesor INTEGER NOT NULL DEFAULT 0,
  CHECK (anio_desde IS NULL OR anio_hasta IS NULL OR anio_desde <= anio_hasta)
);
CREATE INDEX IF NOT EXISTS ix_compat_marca_linea ON compatibilidades (marca, linea);

CREATE TABLE IF NOT EXISTS existencias (
  sku TEXT PRIMARY KEY REFERENCES productos (sku),
  ubicacion TEXT,
  stock_minimo INTEGER NOT NULL CHECK (stock_minimo >= 0),
  tiempo_reposicion_dias INTEGER,
  costo_promedio_cop INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS movimientos_stock (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sku TEXT NOT NULL REFERENCES productos (sku),
  tipo TEXT NOT NULL CHECK (tipo IN ('saldo_inicial', 'entrada', 'salida_venta', 'ajuste')),
  cantidad INTEGER NOT NULL,
  cierre_id INTEGER REFERENCES cierres (id),
  usuario_id INTEGER REFERENCES usuarios (id),
  creado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_mov_sku ON movimientos_stock (sku);

CREATE VIEW IF NOT EXISTS saldo_actual AS
  SELECT sku, COALESCE(SUM(cantidad), 0) AS unidades FROM movimientos_stock GROUP BY sku;

CREATE TABLE IF NOT EXISTS clientes (
  cliente_id TEXT PRIMARY KEY,
  nombre TEXT NOT NULL,
  segmento TEXT NOT NULL CHECK (segmento IN ('Taller', 'Particular')),
  condicion_pago TEXT,
  correo TEXT,
  autoriza_datos TEXT NOT NULL DEFAULT 'No registrado',
  autoriza_datos_en TEXT,
  creado_en TEXT NOT NULL,
  actualizado_en TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_clientes_correo ON clientes (correo);

CREATE TABLE IF NOT EXISTS campanas (
  campana_id TEXT PRIMARY KEY,
  nombre TEXT NOT NULL,
  canal TEXT,
  tipo TEXT,
  fecha_inicio TEXT,
  fecha_fin TEXT,
  objetivo_declarado TEXT,
  inversion_cop INTEGER NOT NULL DEFAULT 0 CHECK (inversion_cop >= 0),
  contactos_registrados INTEGER,
  cotizaciones_con_origen INTEGER,
  ventas_con_origen INTEGER,
  valor_ventas_con_origen_cop INTEGER
);

CREATE TABLE IF NOT EXISTS solicitudes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cliente_id TEXT NOT NULL REFERENCES clientes (cliente_id),
  canal TEXT NOT NULL CHECK (canal IN ('WhatsApp', 'Mostrador', 'Teléfono', 'Instagram', 'Correo', 'Web')),
  origen TEXT,
  campana_id TEXT REFERENCES campanas (campana_id),
  estado TEXT NOT NULL CHECK (estado IN ('nueva', 'en_bandeja', 'precio_enviado', 'ganada', 'perdida')),
  automatica INTEGER NOT NULL DEFAULT 0,
  urgencia TEXT CHECK (urgencia IS NULL OR urgencia IN ('alta', 'media', 'baja')),
  borrador_ia TEXT,
  datos_faltantes TEXT,
  motivo_bandeja TEXT,
  mensaje_cliente TEXT,
  vehiculo_marca TEXT,
  vehiculo_linea TEXT,
  vehiculo_anio INTEGER,
  valor_cotizado INTEGER,
  vigencia_hasta TEXT,
  first_message_at TEXT NOT NULL,
  price_sent_at TEXT,
  envio_pendiente INTEGER NOT NULL DEFAULT 0,
  autoriza_seguimiento INTEGER NOT NULL DEFAULT 0,
  baja_seguimiento INTEGER NOT NULL DEFAULT 0,
  idempotency_key TEXT UNIQUE,
  creado_en TEXT NOT NULL,
  actualizado_en TEXT NOT NULL,
  actualizado_por INTEGER REFERENCES usuarios (id)
);
CREATE INDEX IF NOT EXISTS ix_sol_estado ON solicitudes (estado, first_message_at);
CREATE INDEX IF NOT EXISTS ix_sol_campana ON solicitudes (campana_id);

CREATE TABLE IF NOT EXISTS solicitud_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  solicitud_id INTEGER NOT NULL REFERENCES solicitudes (id),
  sku TEXT NOT NULL REFERENCES productos (sku),
  cantidad INTEGER NOT NULL CHECK (cantidad > 0),
  precio_unitario INTEGER,
  es_venta_cruzada INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_items_sol ON solicitud_items (solicitud_id);

CREATE TABLE IF NOT EXISTS cierres (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  solicitud_id INTEGER NOT NULL UNIQUE REFERENCES solicitudes (id),
  resultado TEXT NOT NULL CHECK (resultado IN ('ganada', 'perdida')),
  motivo TEXT,
  valor_cop INTEGER,
  usuario_id INTEGER NOT NULL REFERENCES usuarios (id),
  creado_en TEXT NOT NULL,
  CHECK (resultado <> 'perdida' OR motivo IN ('Precio', 'Compró a competidor', 'Respuesta tardía', 'Sin seguimiento', 'Sin disponibilidad')),
  CHECK (resultado <> 'ganada' OR valor_cop > 0)
);

CREATE TABLE IF NOT EXISTS recordatorios (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  solicitud_id INTEGER NOT NULL REFERENCES solicitudes (id),
  numero INTEGER NOT NULL CHECK (numero IN (1, 2)),
  version_ab TEXT NOT NULL CHECK (version_ab IN ('A', 'B')),
  programado_para TEXT NOT NULL,
  enviado_en TEXT,
  cancelado INTEGER NOT NULL DEFAULT 0,
  recuperada INTEGER NOT NULL DEFAULT 0,
  UNIQUE (solicitud_id, numero)
);
CREATE INDEX IF NOT EXISTS ix_rec_programado ON recordatorios (programado_para);

CREATE TABLE IF NOT EXISTS reglas_precio (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  tipo TEXT NOT NULL CHECK (tipo IN ('segmento', 'oferta')),
  segmento TEXT CHECK (segmento IS NULL OR segmento IN ('Taller', 'Particular')),
  sku TEXT REFERENCES productos (sku),
  porcentaje REAL NOT NULL CHECK (porcentaje >= 0 AND porcentaje <= 100),
  vigente_desde TEXT,
  vigente_hasta TEXT,
  activo INTEGER NOT NULL DEFAULT 1,
  creado_en TEXT NOT NULL,
  actualizado_en TEXT NOT NULL,
  actualizado_por INTEGER REFERENCES usuarios (id)
);

CREATE TABLE IF NOT EXISTS conocimiento (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pregunta TEXT NOT NULL,
  respuesta TEXT NOT NULL,
  activo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS auditoria (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  usuario_id INTEGER REFERENCES usuarios (id),
  accion TEXT NOT NULL,
  tabla TEXT NOT NULL,
  registro_id TEXT,
  antes TEXT,
  despues TEXT,
  creado_en TEXT NOT NULL
);

-- La auditoría solo admite inserciones (SR-09).
CREATE TRIGGER IF NOT EXISTS auditoria_sin_update BEFORE UPDATE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria es de solo inserción'); END;
CREATE TRIGGER IF NOT EXISTS auditoria_sin_delete BEFORE DELETE ON auditoria
BEGIN SELECT RAISE(ABORT, 'auditoria es de solo inserción'); END;

-- Histórico jul–sep 2026 (solo lectura, líneas base). Sin nombres ni teléfonos.
CREATE TABLE IF NOT EXISTS hist_cotizaciones (
  cotizacion_id TEXT PRIMARY KEY, fecha TEXT, cliente_id TEXT, sku TEXT, cantidad INTEGER,
  canal TEXT, horas_respuesta REAL, estado TEXT, motivo_perdida TEXT
);
CREATE TABLE IF NOT EXISTS hist_ventas (
  venta_id TEXT PRIMARY KEY, cotizacion_id TEXT, fecha TEXT, cliente_id TEXT, sku TEXT,
  cantidad INTEGER, valor_cop INTEGER
);
CREATE TABLE IF NOT EXISTS hist_interacciones (
  interaccion_id TEXT PRIMARY KEY, fecha TEXT, hora_entrada TEXT, canal TEXT, cliente_id TEXT,
  origen_contacto TEXT, campana_id TEXT, asesor_id TEXT, motivo TEXT, cotizacion_id TEXT,
  sku_consultado TEXT, minutos_primera_respuesta REAL, minutos_envio_precio REAL, resultado TEXT
);
CREATE TABLE IF NOT EXISTS hist_pqr (
  pqr_id TEXT PRIMARY KEY, fecha TEXT, cliente_id TEXT, venta_id TEXT, cotizacion_id TEXT,
  sku TEXT, tipo TEXT, canal TEXT, descripcion TEXT, estado TEXT, dias_resolucion INTEGER,
  responsable TEXT
);
CREATE TABLE IF NOT EXISTS hist_publicaciones (
  post_id TEXT PRIMARY KEY, fecha TEXT, red TEXT, formato TEXT, tema TEXT, campana_id TEXT,
  pagada TEXT, alcance INTEGER, interacciones INTEGER, clics_enlace INTEGER, mensajes_directos INTEGER
);
