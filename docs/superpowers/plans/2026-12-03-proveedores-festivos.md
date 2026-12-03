# Suppliers and Holidays Implementation Plan (TASK-TAB-03, first half)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Management maintains suppliers and holidays from the app, and every promise of «call you in…» respects the holidays.

**Architecture:** A new router `app/api/listas.py` writes `festivos` and renames or adds `proveedores`. `app/agente/horario.py` becomes the only owner of the opening hours and receives the holidays as a parameter; the KPI reuses it instead of its own copy. One new page with two tabs.

**Tech Stack:** FastAPI, psycopg 3, PostgreSQL 17, Next.js static export, TypeScript, pytest, `node --test`.

**Spec:** [DESIGN-TABLAS-01](../../design/DESIGN-TABLAS-01.md), sections 4, 5.3 (Proveedores and Festivos), 6.3, 6.5, 7, 8 and 9 (CA-10, CA-11, CA-14). Decisions D5 and D6. Equipo and Proceso are the second half and get their own plan (spec, section 10, allows the split).

**Why this half first:** 2026-12-08 is a holiday. Without this, the agent promises a call within 15 minutes that day.

## Differences from the approved design

The owner accepted them in the conversation on 2026-12-03 («Yes, build it»).

| Design | This plan | Why |
|---|---|---|
| `GET /api/proveedores` returns suppliers with their SKUs (7) | That route stays as it is, a list of names. The new one is `GET /api/proveedores/referencias` | The product form (PR 41, merged after the design) already uses it |
| One migration for all of part 3 (6.3) | Two: this half and the second half | They merge separately |
| Migration number | `v11` in this branch, the next free one in `main`. `feat/pedido-web` also plans v11: the one that merges second renumbers, as `docs/despliegue.md` explains | `test_no_falta_ninguna_migracion` does not allow a gap |

## Global Constraints

- Approval APR-TABLAS-01 (expires 2026-12-12T23:59-05:00) covers writing and testing the code, not merging, migrating production, Terraform or deploying.
- The migration only adds permissions and a trigger: `UPDATE (nombre)` on `proveedores`, `INSERT, UPDATE, DELETE` on `festivos`, trigger `auditar` on `festivos`. No rows change. It is idempotent.
- Everything new is for `gerencia` only: 401 without a session, 403 for `asesor`.
- A holiday is closed all day, like a Sunday. «Today» is the calendar day in `America/Bogota`.
- A holiday of today or the past is never created, edited or deleted. The API checks it.
- A supplier is never deleted. Its name is unique without distinguishing case.
- The schedule functions stay pure. `festivos` is a **required** parameter, with no default: a caller that forgets it fails in the tests instead of ignoring the holidays.
- UI copy is Spanish, with «usted», exactly as written here.
- Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing frontend code. Rebuild `frontend/out` after every frontend change.

## Review Focus

1. A purchase confirmed on the eve of a holiday, after closing time: the promise skips the holiday and names the right day. Pinned in Task 2.
2. A holiday on a Monday after a Saturday afternoon: the promise is Tuesday, not Monday. Pinned in Task 2.
3. At 8 p. m. in Bogotá it is already tomorrow in UTC: today's holiday is still locked, and tomorrow's can still be edited. Pinned in Task 3.
4. Two people add the same supplier with different capitals at the same time: one is created and the other gets 409. Pinned in Task 3.
5. Renaming a supplier: the products that use it show the new name, and the product form still finds it. Pinned in Task 3.

## Files

| File | Change |
|---|---|
| `db/migraciones/v11.sql`, `app/db/conexion.py` | Migration; `VERSION = 11` |
| `app/agente/horario.py` | Holidays; `turno`; `festivos_de` |
| `app/agente/servicio.py`, `app/api/kpi.py` | Read the holidays and pass them |
| `app/api/listas.py`, `app/main.py` | New router |
| `tests/test_listas.py` | New |
| `tests/test_agente_puro.py`, `tests/test_agente_api.py`, `tests/test_kpi.py`, `tests/test_guardia_v3.py`, `tests/test_postgres.py` | New parameter, new cases, version number |
| `frontend/lib/festivos.ts`, `frontend/tests/festivos.test.mjs` | New helpers, with tests |
| `frontend/app/gerencia/listas/page.tsx` (and `festivos.tsx`, `proveedores.tsx` beside it) | New page |
| `frontend/components/encabezado.tsx`, `frontend/app/gerencia/auditoria/page.tsx` | Link; names of the events |
| `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml` | Route `/gerencia/listas` |
| `docs/` | Task 5 |

