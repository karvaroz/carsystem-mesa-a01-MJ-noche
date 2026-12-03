# TASK-LOGIN-01: stop the endless loop between the login page and the app

**Type:** BUGFIX with a security review · **Status:** IN_REVIEW · **Addresses:** the defect found in [TASK-BUSCADOR-01](2026-12-03-buscador-sesion-vencida.md#found-outside-this-task-not-fixed) · **Base:** `main` at `c1db166`

**Root cause.** `ProveedorSesion` loads the user once and nothing cleared it when the API answered 401. `recurso.ts` sent the person to `/login/`, and that page sends anyone with a user back to the page they came from, which got another 401.

**Change.** `ProveedorSesion` offers `olvidar`, which clears the user at once. The two places in `recurso.ts` that redirect on a 401 share `useIrAIngresar`: forget the user, then go to `/login/`. The login page, its protection against redirects to other sites, and the API do not change.

**Not affected.** Forms that keep what was typed (`errorAlGuardar`, the customer search, the product form) still show their message and do not navigate.

## Approval (GOV-AUTH-004) and waiver (GOV-EXC-001)

```yaml
id: APR-LOGIN-01
approver: "Karina Vargas Rios"   # in the conversation: «Yes, approve»
granted_at: "2026-12-03"
expires_at: "2026-12-10T23:59:59-05:00"
scope: [TASK-LOGIN-01]
conditions: >
  Branch fix/bucle-ingreso from origin/main c1db166: sesion.tsx, recurso.ts, frontend/out, this file, and the status and waiver
  in 2026-12-03-buscador-sesion-vencida.md. The checks below, with a local API, a disposable database and synthetic data.
  Push, one pull request to main, and its merge once the review and CI pass; main may be merged in and frontend/out rebuilt,
  but a conflict in source code stops the merge. No deployment.
---
id: WVR-LOGIN-01
rule_ids: [QA-STRAT-007]
scope: [TASK-LOGIN-01]
justification: "The node --test suite does not render React components; a permanent test needs a new dependency. A browser run that fails before and passes after replaces it."
risk_accepted: "No automated test stops this defect from coming back."
approver: "Karina Vargas Rios"
granted_at: "2026-12-03"
expires_at: "2026-12-31"
review_at: "2026-12-31"
```

## Evidence (local, 2026-12-03)

PostgreSQL 17 in a disposable container, the API with the role `carsystem_api`, Node 24, Chromium (Playwright, outside the repository). The session is expired in the database, so the 401 comes from the API. Nothing was checked on staging or production.

| Run | What | Result |
|---|---|---|
| RUN-2026-12-03-12 | Login script on the build of `c1db166` | 3 checks fail. Changing page: 38 and 54 visits to `/login/` in 2.5 s, as adviser and management. Saving a new password: sent back without being able to sign in |
| RUN-2026-12-03-13 | Same script on the new build | 36 of 36 pass |
| RUN-2026-12-03-14 | Scripts of TASK-BUSCADOR-01 (order and PQR forms, PQR case dialog) on the new build | 60 of 60 and 1 of 1 pass |
| RUN-2026-12-03-15 | `eslint`, `tsc`, `node --test tests/*.test.mjs`, `npm run build`, `npm run verificar-out`, `rutas.test.mjs` | All pass (73 and 8 tests) |

The login script covers: a session that expires before changing page, saving or reloading (one visit to `/login/`, header without a session, and back to the same page after signing in); `/login/` with a valid session, with and without `siguiente`; `siguiente` to another site or to `/login/`; signing out; a page without a session; and a wrong password.

## Definition of Done (K014)

| Item | Status |
|---|---|
| Acceptance criteria, root cause, checks and build (U1, U5) | MET: runs 12 to 15 |
| Linked to its finding (U2) | MET: see the header |
| Reviewed and verified by another session, with a security pass (U3, U4) | NOT_MET: pending |
| Nothing lost, no suppressions, no secrets or personal data (U6 to U8) | MET: runs 13 and 14 |
| Documentation (U9) | NOT_APPLICABLE: no document describes this behaviour differently |
| Registers and limits (U10, U11) | MET: this file |
| Regression test | WAIVED: WVR-LOGIN-01 |
