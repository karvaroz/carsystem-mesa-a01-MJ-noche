# Sellers and WhatsApp Conversations Implementation Plan (TASK-TAB-01)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Management can activate and deactivate sellers, change the seller of a confirmed purchase, and read a request's WhatsApp conversation, all from the app.

**Architecture:** The seller endpoints already exist in `app/api/agente.py`; this plan tightens one and adds one read endpoint beside them. The inbox API gains two fields. The frontend gains one page and two dialogs, built from existing components. No migration and no new dependency.

**Tech Stack:** FastAPI, psycopg 3, PostgreSQL 17, Next.js static export, TypeScript, pytest, `node --test`.

**Spec:** [DESIGN-TABLAS-01](../../design/DESIGN-TABLAS-01.md), sections 4, 5.1, 7, 8 and 9 (CA-01, CA-02, CA-03, CA-14). Parts 2 to 4 of the spec get their own plans once v9 is in `main`.

## Global Constraints

- Implementation starts only when the owner has completed APR-TABLAS-01 (spec, section 14). It does not authorize merging, Terraform or deploying.
- No schema change: `VERSION` stays 8 and nothing in `db/` changes.
- The seller list, seller changes and the conversation are for `gerencia` only. The API checks it: 401 without a session, 403 for `asesor`.
- The conversation response never contains `wa_id` and is refused once the request is closed (`ganada` or `perdida`).
- The seller changes only when `estado_conversacion` is `compra_confirmada`, and only to an active seller.
- UI copy is Spanish, with «usted», and exactly as written here. Customer text is rendered by React, never as HTML (SR-12).
- Read the relevant guide in `frontend/node_modules/next/dist/docs/` before writing frontend code (`frontend/AGENTS.md`).
- Every frontend change needs `frontend/out` rebuilt; CI compares its fingerprint.

## Review Focus

1. The purchase closes while management has the dialog open: the API answers 409 and the inbox shows that message. Pinned in Task 1.
2. The chosen seller is deactivated after the dialog loads: 409, and the seller does not change. Pinned in Task 1.
3. A conversation longer than 200 messages: the newest 200, oldest first. Pinned in Task 2.
4. Several messages saved in the same second: they keep the order they were saved in. Pinned in Task 2.
5. Deactivating the only active seller: the warning names the consequence before confirming. Pinned in Task 3.

## Files

| File | Change |
|---|---|
| `app/api/agente.py` | Stricter `reasignar`; new `conversacion` |
| `app/api/solicitudes.py` | `bandeja` returns `vendedor_id` and `tiene_conversacion` |
| `tests/test_vendedores.py` | New: API tests for this plan |
| `frontend/lib/vendedores.ts`, `frontend/tests/vendedores.test.mjs` | New: types and pure helpers, with tests |
| `frontend/lib/api.ts` | Two fields on `SolicitudBandeja` |
| `frontend/app/gerencia/vendedores/page.tsx` | New page |
| `frontend/components/dialogo-vendedor.tsx`, `frontend/components/dialogo-conversacion.tsx` | New dialogs. `bandeja/page.tsx` is already long, so they live outside it |
| `frontend/app/bandeja/page.tsx` | Two buttons and the two dialogs |
| `frontend/components/encabezado.tsx` | Grouped Gerencia menu |
| `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml` | The new route |
| `frontend/out/` | Rebuilt |
| `docs/design/{api-contract,interface-spec}.md`, `docs/security/threat-model.md`, `docs/make-agente.md` | Updated in Task 5 |

`feat/pedido-web` also edits the `bandeja` query. Keep the query edit to the two added columns, so whichever branch merges second has a small conflict.

## Setup (once)

A dedicated test database, so other sessions' test runs do not collide:

```bash
docker run -d --name carsystem-vendedores-pruebas -e POSTGRES_PASSWORD=pruebas -e POSTGRES_DB=carsystem_pruebas -p 127.0.0.1:54371:5432 postgres:17
```

Run backend tests from the worktree root with the main checkout's virtual environment:

```bash
TEST_DATABASE_URL=postgresql://postgres:pruebas@127.0.0.1:54371/carsystem_pruebas ../../../.venv/bin/python -m pytest -q
```

