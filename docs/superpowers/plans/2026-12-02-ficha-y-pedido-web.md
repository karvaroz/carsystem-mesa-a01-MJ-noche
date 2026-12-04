# Product Page and Web Ordering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Customers can open a full page for each product and turn a priced quote into an order on the website, with the units held until staff confirm or close it.

**Architecture:** The product page is a static Next.js page that reads `GET /api/catalogo/{sku}`. An order is a 1-to-1 row (`pedidos`) on top of an existing priced `solicitud`; items and prices stay in `solicitud_items`. Held units are computed by the view `disponible_actual`, and customers reach their quote through an HMAC-signed link, without an account.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3, PostgreSQL 17, pytest; Next.js 16.4.6 static export, React 19; Node 24 (`node --test`); CloudFront Function. No new dependencies.

**Spec:** [docs/design/pedido-web.md](../../design/pedido-web.md) and [ADR-009](../../architecture/decisions/ADR-009-pedido-web.md)

## Gates (harness, must hold before any task starts)

- A signed approval record (K088) that names the tasks below. Agents never write or sign it. The request is at the end of this file.
- Every task is reviewed by someone who did not write it (GOV-AUTH-011). Tasks 2–6 also get a separate security-focused review (CQ-REVIEW-004): public input, signed links and personal data.
- 2026-12-02: the owner approved in the conversation that the orders migration is v9 instead of v8, because marketing (feat/marketing-precios) merges first with its own v8; and that WhatsApp refuses purchases without enough units (BR-18).
- Two pull requests. **PR A:** Task 1. **PR B:** Tasks 2–8. PR A can ship alone.
- No agent merges, deploys, runs `terraform plan/apply`, edits Make, or touches Supabase, RDS or AWS. Task 9 belongs to the owner.

## Global Constraints

- The migration only adds, is idempotent, and is run by the table owner, never by the API. `pedidos` has RLS with the policy `api`; `carsystem_api` gets `SELECT, INSERT, UPDATE` and no `DELETE`.
- `pedidos` **never** gets the `fn_auditar` trigger. Audit events carry no phone, address or notes.
- Phone, address and notes never go to Make, Gemini, KPI endpoints, the customer link or logs.
- The client never sends products, quantities or prices to `/api/pedido`.
- Quantities 1–50 per product, 5 products per quote. `notas` ≤ 300, `direccion` ≤ 160.
- Delivery only in `Medellín`, `Bello`, `Itagüí`, `Envigado`, `Sabaneta`.
- Unconfirmed holds last until closing time of the next business day. Personal data is deleted 30 days after the request is closed.
- Customer-facing text is in Spanish, formal «usted». The WhatsApp agent's messages use «tú», as today.
- `frontend/out/` is committed and must match the source (`npm run verificar-out`).
- Next.js 16.4.6 differs from older versions: read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing a page (`frontend/AGENTS.md`).
- Money is integer pesos; times are UTC `YYYY-MM-DDTHH:MM:SSZ`.

## Review Focus

1. **Damaged link.** A token with non-ASCII characters, or cut by an email client, must give 404, not 500. `hmac.compare_digest` raises `TypeError` on non-ASCII text. Test in Task 4.
2. **Phone typed the way people type it.** `+57 300 111 2233` and `300-111-2233` must be accepted and stored as `3001112233`. Test in Task 4.
3. **Second quote opened in the same tab.** Only the part after `#` changes, so the browser does not reload. The page must show the new quote. Check in Task 7.
4. **Switching from delivery to pickup.** An address typed earlier must not be stored. Test in Task 4.
5. **Make not configured.** Personal data must still be deleted on time, and a failed deletion must not stop reminders. Test in Task 6.

## Running checks

Local tooling, from the repository root of the worktree:

```bash
docker compose --profile pruebas up -d postgres-pruebas
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix frontend ci
```

`Full checks` in the tasks below means all of these pass:

```bash
.venv/bin/python -m pytest -q
(cd frontend && npx eslint . && npx tsc --noEmit && npm run build && npm run verificar-out && node --test tests/*.test.mjs)
node --test infra/modules/frontend/rutas.test.mjs
```

## File map

| File | Responsibility | Task |
|---|---|---|
| `app/api/catalogo.py` | Two more fields in the product detail; availability | 1, 3 |
| `frontend/app/repuesto/page.tsx` (new) | Product page | 1 |
| `frontend/lib/cotizacion.ts` | Add a chosen quantity to the basket | 1 |
| `frontend/tests/cotizacion.test.mjs` (new) | Basket limits | 1 |
| `db/migraciones/v8.sql` (new) | `pedidos`, `disponible_actual`, grants | 2 |
| `app/reglas/pedidos.py` (new) | Order rules: availability, can-order, create, confirm, delete data | 3–6 |
| `app/api/pedidos.py` (new) | Customer and staff order endpoints | 4, 5 |
| `frontend/app/pedido/page.tsx` (new) | Customer order page | 7 |
| `frontend/app/bandeja/page.tsx`, `frontend/app/existencias/page.tsx` | Staff view of orders and holds | 8 |

