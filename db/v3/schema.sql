--
-- PostgreSQL database dump
--


-- Dumped from database version 17.12
-- Dumped by pg_dump version 17.12 (Debian 17.12-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: carsystem; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA carsystem;


--
-- Name: en_horario_atencion(timestamp with time zone); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.en_horario_atencion(ts timestamp with time zone) RETURNS boolean
    LANGUAGE sql STABLE
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
  SELECT CASE
    WHEN EXISTS (SELECT 1 FROM festivos f WHERE f.fecha = (ts AT TIME ZONE 'America/Bogota')::DATE) THEN false
    WHEN EXTRACT(ISODOW FROM ts AT TIME ZONE 'America/Bogota') = 7 THEN false
    WHEN EXTRACT(ISODOW FROM ts AT TIME ZONE 'America/Bogota') = 6
      THEN (ts AT TIME ZONE 'America/Bogota')::TIME >= '07:30' AND (ts AT TIME ZONE 'America/Bogota')::TIME < '13:00'
    ELSE (ts AT TIME ZONE 'America/Bogota')::TIME >= '07:30' AND (ts AT TIME ZONE 'America/Bogota')::TIME < '18:00'
  END
$$;


--
-- Name: fn_auditar(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_auditar() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
DECLARE
  fila JSONB := COALESCE(to_jsonb(NEW), to_jsonb(OLD));
BEGIN
  INSERT INTO auditoria (usuario_id, accion, tabla, registro_id, antes, despues)
  VALUES (
    NULLIF(current_setting('carsystem.usuario_id', true), '')::BIGINT,
    TG_OP, TG_TABLE_NAME, fila ->> TG_ARGV[0],
    CASE WHEN TG_OP <> 'INSERT' THEN to_jsonb(OLD) - 'hash_contrasena' END,
    CASE WHEN TG_OP <> 'DELETE' THEN to_jsonb(NEW) - 'hash_contrasena' END
  );
  RETURN COALESCE(NEW, OLD);
END $$;


--
-- Name: fn_auditoria_inmutable(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_auditoria_inmutable() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
BEGIN
  RAISE EXCEPTION 'auditoria es de solo inserción';
END $$;


--
-- Name: fn_precio_no_bajo_costo(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_precio_no_bajo_costo() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
DECLARE
  v_precio INTEGER;
  v_minimo INTEGER := precio_minimo(NEW.sku);
BEGIN
  -- En instrucciones separadas: plpgsql falla si lee una columna que la tabla del trigger no tiene.
  IF TG_TABLE_NAME = 'productos' THEN
    v_precio := NEW.precio_cop;
  ELSE
    v_precio := NEW.precio_unitario;
  END IF;
  IF v_precio IS NOT NULL AND v_minimo IS NOT NULL AND v_precio < v_minimo THEN
    RAISE EXCEPTION 'precio de % por debajo del mínimo permitido (% < %)', NEW.sku, v_precio, v_minimo
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;


--
-- Name: fn_recordatorio_autorizado(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_recordatorio_autorizado() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
DECLARE
  s solicitudes%ROWTYPE;
BEGIN
  IF TG_OP = 'UPDATE' AND NOT (NEW.enviado_en IS NOT NULL AND OLD.enviado_en IS NULL) THEN
    RETURN NEW;
  END IF;
  SELECT * INTO s FROM solicitudes WHERE solicitud_id = NEW.solicitud_id;
  IF NOT s.autoriza_seguimiento THEN
    RAISE EXCEPTION 'la solicitud % no autorizó el seguimiento', NEW.solicitud_id USING ERRCODE = 'check_violation';
  END IF;
  IF s.baja_seguimiento_en IS NOT NULL THEN
    RAISE EXCEPTION 'el cliente de la solicitud % se dio de baja del seguimiento', NEW.solicitud_id USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;


--
-- Name: fn_reloj_solicitudes(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_reloj_solicitudes() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
DECLARE
  margen CONSTANT INTERVAL := INTERVAL '5 minutes';
  ahora TIMESTAMPTZ := clock_timestamp();
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF NEW.first_message_at IS DISTINCT FROM OLD.first_message_at THEN
      RAISE EXCEPTION 'la hora de llegada de la solicitud no se puede cambiar' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.first_reply_at IS NOT NULL AND NEW.first_reply_at IS DISTINCT FROM OLD.first_reply_at THEN
      RAISE EXCEPTION 'la hora de la primera respuesta ya quedó registrada y no se puede cambiar' USING ERRCODE = 'check_violation';
    END IF;
    IF OLD.price_sent_at IS NOT NULL AND NEW.price_sent_at IS DISTINCT FROM OLD.price_sent_at THEN
      RAISE EXCEPTION 'la hora de envío del precio ya quedó registrada y no se puede cambiar' USING ERRCODE = 'check_violation';
    END IF;
  ELSIF abs(EXTRACT(EPOCH FROM NEW.first_message_at - ahora)) > EXTRACT(EPOCH FROM margen) THEN
    RAISE EXCEPTION 'la hora de llegada debe ser la actual (se recibió %)', NEW.first_message_at USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.first_reply_at IS NOT NULL AND (TG_OP = 'INSERT' OR OLD.first_reply_at IS NULL)
     AND abs(EXTRACT(EPOCH FROM NEW.first_reply_at - ahora)) > EXTRACT(EPOCH FROM margen) THEN
    RAISE EXCEPTION 'la hora de la primera respuesta debe ser la actual (se recibió %)', NEW.first_reply_at USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.price_sent_at IS NOT NULL AND (TG_OP = 'INSERT' OR OLD.price_sent_at IS NULL)
     AND abs(EXTRACT(EPOCH FROM NEW.price_sent_at - ahora)) > EXTRACT(EPOCH FROM margen) THEN
    RAISE EXCEPTION 'la hora de envío del precio debe ser la actual (se recibió %)', NEW.price_sent_at USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;


--
-- Name: fn_saldo_no_negativo(); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.fn_saldo_no_negativo() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
DECLARE
  saldo INTEGER;
BEGIN
  PERFORM 1 FROM existencias WHERE sku = NEW.sku FOR UPDATE;
  SELECT COALESCE(SUM(cantidad), 0) + NEW.cantidad INTO saldo FROM movimientos_stock WHERE sku = NEW.sku;
  IF saldo < 0 THEN
    RAISE EXCEPTION 'saldo insuficiente para % (quedaría en %)', NEW.sku, saldo USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$;


--
-- Name: precio_minimo(text); Type: FUNCTION; Schema: carsystem; Owner: -
--

CREATE FUNCTION carsystem.precio_minimo(p_sku text) RETURNS integer
    LANGUAGE sql STABLE
    SET search_path TO 'carsystem', 'pg_temp'
    AS $$
  SELECT CEIL(e.costo_promedio_cop * (1 + COALESCE((
           SELECT r.porcentaje FROM reglas_precio r
           WHERE r.tipo = 'margen_minimo' AND r.activo
             AND r.vigente_desde <= now() AND (r.vigente_hasta IS NULL OR r.vigente_hasta > now())
           ORDER BY r.vigente_desde DESC LIMIT 1), 0) / 100))::INTEGER
  FROM existencias e WHERE e.sku = p_sku
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: campanas; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.campanas (
    campana_id text NOT NULL,
    codigo_enlace text,
    nombre text NOT NULL,
    canal text NOT NULL,
    tipo text NOT NULL,
    fecha_inicio date NOT NULL,
    fecha_fin date NOT NULL,
    objetivo_declarado text,
    inversion_cop integer DEFAULT 0 NOT NULL,
    alcance integer,
    interacciones integer,
    clics integer,
    mensajes_recibidos_plataforma integer,
    nota_medicion text,
    CONSTRAINT campanas_check CHECK ((fecha_inicio <= fecha_fin)),
    CONSTRAINT campanas_inversion_cop_check CHECK ((inversion_cop >= 0)),
    CONSTRAINT campanas_tipo_check CHECK ((tipo = ANY (ARRAY['Pauta'::text, 'Orgánico'::text, 'Difusión'::text, 'Perfil local'::text])))
);


--
-- Name: clientes; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.clientes (
    cliente_id text NOT NULL,
    nombre text NOT NULL,
    segmento text NOT NULL,
    canal_preferido text,
    ciudad text,
    zona text,
    fecha_registro date,
    vehiculo_marca text,
    vehiculo_linea text,
    vehiculo_anio smallint,
    especialidad text,
    condicion_pago text NOT NULL,
    dias_credito smallint DEFAULT 0 NOT NULL,
    correo text,
    autoriza_datos boolean,
    autoriza_datos_en timestamp with time zone,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT clientes_canal_preferido_check CHECK ((canal_preferido = ANY (ARRAY['WhatsApp'::text, 'Teléfono'::text, 'Mostrador'::text, 'Instagram'::text, 'Facebook'::text, 'Correo'::text, 'Google'::text, 'Web'::text]))),
    CONSTRAINT clientes_check CHECK (((condicion_pago = 'Crédito'::text) = (dias_credito > 0))),
    CONSTRAINT clientes_cliente_id_check CHECK ((cliente_id ~ '^C[0-9]{3}$'::text)),
    CONSTRAINT clientes_condicion_pago_check CHECK ((condicion_pago = ANY (ARRAY['Contado'::text, 'Crédito'::text]))),
    CONSTRAINT clientes_dias_credito_check CHECK ((dias_credito >= 0)),
    CONSTRAINT clientes_segmento_check CHECK ((segmento = ANY (ARRAY['Taller'::text, 'Particular'::text]))),
    CONSTRAINT clientes_vehiculo_anio_check CHECK (((vehiculo_anio >= 1950) AND (vehiculo_anio <= 2100))),
    CONSTRAINT correo_valido CHECK (((correo IS NULL) OR ((char_length(correo) <= 254) AND (correo ~ '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'::text)))),
    CONSTRAINT nombre_largo CHECK ((char_length(nombre) <= 120))
);


--
-- Name: hist_cotizaciones; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.hist_cotizaciones (
    cotizacion_id text NOT NULL,
    fecha date NOT NULL,
    cliente_id text NOT NULL,
    sku text NOT NULL,
    cantidad integer NOT NULL,
    canal text NOT NULL,
    horas_respuesta numeric(4,1) NOT NULL,
    estado text NOT NULL,
    motivo_perdida text,
    campana_id text,
    origen_contacto text,
    first_message_at timestamp with time zone,
    first_reply_at timestamp with time zone,
    price_sent_at timestamp with time zone,
    CONSTRAINT hist_cotizaciones_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT hist_cotizaciones_check CHECK (((estado = 'Perdida'::text) = (motivo_perdida IS NOT NULL))),
    CONSTRAINT hist_cotizaciones_cotizacion_id_check CHECK ((cotizacion_id ~ '^Q[0-9]{3}$'::text)),
    CONSTRAINT hist_cotizaciones_estado_check CHECK ((estado = ANY (ARRAY['Ganada'::text, 'Perdida'::text]))),
    CONSTRAINT hist_cotizaciones_motivo_perdida_check CHECK ((motivo_perdida = ANY (ARRAY['Precio'::text, 'Compró a competidor'::text, 'Respuesta tardía'::text, 'Sin disponibilidad'::text, 'Sin seguimiento'::text, 'No registrado'::text])))
);


--
-- Name: hist_interacciones; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.hist_interacciones (
    interaccion_id text NOT NULL,
    fecha date NOT NULL,
    hora_entrada time without time zone NOT NULL,
    entrada_at timestamp with time zone NOT NULL,
    canal text NOT NULL,
    cliente_id text,
    origen_contacto text NOT NULL,
    campana_id text,
    asesor_id text,
    motivo text NOT NULL,
    cotizacion_id text,
    sku_consultado text,
    minutos_primera_respuesta integer,
    minutos_envio_precio integer,
    resultado text NOT NULL,
    pqr_id text,
    resultado_grupo text GENERATED ALWAYS AS (
CASE
    WHEN (resultado = 'Cotización registrada'::text) THEN 'Cotizó'::text
    WHEN (resultado = ANY (ARRAY['Respondida sin cotización'::text, 'Sin disponibilidad informada'::text])) THEN 'Respondió sin cotizar'::text
    WHEN (resultado = ANY (ARRAY['Precio informado sin registro'::text, 'Precio informado verbalmente'::text])) THEN 'Dio precio sin registro'::text
    WHEN (resultado = 'Derivada a WhatsApp'::text) THEN 'Derivó a WhatsApp'::text
    WHEN (resultado = ANY (ARRAY['Informado'::text, 'Informado tras llamar a bodega'::text])) THEN 'Informó estado'::text
    WHEN (resultado = ANY (ARRAY['Sin respuesta registrada'::text, 'Llamada no contestada'::text])) THEN 'Sin respuesta'::text
    WHEN (resultado ~~ 'Registrada como PQR-%'::text) THEN 'PQR'::text
    WHEN (resultado = ANY (ARRAY['Cliente satisfecho'::text, 'Sin respuesta del cliente'::text])) THEN 'Postventa'::text
    ELSE 'Otro'::text
END) STORED,
    CONSTRAINT hist_interacciones_interaccion_id_check CHECK ((interaccion_id ~ '^I[0-9]{4}$'::text))
);


--
-- Name: solicitudes; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.solicitudes (
    solicitud_id bigint NOT NULL,
    cliente_id text NOT NULL,
    canal text NOT NULL,
    campana_id text,
    asesor_id bigint,
    estado text DEFAULT 'nueva'::text NOT NULL,
    mensaje_cliente text,
    vehiculo_marca text,
    vehiculo_linea text,
    vehiculo_anio smallint,
    urgencia text,
    borrador_ia text,
    valor_cotizado integer,
    vigencia_hasta timestamp with time zone,
    first_message_at timestamp with time zone DEFAULT now() NOT NULL,
    first_reply_at timestamp with time zone,
    price_sent_at timestamp with time zone,
    envio_pendiente boolean DEFAULT false NOT NULL,
    respuesta_automatica boolean DEFAULT false NOT NULL,
    autoriza_datos boolean NOT NULL,
    autoriza_seguimiento boolean DEFAULT false NOT NULL,
    baja_seguimiento_en timestamp with time zone,
    version_ab character(1),
    idempotency_key text,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT borrador_ia_largo CHECK ((char_length(borrador_ia) <= 4000)),
    CONSTRAINT idempotency_key_largo CHECK ((char_length(idempotency_key) <= 100)),
    CONSTRAINT mensaje_cliente_largo CHECK ((char_length(mensaje_cliente) <= 2000)),
    CONSTRAINT solicitudes_autoriza_datos_check CHECK (autoriza_datos),
    CONSTRAINT solicitudes_canal_check CHECK ((canal = ANY (ARRAY['WhatsApp'::text, 'Teléfono'::text, 'Mostrador'::text, 'Instagram'::text, 'Facebook'::text, 'Correo'::text, 'Web'::text]))),
    CONSTRAINT solicitudes_check CHECK (((first_reply_at IS NULL) OR (first_reply_at >= first_message_at))),
    CONSTRAINT solicitudes_check1 CHECK (((price_sent_at IS NULL) OR (price_sent_at >= first_message_at))),
    CONSTRAINT solicitudes_check2 CHECK (((estado <> ALL (ARRAY['precio_enviado'::text, 'ganada'::text])) OR ((price_sent_at IS NOT NULL) AND (valor_cotizado IS NOT NULL)))),
    CONSTRAINT solicitudes_estado_check CHECK ((estado = ANY (ARRAY['nueva'::text, 'en_bandeja'::text, 'precio_enviado'::text, 'ganada'::text, 'perdida'::text]))),
    CONSTRAINT solicitudes_urgencia_check CHECK ((urgencia = ANY (ARRAY['alta'::text, 'media'::text, 'baja'::text]))),
    CONSTRAINT solicitudes_valor_cotizado_check CHECK ((valor_cotizado > 0)),
    CONSTRAINT solicitudes_vehiculo_anio_check CHECK (((vehiculo_anio >= 1950) AND (vehiculo_anio <= 2100))),
    CONSTRAINT solicitudes_version_ab_check CHECK ((version_ab = ANY (ARRAY['A'::bpchar, 'B'::bpchar]))),
    CONSTRAINT vehiculo_largo CHECK (((char_length(vehiculo_marca) <= 60) AND (char_length(vehiculo_linea) <= 60)))
);


--
-- Name: v_clientes; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_clientes WITH (security_invoker='true') AS
 SELECT c.cliente_id,
    c.nombre,
    c.segmento,
    c.canal_preferido,
    c.ciudad,
    c.zona,
    c.fecha_registro,
    c.vehiculo_marca,
    c.vehiculo_linea,
    c.vehiculo_anio,
    c.especialidad,
    c.condicion_pago,
    c.dias_credito,
    c.correo,
    c.autoriza_datos,
    c.autoriza_datos_en,
    c.creado_en,
    a.primer_contacto
   FROM (carsystem.clientes c
     LEFT JOIN ( SELECT x.cliente_id,
            min(x.fecha) AS primer_contacto
           FROM ( SELECT hist_interacciones.cliente_id,
                    hist_interacciones.fecha
                   FROM carsystem.hist_interacciones
                  WHERE (hist_interacciones.cliente_id IS NOT NULL)
                UNION ALL
                 SELECT hist_cotizaciones.cliente_id,
                    hist_cotizaciones.fecha
                   FROM carsystem.hist_cotizaciones
                UNION ALL
                 SELECT solicitudes.cliente_id,
                    ((solicitudes.first_message_at AT TIME ZONE 'America/Bogota'::text))::date AS timezone
                   FROM carsystem.solicitudes) x
          GROUP BY x.cliente_id) a ON ((a.cliente_id = c.cliente_id)));


--
-- Name: empleados; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.empleados (
    empleado_id text NOT NULL,
    nombre text NOT NULL,
    cargo text NOT NULL,
    area text NOT NULL,
    desde smallint,
    reporta_a text,
    externo boolean DEFAULT false NOT NULL,
    horas_semana smallint,
    CONSTRAINT empleados_area_check CHECK ((area = ANY (ARRAY['Gerencia'::text, 'Comercial'::text, 'Operaciones'::text, 'Administración'::text, 'Mercadeo'::text]))),
    CONSTRAINT empleados_empleado_id_check CHECK ((empleado_id ~ '^E[0-9]{2}$'::text)),
    CONSTRAINT empleados_horas_semana_check CHECK (((horas_semana >= 1) AND (horas_semana <= 60)))
);


--
-- Name: festivos; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.festivos (
    fecha date NOT NULL,
    nombre text NOT NULL
);


--
-- Name: compatibilidades; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.compatibilidades (
    compatibilidad_id integer NOT NULL,
    sku text NOT NULL,
    marca_vehiculo text,
    linea text,
    anio_desde smallint,
    anio_hasta smallint,
    motor text,
    nota text,
    requiere_asesor boolean DEFAULT false NOT NULL,
    CONSTRAINT compatibilidades_check CHECK (((anio_desde IS NULL) OR (anio_hasta IS NULL) OR (anio_desde <= anio_hasta))),
    CONSTRAINT compatibilidades_check1 CHECK (((marca_vehiculo IS NOT NULL) OR requiere_asesor))
);


--
-- Name: existencias; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.existencias (
    sku text NOT NULL,
    ubicacion text NOT NULL,
    stock_minimo integer NOT NULL,
    tiempo_reposicion_dias smallint NOT NULL,
    costo_promedio_cop integer NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_por bigint,
    CONSTRAINT existencias_costo_promedio_cop_check CHECK ((costo_promedio_cop > 0)),
    CONSTRAINT existencias_stock_minimo_check CHECK ((stock_minimo >= 0)),
    CONSTRAINT existencias_tiempo_reposicion_dias_check CHECK ((tiempo_reposicion_dias > 0))
);


--
-- Name: productos; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.productos (
    sku text NOT NULL,
    nombre text NOT NULL,
    categoria text NOT NULL,
    precio_cop integer NOT NULL,
    marca text NOT NULL,
    referencia_fabricante text NOT NULL,
    compatibilidad_texto text NOT NULL,
    especificacion text,
    garantia_meses smallint NOT NULL,
    proveedor_id integer NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_por bigint,
    CONSTRAINT productos_categoria_check CHECK ((categoria = ANY (ARRAY['Frenos'::text, 'Motor'::text, 'Suspensión'::text, 'Eléctrico'::text, 'Refrigeración'::text, 'Filtros'::text]))),
    CONSTRAINT productos_garantia_meses_check CHECK ((garantia_meses >= 0)),
    CONSTRAINT productos_precio_cop_check CHECK ((precio_cop > 0)),
    CONSTRAINT productos_sku_check CHECK ((sku ~ '^[A-Z]{2}-[0-9]{3}$'::text))
);


--
-- Name: proveedores; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.proveedores (
    proveedor_id integer NOT NULL,
    nombre text NOT NULL
);


--
-- Name: conteos_inventario; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.conteos_inventario (
    conteo_id integer NOT NULL,
    sku text NOT NULL,
    fecha_conteo date NOT NULL,
    stock_registrado integer NOT NULL,
    stock_fisico integer NOT NULL,
    diferencia integer GENERATED ALWAYS AS ((stock_fisico - stock_registrado)) STORED,
    ultima_actualizacion_hoja date,
    registrado_por bigint,
    nota text,
    CONSTRAINT conteos_inventario_stock_fisico_check CHECK ((stock_fisico >= 0)),
    CONSTRAINT conteos_inventario_stock_registrado_check CHECK ((stock_registrado >= 0))
);


--
-- Name: cierres; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.cierres (
    cierre_id bigint NOT NULL,
    solicitud_id bigint NOT NULL,
    resultado text NOT NULL,
    motivo text,
    valor_cop integer,
    usuario_id bigint NOT NULL,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT cierres_check CHECK ((((resultado = 'perdida'::text) AND (motivo IS NOT NULL) AND (valor_cop IS NULL)) OR ((resultado = 'ganada'::text) AND (motivo IS NULL) AND (valor_cop > 0)))),
    CONSTRAINT cierres_motivo_check CHECK ((motivo = ANY (ARRAY['Precio'::text, 'Compró a competidor'::text, 'Respuesta tardía'::text, 'Sin disponibilidad'::text, 'Sin seguimiento'::text]))),
    CONSTRAINT cierres_resultado_check CHECK ((resultado = ANY (ARRAY['ganada'::text, 'perdida'::text])))
);


--
-- Name: hist_ventas; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.hist_ventas (
    venta_id text NOT NULL,
    cotizacion_id text NOT NULL,
    fecha date NOT NULL,
    cliente_id text NOT NULL,
    sku text NOT NULL,
    cantidad integer NOT NULL,
    valor_cop integer NOT NULL,
    CONSTRAINT hist_ventas_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT hist_ventas_valor_cop_check CHECK ((valor_cop > 0)),
    CONSTRAINT hist_ventas_venta_id_check CHECK ((venta_id ~ '^V[0-9]{3}$'::text))
);


--
-- Name: solicitud_items; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.solicitud_items (
    item_id bigint NOT NULL,
    solicitud_id bigint NOT NULL,
    sku text NOT NULL,
    cantidad integer NOT NULL,
    precio_unitario integer,
    es_venta_cruzada boolean DEFAULT false NOT NULL,
    CONSTRAINT solicitud_items_cantidad_check CHECK ((cantidad > 0)),
    CONSTRAINT solicitud_items_precio_unitario_check CHECK ((precio_unitario > 0))
);


--
-- Name: usuarios; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.usuarios (
    usuario_id bigint NOT NULL,
    usuario text NOT NULL,
    hash_contrasena text NOT NULL,
    rol text NOT NULL,
    empleado_id text,
    activo boolean DEFAULT true NOT NULL,
    intentos_fallidos smallint DEFAULT 0 NOT NULL,
    bloqueado_hasta timestamp with time zone,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT hash_largo CHECK ((char_length(hash_contrasena) <= 255)),
    CONSTRAINT usuario_largo CHECK ((char_length(usuario) <= 60)),
    CONSTRAINT usuarios_rol_check CHECK ((rol = ANY (ARRAY['asesor'::text, 'gerencia'::text])))
);


--
-- Name: v_hist_interacciones; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_hist_interacciones WITH (security_invoker='true') AS
 SELECT interaccion_id,
    fecha,
    hora_entrada,
    entrada_at,
    canal,
    cliente_id,
    origen_contacto,
    campana_id,
    asesor_id,
    motivo,
    cotizacion_id,
    sku_consultado,
    minutos_primera_respuesta,
    minutos_envio_precio,
    resultado,
    pqr_id,
    resultado_grupo,
    (NOT carsystem.en_horario_atencion(entrada_at)) AS fuera_de_horario
   FROM carsystem.hist_interacciones i;


--
-- Name: movimientos_stock; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.movimientos_stock (
    movimiento_id bigint NOT NULL,
    sku text NOT NULL,
    tipo text NOT NULL,
    cantidad integer NOT NULL,
    conteo_id integer,
    cierre_id bigint,
    usuario_id bigint,
    nota text,
    creado_en timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT movimientos_stock_cantidad_check CHECK ((cantidad <> 0)),
    CONSTRAINT movimientos_stock_check CHECK (((tipo <> ALL (ARRAY['saldo_inicial'::text, 'ajuste_conteo'::text])) OR (conteo_id IS NOT NULL))),
    CONSTRAINT movimientos_stock_check1 CHECK (((tipo <> 'salida_venta'::text) OR ((cantidad < 0) AND (cierre_id IS NOT NULL)))),
    CONSTRAINT movimientos_stock_tipo_check CHECK ((tipo = ANY (ARRAY['saldo_inicial'::text, 'entrada'::text, 'salida_venta'::text, 'ajuste_conteo'::text, 'devolucion'::text, 'garantia'::text])))
);


--
-- Name: recordatorios; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.recordatorios (
    recordatorio_id bigint NOT NULL,
    solicitud_id bigint NOT NULL,
    numero smallint NOT NULL,
    version_ab character(1) NOT NULL,
    programado_para timestamp with time zone NOT NULL,
    enviado_en timestamp with time zone,
    recuperada boolean DEFAULT false NOT NULL,
    CONSTRAINT recordatorios_numero_check CHECK ((numero = ANY (ARRAY[1, 2]))),
    CONSTRAINT recordatorios_version_ab_check CHECK ((version_ab = ANY (ARRAY['A'::bpchar, 'B'::bpchar])))
);


--
-- Name: accesos; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.accesos (
    empleado_id text NOT NULL,
    herramienta_id integer NOT NULL,
    nivel text NOT NULL,
    compartido boolean GENERATED ALWAYS AS ((nivel = ANY (ARRAY['Compartido'::text, 'Ocasional'::text]))) STORED,
    CONSTRAINT accesos_nivel_check CHECK ((nivel = ANY (ARRAY['Propietaria'::text, 'Administradora'::text, 'Edición'::text, 'Consulta'::text, 'Compartido'::text, 'Ocasional'::text])))
);


--
-- Name: areas; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.areas (
    area text NOT NULL,
    responsabilidad text NOT NULL
);


--
-- Name: auditoria; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.auditoria (
    auditoria_id bigint NOT NULL,
    usuario_id bigint,
    accion text NOT NULL,
    tabla text NOT NULL,
    registro_id text,
    antes jsonb,
    despues jsonb,
    creado_en timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: auditoria_auditoria_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.auditoria ALTER COLUMN auditoria_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.auditoria_auditoria_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: calidad_datos; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.calidad_datos (
    calidad_id integer NOT NULL,
    regla text NOT NULL,
    tabla text NOT NULL,
    registro_id text,
    detalle text NOT NULL,
    creado_en timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: calidad_datos_calidad_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.calidad_datos ALTER COLUMN calidad_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.calidad_datos_calidad_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: cierres_cierre_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.cierres ALTER COLUMN cierre_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.cierres_cierre_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: compatibilidades_compatibilidad_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.compatibilidades ALTER COLUMN compatibilidad_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.compatibilidades_compatibilidad_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: conocimiento; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.conocimiento (
    conocimiento_id integer NOT NULL,
    pregunta text NOT NULL,
    respuesta text NOT NULL,
    version integer DEFAULT 1 NOT NULL,
    activo boolean DEFAULT true NOT NULL
);


--
-- Name: conocimiento_conocimiento_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.conocimiento ALTER COLUMN conocimiento_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.conocimiento_conocimiento_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: conteos_inventario_conteo_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.conteos_inventario ALTER COLUMN conteo_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.conteos_inventario_conteo_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: empleado_herramientas; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.empleado_herramientas (
    empleado_id text NOT NULL,
    herramienta_id integer NOT NULL,
    detalle text
);


--
-- Name: etapa_responsables; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.etapa_responsables (
    etapa smallint NOT NULL,
    empleado_id text NOT NULL,
    via_grupo boolean DEFAULT false NOT NULL
);


--
-- Name: etapas_proceso; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.etapas_proceso (
    etapa smallint NOT NULL,
    nombre text NOT NULL,
    participa_cliente boolean NOT NULL,
    CONSTRAINT etapas_proceso_etapa_check CHECK (((etapa >= 1) AND (etapa <= 9)))
);


--
-- Name: herramientas; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.herramientas (
    herramienta_id integer NOT NULL,
    nombre text NOT NULL,
    tipo text NOT NULL,
    es_personal boolean,
    riesgo text,
    CONSTRAINT herramientas_tipo_check CHECK ((tipo = ANY (ARRAY['Equipo'::text, 'Software'::text, 'Cuenta'::text, 'Registro digital'::text, 'Registro en papel'::text])))
);


--
-- Name: herramientas_herramienta_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.herramientas ALTER COLUMN herramienta_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.herramientas_herramienta_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: hist_pqr; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.hist_pqr (
    pqr_id text NOT NULL,
    fecha date NOT NULL,
    cliente_id text NOT NULL,
    venta_id text,
    cotizacion_id text,
    sku text,
    tipo text NOT NULL,
    canal text NOT NULL,
    descripcion text NOT NULL,
    estado text NOT NULL,
    dias_resolucion smallint,
    responsable text,
    CONSTRAINT hist_pqr_check CHECK (((estado = 'Cerrada'::text) OR (dias_resolucion IS NULL))),
    CONSTRAINT hist_pqr_estado_check CHECK ((estado = ANY (ARRAY['Abierta'::text, 'Cerrada'::text]))),
    CONSTRAINT hist_pqr_pqr_id_check CHECK ((pqr_id ~ '^PQR-[0-9]{2}$'::text)),
    CONSTRAINT hist_pqr_tipo_check CHECK ((tipo = ANY (ARRAY['Petición'::text, 'Queja'::text, 'Reclamo'::text, 'Garantía'::text])))
);


--
-- Name: hist_publicaciones; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.hist_publicaciones (
    post_id text NOT NULL,
    fecha date NOT NULL,
    red text NOT NULL,
    formato text NOT NULL,
    tema text,
    texto text,
    campana_id text NOT NULL,
    pagada boolean NOT NULL,
    alcance integer NOT NULL,
    me_gusta integer NOT NULL,
    comentarios integer NOT NULL,
    compartidos integer NOT NULL,
    guardados integer NOT NULL,
    interacciones integer NOT NULL,
    clics_enlace integer,
    mensajes_directos integer NOT NULL,
    CONSTRAINT hist_publicaciones_formato_check CHECK ((formato = ANY (ARRAY['Imagen'::text, 'Carrusel'::text, 'Reel'::text, 'Historia'::text]))),
    CONSTRAINT hist_publicaciones_red_check CHECK ((red = ANY (ARRAY['Instagram'::text, 'Facebook'::text])))
);


--
-- Name: meta; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.meta (
    clave text NOT NULL,
    valor text NOT NULL
);


--
-- Name: movimientos_stock_movimiento_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.movimientos_stock ALTER COLUMN movimiento_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.movimientos_stock_movimiento_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: prompts; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.prompts (
    prompt_id integer NOT NULL,
    nombre text NOT NULL,
    version integer NOT NULL,
    texto text NOT NULL,
    activo boolean DEFAULT false NOT NULL
);


--
-- Name: prompts_prompt_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.prompts ALTER COLUMN prompt_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.prompts_prompt_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: proveedores_proveedor_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.proveedores ALTER COLUMN proveedor_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.proveedores_proveedor_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: recordatorios_recordatorio_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.recordatorios ALTER COLUMN recordatorio_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.recordatorios_recordatorio_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: reglas_precio; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.reglas_precio (
    regla_id integer NOT NULL,
    tipo text NOT NULL,
    segmento text,
    sku text,
    porcentaje numeric(5,2) NOT NULL,
    vigente_desde timestamp with time zone DEFAULT now() NOT NULL,
    vigente_hasta timestamp with time zone,
    activo boolean DEFAULT true NOT NULL,
    actualizado_en timestamp with time zone DEFAULT now() NOT NULL,
    actualizado_por bigint,
    CONSTRAINT reglas_precio_check CHECK (((vigente_hasta IS NULL) OR (vigente_hasta > vigente_desde))),
    CONSTRAINT reglas_precio_check1 CHECK (((tipo <> 'segmento'::text) OR (segmento IS NOT NULL))),
    CONSTRAINT reglas_precio_porcentaje_check CHECK (((porcentaje >= (0)::numeric) AND (porcentaje <= (100)::numeric))),
    CONSTRAINT reglas_precio_segmento_check CHECK ((segmento = ANY (ARRAY['Taller'::text, 'Particular'::text]))),
    CONSTRAINT reglas_precio_tipo_check CHECK ((tipo = ANY (ARRAY['segmento'::text, 'oferta'::text, 'margen_minimo'::text])))
);


--
-- Name: reglas_precio_regla_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.reglas_precio ALTER COLUMN regla_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.reglas_precio_regla_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: responsabilidades; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.responsabilidades (
    empleado_id text NOT NULL,
    orden smallint NOT NULL,
    descripcion text NOT NULL
);


--
-- Name: saldo_actual; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.saldo_actual WITH (security_invoker='true') AS
 SELECT p.sku,
    (COALESCE(sum(m.cantidad), (0)::bigint))::integer AS saldo
   FROM (carsystem.productos p
     LEFT JOIN carsystem.movimientos_stock m ON ((m.sku = p.sku)))
  GROUP BY p.sku;


--
-- Name: sesiones; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.sesiones (
    token_hash text NOT NULL,
    usuario_id bigint NOT NULL,
    creada_en timestamp with time zone DEFAULT now() NOT NULL,
    expira_en timestamp with time zone NOT NULL,
    CONSTRAINT sesiones_check CHECK ((expira_en > creada_en))
);


--
-- Name: solicitud_items_item_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.solicitud_items ALTER COLUMN item_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.solicitud_items_item_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: solicitudes_solicitud_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.solicitudes ALTER COLUMN solicitud_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.solicitudes_solicitud_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: testimonios; Type: TABLE; Schema: carsystem; Owner: -
--

CREATE TABLE carsystem.testimonios (
    testimonio_id text NOT NULL,
    empleado_id text NOT NULL,
    fecha date NOT NULL,
    tema text NOT NULL,
    evidencias_relacionadas text[] DEFAULT '{}'::text[] NOT NULL,
    CONSTRAINT testimonios_testimonio_id_check CHECK ((testimonio_id ~ '^TES-[0-9]{2}$'::text))
);


--
-- Name: usuarios_usuario_id_seq; Type: SEQUENCE; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.usuarios ALTER COLUMN usuario_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME carsystem.usuarios_usuario_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: v_actividad_empleados; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_actividad_empleados WITH (security_invoker='true') AS
 WITH inter AS (
         SELECT v_hist_interacciones.asesor_id AS empleado_id,
            count(*) FILTER (WHERE (v_hist_interacciones.origen_contacto <> 'Contacto saliente'::text)) AS contactos_entrantes,
            count(*) FILTER (WHERE (v_hist_interacciones.origen_contacto = 'Contacto saliente'::text)) AS seguimientos,
            count(*) FILTER (WHERE (v_hist_interacciones.motivo = 'Solicitud de cotización'::text)) AS solicitudes_cotizacion,
            count(*) FILTER (WHERE (v_hist_interacciones.fuera_de_horario AND (v_hist_interacciones.origen_contacto <> 'Contacto saliente'::text))) AS entrantes_fuera_de_horario
           FROM carsystem.v_hist_interacciones
          WHERE (v_hist_interacciones.asesor_id IS NOT NULL)
          GROUP BY v_hist_interacciones.asesor_id
        ), cot AS (
         SELECT i.asesor_id AS empleado_id,
            count(*) FILTER (WHERE (q.estado = 'Ganada'::text)) AS cotizaciones_ganadas,
            percentile_cont((0.5)::double precision) WITHIN GROUP (ORDER BY (((EXTRACT(epoch FROM (q.price_sent_at - q.first_message_at)) / (3600)::numeric))::double precision)) AS mediana_horas_hasta_precio
           FROM (carsystem.hist_interacciones i
             JOIN carsystem.hist_cotizaciones q ON ((q.cotizacion_id = i.cotizacion_id)))
          WHERE ((i.motivo = 'Solicitud de cotización'::text) AND (i.asesor_id IS NOT NULL))
          GROUP BY i.asesor_id
        ), pqr AS (
         SELECT hist_pqr.responsable AS empleado_id,
            count(*) AS pqr_responsable,
            count(*) FILTER (WHERE (hist_pqr.estado = 'Abierta'::text)) AS pqr_abiertas
           FROM carsystem.hist_pqr
          WHERE (hist_pqr.responsable IS NOT NULL)
          GROUP BY hist_pqr.responsable
        )
 SELECT e.empleado_id,
    e.nombre,
    e.cargo,
    (COALESCE(inter.contactos_entrantes, (0)::bigint))::integer AS contactos_entrantes,
    (COALESCE(inter.seguimientos, (0)::bigint))::integer AS seguimientos,
    (COALESCE(inter.solicitudes_cotizacion, (0)::bigint))::integer AS solicitudes_cotizacion,
    (COALESCE(cot.cotizaciones_ganadas, (0)::bigint))::integer AS cotizaciones_ganadas,
    round(((100.0 * (cot.cotizaciones_ganadas)::numeric) / (NULLIF(inter.solicitudes_cotizacion, 0))::numeric), 1) AS tasa_cierre_pct,
    round((cot.mediana_horas_hasta_precio)::numeric, 2) AS mediana_horas_hasta_precio,
    (COALESCE(inter.entrantes_fuera_de_horario, (0)::bigint))::integer AS entrantes_fuera_de_horario,
    (COALESCE(pqr.pqr_responsable, (0)::bigint))::integer AS pqr_responsable,
    (COALESCE(pqr.pqr_abiertas, (0)::bigint))::integer AS pqr_abiertas
   FROM (((carsystem.empleados e
     LEFT JOIN inter ON ((inter.empleado_id = e.empleado_id)))
     LEFT JOIN cot ON ((cot.empleado_id = e.empleado_id)))
     LEFT JOIN pqr ON ((pqr.empleado_id = e.empleado_id)));


--
-- Name: v_catalogo; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_catalogo WITH (security_invoker='true') AS
 SELECT p.sku,
    p.nombre,
    p.categoria,
    p.marca,
    p.precio_cop,
    p.especificacion,
    p.garantia_meses,
    (s.saldo > 0) AS disponible
   FROM (carsystem.productos p
     JOIN carsystem.saldo_actual s ON ((s.sku = p.sku)));


--
-- Name: v_conciliacion_inventario; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_conciliacion_inventario WITH (security_invoker='true') AS
 SELECT c.sku,
    p.nombre,
    c.fecha_conteo,
    c.stock_registrado,
    c.stock_fisico,
    c.diferencia,
    s.saldo AS saldo_sistema,
    e.stock_minimo,
    ((c.stock_registrado > e.stock_minimo) AND (c.stock_fisico <= e.stock_minimo)) AS bajo_minimo_oculto,
    (s.saldo <= e.stock_minimo) AS reordenar
   FROM ((((carsystem.conteos_inventario c
     JOIN ( SELECT conteos_inventario.sku,
            max(conteos_inventario.fecha_conteo) AS fecha_conteo
           FROM carsystem.conteos_inventario
          GROUP BY conteos_inventario.sku) u ON (((u.sku = c.sku) AND (u.fecha_conteo = c.fecha_conteo))))
     JOIN carsystem.productos p ON ((p.sku = c.sku)))
     JOIN carsystem.existencias e ON ((e.sku = c.sku)))
     JOIN carsystem.saldo_actual s ON ((s.sku = c.sku)));


--
-- Name: v_empleados; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_empleados WITH (security_invoker='true') AS
 SELECT e.empleado_id,
    e.nombre,
    e.cargo,
    e.area,
    e.desde,
    (2026 - e.desde) AS anios_en_la_empresa,
    e.reporta_a,
    j.nombre AS jefe,
    e.externo,
    e.horas_semana,
    (( SELECT count(*) AS count
           FROM carsystem.responsabilidades r
          WHERE (r.empleado_id = e.empleado_id)))::integer AS responsabilidades,
    (( SELECT count(*) AS count
           FROM carsystem.empleado_herramientas eh
          WHERE (eh.empleado_id = e.empleado_id)))::integer AS herramientas,
    (( SELECT count(*) AS count
           FROM (carsystem.empleado_herramientas eh
             JOIN carsystem.herramientas h USING (herramienta_id))
          WHERE ((eh.empleado_id = e.empleado_id) AND h.es_personal)))::integer AS herramientas_personales,
    (( SELECT count(*) AS count
           FROM carsystem.accesos a
          WHERE ((a.empleado_id = e.empleado_id) AND a.compartido)))::integer AS accesos_compartidos,
    (( SELECT count(*) AS count
           FROM carsystem.etapa_responsables er
          WHERE (er.empleado_id = e.empleado_id)))::integer AS etapas_del_proceso,
    (( SELECT count(*) AS count
           FROM carsystem.empleados s
          WHERE (s.reporta_a = e.empleado_id)))::integer AS personas_a_cargo
   FROM (carsystem.empleados e
     LEFT JOIN carsystem.empleados j ON ((j.empleado_id = e.reporta_a)));


--
-- Name: v_kpi_cierre; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_kpi_cierre WITH (security_invoker='true') AS
 SELECT 'historico'::text AS periodo,
    count(*) AS cerradas,
    count(*) FILTER (WHERE (hist_cotizaciones.estado = 'Ganada'::text)) AS ganadas,
    round(((100.0 * (count(*) FILTER (WHERE (hist_cotizaciones.estado = 'Ganada'::text)))::numeric) / (NULLIF(count(*), 0))::numeric), 1) AS tasa_cierre_pct
   FROM carsystem.hist_cotizaciones
UNION ALL
 SELECT 'mvp'::text AS periodo,
    count(*) AS cerradas,
    count(*) FILTER (WHERE (cierres.resultado = 'ganada'::text)) AS ganadas,
    round(((100.0 * (count(*) FILTER (WHERE (cierres.resultado = 'ganada'::text)))::numeric) / (NULLIF(count(*), 0))::numeric), 1) AS tasa_cierre_pct
   FROM carsystem.cierres;


--
-- Name: v_kpi_tiempos; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_kpi_tiempos WITH (security_invoker='true') AS
 SELECT 'historico'::text AS periodo,
    count(*) AS solicitudes,
    count(hist_cotizaciones.price_sent_at) AS con_precio,
    percentile_cont((0.5)::double precision) WITHIN GROUP (ORDER BY (((EXTRACT(epoch FROM (hist_cotizaciones.first_reply_at - hist_cotizaciones.first_message_at)) / (3600)::numeric))::double precision)) AS mediana_horas_primera_respuesta,
    percentile_cont((0.5)::double precision) WITHIN GROUP (ORDER BY (((EXTRACT(epoch FROM (hist_cotizaciones.price_sent_at - hist_cotizaciones.first_message_at)) / (3600)::numeric))::double precision)) AS mediana_horas_hasta_precio
   FROM carsystem.hist_cotizaciones
UNION ALL
 SELECT 'mvp'::text AS periodo,
    count(*) AS solicitudes,
    count(solicitudes.price_sent_at) AS con_precio,
    percentile_cont((0.5)::double precision) WITHIN GROUP (ORDER BY (((EXTRACT(epoch FROM (solicitudes.first_reply_at - solicitudes.first_message_at)) / (3600)::numeric))::double precision)) AS mediana_horas_primera_respuesta,
    percentile_cont((0.5)::double precision) WITHIN GROUP (ORDER BY (((EXTRACT(epoch FROM (solicitudes.price_sent_at - solicitudes.first_message_at)) / (3600)::numeric))::double precision)) AS mediana_horas_hasta_precio
   FROM carsystem.solicitudes;


--
-- Name: v_matriz_accesos; Type: VIEW; Schema: carsystem; Owner: -
--

CREATE VIEW carsystem.v_matriz_accesos WITH (security_invoker='true') AS
 SELECT e.empleado_id,
    e.nombre,
    e.cargo,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'Hoja de cotizaciones'::text)), 'Sin acceso'::text) AS hoja_cotizaciones,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'Hoja de inventario'::text)), 'Sin acceso'::text) AS hoja_inventario,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'Software contable'::text)), 'Sin acceso'::text) AS software_contable,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'Correo ventas'::text)), 'Sin acceso'::text) AS correo_ventas,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'Instagram y Facebook'::text)), 'Sin acceso'::text) AS redes_sociales,
    COALESCE(max(a.nivel) FILTER (WHERE (h.nombre = 'WhatsApp Business'::text)), 'Sin acceso'::text) AS whatsapp_business
   FROM ((carsystem.empleados e
     LEFT JOIN carsystem.accesos a ON ((a.empleado_id = e.empleado_id)))
     LEFT JOIN carsystem.herramientas h ON ((h.herramienta_id = a.herramienta_id)))
  GROUP BY e.empleado_id, e.nombre, e.cargo;