Expected before any change: everything passes. If not, stop and report it. Then install the locked frontend packages with `npm ci` in `frontend/`.

## Parallel assignments (AI-ORCH-001)

The owner chose parallel agents (2026-12-03). Tasks that edit the same file stay with one agent (AI-ORCH-002): Tasks 1 and 2 share `agente.py`, and Task 4 uses the types of Task 3 and rebuilds the same `frontend/out`.

| Agent | Work | May change only | Done when |
|---|---|---|---|
| A, backend | Tasks 1 and 2 | `app/api/agente.py`, `app/api/solicitudes.py`, `tests/test_vendedores.py` | Full `pytest -q` passes |
| B, frontend | Tasks 3 and 4 | The `frontend/` files in the table above, `frontend/out/`, `rutas.js`, `ci.yml` | Every command of Task 3, Step 7 passes |
| C, documents | Task 5, Step 1 | `api-contract.md`, `interface-spec.md`, `threat-model.md`, `make-agente.md` | Each statement matches this plan's interfaces |
| Orchestrator | Commits, Task 5, Steps 2, 3 and 5 | This plan; commits each agent's files | Browser check and full run recorded |
| D, reviewer | Task 5, Step 4, after the others | Nothing: read only | Outcome recorded, with a separate security pass |

- A, B and C start together, under APR-TABLAS-01 and TASK-TAB-01, in this worktree. The interfaces in Tasks 1 to 3 are the contract between them, so none waits for another.
- They do not run `git add`, `git commit` or `git stash`: the orchestrator makes the commits listed in each task.
- An agent that needs a file outside its list, or finds the contract wrong, stops and reports instead of changing it (AI-ORCH-003, AI-ORCH-004). After two failed attempts at the same step, it also stops and reports.
- Each ends with the files changed, the commands run with their results, and open risks (AI-CONDUCT-003).
- The reviewer's requested changes go back to the agent that wrote the code.

---

### Task 1: Change the seller only when it makes sense

**Files:**
- Modify: `app/api/agente.py` (`reasignar`), `app/api/solicitudes.py` (`bandeja`)
- Test: `tests/test_vendedores.py` (create)

**Interfaces:**
- Produces: `PATCH /api/solicitudes/{sid}/vendedor` with `{vendedor_id}` → `{id, vendedor_id}`. Order of checks and messages:
  - 404 «Solicitud no encontrada.» (unchanged)
  - 409 «Esta solicitud ya está cerrada.»
  - 409 «El cliente todavía no confirma la compra. El vendedor se asigna en ese momento.»
  - 422 «Vendedor no encontrado.» (unchanged)
  - 409 «Ese vendedor está inactivo. Elija otro.»
- Produces: each `GET /api/bandeja` row adds `vendedor_id: int | null` and `tiene_conversacion: 0 | 1`. `tiene_conversacion` is 1 only for an open request with at least one row in `mensajes_whatsapp`.
- Produces, for Task 2: the helper `comprar(api, **kw) -> dict` in `tests/test_vendedores.py`.

- [ ] **Step 1: Write the failing tests**

`cfg_agente` and `api` are fixtures of `tests/test_agente_api.py`; importing them makes pytest find them here.