---

### Task 1: Product page (TASK-FICHA-01)

**Files:**
- Modify: `app/api/catalogo.py` (`ficha`), `frontend/lib/cotizacion.ts`, `frontend/lib/api.ts`, `frontend/app/page.tsx`, `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml`, `docs/design/api-contract.md`, `docs/design/interface-spec.md`
- Create: `frontend/app/repuesto/page.tsx`, `frontend/tests/cotizacion.test.mjs`
- Test: `tests/test_flujo.py`
- Regenerate: `frontend/out/`

**Interfaces:**
- Produces: `agregar(item: Omit<ItemCesta, "cantidad">, cantidad = 1): "agregado" | "sumado" | "lleno"` and `MAX_UNIDADES = 50` in `cotizacion.ts`; type `Ficha = Omit<Producto, "requiere_asesor" | "notas"> & { especificacion: string | null; referencia_fabricante: string; garantia_meses: number; compatibilidades: { marca: string; linea: string; anio_desde: number | null; anio_hasta: number | null; motor: string | null; nota: string | null; requiere_asesor: number }[] }` in `api.ts`.

- [ ] **Step 1: Write the failing API test**

```python
def test_ficha_completa_sin_datos_internos(cliente):
    f = cliente.get("/api/catalogo/FR-101").json()
    assert f["referencia_fabricante"] == "FT-D1729" and f["especificacion"] and f["garantia_meses"] >= 0
    assert {"marca": "Mazda", "linea": "3"}.items() <= f["compatibilidades"][0].items()
    assert not {"proveedor_id", "costo_promedio_cop", "existencias", "saldo"} & set(f)
    assert cliente.get("/api/catalogo/ZZ-999").status_code == 404
```

- [ ] **Step 2: Run it.** `.venv/bin/python -m pytest tests/test_flujo.py::test_ficha_completa_sin_datos_internos -q` → FAIL with `KeyError: 'referencia_fabricante'`
- [ ] **Step 3: Add `especificacion` and `referencia_fabricante` to the response of `ficha` only.** The list endpoint keeps its current fields. Run the test again → PASS.
- [ ] **Step 4: Write the failing basket test** in `frontend/tests/cotizacion.test.mjs`. Node 24 imports the `.ts` file directly.

```js
import test from "node:test"
import assert from "node:assert/strict"

const datos = new Map()
Object.defineProperty(globalThis, "localStorage", { configurable: true,
  value: { getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => datos.set(k, v) } })
const { agregar, vaciar, MAX_ITEMS } = await import("../lib/cotizacion.ts")
const cesta = () => JSON.parse(datos.get("carsystem_cotizacion") ?? "[]")
const p = (sku) => ({ sku, producto: sku, precio_cop: 1000 })
test.beforeEach(() => vaciar())

test("agrega la cantidad elegida y la suma a la que había", () => {
  assert.equal(agregar(p("FR-101"), 2), "agregado")
  assert.equal(agregar(p("FR-101"), 4), "sumado")
  assert.equal(cesta()[0].cantidad, 6)
})
test("sin cantidad agrega una", () => { agregar(p("FR-101")); assert.equal(cesta()[0].cantidad, 1) })
test("nunca pasa de 50 ni baja de 1", () => {
  agregar(p("FR-101"), 49); agregar(p("FR-101"), 9)
  agregar(p("FR-102"), 0)
  assert.deepEqual(cesta().map((i) => i.cantidad), [50, 1])
})
test("una sexta referencia no entra", () => {
  for (let i = 0; i < MAX_ITEMS; i++) agregar(p(`FR-10${i}`), 1)
  assert.equal(agregar(p("MO-201"), 1), "lleno")
  assert.equal(cesta().length, 5)
})
```

