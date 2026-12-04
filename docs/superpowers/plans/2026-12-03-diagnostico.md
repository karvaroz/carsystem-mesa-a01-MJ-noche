# Diagnosis, Posts and AI Instructions Implementation Plan (TASK-TAB-04)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Management can consult the last tables without a screen (data problems, interviews, July to September posts, the AI's instructions) and mark a data problem as resolved, without being able to alter the history.

**Architecture:** One new page, *Diagnóstico*, with a small router `app/api/diagnostico.py`. Posts and instructions are read-only routes beside the ones that already serve their pages (`marketing.py`, `negocio.py`), and each is one new section there. Only three new columns of `calidad_datos` can be written.

**Tech Stack:** FastAPI, psycopg 3, PostgreSQL 17, Next.js static export, TypeScript, pytest, `node --test`.

**Spec:** [DESIGN-TABLAS-01](../../design/DESIGN-TABLAS-01.md), sections 4, 5.4, 6.4, 6.5, 6.6, 7, 8 (SR-TAB-01 to 04) and 9 (CA-12, CA-13, CA-14). Decisions D2 and D3.

## Differences from the approved design

The owner accepted them in the conversation on 2026-12-03 («Yes, build it»). All stay inside the approved scope.

| Design | This plan | Why |
|---|---|---|
| Problems «grouped by rule» (5.4) | Each rule gets a readable title, **written in this plan** (Task 3) | The database only has codes, D-1 to D-16, and no document in the repository describes them. The titles come from reading the details of each record |
| `registro_id`, such as `E05` or `C010` | The name of the person, customer, product or campaign | The design counts «showing codes such as `E04`» as a failure. Quotations, contacts and PQR keep their code, because they have no name |
| In other forms the last one to save wins (7) | Resolving one already resolved, or undoing one already pending, → 409 | Otherwise the second person would replace the first one's note without seeing it |
| Migration v12 (6.4) | The next free one when it merges: **v13 in this branch**, and v14 if web orders merges first with its v13 | `test_no_falta_ninguna_migracion` allows no gap |

## Global Constraints

- Approval APR-TABLAS-01 (expires 2026-12-12T23:59-05:00) covers writing and testing the code, not merging, migrating production, Terraform or deploying.
- The migration is idempotent and adds three null columns, one CHECK and one column-level `UPDATE`. No existing value changes. The previous release keeps working on it.
- Everything new is for `gerencia` only: 401 without a session, 403 for `asesor`.
- `testimonios`, `hist_publicaciones`, `hist_pqr` and `prompts` keep only `SELECT`. So do the original columns of `calidad_datos`.
- The audit table never receives the detail or the note of a problem: some describe what a named person does (6.5). No `fn_auditar` trigger on `calidad_datos`.
- Marking a problem as resolved does not change the original data, and the page says so.
- The WhatsApp agent's instructions are not shown: they are pasted into Make by hand, and the application cannot know which ones are in use (spec, section 4).
- UI copy is Spanish, with «usted», exactly as written here.
- Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing frontend code. Rebuild `frontend/out` after every frontend change.
- `BR-21`, `SR-30` to `SR-34` and `TH-15` to `TH-20` belong to `feat/pedido-web`. This plan uses `SR-36` and `TH-23`.

## Review Focus

1. Two managers resolve the same problem at once: one note is saved, and the other person is told. Pinned in Task 1.
2. A problem whose record has no name, or whose record no longer exists: it is listed with its code, never dropped. Pinned in Task 1.
3. A post without link clicks (P13): «Sin dato», not 0. Pinned in Tasks 2 and 4.
4. The posts fail to load: the rest of *Marketing* still works, and vice versa. Checked in Task 5.
5. Undoing a resolution deletes the note, and the audit does not have it: the page warns first. Pinned in Tasks 1 and 3.

## Files

