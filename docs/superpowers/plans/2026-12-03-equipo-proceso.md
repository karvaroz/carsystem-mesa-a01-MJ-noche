# Team and Process Implementation Plan (TASK-TAB-03, second half)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Management maintains the staff, areas, tools and the 9 process stages from the app, and nobody who left is offered as a boss or as responsible for anything new.

**Architecture:** A new router `app/api/equipo.py` reads and writes the eight tables. Each person and each stage is saved whole, in one transaction, with a content fingerprint (`version`) that detects that someone else changed it. Two new pages reuse the dialogs and tabs of *Proveedores y festivos*.

**Tech Stack:** FastAPI, psycopg 3, PostgreSQL 17, Next.js static export, TypeScript, pytest, `node --test`.

**Spec:** [DESIGN-TABLAS-01](../../design/DESIGN-TABLAS-01.md), sections 4, 5.3 (Equipo and Proceso), 6.3, 6.5, 6.6, 7, 8 and 9 (CA-07, CA-08, CA-09, CA-14). Decisions D3 and D4.

## Differences from the approved design

The owner accepted them in the conversation on 2026-12-03 («Yes, build it»). All stay inside the approved scope.

| Design | This plan | Why |
|---|---|---|
| `UPDATE` on `responsabilidades`, `empleado_herramientas`, `accesos` and `etapa_responsables`; `INSERT` and `UPDATE` on all of `empleados` and `herramientas` (6.3) | Less: those four only `INSERT` and `DELETE`. `empleados` without `UPDATE` of its code. `herramientas` without choosing its id | The lists are replaced whole. The API never needs the rest |
| An inactive person is not offered as responsible (5.3) | It also applies to PQR, which was built before `activo` existed: the API refuses a new one, and the list shows «Inactivo» | Without it the rule would hold only in *Proceso* |
| Not defined: an active person whose boss is inactive | Refused. Reactivating someone whose boss left asks for another boss | Otherwise the «first assign another boss» rule could be bypassed by deactivating both and reactivating one |
| Migration number v11 (6.3) | The next free one when it merges. **v12 in this branch**; `feat/pedido-web` also takes v12 and probably merges first, so this would become v13 | `test_no_falta_ninguna_migracion` allows no gap. The second to merge renumbers |

## Global Constraints

- Approval APR-TABLAS-01 (expires 2026-12-12T23:59-05:00) covers writing and testing the code, not merging, migrating production, Terraform or deploying.
- The migration is idempotent, adds one column (`empleados.activo boolean NOT NULL DEFAULT true`), permissions and three triggers. No existing row changes meaning. The previous release keeps working on it.
- Everything new is for `gerencia` only: 401 without a session, 403 for `asesor`. An adviser still sees only names, to choose who is responsible for a PQR.
- People, tools, areas and stages are never deleted. Areas are 5 and stages are 9, fixed. A tool's name does not change after creation.
- The audit table never receives a name, position, responsibility, tool detail or access level of a person (SR-TAB-03). No `fn_auditar` trigger on `empleados`, `responsabilidades`, `empleado_herramientas`, `accesos` or `etapa_responsables`.
- All writes use `transaccion(conn, inmediata=True, usuario_id=u["id"])`: the global lock keeps two edits from forming a circle of bosses together.
- UI copy is Spanish, with «usted», exactly as written here. Codes such as `E04` are never shown where a name is expected.
- Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing frontend code. Rebuild `frontend/out` after every frontend change.
- `BR-21`, `SR-30` to `SR-34` and `TH-15` to `TH-20` belong to `feat/pedido-web`. This plan uses `SR-35` and `TH-22`.

## Review Focus

1. Two managers move bosses at the same time, A under B and B under A: only one is saved. Pinned in Task 2.
2. Someone who left is responsible for an open PQR: another field of that PQR can still be corrected without changing the responsible. Pinned in Task 4.
3. Saving a person whose boss was renamed meanwhile: it is not a conflict, because nothing of this person changed. Pinned in Task 2.
4. Reactivating a person whose boss is inactive: a clear message, not an active person under someone who left. Pinned in Task 2.
5. A stage that already has an inactive responsible can be saved without removing them. Pinned in Task 3.

## Files