- [ ] **Step 5: Run it.** `cd frontend && node --test tests/*.test.mjs` → FAIL on the chosen quantity.
- [ ] **Step 6: Add the `cantidad` parameter to `agregar`** with both limits, and use `MAX_UNIDADES` where `50` is written in that file. Run again → PASS. Add `- run: node --test tests/*.test.mjs` to the `frontend` CI job after «Tipos».
- [ ] **Step 7: Build `/repuesto/`** following spec §8 «Ficha», including every row of its state table.
  - Reads `sku`, `marca`, `linea`, `anio` and `c` from the query inside `Suspense`, as `app/solicitud/page.tsx` does, and calls `recordarCampana(c)`.
  - A 404 or a missing `sku` shows «Referencia no encontrada»; other errors show `EstadoError` with «Reintentar».
  - The quantity has `–` and `+` buttons of at least 44 px named «Quitar una unidad» and «Agregar una unidad», and a number input labelled «Cantidad».
  - A compatibility row with no `marca`, or with `requiere_asesor`, shows «Un asesor lo confirma».
  - After adding, show a link «Ver cotización» to `/solicitud/` that keeps `marca`, `linea`, `anio` and `c`.
- [ ] **Step 8: Link to it from the catalog.** The product name in `app/page.tsx` becomes a `Link` to `/repuesto/?sku=…` with the applied vehicle and the campaign. The existing `+` and «Solicitar precio» buttons do not change.
- [ ] **Step 9: Register the route.** Add `"/repuesto"` to `PAGINAS` in `rutas.js` and `/repuesto/` to the CI startup check.
- [ ] **Step 10: Update the docs.** Add the two fields to `api-contract.md` and the screen to `interface-spec.md`.
- [ ] **Step 11: Full checks, then look at it** at 375 px and 1280 px: a product with compatibilities, `EL-401`, an unknown SKU, and the page used with the keyboard only. There must be no horizontal scroll.
- [ ] **Step 12: Commit** — `Add product detail page with quantity selector`

---

### Task 2: Orders table and availability view (TASK-PEDIDO-01)

**Files:**
- Create: `db/migraciones/v8.sql`, `tests/test_pedidos.py`
- Modify: `app/db/conexion.py` (`MIGRACIONES`, `VERSION = 8`), `tests/test_postgres.py`, `tests/test_guardia_v3.py` (expected version `8`), `docs/design/data-model.md`

**Interfaces:**
- Produces: table `pedidos` with the columns of spec §5; view `disponible_actual(sku, saldo, reservado, disponible)`, all counts `integer`.

- [ ] **Step 1: Write the failing tests.** These helpers are reused by later tasks.

```python
def cotizar(cliente, cantidad=1, correo="taller@example.com", **cambios) -> dict:
    r = cliente.post("/api/solicitudes", json=solicitud(correo=correo, items=[{"sku": "FR-101", "cantidad": cantidad}], **cambios))
    assert r.json()["estado"] == "precio_enviado", r.text
    return r.json()

def insertar_pedido(conn, sid, reservado="1 day", confirmado=False):
    conn.execute("INSERT INTO pedidos (solicitud_id, entrega, telefono, total_cop, autoriza_datos_en, reservado_hasta)"
                 " VALUES (?, 'recoger', '3001112233', 128000, now(), now() + ?::interval)", (sid, reservado))
    if confirmado:
        conn.execute("UPDATE pedidos SET confirmado_en = now(), confirmado_por = (SELECT MIN(usuario_id) FROM usuarios)"
                     " WHERE solicitud_id = ?", (sid,))

def disponible(conn, sku="FR-101") -> tuple:
    return tuple(conn.execute("SELECT saldo, reservado, disponible FROM disponible_actual WHERE sku = ?", (sku,)).fetchone().values())

@pytest.mark.parametrize("reservado, confirmado, esperado", [
    ("1 day", False, (12, 5, 7)), ("-1 minute", False, (12, 0, 12)), ("-1 minute", True, (12, 5, 7))])
def test_unidades_apartadas(cliente, cfg, reservado, confirmado, esperado):
    conn = conectar(cfg)
    insertar_pedido(conn, cotizar(cliente, 5)["id"], reservado, confirmado)
    assert disponible(conn) == esperado

def test_cerrar_la_solicitud_libera_la_reserva(cliente, cfg): ...   # after a 'perdida' closing → (12, 0, 12)
def test_domicilio_exige_municipio_y_direccion(cliente, cfg): ...   # psycopg.errors.CheckViolation
def test_confirmado_en_y_por_van_juntos(cliente, cfg): ...          # CheckViolation with only confirmado_en
def test_la_api_no_puede_borrar_pedidos(cliente, cfg): ...          # psycopg.errors.InsufficientPrivilege on DELETE
def test_pedidos_no_tiene_trigger_de_auditoria(cfg): ...            # no row in pg_trigger for pedidos with NOT tgisinternal
def test_v8_se_puede_aplicar_dos_veces(cfg): ...                    # run v8.sql again with cfg.database_url_admin; no error
```

Write the six one-line tests in full; the comment is the assertion. If the row type has no `.values()`, read the three columns by name.