| File | Change |
|---|---|
| `db/migraciones/v13.sql`, `app/db/conexion.py` | Migration; `VERSION = 13` |
| `app/api/diagnostico.py`, `app/main.py` | New router: `calidad-datos` and `testimonios` |
| `app/api/marketing.py`, `app/api/negocio.py` | `GET /api/publicaciones`; `GET /api/instrucciones-ia` |
| `tests/test_diagnostico.py` | New, for all five routes |
| `tests/test_guardia_v3.py`, `tests/test_postgres.py` | Version number |
| `frontend/lib/diagnostico.ts`, `frontend/tests/diagnostico.test.mjs` | Titles and grouping, with tests |
| `frontend/components/texto-formulario.tsx` | `ANCHO`, `AreaTexto` and `exigirTexto`, **moved** from `gerencia/equipo/partes.tsx`: this is their third page |
| `frontend/app/gerencia/equipo/*`, `frontend/app/gerencia/proceso/page.tsx` | Only the import |
| `frontend/app/gerencia/diagnostico/` (`page.tsx`, `problemas.tsx`, `entrevistas.tsx`) | New page |
| `frontend/app/marketing/page.tsx`, `frontend/app/marketing/publicaciones.tsx` | New section |
| `frontend/app/gerencia/conocimiento/page.tsx` | New section |
| `frontend/components/encabezado.tsx`, `frontend/app/gerencia/auditoria/page.tsx` | Link; names of events, object and fields |
| `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml` | Route `/gerencia/diagnostico` |
| `docs/` | Task 5 |

## Setup and assignments

As in the [previous plan](2026-12-03-equipo-proceso.md): a disposable PostgreSQL 17 container (`carsystem-diagnostico-pruebas`, port 54376), a virtual environment from `requirements.txt`, and parallel agents with no git writes.

| Agent | Work | May change only |
|---|---|---|
| A, backend | Tasks 1 and 2 | The `db/`, `app/` and `tests/` rows above |
| B, frontend | Tasks 3 and 4 | The `frontend/`, `rutas.js` and `ci.yml` rows above |
| C, documents | Task 5, Step 1 | The documents named there |
| Orchestrator | Commits, browser check, evidence | This plan, section 15 of the design |
| D, reviewer | Task 5, Step 4 | Nothing: read only |

---

### Task 1: Data problems

**Migration**, on `calidad_datos`: `resuelto_en timestamptz`, `resuelto_por bigint REFERENCES usuarios (usuario_id)` and `nota_resolucion text`, all null. CHECK `calidad_resuelta`: the three null, or the three with a value and the note with 5 to 300 characters. `GRANT UPDATE (resuelto_en, resuelto_por, nota_resolucion)` to `carsystem_api`.

**Interfaces**, in `app/api/diagnostico.py`, `gerencia`:

| Route | Body | Answer |
|---|---|---|
| `GET /api/calidad-datos` | — | `[{id, regla, registro, detalle, resuelto_en, resuelto_por, nota}]`, by `id`. `resuelto_por` is the user name |
| `PATCH /api/calidad-datos/{id}` | `{resuelto: true, nota}` with `nota` of 5 to 300, or `{resuelto: false, nota}` with the note that is seen and will be deleted. Both required | `{id}` |

`registro`, according to `tabla`:

| `tabla` | `registro` |
|---|---|
| `clientes`, `campanas`, `accesos` | Name of the customer, campaign or person |
| `conteos_inventario` | «{SKU} · {product}» |
| `hist_publicaciones` | «{tema}, {d/m/yyyy}» |
| `hist_cotizaciones`, `hist_interacciones` | «Cotización {code}», «Contacto {code}» |
| Others, and any record not found | `registro_id` as it is; null if it has none |

| Case | Code and message |
|---|---|
| Unknown | 404 «Problema no encontrado.» |
| Already resolved | 409 «Otra persona ya lo marcó como resuelto.» |
| Already pending | 409 «Este problema ya está pendiente.» |
| Undoing with a note that is not the stored one | 409 «La nota cambió. Léala antes de deshacer.» |