```python
from app.db.conexion import conectar
from tests.conftest import entrar
from tests.test_agente_api import H, api, cfg_agente, cotizacion, mensaje, salida  # noqa: F401 (fixtures)


def comprar(api, **kw) -> dict:
    """Cotización con la compra confirmada por WhatsApp. Le toca a Ana, la primera en turno."""
    cot = cotizacion(api, **kw)
    mensaje(api, cot["codigo"])
    api.post(f"/api/agente/compra/{cot['codigo']}/preparar", headers=H)
    assert api.post(f"/api/agente/compra/{cot['codigo']}/confirmar", headers=H, json={}).json()["ok"] is True
    return cot


def en_bandeja(api, sid, estado="abiertas") -> dict:
    return next(s for s in api.get("/api/bandeja", params={"estado": estado}).json() if s["id"] == sid)


def test_gerencia_cambia_el_vendedor_de_una_compra_confirmada(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    ana, beto = api.get("/api/vendedores").json()
    assert en_bandeja(api, cot["id"])["vendedor_id"] == ana["id"]
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto["id"]})
    assert r.status_code == 200 and r.json() == {"id": cot["id"], "vendedor_id": beto["id"]}
    fila = en_bandeja(api, cot["id"])
    assert (fila["vendedor"], fila["vendedor_id"]) == ("Beto Vendedor", beto["id"])


def test_sin_compra_confirmada_no_se_cambia_el_vendedor(api):
    cot, h = cotizacion(api), entrar(api, "gerente1")
    mensaje(api, cot["codigo"])
    v = api.get("/api/vendedores").json()[0]["id"]
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": v})
    assert r.status_code == 409 and "todavía no confirma" in r.json()["error"]["mensaje"]
    assert en_bandeja(api, cot["id"])["vendedor_id"] is None


def test_una_solicitud_cerrada_no_cambia_de_vendedor(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    assert api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"}).status_code == 201
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto})
    assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]


def test_no_se_asigna_un_vendedor_inactivo(api):
    cot, h = comprar(api), entrar(api, "gerente1")
    beto = api.get("/api/vendedores").json()[1]["id"]
    assert api.patch(f"/api/vendedores/{beto}", headers=h, json={"activo": False}).status_code == 200
    r = api.patch(f"/api/solicitudes/{cot['id']}/vendedor", headers=h, json={"vendedor_id": beto})
    assert r.status_code == 409 and "inactivo" in r.json()["error"]["mensaje"]
    assert en_bandeja(api, cot["id"])["vendedor"] == "Ana Vendedora"


def test_solo_gerencia_administra_vendedores(api):
    cot = comprar(api)
    rutas = [("GET", "/api/vendedores", None), ("PATCH", "/api/vendedores/1", {"activo": False}),
             ("PATCH", f"/api/solicitudes/{cot['id']}/vendedor", {"vendedor_id": 1})]
    for metodo, ruta, cuerpo in rutas:
        assert api.request(metodo, ruta, json=cuerpo).status_code == 401, ruta
    h = entrar(api, "asesor1")
    for metodo, ruta, cuerpo in rutas:
        assert api.request(metodo, ruta, headers=h, json=cuerpo).status_code == 403, ruta


def test_la_bandeja_dice_si_hay_conversacion(api):
    con, sin = comprar(api), cotizacion(api, correo="otro@example.com")
    h = entrar(api, "gerente1")
    assert en_bandeja(api, con["id"])["tiene_conversacion"] == 1
    assert en_bandeja(api, sin["id"])["tiene_conversacion"] == 0
    api.post(f"/api/solicitudes/{con['id']}/cierre", headers=h, json={"resultado": "ganada"})
    assert en_bandeja(api, con["id"], "cerradas")["tiene_conversacion"] == 0
```

- [ ] **Step 2: Run them and see them fail**

Run `pytest tests/test_vendedores.py -q` with the setup command's environment. Expected: five fail, with `KeyError: 'vendedor_id'`, `KeyError: 'tiene_conversacion'` or 200 where 409 is expected. `test_solo_gerencia_administra_vendedores` already passes: it pins existing behaviour. Without a session the API answers 401 before it looks at the CSRF token (`app/auth/seguridad.py`).

- [ ] **Step 3: Implement `reasignar` and the two `bandeja` columns**

- `reasignar`: the existing locked query also selects `s.estado` and `w.estado AS conversacion`. Apply the checks in the order listed above, inside the same transaction. Read the seller with `SELECT activo … FOR SHARE`, so it cannot be deactivated halfway.
- `bandeja`: add `w.vendedor_id` and an `EXISTS` on `mensajes_whatsapp` that is false for `ganada` and `perdida`. Change nothing else in the query.

- [ ] **Step 4: Run the new tests and the neighbours**

