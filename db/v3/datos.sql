--
-- PostgreSQL database dump
--


-- Dumped from database version 17.12 (Debian 17.12-1.pgdg13+1)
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
-- Data for Name: areas; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.areas (area, responsabilidad) VALUES
	('Gerencia', 'Dirección, compras de inventario, inversiones y relación con proveedores.'),
	('Comercial', 'Atención por todos los canales, cotizaciones, descuentos, seguimiento y quejas.'),
	('Operaciones', 'Bodega, inventario, alistamiento, entregas y garantías.'),
	('Administración', 'Facturación electrónica, cartera, pagos y copias de seguridad.'),
	('Mercadeo', 'Redes sociales y pauta digital (servicio externo por horas).');


--
-- Data for Name: empleados; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.empleados (empleado_id, nombre, cargo, area, desde, reporta_a, externo, horas_semana) VALUES
	('E01', 'Hernán Castaño', 'Gerente general y fundador', 'Gerencia', 2009, NULL, false, NULL),
	('E02', 'Patricia Londoño', 'Coordinadora comercial', 'Comercial', 2015, 'E01', false, NULL),
	('E03', 'Andrés Muñoz', 'Asesor comercial · mostrador y teléfono', 'Comercial', 2018, 'E02', false, NULL),
	('E04', 'Valentina Ríos', 'Asesora comercial · WhatsApp y redes', 'Comercial', 2022, 'E02', false, NULL),
	('E05', 'Jhon Fredy Ospina', 'Asesor comercial · talleres', 'Comercial', 2014, 'E02', false, NULL),
	('E06', 'Óscar Betancur', 'Jefe de bodega e inventario', 'Operaciones', 2012, 'E01', false, NULL),
	('E07', 'Kevin Arango', 'Auxiliar de bodega y mensajero', 'Operaciones', 2023, 'E06', false, NULL),
	('E08', 'Diana Cardona', 'Auxiliar administrativa y contable', 'Administración', 2019, 'E01', false, NULL),
	('E09', 'Sara Mejía', 'Gestora de redes sociales (externa)', 'Mercadeo', 2025, 'E01', true, 12);


--
-- Data for Name: herramientas; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.herramientas (herramienta_id, nombre, tipo, es_personal, riesgo) OVERRIDING SYSTEM VALUE VALUES
	(1, 'Portátil de gerencia', 'Equipo', false, 'Sale del local con el gerente.'),
	(2, 'Software contable', 'Software', false, 'Sin conexión con las hojas; la venta se transcribe a mano.'),
	(3, 'Perfil de Google', 'Cuenta', false, 'En la cuenta de Google del gerente; se revisa ocasionalmente.'),
	(4, 'Hoja de cotizaciones', 'Registro digital', false, 'En la cuenta personal de la coordinadora; todos editan.'),
	(5, 'Hoja de inventario', 'Registro digital', false, 'Todos editan; dos ediciones simultáneas causaron pérdida de datos (INC-02).'),
	(6, 'Correo ventas', 'Cuenta', false, 'Buzón compartido entre varias personas.'),
	(7, 'Correo contabilidad', 'Cuenta', false, NULL),
	(8, 'WhatsApp Business', 'Cuenta', false, 'Una cuenta en un solo dispositivo, sin respaldo de chats.'),
	(9, 'WhatsApp Web', 'Software', false, 'Cliente de WhatsApp Business en el PC de mostrador.'),
	(10, 'WhatsApp personal', 'Cuenta', true, 'Conversaciones con clientes fuera de los equipos de la empresa.'),
	(11, 'Instagram y Facebook', 'Cuenta', false, 'Dos personas con la misma contraseña, compartida por WhatsApp; sin verificación en dos pasos.'),
	(12, 'Administrador de anuncios', 'Software', false, NULL),
	(13, 'Editor de diseño en línea', 'Software', false, NULL),
	(14, 'PC de mostrador', 'Equipo', false, 'Sesión compartida «ventas»; el PC 2 tiene sistema operativo sin soporte.'),
	(15, 'PC de bodega', 'Equipo', false, 'Sistema operativo sin soporte; tres días fuera de servicio (INC-05).'),
	(16, 'Celular de mostrador', 'Equipo', false, 'Punto único de falla: dos días sin funcionar (INC-03).'),
	(17, 'Celular personal', 'Equipo', true, 'Atiende clientes desde un dispositivo de la persona.'),
	(18, 'Teléfono fijo', 'Equipo', false, 'Los precios dados por teléfono casi nunca quedan anotados.'),
	(19, 'Disco externo', 'Equipo', false, 'Copias manuales; ninguna entre el 14 de agosto y el 30 de septiembre.'),
	(20, 'Moto', 'Equipo', NULL, NULL),
	(21, 'Lista de precios propia en el celular', 'Registro digital', true, 'Descuentos por taller que solo conoce el asesor.'),
	(22, 'Cuaderno de salidas', 'Registro en papel', false, 'Se pasa a la hoja al final del día, si alcanza.'),
	(23, 'Planilla de ruta en papel', 'Registro en papel', false, NULL);


--
-- Data for Name: accesos; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.accesos (empleado_id, herramienta_id, nivel) VALUES
	('E01', 4, 'Edición'),
	('E01', 5, 'Edición'),
	('E01', 2, 'Consulta'),
	('E02', 4, 'Propietaria'),
	('E02', 5, 'Propietaria'),
	('E02', 6, 'Compartido'),
	('E02', 8, 'Ocasional'),
	('E03', 4, 'Edición'),
	('E03', 5, 'Edición'),
	('E03', 6, 'Compartido'),
	('E03', 8, 'Compartido'),
	('E04', 4, 'Edición'),
	('E04', 5, 'Edición'),
	('E04', 6, 'Compartido'),
	('E04', 8, 'Compartido'),
	('E05', 4, 'Edición'),
	('E05', 5, 'Edición'),
	('E05', 6, 'Compartido'),
	('E05', 8, 'Compartido'),
	('E06', 5, 'Edición'),
	('E07', 5, 'Edición'),
	('E08', 4, 'Consulta'),
	('E08', 5, 'Consulta'),
	('E08', 2, 'Administradora'),
	('E09', 11, 'Compartido');


--
-- Data for Name: usuarios; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: auditoria; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.auditoria (auditoria_id, usuario_id, accion, tabla, registro_id, antes, despues, creado_en) OVERRIDING SYSTEM VALUE VALUES
	(1, NULL, 'INSERT', 'productos', 'FR-101', NULL, '{"sku": "FR-101", "marca": "Frenotec", "nombre": "Pastillas de freno delanteras", "categoria": "Frenos", "precio_cop": 128000, "proveedor_id": 1, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Juego x4 · compuesto semimetálico · con sensor acústico", "garantia_meses": 6, "actualizado_por": null, "compatibilidad_texto": "Mazda 3 (2014–2019); Mazda 2 (2015–2020); CX-30 (2020–2022)", "referencia_fabricante": "FT-D1729"}', '2026-12-02 01:40:16.475357+00'),
	(2, NULL, 'INSERT', 'productos', 'FR-102', NULL, '{"sku": "FR-102", "marca": "Frenotec", "nombre": "Disco de freno ventilado", "categoria": "Frenos", "precio_cop": 198000, "proveedor_id": 1, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · diámetro 259 mm · ventilado", "garantia_meses": 6, "actualizado_por": null, "compatibilidad_texto": "Renault Logan y Sandero (2013–2020); Duster 4x2 (2012–2019)", "referencia_fabricante": "FT-DV2580"}', '2026-12-02 01:40:16.475357+00'),
	(3, NULL, 'INSERT', 'productos', 'MO-201', NULL, '{"sku": "MO-201", "marca": "Filtrex", "nombre": "Filtro de aceite", "categoria": "Motor", "precio_cop": 42000, "proveedor_id": 2, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · rosca 3/4-16 · válvula antidrenaje", "garantia_meses": 3, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Spark, Sail y Aveo; Renault 1.4/1.6 (rosca 3/4-16 UNF)", "referencia_fabricante": "FX-O3416"}', '2026-12-02 01:40:16.475357+00'),
	(4, NULL, 'INSERT', 'productos', 'MO-202', NULL, '{"sku": "MO-202", "marca": "Motrix", "nombre": "Kit de distribución", "categoria": "Motor", "precio_cop": 420000, "proveedor_id": 3, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Kit · correa + tensor + polea guía", "garantia_meses": 12, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Sail 1.4 (2011–2019); Aveo 1.4/1.6 (2008–2017)", "referencia_fabricante": "MX-KT1400"}', '2026-12-02 01:40:16.475357+00'),
	(5, NULL, 'INSERT', 'productos', 'SU-301', NULL, '{"sku": "SU-301", "marca": "Suspenflex", "nombre": "Amortiguador delantero", "categoria": "Suspensión", "precio_cop": 286000, "proveedor_id": 4, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · tipo McPherson · gas", "garantia_meses": 12, "actualizado_por": null, "compatibilidad_texto": "Renault Sandero y Logan (2012–2019) · delantero, aplica ambos lados", "referencia_fabricante": "SF-A3320"}', '2026-12-02 01:40:16.475357+00'),
	(6, NULL, 'INSERT', 'productos', 'SU-302', NULL, '{"sku": "SU-302", "marca": "Suspenflex", "nombre": "Rótula de dirección", "categoria": "Suspensión", "precio_cop": 98000, "proveedor_id": 4, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · rótula inferior · con tuerca", "garantia_meses": 6, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Spark GT y Beat (2011–2021)", "referencia_fabricante": "SF-R0117"}', '2026-12-02 01:40:16.475357+00'),
	(7, NULL, 'INSERT', 'productos', 'EL-401', NULL, '{"sku": "EL-401", "marca": "Voltara", "nombre": "Batería 12V 60Ah", "categoria": "Eléctrico", "precio_cop": 385000, "proveedor_id": 6, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "12V · 60Ah · 500 CCA · libre de mantenimiento", "garantia_meses": 12, "actualizado_por": null, "compatibilidad_texto": "Varios modelos · polaridad y borne según vehículo: confirmar con asesor", "referencia_fabricante": "VT-60-NS"}', '2026-12-02 01:40:16.475357+00'),
	(8, NULL, 'INSERT', 'productos', 'EL-402', NULL, '{"sku": "EL-402", "marca": "Voltara", "nombre": "Alternador", "categoria": "Eléctrico", "precio_cop": 690000, "proveedor_id": 6, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "90A · 12V · polea de 6 canales", "garantia_meses": 6, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Sail 1.4 (2013–2019) · conector de 3 pines", "referencia_fabricante": "VT-ALT90-S"}', '2026-12-02 01:40:16.475357+00'),
	(9, NULL, 'INSERT', 'productos', 'RE-501', NULL, '{"sku": "RE-501", "marca": "Termocar", "nombre": "Radiador", "categoria": "Refrigeración", "precio_cop": 475000, "proveedor_id": 5, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · aluminio/plástico · 2 filas", "garantia_meses": 6, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Spark GT y Beat (2011–2020) · transmisión mecánica", "referencia_fabricante": "TC-R1102"}', '2026-12-02 01:40:16.475357+00'),
	(10, NULL, 'INSERT', 'productos', 'RE-502', NULL, '{"sku": "RE-502", "marca": "Termocar", "nombre": "Termostato", "categoria": "Refrigeración", "precio_cop": 76000, "proveedor_id": 5, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · apertura 89 °C · con empaque", "garantia_meses": 3, "actualizado_por": null, "compatibilidad_texto": "Renault motor K4M 1.6 16V", "referencia_fabricante": "TC-T0089"}', '2026-12-02 01:40:16.475357+00'),
	(11, NULL, 'INSERT', 'productos', 'FI-601', NULL, '{"sku": "FI-601", "marca": "Filtrex", "nombre": "Filtro de aire", "categoria": "Filtros", "precio_cop": 59000, "proveedor_id": 2, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · panel · papel de alta retención", "garantia_meses": 3, "actualizado_por": null, "compatibilidad_texto": "Renault Logan, Sandero y Duster 1.6", "referencia_fabricante": "FX-A2215"}', '2026-12-02 01:40:16.475357+00'),
	(12, NULL, 'INSERT', 'productos', 'FI-602', NULL, '{"sku": "FI-602", "marca": "Filtrex", "nombre": "Filtro de combustible", "categoria": "Filtros", "precio_cop": 67000, "proveedor_id": 2, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "especificacion": "Unidad · metálico · conexión rápida", "garantia_meses": 3, "actualizado_por": null, "compatibilidad_texto": "Chevrolet Sail y Aveo · filtro en línea", "referencia_fabricante": "FX-C0710"}', '2026-12-02 01:40:16.475357+00'),
	(13, NULL, 'INSERT', 'existencias', 'FR-101', NULL, '{"sku": "FR-101", "ubicacion": "Estantería A-1", "stock_minimo": 15, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 82000, "tiempo_reposicion_dias": 3}', '2026-12-02 01:40:16.475357+00'),
	(14, NULL, 'INSERT', 'existencias', 'FR-102', NULL, '{"sku": "FR-102", "ubicacion": "Estantería A-2", "stock_minimo": 6, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 127000, "tiempo_reposicion_dias": 5}', '2026-12-02 01:40:16.475357+00'),
	(15, NULL, 'INSERT', 'existencias', 'MO-201', NULL, '{"sku": "MO-201", "ubicacion": "Estantería B-1", "stock_minimo": 20, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 28000, "tiempo_reposicion_dias": 7}', '2026-12-02 01:40:16.475357+00'),
	(16, NULL, 'INSERT', 'existencias', 'MO-202', NULL, '{"sku": "MO-202", "ubicacion": "Estantería B-2", "stock_minimo": 4, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 281000, "tiempo_reposicion_dias": 7}', '2026-12-02 01:40:16.475357+00'),
	(17, NULL, 'INSERT', 'existencias', 'SU-301', NULL, '{"sku": "SU-301", "ubicacion": "Estantería C-1", "stock_minimo": 8, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 180000, "tiempo_reposicion_dias": 7}', '2026-12-02 01:40:16.475357+00'),
	(18, NULL, 'INSERT', 'existencias', 'SU-302', NULL, '{"sku": "SU-302", "ubicacion": "Estantería C-2", "stock_minimo": 8, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 62000, "tiempo_reposicion_dias": 3}', '2026-12-02 01:40:16.475357+00'),
	(19, NULL, 'INSERT', 'existencias', 'EL-401', NULL, '{"sku": "EL-401", "ubicacion": "Jaula D (bajo llave)-1", "stock_minimo": 8, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 277000, "tiempo_reposicion_dias": 10}', '2026-12-02 01:40:16.475357+00'),
	(20, NULL, 'INSERT', 'existencias', 'EL-402', NULL, '{"sku": "EL-402", "ubicacion": "Jaula D (bajo llave)-2", "stock_minimo": 2, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 497000, "tiempo_reposicion_dias": 7}', '2026-12-02 01:40:16.475357+00'),
	(21, NULL, 'INSERT', 'existencias', 'RE-501', NULL, '{"sku": "RE-501", "ubicacion": "Estantería E-1", "stock_minimo": 4, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 314000, "tiempo_reposicion_dias": 10}', '2026-12-02 01:40:16.475357+00'),
	(22, NULL, 'INSERT', 'existencias', 'RE-502', NULL, '{"sku": "RE-502", "ubicacion": "Estantería E-2", "stock_minimo": 10, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 50000, "tiempo_reposicion_dias": 10}', '2026-12-02 01:40:16.475357+00'),
	(23, NULL, 'INSERT', 'existencias', 'FI-601', NULL, '{"sku": "FI-601", "ubicacion": "Estantería F-1", "stock_minimo": 15, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 34000, "tiempo_reposicion_dias": 10}', '2026-12-02 01:40:16.475357+00'),
	(24, NULL, 'INSERT', 'existencias', 'FI-602', NULL, '{"sku": "FI-602", "ubicacion": "Estantería F-2", "stock_minimo": 10, "actualizado_en": "2026-12-02T01:40:16.475357+00:00", "actualizado_por": null, "costo_promedio_cop": 39000, "tiempo_reposicion_dias": 3}', '2026-12-02 01:40:16.475357+00'),
	(25, NULL, 'INSERT', 'conteos_inventario', '1', NULL, '{"sku": "FR-101", "nota": "Conteo del expediente (INV-01)", "conteo_id": 1, "diferencia": -16, "fecha_conteo": "2026-09-30", "stock_fisico": 12, "registrado_por": null, "stock_registrado": 28, "ultima_actualizacion_hoja": "2026-09-29"}', '2026-12-02 01:40:16.475357+00'),
	(26, NULL, 'INSERT', 'conteos_inventario', '2', NULL, '{"sku": "FR-102", "nota": "Conteo del expediente (INV-01)", "conteo_id": 2, "diferencia": -3, "fecha_conteo": "2026-09-30", "stock_fisico": 9, "registrado_por": null, "stock_registrado": 12, "ultima_actualizacion_hoja": "2026-09-29"}', '2026-12-02 01:40:16.475357+00'),
	(27, NULL, 'INSERT', 'conteos_inventario', '3', NULL, '{"sku": "MO-201", "nota": "Conteo del expediente (INV-01)", "conteo_id": 3, "diferencia": -47, "fecha_conteo": "2026-09-30", "stock_fisico": 18, "registrado_por": null, "stock_registrado": 65, "ultima_actualizacion_hoja": "2026-09-12"}', '2026-12-02 01:40:16.475357+00'),
	(28, NULL, 'INSERT', 'conteos_inventario', '4', NULL, '{"sku": "MO-202", "nota": "Conteo del expediente (INV-01)", "conteo_id": 4, "diferencia": 1, "fecha_conteo": "2026-09-30", "stock_fisico": 8, "registrado_por": null, "stock_registrado": 7, "ultima_actualizacion_hoja": "2026-09-30"}', '2026-12-02 01:40:16.475357+00'),
	(29, NULL, 'INSERT', 'conteos_inventario', '5', NULL, '{"sku": "SU-301", "nota": "Conteo del expediente (INV-01)", "conteo_id": 5, "diferencia": -8, "fecha_conteo": "2026-09-30", "stock_fisico": 11, "registrado_por": null, "stock_registrado": 19, "ultima_actualizacion_hoja": "2026-09-26"}', '2026-12-02 01:40:16.475357+00'),
	(30, NULL, 'INSERT', 'conteos_inventario', '6', NULL, '{"sku": "SU-302", "nota": "Conteo del expediente (INV-01)", "conteo_id": 6, "diferencia": -12, "fecha_conteo": "2026-09-30", "stock_fisico": 10, "registrado_por": null, "stock_registrado": 22, "ultima_actualizacion_hoja": "2026-09-26"}', '2026-12-02 01:40:16.475357+00'),
	(31, NULL, 'INSERT', 'conteos_inventario', '7', NULL, '{"sku": "EL-401", "nota": "Conteo del expediente (INV-01)", "conteo_id": 7, "diferencia": -2, "fecha_conteo": "2026-09-30", "stock_fisico": 7, "registrado_por": null, "stock_registrado": 9, "ultima_actualizacion_hoja": "2026-09-19"}', '2026-12-02 01:40:16.475357+00'),
	(32, NULL, 'INSERT', 'conteos_inventario', '8', NULL, '{"sku": "EL-402", "nota": "Conteo del expediente (INV-01)", "conteo_id": 8, "diferencia": 1, "fecha_conteo": "2026-09-30", "stock_fisico": 5, "registrado_por": null, "stock_registrado": 4, "ultima_actualizacion_hoja": "2026-09-30"}', '2026-12-02 01:40:16.475357+00'),
	(33, NULL, 'INSERT', 'conteos_inventario', '9', NULL, '{"sku": "RE-501", "nota": "Conteo del expediente (INV-01)", "conteo_id": 9, "diferencia": -2, "fecha_conteo": "2026-09-30", "stock_fisico": 6, "registrado_por": null, "stock_registrado": 8, "ultima_actualizacion_hoja": "2026-09-26"}', '2026-12-02 01:40:16.475357+00'),
	(34, NULL, 'INSERT', 'conteos_inventario', '10', NULL, '{"sku": "RE-502", "nota": "Conteo del expediente (INV-01)", "conteo_id": 10, "diferencia": -22, "fecha_conteo": "2026-09-30", "stock_fisico": 12, "registrado_por": null, "stock_registrado": 34, "ultima_actualizacion_hoja": "2026-09-05"}', '2026-12-02 01:40:16.475357+00'),
	(35, NULL, 'INSERT', 'conteos_inventario', '11', NULL, '{"sku": "FI-601", "nota": "Conteo del expediente (INV-01)", "conteo_id": 11, "diferencia": -30, "fecha_conteo": "2026-09-30", "stock_fisico": 15, "registrado_por": null, "stock_registrado": 45, "ultima_actualizacion_hoja": "2026-09-12"}', '2026-12-02 01:40:16.475357+00'),
	(36, NULL, 'INSERT', 'conteos_inventario', '12', NULL, '{"sku": "FI-602", "nota": "Conteo del expediente (INV-01)", "conteo_id": 12, "diferencia": -17, "fecha_conteo": "2026-09-30", "stock_fisico": 14, "registrado_por": null, "stock_registrado": 31, "ultima_actualizacion_hoja": "2026-09-29"}', '2026-12-02 01:40:16.475357+00');