The row is locked with `FOR UPDATE` before checking its state. Undoing sets the three columns to null. The note uses `_sin_control`. Events `resolver_dato` and `reabrir_dato`, table `calidad_datos`, `registro_id` the id, with `{resuelto: false}` / `{regla, resuelto: true}` as before and after, and `{resuelto: true}` / `{regla, resuelto: false}` when undoing, so that the audit page names the problem in both.

- [ ] **Step 1: Write the failing tests** in `tests/test_diagnostico.py`

| Test | What it asserts |
|---|---|
| `test_permisos_de_diagnostico` (SR-TAB-02) | As `carsystem_api`: updating the three columns works. `UPDATE` of `detalle`, and `INSERT` and `DELETE`, on `calidad_datos` raise `InsufficientPrivilege`. So do `UPDATE`, `INSERT` and `DELETE` on `testimonios`, `hist_publicaciones`, `hist_pqr` and `prompts` |
| `test_una_resolucion_esta_completa_o_no_esta` | As the owner: only the note, only the date, or a note of 4 characters → `CheckViolation` |
| `test_lista_de_problemas` | 46, all pending. D-5 has 7 and D-6 has 16. `registro` of one of each kind: «Jhon Fredy Ospina» (44), the name of customer `C010` (1), «Descuentos por volumen para talleres» (36), «MO-201 · …» (38), «Promoción frenos, 2/7/2026» (30), «Cotización Q004» (5), «Contacto I0033» (12), «PQR-08» (28), «Correo ventas» (46) and null (4). A row added by the owner with an unknown customer shows its code |
| `test_resolver_y_deshacer` (CA-12) | Resolve with a note: the list shows the note, the user and the date, and `detalle` is the same. Undo: the three are null again |
| `test_resolver_dos_veces` | Two requests at once, with the row held by another connection until both wait (`_esperar_bloqueo`): `[200, 409]`, and the note is the one of the 200. Undoing a pending one → 409. Unknown → 404 |
| `test_deshacer_no_borra_una_nota_que_no_se_vio` | Undoing with an old note, after another person resolved it again, → 409, and the new note stays |
| `test_validaciones_de_resolucion` | 422 without a note, with 4 and 301 characters, a control character, a missing field and an extra one |
| `test_la_auditoria_no_guarda_la_nota` (SR-TAB-03) | With a unique word in the note, no `auditoria` row contains it, nor the problem's `detalle`. Exactly one event per action |

- [ ] **Step 2: Run them.** Expected: they fail because of the missing columns and routes.
- [ ] **Step 3: Write `v13.sql`** following `v12.sql`; set `VERSION = 13`, add 13 to `MIGRACIONES`, and update the current-version numbers in `test_guardia_v3.py` and `test_postgres.py`. Implement the two routes and register the router.
- [ ] **Step 4: Run** `tests/test_diagnostico.py tests/test_guardia_v3.py tests/test_postgres.py`. Expected: all pass.
- [ ] **Step 5: Commit** (orchestrator, with Task 2): `Add the diagnosis, posts and AI instructions API`

---

### Task 2: Read-only routes

**Interfaces**, all `gerencia`:

| Route | File | Answer |
|---|---|---|
| `GET /api/testimonios` | `diagnostico.py` | `[{id, persona, cargo, activo, fecha, tema, evidencias: [text]}]`, by date and id |
| `GET /api/publicaciones` | `marketing.py` | `[{id, fecha, red, formato, tema, texto, campana, pagada, alcance, interacciones, clics, mensajes}]`, most recent first. `campana` is the name; `clics` may be null |
| `GET /api/instrucciones-ia` | `negocio.py` | `{archivo, texto}`: the name and content of `app.ia.gemini.PROMPT`, the same constant the AI uses, read on each request |