| File | Change |
|---|---|
| `db/migraciones/v12.sql`, `app/db/conexion.py` | Migration; `VERSION = 12` |
| `app/api/equipo.py`, `app/main.py` | New router: people, areas, tools, process |
| `app/api/pqr.py` | Only active people for new responsibilities; `responsable_activo` |
| `tests/test_equipo.py` | New |
| `tests/test_pqr.py`, `tests/test_guardia_v3.py`, `tests/test_postgres.py` | New cases, the new field, version number |
| `frontend/components/dialogo-formulario.tsx`, `frontend/components/pestana.ts` | `DialogoFormulario` and the tab in the address, **moved** from `gerencia/listas/`, which now imports them |
| `frontend/lib/equipo.ts`, `frontend/tests/equipo.test.mjs` | New helpers, with tests |
| `frontend/app/gerencia/equipo/` (`page.tsx`, `personas.tsx`, `ficha.tsx`, `areas.tsx`, `herramientas.tsx`) | New page |
| `frontend/app/gerencia/proceso/page.tsx` | New page |
| `frontend/app/pqr/` (`page.tsx`, `detalle.tsx`, `formulario.tsx`), `frontend/lib/pqr.ts` | «Inactivo» mark |
| `frontend/components/encabezado.tsx`, `frontend/app/gerencia/auditoria/page.tsx` | Links; names of events, objects and fields |
| `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml` | Routes `/gerencia/equipo` and `/gerencia/proceso` |
| `docs/` | Task 7 |

## Setup and assignments

As in the [previous plan](2026-12-03-proveedores-festivos.md): a disposable PostgreSQL 17 container (`carsystem-equipo-pruebas`, port 54375), a virtual environment from `requirements.txt`, and parallel agents with no git writes.

| Agent | Work | May change only |
|---|---|---|
| A, backend | Tasks 1 to 4 (API part) | The `db/`, `app/` and `tests/` rows above |
| B, frontend | Tasks 5 and 6, and the screen part of Task 4 | The `frontend/`, `rutas.js` and `ci.yml` rows above |
| C, documents | Task 7, Step 1 | The documents named there |
| Orchestrator | Commits, browser check, evidence | This plan, section 15 of the design |
| D, reviewer | Task 7, Step 4 | Nothing: read only |

---

### Task 1: Migration

**Permissions for `carsystem_api`**

| Table | Grant |
|---|---|
| `empleados` | `INSERT`; `UPDATE (nombre, cargo, area, desde, reporta_a, externo, horas_semana, activo)` |
| `responsabilidades`, `empleado_herramientas`, `accesos`, `etapa_responsables` | `INSERT, DELETE` |
| `areas` | `UPDATE (responsabilidad)` |
| `herramientas` | `INSERT (nombre, tipo, es_personal, riesgo)`; `UPDATE (tipo, es_personal, riesgo)` |
| `etapas_proceso` | `UPDATE (nombre, participa_cliente)` |

Triggers `auditar` with `fn_auditar`: `areas` (`area`), `herramientas` (`herramienta_id`), `etapas_proceso` (`etapa`).

- [ ] **Step 1: Write the failing tests** in `tests/test_equipo.py`, as `carsystem_api`:
  - `test_permisos_de_equipo`: every grant above works. Each of these raises `InsufficientPrivilege`: `DELETE` on `empleados`, `areas`, `herramientas` and `etapas_proceso`; `UPDATE empleados SET empleado_id`; `UPDATE herramientas SET nombre`; `UPDATE areas SET area`; `INSERT` into `areas` and `etapas_proceso`; `UPDATE` on `accesos`.
  - `test_que_se_audita_por_trigger`: changing an area, a tool and a stage leaves one row each, with its key as `registro_id`. Writing to the other five tables leaves none.
  - `test_todos_empiezan_activos`: the 9 seed people have `activo` true.
- [ ] **Step 2: Run them.** Expected: they fail with `InsufficientPrivilege` or an unknown column.
- [ ] **Step 3: Write `v12.sql`** following `v11.sql` (`ADD COLUMN IF NOT EXISTS`, `DROP TRIGGER IF EXISTS`). Set `VERSION = 12`, add 12 to `MIGRACIONES`, and update the current-version numbers in `test_guardia_v3.py` and `test_postgres.py`.
- [ ] **Step 4: Run** `tests/test_equipo.py tests/test_guardia_v3.py tests/test_postgres.py tests/test_listas.py`. Expected: all pass.
- [ ] **Step 5: Commit** (orchestrator): `Let the API maintain the staff, tools and process tables`