## Setup and assignments

As in the [PQR plan](2026-12-03-pqr.md): container `carsystem-listas-pruebas` on port 54374, a virtual environment built from `requirements.txt`, and three parallel agents with no git writes.

| Agent | Work | May change only |
|---|---|---|
| A, backend | Tasks 1, 2 and 3 | The `db/`, `app/` and `tests/` rows above |
| B, frontend | Task 4 | The `frontend/`, `rutas.js` and `ci.yml` rows above |
| C, documents | Task 5, Step 1 | The documents named there |
| Orchestrator | Commits, browser check, evidence | This plan, section 15 of the design |
| D, reviewer | Task 5, Step 4 | Nothing: read only |

---

### Task 1: Migration

- [ ] **Step 1: Write the failing tests** in `tests/test_listas.py`, as `carsystem_api`:
  - `test_permisos_de_listas`: `UPDATE proveedores SET nombre` works; `UPDATE proveedores SET proveedor_id` and `DELETE FROM proveedores` raise `InsufficientPrivilege`; insert, update and delete on `festivos` work.
  - `test_los_festivos_quedan_auditados`: each of those three changes leaves one `auditoria` row with `tabla = 'festivos'` and the date as `registro_id`.
- [ ] **Step 2: Run them.** Expected: both fail, the first with `InsufficientPrivilege`.
- [ ] **Step 3: Write `v11.sql`** following `v9.sql`. Set `VERSION = 11`, add 11 to `MIGRACIONES`, and update the current-version numbers in `test_guardia_v3.py` and `test_postgres.py`.
- [ ] **Step 4: Run** `tests/test_listas.py tests/test_guardia_v3.py tests/test_postgres.py tests/test_productos.py`. Expected: all pass.
- [ ] **Step 5: Commit** (orchestrator): `Let the API maintain holidays and rename suppliers`

---

### Task 2: One schedule that knows the holidays

**Interfaces**, in `app/agente/horario.py`:
- `Festivos = frozenset[date]`
- `festivos_de(conn) -> Festivos`: every date in `festivos`. The only function here that reads the database.
- `turno(dia: date, festivos: Festivos) -> tuple[float, float] | None`: opening and closing hours, or `None` if it is closed.
- `en_horario(momento, festivos)`, `siguiente_apertura(momento, festivos)`, `llamar_antes_de(momento, festivos)`, `texto_plazo(momento, festivos)`: same results as today when the set is empty. `siguiente_apertura` looks up to 30 days ahead.
- `texto_plazo` with an opening 7 or more days away adds the date, because the weekday alone would mean the nearest one: «el lunes 21 de diciembre desde las 7:30 a. m.»

`app/api/kpi.py`: `horas_habiles(inicio, fin, festivos)` uses `turno`, and the local copy of `HORARIO` disappears. `calcular` reads the holidays once. `servicio.py` reads them once per request, in the same connection.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_agente_puro.py
NADA = frozenset()
DIC_8 = frozenset({date(2026, 12, 8)})


def test_un_festivo_es_como_un_domingo():  # CA-10
    martes_festivo_10am = _utc(2026, 12, 8, 15, 0)
    assert not horario.en_horario(martes_festivo_10am, DIC_8) and horario.en_horario(martes_festivo_10am, NADA)
    assert horario.llamar_antes_de(martes_festivo_10am, DIC_8).isoformat() == "2026-12-09T07:30:00-05:00"
    assert horario.texto_plazo(martes_festivo_10am, DIC_8) == "mañana desde las 7:30 a. m."


def test_la_vispera_despues_de_cerrar_salta_el_festivo():
    lunes_7pm = _utc(2026, 12, 8, 0, 0)
    assert horario.texto_plazo(lunes_7pm, DIC_8) == "el miércoles desde las 7:30 a. m."


def test_sabado_tarde_con_lunes_festivo_pasa_al_martes():
    sabado_2pm = _utc(2026, 10, 10, 19, 0)
    assert horario.texto_plazo(sabado_2pm, frozenset({date(2026, 10, 12)})) == "el martes desde las 7:30 a. m."


