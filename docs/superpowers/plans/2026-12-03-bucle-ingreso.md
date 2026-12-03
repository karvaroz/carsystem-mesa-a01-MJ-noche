# TASK-LOGIN-01 and TASK-LOGIN-02: the login loop and the redirect after signing in

**Type:** BUGFIX (01) and SECURITY_FIX (02) · **Status:** both VERIFIED locally by the independent reviewer (recorded here by the author); waiting for the owner's acceptance · **Addresses:** the defect found in [TASK-BUSCADOR-01](2026-12-03-buscador-sesion-vencida.md#found-outside-this-task-not-fixed) · **Base:** `main` at `c1db166`

## TASK-LOGIN-01: endless loop

**Root cause.** `ProveedorSesion` loads the user once and nothing cleared it when the API answered 401. `recurso.ts` sent the person to `/login/`, and that page sends anyone with a user back to the page they came from, which got another 401.

**Change.** `ProveedorSesion` offers `olvidar`, which clears the user at once. The two places in `recurso.ts` that redirect on a 401 share `useIrAIngresar`: forget the user, then go to `/login/`. The API does not change.

**Not affected.** Forms that keep what was typed (`errorAlGuardar`, the customer search, the product form) still show their message and do not navigate.

**Known limits** (found in the review, accepted by the owner). A save whose 401 arrives after the person has signed in again leaves them on `/login/` until they reload. A late answer of `/api/auth/yo` can cause one extra bounce. Neither loops nor loses access.

## TASK-LOGIN-02: redirect to another site

**Finding.** The independent review of `4ab60db` found that `/login/?siguiente=…` could send a person to another site, with a session open or right after signing in. It was already in `main`. Severity: Medium. It needs the person to open a crafted link and exposes no token, but it helps a fake login page look legitimate.

**Root cause.** `destino` compared the text of `siguiente` and only rejected `//`. The browser corrects other forms, such as `/\`, a tab or `/.//`, into an address of another host.

**Change.** `lib/ingreso.ts` resolves the address as the browser does and accepts only this site's pages, never `/login`. `app/login/page.tsx` uses it. Anything else goes to the start page of the role.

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
id: APR-LOGIN-02
approver: "Karina Vargas Rios"   # in the conversation: «Yes, include it»
granted_at: "2026-12-03"
expires_at: "2026-12-10T23:59:59-05:00"
scope: [TASK-LOGIN-02]
amends: APR-LOGIN-01
conditions: >
  Same branch and conditions as APR-LOGIN-01, plus lib/ingreso.ts, app/login/page.tsx and tests/ingreso.test.mjs.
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
| RUN-2026-12-03-16 | `node --test tests/ingreso.test.mjs` with the previous logic, then with the fix | 2 of 4 fail; then 4 of 4 pass |
| RUN-2026-12-03-17 | Redirect script, with the other site simulated: 2 valid and 6 dangerous links, with a session and when signing in | Build of `c1db166`: 10 of 16 fail, all reach the other site. New build: 16 of 16 pass |
| RUN-2026-12-03-18 | Runs 13, 14 and 15 again with both fixes | All pass (36, 60 and 1 browser checks; 77 and 8 tests) |

The login script covers: a session that expires before changing page, saving or reloading (one visit to `/login/`, header without a session, and back to the same page after signing in); `/login/` with a valid session, with and without `siguiente`; `siguiente` to another site or to `/login/`; signing out; a page without a session; and a wrong password.

## Definition of Done (K014), both tasks

| Item | Status |
|---|---|
| Acceptance criteria, root cause, checks and build (U1, U5) | MET: runs 12 to 18 |
| Linked to its finding (U2) | MET: see the header and the finding of TASK-LOGIN-02 |
| Reviewed and verified by another session, with a security pass (U3, U4) | MET: see the independent review |
| Nothing lost, no suppressions, no secrets or personal data (U6 to U8) | MET: run 18 |
| Documentation (U9) | NOT_APPLICABLE: no document describes this behaviour differently |
| Registers and limits (U10, U11) | MET: this file |
| Regression test | TASK-LOGIN-01: WAIVED, WVR-LOGIN-01. TASK-LOGIN-02: MET, `tests/ingreso.test.mjs` |
| Vulnerability retested (TASK-LOGIN-02) | MET: run 17 |

## Independent review (K024, K025)

A separate agent session, read only, with a security pass. On `4ab60db` it approved the loop fix in substance and requested changes for the redirect, which became TASK-LOGIN-02. On `39a760b` it **approved both tasks** without blocking comments.

- It rebuilt the interface (194 of 194 files identical to the committed `out`) and repeated the checks and scripts of run 18.
- Its own loop check opened 16 protected pages with an expired session: all 16 looped on `c1db166`; with the fix each makes one visit to `/login/` and returns after signing in.
- It tried `destino` with 6 million random calls and 31 links in the browser: none left the site.
- Open, non-blocking: with a session, a crafted link with an encoded login path (`/%6Cogin/`) shows the login form. It does not loop or leave the site, and it already happened before.
- Not verified: CI, staging, production, other browsers and a real screen reader.