--
-- Name: accesos accesos_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.accesos
    ADD CONSTRAINT accesos_pkey PRIMARY KEY (empleado_id, herramienta_id);


--
-- Name: areas areas_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.areas
    ADD CONSTRAINT areas_pkey PRIMARY KEY (area);


--
-- Name: auditoria auditoria_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.auditoria
    ADD CONSTRAINT auditoria_pkey PRIMARY KEY (auditoria_id);


--
-- Name: calidad_datos calidad_datos_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.calidad_datos
    ADD CONSTRAINT calidad_datos_pkey PRIMARY KEY (calidad_id);


--
-- Name: campanas campanas_codigo_enlace_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.campanas
    ADD CONSTRAINT campanas_codigo_enlace_key UNIQUE (codigo_enlace);


--
-- Name: campanas campanas_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.campanas
    ADD CONSTRAINT campanas_pkey PRIMARY KEY (campana_id);


--
-- Name: cierres cierres_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.cierres
    ADD CONSTRAINT cierres_pkey PRIMARY KEY (cierre_id);


--
-- Name: cierres cierres_solicitud_id_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.cierres
    ADD CONSTRAINT cierres_solicitud_id_key UNIQUE (solicitud_id);


--
-- Name: clientes clientes_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.clientes
    ADD CONSTRAINT clientes_pkey PRIMARY KEY (cliente_id);