def test_un_cierre_largo_dice_la_fecha():
    cerrado = frozenset(date(2026, 12, d) for d in range(14, 20))  # lunes 14 a sábado 19
    assert horario.texto_plazo(_utc(2026, 12, 14, 15, 0), cerrado) == "el lunes 21 de diciembre desde las 7:30 a. m."


# tests/test_kpi.py
def test_horas_habiles_descuenta_festivos():
    a = datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc)
    b = datetime(2026, 12, 7, 13, 0, tzinfo=timezone.utc)
    assert horas_habiles(a, b, frozenset({date(2026, 12, 5)})) == 0.5
    assert horas_habiles(a, b, frozenset()) == 6.0
```

  - In `tests/test_agente_api.py`, `test_en_festivo_no_promete_llamar_hoy`: add today (Bogotá) to `festivos` through the owner connection and confirm a purchase. The promised day is after today, `plazo` does not mention 15 minutes, `contexto["en_horario"]` is false, and the seller's email has the same promise.
  - In `tests/test_kpi.py`, `test_el_indicador_usa_los_festivos_de_la_base`: replace `horas_habiles` with one that records its arguments, and check that `GET /api/kpi` passes the dates of the table.
- [ ] **Step 2: Run them.** Expected: they fail because the functions take no `festivos`.
- [ ] **Step 3: Implement.** Add the argument `frozenset()` to the existing schedule tests, without changing what they expect.
- [ ] **Step 4: Run** `tests/test_agente_puro.py tests/test_agente_api.py tests/test_kpi.py`. Expected: all pass. `git grep -nE "HORARIO|horas_habiles|horario\." app` shows no second copy of the hours and no call without the holidays.
- [ ] **Step 5: Commit** (orchestrator): `Count holidays as closed days in promises and indicators`

---

### Task 3: API

**Interfaces**, all `gerencia`, in `app/api/listas.py`:

| Route | Body | Answer |
|---|---|---|
| `GET /api/festivos` | — | `{hoy, sin_cargar, festivos: [{fecha, nombre, editable}]}`, by date. `hoy` is today in Bogotá. `sin_cargar` is next year's number if it has no holiday, otherwise null |
| `POST /api/festivos` (201) | `{fecha, nombre}` | `{fecha}` |
| `PUT /api/festivos/{fecha}` | `{fecha, nombre}` | `{fecha}` |
| `DELETE /api/festivos/{fecha}` | — | 204 |
| `GET /api/proveedores/referencias` | — | `[{id, nombre, referencias: [sku]}]`, by name |
| `POST /api/proveedores` (201) | `{nombre}` | `{id, nombre}` |
| `PUT /api/proveedores/{id}` | `{nombre}` | `{id, nombre}` |

`GET /api/proveedores` does not change. Names: holiday 3 to 80 characters, supplier 2 to 80, with the control-character check of `productos.py`. A holiday's date goes up to 31 December of the year after next.

| Case | Code and message |
|---|---|
| New or changed date is today or past | 422 «Solo se registran festivos desde mañana.» |
| Date too far away | 422 «Revise el año de la fecha.» |
| The date already exists | 409 «Ya hay un festivo el {d} de {mes}: {nombre}.» |
| Editing or deleting one of today or the past | 409 «Este festivo ya pasó o es hoy: no se cambia, porque ya afectó plazos e indicadores.» |
| Unknown holiday, unknown supplier | 404 «Festivo no encontrado.», «Proveedor no encontrado.» |
| The supplier's name exists, without distinguishing case | 409 «Ya existe el proveedor {nombre guardado}.» Changing only the capitals of its own name is allowed |

- Writes use `transaccion(inmediata=True)`, like the product form, so the two ways of adding a supplier cannot duplicate one.
- One event per action: `crear_festivo`, `editar_festivo`, `eliminar_festivo`, `crear_proveedor`, `editar_proveedor`, with before and after. `registro_id` is the (new) date or the supplier's id, the same one the trigger writes, so the audit page shows one entry. With no changes, nothing is written.

- [ ] **Step 1: Write the failing tests** in `tests/test_listas.py`

| Test | What it asserts |
|---|---|
| `test_gerencia_mantiene_los_festivos` | Create 2027-01-01 (or a later year if that is past), rename it, move its date and delete it. The list reflects each step, and `sin_cargar` goes from the next year to null and back |
| `test_hoy_y_el_pasado_no_se_tocan` (CA-11) | `2026-07-20` and today (inserted by the owner): `editable` is 0, and `PUT` and `DELETE` answer 409 with the row unchanged. Creating today or a past date → 422. Moving a future one to the past → 422 |
| `test_el_dia_se_cuenta_en_bogota` | With the clock at 20:00 in Bogotá (already tomorrow in UTC), today's is locked and tomorrow's is editable. Replace the module's clock, as `_reloj` in `kpi.py` |
| `test_fecha_repetida` | 409 on create and on move, naming the existing holiday |
| `test_gerencia_agrega_y_renombra_proveedores` | The list shows each supplier with its SKUs. After renaming, `GET /api/productos/{sku}` and `GET /api/proveedores` show the new name, and editing that product does not create another supplier |
| `test_proveedor_repetido` | «motrix colombia» → 409 naming «Motrix Colombia». Changing only its own capitals → 200 |
| `test_dos_altas_del_mismo_proveedor_a_la_vez` | Two threads, «Nuevo S.A.» and «NUEVO S.A.»: `[201, 409]` and one row |
| `test_una_accion_un_evento` | Each action leaves one visible entry in `GET /api/auditoria`, with before and after. Saving without changes leaves none |
| `test_solo_gerencia_en_listas` | Each route: 401 without a session, 403 for `asesor`; a write without the CSRF token → 403 |

- [ ] **Step 2: Run them.** Expected: they fail because the routes do not exist.
- [ ] **Step 3: Implement the router** and register it.
- [ ] **Step 4: Run** `tests/test_listas.py tests/test_productos.py tests/test_gerencia.py`, then the full suite once. Expected: all pass.
- [ ] **Step 5: Commit** (orchestrator): `Add the suppliers and holidays API`

---

### Task 4: Page «Proveedores y festivos»

**Interfaces:** Consumes Task 3. Produces, in `frontend/lib/festivos.ts`: `diaLargo(fecha: string): string`, such as «martes 8 de diciembre de 2026», without moving the day by time zone; and `proximos(lista, hoy)` / `pasados(lista, hoy)`.

- [ ] **Step 1: Write the failing tests** in `frontend/tests/festivos.test.mjs`: `diaLargo("2026-12-08") === "martes 8 de diciembre de 2026"`, also with `TZ=UTC` and `TZ=America/Bogota`; today's counts as past in both lists; upcoming go from the nearest, past from the most recent.
- [ ] **Step 2: Run, implement and rerun.**
- [ ] **Step 3: Build `/gerencia/listas/`**, following `gerencia/conocimiento/page.tsx`
  - Title «Proveedores y festivos», breadcrumb «Gerencia › Proveedores y festivos», tabs «Festivos» (first) and «Proveedores». `#proveedores` in the address opens the second.
  - **Festivos:** text «En estos días el agente de WhatsApp no promete llamadas y el indicador de horas hábiles no los cuenta. El sábado y el domingo ya siguen el horario normal.» Button «Agregar festivo». Upcoming with «Editar» and «Eliminar»; past ones below, collapsed under «Festivos anteriores ({n})», without buttons.
  - If `sin_cargar`: a visible notice «Faltan los festivos de {año}. Sin ellos, el agente prometerá llamadas en esos días.»
  - «Eliminar» confirms: «El {día} volverá a ser un día de atención normal.»
  - **Proveedores:** name and the SKUs it supplies («Sin referencias» if none), with «Cambiar nombre». Button «Agregar proveedor». Text «Los proveedores no se borran: los productos los usan. Para cambiar el de un producto, edítelo en Productos.», with a link to `/gerencia/productos/`.
  - Success: «Festivo agregado.», «Festivo actualizado.», «Festivo eliminado.», «Proveedor agregado.», «Proveedor actualizado.» Errors stay in the form, and nothing typed is lost (`errorAlGuardar` for an expired session).