---

### Task 2: People API

**Interfaces**, in `app/api/equipo.py`, all `gerencia`:

| Route | Body | Answer |
|---|---|---|
| `GET /api/empleados` | — | `[{id, nombre, cargo, area, jefe_id, jefe, anios, externo, activo}]`, active first, then by name. `anios` is the current year in Bogotá minus `desde`, or null |
| `GET /api/empleados/{id}` | — | `Persona` plus `id`, `activo` and `version`. Tools and accesses also bring `nombre` |
| `POST /api/empleados` (201) | `Persona` | `{id}` |
| `PUT /api/empleados/{id}` | `Persona` plus `activo` and `version`, all required | `{id, version}` |

`Persona`:

| Field | Rule |
|---|---|
| `nombre`, `cargo` | 3 to 80; 2 to 80 |
| `area` | One of the five in the database's CHECK |
| `desde` | Year from 1950 to the current one, or null |
| `reporta_a` | Code of a person, or null |
| `externo`, `horas_semana` | Boolean; 1 to 60 or null |
| `responsabilidades` | Ordered list of up to 20 texts of 3 to 200. Their position is `orden`, from 1 |
| `herramientas` | Up to 40 `{id, detalle}`; `detalle` up to 120, or null (empty becomes null) |
| `accesos` | Up to 40 `{id, nivel}`; the six levels of the database's CHECK |

All texts use `_sin_control` from `productos.py`. A repeated id in `herramientas` or `accesos` → 422 «No repita la misma herramienta.»

**Produces for Task 3:** `_version(contenido: dict) -> str`, the first 16 hexadecimal characters of the SHA-256 of `json.dumps(contenido, sort_keys=True, ensure_ascii=False)`; `_exigir_version(actual: str, recibida: str) -> None`, which raises the 409 below. The content of a person is exactly the `PUT` body without `version`, with tools and accesses ordered by id: names of the boss or of the tools are not part of it.

| Case | Code and message |
|---|---|
| Unknown person | 404 «Persona no encontrada.» |
| `version` does not match | 409 «Otra persona cambió estos datos. Cierre esta ventana y ábrala de nuevo para ver los actuales.» |
| Unknown boss or tool | 422 «Ese jefe no existe.», «Esa herramienta no existe.» |
| Reports to themselves, or closes a circle | 422 «Nadie puede reportarse a sí mismo.», «{jefe} ya depende de {persona}: elija otro jefe.» |
| The boss is inactive. An inactive person may keep the boss they already have | 422 «{jefe} está inactivo: elija otro jefe.» |
| Deactivating someone with active people in charge | 409 «{persona} tiene personas activas a cargo: {nombres}. Asígneles otro jefe primero.» |
| `E99` is already used | 409 «No quedan códigos para más personas.» |

- A new code is the highest one plus 1, starting at `E10`.
- Order inside the transaction: lock, read, 404, `version`, rules, write. Any refusal rolls everything back.
- Events: `crear_empleado` with `{area, estado: "Activo"}`; `editar_empleado` with the changed ones among `area` and `estado` (before and after), `nombre: "corregido"` if it changed, and `secciones`, a text with the changed ones among «datos», «responsabilidades», «herramientas», «accesos», in that order («datos» is any other field of the person). `registro_id` is the code. With no changes, nothing is written.

- [ ] **Step 1: Write the failing tests** in `tests/test_equipo.py`

