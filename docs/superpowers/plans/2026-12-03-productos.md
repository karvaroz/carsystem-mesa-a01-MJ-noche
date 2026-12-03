# Productos Page Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gerencia adds a product with its photos, and edits existing ones, from a new page in the app.

**Architecture:** A new router, `app/api/productos.py`, saves the product, its inventory record, its vehicles and a new supplier in one transaction. Migration v9 adds only permissions and audit triggers. The page is a static Next.js page that follows `gerencia/clientes`; photos upload after the product exists, through the current `/api/imagenes` flow.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, psycopg 3, PostgreSQL 17, pytest; Next.js 16.4.6 static export, React 19; Node 24 (`node --test`). No new dependencies.

**Spec:** [DESIGN-PROD-01](../../design/DESIGN-PROD-01.md) and [ADR-011](../../architecture/decisions/ADR-011-alta-de-productos.md)

## Gates (harness, must hold before any task starts)

- **APR-PROD-01 is filled in and unexpired** (design section 13). Transcribed on 2026-12-03 at the owner's express instruction; valid until 2026-12-13.
- Every task is reviewed by someone who did not write it (GOV-AUTH-011). Tasks 1 to 3 also get a separate security-focused review (CQ-REVIEW-004): permissions and input parsing.
- No agent merges, deploys, runs `terraform plan/apply`, or touches RDS, Supabase or AWS. Publishing belongs to the owner.
- Design tasks: TASK-PROD-01 = Tasks 1 to 3, TASK-PROD-02 = Tasks 4 and 5, TASK-PROD-03 = Task 6.

## Global Constraints

- Every endpoint here requires `requiere_rol("gerencia")`: 401 without a session, 403 for asesor.
- `carsystem_api` gets only `INSERT (nombre)` on `proveedores` and `DELETE` on `compatibilidades`. No `DELETE` on `productos` or `existencias`, no `UPDATE` on `proveedores`.
- Cost and supplier never appear in `/api/catalogo` or `/api/existencias`.
- Limits: `nombre` 3–80; `marca` and `referencia_fabricante` 2–40; `especificacion` ≤ 200, optional; `garantia_meses` 0–120; `proveedor` 2–80; `costo_promedio_cop` and `precio_cop` 1–50.000.000; `ubicacion` 2–40; `stock_minimo` 0–10.000; `tiempo_reposicion_dias` 1–365; 1–50 vehicles; vehicle `marca`, `linea`, `motor` ≤ 40, `nota` ≤ 120, years 1950–2030.
- SKU: `^[A-Z]{2}-[0-9]{3}$` (`[0-9]`, not `\d`). Never editable after creation.
- Categories: Frenos, Motor, Suspensión, Eléctrico, Refrigeración, Filtros.
- Money is integer pesos, IVA included, for both cost and price. The system never adds IVA.
- Interface text is Spanish, formal «usted».
- `frontend/out/` is committed and must match the source (`npm run verificar-out`).
- Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing the page (`frontend/AGENTS.md`).

## Review Focus

1. **Photo thumbnails before saving.** The CSP allows `img-src 'self' data:` plus the bucket, not `blob:`. `URL.createObjectURL` previews would be blank in the real app. Use `FileReader.readAsDataURL`. Check in Task 5.
2. **Clicking «Agregar foto» while editing.** The buttons in `Fotos` have no `type`, so inside a `<form>` they would submit it. Render `Fotos` outside the form. Check in Task 5.
3. **Blank optional fields.** `""` or spaces in line, engine, note or specification must be stored as `NULL`, not as an empty line that breaks the public selector. Test in Task 2.
4. **Saving an edit with no changes.** It must not write audit entries or replace vehicle rows. Test in Task 3.
5. **Photos not configured.** `GET /api/imagenes` returns 503; the edit form must still open and save. Check in Task 5.

## Running checks

```bash
docker compose --profile pruebas up -d postgres-pruebas
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix frontend ci
```