- [ ] **Step 2: Run them.** `.venv/bin/python -m pytest tests/test_pedidos.py -q` → FAIL with `relation "pedidos" does not exist`
- [ ] **Step 3: Write `v8.sql`** with the header, RLS block, grants and `version_esquema` line in the style of `v6.sql`. Columns and CHECKs come from spec §5; `telefono` matches `^(3[0-9]{9}|60[0-9]{8})$`. `GRANT SELECT` on the view. The view:

```sql
CREATE OR REPLACE VIEW disponible_actual WITH (security_invoker = 'true') AS
SELECT s.sku, s.saldo, COALESCE(r.reservado, 0)::integer AS reservado,
       GREATEST(s.saldo - COALESCE(r.reservado, 0), 0)::integer AS disponible
FROM saldo_actual s
LEFT JOIN (SELECT i.sku, SUM(i.cantidad) AS reservado
           FROM pedidos p JOIN solicitudes q ON q.solicitud_id = p.solicitud_id
           JOIN solicitud_items i ON i.solicitud_id = p.solicitud_id
           WHERE q.estado = 'precio_enviado' AND (p.confirmado_en IS NOT NULL OR p.reservado_hasta > now())
           GROUP BY i.sku) r ON r.sku = s.sku;
```

- [ ] **Step 4: Set `VERSION = 8`,** add 8 to `MIGRACIONES`, and update the two version tests.
- [ ] **Step 5: Run the whole backend suite** → PASS. This includes the backup and restore tests, which now cover `pedidos`.
- [ ] **Step 6: Document the table and the view** in `data-model.md`, with access and retention.
- [ ] **Step 7: Commit** — `Add orders table and available-stock view (v8)`

---

### Task 3: Held units count everywhere (TASK-PEDIDO-02)

**Files:**
- Create: `app/reglas/pedidos.py`
- Modify: `app/api/catalogo.py` (`_productos`), `app/api/solicitudes.py` (`_motivo_bandeja`, `cerrar`), `app/agente/servicio.py` (`ver_cotizacion`, `alternativas`, `modificar_carrito`), `app/api/inventario.py` (`existencias`)
- Test: `tests/test_pedidos.py`, `tests/test_agente_api.py`

**Interfaces:**
- Consumes: `disponible_actual`, test helpers `cotizar`, `insertar_pedido`.
- Produces: `disponible_para(conn, sku: str, solicitud_id: int) -> int`, which is the balance minus units held by **other** orders, never below 0. `GET /api/existencias` rows gain `reservado: int`.

- [ ] **Step 1: Write the failing tests**

| Test | Setup | Assertion |
|---|---|---|
| `test_catalogo_no_ofrece_lo_apartado` | Order holding 12 of FR-101 | `disponible` is `False` in the list and in the detail |
| `test_precio_automatico_descuenta_lo_apartado` | Order holding 5 | A quote for 8 is `en_bandeja`; a quote for 7 is `precio_enviado` |
| `test_venta_de_mostrador_no_usa_lo_apartado` | Quote A for 8 without order; then an order on quote B holding 5 | Closing A as `ganada` → 409, and the message contains `reservadas` and `5` |
| `test_el_pedido_se_cierra_con_sus_propias_unidades` | Order holding 12 | Closing it → 201, balance 0 |
| `test_existencias_muestra_reservado` | Order holding 5 | `existencias == 12`, `reservado == 5`, and `reorden` is the same as before the order |
| `test_agente_no_ofrece_lo_apartado` in `test_agente_api.py` | All FI-601 units held by another order | Adding one through `/api/agente/carrito` is in `rechazos`; FI-601 is not in `alternativas` |

- [ ] **Step 2: Run them** → FAIL; the API still reads `saldo_actual`.
- [ ] **Step 3: Implement.** The catalog, `_motivo_bandeja`, `ver_cotizacion` and `alternativas` read `disponible` from `disponible_actual`. `modificar_carrito` and `cerrar` use `disponible_para`. The 409 in `cerrar` reads `No hay existencias suficientes de {sku} (quedan {saldo}, {n} reservadas para otros pedidos).` and omits the reserved part when `n` is 0. Reorder logic keeps using the balance.
- [ ] **Step 4: Run the whole backend suite** → PASS.
- [ ] **Step 5: Commit** — `Count held units in catalog, quotes, WhatsApp agent and closings`

---

### Task 4: Customer orders through a signed link (TASK-PEDIDO-03)