--
-- Name: compatibilidades compatibilidades_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.compatibilidades
    ADD CONSTRAINT compatibilidades_pkey PRIMARY KEY (compatibilidad_id);


--
-- Name: conocimiento conocimiento_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.conocimiento
    ADD CONSTRAINT conocimiento_pkey PRIMARY KEY (conocimiento_id);


--
-- Name: conteos_inventario conteos_inventario_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.conteos_inventario
    ADD CONSTRAINT conteos_inventario_pkey PRIMARY KEY (conteo_id);


--
-- Name: conteos_inventario conteos_inventario_sku_fecha_conteo_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.conteos_inventario
    ADD CONSTRAINT conteos_inventario_sku_fecha_conteo_key UNIQUE (sku, fecha_conteo);


--
-- Name: empleado_herramientas empleado_herramientas_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleado_herramientas
    ADD CONSTRAINT empleado_herramientas_pkey PRIMARY KEY (empleado_id, herramienta_id);


--
-- Name: empleados empleados_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleados
    ADD CONSTRAINT empleados_pkey PRIMARY KEY (empleado_id);


--
-- Name: etapa_responsables etapa_responsables_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.etapa_responsables
    ADD CONSTRAINT etapa_responsables_pkey PRIMARY KEY (etapa, empleado_id);