`Full checks` means all of these pass:

```bash
.venv/bin/python -m pytest -q
(cd frontend && npx eslint . && npx tsc --noEmit && node --test tests/*.test.mjs && npm run build && npm run verificar-out)
node --test infra/modules/frontend/rutas.test.mjs
```

Run them once before Task 1 and record the result as the baseline.

## File map

| File | Responsibility |
|---|---|
| `db/migraciones/v9.sql` (new) | Two grants, two audit triggers, version 9 |
| `app/db/conexion.py`, `app/db/cargar.py` | Version 9; minimum counts |
| `app/api/productos.py` (new) | Models, vehicle rules, and the four new endpoints |
| `app/api/gerencia.py` | `GET /api/productos` gains three fields; price endpoint untouched |
| `app/reglas/auditoria.py` | One visible audit entry per product save |
| `tests/test_productos.py` (new) | API, permission and migration tests |
| `frontend/lib/producto.mjs` (new), `frontend/tests/producto.test.mjs` (new) | SKU suggestion and vehicle status |
| `frontend/app/gerencia/productos/page.tsx` (new) | List |
| `frontend/app/gerencia/productos/formulario.tsx` (new) | Create and edit dialog |

---

### Task 1: Migration v9 and the loader count

**Files:**
- Create: `db/migraciones/v9.sql`, `tests/test_productos.py`
- Modify: `app/db/conexion.py` (`MIGRACIONES`, `VERSION`), `app/db/cargar.py`, `infra/prod/migrar-base.sh:107`
- Modify (8 → 9): `tests/test_guardia_v3.py:27`, `tests/test_postgres.py:205`, and the `(8, False, 0)` case of `test_probar_respaldo_segun_la_version`. The `comparar` cases pass their version explicitly and stay as they are.

**Interfaces:**
- Produces: `VERSION = 9`; `conteo_correcto(tabla: str, real: int, esperado: int) -> bool` in `app/db/cargar.py`; audit rows of `compatibilidades` with `registro_id` = the SKU.

- [ ] **Step 1: Write the failing tests** in `tests/test_productos.py`

```python
def test_v9_da_solo_los_permisos_necesarios(cfg):
    conn = conectar(cfg)  # rol carsystem_api
    p = lambda t, q: conn.execute("SELECT has_table_privilege(?, ?)", (f"carsystem.{t}", q)).fetchone()[0]
    assert p("compatibilidades", "DELETE")
    assert conn.execute("SELECT has_column_privilege('carsystem.proveedores', 'nombre', 'INSERT')").fetchone()[0]
    assert not any(p(t, q) for t, q in (("productos", "DELETE"), ("existencias", "DELETE"), ("proveedores", "UPDATE"), ("proveedores", "DELETE")))

def test_v9_sobre_v8_no_cambia_datos_y_es_repetible(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    datos = lambda: [conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("productos", "proveedores", "compatibilidades", "auditoria")]
    antes = datos()
    for _ in range(2):
        conn.execute("UPDATE meta SET valor = '8' WHERE clave = 'version_esquema'")
        preparar_base(conn)
        assert version_esquema(conn) == 9 and datos() == antes

def test_proveedores_y_compatibilidades_quedan_auditados(cfg):
    conn = conectar(cfg, cfg.database_url_admin)
    conn.execute("INSERT INTO proveedores (nombre) VALUES ('Prueba S.A.S.')")
    conn.execute("DELETE FROM compatibilidades WHERE compatibilidad_id = 1")
    filas = conn.execute("SELECT tabla, accion, registro_id FROM auditoria ORDER BY auditoria_id DESC LIMIT 2").fetchall()
    assert [(f["tabla"], f["accion"]) for f in filas] == [("compatibilidades", "DELETE"), ("proveedores", "INSERT")]
    assert filas[0]["registro_id"] == "FR-101"

@pytest.mark.parametrize("tabla, real, ok", [("productos", 13, True), ("productos", 11, False), ("existencias", 13, True),
                                             ("clientes", 40, True), ("hist_ventas", 45, False), ("hist_ventas", 44, True)])
def test_conteo_de_la_carga(tabla, real, ok):
    assert conteo_correcto(tabla, real, ESPERADO[tabla]) is ok
```