Run: `pytest tests/test_vendedores.py tests/test_agente_api.py tests/test_contrato.py tests/test_flujo.py -q`. Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app/api/agente.py app/api/solicitudes.py tests/test_vendedores.py
git commit -m "Change the seller only on confirmed, open purchases"
```

---

### Task 2: Read the WhatsApp conversation

**Files:**
- Modify: `app/api/agente.py` (add `conversacion` to the `gestion` router)
- Test: `tests/test_vendedores.py`

**Interfaces:**
- Consumes: `comprar` from Task 1.
- Produces: `GET /api/solicitudes/{sid}/conversacion`, `gerencia` →
  `{resumen: str | null, objeciones: str | null, mensajes: [{id: int, rol: "cliente" | "agente", texto: str, corregido: 0 | 1, creado_en: str}]}`.
  - `corregido` is `requiere_revision`. `resumen` and `objeciones` are `resumen_ia` and `objeciones_ia`.
  - At most 200 messages: the newest, returned oldest first, ordered by `mensaje_id`.
  - 404 «Solicitud no encontrada.»; 409 «Esta solicitud ya está cerrada: su conversación no se muestra.»
  - An open request without messages returns `mensajes: []`.

- [ ] **Step 1: Write the failing tests**

```python
def test_gerencia_lee_la_conversacion_en_orden_y_sin_el_numero(api, cfg_agente):
    cot = cotizacion(api)
    mensaje(api, f"Hola {cot['codigo']} <script>alert(1)</script>")
    salida(api, cot["codigo"], "Te lo dejo en $1.234")  # monto inventado: el sistema lo corrige
    mensaje(api, "Gracias")
    entrar(api, "gerente1")
    r = api.get(f"/api/solicitudes/{cot['id']}/conversacion")
    assert r.status_code == 200 and "573001112233" not in r.text and "wa_id" not in r.text
    d = r.json()
    assert set(d) == {"resumen", "objeciones", "mensajes"}
    assert [(m["rol"], m["corregido"]) for m in d["mensajes"]] == [("cliente", 0), ("agente", 1), ("cliente", 0)]
    assert d["mensajes"][0]["texto"].endswith("<script>alert(1)</script>")  # texto tal cual; lo escapa la interfaz
    assert set(d["mensajes"][0]) == {"id", "rol", "texto", "corregido", "creado_en"}


def test_la_conversacion_trae_los_200_mensajes_mas_recientes(api, cfg_agente):
    cot = cotizacion(api)
    conn = conectar(cfg_agente)
    conn.executemany("INSERT INTO mensajes_whatsapp (solicitud_id, wa_id, rol, texto, creado_en) VALUES (?, '573001112233', 'cliente', ?, ?)",
                     [(cot["id"], f"m{i}", "2026-12-03T15:00:00Z") for i in range(205)])  # todos en el mismo segundo
    conn.close()
    entrar(api, "gerente1")
    textos = [m["texto"] for m in api.get(f"/api/solicitudes/{cot['id']}/conversacion").json()["mensajes"]]
    assert textos == [f"m{i}" for i in range(5, 205)]


def test_la_conversacion_solo_se_ve_abierta_y_por_gerencia(api):
    cot, sin = comprar(api), cotizacion(api, correo="otro@example.com")
    ruta = f"/api/solicitudes/{cot['id']}/conversacion"
    assert api.get(ruta).status_code == 401
    entrar(api, "asesor1")
    assert api.get(ruta).status_code == 403
    h = entrar(api, "gerente1")
    assert api.get(f"/api/solicitudes/{sin['id']}/conversacion").json()["mensajes"] == []
    assert api.get("/api/solicitudes/999999/conversacion").status_code == 404
    api.post(f"/api/solicitudes/{cot['id']}/cierre", headers=h, json={"resultado": "ganada"})
    r = api.get(ruta)
    assert r.status_code == 409 and "cerrada" in r.json()["error"]["mensaje"]