--
-- Name: etapas_proceso etapas_proceso_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.etapas_proceso
    ADD CONSTRAINT etapas_proceso_pkey PRIMARY KEY (etapa);


--
-- Name: existencias existencias_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.existencias
    ADD CONSTRAINT existencias_pkey PRIMARY KEY (sku);


--
-- Name: festivos festivos_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.festivos
    ADD CONSTRAINT festivos_pkey PRIMARY KEY (fecha);


--
-- Name: herramientas herramientas_nombre_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.herramientas
    ADD CONSTRAINT herramientas_nombre_key UNIQUE (nombre);


--
-- Name: herramientas herramientas_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.herramientas
    ADD CONSTRAINT herramientas_pkey PRIMARY KEY (herramienta_id);


--
-- Name: hist_cotizaciones hist_cotizaciones_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_cotizaciones
    ADD CONSTRAINT hist_cotizaciones_pkey PRIMARY KEY (cotizacion_id);


--
-- Name: hist_interacciones hist_interacciones_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_pkey PRIMARY KEY (interaccion_id);


--
-- Name: hist_pqr hist_pqr_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_pkey PRIMARY KEY (pqr_id);


--
-- Name: hist_publicaciones hist_publicaciones_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_publicaciones
    ADD CONSTRAINT hist_publicaciones_pkey PRIMARY KEY (post_id);