- [ ] **Step 2: Run them.** `.venv/bin/python -m pytest tests/test_productos.py -q` → FAIL (`conteo_correcto` does not exist).
- [ ] **Step 3: Write `v9.sql`** in the style of `v7.sql`: header comment, `SET search_path`, the two grants, `DROP TRIGGER IF EXISTS auditar` plus `CREATE TRIGGER auditar AFTER INSERT OR DELETE OR UPDATE … fn_auditar(…)` on `proveedores` (key `'proveedor_id'`) and on `compatibilidades` (key `'sku'`, so its rows group with the product), and the `version_esquema` upsert to 9.
- [ ] **Step 4: Implement the rest.** Register version 9. In `cargar.py`, `productos`, `existencias` and `clientes` are minimums and every other table is exact; `__main__` uses `conteo_correcto` and prints «esperado 12 o más» for the minimums. `test_h1_carga_inicial` keeps passing unchanged. In `migrar-base.sh`, remove the sentence that calls `ERR` in `clientes` normal.
- [ ] **Step 5: Run the whole suite.** `.venv/bin/python -m pytest -q` → PASS.
- [ ] **Step 6: Commit** `feat: migration v9 for product management`

---

### Task 2: Create and read products

**Files:**
- Create: `app/api/productos.py`
- Modify: `app/main.py` (import and router list), `app/api/gerencia.py` (`productos`), `tests/test_productos.py`

**Interfaces:**
- Consumes: v9 from Task 1; `transaccion`, `auditar`, `filas` from `app/db/conexion.py`.
- Produces:
  - `class Vehiculo(Estricto)`: `marca, linea, motor, nota: str | None`, `anio_desde, anio_hasta: int | None`
  - `class ProductoCambio(Estricto)`: every field of the form except `sku` and `precio_cop`, with `vehiculos: list[Vehiculo]`
  - `class ProductoNuevo(ProductoCambio)`: adds `sku`, `precio_cop`
  - `texto_compatibilidad(vehiculos: list[Vehiculo]) -> str`
  - `_normalizar(conn, vehiculos: list[Vehiculo], sku: str) -> list[Vehiculo]`: existing spelling of brand and line; raises the «marca nueva sin línea» 422
  - `_proveedor(conn, nombre: str) -> int`
  - `_exigir_margen(conn, sku: str, precio_cop: int) -> None`
  - `_sin_duplicados()`: context manager around the transaction, like `_tramo_unico` in `gerencia.py`
  - `GET /api/productos/{sku}` → `sku`, all `ProductoNuevo` fields. Vehicles in `compatibilidad_id` order, without `requiere_asesor`
  - `GET /api/proveedores` → `["Distribuidora Andina de Frenos", …]`
  - `GET /api/productos` rows gain `categoria`, `marca`, `fotos` (int, only `estado = 'activa'`)

- [ ] **Step 1: Write the failing tests.** Helper `nuevo(**cambios) -> dict` returns the JSON example of design section 6, but with one vehicle of a new brand: `{"marca": "Toyota", "linea": "Corolla", "anio_desde": 2014, "anio_hasta": 2019, "motor": None, "nota": None}`. Helper `crear(cliente, **cambios)` logs in as `gerente1` and posts it.