- [ ] **Step 1: Write the failing tests** in `tests/test_diagnostico.py`

| Test | What it asserts |
|---|---|
| `test_entrevistas` | 9. The first is Hernán Castaño's, 2026-10-20, with evidence `["COT-01", "VTA-01"]` |
| `test_publicaciones` | 22, from 2026-09-28 to 2026-07-02. By campaign name, 3, 4 and 15. `P13` has `clics` null. `P01` has 4856, 165, 58 and 20 |
| `test_instrucciones_en_uso` | With `gemini.PROMPT` pointing to another temporary file, the answer has that file's name and text, and no folder |
| `test_solo_gerencia_en_diagnostico` (SR-TAB-01) | The five routes: 401 without a session, 403 for `asesor`. The `PATCH` without the CSRF token → 403, and nothing changes |

- [ ] **Step 2: Run them.** Expected: they fail because the routes do not exist.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `tests/test_diagnostico.py tests/test_marketing.py tests/test_negocio.py`. Expected: all pass. Then the full suite once.
- [ ] **Step 5: Commit** with Task 1.

---

### Task 3: Page «Diagnóstico»

**Interfaces:** Consumes Tasks 1 and 2. Produces, in `frontend/lib/diagnostico.ts`: `REGLAS: Record<string, string>`, `tituloRegla(regla)` (the code if it is unknown) and `agrupar(problemas, filtro)`, with `filtro` «pendientes», «resueltos» or «todos»: `[{regla, titulo, pendientes, total, filas}]`, by rule number (D-2 before D-10), without empty groups. `pendientes` and `total` count the whole rule, not the filter.

| Rule | Title | Rule | Title |
|---|---|---|---|
| D-1 | Clientes con actividad antes de su registro | D-9 | Publicaciones con un precio que no existe |
| D-2 | Clientes sin fecha de registro | D-10 | Publicaciones con el mismo texto |
| D-3 | Clientes sin ciudad ni zona | D-11 | Campañas con métricas que no se comparan |
| D-4 | Horas de respuesta anotadas, no medidas | D-12 | Conteos con la hoja de inventario atrasada |
| D-5 | Cotizaciones sin hora de envío del precio | D-13 | Clientes con un origen anotado como canal |
| D-6 | Contactos sin asesor | D-14 | Accesos a WhatsApp Business que no coinciden |
| D-7 | PQR abierta sin responsable | D-15 | Accesos a redes sociales que no coinciden |
| D-8 | Contactos fuera de julio a septiembre | D-16 | Personas con el buzón de ventas que no coinciden |

- [ ] **Step 1: Write the failing tests** in `frontend/tests/diagnostico.test.mjs`: the 16 titles exist; an unknown rule shows its code and goes last; numeric order; each filter; the counts do not change with the filter.
- [ ] **Step 2: Run, implement and rerun.** Move the three form pieces and check that *Equipo* and *Proceso* only change an import.
- [ ] **Step 3: Build `/gerencia/diagnostico/`**, title «Diagnóstico», breadcrumb «Gerencia › Diagnóstico», tabs «Problemas de datos» and «Entrevistas» (`#entrevistas`)
  - **Problemas de datos:** text «Lo que encontró el diagnóstico en los datos de julio a septiembre. Marcar un problema como resuelto no cambia el dato original.» Filter «Pendientes» (default), «Resueltos», «Todos», with «{n} pendientes de {total}».
  - One `details` per rule, closed, whose summary is the title and «{n} pendientes de {m}» («Resuelto» when there are none). It stays open after resolving one of its problems. Inside, a table: record («General» if null), detail, state and action.
  - «Marcar resuelto» opens a dialog with the record, the detail and «Qué se hizo» (5 to 300). Success: «Problema resuelto.»
  - A resolved one shows the mark «Resuelto», the note, who and when, and «Deshacer», which confirms: «Volverá a quedar pendiente y la nota se borrará.» Success: «Problema pendiente otra vez.»
  - Empty: «No hay problemas pendientes», «Aún no hay problemas resueltos».
  - A 409 stays in the dialog with what was typed, and the list reloads.
  - **Entrevistas:** text «Entrevistas del diagnóstico, de octubre de 2026. Solo las ve gerencia y no se editan.» Table: person (position below, «Inactivo» if it applies), date, what they told («Tema») and «Evidencias del expediente», or «Sin evidencias».