| Test | What it asserts |
|---|---|
| `test_lista_y_ficha` | The 9 people. `E04` has area «Comercial», boss «Patricia Londoño», 3 responsibilities in order, 4 tools and 4 accesses. The `version` is the same on two reads |
| `test_crear_persona` | The first is `E10`, the next `E11`. The detail returns exactly what was sent, in order. With `E99` in the table, 409 |
| `test_guardar_reemplaza_todo` | The `PUT` reorders responsibilities, removes a tool, adds an access and changes the position. The new `version` works for a second save |
| `test_si_falla_una_parte_no_cambia_nada` (CA-07) | A valid name change with an unknown tool in `accesos` → 422; the detail and its `version` are the same as before, and there is no new audit row |
| `test_circulos_de_jefes` (CA-08) | `E01` under itself, under `E02`, and under `E04` (two levels down) → 422 with each message |
| `test_dos_cambios_cruzados_no_forman_un_circulo` | `E03` under `E04` and `E04` under `E03`, both held on the global lock as in `test_dos_altas_del_mismo_proveedor_a_la_vez`: `[200, 422]` |
| `test_desactivar` (CA-08) | `E02` → 409 naming its three people. `E04` → 200. After moving the other two to `E01`, `E02` → 200. Each stays in the list with `activo` false |
| `test_reactivar_con_jefe_inactivo` | Following the previous state: `E04` with `activo` true and boss `E02` → 422; with boss `E01` → 200. While inactive, changing only its position keeps `E02` → 200 |
| `test_dos_ediciones_a_la_vez` (CA-09) | Two `PUT` with the same `version`: 200 and 409. Renaming the boss in between does not cause a 409 |
| `test_la_auditoria_no_guarda_datos_del_personal` (SR-TAB-03) | Create and edit with a unique word in the name, position, responsibility and tool detail: no `auditoria` row contains it in `antes` or `despues`. The events are exactly the ones above, one per action; saving without changes leaves none |
| `test_validaciones_de_persona` | 422 for each limit above, a repeated tool, an unknown field and a control character |
| `test_solo_gerencia_en_equipo` | Every route of Tasks 2 and 3: 401 without a session, 403 for `asesor`, and 403 for a write without the CSRF token |

- [ ] **Step 2: Run them.** Expected: they fail because the routes do not exist.
- [ ] **Step 3: Implement** the people routes and register the router.
- [ ] **Step 4: Run** `tests/test_equipo.py tests/test_gerencia.py`. Expected: all pass, except the routes of Task 3 in the last test.
- [ ] **Step 5: Commit** (orchestrator, together with Task 3): `Add the team and process API`

---

### Task 3: Areas, tools and process API

**Interfaces**, in the same router, all `gerencia`:

| Route | Body | Answer |
|---|---|---|
| `GET /api/areas` | — | `[{area, responsabilidad, personas}]`, by name. `personas` counts the active ones |
| `PUT /api/areas/{area}` | `{responsabilidad}`, 5 to 300 | `{area}` |
| `GET /api/herramientas` | — | `[{id, nombre, tipo, es_personal, riesgo, usan: [{id, nombre, activo}], acceso: [{id, nombre, activo, nivel}]}]`, by name |
| `POST /api/herramientas` (201) | `{nombre, tipo, es_personal, riesgo}` | `{id}` |
| `PUT /api/herramientas/{id}` | `{tipo, es_personal, riesgo}` | `{id}` |
| `GET /api/proceso` | — | `[{etapa, nombre, participa_cliente, responsables: [{id, nombre, activo, via_grupo}], version}]`, by `etapa` |
| `PUT /api/proceso/{etapa}` | `{nombre, participa_cliente, responsables: [{id, via_grupo}], version}` | `{etapa, version}` |

Tool: `nombre` 2 to 80, `tipo` one of the five in the CHECK, `es_personal` true, false or null, `riesgo` up to 300 or null. Stage: `nombre` 3 to 120, up to 40 people, none is valid.

| Case | Code and message |
|---|---|
| Unknown area, tool or stage | 404 «Área no encontrada.», «Herramienta no encontrada.», «Etapa no encontrada.» |
| The tool's name exists, without distinguishing case | 409 «Ya existe la herramienta {nombre guardado}.» |
| Unknown or repeated person in a stage | 422 «Esa persona no existe.», «No repita la misma persona.» |
| Inactive person who was not already in that stage | 422 «{nombre} está inactivo: elija a otra persona.» |
| `version` does not match | The 409 of Task 2 |

Events: `editar_area`, `crear_herramienta`, `editar_herramienta` with before and after; `editar_etapa` with `nombre` and `participa_cliente` if they changed, and `secciones: "responsables"` if the people did. `registro_id` is the same one the trigger writes, so the audit page shows one entry. With no changes, nothing is written.