--
-- Name: hist_ventas hist_ventas_cotizacion_id_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_ventas
    ADD CONSTRAINT hist_ventas_cotizacion_id_key UNIQUE (cotizacion_id);


--
-- Name: hist_ventas hist_ventas_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_ventas
    ADD CONSTRAINT hist_ventas_pkey PRIMARY KEY (venta_id);


--
-- Name: meta meta_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.meta
    ADD CONSTRAINT meta_pkey PRIMARY KEY (clave);


--
-- Name: movimientos_stock movimientos_stock_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.movimientos_stock
    ADD CONSTRAINT movimientos_stock_pkey PRIMARY KEY (movimiento_id);


--
-- Name: productos productos_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.productos
    ADD CONSTRAINT productos_pkey PRIMARY KEY (sku);


--
-- Name: productos productos_referencia_fabricante_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.productos
    ADD CONSTRAINT productos_referencia_fabricante_key UNIQUE (referencia_fabricante);


--
-- Name: prompts prompts_nombre_version_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.prompts
    ADD CONSTRAINT prompts_nombre_version_key UNIQUE (nombre, version);


--
-- Name: prompts prompts_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.prompts
    ADD CONSTRAINT prompts_pkey PRIMARY KEY (prompt_id);


--
-- Name: proveedores proveedores_nombre_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.proveedores
    ADD CONSTRAINT proveedores_nombre_key UNIQUE (nombre);