- [ ] **Step 4: Register it:** link «Diagnóstico» last in the group «Sistema»; in the audit page, «Marcó un problema de datos como resuelto» and «Dejó pendiente un problema de datos», the object «Problema de datos n.º», and the fields `regla` «Problema», with `tituloRegla`, and `resuelto` «Resuelto»; the route in `rutas.js` and `ci.yml`.
- [ ] **Step 5: Verify.** Run in `frontend/`: `npx eslint . && npx tsc --noEmit && node --test tests/*.test.mjs && npm run build && npm run verificar-out && node --test ../infra/modules/frontend/rutas.test.mjs`. Expected: every command passes.
- [ ] **Step 6: Commit** (orchestrator, with Task 4): `Add the diagnosis page, the posts and the AI instructions`

---

### Task 4: Sections in Marketing and Preguntas de la IA

- [ ] **Step 1: «Publicaciones de julio a septiembre»** in `/marketing/`, as its own component after the rest of the page, with its own loading, error and retry: a failure in one does not hide the other.
  - Text «Histórico de redes sociales. No se edita ni se agregan publicaciones.» Filter by campaign, only those with posts («Todas las campañas» by default), and «{n} publicaciones».
  - Columns: date; post (`tema` with `texto` below); network and format, with the mark «Pagada» if it applies; campaign; reach; interactions; clicks («Sin dato» if null); messages. Numbers with the thousands format of the page.
- [ ] **Step 2: «Instrucciones de la IA»** in `/gerencia/conocimiento/`, below the questions, also with its own loading and error.
  - Text «Son las de las respuestas sugeridas en la bandeja. Se cambian en el código, con revisión. Las del agente de WhatsApp están en Make.» Then «Archivo en uso: {archivo}» and the text with its line breaks, as plain text, inside a `details` «Ver las instrucciones».
- [ ] **Step 3: Verify** with the command of Task 3, Step 5, and commit with it.

---

### Task 5: Documents, checks and review

- [ ] **Step 1: Update the documents:** `api-contract.md`, `data-model.md` (it says `prompts` is loaded from the files on start; nothing reads or fills it), `domain-model.md`, `interface-spec.md`, `threat-model.md` (new TH-23, someone reads the interviews or alters the history the dashboard is compared with; new SR-36, only management reads them, and the database itself stops the API from writing to the history), `despliegue.md` (the migration and the route in the publishing path that is current when this merges) and `README.md`.
- [ ] **Step 2: Check in the browser**, 1366 and 375 px, as `gerencia` and as `asesor`: resolve, see it under each filter and undo; a failed save and a 409 keep the note; the interviews; the filter of posts and P13 without clicks; *Marketing* with `/api/publicaciones` failing, and the posts with `/api/marketing` failing; the instructions, with `<solicitud>` shown as text; the audit page with titles and without notes; *Equipo* and *Proceso* still save; keyboard only through `details`, dialog and filters; no horizontal scroll or console errors; the adviser gets «sin permiso».
- [ ] **Step 3: CA-13:** go through the 17 tables of section 4 of the design and write here where each one is seen. With this part, all of them have a place.
- [ ] **Step 4: Independent review (K024, K025)**, with a separate security pass, after recording the evidence here: the full suite and an upgrade from the release in production.
- [ ] **Step 5: Before asking to merge,** compare the migration number with `main` and renumber if it is taken. The owner decides the order with web orders and with the publication for December 8.