- [ ] **Step 1: Write the failing tests** in `tests/test_equipo.py`

| Test | What it asserts |
|---|---|
| `test_areas` | Five. Changing «Administración» (accent in the address) is reflected; an unknown one → 404 |
| `test_herramientas` | «WhatsApp Business» has nobody in `usan` and 4 people in `acceso`. Create, then edit type, personal (also back to null) and risk. `nombre` in the `PUT` → 422. «moto» → 409 naming «Moto» |
| `test_proceso` | Nine stages in order; the first without people. Replace the people of one, with and without `via_grupo`, and empty another. Stage 10 → 404 |
| `test_un_inactivo_en_una_etapa` | With `E04` inactive: saving stage 3, where it already was, → 200 and it is still there. Adding it to stage 8 → 422 |
| `test_dos_ediciones_de_la_misma_etapa` | 200 and 409 |
| `test_una_accion_un_evento_en_equipo` | One visible entry in `GET /api/auditoria` for each area, tool and stage change, none without changes, and no person's name in `editar_etapa` |

- [ ] **Step 2: Run them.** Expected: they fail because the routes do not exist.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tests/test_equipo.py tests/test_gerencia.py`. Expected: all pass.
- [ ] **Step 5: Commit** with Task 2.

---

### Task 4: PQR and people who left

**Interfaces:** `GET /api/pqr` adds `responsable_activo` (boolean, or null without a responsible). `GET /api/pqr/opciones` offers only active people. `POST /api/pqr` with an inactive responsible, and `PATCH /api/pqr/{id}` that changes it to an inactive one → 422 «Esa persona está inactiva: elija otro responsable.»

- [ ] **Step 1: Write the failing test** in `tests/test_pqr.py`, `test_un_responsable_inactivo`: register one with `E06`, then deactivate `E06` through the owner connection. The list shows `responsable_activo` false and `opciones` does not offer it. A `PATCH` that corrects the description and keeps `E06` → 200; after changing to `E02`, going back to `E06` → 422. A new one with `E06` → 422. Add the new field to the test that pins the list's keys.
- [ ] **Step 2: Run, implement and rerun** `tests/test_pqr.py`. Expected: all pass.
- [ ] **Step 3: Screen** (agent B): in the list, the detail and the form's option, an inactive responsible shows «{nombre} (Inactivo)». When continuing a historical PQR whose responsible is inactive, the field starts at «Sin responsable».
- [ ] **Step 4: Commit** (orchestrator): `Do not assign new PQR to people who left`

---

### Task 5: Page «Equipo»

**Interfaces:** Consumes Tasks 2 and 3. Produces:
- `frontend/components/dialogo-formulario.tsx`: `DialogoFormulario` and the type `Recurso<T>`, moved as they are, plus an optional `ancho` class for the dialog.
- `frontend/components/pestana.ts`: `usePestana(pestanas: readonly string[]): [string, (p: string) => void]`. The first one has no anchor in the address; an unknown anchor opens the first.
- `frontend/lib/equipo.ts`: `jefesPosibles(personas, id: string | null)`: active ones, without that person or anyone below them, at any level; it ends even if the data has a circle. `mover(lista, desde, hacia)`: a new list with the item moved, unchanged if `hacia` is outside.

- [ ] **Step 1: Write the failing tests** in `frontend/tests/equipo.test.mjs`: `jefesPosibles` for a new person, for one with two levels below, with inactive people and with a circle; `mover` up, down and outside.
- [ ] **Step 2: Run, implement and rerun.** Move the two components and check that `/gerencia/listas/` behaves the same.
- [ ] **Step 3: Build `/gerencia/equipo/`**, title «Equipo», breadcrumb «Gerencia › Equipo», tabs «Personas», «Áreas» (`#areas`) and «Herramientas» (`#herramientas`)
  - **Personas:** name, position, area, boss («Sin jefe»), years («{n} años», «Menos de un año», «Sin dato») and state, with «Externo» as a mark. Search by name or position. Filter «Activos» (default), «Inactivos», «Todos». Buttons «Agregar persona» and «Ver y editar». Empty: «Ninguna persona coincide con el filtro».
  - **Person dialog** (wide, one column on the phone), loading the detail first, with four headings: «Datos», «Responsabilidades» (each with «Subir», «Bajar» and «Quitar», and «Agregar responsabilidad»), «Herramientas que usa» (tool and detail) and «Accesos» (tool and level). Every button has the item's name in its label, and after «Quitar» the focus goes to the section's add button.
  - State, only when editing: checkbox «Trabaja actualmente en la empresa». Unchecking it shows «No se ofrecerá como jefe ni como responsable, pero seguirá apareciendo donde ya está. Su cuenta de acceso se desactiva aparte, en Usuarios.», with a link to `/gerencia/usuarios/`.
  - An inactive boss already saved stays as an option, «{nombre} (Inactivo)».
  - **Áreas:** name, responsibility and active people, with «Editar». Text «Las cinco áreas son fijas.»
  - **Herramientas:** name, type, «Personal» («Sí», «No», «Sin dato»), risk («Sin riesgo anotado»), who uses it and who has access with their level; inactive people marked. «Agregar herramienta» and «Editar», where the name is read only: «El nombre no se cambia después de crearla.»
  - Success: «Persona agregada.», «Persona actualizada.», «Área actualizada.», «Herramienta agregada.», «Herramienta actualizada.» An error stays in the form and nothing typed is lost. Closing with changes asks first.