```

- [ ] **Step 2: Run them and see them fail**

Run: `pytest tests/test_vendedores.py -q -k conversacion`. Expected: the three new tests fail because the route does not exist.

- [ ] **Step 3: Implement `conversacion(sid: int, conn=Depends(obtener_conn), u=Depends(gerencia)) -> dict`**

Read only, without a transaction. Select the columns by name, never `SELECT *`.

- [ ] **Step 4: Run the full backend suite**

Run: `pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app/api/agente.py tests/test_vendedores.py
git commit -m "Let management read a request's WhatsApp conversation"
```

---

### Task 3: Sellers page and grouped menu

**Files:**
- Create: `frontend/lib/vendedores.ts`, `frontend/tests/vendedores.test.mjs`, `frontend/app/gerencia/vendedores/page.tsx`
- Modify: `frontend/components/encabezado.tsx`, `infra/modules/frontend/rutas.js`, `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: `GET /api/vendedores` → `[{id, nombre, correo, activo, ultima_asignacion}]`; `PATCH /api/vendedores/{id}` with `{activo: boolean}`.
- Produces, in `frontend/lib/vendedores.ts`:
  - `type Vendedor = { id: number; nombre: string; correo: string; activo: number; ultima_asignacion: string | null }`
  - `avisoDesactivar(lista: Vendedor[], id: number): string`
  - `paraAsignar(lista: Vendedor[], actual: number | null): Vendedor[]`: the active ones except the current seller

- [ ] **Step 1: Write the failing tests** in `frontend/tests/vendedores.test.mjs`

```js
import test from "node:test"
import assert from "node:assert/strict"

const { avisoDesactivar, paraAsignar } = await import("../lib/vendedores.ts")
const v = (id, activo) => ({ id, nombre: `V${id}`, correo: `v${id}@example.com`, activo, ultima_asignacion: null })

test("al desactivar uno de varios, las compras van a los demás", () => {
  assert.equal(avisoDesactivar([v(1, 1), v(2, 1), v(3, 0)], 1), "Las compras nuevas por WhatsApp irán a los demás vendedores activos. Las que ya tiene no cambian.")
})
test("al desactivar el único activo, avisa que el agente no podrá confirmar", () => {
  assert.equal(avisoDesactivar([v(1, 1), v(2, 0)], 1), "Es el único vendedor activo. El agente no podrá confirmar compras por WhatsApp hasta que active a alguien.")
})
test("para asignar se ofrecen los activos, sin el actual", () => {
  assert.deepEqual(paraAsignar([v(1, 1), v(2, 1), v(3, 0)], 1).map((x) => x.id), [2])
  assert.deepEqual(paraAsignar([v(1, 1), v(2, 1)], null).map((x) => x.id), [1, 2])
})
```

- [ ] **Step 2: Run and see them fail**

Run in `frontend/`: `node --test tests/vendedores.test.mjs`. Expected: fails, `lib/vendedores.ts` does not exist.

- [ ] **Step 3: Implement the helpers** and rerun. Expected: 3 pass.

- [ ] **Step 4: Build the page** `/gerencia/vendedores/`, following `gerencia/usuarios/page.tsx` (`Pagina`, `useRecurso`, `TablaDatos`, `useConfirmar`)

  - Breadcrumb «Gerencia › Vendedores». Description: «Reciben por turnos las compras que los clientes confirman por WhatsApp.»
  - Columns: Vendedor (name, email below), Última asignación (`fecha()` or «Sin asignaciones»), Estado (`Insignia` «Activo» or «Inactivo»), Acción.
  - **Desactivar** opens `useConfirmar`: title «Desactivar a {nombre}», text `avisoDesactivar(...)`, button «Desactivar», `peligro: true`. **Activar** acts at once. Success: «{nombre} ya no recibe compras.» and «{nombre} vuelve a recibir compras.» Both reload the list.
  - Loading, error with retry and no-permission states as in that page. Empty: `EstadoVacio` with «No hay vendedores cargados» and «Se toman de la configuración al arrancar la aplicación.»
  - Each button has an `aria-label` with the seller's name.

- [ ] **Step 5: Group the Gerencia menu** in `encabezado.tsx`

Replace the flat `GERENCIA` list with groups. Each has a `DropdownMenuLabel`, with a separator between groups; `enGerencia` checks every link in every group. Links and labels that exist today keep their text and address.

| Group | Links, in order |
|---|---|
| Resultados | Resultados, Indicadores, Marketing |
| Ventas | Precios y reglas, Clientes, Cartera RFM, Campañas, **Vendedores** (`/gerencia/vendedores/`) |
| Sistema | Preguntas de la IA, Usuarios, Auditoría |

- [ ] **Step 6: Register the route**

Add `"/gerencia/vendedores"` to `PAGINAS` in `rutas.js` and `/gerencia/vendedores/` to the route loop of «Arranque real» in `ci.yml`.

