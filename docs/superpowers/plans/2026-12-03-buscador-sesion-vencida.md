# TASK-BUSCADOR-01: keep the form when the session expires during the customer search

**Type:** BUGFIX · **Status:** DONE, accepted by Karina Vargas Rios on 2026-12-03 in the conversation, after local verification by the independent reviewer; merged into `main` in PR 45 (`c1db166`), not deployed · **Addresses:** non-blocking note 2 of the [PQR review](2026-12-03-pqr.md#independent-review-k024-k025) · **Base:** `claude/pqr` at `394d132`; merge after it

**Root cause.** `BuscadorCliente` passed every error to `useManejarError`, which answers a 401 with `router.push("/login/…")`. That unmounts the form, and `useAvisoSinGuardar` covers only link clicks and page unload.

**Change.** On a 401 the search shows «Su sesión venció. Inicie sesión en otra pestaña y vuelva a enviar.» under the field, with `role="alert"` and linked to the field with `aria-describedby`, and removes old results. Typing again clears it and repeats the search. Other errors still go to `useManejarError`, which does not change. `errorAlGuardar` moved from `app/pqr/formulario.tsx` to `components/recurso.ts`, so *Registrar pedido*, PQR and the search share one text.

**Known limit.** After signing in again, the person must edit the search text to repeat the search.

## Approval (GOV-AUTH-004) and waiver (GOV-EXC-001)

```yaml
id: APR-BUSCADOR-01
approver: "Karina Vargas Rios"   # in the conversation: «Yes, approve»
granted_at: "2026-12-03"
expires_at: "2026-12-10T23:59:59-05:00"
scope: [TASK-BUSCADOR-01]
conditions: >
  Branch claude/reverent-shtern-946d2c from claude/pqr 394d132: buscador-cliente.tsx, recurso.ts, pqr/formulario.tsx,
  pqr/detalle.tsx, cotizar/page.tsx, frontend/out and this file. npm ci, the checks below, and a browser test on a local API
  with a disposable database and synthetic data. No push, pull request, merge or deployment.
---
id: WVR-BUSCADOR-01
rule_ids: [QA-STRAT-007]
scope: [TASK-BUSCADOR-01]
justification: "The node --test suite does not render React components; a permanent test needs a new dependency. A browser run that fails before and passes after replaces it."
risk_accepted: "No automated test stops this defect from coming back."
approver: "Karina Vargas Rios"
granted_at: "2026-12-03"
expires_at: "2026-12-31"   # extended from 2026-12-10 by the approver on 2026-12-03, with APR-LOGIN-01
review_at: "2026-12-31"
```

## Evidence (local, 2026-12-03)

PostgreSQL 17 in a disposable container, the API with the role `carsystem_api`, Node 24, Chromium (Playwright, outside the repository). The session is expired in the database, so the 401 comes from the API. Nothing was checked on staging or production.

| Run | What | Result |
|---|---|---|
| RUN-2026-12-03-09 | Browser script on the build of `394d132` | 12 checks fail: on both screens, at 1366 and 375 px, it goes to `/login/`, loses the text and shows no message |
| RUN-2026-12-03-10 | Same script on the new build | 60 of 60 pass, after the correction the review asked for (56 of 56 before it, without the check of the link to the field) |
| RUN-2026-12-03-11 | `eslint`, `tsc`, `node --test tests/*.test.mjs`, `npm run build`, `npm run verificar-out`, `rutas.test.mjs` | All pass (40 and 8 tests) |

The script, on each screen and width: types the message or description; simulates a 500 and a 403 in the search (toast as before, no session message); gets results, expires the session and searches again; signs in from another tab, searches, chooses the customer, and saves, first with the session expired again and then signed in. It also checks horizontal scroll and console errors. Saving in the PQR case dialog («Ver») with an expired session was checked separately and keeps the text.

**Corrected in the script before these runs:** the expiry update broke a database constraint, the check for leaving the page read the URL too late and then counted the page's own URL, and the login limit (10 per minute) stopped one run. None was an application error.

## Definition of Done (K014)

| Item | Status |
|---|---|
| Acceptance criteria, root cause, checks and build (U1, U5) | MET: runs 09 to 11 |
| Linked to its finding (U2) | MET: see the header |
| Reviewed and verified by another session (U3, U4) | MET: see the independent review |
| Nothing lost, no suppressions, no secrets or personal data (U6 to U8) | MET: run 10 covers search, selection, saving and other errors |
| Documentation (U9) | NOT_APPLICABLE: `interface-spec.md` needs no change; the message follows its rule of linking errors with `aria-describedby` |
| Registers and limits (U10, U11) | MET: this file |
| Regression test | WAIVED: WVR-BUSCADOR-01 |

## Independent review (K024, K025)

A separate agent session, read only, approved `c254c90` and then its correction `10369bc`, with a security pass without findings. It rebuilt the interface from the source (identical to the committed `out`), ran the checks of RUN-11 and the browser script (60 of 60), and wrote its own script: the first version failed 6 checks on `394d132`, and the final one passes 48 of 48, including late answers, two 401 in a row and a network failure.

- Corrected after the first review: the message was not linked to the field, and this file said `main` instead of `origin/main`.
- Open, non-blocking: the known limit above, and WVR-BUSCADOR-01, which needs a renewal or a permanent test by 2026-12-31.
- Not verified: CI, staging, production, other browsers and a real screen reader.

## Found outside this task (not fixed)

Fixed later in [TASK-LOGIN-01](2026-12-03-bucle-ingreso.md).

With an expired session, any page that calls `router.push("/login/…")` enters an endless loop between `/login/` and that page (seen in run 09). `ProveedorSesion` keeps the old user after a 401, and `app/login/page.tsx` sends anyone with a user back. Both files are the same on `origin/main` (`8faeaf4`).
