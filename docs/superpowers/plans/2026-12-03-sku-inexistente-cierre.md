# TASK-SKU-01: unknown reference in «Venta cruzada» answers 422, not 500

**Type:** BUGFIX · **Priority:** P2 · **Status:** VERIFIED (local), by the independent reviewer; not accepted (DONE), pushed, merged or deployed · **Addresses:** a reviewer's finding on `feat/pedido-web` (typing `ZZ-999` when closing a sale in the inbox) · **Base:** `origin/main` at `c1db166`, branch `claude/quirky-newton-b8fbbb`

**Root cause.** `cotizar` (`app/reglas/precio.py`) used the product row without checking that it exists. `cerrar` is the only caller that passes references straight from the request, so an unknown SKU raised `TypeError: 'NoneType' object is not subscriptable`, which the general handler answers with a 500. The transaction rolled back: nothing was written, before or after this change.

**Change.** `cotizar` raises `ReferenciaInexistente`, and `app/main.py` answers it like `TotalFueraDeRango`: 422, `VALIDACION`, «La referencia ZZ-999 no existe. Revise el SKU.» (the text the price rules already use). The handler now serves both errors and is called `cotizacion_invalida`. `cerrar` and the interface do not change: the inbox already shows the message of the API.

**Acceptance criteria.** Closing as `ganada` with an unknown reference, alone or after a valid one: 422 in the shared format, the message names the reference, and no row changes in `solicitudes`, `solicitud_items`, `cierres`, `movimientos_stock`, `recordatorios` or `auditoria`. The same sale then closes with a valid reference.

## Approval (GOV-AUTH-004)

```yaml
id: APR-SKU-01
approver: "Karina Vargas Rios"   # in the conversation: «Now, from main» and «Approve»
granted_at: "2026-12-03"
expires_at: "2026-12-10T23:59:59-05:00"
scope: [TASK-SKU-01]
conditions: >
  app/reglas/precio.py, app/main.py, tests/test_flujo.py, the cierre row of docs/design/api-contract.md and this file.
  Backend tests on a disposable local PostgreSQL container with synthetic data, local commits, and a read-only review by a
  separate agent with a throwaway worktree in the scratch folder. No push, pull request, merge or deployment.
```

## Other callers of `cotizar` (checked, not changed)

| Caller | Unknown reference | Evidence |
|---|---|---|
| `POST /api/solicitudes` (public form) and `/equipo` (staff) | No failure: `_motivo_bandeja` checks every reference first. 422 «Referencia ZZ-999 no existe.» | Run on `c1db166` |
| Agent, `POST /api/agente/carrito/{codigo}` and `/salida` with the intent `modificar` | No failure: `modificar_carrito` checks the catalogue. 200, `ok: false`, «ZZ-999: no existe en el catálogo.» (`/carrito`) | `/carrito`: run on `c1db166`; `/salida`: the reviewer's run on `f9b8f29` |
| `ver_precio`, `confirmar`, and the agent's `ver_cotizacion`, `preparar_compra` | Cannot happen: they price saved rows, and `solicitud_items.sku` has a foreign key to `productos` | Code and `db/v3/schema.sql` |
| Agent, `alternativas` | Cannot happen: the references come from `productos` | Code |

**Inactive product.** There is no such state: `productos` has no active or inactive column on `main` or on `feat/pedido-web`, and the application never deletes products. Withdrawing a product from sale would be a new feature.

**Product without a row in `existencias`.** `cotizar` joins both tables, so it would also answer «no existe». The application creates both rows together, and the initial data has no such product.

## Evidence (local, 2026-12-03)

PostgreSQL 17 in a disposable container, the API with the role `carsystem_api`, Python 3.12. Nothing was checked in a browser, on staging or in production.

| Run | What | Result |
|---|---|---|
| RUN-2026-12-03-SKU-01 | `pytest tests/test_flujo.py -k referencia_inexistente`, new test on the unchanged code | 1 failed: `TypeError` at `precio.py:106`, called from `cerrar` |
| RUN-2026-12-03-SKU-02 | Same test with the change | 1 passed |
| RUN-2026-12-03-SKU-03 | `pytest -q`, all the backend tests | 666 passed in 11:58 |

**Merging with `feat/pedido-web` (`1728785`).** The code and the test merge without conflicts. Only the `cierre` row of `api-contract.md` conflicts, because both branches change it: keep both texts.

## Definition of Done (K014)

| Item | Status |
|---|---|
| Acceptance criteria, root cause and regression test (U1, BUGFIX) | MET: runs 01 and 02 |
| Linked to its finding (U2) | MET: see the header |
| Reviewed and verified by another session (U3, U4) | MET: see the independent review |
| Tests (U5) | MET: run 03. The backend has no linter or type check in CI, and the interface does not change |
| Nothing lost, no suppressions, no secrets or personal data (U6 to U8) | MET: run 03 and the diff |
| Documentation (U9) | MET: `api-contract.md` |
| Registers and limits (U10, U11) | MET: this file |

## Independent review (K024, K025)

A separate agent session approved `f9b8f29` on 2026-12-03 without blocking comments, with a security pass without findings. In its own disposable container it saw the new test fail on `c1db166` for the stated reason, ran all the backend tests (666 passed), and wrote 19 more cases that compare every table; two had mistakes in the script and passed once corrected. `test_flujo.py` also passed on a simulated merge with `feat/pedido-web` (16 passed).

- Corrected after the review, in this file only: the commit of `feat/pedido-web` in the merge note, and the agent's `/salida` route in the table of callers.
- Open, non-blocking: a product without a row in `existencias` would also get «no existe» (see above). A comment in `db/migraciones/v9.sql` says that products «se desactivan», which does not exist; it was there before and is outside this task.
- Not verified: the message in a browser, CI, staging, production, and whether production has a product without a row in `existencias`.