--
-- Name: proveedores proveedores_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.proveedores
    ADD CONSTRAINT proveedores_pkey PRIMARY KEY (proveedor_id);


--
-- Name: recordatorios recordatorios_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.recordatorios
    ADD CONSTRAINT recordatorios_pkey PRIMARY KEY (recordatorio_id);


--
-- Name: recordatorios recordatorios_solicitud_id_numero_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.recordatorios
    ADD CONSTRAINT recordatorios_solicitud_id_numero_key UNIQUE (solicitud_id, numero);


--
-- Name: reglas_precio reglas_precio_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.reglas_precio
    ADD CONSTRAINT reglas_precio_pkey PRIMARY KEY (regla_id);


--
-- Name: responsabilidades responsabilidades_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.responsabilidades
    ADD CONSTRAINT responsabilidades_pkey PRIMARY KEY (empleado_id, orden);


--
-- Name: sesiones sesiones_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.sesiones
    ADD CONSTRAINT sesiones_pkey PRIMARY KEY (token_hash);


--
-- Name: solicitud_items solicitud_items_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitud_items
    ADD CONSTRAINT solicitud_items_pkey PRIMARY KEY (item_id);


--
-- Name: solicitud_items solicitud_items_solicitud_id_sku_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitud_items
    ADD CONSTRAINT solicitud_items_solicitud_id_sku_key UNIQUE (solicitud_id, sku);


--
-- Name: solicitudes solicitudes_idempotency_key_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitudes
    ADD CONSTRAINT solicitudes_idempotency_key_key UNIQUE (idempotency_key);


--
-- Name: solicitudes solicitudes_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitudes
    ADD CONSTRAINT solicitudes_pkey PRIMARY KEY (solicitud_id);


--
-- Name: testimonios testimonios_empleado_id_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.testimonios
    ADD CONSTRAINT testimonios_empleado_id_key UNIQUE (empleado_id);


--
-- Name: testimonios testimonios_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.testimonios
    ADD CONSTRAINT testimonios_pkey PRIMARY KEY (testimonio_id);