**Files:**
- Create: `app/api/pedidos.py`
- Modify: `app/reglas/pedidos.py`, `app/agente/horario.py`, `app/auth/seguridad.py` (`verificar_firma`), `app/integraciones/seguimiento.py`, `app/integraciones/make.py` (`TIPOS`), `app/api/solicitudes.py` (`_respuesta_publica`), `app/agente/servicio.py`, `app/main.py` (router)
- Modify docs: `docs/design/api-contract.md`, `docs/design/domain-model.md`, `docs/security/threat-model.md`, `docs/make-correos.md`, `docs/make-agente.md`
- Test: `tests/test_pedidos.py`, `tests/test_agente_puro.py`, `tests/test_agente_api.py`

**Interfaces:**
- Consumes: `disponible_para`.
- Produces:
  - `horario.cierre_siguiente_dia(momento: datetime) -> datetime`
  - `seguimiento.enlace_pedido(cfg, solicitud_id: int) -> str` → `{app_url}/pedido/#{firmar(cfg, f"pedido:{id}")}`
  - `pedidos.vista(conn, solicitud_id: int) -> dict`, the body of `GET /api/pedido`
  - `pedidos.crear(conn, solicitud_id: int, datos: PedidoIn) -> bool`, `True` if it created the order and `False` if it already existed; raises `HTTPException` 409
  - `pedido.estado`: `"recibido" | "confirmado" | "entregado" | "cancelado"`
  - `motivo` when `puede_pedir` is false: `"ya_pedida" | "cerrada" | "sin_precio" | "whatsapp" | "vencida" | "sin_unidades"`, evaluated in that order

- [ ] **Step 1: Write the failing test for the hold's end** in `test_agente_puro.py`

```python
@pytest.mark.parametrize("pedido, hasta", [
    ("2026-12-02T10:00", "2026-12-03T18:00"),   # miércoles → jueves
    ("2026-12-04T17:00", "2026-12-05T13:00"),   # viernes → sábado
    ("2026-12-05T12:00", "2026-12-07T18:00"),   # sábado → lunes
    ("2026-12-06T09:00", "2026-12-07T18:00")])  # domingo → lunes
def test_cierre_siguiente_dia(pedido, hasta):
    bogota = lambda t: datetime.fromisoformat(t).replace(tzinfo=horario.BOGOTA)
    assert horario.cierre_siguiente_dia(bogota(pedido)) == bogota(hasta)
```

- [ ] **Step 2: Implement `cierre_siguiente_dia`** from `HORARIO`. Run → PASS.
- [ ] **Step 3: Write the failing order tests.** `enlace(r)` returns `{"X-Cotizacion-Token": r["pedido_url"].split("#")[1]}`. The base body is:

```python
def cuerpo(total=128000, **cambios) -> dict:
    return {"entrega": "domicilio", "telefono": "3001112233", "municipio": "Medellín", "direccion": "Calle 10 # 20-30",
            "notas": "Portería", "total_esperado": total, "acepta_datos": True, **cambios}
```

| Test | Assertion |
|---|---|
| `test_pedido_desde_la_cotizacion` | 201; `pedido.estado == "recibido"`; `puede_pedir` false with `ya_pedida`; `plazo` present; a second POST with another address → 200 and the stored address does not change |
| `test_avisos_del_pedido` | Make gets exactly one `pedido` and one `aviso_asesor` with `motivo == "Pedido web por confirmar"`, also after the repeated POST |
| `test_enlace_invalido` | `""`, `"x"`, a changed signature, `"pedido:1.ñ"` (sent as latin-1 bytes), a truncated token, and an unsubscribe token → 404 on `GET` and `POST`; no header → 404 |
| `test_token_de_pedido_no_da_de_baja` | `POST /api/seguimiento/baja` with the order token → 400 |
| `test_total_distinto` | `total_esperado=1` → 409 and no row in `pedidos` |
| `test_cotizacion_vencida` | `vigencia_hasta` in the past → 409, `motivo == "vencida"` |
| `test_sin_precio_no_se_pide` | A request in `en_bandeja`, token built with `firmar` → 409, `sin_precio` |
| `test_dos_pedidos_por_las_ultimas_unidades` | Two quotes for 12; `pedidos.crear` from two threads, each with its own connection → exactly one succeeds and one raises 409 naming `FR-101` |
| `test_telefono_como_lo_escribe_la_gente` | `+57 300 111 2233`, `300-111-2233` and `6041234567` → 201, stored as 10 digits; `123`, `5001112233` → 422 on field `telefono` |
| `test_recoger_no_guarda_direccion` | `entrega="recoger"` with an address → 201, `municipio` and `direccion` are `NULL` |
| `test_validaciones` | Delivery without `municipio` or `direccion`, `municipio="Rionegro"`, `acepta_datos=False`, extra field `precio` → 422 |
| `test_limite_por_ip` | With `limite_solicitudes_10min=2`, the third POST → 429 |
| `test_pedido_cancela_recordatorios` | No unsent reminder stays with `cancelado = false` |
| `test_datos_personales_no_salen` | `3001112233`, `Calle 10` and `Portería` appear in none of: `GET /api/pedido`, everything sent to Make, every row of `auditoria`, `/api/kpi/publico` |
| `test_correo_del_asesor_trae_el_enlace` | A request priced by staff sends `respuesta` with a `pedido_url` that opens the quote |
| `test_pedido_web_y_whatsapp_se_excluyen` in `test_agente_api.py` | With a web order, `carrito`, `preparar` and `confirmar` → 409; with a purchase confirmed on WhatsApp, `POST /api/pedido` → 409, `whatsapp` |