- [ ] **Step 4: Register it:** link «Equipo» first in the group «Empresa»; in the audit page, the events of Tasks 2 and 3 («Agregó una persona al equipo», «Cambió los datos de una persona del equipo», «Cambió un área», «Agregó una herramienta», «Cambió una herramienta», «Cambió una etapa del proceso»), the objects («Persona», «Área», «Herramienta n.º», «Etapa») and the fields (`area` «Área», `responsabilidad` «Responsabilidad», `es_personal` «Personal», `riesgo` «Riesgo», `participa_cliente` «Participa el cliente», `secciones` «Qué cambió»); both routes in `rutas.js` and `ci.yml`.
- [ ] **Step 5: Verify.** Run in `frontend/`: `npx eslint . && npx tsc --noEmit && node --test tests/*.test.mjs && npm run build && npm run verificar-out && node --test ../infra/modules/frontend/rutas.test.mjs`. Expected: every command passes.
- [ ] **Step 6: Commit** (orchestrator, together with Task 6): `Add the team and process pages`

---

### Task 6: Page «Proceso»

**Interfaces:** Consumes `GET /api/proceso`, `PUT /api/proceso/{etapa}` and `GET /api/empleados`; `DialogoFormulario` from Task 5.

- [ ] **Step 1: Build `/gerencia/proceso/`**, title «Proceso», breadcrumb «Gerencia › Proceso»
  - The 9 stages as an ordered list: number, name, mark «Participa el cliente», and people («Sin responsables»), each with «Por grupo» and «Inactivo» if they apply. Text «Así se atiende a un cliente, de la necesidad al seguimiento. Las etapas no se agregan, quitan ni reordenan.»
  - «Editar» opens the name, the checkbox «Participa el cliente» and one row per person with the checkbox «Por grupo» and «Quitar». «Agregar responsable» offers the active people not yet in the list. Help: «Por grupo: la etapa es del grupo completo, no de una persona en particular.»
  - Success: «Etapa actualizada.»
- [ ] **Step 2: Add the link** «Proceso» after «Equipo».
- [ ] **Step 3: Verify** with the command of Task 5, Step 5, and commit with it.

---

### Task 7: Documents, checks and review