| Test | Assertions |
|---|---|
| `test_crear_aparece_en_todas_partes` | 201 `{"sku": "FR-103"}`. Found in `/api/catalogo` with `disponible` false; in `/api/catalogo?marca=Toyota&linea=Corolla&anio=2014` and `2019`, not `2020`; «Toyota» in `/api/catalogo/vehiculos`; `/api/existencias` with 0; `/api/productos` with `fotos` 0 |
| `test_con_entrada_se_puede_cotizar` | `POST /api/existencias/FR-103/movimientos` with entrada 5 → catalog `disponible` true; public `solicitud()` for a Toyota Corolla 2016 → `estado == "precio_enviado"`, total 38000 |
| `test_margen_minimo_exacto` | cost 24000: the minimum is 32878 (24000 × 1,3699, rounded up). Price 32877 with a new supplier → 409, message has «mínimo» and «32.878»; no row in `productos`, `existencias`, `proveedores` or `compatibilidades`. Price 32878 → 201 |
| `test_duplicados` | SKU `FR-101` → 409 «Ya existe el SKU FR-101»; `referencia_fabricante` `FT-D1729` → 409 «Otra referencia ya usa ese código de fabricante» |
| `test_proveedor_nuevo_se_crea_una_vez` | «Frenos del Sur», then «frenos del sur» on another SKU → one row |
| `test_vehiculos_invalidos` (parametrized) | 422 for: empty list; line without brand; new brand without line; only `anio_desde`; only `anio_hasta`; 2020–2014; the same vehicle twice with different case; 51 vehicles |
| `test_marca_existente_sin_linea` | `{"marca": "Renault"}` alone → 201 |
| `test_se_conserva_la_escritura_existente` | «mazda» / «cx-30» is stored as «Mazda» / «CX-30» |
| `test_requiere_asesor` (parametrized) | no brand → 1; no line → 1; no years → 1; complete → 0 |
| `test_vacios_se_guardan_como_nulos` | `especificacion`, `linea`, `motor`, `nota` sent as `"  "` → `NULL` in the table |
| `test_solo_gerencia` | all five routes (list, detail, suppliers, POST, PUT): 401 without a session, 403 for `asesor1` |
| `test_no_se_filtra_costo_ni_proveedor` | neither `costo_promedio_cop` nor `proveedor` is a key in `/api/catalogo`, `/api/catalogo/FR-103` or `/api/existencias` (as asesor) |
| `test_campos_extra_y_limites` | unknown field, `sku` «fr-103», `precio_cop` 50000001 and `categoria` «Llantas» → 422 |
| `test_detalle` | `GET /api/productos/FR-103` equals the posted body; `ZZ-999` → 404 |
| `test_respaldo_con_productos_nuevos` | after creating, `respaldar` and `restaurar` to `base_vacia`: equal `conteos`, and inserting a supplier in the copy gets a higher id |

For `texto_compatibilidad`, test the exact text: Mazda 3 2014–2019, Renault alone, and no brand → `"Mazda 3 (2014–2019); Renault; Varios modelos"`.

- [ ] **Step 2: Run them** → FAIL with 404 or 405. The PUT case of `test_solo_gerencia` stays failing until Task 3: add that row there.
- [ ] **Step 3: Implement `POST`, `GET` detail and suppliers.** Decisions:
  - `transaccion(conn, inmediata=True, usuario_id=u["id"])`: the global write lock is what keeps two simultaneous saves from duplicating a supplier or a brand spelling.
  - Insert order: supplier, `productos`, `existencias`, `compatibilidades`, then `_exigir_margen`, which compares against `SELECT precio_minimo(?)`. The trigger does not fire on insert, so this check is mandatory.
  - `requiere_asesor = not (marca and linea and anio_desde and anio_hasta)`.
  - Two vehicles are the same if brand, line, years and engine match ignoring case; the note does not count.
  - `_normalizar` compares with rows in the database first, then with earlier rows of the same request. A brand without a line is valid if that brand has some row with a line in either place, not counting the saved rows of the same SKU (an edit replaces them).
  - `_sin_duplicados` maps `productos_pkey` and `productos_referencia_fabricante_key`; any other constraint is re-raised.
  - Audit: `auditar(conn, u["id"], "crear_producto", "productos", sku, None, {…})` with `nombre`, `categoria`, `marca`, `precio_cop`, `costo_promedio_cop`, `proveedor`, `compatibilidad_texto`.