- [ ] **Step 4: Run them** → FAIL with `KeyError: 'pedido_url'`.
- [ ] **Step 5: Implement.**
  - `verificar_firma` returns `None` for any non-ASCII token.
  - The dependency `solicitud_del_enlace(x_cotizacion_token: str | None = Header(None), cfg=…) -> int` raises 404 «Este enlace no es válido.» for any token problem.
  - `PedidoIn` forbids extra fields, normalizes the phone before validating it, and clears `municipio` and `direccion` for `recoger`.
  - `crear` runs in `transaccion(conn, inmediata=True)`, then `SELECT … FOR UPDATE` on the request, then checks the conditions, the total and the units of every item, inserts, cancels reminders and records `pedido_web` with only `{"entrega": …}`.
  - Make is called after the transaction, only when `crear` returned `True`, and `pedido` only if the customer has an email. A failed send does not change the response.
  - `_respuesta_publica` (with price) and `datos_respuesta` add `pedido_url`.
  - Customer messages: «Su cotización venció. Pida el precio de nuevo.» · «Ya confirmó esta compra por WhatsApp.» · «El total cambió. Revíselo antes de confirmar.» · «Ya no hay unidades suficientes de {sku}.» · «Escriba un teléfono de 10 dígitos.» · «Elija el municipio.» · «Escriba la dirección de entrega.» · «Necesitamos su autorización para entregar el pedido.»
  - WhatsApp agent message: «Ya recibimos tu pedido por la web; un asesor te contacta para confirmarlo.»
- [ ] **Step 6: Run the whole backend suite** → PASS.
- [ ] **Step 7: Update the docs listed above:** endpoints, BR-11 to BR-17, TH-15 to TH-19, SR-21 to SR-24 with their tests, the new `pedido` type, and the 409 for the agent.
- [ ] **Step 8: Commit** — `Let customers confirm a quote as an order through a signed link`

---

### Task 5: Staff confirm and see orders (TASK-PEDIDO-04)

**Files:**
- Modify: `app/api/pedidos.py`, `app/reglas/pedidos.py`, `app/api/solicitudes.py` (`bandeja`), `docs/design/api-contract.md`
- Test: `tests/test_pedidos.py`

**Interfaces:**
- Consumes: `disponible_para`, `cuerpo`, `enlace`.
- Produces: `POST /api/solicitudes/{sid}/pedido/confirmar` → `{"confirmado_en": str}`. Each open row of `GET /api/bandeja` gains `pedido: {entrega, telefono, municipio, direccion, notas, creado_en, reservado_hasta, reserva_vencida: bool, confirmado_en} | null`, and each item gains `reservado_otros: int`.

- [ ] **Step 1: Write the failing tests**

| Test | Assertion |
|---|---|
| `test_pedido_sale_primero_en_la_bandeja` | With an older urgent request waiting, the order is row 0 of `pendientes`, with phone and address |
| `test_confirmar_pedido` | 200; the order leaves `pendientes` and stays in `abiertas`; the link shows `confirmado`; repeating it returns the same `confirmado_en`; `auditoria` has one `confirmar_pedido` with the user |
| `test_confirmar_exige_sesion_y_csrf` | Without session 401; without CSRF 403 |
| `test_confirmar_con_reserva_vencida` | Expired hold and free units → 200; expired hold and units held by another order → 409 |
| `test_confirmar_sin_pedido_o_cerrada` | No order → 404; closed request → 409 |
| `test_estado_entregado_y_cancelado` | Closing as `ganada` shows `entregado` and lowers the balance once; closing as `perdida` shows `cancelado` and frees the units |
| `test_cerradas_sin_datos_de_entrega` | `estado=cerradas` → `pedido` is `null` |