- [ ] **Step 7: Verify**

Run in `frontend/`: `npx eslint . && npx tsc --noEmit && node --test tests/*.test.mjs && npm run build && npm run verificar-out && node --test ../infra/modules/frontend/rutas.test.mjs`. Expected: every command passes.

- [ ] **Step 8: Commit**

```bash
git add frontend infra/modules/frontend/rutas.js .github/workflows/ci.yml
git commit -m "Add the sellers page and group the management menu"
```

---

### Task 4: Inbox dialogs

**Files:**
- Create: `frontend/components/dialogo-vendedor.tsx`, `frontend/components/dialogo-conversacion.tsx`
- Modify: `frontend/lib/api.ts`, `frontend/app/bandeja/page.tsx`

**Interfaces:**
- Consumes: `paraAsignar` and `Vendedor` (Task 3); both endpoints (Tasks 1 and 2); `compraConfirmada` from `lib/bandeja.ts`.
- Produces:
  - `SolicitudBandeja` gains `vendedor_id: number | null` and `tiene_conversacion: number`. Its `vendedor` comment becomes «Vendedor asignado al confirmar la compra por WhatsApp; gerencia puede cambiarlo después».
  - `DialogoVendedor({ s, cerrar, guardado }: { s: SolicitudBandeja; cerrar: () => void; guardado: () => void })`
  - `DialogoConversacion({ s, cerrar }: { s: SolicitudBandeja; cerrar: () => void })`

- [ ] **Step 1: Build `DialogoVendedor`**

  - Title «Cambiar vendedor · #{id}». Description: «Ahora la atiende {vendedor}. La aplicación no le avisa al nuevo vendedor: dígaselo usted.»
  - Loads `/api/vendedores` and offers `paraAsignar(lista, s.vendedor_id)` in a labelled `NativeSelect` whose first option is «Seleccione…». «Cambiar» stays disabled until one is chosen.
  - With none to offer: «No hay otro vendedor activo.» and a link to `/gerencia/vendedores/`.
  - Success: «#{id}: ahora la atiende {nombre}.», then `guardado()`. An API error stays in the dialog with `role="alert"`.

- [ ] **Step 2: Build `DialogoConversacion`**

  - Title «Conversación · #{id}». Description: «{cliente} · WhatsApp».
  - Above the messages, if present: «Resumen de la IA» and «Objeciones».
  - Messages are an ordered list in a scrollable, keyboard-focusable area. Each shows «Cliente» or «Agente», the time (`fecha()`) and the text with `whitespace-pre-wrap break-words`. `corregido` shows an `Insignia` with «Corregido por el sistema».
  - With exactly 200 messages: «Se muestran los 200 mensajes más recientes.» Loading and error with retry as elsewhere. Empty: «Aún no hay mensajes.»

- [ ] **Step 3: Add the buttons to the inbox card footer**, only when `usuario?.rol === "gerencia"`

  - «Ver conversación» if `s.tiene_conversacion`, in both open tabs.
  - «Cambiar vendedor» if `compraConfirmada(s)` and `s.estado === "precio_enviado"`.
  - Both use `variant="outline"`. After changing the seller, reload the inbox.

- [ ] **Step 4: Verify**

Run the same commands as Task 3, Step 7. Expected: every command passes.

- [ ] **Step 5: Commit**

```bash
git add frontend
git commit -m "Change the seller and read the conversation from the inbox"
```

---

### Task 5: Documents, browser check and review

**Files:**
- Modify: `docs/design/api-contract.md`, `docs/design/interface-spec.md`, `docs/security/threat-model.md`, `docs/make-agente.md`, this plan (evidence)

- [ ] **Step 1: Update the documents**

  - `api-contract.md`: the new endpoint, the 409 cases and the two inbox fields.
  - `interface-spec.md`: the Vendedores row, the inbox dialogs and the grouped menu.
  - `make-agente.md`, «Gerencia»: where each action is in the app, and that reassigning needs a confirmed purchase and an active seller.
  - `threat-model.md`: one requirement covering SR-TAB-01 and SR-TAB-05 for this part, with the tests that prove it. Number it SR-26: `feat/pedido-web` already uses SR-22 to SR-25. Check again before committing.