- [ ] **Step 4: Extend `GET /api/productos`** with the three fields, using one query.
- [ ] **Step 5: Run the whole suite** → PASS.
- [ ] **Step 6: Commit** `feat: create products from the API`

---

### Task 3: Edit products and show one audit entry per save

**Files:**
- Modify: `app/api/productos.py`, `app/reglas/auditoria.py` (`_EVENTOS`), `tests/test_productos.py`

**Interfaces:**
- Consumes: everything Task 2 produces.
- Produces: `PUT /api/productos/{sku}` with a `ProductoCambio` body → 200 `{"sku": …}`; audit action `cambiar_producto`.

- [ ] **Step 1: Write the failing tests**

| Test | Assertions |
|---|---|
| `test_editar_datos` | change `nombre`, `ubicacion` and `proveedor` of FR-101 → detail shows them; price unchanged |
| `test_editar_vehiculos_toca_solo_los_cambiados` | FR-101: remove Mazda 2, add Mazda 6 2014–2018 → ids of the Mazda 3 and CX-30 rows are the same; `?detalle=true` shows exactly one DELETE and one INSERT of `compatibilidades`; `compatibilidad_texto` regenerated |
| `test_editar_sin_vehiculos_conserva_el_texto` | change only `nombre` → `compatibilidad_texto` is identical |
| `test_fi601_conserva_asesor` | change the note of the FI-601 Logan row → all three rows still have `requiere_asesor` 1 |
| `test_subir_costo_sobre_el_margen` | FR-101 (price 128000) with cost 100000 and a new `nombre` → 409, and neither changed |
| `test_datos_sin_cambio_de_costo_no_revisan_margen` | as owner, set the cost of FR-101 to 100000; then change only `nombre` → 200 |
| `test_put_rechaza_sku_y_precio` | body with `sku` or `precio_cop` → 422; unknown SKU → 404 |
| `test_guardar_sin_cambios_no_audita` | for each of the 12 current products, PUT the body from `GET` detail (without `sku` and `precio_cop`) → 200, no new row in `auditoria`, same vehicle ids. Proves that current data passes the new limits |
| `test_marca_que_solo_tiene_linea_en_la_fila_que_se_quita` | FR-103 with only Toyota Corolla → PUT with Toyota and no line → 422 |
| `test_una_accion_una_entrada` | creating with an existing supplier adds one visible entry (`crear_producto`) in `/api/auditoria`, with user `gerente1`; editing data, cost and a vehicle adds one (`cambiar_producto`); with a new supplier, the supplier's INSERT is visible too |

Add the PUT row to `test_solo_gerencia`.

- [ ] **Step 2: Run them** → FAIL with 405.
- [ ] **Step 3: Implement `PUT`.** Same lock as Task 2. Compare with the stored values, as `cambiar_cliente` does, and update `productos` and `existencias` only if one of their fields changed (with `actualizado_en` and `actualizado_por`). For vehicles, compare full normalized rows including the note: delete the missing ones, insert the new ones, leave equal rows alone. Call `_exigir_margen` only if the cost changed. `auditar` receives only the changed fields, before and after.
- [ ] **Step 4: Group the audit.** In `app/reglas/auditoria.py`, the events `crear_producto` and `cambiar_producto` also hide the trigger rows of `existencias` and `compatibilidades` with the same `creado_en` and the same SKU. Extend `_EVENTOS` with a `UNION ALL`; it adds no parameters.
- [ ] **Step 5: Run the whole suite** → PASS, including the current audit tests.
- [ ] **Step 6: Commit** `feat: edit products from the API`

---

### Task 4: Form helpers

**Files:**
- Create: `frontend/lib/producto.mjs`, `frontend/tests/producto.test.mjs`