- [ ] **Step 2: Run them** → FAIL with 404 and `KeyError: 'pedido'`.
- [ ] **Step 3: Implement.** Confirming uses the same locks as `crear`. `pendientes` also includes priced requests with an unconfirmed order and sorts those first, then keeps the current order.
- [ ] **Step 4: Run the whole backend suite** → PASS.
- [ ] **Step 5: Document** the endpoint and the new inbox fields, then **commit** — `Show web orders in the inbox and let staff confirm them`

---

### Task 6: Delete delivery data on time (TASK-PEDIDO-05)

**Files:**
- Modify: `app/reglas/pedidos.py`, `app/integraciones/seguimiento.py` (`ciclo`)
- Test: `tests/test_pedidos.py`

**Interfaces:**
- Produces: `DIAS_CONSERVACION = 30`; `borrar_datos_vencidos(conn) -> int`. The dictionary that `ciclo` returns does not change.

- [ ] **Step 1: Write the failing tests.** Age a closing with `UPDATE cierres SET creado_en = now() - interval '31 days'`.

| Test | Assertion |
|---|---|
| `test_borra_a_los_30_dias_del_cierre` | 31 days: phone, municipality, address and notes are `NULL`, `datos_borrados_en` is set, and total and dates remain; a second run returns 0 |
| `test_no_borra_antes_ni_si_sigue_abierta` | 29 days, and an old order never closed → nothing changes |
| `test_borra_aunque_make_no_este_configurado` | `ciclo` with `make_webhook_url=""` deletes |
| `test_un_fallo_al_borrar_no_detiene_los_recordatorios` | With `borrar_datos_vencidos` raising, an overdue reminder is still sent |

- [ ] **Step 2: Run them** → FAIL with `AttributeError: borrar_datos_vencidos`.
- [ ] **Step 3: Implement** as one `UPDATE … RETURNING solicitud_id`, with one `borrar_datos_pedido` event per order and no user. `ciclo` calls it before the early return, on its own connection, and logs a failure without raising.
- [ ] **Step 4: Run the whole backend suite** → PASS. **Commit** — `Delete order contact data 30 days after closing`

---

### Task 7: Customer order page (TASK-PEDIDO-06)

**Files:**
- Create: `frontend/app/pedido/page.tsx`
- Modify: `frontend/app/solicitud/page.tsx`, `frontend/lib/api.ts`, `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml`, `docs/design/interface-spec.md`
- Regenerate: `frontend/out/`

**Interfaces:**
- Consumes: `GET` and `POST /api/pedido` from Task 4; `pedido_url` in the quote response.
- Produces: type `VistaPedido` in `api.ts`, matching `pedidos.vista`.

- [ ] **Step 1: Build `/pedido/`** following spec §8 «Pedido», including every row of its state table and the messages of Task 4.
  - Reads the token from `window.location.hash` and loads again on `hashchange`, clearing the form.
  - Sends it only in `X-Cotizacion-Token`. The token is not written to `localStorage`.
  - 404 shows «Este enlace no es válido»; a network error shows «Reintentar».
  - On 409 it reloads the quote and keeps what the customer typed.
  - The button reads «Confirmar pedido por {total}» and sends the displayed total as `total_esperado`.
  - With `domicilio`, it says «El costo del domicilio se lo informa el asesor al llamar.»
  - Errors are tied with `aria-describedby`, and focus moves to the first field with an error.
- [ ] **Step 2: Add «Confirmar pedido» to the ready-quote screen** in `app/solicitud/page.tsx`, as the first step of «¿Qué sigue?». It links to `"/pedido/" + new URL(pedido_url).hash`. WhatsApp and email stay as alternatives.
- [ ] **Step 3: Register the route** in `rutas.js` and in the CI startup check, and add the screen to `interface-spec.md`.
- [ ] **Step 4: Full checks, then walk through it** against a local API with the test database, at 375 px and 1280 px:
  - quote → order by delivery → reload shows «Recibido»;
  - pickup;
  - an invalid link and an expired quote;
  - a second quote opened in the same tab by changing only the part after `#`;
  - the whole form with the keyboard only.
- [ ] **Step 5: Commit** — `Add customer order page`

---

### Task 8: Orders in the staff screens, and release check (TASK-PEDIDO-07)

**Files:**
- Modify: `frontend/app/bandeja/page.tsx`, `frontend/app/existencias/page.tsx`, `frontend/lib/api.ts`, `docs/design/interface-spec.md`, `docs/despliegue.md`, `docs/design/pedido-web.md` (status), `docs/design/README.md`, `README.md`
- Regenerate: `frontend/out/`

**Interfaces:**
- Consumes: `pedido` and `reservado_otros` from Task 5; `reservado` from Task 3.