--
-- Name: usuarios usuarios_pkey; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.usuarios
    ADD CONSTRAINT usuarios_pkey PRIMARY KEY (usuario_id);


--
-- Name: usuarios usuarios_usuario_key; Type: CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.usuarios
    ADD CONSTRAINT usuarios_usuario_key UNIQUE (usuario);


--
-- Name: calidad_datos_regla; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX calidad_datos_regla ON carsystem.calidad_datos USING btree (regla);


--
-- Name: clientes_correo; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX clientes_correo ON carsystem.clientes USING btree (lower(correo));


--
-- Name: compatibilidades_busqueda; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX compatibilidades_busqueda ON carsystem.compatibilidades USING btree (marca_vehiculo, linea);


--
-- Name: movimientos_stock_sku; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX movimientos_stock_sku ON carsystem.movimientos_stock USING btree (sku);


--
-- Name: recordatorios_pendientes; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX recordatorios_pendientes ON carsystem.recordatorios USING btree (programado_para) WHERE (enviado_en IS NULL);


--
-- Name: solicitudes_bandeja; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX solicitudes_bandeja ON carsystem.solicitudes USING btree (estado, first_message_at);


--
-- Name: solicitudes_campana; Type: INDEX; Schema: carsystem; Owner: -
--

CREATE INDEX solicitudes_campana ON carsystem.solicitudes USING btree (campana_id);


--
-- Name: cierres auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.cierres FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('cierre_id');


--
-- Name: conteos_inventario auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.conteos_inventario FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('conteo_id');


--
-- Name: existencias auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.existencias FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('sku');


--
-- Name: productos auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.productos FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('sku');


--
-- Name: reglas_precio auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.reglas_precio FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('regla_id');


--
-- Name: solicitudes auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.solicitudes FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('solicitud_id');


--
-- Name: usuarios auditar; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE ON carsystem.usuarios FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditar('usuario_id');


--
-- Name: auditoria inmutable_filas; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER inmutable_filas BEFORE DELETE OR UPDATE ON carsystem.auditoria FOR EACH ROW EXECUTE FUNCTION carsystem.fn_auditoria_inmutable();


--
-- Name: auditoria inmutable_truncate; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER inmutable_truncate BEFORE TRUNCATE ON carsystem.auditoria FOR EACH STATEMENT EXECUTE FUNCTION carsystem.fn_auditoria_inmutable();


--
-- Name: productos precio_no_bajo_costo; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER precio_no_bajo_costo BEFORE UPDATE OF precio_cop ON carsystem.productos FOR EACH ROW EXECUTE FUNCTION carsystem.fn_precio_no_bajo_costo();


--
-- Name: solicitud_items precio_no_bajo_costo; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER precio_no_bajo_costo BEFORE INSERT OR UPDATE OF precio_unitario ON carsystem.solicitud_items FOR EACH ROW EXECUTE FUNCTION carsystem.fn_precio_no_bajo_costo();


--
-- Name: recordatorios recordatorio_autorizado; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER recordatorio_autorizado BEFORE INSERT OR UPDATE OF enviado_en ON carsystem.recordatorios FOR EACH ROW EXECUTE FUNCTION carsystem.fn_recordatorio_autorizado();


--
-- Name: solicitudes reloj; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER reloj BEFORE INSERT OR UPDATE ON carsystem.solicitudes FOR EACH ROW EXECUTE FUNCTION carsystem.fn_reloj_solicitudes();


--
-- Name: movimientos_stock saldo_no_negativo; Type: TRIGGER; Schema: carsystem; Owner: -
--

CREATE TRIGGER saldo_no_negativo BEFORE INSERT ON carsystem.movimientos_stock FOR EACH ROW EXECUTE FUNCTION carsystem.fn_saldo_no_negativo();


--
-- Name: accesos accesos_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.accesos
    ADD CONSTRAINT accesos_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: accesos accesos_herramienta_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.accesos
    ADD CONSTRAINT accesos_herramienta_id_fkey FOREIGN KEY (herramienta_id) REFERENCES carsystem.herramientas(herramienta_id);


--
-- Name: auditoria auditoria_usuario_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.auditoria
    ADD CONSTRAINT auditoria_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: cierres cierres_solicitud_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.cierres
    ADD CONSTRAINT cierres_solicitud_id_fkey FOREIGN KEY (solicitud_id) REFERENCES carsystem.solicitudes(solicitud_id);


--
-- Name: cierres cierres_usuario_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.cierres
    ADD CONSTRAINT cierres_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: compatibilidades compatibilidades_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.compatibilidades
    ADD CONSTRAINT compatibilidades_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: conteos_inventario conteos_inventario_registrado_por_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.conteos_inventario
    ADD CONSTRAINT conteos_inventario_registrado_por_fkey FOREIGN KEY (registrado_por) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: conteos_inventario conteos_inventario_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.conteos_inventario
    ADD CONSTRAINT conteos_inventario_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: empleado_herramientas empleado_herramientas_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleado_herramientas
    ADD CONSTRAINT empleado_herramientas_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: empleado_herramientas empleado_herramientas_herramienta_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleado_herramientas
    ADD CONSTRAINT empleado_herramientas_herramienta_id_fkey FOREIGN KEY (herramienta_id) REFERENCES carsystem.herramientas(herramienta_id);


--
-- Name: empleados empleados_area_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleados
    ADD CONSTRAINT empleados_area_fkey FOREIGN KEY (area) REFERENCES carsystem.areas(area);


--
-- Name: empleados empleados_reporta_a_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.empleados
    ADD CONSTRAINT empleados_reporta_a_fkey FOREIGN KEY (reporta_a) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: etapa_responsables etapa_responsables_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.etapa_responsables
    ADD CONSTRAINT etapa_responsables_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: etapa_responsables etapa_responsables_etapa_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.etapa_responsables
    ADD CONSTRAINT etapa_responsables_etapa_fkey FOREIGN KEY (etapa) REFERENCES carsystem.etapas_proceso(etapa);


--
-- Name: existencias existencias_actualizado_por_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.existencias
    ADD CONSTRAINT existencias_actualizado_por_fkey FOREIGN KEY (actualizado_por) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: existencias existencias_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.existencias
    ADD CONSTRAINT existencias_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: hist_cotizaciones hist_cotizaciones_campana_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_cotizaciones
    ADD CONSTRAINT hist_cotizaciones_campana_id_fkey FOREIGN KEY (campana_id) REFERENCES carsystem.campanas(campana_id);


--
-- Name: hist_cotizaciones hist_cotizaciones_cliente_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_cotizaciones
    ADD CONSTRAINT hist_cotizaciones_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES carsystem.clientes(cliente_id);