**Interfaces:**
- Produces, with JSDoc types as in `escenario.mjs`:
  - `sugerirSku(productos: {sku: string, categoria: string}[], categoria: string): string`
  - `precioAutomatico(v: {marca: string, linea: string, anio_desde: string, anio_hasta: string}): boolean`

- [ ] **Step 1: Write the failing tests**

```js
const P = [["FR-101", "Frenos"], ["FR-102", "Frenos"], ["EL-401", "Eléctrico"], ["FR-109", "Motor"]].map(([sku, categoria]) => ({ sku, categoria }))
test("sigue el número más alto del prefijo, aunque esté en otra categoría", () => assert.equal(sugerirSku(P, "Frenos"), "FR-110"))
test("categoría sin productos: sin sugerencia", () => assert.equal(sugerirSku(P, "Filtros"), ""))
test("prefijo agotado: sin sugerencia", () => assert.equal(sugerirSku([{ sku: "FR-999", categoria: "Frenos" }], "Frenos"), ""))
test("empate de prefijos: el primero en orden alfabético", () =>
  assert.equal(sugerirSku([{ sku: "ZZ-100", categoria: "Motor" }, { sku: "MO-201", categoria: "Motor" }], "Motor"), "MO-202"))
test("precio automático solo con marca, línea y los dos años", () => {
  const v = { marca: "Mazda", linea: "3", anio_desde: "2014", anio_hasta: "2019" }
  assert.equal(precioAutomatico(v), true)
  for (const k of Object.keys(v)) assert.equal(precioAutomatico({ ...v, [k]: " " }), false)
})
```

- [ ] **Step 2: Run** `(cd frontend && node --test tests/producto.test.mjs)` → FAIL, module not found.
- [ ] **Step 3: Implement both functions.** Run again → PASS.
- [ ] **Step 4: Commit** `feat: product form helpers`

---

### Task 5: The Productos page

**Files:**
- Create: `frontend/app/gerencia/productos/page.tsx`, `frontend/app/gerencia/productos/formulario.tsx`
- Modify: `frontend/components/encabezado.tsx` («Productos» before «Precios y reglas»), `frontend/app/gerencia/auditoria/page.tsx`, `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml` (route list), `frontend/out/`

**Interfaces:**
- Consumes: the endpoints of Tasks 2 and 3; `sugerirSku`, `precioAutomatico`; `subirFoto`, `MAX_FOTOS` from `lib/fotos.ts`; `Fotos` from `components/fotos.tsx`; `GET /api/margen-minimo`, `GET /api/catalogo/vehiculos`.
- Produces: `Formulario({ sku, productos, cerrar, alCambiar })`, where `sku` is a string to edit or `null` to create, and `alCambiar` reloads the list.

- [ ] **Step 1: Build the list** (design 4.1): states, search by SKU, name or brand, «Sin fotos» badge, «Nuevo producto», «Editar» per row, and «sin permiso» for asesor.
- [ ] **Step 2: Build the form** (design 4.2 and 4.3). Decisions:
  - Six groups in the design's order, as `<fieldset>` with `<legend>`. One column on phones.
  - The SKU suggestion changes with the category only while the person has not typed a SKU.
  - Brand and line suggestions use `<datalist>`.
  - Supplier: `NativeSelect` plus «Otro proveedor…», which shows the text field with «Use el nombre comercial».
  - «Sirve para varios modelos: lo confirma un asesor» adds one vehicle without brand, and its note field stays available.
  - Each row shows «Precio automático» or «Lo confirma un asesor» from `precioAutomatico`.
  - Margin preview: the same formulas and wording as `precios/page.tsx`. Move `sobreCosto`, `delPrecio` and `numero` to `lib/producto.mjs` and import them in both pages, instead of copying them.
  - Editing: SKU and price are read-only; the price links to `/gerencia/precios/`.