## Known limits

- The problems are a fixed list from the diagnosis. Nothing looks for new ones, and fixing the original data does not mark them as resolved.
- Undoing deletes the note, and the audit does not keep it, on purpose.
- The evidence codes of the interviews (such as COT-01) belong to the case file, which is not in the application.
- The interviews show names to management ([TD-03] of the design). The owner can still decide otherwise.
- `prompts` stays empty, as the design says. Its place in the interface is the file in use.

## Evidence (local, 2026-12-03)

Environment: PostgreSQL 17 in disposable containers, Python packages from `requirements.txt`, Node 24. Nothing was checked in production.

| Check | Result |
|---|---|
| Backend, full suite | 720 passed on `f8bebb5` (11 new; 709 before). After the review fix, `test_diagnostico.py` again: 12 passed (1 more) |
| New tests before the code | Failed for the expected reason: 7 of 7 in Task 1 (no columns, permission or route), 4 of 4 in Task 2 (no route) |
| `eslint`, `tsc`, `verificar-out`; `node --test`; `rutas.test.mjs` | Pass; 99 passed (6 new); 8 passed |
| Upgrade from the release in production (`eb7ec82`, version 8) | `python -m app.db.cargar` reaches version 13. The 46 problems stay, all pending, with the 9 interviews and the 22 posts |

**Browser** (Chromium, on that upgraded database, 1366 and 375 px): 98 checks pass, counting both sizes, on the code after the review fix. They cover everything in Task 5, Step 2, plus the focus after a row leaves its filter. No server errors. Not checked: a screen reader, a real phone.

**Different from the plan:** a missing or empty note is reported in `campos`, like the other length errors; a post without a topic shows its code; the singular is «1 pendiente de 1».

### CA-13: where each of the 17 tables is seen

| Table | Where |
|---|---|
| `vendedores` | *Gerencia › Vendedores* |
| `mensajes_whatsapp` | *Bandeja*, «Ver conversación» |
| `hist_pqr` | *PQR*, marked «Histórica» (the new ones live in `pqr`) |
| `empleados`, `responsabilidades`, `empleado_herramientas`, `accesos` | *Gerencia › Equipo*, Personas |
| `areas` | *Gerencia › Equipo*, Áreas |
| `herramientas` | *Gerencia › Equipo*, Herramientas |
| `etapas_proceso`, `etapa_responsables` | *Gerencia › Proceso* |
| `festivos` | *Gerencia › Proveedores y festivos* |
| `proveedores` | *Gerencia › Proveedores y festivos*, and the product form |
| `calidad_datos` | *Gerencia › Diagnóstico*, Problemas de datos |
| `testimonios` | *Gerencia › Diagnóstico*, Entrevistas |
| `hist_publicaciones` | *Marketing*, «Publicaciones de julio a septiembre» |
| `prompts` | Empty, and nothing reads it. Its place is *Preguntas de la IA*, «Instrucciones de la IA», with the file in use |

**Found, not part of this work:** on tablets from 768 to 834 px, *Marketing* measures 847 px and scrolls sideways, because of «Segmentos de clientes». It measures the same in `main`. Offered to the owner as a separate task.

## Review (2026-12-03)

Reviewer: an independent agent session, not an author, read only. Approval APR-TABLAS-01, TASK-TAB-04.

| Commits | General pass | Security pass |
|---|---|---|
| `origin/main...4cfc074` | Approve, one non-blocking finding. It ran the migration from versions 8, 11 and 12 with a table owner that is not a superuser, and the SQL of «Publicar todo lo pendiente» after each one. The 16 titles match their records | No findings |

| Finding | Answer |
|---|---|
| Undoing from an old list deleted a newer note by another person, which is not kept anywhere | Fixed: undoing sends the note that is seen, and answers 409 if it is no longer the stored one. The new test failed before the change |