- [ ] **Step 4: Add the link** «Proveedores y festivos» in a new menu group «Empresa», between «Ventas» and «Sistema». Name the five events and the fields «Fecha» and «Nombre» in the audit page. Register the route in `rutas.js` and `ci.yml`.
- [ ] **Step 5: Verify.** Run in `frontend/`: `npx eslint . && npx tsc --noEmit && node --test tests/*.test.mjs && npm run build && npm run verificar-out && node --test ../infra/modules/frontend/rutas.test.mjs`. Expected: every command passes.
- [ ] **Step 6: Commit** (orchestrator): `Add the suppliers and holidays page`

---

### Task 5: Documents, checks and review

- [ ] **Step 1: Update the documents:** `api-contract.md`, `data-model.md`, `domain-model.md` (BR-09 now excludes holidays), `interface-spec.md`, `threat-model.md` (SR-22 says the database stops the API from changing suppliers: now it may change the name; new requirement SR-29, free in `main` and not among those `feat/pedido-web` reserved), `make-agente.md` (the promise respects the holidays), `despliegue.md` (this version publishes with whatever is waiting in `main`; the single path «Publicar la página PQR» and its version numbers must include it) and `README.md`.
- [ ] **Step 2: Check in the browser**, 1366 and 375 px, as `gerencia` and as `asesor`: add, edit and delete a holiday; a past one has no buttons; the notice for next year appears and disappears; add and rename a supplier and see it in *Productos*; a failed save keeps the text; the menu with its new group; no horizontal scroll or console errors.
- [ ] **Step 3: Run everything once more** and record the evidence here, including an upgrade from the release in production.
- [ ] **Step 4: Independent review (K024, K025)**, with a separate security pass. The reviewer also checks every caller of the schedule.
- [ ] **Step 5: Tell the web orders session** when this merges: `cierre_siguiente_dia` and `texto_plazo` in `feat/pedido-web` need the holidays. Its tests will fail until then, on purpose.