- [ ] **Step 1: Update the documents:** `api-contract.md` (the new routes, the PQR change, and which version the application requires), `data-model.md`, `domain-model.md`, `interface-spec.md`, `threat-model.md` (new TH-22, an adviser reads or changes the staff's records; new SR-35, only management does, verified in each route, and the audit has no personal data of the staff), `despliegue.md` (the migration and both routes in the publishing path that is current when this merges) and `README.md`.
- [ ] **Step 2: Check in the browser**, 1366 and 375 px, as `gerencia` and as `asesor`:
  - add a person with the four sections, reorder responsibilities, remove a tool;
  - deactivate one with people in charge (refused, nothing typed is lost) and one without;
  - the same person open in two windows: the second save shows the 409;
  - areas and tools; a stage with an inactive person; a PQR with an inactive responsible;
  - `/gerencia/listas/` still works after moving its components; the audit page shows the events with names;
  - keyboard only through the person dialog; no horizontal scroll or console errors; the adviser gets «sin permiso».
- [ ] **Step 3: Run everything once more** and record the evidence here, including an upgrade from the release in production.
- [ ] **Step 4: Independent review (K024, K025)**, with a separate security pass. The reviewer also looks for any other place that offers or accepts a person without checking `activo`.
- [ ] **Step 5: Before asking to merge,** compare the migration number with `main` and renumber if web orders took v12. The owner decides whether this waits until `main` is published for the December 8 holiday: *Desplegar* publishes everything in `main`.

## Known limits

- `empleados`, `vendedores` and `usuarios` stay separate (spec, «Qué no incluye»): deactivating a person does not close their account or stop the agent from assigning them purchases.
- At most 90 new people, `E10` to `E99`, because codes are never reused.
- `v_empleados` still computes seniority with the year 2026. Nothing uses it, and this page computes its own.
- Deactivating someone does not reassign their open PQR or their stages. They show «Inactivo».
- The audit says which section of a person changed, not the values, on purpose: it cannot be erased.
- In *Proceso*, reopening a stage right after saving it, before the list reloads, would send the old `version` and get the «Otra persona cambió estos datos» message. Nothing is lost. Not reproduced locally; it needs a slow connection.
- PQR writes do not take the global lock: someone deactivated at the same instant could still receive a new PQR, which would show «Inactivo».

## Evidence (local, 2026-12-03)

Environment: PostgreSQL 17 in a disposable container, Python packages from `requirements.txt`, Node 24. Nothing was checked in production.

| Check | Result |
|---|---|
| Backend, full suite | 709 passed (24 new; 685 before) |
| New tests before the code | Failed for the expected reason: 3 of the migration (no `activo` column, so the missing permissions were not seen failing separately), 19 of the API (no routes), 2 of PQR (no `responsable_activo`) |
| `eslint`, `tsc`, `verificar-out`; `node --test`; `rutas.test.mjs` | Pass; 93 passed (13 new); 8 passed |
| Upgrade from the release in production (`eb7ec82`, version 8) | `python -m app.db.cargar` reaches version 12, also when repeated. The 9 people keep every value and start active; the 8 holidays stay |

**Browser** (Chromium, on that upgraded database, 1366 and 375 px): 108 checks pass, counting both sizes. They cover everything in Task 7, Step 2, plus the focus after moving and removing rows, and the pages moved from `/gerencia/listas/`. A first run reported failures that were mistakes in the script; after fixing it, everything was repeated on a clean database. A second script checked the person dialog with the keyboard only, PQR with an inactive responsible, codes with NUL and huge numbers (4xx, no 500), and `<script>` shown as text. Not checked: a screen reader, a real phone.

**Different from the plan:**
- The API returns booleans as 1 and 0, like the rest of the API. The pages accept both.
- `POST /api/empleados` requires every field, even when null or empty.
- In `editar_empleado`, «datos» does not include the name, area or state, which have their own keys.
- A future start year answers «El año no puede ser futuro.» The plan had no text for it.
- A tool or access already saved is changed by removing it and adding another.

## Review (2026-12-03)

Reviewer: an independent agent session, not an author, read only. Approval APR-TABLAS-01, TASK-TAB-03.

| Commits | General pass | Security pass |
|---|---|---|
| `origin/main...e669655` | Approve, three non-blocking findings. It ran the SQL of «Publicar todo lo pendiente» on bases upgraded from 8 and from 11 | No findings |

| Finding | Answer |
|---|---|
| The audit page compared texts cut at 60 characters, so a change after that point showed «—» | Fixed: it compares the full values, and shows them in full when the cut would hide the difference |
| `data-model.md` said that `empleados` and `usuarios` have no link | Corrected: `usuarios.empleado_id` exists and nothing uses it |
| ADR-011 named version 11 as the current one, and v12 for web orders | It now points to `VERSION` and to the next free number |