--
-- Data for Name: calidad_datos; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.calidad_datos (calidad_id, regla, tabla, registro_id, detalle, creado_en) OVERRIDING SYSTEM VALUE VALUES
	(1, 'D-1', 'clientes', 'C010', 'Primera actividad el 2026-07-09, antes de la fecha de registro (2026-07-14)', '2026-12-02 01:40:16.475357+00'),
	(2, 'D-2', 'clientes', 'C009', 'Sin fecha de registro; ver primer_contacto en v_clientes', '2026-12-02 01:40:16.475357+00'),
	(3, 'D-3', 'clientes', 'C012', 'Sin ciudad ni zona', '2026-12-02 01:40:16.475357+00'),
	(4, 'D-4', 'hist_cotizaciones', NULL, 'horas_respuesta solo toma 9 valores distintos: es lo que anotó el asesor, no una medida', '2026-12-02 01:40:16.475357+00'),
	(5, 'D-5', 'hist_cotizaciones', 'Q004', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(6, 'D-5', 'hist_cotizaciones', 'Q005', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(7, 'D-5', 'hist_cotizaciones', 'Q014', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(8, 'D-5', 'hist_cotizaciones', 'Q031', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(9, 'D-5', 'hist_cotizaciones', 'Q048', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(10, 'D-5', 'hist_cotizaciones', 'Q063', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(11, 'D-5', 'hist_cotizaciones', 'Q077', 'Sin hora de envío del precio; estado Perdida', '2026-12-02 01:40:16.475357+00'),
	(12, 'D-6', 'hist_interacciones', 'I0033', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(13, 'D-6', 'hist_interacciones', 'I0035', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(14, 'D-6', 'hist_interacciones', 'I0064', 'Sin asesor; resultado: Cotización registrada', '2026-12-02 01:40:16.475357+00'),
	(15, 'D-6', 'hist_interacciones', 'I0094', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(16, 'D-6', 'hist_interacciones', 'I0100', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(17, 'D-6', 'hist_interacciones', 'I0115', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(18, 'D-6', 'hist_interacciones', 'I0120', 'Sin asesor; resultado: Llamada no contestada', '2026-12-02 01:40:16.475357+00'),
	(19, 'D-6', 'hist_interacciones', 'I0123', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(20, 'D-6', 'hist_interacciones', 'I0126', 'Sin asesor; resultado: Cotización registrada', '2026-12-02 01:40:16.475357+00'),
	(21, 'D-6', 'hist_interacciones', 'I0139', 'Sin asesor; resultado: Registrada como PQR-08', '2026-12-02 01:40:16.475357+00'),
	(22, 'D-6', 'hist_interacciones', 'I0145', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(23, 'D-6', 'hist_interacciones', 'I0146', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(24, 'D-6', 'hist_interacciones', 'I0159', 'Sin asesor; resultado: Llamada no contestada', '2026-12-02 01:40:16.475357+00'),
	(25, 'D-6', 'hist_interacciones', 'I0175', 'Sin asesor; resultado: Cotización registrada', '2026-12-02 01:40:16.475357+00'),
	(26, 'D-6', 'hist_interacciones', 'I0177', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(27, 'D-6', 'hist_interacciones', 'I0182', 'Sin asesor; resultado: Sin respuesta registrada', '2026-12-02 01:40:16.475357+00'),
	(28, 'D-7', 'hist_pqr', 'PQR-08', 'PQR abierta sin responsable', '2026-12-02 01:40:16.475357+00'),
	(29, 'D-8', 'hist_interacciones', 'I0204', 'Fecha 2026-10-03 fuera del periodo jul–sep 2026', '2026-12-02 01:40:16.475357+00'),
	(30, 'D-9', 'hist_publicaciones', 'P01', 'Publica $119.000, que no es el precio de lista de ninguna referencia', '2026-12-02 01:40:16.475357+00'),
	(31, 'D-9', 'hist_publicaciones', 'P04', 'Publica $119.000, que no es el precio de lista de ninguna referencia', '2026-12-02 01:40:16.475357+00'),
	(32, 'D-10', 'hist_publicaciones', 'P02', 'Mismo texto que P03', '2026-12-02 01:40:16.475357+00'),
	(33, 'D-10', 'hist_publicaciones', 'P03', 'Mismo texto que P02', '2026-12-02 01:40:16.475357+00'),
	(34, 'D-10', 'hist_publicaciones', 'P13', 'Mismo texto que P21', '2026-12-02 01:40:16.475357+00'),
	(35, 'D-10', 'hist_publicaciones', 'P21', 'Mismo texto que P13', '2026-12-02 01:40:16.475357+00'),
	(36, 'D-11', 'campanas', 'CMP-03', 'Métricas con otra definición, no comparables entre campañas: Alcance = contactos en la lista; interacciones = mensajes leídos con respuesta. 3 envíos.', '2026-12-02 01:40:16.475357+00'),
	(37, 'D-11', 'campanas', 'CMP-04', 'Métricas con otra definición, no comparables entre campañas: Alcance = vistas del perfil; interacciones = llamadas (214) + solicitudes de ruta (298); clics = clics al sitio web (redirige a WhatsApp).', '2026-12-02 01:40:16.475357+00'),
	(38, 'D-12', 'conteos_inventario', 'MO-201', 'Hoja sin actualizar 18 días antes del conteo; diferencia -47 unidades (-72 %)', '2026-12-02 01:40:16.475357+00'),
	(39, 'D-12', 'conteos_inventario', 'EL-401', 'Hoja sin actualizar 11 días antes del conteo; diferencia -2 unidades (-22 %)', '2026-12-02 01:40:16.475357+00'),
	(40, 'D-12', 'conteos_inventario', 'RE-502', 'Hoja sin actualizar 25 días antes del conteo; diferencia -22 unidades (-65 %)', '2026-12-02 01:40:16.475357+00'),
	(41, 'D-12', 'conteos_inventario', 'FI-601', 'Hoja sin actualizar 18 días antes del conteo; diferencia -30 unidades (-67 %)', '2026-12-02 01:40:16.475357+00'),
	(42, 'D-13', 'clientes', 'C008', 'canal_preferido = Google es un origen, no un canal de atención (B5)', '2026-12-02 01:40:16.475357+00'),
	(43, 'D-13', 'clientes', 'C010', 'canal_preferido = Google es un origen, no un canal de atención (B5)', '2026-12-02 01:40:16.475357+00'),
	(44, 'D-14', 'accesos', 'E05', 'La matriz de accesos da WhatsApp Business «compartido» a los tres asesores, pero TEC-01 dice que lo usan Valentina y Andrés; Jhon Fredy atiende por su WhatsApp personal.', '2026-12-02 01:47:29.494457+00'),
	(45, 'D-15', 'accesos', 'E04', 'La matriz de accesos dice que los asesores no tienen acceso a redes sociales, pero TEC-01 y el perfil de Valentina dicen que ella atiende los mensajes de Instagram con la cuenta compartida.', '2026-12-02 01:47:29.494457+00'),
	(46, 'D-16', 'herramientas', 'Correo ventas', 'TEC-01 dice que el buzón de ventas lo comparten tres personas; la matriz de accesos se lo da a cuatro (coordinadora y tres asesores).', '2026-12-02 01:47:29.494457+00');


--
-- Data for Name: campanas; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.campanas (campana_id, codigo_enlace, nombre, canal, tipo, fecha_inicio, fecha_fin, objetivo_declarado, inversion_cop, alcance, interacciones, clics, mensajes_recibidos_plataforma, nota_medicion) VALUES
	('CMP-01', NULL, 'Vacaciones: revisa tus frenos', 'Instagram', 'Pauta', '2026-07-01', '2026-07-21', 'Aumentar mensajes por frenos', 650000, 16409, 557, 196, 68, 'Métricas tomadas del administrador de anuncios. Sin etiquetas de seguimiento hacia WhatsApp.'),
	('CMP-02', NULL, 'Temporada de lluvias: baterías', 'Instagram y Facebook', 'Pauta', '2026-08-01', '2026-08-20', 'Dar a conocer la línea de baterías', 850000, 26181, 855, 312, 108, 'Métricas tomadas del administrador de anuncios. Sin etiquetas de seguimiento hacia WhatsApp.'),
	('CMP-03', NULL, 'Descuentos por volumen para talleres', 'WhatsApp (lista de difusión)', 'Difusión', '2026-08-15', '2026-09-15', 'Reactivar compras de talleres', 0, 142, 61, NULL, 38, 'Alcance = contactos en la lista; interacciones = mensajes leídos con respuesta. 3 envíos.'),
	('CMP-04', NULL, 'Perfil de empresa en Google', 'Google', 'Perfil local', '2026-07-01', '2026-09-30', 'Presencia local en búsquedas', 0, 6840, 512, 389, 0, 'Alcance = vistas del perfil; interacciones = llamadas (214) + solicitudes de ruta (298); clics = clics al sitio web (redirige a WhatsApp).'),
	('CMP-05', NULL, 'Contenido orgánico', 'Instagram y Facebook', 'Orgánico', '2026-07-01', '2026-09-30', 'Mantener presencia en redes', 0, 19323, 1099, 97, 28, 'Una publicación sin dato de clics en la exportación.');


--
-- Data for Name: clientes; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.clientes (cliente_id, nombre, segmento, canal_preferido, ciudad, zona, fecha_registro, vehiculo_marca, vehiculo_linea, vehiculo_anio, especialidad, condicion_pago, dias_credito, correo, autoriza_datos, autoriza_datos_en, creado_en) VALUES
	('C001', 'Taller La 80', 'Taller', 'WhatsApp', 'Medellín', 'Belén', '2014-03-10', NULL, NULL, NULL, 'Mecánica general · Mazda, Chevrolet, Renault', 'Crédito', 30, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C002', 'Mecánica Rápida Norte', 'Taller', 'WhatsApp', 'Bello', 'Niquía', '2017-06-02', NULL, NULL, NULL, 'Frenos y suspensión', 'Contado', 0, NULL, NULL, NULL, '2026-12-02 01:40:16.475357+00'),
	('C003', 'AutoServicio Centro', 'Taller', 'Teléfono', 'Medellín', 'La Candelaria', '2011-09-15', NULL, NULL, NULL, 'Mantenimiento de flotas pequeñas', 'Crédito', 30, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C004', 'Taller Ruta 65', 'Taller', 'WhatsApp', 'Itagüí', 'Santa María', '2019-01-21', NULL, NULL, NULL, 'Mecánica general y sincronización', 'Crédito', 15, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C005', 'Diagnóstico Motor Plus', 'Taller', 'Correo', 'Envigado', 'Zona Centro', '2020-10-05', NULL, NULL, NULL, 'Diagnóstico electrónico y motor', 'Crédito', 30, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C006', 'Laura Gómez', 'Particular', 'Instagram', 'Medellín', 'Laureles', '2026-07-01', 'Renault', 'Sandero', 2016, NULL, 'Contado', 0, NULL, NULL, NULL, '2026-12-02 01:40:16.475357+00'),
	('C007', 'Daniel Torres', 'Particular', 'WhatsApp', 'Sabaneta', 'Aves María', '2025-11-03', 'Kia', 'Picanto', 2019, NULL, 'Contado', 0, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C008', 'María Restrepo', 'Particular', 'Google', 'Envigado', 'El Portal', '2026-07-04', 'Nissan', 'March', 2017, NULL, 'Contado', 0, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C009', 'Julián Álvarez', 'Particular', 'Instagram', 'Medellín', 'Manrique', NULL, 'Renault', 'Logan', 2015, NULL, 'Contado', 0, NULL, NULL, NULL, '2026-12-02 01:40:16.475357+00'),
	('C010', 'Camila Pérez', 'Particular', 'Google', 'Itagüí', 'Ditaires', '2026-07-14', 'Mazda', '2', 2020, NULL, 'Contado', 0, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C011', 'Taller 24 Horas', 'Taller', 'WhatsApp', 'Medellín', 'Guayabal', '2016-04-11', NULL, NULL, NULL, 'Servicio 24 horas · grúa y mecánica rápida', 'Contado', 0, NULL, true, NULL, '2026-12-02 01:40:16.475357+00'),
	('C012', 'Santiago Ruiz', 'Particular', 'WhatsApp', NULL, NULL, '2026-07-26', 'Toyota', 'Hilux', 2014, NULL, 'Contado', 0, NULL, NULL, NULL, '2026-12-02 01:40:16.475357+00');


--
-- Data for Name: solicitudes; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: cierres; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: proveedores; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.proveedores (proveedor_id, nombre) OVERRIDING SYSTEM VALUE VALUES
	(1, 'Distribuidora Andina de Frenos'),
	(2, 'Importadora Filtros del Valle'),
	(3, 'Motrix Colombia'),
	(4, 'Suspenflex Andina'),
	(5, 'Termocar S.A.S.'),
	(6, 'Voltara Baterías');


--
-- Data for Name: productos; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.productos (sku, nombre, categoria, precio_cop, marca, referencia_fabricante, compatibilidad_texto, especificacion, garantia_meses, proveedor_id, actualizado_en, actualizado_por) VALUES
	('FR-101', 'Pastillas de freno delanteras', 'Frenos', 128000, 'Frenotec', 'FT-D1729', 'Mazda 3 (2014–2019); Mazda 2 (2015–2020); CX-30 (2020–2022)', 'Juego x4 · compuesto semimetálico · con sensor acústico', 6, 1, '2026-12-02 01:40:16.475357+00', NULL),
	('FR-102', 'Disco de freno ventilado', 'Frenos', 198000, 'Frenotec', 'FT-DV2580', 'Renault Logan y Sandero (2013–2020); Duster 4x2 (2012–2019)', 'Unidad · diámetro 259 mm · ventilado', 6, 1, '2026-12-02 01:40:16.475357+00', NULL),
	('MO-201', 'Filtro de aceite', 'Motor', 42000, 'Filtrex', 'FX-O3416', 'Chevrolet Spark, Sail y Aveo; Renault 1.4/1.6 (rosca 3/4-16 UNF)', 'Unidad · rosca 3/4-16 · válvula antidrenaje', 3, 2, '2026-12-02 01:40:16.475357+00', NULL),
	('MO-202', 'Kit de distribución', 'Motor', 420000, 'Motrix', 'MX-KT1400', 'Chevrolet Sail 1.4 (2011–2019); Aveo 1.4/1.6 (2008–2017)', 'Kit · correa + tensor + polea guía', 12, 3, '2026-12-02 01:40:16.475357+00', NULL),
	('SU-301', 'Amortiguador delantero', 'Suspensión', 286000, 'Suspenflex', 'SF-A3320', 'Renault Sandero y Logan (2012–2019) · delantero, aplica ambos lados', 'Unidad · tipo McPherson · gas', 12, 4, '2026-12-02 01:40:16.475357+00', NULL),
	('SU-302', 'Rótula de dirección', 'Suspensión', 98000, 'Suspenflex', 'SF-R0117', 'Chevrolet Spark GT y Beat (2011–2021)', 'Unidad · rótula inferior · con tuerca', 6, 4, '2026-12-02 01:40:16.475357+00', NULL),
	('EL-401', 'Batería 12V 60Ah', 'Eléctrico', 385000, 'Voltara', 'VT-60-NS', 'Varios modelos · polaridad y borne según vehículo: confirmar con asesor', '12V · 60Ah · 500 CCA · libre de mantenimiento', 12, 6, '2026-12-02 01:40:16.475357+00', NULL),
	('EL-402', 'Alternador', 'Eléctrico', 690000, 'Voltara', 'VT-ALT90-S', 'Chevrolet Sail 1.4 (2013–2019) · conector de 3 pines', '90A · 12V · polea de 6 canales', 6, 6, '2026-12-02 01:40:16.475357+00', NULL),
	('RE-501', 'Radiador', 'Refrigeración', 475000, 'Termocar', 'TC-R1102', 'Chevrolet Spark GT y Beat (2011–2020) · transmisión mecánica', 'Unidad · aluminio/plástico · 2 filas', 6, 5, '2026-12-02 01:40:16.475357+00', NULL),
	('RE-502', 'Termostato', 'Refrigeración', 76000, 'Termocar', 'TC-T0089', 'Renault motor K4M 1.6 16V', 'Unidad · apertura 89 °C · con empaque', 3, 5, '2026-12-02 01:40:16.475357+00', NULL),
	('FI-601', 'Filtro de aire', 'Filtros', 59000, 'Filtrex', 'FX-A2215', 'Renault Logan, Sandero y Duster 1.6', 'Unidad · panel · papel de alta retención', 3, 2, '2026-12-02 01:40:16.475357+00', NULL),
	('FI-602', 'Filtro de combustible', 'Filtros', 67000, 'Filtrex', 'FX-C0710', 'Chevrolet Sail y Aveo · filtro en línea', 'Unidad · metálico · conexión rápida', 3, 2, '2026-12-02 01:40:16.475357+00', NULL);


--
-- Data for Name: compatibilidades; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.compatibilidades (compatibilidad_id, sku, marca_vehiculo, linea, anio_desde, anio_hasta, motor, nota, requiere_asesor) OVERRIDING SYSTEM VALUE VALUES
	(1, 'FR-101', 'Mazda', '3', 2014, 2019, NULL, NULL, false),
	(2, 'FR-101', 'Mazda', '2', 2015, 2020, NULL, NULL, false),
	(3, 'FR-101', 'Mazda', 'CX-30', 2020, 2022, NULL, NULL, false),
	(4, 'FR-102', 'Renault', 'Logan', 2013, 2020, NULL, NULL, false),
	(5, 'FR-102', 'Renault', 'Sandero', 2013, 2020, NULL, NULL, false),
	(6, 'FR-102', 'Renault', 'Duster', 2012, 2019, NULL, '4x2', false),
	(7, 'MO-201', 'Chevrolet', 'Spark', NULL, NULL, NULL, 'Rosca 3/4-16 UNF', true),
	(8, 'MO-201', 'Chevrolet', 'Sail', NULL, NULL, NULL, 'Rosca 3/4-16 UNF', true),
	(9, 'MO-201', 'Chevrolet', 'Aveo', NULL, NULL, NULL, 'Rosca 3/4-16 UNF', true),
	(10, 'MO-201', 'Renault', NULL, NULL, NULL, '1.4/1.6', 'Rosca 3/4-16 UNF', true),
	(11, 'MO-202', 'Chevrolet', 'Sail', 2011, 2019, '1.4', NULL, false),
	(12, 'MO-202', 'Chevrolet', 'Aveo', 2008, 2017, '1.4/1.6', NULL, false),
	(13, 'SU-301', 'Renault', 'Sandero', 2012, 2019, NULL, 'Delantero, aplica ambos lados', false),
	(14, 'SU-301', 'Renault', 'Logan', 2012, 2019, NULL, 'Delantero, aplica ambos lados', false),
	(15, 'SU-302', 'Chevrolet', 'Spark GT', 2011, 2021, NULL, NULL, false),
	(16, 'SU-302', 'Chevrolet', 'Beat', 2011, 2021, NULL, NULL, false),
	(17, 'EL-401', NULL, NULL, NULL, NULL, NULL, 'Varios modelos: polaridad y borne según vehículo', true),
	(18, 'EL-402', 'Chevrolet', 'Sail', 2013, 2019, '1.4', 'Conector de 3 pines', false),
	(19, 'RE-501', 'Chevrolet', 'Spark GT', 2011, 2020, NULL, 'Transmisión mecánica', false),
	(20, 'RE-501', 'Chevrolet', 'Beat', 2011, 2020, NULL, 'Transmisión mecánica', false),
	(21, 'RE-502', 'Renault', NULL, NULL, NULL, 'K4M 1.6 16V', NULL, true),
	(22, 'FI-601', 'Renault', 'Logan', NULL, NULL, '1.6', NULL, true),
	(23, 'FI-601', 'Renault', 'Sandero', NULL, NULL, '1.6', NULL, true),
	(24, 'FI-601', 'Renault', 'Duster', NULL, NULL, '1.6', NULL, true),
	(25, 'FI-602', 'Chevrolet', 'Sail', NULL, NULL, NULL, 'Filtro en línea', true),
	(26, 'FI-602', 'Chevrolet', 'Aveo', NULL, NULL, NULL, 'Filtro en línea', true);


--
-- Data for Name: conocimiento; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: conteos_inventario; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.conteos_inventario (conteo_id, sku, fecha_conteo, stock_registrado, stock_fisico, ultima_actualizacion_hoja, registrado_por, nota) OVERRIDING SYSTEM VALUE VALUES
	(1, 'FR-101', '2026-09-30', 28, 12, '2026-09-29', NULL, 'Conteo del expediente (INV-01)'),
	(2, 'FR-102', '2026-09-30', 12, 9, '2026-09-29', NULL, 'Conteo del expediente (INV-01)'),
	(3, 'MO-201', '2026-09-30', 65, 18, '2026-09-12', NULL, 'Conteo del expediente (INV-01)'),
	(4, 'MO-202', '2026-09-30', 7, 8, '2026-09-30', NULL, 'Conteo del expediente (INV-01)'),
	(5, 'SU-301', '2026-09-30', 19, 11, '2026-09-26', NULL, 'Conteo del expediente (INV-01)'),
	(6, 'SU-302', '2026-09-30', 22, 10, '2026-09-26', NULL, 'Conteo del expediente (INV-01)'),
	(7, 'EL-401', '2026-09-30', 9, 7, '2026-09-19', NULL, 'Conteo del expediente (INV-01)'),
	(8, 'EL-402', '2026-09-30', 4, 5, '2026-09-30', NULL, 'Conteo del expediente (INV-01)'),
	(9, 'RE-501', '2026-09-30', 8, 6, '2026-09-26', NULL, 'Conteo del expediente (INV-01)'),
	(10, 'RE-502', '2026-09-30', 34, 12, '2026-09-05', NULL, 'Conteo del expediente (INV-01)'),
	(11, 'FI-601', '2026-09-30', 45, 15, '2026-09-12', NULL, 'Conteo del expediente (INV-01)'),
	(12, 'FI-602', '2026-09-30', 31, 14, '2026-09-29', NULL, 'Conteo del expediente (INV-01)');


--
-- Data for Name: empleado_herramientas; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.empleado_herramientas (empleado_id, herramienta_id, detalle) VALUES
	('E01', 1, NULL),
	('E01', 2, 'Consulta'),
	('E01', 3, NULL),
	('E02', 4, NULL),
	('E02', 6, NULL),
	('E02', 10, NULL),
	('E03', 14, NULL),
	('E03', 18, NULL),
	('E03', 5, NULL),
	('E04', 16, NULL),
	('E04', 9, NULL),
	('E04', 17, NULL),
	('E04', 4, NULL),
	('E05', 10, NULL),
	('E05', 21, NULL),
	('E05', 6, NULL),
	('E06', 15, NULL),
	('E06', 5, NULL),
	('E06', 22, NULL),
	('E07', 20, NULL),
	('E07', 17, NULL),
	('E07', 23, NULL),
	('E08', 2, NULL),
	('E08', 7, NULL),
	('E08', 19, NULL),
	('E09', 11, NULL),
	('E09', 12, NULL),
	('E09', 13, NULL);


--
-- Data for Name: etapas_proceso; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.etapas_proceso (etapa, nombre, participa_cliente) VALUES
	(1, 'El cliente identifica la necesidad', true),
	(2, 'Contacta a Carsystem', true),
	(3, 'Un asesor recibe la solicitud', false),
	(4, 'Se identifica el vehículo y la referencia', false),
	(5, 'Se consulta el inventario', false),
	(6, 'Se prepara la cotización', false),
	(7, 'Se confirma o se pierde la venta', true),
	(8, 'Se prepara y entrega el pedido', false),
	(9, 'Se realiza seguimiento al cliente', false);


--
-- Data for Name: etapa_responsables; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.etapa_responsables (etapa, empleado_id, via_grupo) VALUES
	(2, 'E03', true),
	(2, 'E04', true),
	(2, 'E05', true),
	(4, 'E03', true),
	(4, 'E04', true),
	(4, 'E05', true),
	(5, 'E03', true),
	(5, 'E04', true),
	(5, 'E05', true),
	(6, 'E03', true),
	(6, 'E04', true),
	(6, 'E05', true),
	(7, 'E03', true),
	(7, 'E04', true),
	(7, 'E05', true),
	(9, 'E03', true),
	(9, 'E04', true),
	(9, 'E05', true),
	(3, 'E03', false),
	(3, 'E04', false),
	(3, 'E05', false),
	(3, 'E02', false),
	(4, 'E06', false),
	(5, 'E06', false),
	(5, 'E07', false),
	(6, 'E02', false),
	(7, 'E08', false),
	(8, 'E06', false),
	(8, 'E07', false),
	(8, 'E08', false),
	(9, 'E02', false),
	(9, 'E06', false);


--
-- Data for Name: existencias; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.existencias (sku, ubicacion, stock_minimo, tiempo_reposicion_dias, costo_promedio_cop, actualizado_en, actualizado_por) VALUES
	('FR-101', 'Estantería A-1', 15, 3, 82000, '2026-12-02 01:40:16.475357+00', NULL),
	('FR-102', 'Estantería A-2', 6, 5, 127000, '2026-12-02 01:40:16.475357+00', NULL),
	('MO-201', 'Estantería B-1', 20, 7, 28000, '2026-12-02 01:40:16.475357+00', NULL),
	('MO-202', 'Estantería B-2', 4, 7, 281000, '2026-12-02 01:40:16.475357+00', NULL),
	('SU-301', 'Estantería C-1', 8, 7, 180000, '2026-12-02 01:40:16.475357+00', NULL),
	('SU-302', 'Estantería C-2', 8, 3, 62000, '2026-12-02 01:40:16.475357+00', NULL),
	('EL-401', 'Jaula D (bajo llave)-1', 8, 10, 277000, '2026-12-02 01:40:16.475357+00', NULL),
	('EL-402', 'Jaula D (bajo llave)-2', 2, 7, 497000, '2026-12-02 01:40:16.475357+00', NULL),
	('RE-501', 'Estantería E-1', 4, 10, 314000, '2026-12-02 01:40:16.475357+00', NULL),
	('RE-502', 'Estantería E-2', 10, 10, 50000, '2026-12-02 01:40:16.475357+00', NULL),
	('FI-601', 'Estantería F-1', 15, 10, 34000, '2026-12-02 01:40:16.475357+00', NULL),
	('FI-602', 'Estantería F-2', 10, 3, 39000, '2026-12-02 01:40:16.475357+00', NULL);


--
-- Data for Name: festivos; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.festivos (fecha, nombre) VALUES
	('2026-07-20', 'Día de la Independencia'),
	('2026-08-07', 'Batalla de Boyacá'),
	('2026-08-17', 'Asunción de la Virgen (trasladado)'),
	('2026-10-12', 'Día de la Raza'),
	('2026-11-02', 'Todos los Santos (trasladado)'),
	('2026-11-16', 'Independencia de Cartagena (trasladado)'),
	('2026-12-08', 'Inmaculada Concepción'),
	('2026-12-25', 'Navidad');


--
-- Data for Name: hist_cotizaciones; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.hist_cotizaciones (cotizacion_id, fecha, cliente_id, sku, cantidad, canal, horas_respuesta, estado, motivo_perdida, campana_id, origen_contacto, first_message_at, first_reply_at, price_sent_at) VALUES
	('Q001', '2026-08-03', 'C004', 'SU-302', 2, 'WhatsApp', 4.0, 'Ganada', NULL, NULL, 'No registrado', '2026-08-03 12:50:00+00', '2026-08-03 16:50:00+00', '2026-08-03 19:10:00+00'),
	('Q002', '2026-07-21', 'C009', 'FI-601', 1, 'Teléfono', 1.2, 'Ganada', NULL, 'CMP-01', 'Pauta Instagram', '2026-07-21 18:55:00+00', '2026-07-21 20:07:00+00', '2026-07-21 20:07:00+00'),
	('Q003', '2026-07-16', 'C010', 'SU-302', 4, 'WhatsApp', 4.0, 'Ganada', NULL, 'CMP-04', 'Perfil de Google', '2026-07-16 13:20:00+00', '2026-07-16 17:20:00+00', '2026-07-16 18:00:00+00'),
	('Q004', '2026-08-21', 'C010', 'EL-402', 1, 'Mostrador', 0.8, 'Perdida', 'No registrado', 'CMP-04', 'Perfil de Google', '2026-08-21 17:51:00+00', '2026-08-21 18:39:00+00', NULL),
	('Q005', '2026-09-13', 'C010', 'FI-601', 4, 'Teléfono', 1.2, 'Perdida', 'No registrado', 'CMP-04', 'Perfil de Google', '2026-09-13 20:10:00+00', '2026-09-13 21:22:00+00', NULL),
	('Q006', '2026-09-04', 'C011', 'MO-202', 3, 'WhatsApp', 2.5, 'Ganada', NULL, 'CMP-03', 'Difusión WhatsApp talleres', '2026-09-04 14:35:00+00', '2026-09-04 17:05:00+00', '2026-09-04 18:40:00+00'),
	('Q007', '2026-09-03', 'C005', 'FR-102', 1, 'WhatsApp', 0.8, 'Ganada', NULL, NULL, 'Referido', '2026-09-03 17:56:00+00', '2026-09-03 18:44:00+00', '2026-09-03 20:19:00+00'),
	('Q008', '2026-07-04', 'C003', 'FI-602', 4, 'WhatsApp', 20.0, 'Perdida', 'Sin seguimiento', NULL, 'Cliente recurrente', '2026-07-04 17:41:00+00', '2026-07-05 13:41:00+00', '2026-07-05 13:41:00+00'),
	('Q009', '2026-09-26', 'C003', 'RE-501', 4, 'WhatsApp', 4.0, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-09-26 13:35:00+00', '2026-09-26 17:35:00+00', '2026-09-26 18:00:00+00'),
	('Q010', '2026-08-23', 'C010', 'FR-102', 4, 'WhatsApp', 9.0, 'Perdida', 'Compró a competidor', 'CMP-04', 'Perfil de Google', '2026-08-24 02:57:00+00', '2026-08-24 11:57:00+00', '2026-08-24 11:57:00+00'),
	('Q011', '2026-07-09', 'C010', 'MO-201', 4, 'WhatsApp', 4.0, 'Perdida', 'Respuesta tardía', NULL, 'No registrado', '2026-07-09 13:26:00+00', '2026-07-09 17:26:00+00', '2026-07-11 01:26:00+00'),
	('Q012', '2026-08-24', 'C001', 'SU-302', 3, 'Instagram', 6.5, 'Perdida', 'Precio', NULL, 'Cliente recurrente', '2026-08-24 11:24:00+00', '2026-08-24 17:54:00+00', '2026-08-24 18:19:00+00'),
	('Q013', '2026-08-08', 'C009', 'MO-202', 1, 'WhatsApp', 20.0, 'Perdida', 'Precio', 'CMP-02', 'Pauta Instagram', '2026-08-08 17:20:00+00', '2026-08-09 13:20:00+00', '2026-08-09 14:55:00+00'),
	('Q014', '2026-08-19', 'C002', 'FR-101', 3, 'WhatsApp', 0.4, 'Perdida', 'Compró a competidor', NULL, 'Cliente recurrente', '2026-08-19 13:12:00+00', '2026-08-19 13:36:00+00', NULL),
	('Q015', '2026-09-05', 'C006', 'SU-301', 2, 'WhatsApp', 1.2, 'Perdida', 'Respuesta tardía', 'CMP-05', 'Publicación Instagram', '2026-09-05 14:05:00+00', '2026-09-05 15:17:00+00', '2026-09-07 16:40:00+00'),
	('Q016', '2026-08-02', 'C009', 'SU-301', 3, 'WhatsApp', 2.5, 'Perdida', 'Precio', 'CMP-02', 'Pauta Instagram', '2026-08-02 17:51:00+00', '2026-08-02 20:21:00+00', '2026-08-02 22:41:00+00'),
	('Q017', '2026-08-17', 'C001', 'RE-501', 2, 'Mostrador', 1.2, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-17 13:48:00+00', '2026-08-17 15:00:00+00', '2026-08-17 15:00:00+00'),
	('Q018', '2026-08-16', 'C008', 'EL-401', 4, 'WhatsApp', 9.0, 'Perdida', 'Precio', NULL, 'No registrado', '2026-08-17 03:16:00+00', '2026-08-17 12:16:00+00', '2026-08-17 13:16:00+00'),
	('Q019', '2026-09-17', 'C001', 'MO-202', 1, 'Teléfono', 9.0, 'Perdida', 'Precio', NULL, 'Cliente recurrente', '2026-09-18 04:22:00+00', '2026-09-18 13:22:00+00', '2026-09-18 13:22:00+00'),
	('Q020', '2026-08-03', 'C002', 'MO-201', 4, 'WhatsApp', 1.2, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-03 17:14:00+00', '2026-08-03 18:26:00+00', '2026-08-03 20:46:00+00'),
	('Q021', '2026-08-27', 'C003', 'RE-501', 3, 'Mostrador', 0.4, 'Perdida', 'Precio', NULL, 'Cliente recurrente', '2026-08-27 15:11:00+00', '2026-08-27 15:35:00+00', '2026-08-27 15:35:00+00'),
	('Q022', '2026-09-08', 'C007', 'EL-401', 2, 'WhatsApp', 2.5, 'Ganada', NULL, NULL, 'Referido', '2026-09-08 20:17:00+00', '2026-09-08 22:47:00+00', '2026-09-08 23:27:00+00'),
	('Q023', '2026-07-19', 'C001', 'FI-601', 1, 'Mostrador', 6.5, 'Perdida', 'Compró a competidor', NULL, 'No registrado', '2026-07-19 17:06:00+00', '2026-07-19 23:36:00+00', '2026-07-19 23:36:00+00'),
	('Q024', '2026-09-12', 'C007', 'EL-402', 3, 'WhatsApp', 14.0, 'Perdida', 'Respuesta tardía', NULL, 'Cliente recurrente', '2026-09-12 23:18:00+00', '2026-09-13 13:18:00+00', '2026-09-14 23:18:00+00'),
	('Q025', '2026-07-08', 'C011', 'FI-601', 4, 'Mostrador', 20.0, 'Perdida', 'Respuesta tardía', NULL, 'Referido', '2026-07-08 19:51:00+00', '2026-07-09 15:51:00+00', '2026-07-10 05:51:00+00'),
	('Q026', '2026-07-15', 'C001', 'FI-601', 3, 'Mostrador', 0.8, 'Ganada', NULL, NULL, 'No registrado', '2026-07-15 19:31:00+00', '2026-07-15 20:19:00+00', '2026-07-15 20:19:00+00'),
	('Q027', '2026-07-06', 'C003', 'EL-401', 4, 'Correo', 1.2, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-07-06 12:48:00+00', '2026-07-06 14:00:00+00', '2026-07-06 14:00:00+00'),
	('Q028', '2026-08-29', 'C008', 'FI-602', 3, 'Teléfono', 4.0, 'Ganada', NULL, 'CMP-04', 'Perfil de Google', '2026-08-29 13:15:00+00', '2026-08-29 17:15:00+00', '2026-08-29 17:15:00+00'),
	('Q029', '2026-08-01', 'C005', 'FI-601', 2, 'Teléfono', 20.0, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-01 18:01:00+00', '2026-08-02 14:01:00+00', '2026-08-02 14:01:00+00'),
	('Q030', '2026-07-01', 'C006', 'FR-102', 3, 'Correo', 9.0, 'Perdida', 'Precio', 'CMP-01', 'Pauta Instagram', '2026-07-02 02:59:00+00', '2026-07-02 11:59:00+00', '2026-07-02 11:59:00+00'),
	('Q031', '2026-08-12', 'C001', 'SU-301', 4, 'WhatsApp', 4.0, 'Perdida', 'Compró a competidor', NULL, 'No registrado', '2026-08-12 12:51:00+00', '2026-08-12 16:51:00+00', NULL),
	('Q032', '2026-07-04', 'C011', 'FR-102', 4, 'Mostrador', 6.5, 'Perdida', 'Compró a competidor', NULL, 'Cliente recurrente', '2026-07-04 17:10:00+00', '2026-07-04 23:40:00+00', '2026-07-04 23:40:00+00'),
	('Q033', '2026-08-02', 'C011', 'EL-401', 4, 'Mostrador', 0.4, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-02 19:07:00+00', '2026-08-02 19:31:00+00', '2026-08-02 19:31:00+00'),
	('Q034', '2026-08-01', 'C007', 'RE-501', 3, 'Mostrador', 2.5, 'Perdida', 'Sin disponibilidad', NULL, 'No registrado', '2026-08-01 14:02:00+00', '2026-08-01 16:32:00+00', '2026-08-01 16:32:00+00'),
	('Q035', '2026-07-10', 'C004', 'FR-102', 2, 'WhatsApp', 20.0, 'Ganada', NULL, NULL, 'No registrado', '2026-07-10 17:51:00+00', '2026-07-11 13:51:00+00', '2026-07-11 14:51:00+00'),
	('Q036', '2026-09-25', 'C011', 'RE-502', 1, 'Teléfono', 9.0, 'Perdida', 'No registrado', NULL, 'No registrado', '2026-09-26 02:49:00+00', '2026-09-26 11:49:00+00', '2026-09-26 11:49:00+00'),
	('Q037', '2026-09-19', 'C002', 'FI-602', 4, 'Instagram', 6.5, 'Perdida', 'Sin disponibilidad', NULL, 'Cliente recurrente', '2026-09-19 11:01:00+00', '2026-09-19 17:31:00+00', '2026-09-19 17:31:00+00'),
	('Q038', '2026-07-14', 'C010', 'SU-302', 3, 'WhatsApp', 6.5, 'Perdida', 'Compró a competidor', 'CMP-04', 'Perfil de Google', '2026-07-14 11:31:00+00', '2026-07-14 18:01:00+00', '2026-07-14 19:01:00+00'),
	('Q039', '2026-07-07', 'C003', 'RE-502', 4, 'Teléfono', 1.2, 'Perdida', 'Precio', NULL, 'No registrado', '2026-07-07 15:44:00+00', '2026-07-07 16:56:00+00', '2026-07-07 16:56:00+00'),
	('Q040', '2026-08-09', 'C009', 'FR-101', 3, 'WhatsApp', 20.0, 'Ganada', NULL, 'CMP-02', 'Pauta Instagram', '2026-08-09 17:59:00+00', '2026-08-10 13:59:00+00', '2026-08-10 14:24:00+00'),
	('Q041', '2026-09-01', 'C006', 'FI-601', 1, 'WhatsApp', 1.2, 'Ganada', NULL, NULL, 'No registrado', '2026-09-01 15:06:00+00', '2026-09-01 16:18:00+00', '2026-09-01 16:58:00+00'),
	('Q042', '2026-07-27', 'C009', 'FR-102', 4, 'Mostrador', 2.5, 'Perdida', 'Precio', 'CMP-05', 'Publicación Instagram', '2026-07-27 21:13:00+00', '2026-07-27 23:43:00+00', '2026-07-27 23:43:00+00'),
	('Q043', '2026-09-14', 'C008', 'RE-502', 3, 'Correo', 1.2, 'Ganada', NULL, NULL, 'No registrado', '2026-09-14 16:58:00+00', '2026-09-14 18:10:00+00', '2026-09-14 18:10:00+00'),
	('Q044', '2026-08-12', 'C009', 'EL-401', 3, 'WhatsApp', 0.4, 'Ganada', NULL, 'CMP-02', 'Pauta Instagram', '2026-08-12 14:41:00+00', '2026-08-12 15:05:00+00', '2026-08-12 17:25:00+00'),
	('Q045', '2026-07-22', 'C005', 'MO-202', 2, 'Correo', 2.5, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-07-22 14:20:00+00', '2026-07-22 16:50:00+00', '2026-07-22 16:50:00+00'),
	('Q046', '2026-08-19', 'C005', 'RE-502', 1, 'WhatsApp', 9.0, 'Perdida', 'Sin seguimiento', NULL, 'Referido', '2026-08-20 03:09:00+00', '2026-08-20 12:09:00+00', '2026-08-20 13:09:00+00'),
	('Q047', '2026-09-29', 'C009', 'MO-202', 4, 'WhatsApp', 20.0, 'Ganada', NULL, NULL, 'No registrado', '2026-09-29 18:15:00+00', '2026-09-30 14:15:00+00', '2026-09-30 15:50:00+00'),
	('Q048', '2026-07-25', 'C009', 'FR-102', 1, 'WhatsApp', 14.0, 'Perdida', 'Respuesta tardía', NULL, 'No registrado', '2026-07-25 23:10:00+00', '2026-07-26 13:10:00+00', NULL),
	('Q049', '2026-09-10', 'C010', 'MO-202', 4, 'WhatsApp', 0.8, 'Ganada', NULL, NULL, 'No registrado', '2026-09-10 15:38:00+00', '2026-09-10 16:26:00+00', '2026-09-10 17:06:00+00'),
	('Q050', '2026-08-10', 'C007', 'RE-501', 3, 'WhatsApp', 6.5, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-10 11:30:00+00', '2026-08-10 18:00:00+00', '2026-08-10 19:00:00+00'),
	('Q051', '2026-08-04', 'C003', 'EL-402', 1, 'WhatsApp', 0.8, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-04 18:58:00+00', '2026-08-04 19:46:00+00', '2026-08-04 19:46:00+00'),
	('Q052', '2026-09-07', 'C008', 'SU-302', 2, 'WhatsApp', 0.4, 'Ganada', NULL, NULL, 'No registrado', '2026-09-07 18:40:00+00', '2026-09-07 19:04:00+00', '2026-09-07 19:04:00+00'),
	('Q053', '2026-08-01', 'C009', 'FR-102', 1, 'WhatsApp', 1.2, 'Perdida', 'Sin seguimiento', 'CMP-02', 'Pauta Instagram', '2026-08-01 17:53:00+00', '2026-08-01 19:05:00+00', '2026-08-01 19:15:00+00'),
	('Q054', '2026-07-23', 'C002', 'EL-401', 4, 'Teléfono', 14.0, 'Perdida', 'Compró a competidor', NULL, 'Cliente recurrente', '2026-07-23 23:19:00+00', '2026-07-24 13:19:00+00', '2026-07-24 13:19:00+00'),
	('Q055', '2026-07-20', 'C009', 'RE-501', 3, 'Instagram', 9.0, 'Perdida', 'Sin disponibilidad', 'CMP-01', 'Pauta Instagram', '2026-07-21 03:55:00+00', '2026-07-21 12:55:00+00', '2026-07-21 12:55:00+00'),
	('Q056', '2026-07-28', 'C003', 'FI-602', 1, 'Mostrador', 0.8, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-07-28 14:15:00+00', '2026-07-28 15:03:00+00', '2026-07-28 15:03:00+00'),
	('Q057', '2026-07-27', 'C003', 'MO-202', 1, 'WhatsApp', 0.8, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-07-27 19:44:00+00', '2026-07-27 20:32:00+00', '2026-07-27 22:07:00+00'),
	('Q058', '2026-07-26', 'C012', 'FI-601', 3, 'Teléfono', 4.0, 'Ganada', NULL, NULL, 'Referido', '2026-07-26 13:50:00+00', '2026-07-26 17:50:00+00', '2026-07-26 17:50:00+00'),
	('Q059', '2026-09-10', 'C004', 'MO-202', 3, 'WhatsApp', 1.2, 'Ganada', NULL, 'CMP-03', 'Difusión WhatsApp talleres', '2026-09-10 12:40:00+00', '2026-09-10 13:52:00+00', '2026-09-10 13:52:00+00'),
	('Q060', '2026-07-24', 'C001', 'RE-501', 4, 'Correo', 9.0, 'Perdida', 'Precio', NULL, 'Cliente recurrente', '2026-07-24 13:02:00+00', '2026-07-24 22:02:00+00', '2026-07-24 22:02:00+00'),
	('Q061', '2026-08-27', 'C004', 'FI-602', 3, 'WhatsApp', 1.2, 'Ganada', NULL, 'CMP-03', 'Difusión WhatsApp talleres', '2026-08-27 18:44:00+00', '2026-08-27 19:56:00+00', '2026-08-27 20:06:00+00'),
	('Q062', '2026-07-26', 'C009', 'RE-502', 4, 'Mostrador', 4.0, 'Perdida', 'Sin seguimiento', 'CMP-05', 'Publicación Instagram', '2026-07-26 21:11:00+00', '2026-07-27 01:11:00+00', '2026-07-27 01:11:00+00'),
	('Q063', '2026-07-04', 'C008', 'RE-501', 3, 'WhatsApp', 9.0, 'Perdida', 'Compró a competidor', 'CMP-04', 'Perfil de Google', '2026-07-05 02:59:00+00', '2026-07-05 11:59:00+00', NULL),
	('Q064', '2026-09-07', 'C002', 'FI-601', 2, 'WhatsApp', 6.5, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-09-07 10:49:00+00', '2026-09-07 17:19:00+00', '2026-09-07 17:29:00+00'),
	('Q065', '2026-07-25', 'C008', 'SU-301', 4, 'WhatsApp', 9.0, 'Perdida', 'Respuesta tardía', 'CMP-04', 'Perfil de Google', '2026-07-26 03:30:00+00', '2026-07-26 12:30:00+00', '2026-07-27 15:30:00+00'),
	('Q066', '2026-09-12', 'C004', 'FI-602', 2, 'WhatsApp', 0.8, 'Ganada', NULL, 'CMP-03', 'Difusión WhatsApp talleres', '2026-09-12 18:49:00+00', '2026-09-12 19:37:00+00', '2026-09-12 20:17:00+00'),
	('Q067', '2026-09-23', 'C012', 'RE-501', 3, 'WhatsApp', 9.0, 'Perdida', 'Sin seguimiento', NULL, 'Referido', '2026-09-24 03:41:00+00', '2026-09-24 12:41:00+00', '2026-09-24 15:01:00+00'),
	('Q068', '2026-08-16', 'C007', 'RE-502', 3, 'WhatsApp', 4.0, 'Ganada', NULL, NULL, 'No registrado', '2026-08-16 12:14:00+00', '2026-08-16 16:14:00+00', '2026-08-16 18:34:00+00'),
	('Q069', '2026-07-24', 'C001', 'MO-201', 4, 'Instagram', 4.0, 'Ganada', NULL, NULL, 'No registrado', '2026-07-24 13:55:00+00', '2026-07-24 17:55:00+00', '2026-07-24 18:35:00+00'),
	('Q070', '2026-09-23', 'C001', 'MO-202', 4, 'WhatsApp', 0.4, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-09-23 15:04:00+00', '2026-09-23 15:28:00+00', '2026-09-23 15:38:00+00'),
	('Q071', '2026-09-21', 'C003', 'RE-502', 2, 'WhatsApp', 1.2, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-09-21 15:19:00+00', '2026-09-21 16:31:00+00', '2026-09-21 17:11:00+00'),
	('Q072', '2026-08-07', 'C003', 'FR-101', 2, 'WhatsApp', 0.8, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-07 13:11:00+00', '2026-08-07 13:59:00+00', '2026-08-07 16:19:00+00'),
	('Q073', '2026-07-03', 'C002', 'FI-602', 4, 'WhatsApp', 0.4, 'Ganada', NULL, NULL, 'No registrado', '2026-07-03 17:31:00+00', '2026-07-03 17:55:00+00', '2026-07-03 18:55:00+00'),
	('Q074', '2026-07-20', 'C001', 'SU-302', 1, 'WhatsApp', 9.0, 'Perdida', 'Compró a competidor', NULL, 'Cliente recurrente', '2026-07-21 04:23:00+00', '2026-07-21 13:23:00+00', '2026-07-21 14:03:00+00'),
	('Q075', '2026-09-19', 'C009', 'EL-402', 1, 'WhatsApp', 0.4, 'Ganada', NULL, 'CMP-05', 'Publicación Instagram', '2026-09-19 15:45:00+00', '2026-09-19 16:09:00+00', '2026-09-19 18:29:00+00'),
	('Q076', '2026-09-30', 'C007', 'MO-202', 1, 'Teléfono', 0.4, 'Perdida', 'Sin disponibilidad', NULL, 'Cliente recurrente', '2026-09-30 19:44:00+00', '2026-09-30 20:08:00+00', '2026-09-30 20:08:00+00'),
	('Q077', '2026-08-08', 'C006', 'FR-101', 3, 'WhatsApp', 2.5, 'Perdida', 'No registrado', NULL, 'No registrado', '2026-08-08 15:11:00+00', '2026-08-08 17:41:00+00', NULL),
	('Q078', '2026-07-24', 'C004', 'SU-301', 2, 'Mostrador', 14.0, 'Perdida', 'Sin seguimiento', NULL, 'Cliente recurrente', '2026-07-24 14:42:00+00', '2026-07-25 04:42:00+00', '2026-07-25 04:42:00+00'),
	('Q079', '2026-09-04', 'C003', 'RE-502', 1, 'WhatsApp', 4.0, 'Perdida', 'Sin disponibilidad', 'CMP-03', 'Difusión WhatsApp talleres', '2026-09-04 13:45:00+00', '2026-09-04 17:45:00+00', '2026-09-04 17:45:00+00'),
	('Q080', '2026-07-11', 'C011', 'EL-401', 4, 'WhatsApp', 1.2, 'Ganada', NULL, NULL, 'No registrado', '2026-07-11 13:31:00+00', '2026-07-11 14:43:00+00', '2026-07-11 17:03:00+00'),
	('Q081', '2026-08-10', 'C011', 'SU-301', 3, 'WhatsApp', 20.0, 'Perdida', 'Respuesta tardía', NULL, 'Cliente recurrente', '2026-08-10 17:22:00+00', '2026-08-11 13:22:00+00', '2026-08-11 23:22:00+00'),
	('Q082', '2026-07-05', 'C009', 'RE-501', 1, 'Instagram', 2.5, 'Ganada', NULL, 'CMP-05', 'Publicación Instagram', '2026-07-05 15:15:00+00', '2026-07-05 17:45:00+00', '2026-07-05 17:45:00+00'),
	('Q083', '2026-07-08', 'C006', 'FR-102', 4, 'Teléfono', 1.2, 'Perdida', 'Compró a competidor', NULL, 'No registrado', '2026-07-08 14:54:00+00', '2026-07-08 16:06:00+00', '2026-07-08 16:06:00+00'),
	('Q084', '2026-08-18', 'C012', 'EL-401', 2, 'Teléfono', 6.5, 'Perdida', 'Respuesta tardía', NULL, 'Referido', '2026-08-18 11:27:00+00', '2026-08-18 17:57:00+00', '2026-08-19 13:57:00+00'),
	('Q085', '2026-09-07', 'C007', 'EL-401', 3, 'Correo', 4.0, 'Ganada', NULL, NULL, 'Referido', '2026-09-07 12:14:00+00', '2026-09-07 16:14:00+00', '2026-09-07 16:14:00+00'),
	('Q086', '2026-09-19', 'C002', 'RE-502', 3, 'WhatsApp', 20.0, 'Perdida', 'No registrado', NULL, 'Cliente recurrente', '2026-09-19 18:30:00+00', '2026-09-20 14:30:00+00', '2026-09-20 14:30:00+00'),
	('Q087', '2026-08-27', 'C004', 'FR-101', 1, 'Mostrador', 14.0, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-27 14:03:00+00', '2026-08-28 04:03:00+00', '2026-08-28 04:03:00+00'),
	('Q088', '2026-08-18', 'C007', 'SU-302', 2, 'WhatsApp', 6.5, 'Ganada', NULL, NULL, 'Cliente recurrente', '2026-08-18 10:49:00+00', '2026-08-18 17:19:00+00', '2026-08-18 18:19:00+00'),
	('Q089', '2026-08-09', 'C004', 'FR-102', 3, 'WhatsApp', 14.0, 'Perdida', 'Respuesta tardía', NULL, 'Cliente recurrente', '2026-08-09 23:22:00+00', '2026-08-10 13:22:00+00', '2026-08-11 00:22:00+00'),
	('Q090', '2026-09-09', 'C005', 'RE-501', 3, 'WhatsApp', 20.0, 'Perdida', 'Precio', NULL, 'Cliente recurrente', '2026-09-09 21:45:00+00', '2026-09-10 17:45:00+00', '2026-09-10 17:45:00+00'),
	('Q091', '2026-08-02', 'C011', 'EL-402', 1, 'WhatsApp', 14.0, 'Perdida', 'Precio', NULL, 'No registrado', '2026-08-02 23:13:00+00', '2026-08-03 13:13:00+00', '2026-08-03 14:13:00+00'),
	('Q092', '2026-08-08', 'C011', 'EL-401', 2, 'WhatsApp', 6.5, 'Perdida', 'Sin disponibilidad', NULL, 'Cliente recurrente', '2026-08-08 11:50:00+00', '2026-08-08 18:20:00+00', '2026-08-08 18:20:00+00'),
	('Q093', '2026-07-11', 'C005', 'RE-502', 4, 'Teléfono', 20.0, 'Perdida', 'Sin disponibilidad', NULL, 'Cliente recurrente', '2026-07-11 17:56:00+00', '2026-07-12 13:56:00+00', '2026-07-12 13:56:00+00'),
	('Q094', '2026-09-16', 'C004', 'FI-602', 4, 'Instagram', 20.0, 'Perdida', 'Sin seguimiento', NULL, 'Cliente recurrente', '2026-09-16 18:16:00+00', '2026-09-17 14:16:00+00', '2026-09-17 16:36:00+00'),
	('Q095', '2026-08-10', 'C002', 'FR-102', 2, 'Mostrador', 20.0, 'Perdida', 'Respuesta tardía', NULL, 'Cliente recurrente', '2026-08-10 17:30:00+00', '2026-08-11 13:30:00+00', '2026-08-12 09:30:00+00'),
	('Q096', '2026-08-23', 'C003', 'EL-401', 3, 'WhatsApp', 4.0, 'Perdida', 'Precio', 'CMP-03', 'Difusión WhatsApp talleres', '2026-08-23 13:27:00+00', '2026-08-23 17:27:00+00', '2026-08-23 17:52:00+00');


--
-- Data for Name: hist_ventas; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.hist_ventas (venta_id, cotizacion_id, fecha, cliente_id, sku, cantidad, valor_cop) VALUES
	('V001', 'Q001', '2026-08-03', 'C004', 'SU-302', 2, 196000),
	('V002', 'Q002', '2026-07-21', 'C009', 'FI-601', 1, 59000),
	('V003', 'Q003', '2026-07-16', 'C010', 'SU-302', 4, 392000),
	('V004', 'Q006', '2026-09-04', 'C011', 'MO-202', 3, 1260000),
	('V005', 'Q007', '2026-09-03', 'C005', 'FR-102', 1, 198000),
	('V006', 'Q009', '2026-09-26', 'C003', 'RE-501', 4, 1900000),
	('V007', 'Q017', '2026-08-17', 'C001', 'RE-501', 2, 950000),
	('V008', 'Q020', '2026-08-03', 'C002', 'MO-201', 4, 168000),
	('V009', 'Q022', '2026-09-08', 'C007', 'EL-401', 2, 770000),
	('V010', 'Q026', '2026-07-15', 'C001', 'FI-601', 3, 177000),
	('V011', 'Q027', '2026-07-06', 'C003', 'EL-401', 4, 1540000),
	('V012', 'Q028', '2026-08-29', 'C008', 'FI-602', 3, 201000),
	('V013', 'Q029', '2026-08-01', 'C005', 'FI-601', 2, 118000),
	('V014', 'Q033', '2026-08-02', 'C011', 'EL-401', 4, 1540000),
	('V015', 'Q035', '2026-07-10', 'C004', 'FR-102', 2, 396000),
	('V016', 'Q040', '2026-08-09', 'C009', 'FR-101', 3, 384000),
	('V017', 'Q041', '2026-09-01', 'C006', 'FI-601', 1, 59000),
	('V018', 'Q043', '2026-09-14', 'C008', 'RE-502', 3, 228000),
	('V019', 'Q044', '2026-08-12', 'C009', 'EL-401', 3, 1155000),
	('V020', 'Q045', '2026-07-22', 'C005', 'MO-202', 2, 840000),
	('V021', 'Q047', '2026-09-29', 'C009', 'MO-202', 4, 1680000),
	('V022', 'Q049', '2026-09-10', 'C010', 'MO-202', 4, 1680000),
	('V023', 'Q050', '2026-08-10', 'C007', 'RE-501', 3, 1425000),
	('V024', 'Q051', '2026-08-04', 'C003', 'EL-402', 1, 690000),
	('V025', 'Q052', '2026-09-07', 'C008', 'SU-302', 2, 196000),
	('V026', 'Q056', '2026-07-28', 'C003', 'FI-602', 1, 67000),
	('V027', 'Q057', '2026-07-27', 'C003', 'MO-202', 1, 420000),
	('V028', 'Q058', '2026-07-26', 'C012', 'FI-601', 3, 177000),
	('V029', 'Q059', '2026-09-10', 'C004', 'MO-202', 3, 1260000),
	('V030', 'Q061', '2026-08-27', 'C004', 'FI-602', 3, 201000),
	('V031', 'Q064', '2026-09-07', 'C002', 'FI-601', 2, 118000),
	('V032', 'Q066', '2026-09-12', 'C004', 'FI-602', 2, 134000),
	('V033', 'Q068', '2026-08-16', 'C007', 'RE-502', 3, 228000),
	('V034', 'Q069', '2026-07-24', 'C001', 'MO-201', 4, 168000),
	('V035', 'Q070', '2026-09-23', 'C001', 'MO-202', 4, 1680000),
	('V036', 'Q071', '2026-09-21', 'C003', 'RE-502', 2, 152000),
	('V037', 'Q072', '2026-08-07', 'C003', 'FR-101', 2, 256000),
	('V038', 'Q073', '2026-07-03', 'C002', 'FI-602', 4, 268000),
	('V039', 'Q075', '2026-09-19', 'C009', 'EL-402', 1, 690000),
	('V040', 'Q080', '2026-07-11', 'C011', 'EL-401', 4, 1540000),
	('V041', 'Q082', '2026-07-05', 'C009', 'RE-501', 1, 475000),
	('V042', 'Q085', '2026-09-07', 'C007', 'EL-401', 3, 1155000),
	('V043', 'Q087', '2026-08-27', 'C004', 'FR-101', 1, 128000),
	('V044', 'Q088', '2026-08-18', 'C007', 'SU-302', 2, 196000);


--
-- Data for Name: hist_pqr; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.hist_pqr (pqr_id, fecha, cliente_id, venta_id, cotizacion_id, sku, tipo, canal, descripcion, estado, dias_resolucion, responsable) VALUES
	('PQR-01', '2026-07-13', 'C011', 'V040', 'Q080', 'EL-401', 'Garantía', 'WhatsApp', 'Una de las cuatro baterías no sostiene la carga después de dos días de instalada.', 'Cerrada', 6, 'E06'),
	('PQR-02', '2026-08-05', 'C003', 'V024', 'Q051', 'EL-402', 'Reclamo', 'Teléfono', 'El alternador entregado tiene un conector diferente al del vehículo del cliente. Se recogió y se cambió.', 'Cerrada', 3, 'E03'),
	('PQR-03', '2026-07-29', 'C012', 'V028', 'Q058', 'FI-601', 'Queja', 'WhatsApp', 'El cliente indica que no le informaron el valor del domicilio antes de enviar el pedido.', 'Cerrada', 2, 'E02'),
	('PQR-04', '2026-08-18', 'C001', 'V007', 'Q017', 'RE-501', 'Reclamo', 'Teléfono', 'Se confirmaron dos radiadores y en la entrega llegó uno. Bodega no encontró la segunda unidad registrada en la hoja.', 'Cerrada', 4, 'E06'),
	('PQR-05', '2026-09-02', 'C006', 'V017', 'Q041', 'FI-601', 'Petición', 'Correo', 'Solicita reexpedir la factura electrónica con otro número de documento.', 'Cerrada', 1, 'E08'),
	('PQR-06', '2026-09-11', 'C004', 'V029', 'Q059', 'MO-202', 'Queja', 'WhatsApp', 'El pedido se prometió para la ruta de la mañana y llegó a las 4:10 p. m. El vehículo quedó un día más en el taller.', 'Cerrada', 1, 'E07'),
	('PQR-07', '2026-09-24', 'C007', 'V042', 'Q085', 'EL-401', 'Garantía', 'WhatsApp', 'Batería con descarga rápida. Pendiente prueba de carga con el proveedor.', 'Abierta', NULL, 'E06'),
	('PQR-08', '2026-09-03', 'C008', 'V012', 'Q028', 'FI-602', 'Petición', 'Instagram', 'Pregunta si el filtro comprado sirve también para otro vehículo de la familia. No hay respuesta registrada.', 'Abierta', NULL, NULL),
	('PQR-09', '2026-09-20', 'C002', NULL, 'Q086', 'RE-502', 'Queja', 'WhatsApp', 'El cliente escribió el sábado después del cierre y recibió respuesta al día siguiente; manifiesta que resolvió con otro proveedor.', 'Cerrada', 0, 'E02'),
	('PQR-10', '2026-08-12', 'C009', 'V016', 'Q040', 'FR-101', 'Reclamo', 'WhatsApp', 'Una de las cajas de pastillas llegó abierta. Se reemplazó en la siguiente ruta.', 'Cerrada', 5, 'E07');


--
-- Data for Name: hist_interacciones; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.hist_interacciones (interaccion_id, fecha, hora_entrada, entrada_at, canal, cliente_id, origen_contacto, campana_id, asesor_id, motivo, cotizacion_id, sku_consultado, minutos_primera_respuesta, minutos_envio_precio, resultado, pqr_id) VALUES
	('I0001', '2026-07-01', '21:59:00', '2026-07-02 02:59:00+00', 'Correo', 'C006', 'Pauta Instagram', 'CMP-01', 'E05', 'Solicitud de cotización', 'Q030', 'FR-102', 540, 540, 'Cotización registrada', NULL),
	('I0002', '2026-07-03', '10:43:00', '2026-07-03 15:43:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', 'E04', 'Consulta de disponibilidad', NULL, 'FI-601', 1100, NULL, 'Derivada a WhatsApp', NULL),
	('I0003', '2026-07-03', '12:31:00', '2026-07-03 17:31:00+00', 'WhatsApp', 'C002', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q073', 'FI-602', 24, 84, 'Cotización registrada', NULL),
	('I0004', '2026-07-04', '12:10:00', '2026-07-04 17:10:00+00', 'Mostrador', 'C011', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q032', 'FR-102', 390, 390, 'Cotización registrada', NULL),
	('I0005', '2026-07-04', '12:41:00', '2026-07-04 17:41:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q008', 'FI-602', 1200, 1200, 'Cotización registrada', NULL),
	('I0006', '2026-07-04', '21:59:00', '2026-07-05 02:59:00+00', 'WhatsApp', 'C008', 'Perfil de Google', 'CMP-04', 'E04', 'Solicitud de cotización', 'Q063', 'RE-501', 540, NULL, 'Cotización registrada', NULL),
	('I0007', '2026-07-05', '10:15:00', '2026-07-05 15:15:00+00', 'Instagram', 'C009', 'Publicación Instagram', 'CMP-05', 'E04', 'Solicitud de cotización', 'Q082', 'RE-501', 150, 150, 'Cotización registrada', NULL),
	('I0008', '2026-07-05', '15:06:00', '2026-07-05 20:06:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E04', 'Consulta de disponibilidad', NULL, 'RE-502', 90, NULL, 'Respondida sin cotización', NULL),
	('I0009', '2026-07-06', '07:48:00', '2026-07-06 12:48:00+00', 'Correo', 'C003', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q027', 'EL-401', 72, 72, 'Cotización registrada', NULL),
	('I0010', '2026-07-06', '09:49:00', '2026-07-06 14:49:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E04', 'Consulta de disponibilidad', NULL, 'RE-502', 15, 15, 'Precio informado sin registro', NULL),
	('I0011', '2026-07-07', '10:44:00', '2026-07-07 15:44:00+00', 'Teléfono', 'C003', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q039', 'RE-502', 72, 72, 'Cotización registrada', NULL),
	('I0012', '2026-07-08', '09:22:00', '2026-07-08 14:22:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E05', 'Consulta de compatibilidad', NULL, 'SU-301', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0013', '2026-07-08', '09:54:00', '2026-07-08 14:54:00+00', 'Teléfono', 'C006', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q083', 'FR-102', 72, 72, 'Cotización registrada', NULL),
	('I0014', '2026-07-08', '14:51:00', '2026-07-08 19:51:00+00', 'Mostrador', 'C011', 'Referido', NULL, 'E03', 'Solicitud de cotización', 'Q025', 'FI-601', 1200, 2040, 'Cotización registrada', NULL),
	('I0015', '2026-07-09', '08:26:00', '2026-07-09 13:26:00+00', 'WhatsApp', 'C010', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q011', 'MO-201', 240, 2160, 'Cotización registrada', NULL),
	('I0016', '2026-07-10', '12:51:00', '2026-07-10 17:51:00+00', 'WhatsApp', 'C004', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q035', 'FR-102', 1200, 1260, 'Cotización registrada', NULL),
	('I0017', '2026-07-11', '08:31:00', '2026-07-11 13:31:00+00', 'WhatsApp', 'C011', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q080', 'EL-401', 72, 212, 'Cotización registrada', NULL),
	('I0018', '2026-07-11', '09:45:00', '2026-07-11 14:45:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'EL-402', 420, NULL, 'Respondida sin cotización', NULL),
	('I0019', '2026-07-11', '10:05:00', '2026-07-11 15:05:00+00', 'Teléfono', 'C003', 'Cliente recurrente', NULL, 'E03', 'Consulta de cotización previa', 'Q008', 'FI-602', 0, 0, 'Respondida sin cotización', NULL),
	('I0020', '2026-07-11', '10:39:00', '2026-07-11 15:39:00+00', 'WhatsApp', 'C011', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q080', 'EL-401', 130, NULL, 'Informado', NULL),
	('I0021', '2026-07-11', '12:56:00', '2026-07-11 17:56:00+00', 'Teléfono', 'C005', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q093', 'RE-502', 1200, 1200, 'Cotización registrada', NULL),
	('I0022', '2026-07-11', '16:02:00', '2026-07-11 21:02:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', 'E04', 'Consulta de compatibilidad', NULL, 'SU-301', 2160, NULL, 'Derivada a WhatsApp', NULL),
	('I0023', '2026-07-13', '16:12:00', '2026-07-13 21:12:00+00', 'WhatsApp', 'C011', 'Cliente recurrente', NULL, 'E03', 'Reclamo o garantía', 'Q080', 'EL-401', 20, NULL, 'Registrada como PQR-01', 'PQR-01'),
	('I0024', '2026-07-14', '06:31:00', '2026-07-14 11:31:00+00', 'WhatsApp', 'C010', 'Perfil de Google', 'CMP-04', 'E04', 'Solicitud de cotización', 'Q038', 'SU-302', 390, 450, 'Cotización registrada', NULL),
	('I0025', '2026-07-14', '14:58:00', '2026-07-14 19:58:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', 'E04', 'Consulta de disponibilidad', NULL, 'FR-101', 45, NULL, 'Respondida sin cotización', NULL),
	('I0026', '2026-07-15', '09:22:00', '2026-07-15 14:22:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E05', 'Consulta de compatibilidad', NULL, 'MO-201', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0027', '2026-07-15', '10:13:00', '2026-07-15 15:13:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de disponibilidad', NULL, 'FR-101', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0028', '2026-07-15', '10:28:00', '2026-07-15 15:28:00+00', 'Teléfono', 'C001', 'Cliente recurrente', NULL, 'E05', 'Estado del pedido', 'Q026', 'FI-601', 25, NULL, 'Informado', NULL),
	('I0029', '2026-07-15', '14:31:00', '2026-07-15 19:31:00+00', 'Mostrador', 'C001', 'No registrado', NULL, 'E03', 'Solicitud de cotización', 'Q026', 'FI-601', 48, 48, 'Cotización registrada', NULL),
	('I0030', '2026-07-16', '08:20:00', '2026-07-16 13:20:00+00', 'WhatsApp', 'C010', 'Perfil de Google', 'CMP-04', 'E04', 'Solicitud de cotización', 'Q003', 'SU-302', 240, 280, 'Cotización registrada', NULL),
	('I0031', '2026-07-16', '11:34:00', '2026-07-16 16:34:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', 'E04', 'Consulta de precio', NULL, 'SU-301', 1440, NULL, 'Respondida sin cotización', NULL),
	('I0032', '2026-07-16', '14:02:00', '2026-07-16 19:02:00+00', 'WhatsApp', 'C010', 'No registrado', NULL, 'E05', 'Estado del pedido', 'Q003', 'SU-302', 75, NULL, 'Informado', NULL),
	('I0033', '2026-07-17', '08:51:00', '2026-07-17 13:51:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', NULL, 'Consulta de precio', NULL, NULL, NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0034', '2026-07-17', '11:26:00', '2026-07-17 16:26:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', 'E04', 'Consulta de disponibilidad', NULL, 'FR-101', 45, NULL, 'Derivada a WhatsApp', NULL),
	('I0035', '2026-07-17', '22:54:00', '2026-07-18 03:54:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-01', NULL, 'Consulta de disponibilidad', NULL, 'MO-201', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0036', '2026-07-19', '12:06:00', '2026-07-19 17:06:00+00', 'Mostrador', 'C001', 'No registrado', NULL, 'E03', 'Solicitud de cotización', 'Q023', 'FI-601', 390, 390, 'Cotización registrada', NULL),
	('I0037', '2026-07-20', '13:09:00', '2026-07-20 18:09:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de disponibilidad', NULL, 'FR-101', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0038', '2026-07-20', '22:55:00', '2026-07-21 03:55:00+00', 'Instagram', 'C009', 'Pauta Instagram', 'CMP-01', 'E04', 'Solicitud de cotización', 'Q055', 'RE-501', 540, 540, 'Cotización registrada', NULL),
	('I0039', '2026-07-20', '23:23:00', '2026-07-21 04:23:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q074', 'SU-302', 540, 580, 'Cotización registrada', NULL),
	('I0040', '2026-07-21', '11:24:00', '2026-07-21 16:24:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, 'FI-601', 560, NULL, 'Derivada a WhatsApp', NULL),
	('I0041', '2026-07-21', '13:55:00', '2026-07-21 18:55:00+00', 'Teléfono', 'C009', 'Pauta Instagram', 'CMP-01', 'E03', 'Solicitud de cotización', 'Q002', 'FI-601', 72, 72, 'Cotización registrada', NULL),
	('I0042', '2026-07-22', '06:47:00', '2026-07-22 11:47:00+00', 'Teléfono', 'C005', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'RE-502', 0, 0, 'Precio informado sin registro', NULL),
	('I0043', '2026-07-22', '09:20:00', '2026-07-22 14:20:00+00', 'Correo', 'C005', 'Cliente recurrente', NULL, 'E02', 'Solicitud de cotización', 'Q045', 'MO-202', 150, 150, 'Cotización registrada', NULL),
	('I0044', '2026-07-23', '18:19:00', '2026-07-23 23:19:00+00', 'Teléfono', 'C002', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q054', 'EL-401', 840, 840, 'Cotización registrada', NULL),
	('I0045', '2026-07-24', '08:02:00', '2026-07-24 13:02:00+00', 'Correo', 'C001', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q060', 'RE-501', 540, 540, 'Cotización registrada', NULL),
	('I0046', '2026-07-24', '08:55:00', '2026-07-24 13:55:00+00', 'Instagram', 'C001', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q069', 'MO-201', 240, 280, 'Cotización registrada', NULL),
	('I0047', '2026-07-24', '09:42:00', '2026-07-24 14:42:00+00', 'Mostrador', 'C004', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q078', 'SU-301', 840, 840, 'Cotización registrada', NULL),
	('I0048', '2026-07-24', '12:45:00', '2026-07-24 17:45:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q069', 'MO-201', 75, NULL, 'Informado', NULL),
	('I0049', '2026-07-25', '18:10:00', '2026-07-25 23:10:00+00', 'WhatsApp', 'C009', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q048', 'FR-102', 840, NULL, 'Cotización registrada', NULL),
	('I0050', '2026-07-25', '22:30:00', '2026-07-26 03:30:00+00', 'WhatsApp', 'C008', 'Perfil de Google', 'CMP-04', 'E04', 'Solicitud de cotización', 'Q065', 'SU-301', 540, 2160, 'Cotización registrada', NULL),
	('I0051', '2026-07-26', '08:50:00', '2026-07-26 13:50:00+00', 'Teléfono', 'C012', 'Referido', NULL, 'E03', 'Solicitud de cotización', 'Q058', 'FI-601', 240, 240, 'Cotización registrada', NULL),
	('I0052', '2026-07-26', '16:11:00', '2026-07-26 21:11:00+00', 'Mostrador', 'C009', 'Publicación Instagram', 'CMP-05', 'E03', 'Solicitud de cotización', 'Q062', 'RE-502', 240, 240, 'Cotización registrada', NULL),
	('I0053', '2026-07-27', '09:35:00', '2026-07-27 14:35:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, 'FI-601', 2880, NULL, 'Derivada a WhatsApp', NULL),
	('I0054', '2026-07-27', '13:59:00', '2026-07-27 18:59:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'FI-602', 50, NULL, 'Sin disponibilidad informada', NULL),
	('I0055', '2026-07-27', '14:44:00', '2026-07-27 19:44:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q057', 'MO-202', 48, 143, 'Cotización registrada', NULL),
	('I0056', '2026-07-27', '16:13:00', '2026-07-27 21:13:00+00', 'Mostrador', 'C009', 'Publicación Instagram', 'CMP-05', 'E05', 'Solicitud de cotización', 'Q042', 'FR-102', 150, 150, 'Cotización registrada', NULL),
	('I0057', '2026-07-27', '16:13:00', '2026-07-27 21:13:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Estado del pedido', 'Q057', 'MO-202', 75, NULL, 'Informado', NULL),
	('I0058', '2026-07-28', '09:15:00', '2026-07-28 14:15:00+00', 'Mostrador', 'C003', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q056', 'FI-602', 48, 48, 'Cotización registrada', NULL),
	('I0059', '2026-07-29', '11:25:00', '2026-07-29 16:25:00+00', 'WhatsApp', 'C012', 'No registrado', NULL, 'E04', 'Reclamo o garantía', 'Q058', 'FI-601', 240, NULL, 'Registrada como PQR-03', 'PQR-03'),
	('I0060', '2026-07-29', '12:11:00', '2026-07-29 17:11:00+00', 'WhatsApp', 'C005', 'Contacto saliente', NULL, 'E05', 'Seguimiento postventa', 'Q045', 'MO-202', NULL, NULL, 'Cliente satisfecho', NULL),
	('I0061', '2026-07-29', '19:13:00', '2026-07-30 00:13:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, 'MO-201', 720, NULL, 'Respondida sin cotización', NULL),
	('I0062', '2026-07-30', '16:36:00', '2026-07-30 21:36:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de disponibilidad', NULL, 'SU-301', 120, NULL, 'Derivada a WhatsApp', NULL),
	('I0063', '2026-08-01', '09:02:00', '2026-08-01 14:02:00+00', 'Mostrador', 'C007', 'No registrado', NULL, 'E03', 'Solicitud de cotización', 'Q034', 'RE-501', 150, 150, 'Cotización registrada', NULL),
	('I0064', '2026-08-01', '12:53:00', '2026-08-01 17:53:00+00', 'WhatsApp', 'C009', 'Pauta Instagram', 'CMP-02', NULL, 'Solicitud de cotización', 'Q053', 'FR-102', 72, 82, 'Cotización registrada', NULL),
	('I0065', '2026-08-01', '13:01:00', '2026-08-01 18:01:00+00', 'Teléfono', 'C005', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q029', 'FI-601', 1200, 1200, 'Cotización registrada', NULL),
	('I0066', '2026-08-02', '12:51:00', '2026-08-02 17:51:00+00', 'WhatsApp', 'C009', 'Pauta Instagram', 'CMP-02', 'E04', 'Solicitud de cotización', 'Q016', 'SU-301', 150, 290, 'Cotización registrada', NULL),
	('I0067', '2026-08-02', '14:07:00', '2026-08-02 19:07:00+00', 'Mostrador', 'C011', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q033', 'EL-401', 24, 24, 'Cotización registrada', NULL),
	('I0068', '2026-08-02', '16:44:00', '2026-08-02 21:44:00+00', 'WhatsApp', 'C005', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q029', 'FI-601', 25, NULL, 'Informado', NULL),
	('I0069', '2026-08-02', '18:13:00', '2026-08-02 23:13:00+00', 'WhatsApp', 'C011', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q091', 'EL-402', 840, 900, 'Cotización registrada', NULL),
	('I0070', '2026-08-03', '07:50:00', '2026-08-03 12:50:00+00', 'WhatsApp', 'C004', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q001', 'SU-302', 240, 380, 'Cotización registrada', NULL),
	('I0071', '2026-08-03', '12:14:00', '2026-08-03 17:14:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q020', 'MO-201', 72, 212, 'Cotización registrada', NULL),
	('I0072', '2026-08-03', '15:10:00', '2026-08-03 20:10:00+00', 'Teléfono', 'C004', 'Cliente recurrente', NULL, 'E04', 'Estado del pedido', 'Q001', 'SU-302', 12, NULL, 'Informado', NULL),
	('I0073', '2026-08-03', '15:52:00', '2026-08-03 20:52:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Estado del pedido', 'Q020', 'MO-201', 5, NULL, 'Informado tras llamar a bodega', NULL),
	('I0074', '2026-08-04', '12:47:00', '2026-08-04 17:47:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de disponibilidad', NULL, 'RE-501', 0, 0, 'Precio informado verbalmente', NULL),
	('I0075', '2026-08-04', '13:58:00', '2026-08-04 18:58:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q051', 'EL-402', 48, 48, 'Cotización registrada', NULL),
	('I0076', '2026-08-05', '15:34:00', '2026-08-05 20:34:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-02', 'E04', 'Consulta de precio', NULL, 'FR-101', 240, NULL, 'Respondida sin cotización', NULL),
	('I0077', '2026-08-05', '16:05:00', '2026-08-05 21:05:00+00', 'Teléfono', 'C003', 'Cliente recurrente', NULL, 'E04', 'Reclamo o garantía', 'Q051', 'EL-402', 20, NULL, 'Registrada como PQR-02', 'PQR-02'),
	('I0078', '2026-08-06', '16:52:00', '2026-08-06 21:52:00+00', 'WhatsApp', 'C003', 'Contacto saliente', NULL, 'E04', 'Seguimiento postventa', 'Q057', 'MO-202', NULL, NULL, 'Sin respuesta del cliente', NULL),
	('I0079', '2026-08-06', '21:14:00', '2026-08-07 02:14:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-02', 'E04', 'Consulta de compatibilidad', NULL, 'EL-401', 746, NULL, 'Derivada a WhatsApp', NULL),
	('I0080', '2026-08-07', '08:11:00', '2026-08-07 13:11:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q072', 'FR-101', 48, 188, 'Cotización registrada', NULL),
	('I0081', '2026-08-07', '12:19:00', '2026-08-07 17:19:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Estado del pedido', 'Q072', 'FR-101', 75, NULL, 'Informado', NULL),
	('I0082', '2026-08-08', '06:50:00', '2026-08-08 11:50:00+00', 'WhatsApp', 'C011', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q092', 'EL-401', 390, 390, 'Cotización registrada', NULL),
	('I0083', '2026-08-08', '10:11:00', '2026-08-08 15:11:00+00', 'WhatsApp', 'C006', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q077', 'FR-101', 150, NULL, 'Cotización registrada', NULL),
	('I0084', '2026-08-08', '11:06:00', '2026-08-08 16:06:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-02', 'E04', 'Consulta de precio', NULL, 'FR-101', 2880, NULL, 'Derivada a WhatsApp', NULL),
	('I0085', '2026-08-08', '12:20:00', '2026-08-08 17:20:00+00', 'WhatsApp', 'C009', 'Pauta Instagram', 'CMP-02', 'E04', 'Solicitud de cotización', 'Q013', 'MO-202', 1200, 1295, 'Cotización registrada', NULL),
	('I0086', '2026-08-09', '12:38:00', '2026-08-09 17:38:00+00', 'WhatsApp', 'C009', 'No registrado', NULL, 'E05', 'Estado del pedido', 'Q040', 'FR-101', 130, NULL, 'Informado', NULL),
	('I0087', '2026-08-09', '12:59:00', '2026-08-09 17:59:00+00', 'WhatsApp', 'C009', 'Pauta Instagram', 'CMP-02', 'E04', 'Solicitud de cotización', 'Q040', 'FR-101', 1200, 1225, 'Cotización registrada', NULL),
	('I0088', '2026-08-09', '18:22:00', '2026-08-09 23:22:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q089', 'FR-102', 840, 1500, 'Cotización registrada', NULL),
	('I0089', '2026-08-10', '06:30:00', '2026-08-10 11:30:00+00', 'WhatsApp', 'C007', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q050', 'RE-501', 390, 450, 'Cotización registrada', NULL),
	('I0090', '2026-08-10', '12:22:00', '2026-08-10 17:22:00+00', 'WhatsApp', 'C011', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q081', 'SU-301', 1200, 1800, 'Cotización registrada', NULL),
	('I0091', '2026-08-10', '12:30:00', '2026-08-10 17:30:00+00', 'Mostrador', 'C002', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q095', 'FR-102', 1200, 2400, 'Cotización registrada', NULL),
	('I0092', '2026-08-10', '16:42:00', '2026-08-10 21:42:00+00', 'WhatsApp', 'C007', 'No registrado', NULL, 'E05', 'Estado del pedido', 'Q050', 'RE-501', 12, NULL, 'Informado', NULL),
	('I0093', '2026-08-11', '07:30:00', '2026-08-11 12:30:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'FR-101', 1440, NULL, 'Derivada a WhatsApp', NULL),
	('I0094', '2026-08-11', '19:20:00', '2026-08-12 00:20:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', NULL, 'Consulta de compatibilidad', NULL, 'RE-501', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0095', '2026-08-12', '07:51:00', '2026-08-12 12:51:00+00', 'WhatsApp', 'C001', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q031', 'SU-301', 240, NULL, 'Cotización registrada', NULL),
	('I0096', '2026-08-12', '08:10:00', '2026-08-12 13:10:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de disponibilidad', NULL, 'FI-601', 0, 0, 'Precio informado verbalmente', NULL),
	('I0097', '2026-08-12', '09:41:00', '2026-08-12 14:41:00+00', 'WhatsApp', 'C009', 'Pauta Instagram', 'CMP-02', 'E04', 'Solicitud de cotización', 'Q044', 'EL-401', 24, 164, 'Cotización registrada', NULL),
	('I0098', '2026-08-12', '13:38:00', '2026-08-12 18:38:00+00', 'WhatsApp', 'C009', 'No registrado', NULL, 'E04', 'Reclamo o garantía', 'Q040', 'FR-101', 20, NULL, 'Registrada como PQR-10', 'PQR-10'),
	('I0099', '2026-08-13', '08:29:00', '2026-08-13 13:29:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'SU-302', 15, NULL, 'Sin disponibilidad informada', NULL),
	('I0100', '2026-08-13', '15:20:00', '2026-08-13 20:20:00+00', 'Instagram', NULL, 'Pauta Instagram', 'CMP-02', NULL, 'Consulta de precio', NULL, 'EL-401', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0101', '2026-08-15', '09:02:00', '2026-08-15 14:02:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Consulta de disponibilidad', NULL, 'EL-401', 15, NULL, 'Sin disponibilidad informada', NULL),
	('I0102', '2026-08-15', '15:24:00', '2026-08-15 20:24:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E05', 'Consulta de precio', NULL, 'FI-602', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0103', '2026-08-16', '07:14:00', '2026-08-16 12:14:00+00', 'WhatsApp', 'C007', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q068', 'RE-502', 240, 380, 'Cotización registrada', NULL),
	('I0104', '2026-08-16', '19:40:00', '2026-08-17 00:40:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'SU-301', 240, NULL, 'Respondida sin cotización', NULL),
	('I0105', '2026-08-16', '22:16:00', '2026-08-17 03:16:00+00', 'WhatsApp', 'C008', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q018', 'EL-401', 540, 600, 'Cotización registrada', NULL),
	('I0106', '2026-08-17', '08:48:00', '2026-08-17 13:48:00+00', 'Mostrador', 'C001', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q017', 'RE-501', 72, 72, 'Cotización registrada', NULL),
	('I0107', '2026-08-18', '05:49:00', '2026-08-18 10:49:00+00', 'WhatsApp', 'C007', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q088', 'SU-302', 390, 450, 'Cotización registrada', NULL),
	('I0108', '2026-08-18', '06:27:00', '2026-08-18 11:27:00+00', 'Teléfono', 'C012', 'Referido', NULL, 'E03', 'Solicitud de cotización', 'Q084', 'EL-401', 390, 1590, 'Cotización registrada', NULL),
	('I0109', '2026-08-18', '09:24:00', '2026-08-18 14:24:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'RE-501', 300, NULL, 'Sin disponibilidad informada', NULL),
	('I0110', '2026-08-18', '17:22:00', '2026-08-18 22:22:00+00', 'Teléfono', 'C001', 'Cliente recurrente', NULL, 'E05', 'Reclamo o garantía', 'Q017', 'RE-501', 20, NULL, 'Registrada como PQR-04', 'PQR-04'),
	('I0111', '2026-08-19', '08:12:00', '2026-08-19 13:12:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q014', 'FR-101', 24, NULL, 'Cotización registrada', NULL),
	('I0112', '2026-08-19', '22:09:00', '2026-08-20 03:09:00+00', 'WhatsApp', 'C005', 'Referido', NULL, 'E04', 'Solicitud de cotización', 'Q046', 'RE-502', 540, 600, 'Cotización registrada', NULL),
	('I0113', '2026-08-21', '12:51:00', '2026-08-21 17:51:00+00', 'Mostrador', 'C010', 'Perfil de Google', 'CMP-04', 'E03', 'Solicitud de cotización', 'Q004', 'EL-402', 48, NULL, 'Cotización registrada', NULL),
	('I0114', '2026-08-21', '18:51:00', '2026-08-21 23:51:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E03', 'Consulta de disponibilidad', NULL, 'SU-302', 30, 30, 'Precio informado sin registro', NULL),
	('I0115', '2026-08-22', '16:30:00', '2026-08-22 21:30:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', NULL, 'Consulta de precio', NULL, NULL, NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0116', '2026-08-23', '08:27:00', '2026-08-23 13:27:00+00', 'WhatsApp', 'C003', 'Difusión WhatsApp talleres', 'CMP-03', 'E05', 'Solicitud de cotización', 'Q096', 'EL-401', 240, 265, 'Cotización registrada', NULL),
	('I0117', '2026-08-23', '21:57:00', '2026-08-24 02:57:00+00', 'WhatsApp', 'C010', 'Perfil de Google', 'CMP-04', 'E04', 'Solicitud de cotización', 'Q010', 'FR-102', 540, 540, 'Cotización registrada', NULL),
	('I0118', '2026-08-24', '06:24:00', '2026-08-24 11:24:00+00', 'Instagram', 'C001', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q012', 'SU-302', 390, 415, 'Cotización registrada', NULL),
	('I0119', '2026-08-24', '15:54:00', '2026-08-24 20:54:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de disponibilidad', NULL, 'FI-601', 0, 0, 'Precio informado verbalmente', NULL),
	('I0120', '2026-08-25', '11:53:00', '2026-08-25 16:53:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', NULL, 'Consulta de precio', NULL, 'MO-202', NULL, NULL, 'Llamada no contestada', NULL),
	('I0121', '2026-08-26', '12:00:00', '2026-08-26 17:00:00+00', 'WhatsApp', 'C007', 'Contacto saliente', NULL, 'E05', 'Seguimiento postventa', 'Q068', 'RE-502', NULL, NULL, 'Cliente satisfecho', NULL),
	('I0122', '2026-08-26', '16:38:00', '2026-08-26 21:38:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de compatibilidad', NULL, 'MO-202', 0, 0, 'Precio informado verbalmente', NULL),
	('I0123', '2026-08-26', '20:17:00', '2026-08-27 01:17:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', NULL, 'Consulta de precio', NULL, 'FR-101', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0124', '2026-08-27', '09:03:00', '2026-08-27 14:03:00+00', 'Mostrador', 'C004', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q087', 'FR-101', 840, 840, 'Cotización registrada', NULL),
	('I0125', '2026-08-27', '10:11:00', '2026-08-27 15:11:00+00', 'Mostrador', 'C003', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q021', 'RE-501', 24, 24, 'Cotización registrada', NULL),
	('I0126', '2026-08-27', '13:44:00', '2026-08-27 18:44:00+00', 'WhatsApp', 'C004', 'Difusión WhatsApp talleres', 'CMP-03', NULL, 'Solicitud de cotización', 'Q061', 'FI-602', 72, 82, 'Cotización registrada', NULL),
	('I0127', '2026-08-28', '12:53:00', '2026-08-28 17:53:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E03', 'Consulta de precio', NULL, NULL, 0, 0, 'Precio informado verbalmente', NULL),
	('I0128', '2026-08-28', '13:44:00', '2026-08-28 18:44:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q087', 'FR-101', 130, NULL, 'Informado', NULL),
	('I0129', '2026-08-29', '08:15:00', '2026-08-29 13:15:00+00', 'Teléfono', 'C008', 'Perfil de Google', 'CMP-04', 'E03', 'Solicitud de cotización', 'Q028', 'FI-602', 240, 240, 'Cotización registrada', NULL),
	('I0130', '2026-08-29', '11:17:00', '2026-08-29 16:17:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Consulta de disponibilidad', NULL, 'FI-602', 420, NULL, 'Respondida sin cotización', NULL),
	('I0131', '2026-08-29', '13:37:00', '2026-08-29 18:37:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'SU-301', 1100, NULL, 'Derivada a WhatsApp', NULL),
	('I0132', '2026-08-29', '14:06:00', '2026-08-29 19:06:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E03', 'Consulta de disponibilidad', NULL, 'SU-301', 420, NULL, 'Respondida sin cotización', NULL),
	('I0133', '2026-08-29', '17:51:00', '2026-08-29 22:51:00+00', 'Teléfono', 'C008', 'No registrado', NULL, 'E04', 'Estado del pedido', 'Q028', 'FI-602', 40, NULL, 'Informado', NULL),
	('I0134', '2026-08-31', '08:01:00', '2026-08-31 13:01:00+00', 'WhatsApp', 'C005', 'Cliente recurrente', NULL, 'E04', 'Consulta de disponibilidad', NULL, 'FR-102', 15, NULL, 'Respondida sin cotización', NULL),
	('I0135', '2026-09-01', '10:06:00', '2026-09-01 15:06:00+00', 'WhatsApp', 'C006', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q041', 'FI-601', 72, 112, 'Cotización registrada', NULL),
	('I0136', '2026-09-01', '15:39:00', '2026-09-01 20:39:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'MO-201', 120, NULL, 'Respondida sin cotización', NULL),
	('I0137', '2026-09-02', '14:15:00', '2026-09-02 19:15:00+00', 'Correo', 'C006', 'No registrado', NULL, 'E03', 'Reclamo o garantía', 'Q041', 'FI-601', 90, NULL, 'Registrada como PQR-05', 'PQR-05'),
	('I0138', '2026-09-02', '17:27:00', '2026-09-02 22:27:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'FR-101', 380, NULL, 'Derivada a WhatsApp', NULL),
	('I0139', '2026-09-03', '09:41:00', '2026-09-03 14:41:00+00', 'Instagram', 'C008', 'No registrado', NULL, NULL, 'Reclamo o garantía', 'Q028', 'FI-602', NULL, NULL, 'Registrada como PQR-08', 'PQR-08'),
	('I0140', '2026-09-03', '12:56:00', '2026-09-03 17:56:00+00', 'WhatsApp', 'C005', 'Referido', NULL, 'E05', 'Solicitud de cotización', 'Q007', 'FR-102', 48, 143, 'Cotización registrada', NULL),
	('I0141', '2026-09-04', '08:45:00', '2026-09-04 13:45:00+00', 'WhatsApp', 'C003', 'Difusión WhatsApp talleres', 'CMP-03', 'E05', 'Solicitud de cotización', 'Q079', 'RE-502', 240, 240, 'Cotización registrada', NULL),
	('I0142', '2026-09-04', '09:35:00', '2026-09-04 14:35:00+00', 'WhatsApp', 'C011', 'Difusión WhatsApp talleres', 'CMP-03', 'E05', 'Solicitud de cotización', 'Q006', 'MO-202', 150, 245, 'Cotización registrada', NULL),
	('I0143', '2026-09-04', '15:32:00', '2026-09-04 20:32:00+00', 'WhatsApp', 'C005', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q007', 'FR-102', 5, NULL, 'Informado tras llamar a bodega', NULL),
	('I0144', '2026-09-04', '17:23:00', '2026-09-04 22:23:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de disponibilidad', NULL, 'FR-101', 1440, NULL, 'Respondida sin cotización', NULL),
	('I0145', '2026-09-04', '17:42:00', '2026-09-04 22:42:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', NULL, 'Consulta de precio', NULL, 'RE-501', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0146', '2026-09-04', '18:04:00', '2026-09-04 23:04:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', NULL, 'Consulta de precio', NULL, 'EL-401', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0147', '2026-09-05', '07:56:00', '2026-09-05 12:56:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'FR-101', 240, NULL, 'Derivada a WhatsApp', NULL),
	('I0148', '2026-09-05', '09:05:00', '2026-09-05 14:05:00+00', 'WhatsApp', 'C006', 'Publicación Instagram', 'CMP-05', 'E04', 'Solicitud de cotización', 'Q015', 'SU-301', 72, 3035, 'Cotización registrada', NULL),
	('I0149', '2026-09-05', '11:45:00', '2026-09-05 16:45:00+00', 'Teléfono', 'C001', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'SU-301', 0, NULL, 'Respondida sin cotización', NULL),
	('I0150', '2026-09-07', '05:49:00', '2026-09-07 10:49:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q064', 'FI-601', 390, 400, 'Cotización registrada', NULL),
	('I0151', '2026-09-07', '07:14:00', '2026-09-07 12:14:00+00', 'Correo', 'C007', 'Referido', NULL, 'E05', 'Solicitud de cotización', 'Q085', 'EL-401', 240, 240, 'Cotización registrada', NULL),
	('I0152', '2026-09-07', '10:39:00', '2026-09-07 15:39:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E05', 'Estado del pedido', 'Q064', 'FI-601', 25, NULL, 'Informado', NULL),
	('I0153', '2026-09-07', '11:46:00', '2026-09-07 16:46:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, NULL, 240, NULL, 'Derivada a WhatsApp', NULL),
	('I0154', '2026-09-07', '13:40:00', '2026-09-07 18:40:00+00', 'WhatsApp', 'C008', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q052', 'SU-302', 24, 24, 'Cotización registrada', NULL),
	('I0155', '2026-09-07', '14:29:00', '2026-09-07 19:29:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, 'FI-601', 240, NULL, 'Respondida sin cotización', NULL),
	('I0156', '2026-09-08', '09:29:00', '2026-09-08 14:29:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de disponibilidad', NULL, 'FI-601', 2160, NULL, 'Derivada a WhatsApp', NULL),
	('I0157', '2026-09-08', '14:15:00', '2026-09-08 19:15:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'RE-501', 90, NULL, 'Sin disponibilidad informada', NULL),
	('I0158', '2026-09-08', '15:17:00', '2026-09-08 20:17:00+00', 'WhatsApp', 'C007', 'Referido', NULL, 'E04', 'Solicitud de cotización', 'Q022', 'EL-401', 150, 190, 'Cotización registrada', NULL),
	('I0159', '2026-09-09', '10:41:00', '2026-09-09 15:41:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', NULL, 'Consulta de compatibilidad', NULL, NULL, NULL, NULL, 'Llamada no contestada', NULL),
	('I0160', '2026-09-09', '14:15:00', '2026-09-09 19:15:00+00', 'WhatsApp', 'C007', 'No registrado', NULL, 'E04', 'Estado del pedido', 'Q022', 'EL-401', 40, NULL, 'Informado', NULL),
	('I0161', '2026-09-09', '16:45:00', '2026-09-09 21:45:00+00', 'WhatsApp', 'C005', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q090', 'RE-501', 1200, 1200, 'Cotización registrada', NULL),
	('I0162', '2026-09-09', '17:29:00', '2026-09-09 22:29:00+00', 'WhatsApp', 'C011', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'MO-202', 420, NULL, 'Respondida sin cotización', NULL),
	('I0163', '2026-09-10', '07:40:00', '2026-09-10 12:40:00+00', 'WhatsApp', 'C004', 'Difusión WhatsApp talleres', 'CMP-03', 'E05', 'Solicitud de cotización', 'Q059', 'MO-202', 72, 72, 'Cotización registrada', NULL),
	('I0164', '2026-09-10', '08:15:00', '2026-09-10 13:15:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'RE-501', 30, NULL, 'Sin disponibilidad informada', NULL),
	('I0165', '2026-09-10', '10:38:00', '2026-09-10 15:38:00+00', 'WhatsApp', 'C010', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q049', 'MO-202', 48, 88, 'Cotización registrada', NULL),
	('I0166', '2026-09-11', '08:06:00', '2026-09-11 13:06:00+00', 'WhatsApp', 'C004', 'Cliente recurrente', NULL, 'E04', 'Reclamo o garantía', 'Q059', 'MO-202', 90, NULL, 'Registrada como PQR-06', 'PQR-06'),
	('I0167', '2026-09-12', '13:49:00', '2026-09-12 18:49:00+00', 'WhatsApp', 'C004', 'Difusión WhatsApp talleres', 'CMP-03', 'E05', 'Solicitud de cotización', 'Q066', 'FI-602', 48, 88, 'Cotización registrada', NULL),
	('I0168', '2026-09-12', '14:16:00', '2026-09-12 19:16:00+00', 'Teléfono', 'C004', 'Cliente recurrente', NULL, 'E03', 'Estado del pedido', 'Q066', 'FI-602', 130, NULL, 'Informado tras llamar a bodega', NULL),
	('I0169', '2026-09-12', '18:18:00', '2026-09-12 23:18:00+00', 'WhatsApp', 'C007', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q024', 'EL-402', 840, 2880, 'Cotización registrada', NULL),
	('I0170', '2026-09-13', '12:32:00', '2026-09-13 17:32:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, NULL, 2160, NULL, 'Derivada a WhatsApp', NULL),
	('I0171', '2026-09-13', '14:07:00', '2026-09-13 19:07:00+00', 'Teléfono', 'C005', 'Cliente recurrente', NULL, 'E03', 'Consulta de disponibilidad', NULL, 'MO-202', 0, 0, 'Precio informado sin registro', NULL),
	('I0172', '2026-09-13', '15:10:00', '2026-09-13 20:10:00+00', 'Teléfono', 'C010', 'Perfil de Google', 'CMP-04', 'E03', 'Solicitud de cotización', 'Q005', 'FI-601', 72, NULL, 'Cotización registrada', NULL),
	('I0173', '2026-09-14', '11:58:00', '2026-09-14 16:58:00+00', 'Correo', 'C008', 'No registrado', NULL, 'E02', 'Solicitud de cotización', 'Q043', 'RE-502', 72, 72, 'Cotización registrada', NULL),
	('I0174', '2026-09-14', '18:07:00', '2026-09-14 23:07:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'EL-401', 420, NULL, 'Sin disponibilidad informada', NULL),
	('I0175', '2026-09-16', '13:16:00', '2026-09-16 18:16:00+00', 'Instagram', 'C004', 'Cliente recurrente', NULL, NULL, 'Solicitud de cotización', 'Q094', 'FI-602', 1200, 1340, 'Cotización registrada', NULL),
	('I0176', '2026-09-16', '20:32:00', '2026-09-17 01:32:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de compatibilidad', NULL, 'FR-101', 380, NULL, 'Derivada a WhatsApp', NULL),
	('I0177', '2026-09-16', '20:45:00', '2026-09-17 01:45:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', NULL, 'Consulta de compatibilidad', NULL, 'EL-401', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0178', '2026-09-17', '23:22:00', '2026-09-18 04:22:00+00', 'Teléfono', 'C001', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q019', 'MO-202', 540, 540, 'Cotización registrada', NULL),
	('I0179', '2026-09-19', '06:01:00', '2026-09-19 11:01:00+00', 'Instagram', 'C002', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q037', 'FI-602', 390, 390, 'Cotización registrada', NULL),
	('I0180', '2026-09-19', '10:45:00', '2026-09-19 15:45:00+00', 'WhatsApp', 'C009', 'Publicación Instagram', 'CMP-05', 'E04', 'Solicitud de cotización', 'Q075', 'EL-402', 24, 164, 'Cotización registrada', NULL),
	('I0181', '2026-09-19', '13:30:00', '2026-09-19 18:30:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q086', 'RE-502', 1200, 1200, 'Cotización registrada', NULL),
	('I0182', '2026-09-19', '20:22:00', '2026-09-20 01:22:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', NULL, 'Consulta de compatibilidad', NULL, 'RE-501', NULL, NULL, 'Sin respuesta registrada', NULL),
	('I0183', '2026-09-20', '09:52:00', '2026-09-20 14:52:00+00', 'WhatsApp', 'C002', 'Cliente recurrente', NULL, 'E04', 'Reclamo o garantía', 'Q086', 'RE-502', 240, NULL, 'Registrada como PQR-09', 'PQR-09'),
	('I0184', '2026-09-20', '15:39:00', '2026-09-20 20:39:00+00', 'WhatsApp', 'C010', 'Contacto saliente', NULL, 'E05', 'Seguimiento postventa', 'Q049', 'MO-202', NULL, NULL, 'Cliente satisfecho', NULL),
	('I0185', '2026-09-21', '10:19:00', '2026-09-21 15:19:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q071', 'RE-502', 72, 112, 'Cotización registrada', NULL),
	('I0186', '2026-09-21', '14:53:00', '2026-09-21 19:53:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'EL-401', 1440, NULL, 'Derivada a WhatsApp', NULL),
	('I0187', '2026-09-21', '15:35:00', '2026-09-21 20:35:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'EL-401', 240, NULL, 'Respondida sin cotización', NULL),
	('I0188', '2026-09-22', '07:10:00', '2026-09-22 12:10:00+00', 'Mostrador', 'C011', 'Cliente recurrente', NULL, 'E05', 'Consulta de disponibilidad', NULL, 'SU-301', 0, 0, 'Precio informado sin registro', NULL),
	('I0189', '2026-09-23', '10:04:00', '2026-09-23 15:04:00+00', 'WhatsApp', 'C001', 'Cliente recurrente', NULL, 'E05', 'Solicitud de cotización', 'Q070', 'MO-202', 24, 34, 'Cotización registrada', NULL),
	('I0190', '2026-09-23', '15:13:00', '2026-09-23 20:13:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E05', 'Consulta de disponibilidad', NULL, 'FI-602', 0, 0, 'Precio informado verbalmente', NULL),
	('I0191', '2026-09-23', '22:16:00', '2026-09-24 03:16:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de disponibilidad', NULL, NULL, 720, NULL, 'Derivada a WhatsApp', NULL),
	('I0192', '2026-09-23', '22:41:00', '2026-09-24 03:41:00+00', 'WhatsApp', 'C012', 'Referido', NULL, 'E04', 'Solicitud de cotización', 'Q067', 'RE-501', 540, 680, 'Cotización registrada', NULL),
	('I0193', '2026-09-24', '10:29:00', '2026-09-24 15:29:00+00', 'WhatsApp', 'C007', 'No registrado', NULL, 'E05', 'Reclamo o garantía', 'Q085', 'EL-401', 240, NULL, 'Registrada como PQR-07', 'PQR-07'),
	('I0194', '2026-09-24', '16:20:00', '2026-09-24 21:20:00+00', 'Teléfono', NULL, 'Perfil de Google', 'CMP-04', 'E05', 'Consulta de precio', NULL, 'EL-402', 0, NULL, 'Sin disponibilidad informada', NULL),
	('I0195', '2026-09-25', '13:27:00', '2026-09-25 18:27:00+00', 'Facebook', NULL, 'Publicación Facebook', 'CMP-05', 'E04', 'Consulta de precio', NULL, NULL, 2160, NULL, 'Respondida sin cotización', NULL),
	('I0196', '2026-09-25', '21:49:00', '2026-09-26 02:49:00+00', 'Teléfono', 'C011', 'No registrado', NULL, 'E05', 'Solicitud de cotización', 'Q036', 'RE-502', 540, 540, 'Cotización registrada', NULL),
	('I0197', '2026-09-26', '08:35:00', '2026-09-26 13:35:00+00', 'WhatsApp', 'C003', 'Cliente recurrente', NULL, 'E04', 'Solicitud de cotización', 'Q009', 'RE-501', 240, 265, 'Cotización registrada', NULL),
	('I0198', '2026-09-26', '09:49:00', '2026-09-26 14:49:00+00', 'Instagram', NULL, 'Publicación Instagram', 'CMP-05', 'E04', 'Consulta de precio', NULL, 'EL-401', 720, NULL, 'Respondida sin cotización', NULL),
	('I0199', '2026-09-26', '13:51:00', '2026-09-26 18:51:00+00', 'WhatsApp', 'C009', 'Contacto saliente', NULL, 'E05', 'Seguimiento postventa', 'Q075', 'EL-402', NULL, NULL, 'Sin respuesta del cliente', NULL),
	('I0200', '2026-09-29', '10:28:00', '2026-09-29 15:28:00+00', 'WhatsApp', 'C009', 'No registrado', NULL, 'E05', 'Estado del pedido', 'Q047', 'MO-202', 5, NULL, 'Informado', NULL);
INSERT INTO carsystem.hist_interacciones (interaccion_id, fecha, hora_entrada, entrada_at, canal, cliente_id, origen_contacto, campana_id, asesor_id, motivo, cotizacion_id, sku_consultado, minutos_primera_respuesta, minutos_envio_precio, resultado, pqr_id) VALUES
	('I0201', '2026-09-29', '13:15:00', '2026-09-29 18:15:00+00', 'WhatsApp', 'C009', 'No registrado', NULL, 'E04', 'Solicitud de cotización', 'Q047', 'MO-202', 1200, 1295, 'Cotización registrada', NULL),
	('I0202', '2026-09-30', '14:44:00', '2026-09-30 19:44:00+00', 'Teléfono', 'C007', 'Cliente recurrente', NULL, 'E03', 'Solicitud de cotización', 'Q076', 'MO-202', 24, 24, 'Cotización registrada', NULL),
	('I0203', '2026-09-30', '14:55:00', '2026-09-30 19:55:00+00', 'Teléfono', 'C004', 'Cliente recurrente', NULL, 'E03', 'Consulta de disponibilidad', NULL, 'EL-401', 0, 0, 'Precio informado sin registro', NULL),
	('I0204', '2026-10-03', '15:22:00', '2026-10-03 20:22:00+00', 'WhatsApp', 'C003', 'Contacto saliente', NULL, 'E04', 'Seguimiento postventa', 'Q071', 'RE-502', NULL, NULL, 'Cliente satisfecho', NULL);


--
-- Data for Name: hist_publicaciones; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.hist_publicaciones (post_id, fecha, red, formato, tema, texto, campana_id, pagada, alcance, me_gusta, comentarios, compartidos, guardados, interacciones, clics_enlace, mensajes_directos) VALUES
	('P01', '2026-07-02', 'Instagram', 'Imagen', 'Promoción frenos', 'Temporada de vacaciones: revisa tus frenos antes de viajar. Pastillas Frenotec desde $119.000. Escríbenos.', 'CMP-01', true, 4856, 118, 13, 8, 26, 165, 58, 20),
	('P02', '2026-07-06', 'Instagram', 'Imagen', 'Disponibilidad general', '¡Tenemos repuestos para tu vehículo! Llámanos o visítanos en Guayabal.', 'CMP-05', false, 785, 11, 1, 0, 4, 16, 3, 2),
	('P03', '2026-07-09', 'Facebook', 'Imagen', 'Disponibilidad general', '¡Tenemos repuestos para tu vehículo! Llámanos o visítanos en Guayabal.', 'CMP-05', false, 406, 3, 1, 0, 1, 5, 1, 1),
	('P04', '2026-07-10', 'Instagram', 'Carrusel', 'Promoción frenos', '¿Ruidos al frenar? 3 señales de que tus pastillas necesitan cambio. Pastillas desde $119.000.', 'CMP-01', true, 6539, 159, 17, 11, 35, 222, 78, 27),
	('P05', '2026-07-15', 'Instagram', 'Reel', 'Educativo', 'Cómo saber si tus pastillas de freno están gastadas (en 30 segundos).', 'CMP-05', false, 4159, 212, 23, 35, 25, 295, 24, 4),
	('P06', '2026-07-18', 'Instagram', 'Imagen', 'Promoción frenos', 'Último fin de semana de vacaciones: frenos listos. Pregunta por tu referencia.', 'CMP-01', true, 5014, 122, 13, 8, 27, 170, 60, 21),
	('P07', '2026-07-23', 'Instagram', 'Historia', 'Equipo', 'Así se ve un lunes en bodega 📦', 'CMP-05', false, 655, 29, 0, 0, 0, 29, 1, 0),
	('P08', '2026-07-29', 'Facebook', 'Imagen', 'Disponibilidad general', 'Filtros, frenos, suspensión y más. Atención de lunes a sábado.', 'CMP-05', false, 409, 3, 1, 0, 1, 5, 1, 1),
	('P09', '2026-08-01', 'Instagram', 'Imagen', 'Baterías', 'Temporada de lluvias: que tu batería no te deje varado. Baterías 12V con instalación.', 'CMP-02', true, 7700, 187, 20, 13, 41, 261, 92, 32),
	('P10', '2026-08-05', 'Instagram', 'Reel', 'Baterías', '¿Tu carro no prende en las mañanas? Puede ser la batería.', 'CMP-02', true, 9221, 225, 25, 15, 48, 313, 110, 38),
	('P11', '2026-08-06', 'Facebook', 'Imagen', 'Baterías', 'Baterías 12V 60Ah. Pregunta por la tuya.', 'CMP-02', true, 2400, 34, 3, 2, 9, 48, 28, 10),
	('P12', '2026-08-12', 'Instagram', 'Carrusel', 'Baterías', 'Batería, alternador o motor de arranque: ¿cómo saber cuál falla?', 'CMP-02', true, 6860, 167, 18, 11, 37, 233, 82, 28),
	('P13', '2026-08-19', 'Instagram', 'Imagen', 'Disponibilidad general', '¡Tenemos repuestos para tu vehículo!', 'CMP-05', false, 572, 8, 1, 0, 3, 12, NULL, 2),
	('P14', '2026-08-22', 'Instagram', 'Reel', 'Educativo', 'Cambio de filtro de aire en Renault Logan paso a paso.', 'CMP-05', false, 3999, 203, 22, 33, 25, 283, 23, 4),
	('P15', '2026-08-27', 'Instagram', 'Imagen', 'Talleres', 'Talleres aliados: descuentos por volumen. Escríbenos al WhatsApp.', 'CMP-05', false, 709, 13, 1, 0, 5, 19, 6, 4),
	('P16', '2026-09-02', 'Instagram', 'Historia', 'Equipo', 'Nuestro mensajero saliendo a la ruta de la mañana.', 'CMP-05', false, 585, 26, 0, 0, 0, 26, 1, 0),
	('P17', '2026-09-05', 'Facebook', 'Imagen', 'Disponibilidad general', 'Repuestos para Chevrolet, Renault, Mazda y más.', 'CMP-05', false, 341, 2, 1, 0, 1, 4, 1, 1),
	('P18', '2026-09-09', 'Instagram', 'Reel', 'Educativo', '¿Qué significa el testigo de temperatura? Revisa termostato y radiador.', 'CMP-05', false, 3368, 172, 19, 28, 20, 239, 20, 4),
	('P19', '2026-09-14', 'Instagram', 'Imagen', 'Disponibilidad general', 'Llegó mercancía nueva. Pregunta por disponibilidad.', 'CMP-05', false, 565, 7, 1, 0, 3, 11, 2, 1),
	('P20', '2026-09-18', 'Instagram', 'Carrusel', 'Suspensión', 'Amortiguadores: cada cuántos kilómetros revisarlos.', 'CMP-05', false, 1992, 101, 11, 16, 13, 141, 11, 2),
	('P21', '2026-09-23', 'Instagram', 'Imagen', 'Disponibilidad general', '¡Tenemos repuestos para tu vehículo!', 'CMP-05', false, 490, 7, 1, 0, 2, 10, 1, 1),
	('P22', '2026-09-28', 'Facebook', 'Imagen', 'Talleres', '¿Tienes taller? Pregunta por nuestras condiciones para talleres.', 'CMP-05', false, 288, 2, 1, 0, 1, 4, 2, 1);


--
-- Data for Name: meta; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.meta (clave, valor) VALUES
	('csv_cargados', '2026-12-02T01:40:16Z'),
	('version_esquema', '3');


--
-- Data for Name: movimientos_stock; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.movimientos_stock (movimiento_id, sku, tipo, cantidad, conteo_id, cierre_id, usuario_id, nota, creado_en) OVERRIDING SYSTEM VALUE VALUES
	(1, 'FR-101', 'saldo_inicial', 12, 1, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(2, 'FR-102', 'saldo_inicial', 9, 2, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(3, 'MO-201', 'saldo_inicial', 18, 3, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(4, 'MO-202', 'saldo_inicial', 8, 4, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(5, 'SU-301', 'saldo_inicial', 11, 5, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(6, 'SU-302', 'saldo_inicial', 10, 6, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(7, 'EL-401', 'saldo_inicial', 7, 7, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(8, 'EL-402', 'saldo_inicial', 5, 8, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(9, 'RE-501', 'saldo_inicial', 6, 9, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(10, 'RE-502', 'saldo_inicial', 12, 10, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(11, 'FI-601', 'saldo_inicial', 15, 11, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00'),
	(12, 'FI-602', 'saldo_inicial', 14, 12, NULL, NULL, 'Saldo inicial = conteo físico (D1)', '2026-12-02 01:40:16.475357+00');


--
-- Data for Name: prompts; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: recordatorios; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: reglas_precio; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: responsabilidades; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.responsabilidades (empleado_id, orden, descripcion) VALUES
	('E01', 1, 'Negociación con proveedores'),
	('E01', 2, 'Aprobación de compras de inventario'),
	('E01', 3, 'Relación con talleres antiguos'),
	('E01', 4, 'Decisiones de inversión'),
	('E02', 1, 'Consolida la hoja de cotizaciones cada viernes'),
	('E02', 2, 'Autoriza descuentos'),
	('E02', 3, 'Atiende clientes por correo'),
	('E02', 4, 'Gestiona quejas'),
	('E03', 1, 'Atención presencial'),
	('E03', 2, 'Línea fija'),
	('E03', 3, 'Cotizaciones verbales en mostrador'),
	('E03', 4, 'Cierre de caja con Diana'),
	('E04', 1, 'WhatsApp del mostrador'),
	('E04', 2, 'Mensajes que llegan de Instagram'),
	('E04', 3, 'Seguimiento de pedidos'),
	('E05', 1, 'Visita talleres dos veces por semana'),
	('E05', 2, 'Atiende pedidos de talleres'),
	('E05', 3, 'Difusión de promociones a talleres'),
	('E06', 1, 'Recepción de mercancía'),
	('E06', 2, 'Conteos físicos'),
	('E06', 3, 'Actualización de la hoja de inventario'),
	('E06', 4, 'Garantías con proveedores'),
	('E07', 1, 'Alistamiento de pedidos'),
	('E07', 2, 'Rutas de 10:00 a. m. y 3:00 p. m.'),
	('E07', 3, 'Entrega de facturas y cobro contraentrega'),
	('E08', 1, 'Facturación electrónica'),
	('E08', 2, 'Cartera de talleres'),
	('E08', 3, 'Pagos a proveedores'),
	('E08', 4, 'Copias de seguridad'),
	('E09', 1, 'Publicaciones en Instagram y Facebook'),
	('E09', 2, 'Pauta digital'),
	('E09', 3, 'Respuesta inicial a mensajes directos');


--
-- Data for Name: sesiones; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: solicitud_items; Type: TABLE DATA; Schema: carsystem; Owner: -
--



--
-- Data for Name: testimonios; Type: TABLE DATA; Schema: carsystem; Owner: -
--

INSERT INTO carsystem.testimonios (testimonio_id, empleado_id, fecha, tema, evidencias_relacionadas) VALUES
	('TES-01', 'E01', '2026-10-20', 'Sabe cuánto vende, pero no cuánto deja de vender ni por qué.', '{COT-01,VTA-01}'),
	('TES-02', 'E02', '2026-10-20', 'Completa la hoja los viernes, incluidos motivos de pérdida que no presenció.', '{COT-01}'),
	('TES-03', 'E03', '2026-10-21', 'Prioriza al cliente presente; los precios dados por teléfono casi nunca se anotan.', '{INT-01}'),
	('TES-04', 'E04', '2026-10-21', 'Anota el saludo como tiempo de respuesta; el precio espera a que bodega confirme.', '{AT-01,AT-04,AT-06}'),
	('TES-05', 'E05', '2026-10-22', 'Los talleres le escriben a su número y tiene su propia lista de precios con descuentos.', '{AT-05,AT-07,AT-08,DOC-COM-04}'),
	('TES-06', 'E06', '2026-10-22', 'Las salidas pasan a la hoja al final del día; el conteo del 30 de septiembre no cuadró.', '{INV-01,PQR-04,INC-02}'),
	('TES-07', 'E07', '2026-10-23', 'Lo confirmado después de las 10:00 sale en la ruta de la tarde, aunque se haya prometido otra cosa.', '{AT-08,PQR-06}'),
	('TES-08', 'E08', '2026-10-23', 'Factura y hoja de ventas son dos registros de lo mismo; las copias se hacen cuando se acuerda.', '{VTA-01,INC-02}'),
	('TES-09', 'E09', '2026-10-24', 'Pasa los mensajes de Instagram a Valentina y no sabe cuáles terminan en venta.', '{AT-02,MKT-01,MKT-02,DOC-COM-05}');


--
-- Name: auditoria_auditoria_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.auditoria_auditoria_id_seq', 73, true);


--
-- Name: calidad_datos_calidad_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.calidad_datos_calidad_id_seq', 46, true);


--
-- Name: cierres_cierre_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.cierres_cierre_id_seq', 6, true);


--
-- Name: compatibilidades_compatibilidad_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.compatibilidades_compatibilidad_id_seq', 26, true);


--
-- Name: conocimiento_conocimiento_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.conocimiento_conocimiento_id_seq', 1, false);


--
-- Name: conteos_inventario_conteo_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.conteos_inventario_conteo_id_seq', 12, true);


--
-- Name: herramientas_herramienta_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.herramientas_herramienta_id_seq', 23, true);


--
-- Name: movimientos_stock_movimiento_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.movimientos_stock_movimiento_id_seq', 14, true);


--
-- Name: prompts_prompt_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.prompts_prompt_id_seq', 1, false);


--
-- Name: proveedores_proveedor_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.proveedores_proveedor_id_seq', 6, true);


--
-- Name: recordatorios_recordatorio_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.recordatorios_recordatorio_id_seq', 6, true);


--
-- Name: reglas_precio_regla_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.reglas_precio_regla_id_seq', 1, false);


--
-- Name: solicitud_items_item_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.solicitud_items_item_id_seq', 4, true);


--
-- Name: solicitudes_solicitud_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.solicitudes_solicitud_id_seq', 22, true);


--
-- Name: usuarios_usuario_id_seq; Type: SEQUENCE SET; Schema: carsystem; Owner: -
--

SELECT pg_catalog.setval('carsystem.usuarios_usuario_id_seq', 8, true);


--
-- PostgreSQL database dump complete
--