## Known limits

- Holidays are typed one by one. Nothing loads the official calendar.
- A holiday closes the whole day: there are no half days.
- Changing a supplier's name changes it for every product that uses it. The audit keeps the previous name.
- If someone has a product form open while another person renames its supplier, saving that form sends the old name and creates that supplier again. The reviewer reproduced it. The extra supplier cannot be deleted. The product form identifies suppliers by name.
- With no opening in the next 30 days, the agent cannot confirm a purchase: the request fails and the purchase stays unconfirmed, so it can be repeated. Only a month of consecutive holidays would cause it.

## Evidence (local, 2026-12-03)

Environment: PostgreSQL 17 in a disposable container, Python packages from `requirements.txt`, Node 24. Nothing was checked in production.

| Check | Result |
|---|---|
| Backend, full suite | 685 passed on `61ac727` (20 new; 665 before) |
| New tests before the code | Failed for the expected reason: 2 of 2 in Task 1 (no permission), 13 of 13 in Task 2 (no `festivos` argument), 10 in Task 3 (no routes) |
| `eslint`, `tsc`, `verificar-out`; `node --test`; `rutas.test.mjs` | Pass; 80 passed after the merge with `main` (3 new here); 8 passed |
| Upgrade from the release in production (`eb7ec82`, version 8) | `python -m app.db.cargar` reaches version 11; the 8 holidays stay |

**Browser** (Chromium, on that upgraded database, 1366 and 375 px): 22 checks pass at each size. They cover adding, editing and deleting a holiday; past and repeated dates refused; past ones without buttons; the notice for next year; a failed save and the question before discarding; adding and renaming a supplier, and the product showing the new name; the audit page; the address of each tab; an adviser refused; no horizontal scroll and no unexpected console errors.

**Different from the plan:** `confirmar_compra` takes `festivos` as optional and reads them itself when missing, because `app/api/agente.py` calls it. It never ignores them.

## Review (2026-12-03)

Reviewer: an independent agent session, not an author, read only. Approval APR-TABLAS-01, TASK-TAB-03.

| Commits | General pass | Security pass |
|---|---|---|
| `origin/main...169337a` | Approve, four non-blocking findings | No findings |
| `169337a..61ac727`: merge of the login fixes from `main`, and the answers to the four findings | Approve, if the full suite passes on that commit (it does, see above) | No findings |

| Finding | Answer |
|---|---|
| A stale product form brings the old supplier back | Behaviour kept. The limit is now in `interface-spec.md` too |
| With 31 closed days in a row, `/confirmar` failed after saving the purchase | Fixed: the call date is computed inside the transaction. The new test failed before the change |
| `pedido-web.md` said the call date ignores holidays | Corrected |
| The test of two registrations at once did not force them to overlap | It holds the lock until both wait. It fails if the lock is removed from the route |

Left as is: no test crosses the supplier page with the product form. Both take the same lock.

**Order of the migrations.** The owner decided that this goes into `main` before web orders («Festivos first»), so this migration is v11 and `feat/pedido-web` takes v12. The documents say so since the commit that adds this section, which changes only documents.