- [ ] **Step 1: Show the order in the inbox** following spec §8 «Bandeja»: badge «Pedido web», delivery, phone as a `tel:` link, address, notes and hold time. «Confirmar pedido» is the main button while unconfirmed; «Cerrar solicitud» stays. An expired hold shows «Reserva vencida: revise existencias». Customer text is rendered as text, never as HTML.
- [ ] **Step 2: Show held units.** Inbox items read «hay 12 (5 reservadas para otros)» when `reservado_otros > 0`. Existencias shows «5 reservadas» under the balance and adds a «Reservado» column to the CSV.
- [ ] **Step 3: Write the release steps** in `despliegue.md`, in the order of spec §5 «Despliegue y regreso», including what to do with open orders before going back a version. Mark the design as implemented, not as deployed.
- [ ] **Step 4: Full checks, then walk through it** as `asesor`: receive an order, confirm it, close it as a sale, and check that the balance drops once and the customer link shows «Entregado».
- [ ] **Step 5: Commit** — `Show web orders and held units to staff`
- [ ] **Step 6: Independent review of the whole branch** against the spec by a session that wrote none of it (AI-VERIFY-001), then the T3 implementation report.

---

### Task 9: Release (owner only)

- [ ] Sign the approval record below before Task 1 starts.
- [ ] **PR A:** apply Terraform (route `/repuesto`) before publishing the frontend.
- [ ] **PR B:** follow the release steps in `docs/despliegue.md`: backup, migration v8, Make (`respuesta` button and the new `pedido` route), API, Terraform (route `/pedido`), frontend.
- [ ] Have the data-permission text reviewed (PD-08), and decide the delivery cost (PD-02).

## Requirement coverage

| Requirement | Task | Requirement | Task |
|---|---|---|---|
| RF-01, RF-02 | 1 | RP-05 | 4, 5, 7 |
| RP-01 | 4, 5, 7 | RP-06 | 3, 5, 8 |
| RP-02 | 4 (API), 9 (Make) | RP-07 | 4 |
| RP-03 | 2, 3, 4 | RP-08 | 2, 4, 6 |
| RP-04 | 4, 7 | SR-21 … SR-24 | 4, 5, 6 |

**Order:** Task 1 is independent. Tasks 2 → 3 → 4 → 5 → 6 → 7 → 8 run one after another, because they share `app/reglas/pedidos.py`, `app/api/solicitudes.py` and `frontend/out/` (AI-ORCH-002). Task 1 and Task 7 both regenerate `frontend/out/`, so PR A is merged before Task 7 starts.

## Risks

| Risk | Response |
|---|---|
| Held units make the catalog show «Bajo pedido» because of fake orders | Holds expire; staff can cancel; per-IP limit |
| The Make route for `pedido` is missing at release: Make answers 200 and no email is sent | The release steps put Make before the API; the page does not promise an email |
| A large generated diff in `frontend/out/` hides a change in review | Reviewers read the source; `verificar-out` proves the output matches it |

## Approval request (GOV-AUTH-004, GOV-AUTH-008)

Execution method chosen by the owner on 2026-12-02: **subagent-driven** (a fresh implementer and a separate reviewer per task).

**What it authorizes.** Agents may:
- change the files listed in each task, and no others;
- install the locked dependencies (`pip install -r requirements.txt`, `npm ci`), which uses the network;
- start the local test database and a local API with synthetic data, and run the checks above;
- commit on feature branches, push them and open pull requests.

**What it does not authorize.** Merging, deploying, `terraform plan/apply`, editing Make, or any access to Supabase, RDS or AWS.

```yaml
id: APR-PEDIDO-WEB-01
approver: "Karina Vargas Rios"
granted_at: "2026-12-02T19:29:55-05:00"
expires_at: "2026-12-12T23:59:59-05:00"
scope:
  - DESIGN-FICHA-01
  - DESIGN-PEDIDO-WEB-01
  - TASK-FICHA-01     # product page; 2 new fields in GET /api/catalogo/{sku}
  - TASK-PEDIDO-01    # migration v8: table pedidos, view disponible_actual, grants
  - TASK-PEDIDO-02    # held units in catalog, quotes, agent, closings and stock (BR-12, BR-15)
  - TASK-PEDIDO-03    # GET/POST /api/pedido, signed link, Make type "pedido", agent exclusion (BR-11, BR-13, BR-16, BR-17)
  - TASK-PEDIDO-04    # POST /api/solicitudes/{id}/pedido/confirmar for asesor and gerencia; inbox fields (BR-14)
  - TASK-PEDIDO-05    # automatic deletion of phone, municipality, address and notes after 30 days
  - TASK-PEDIDO-06    # customer order page
  - TASK-PEDIDO-07    # staff screens, release steps, branch review
conditions: "PD-01 to PD-08 accepted as proposed."
```