- [ ] **Step 2: Check in the browser**, against a local API with synthetic data, at 375 and 1366 px

| Check | Criterion |
|---|---|
| Deactivate one of two sellers, then the last one: each shows its own warning; reactivate | CA-01 |
| Change the seller of a confirmed purchase; the card shows the new one | CA-02 |
| Read a conversation that contains `<script>`: it shows as text | CA-03, SR-TAB-04 |
| As `asesor`: neither button appears, and `/gerencia/vendedores/` shows the no-permission page | CA-03 |
| Open the Gerencia menu and reach its last link, with the mouse and with the keyboard | Spec, section 4 |
| No horizontal page scroll; no console errors | Spec, section 4 |

- [ ] **Step 3: Run everything once more**

The full backend suite and the Task 3, Step 7 commands. Record the commands and results in this plan under «Evidence».

- [ ] **Step 4: Independent review (K024, K025)**

A reviewer who did not write the code, read only, with a separate security pass: the change exposes customer conversations (CQ-REVIEW-004). Fix blocking comments and have those fixes reviewed again.

- [ ] **Step 5: Commit and remove the test database**

```bash
git add docs
git commit -m "Document sellers and WhatsApp conversations"
docker rm -f carsystem-vendedores-pruebas
```

Opening a PR, merging, `terraform apply` and publishing are separate decisions for the owner. When publishing, Terraform goes **before** the frontend, or the new page answers 404.

## Evidence (local, 2026-12-03)

Environment: PostgreSQL 17 in a disposable container, Python packages from `requirements.txt`, Node 24. Nothing was checked in production.

| Check | Result |
|---|---|
| Backend before the change (`612d616`) | 486 passed |
| Backend after the review fixes, full suite | 499 passed (13 new) |
| New backend tests before the code | Failed for the expected reason: 5 of 6 in Task 1 (the sixth pins existing behaviour) and 3 of 3 in Task 2 |
| `eslint`, `tsc`, `verificar-out` | Pass |
| `node --test tests/*.test.mjs` | 38 passed (3 new) |
| `rutas.test.mjs` | 8 passed |

**Browser** (Chromium, local API, synthetic data, 1366 and 375 px):

| Criterion | Result |
|---|---|
| CA-01 | Passes: each deactivation shows its own warning, also for the last active seller; both were reactivated. The turn rule is covered by `test_gerencia_desactiva_vendedor_y_todo_va_al_otro` |
| CA-02 | Passes: only the confirmed purchase offers the change, and the card shows the new seller. With no other active seller, it says so and links to Vendedores |
| CA-03 | Passes: the conversation opens at the newest message (also after a failed load and «Reintentar»), shows `<script>` as text and hides the number. An adviser sees neither button, and the sellers page refuses them |
| Menu | Passes: the last link is reached with mouse and keyboard |
| Layout | Passes: no horizontal page scroll |
| Console | Only the expected 401 of `/api/auth/yo` before login and the 403 for the adviser |

- The labels «Último turno» and «Sin turnos aún» came after the browser check and were not viewed on screen.
- **Found, not caused by this change:** closing any inbox dialog, old or new, leaves keyboard focus on the page body. Proposed as a separate task.
- **Known limit:** the agent skips a seller whose row is locked. A purchase confirmed at the instant a change to the only active seller is being saved would be told that nobody is available. It was already possible before; it was read in the code, not reproduced.

## Independent review (K024, K025)

Reviewer: a separate agent session, not the author, read only. Reviewed `b127e71`, with a separate security pass. **Outcome: approve**, no blocking comments. Non-blocking, all fixed: the audit could record the wrong previous seller with two changes at once (reproduced), «Sin asignaciones» could mislead, three test gaps, and this section was missing.

Second review, of the fixes (`b127e71..ddb016c`), by the same reviewer. **Outcome: approve**, general and security passes. It confirmed the race is gone and that each new test fails when its protection is removed. Its one non-blocking comment, on the wording of section 15 of the design, is fixed.

**Status:** TASK-TAB-01 is VERIFIED (local). DONE is the owner's decision.