--
-- Name: hist_cotizaciones hist_cotizaciones_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_cotizaciones
    ADD CONSTRAINT hist_cotizaciones_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: hist_interacciones hist_interacciones_asesor_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_asesor_id_fkey FOREIGN KEY (asesor_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: hist_interacciones hist_interacciones_campana_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_campana_id_fkey FOREIGN KEY (campana_id) REFERENCES carsystem.campanas(campana_id);


--
-- Name: hist_interacciones hist_interacciones_cliente_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES carsystem.clientes(cliente_id);


--
-- Name: hist_interacciones hist_interacciones_cotizacion_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_cotizacion_id_fkey FOREIGN KEY (cotizacion_id) REFERENCES carsystem.hist_cotizaciones(cotizacion_id);


--
-- Name: hist_interacciones hist_interacciones_pqr_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_pqr_id_fkey FOREIGN KEY (pqr_id) REFERENCES carsystem.hist_pqr(pqr_id);


--
-- Name: hist_interacciones hist_interacciones_sku_consultado_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_interacciones
    ADD CONSTRAINT hist_interacciones_sku_consultado_fkey FOREIGN KEY (sku_consultado) REFERENCES carsystem.productos(sku);


--
-- Name: hist_pqr hist_pqr_cliente_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES carsystem.clientes(cliente_id);


--
-- Name: hist_pqr hist_pqr_cotizacion_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_cotizacion_id_fkey FOREIGN KEY (cotizacion_id) REFERENCES carsystem.hist_cotizaciones(cotizacion_id);


--
-- Name: hist_pqr hist_pqr_responsable_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_responsable_fkey FOREIGN KEY (responsable) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: hist_pqr hist_pqr_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: hist_pqr hist_pqr_venta_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_pqr
    ADD CONSTRAINT hist_pqr_venta_id_fkey FOREIGN KEY (venta_id) REFERENCES carsystem.hist_ventas(venta_id);


--
-- Name: hist_publicaciones hist_publicaciones_campana_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_publicaciones
    ADD CONSTRAINT hist_publicaciones_campana_id_fkey FOREIGN KEY (campana_id) REFERENCES carsystem.campanas(campana_id);


--
-- Name: hist_ventas hist_ventas_cliente_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_ventas
    ADD CONSTRAINT hist_ventas_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES carsystem.clientes(cliente_id);


--
-- Name: hist_ventas hist_ventas_cotizacion_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_ventas
    ADD CONSTRAINT hist_ventas_cotizacion_id_fkey FOREIGN KEY (cotizacion_id) REFERENCES carsystem.hist_cotizaciones(cotizacion_id);


--
-- Name: hist_ventas hist_ventas_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.hist_ventas
    ADD CONSTRAINT hist_ventas_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: movimientos_stock movimientos_stock_cierre_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.movimientos_stock
    ADD CONSTRAINT movimientos_stock_cierre_id_fkey FOREIGN KEY (cierre_id) REFERENCES carsystem.cierres(cierre_id);


--
-- Name: movimientos_stock movimientos_stock_conteo_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.movimientos_stock
    ADD CONSTRAINT movimientos_stock_conteo_id_fkey FOREIGN KEY (conteo_id) REFERENCES carsystem.conteos_inventario(conteo_id);


--
-- Name: movimientos_stock movimientos_stock_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.movimientos_stock
    ADD CONSTRAINT movimientos_stock_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: movimientos_stock movimientos_stock_usuario_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.movimientos_stock
    ADD CONSTRAINT movimientos_stock_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: productos productos_actualizado_por_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.productos
    ADD CONSTRAINT productos_actualizado_por_fkey FOREIGN KEY (actualizado_por) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: productos productos_proveedor_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.productos
    ADD CONSTRAINT productos_proveedor_id_fkey FOREIGN KEY (proveedor_id) REFERENCES carsystem.proveedores(proveedor_id);


--
-- Name: recordatorios recordatorios_solicitud_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.recordatorios
    ADD CONSTRAINT recordatorios_solicitud_id_fkey FOREIGN KEY (solicitud_id) REFERENCES carsystem.solicitudes(solicitud_id);


--
-- Name: reglas_precio reglas_precio_actualizado_por_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.reglas_precio
    ADD CONSTRAINT reglas_precio_actualizado_por_fkey FOREIGN KEY (actualizado_por) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: reglas_precio reglas_precio_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.reglas_precio
    ADD CONSTRAINT reglas_precio_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: responsabilidades responsabilidades_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.responsabilidades
    ADD CONSTRAINT responsabilidades_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: sesiones sesiones_usuario_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.sesiones
    ADD CONSTRAINT sesiones_usuario_id_fkey FOREIGN KEY (usuario_id) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: solicitud_items solicitud_items_sku_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitud_items
    ADD CONSTRAINT solicitud_items_sku_fkey FOREIGN KEY (sku) REFERENCES carsystem.productos(sku);


--
-- Name: solicitud_items solicitud_items_solicitud_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitud_items
    ADD CONSTRAINT solicitud_items_solicitud_id_fkey FOREIGN KEY (solicitud_id) REFERENCES carsystem.solicitudes(solicitud_id) ON DELETE CASCADE;


--
-- Name: solicitudes solicitudes_asesor_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitudes
    ADD CONSTRAINT solicitudes_asesor_id_fkey FOREIGN KEY (asesor_id) REFERENCES carsystem.usuarios(usuario_id);


--
-- Name: solicitudes solicitudes_campana_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitudes
    ADD CONSTRAINT solicitudes_campana_id_fkey FOREIGN KEY (campana_id) REFERENCES carsystem.campanas(campana_id);


--
-- Name: solicitudes solicitudes_cliente_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.solicitudes
    ADD CONSTRAINT solicitudes_cliente_id_fkey FOREIGN KEY (cliente_id) REFERENCES carsystem.clientes(cliente_id);


--
-- Name: testimonios testimonios_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.testimonios
    ADD CONSTRAINT testimonios_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: usuarios usuarios_empleado_id_fkey; Type: FK CONSTRAINT; Schema: carsystem; Owner: -
--

ALTER TABLE ONLY carsystem.usuarios
    ADD CONSTRAINT usuarios_empleado_id_fkey FOREIGN KEY (empleado_id) REFERENCES carsystem.empleados(empleado_id);


--
-- Name: accesos; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.accesos ENABLE ROW LEVEL SECURITY;

--
-- Name: accesos api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.accesos TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: areas api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.areas TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: auditoria api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.auditoria TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: calidad_datos api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.calidad_datos TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: campanas api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.campanas TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: cierres api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.cierres TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: clientes api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.clientes TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: compatibilidades api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.compatibilidades TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: conocimiento api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.conocimiento TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: conteos_inventario api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.conteos_inventario TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: empleado_herramientas api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.empleado_herramientas TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: empleados api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.empleados TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: etapa_responsables api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.etapa_responsables TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: etapas_proceso api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.etapas_proceso TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: existencias api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.existencias TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: festivos api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.festivos TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: herramientas api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.herramientas TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: hist_cotizaciones api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.hist_cotizaciones TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: hist_interacciones api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.hist_interacciones TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: hist_pqr api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.hist_pqr TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: hist_publicaciones api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.hist_publicaciones TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: hist_ventas api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.hist_ventas TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: meta api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.meta TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: movimientos_stock api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.movimientos_stock TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: productos api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.productos TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: prompts api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.prompts TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: proveedores api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.proveedores TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: recordatorios api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.recordatorios TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: reglas_precio api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.reglas_precio TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: responsabilidades api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.responsabilidades TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: sesiones api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.sesiones TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: solicitud_items api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.solicitud_items TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: solicitudes api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.solicitudes TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: testimonios api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.testimonios TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: usuarios api; Type: POLICY; Schema: carsystem; Owner: -
--

CREATE POLICY api ON carsystem.usuarios TO carsystem_api USING (true) WITH CHECK (true);


--
-- Name: areas; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.areas ENABLE ROW LEVEL SECURITY;

--
-- Name: auditoria; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.auditoria ENABLE ROW LEVEL SECURITY;

--
-- Name: calidad_datos; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.calidad_datos ENABLE ROW LEVEL SECURITY;

--
-- Name: campanas; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.campanas ENABLE ROW LEVEL SECURITY;

--
-- Name: cierres; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.cierres ENABLE ROW LEVEL SECURITY;

--
-- Name: clientes; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.clientes ENABLE ROW LEVEL SECURITY;

--
-- Name: compatibilidades; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.compatibilidades ENABLE ROW LEVEL SECURITY;

--
-- Name: conocimiento; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.conocimiento ENABLE ROW LEVEL SECURITY;

--
-- Name: conteos_inventario; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.conteos_inventario ENABLE ROW LEVEL SECURITY;

--
-- Name: empleado_herramientas; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.empleado_herramientas ENABLE ROW LEVEL SECURITY;

--
-- Name: empleados; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.empleados ENABLE ROW LEVEL SECURITY;

--
-- Name: etapa_responsables; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.etapa_responsables ENABLE ROW LEVEL SECURITY;

--
-- Name: etapas_proceso; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.etapas_proceso ENABLE ROW LEVEL SECURITY;

--
-- Name: existencias; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.existencias ENABLE ROW LEVEL SECURITY;

--
-- Name: festivos; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.festivos ENABLE ROW LEVEL SECURITY;

--
-- Name: herramientas; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.herramientas ENABLE ROW LEVEL SECURITY;

--
-- Name: hist_cotizaciones; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.hist_cotizaciones ENABLE ROW LEVEL SECURITY;

--
-- Name: hist_interacciones; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.hist_interacciones ENABLE ROW LEVEL SECURITY;

--
-- Name: hist_pqr; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.hist_pqr ENABLE ROW LEVEL SECURITY;

--
-- Name: hist_publicaciones; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.hist_publicaciones ENABLE ROW LEVEL SECURITY;

--
-- Name: hist_ventas; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.hist_ventas ENABLE ROW LEVEL SECURITY;

--
-- Name: meta; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.meta ENABLE ROW LEVEL SECURITY;

--
-- Name: movimientos_stock; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.movimientos_stock ENABLE ROW LEVEL SECURITY;

--
-- Name: productos; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.productos ENABLE ROW LEVEL SECURITY;

--
-- Name: prompts; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.prompts ENABLE ROW LEVEL SECURITY;

--
-- Name: proveedores; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.proveedores ENABLE ROW LEVEL SECURITY;

--
-- Name: recordatorios; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.recordatorios ENABLE ROW LEVEL SECURITY;

--
-- Name: reglas_precio; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.reglas_precio ENABLE ROW LEVEL SECURITY;

--
-- Name: responsabilidades; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.responsabilidades ENABLE ROW LEVEL SECURITY;

--
-- Name: sesiones; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.sesiones ENABLE ROW LEVEL SECURITY;

--
-- Name: solicitud_items; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.solicitud_items ENABLE ROW LEVEL SECURITY;

--
-- Name: solicitudes; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.solicitudes ENABLE ROW LEVEL SECURITY;

--
-- Name: testimonios; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.testimonios ENABLE ROW LEVEL SECURITY;

--
-- Name: usuarios; Type: ROW SECURITY; Schema: carsystem; Owner: -
--

ALTER TABLE carsystem.usuarios ENABLE ROW LEVEL SECURITY;

--
-- PostgreSQL database dump complete
--