- [ ] **Step 3: Build saving and photos** (design 4.4 and 4.5). Decisions:
  - While creating, chosen files live in state with a `data:` preview from `FileReader`, at most `MAX_FOTOS`, removable. The first one is labelled «Portada».
  - After `POST` succeeds, upload with `await subirFoto("productos", sku, archivo)` one by one, in order, and announce «Subiendo foto 1 de 3…» in an `aria-live="polite"` element. A failed photo does not stop the rest.
  - If any fails, switch the same dialog to edit mode for that SKU, with a `role="alert"` that says the product exists and how many photos are missing. Never call `POST` again.
  - In edit mode, `Fotos` is rendered outside the `<form>`, with its own `useRecurso`. Its error never blocks the form.
  - The dialog does not close while saving or uploading. Closing with unsaved changes or unsent photos asks for confirmation; also use `useAvisoSinGuardar`.
  - Success: «FR-103 creado. Registre las unidades en Existencias para que salga disponible», with a link to `/existencias/`. `useAvisos` takes only text and disappears after 3 seconds, so show this message on the page, above the list, with `role="status"`, until the next action.
- [ ] **Step 4: Add the labels and routes.** Audit: actions «Creó un producto» and «Cambió un producto»; objects «Proveedor n.º» and «Vehículos de»; field `proveedor` «Proveedor». Add `/gerencia/productos` to `PAGINAS` and `/gerencia/productos/` to the CI list.
- [ ] **Step 5: Run `Full checks`** → PASS.
- [ ] **Step 6: Check in a browser** against a local test database, never production, and record the result of each:
  1. Create a product with no photos: it appears in the list, the catalog and *Existencias*.
  2. Select three photos: thumbnails are visible and the console shows no CSP error.
  3. With `IMAGENES_BUCKET` empty: creating with one photo keeps the product, shows the API message and moves to edit mode. Editing still saves.
  4. Second of three photos fails: intercept `/api/imagenes/subida` and the S3 `PUT` in the browser. Two photos succeed, the third can be retried, and there is one `POST /api/productos`.
  5. «Agregar foto» while editing does not submit the form.
  6. A 409 for margin or a repeated SKU keeps everything typed and every chosen photo.
  7. Whole flow with the keyboard only; focus is always visible.
  8. 375 px wide: one column, no horizontal scroll.
  9. Asesor opens `/gerencia/productos/`: «sin permiso», and no menu entry.
- [ ] **Step 7: Commit** `feat: Productos page`, including `frontend/out/`.

A real upload to S3 is not covered by these checks. The owner does it after publishing; say so in the report.

---

### Task 6: Documentation

**Files:** Modify `docs/design/{api-contract,data-model,domain-model,interface-spec}.md`, `docs/security/threat-model.md`, `docs/despliegue.md`, `README.md`, `docs/architecture/decisions/ADR-011-alta-de-productos.md`

- [ ] **Step 1: Update the owner documents.** Contract: the four new routes and the three new fields. Data model: v9, the access rules of `proveedores` and `compatibilidades`, and the load counts as minimums. Domain: «Producto» is no longer «una de las 12 referencias». Interface: the new screen. Threat model: SR-22, from design section 7.
- [ ] **Step 2: Write the publishing section** in `docs/despliegue.md`, modelled on the v8 one: backup → v9 → Terraform → Desplegar, what is normal, when to stop, how to check (`version_esquema` = 9; `has_table_privilege`), a real photo upload, and the SQL to revert the two grants and two triggers. Correct the passages that call `ERR clientes` normal: from v9 it no longer appears.
- [ ] **Step 3: Record deviations** from the design in a new section 14 of DESIGN-PROD-01, if any. Set ADR-011 to approved only if APR-PROD-01 is filled in, citing it.
- [ ] **Step 4: Run `Full checks`** → PASS. Commit `docs: product management`.

## Known risk

`docs/design/pedido-web.md` and its plan describe another migration called v8, which is not in `main`. If that work is merged, whichever branch lands second must take the next free number.

## After the tasks

A whole-branch review by a session that wrote none of it, an implementation report (K099 T3), and a pull request only if the owner asks. Merging and publishing stay with the owner.
