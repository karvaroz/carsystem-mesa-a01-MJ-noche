# Inbox: purchases confirmed by WhatsApp (TASK-BANDEJA-COMPRA-01)

**Type:** FEATURE · **Status:** VERIFIED (local); DONE is the owner's decision · **Playbook:** K082 · **Base:** `afd3912`

**Problem.** `GET /api/bandeja` returns `codigo`, `estado_conversacion` and `vendedor`, but the page did not show them. A purchase confirmed by WhatsApp looked like any other «Precio enviado». The Make guide ([steps 8 and 9](../../make-paso-a-paso.md)) sends the team to the inbox when the seller's email fails, so the purchase and its seller must be visible there.

**Solution (frontend only; API, permissions and business rules unchanged).**
- Badge «Compra confirmada por WhatsApp» (`Insignia`) on the card, in both open tabs.
- Quote code and assigned seller on the card, whenever they exist.
- «Por cerrar» lists confirmed purchases first and keeps the API order within each group. The «Por cerrar» indicator says how many there are.
- Search also matches the seller's name.

**Alternative rejected.** Sorting in the API: it changes backend behaviour, which is out of scope.

**Known limit.** The API returns at most 100 open requests, and those without urgency come last. With more than 100 open, a confirmed purchase could be missing from the page. Fixing it needs a separate backend change.

## Acceptance criteria and evidence

| Criterion | Evidence (local, 2026-12-02) |
|---|---|
| Only `compra_confirmada` gets the badge | `frontend/tests/bandeja.test.mjs`; browser |
| Confirmed purchases first, rest in API order | `frontend/tests/bandeja.test.mjs`; browser |
| Code and seller visible; search finds the seller | Browser |
| API fields | Existing `test_bandeja_muestra_compra_por_whatsapp` |

- **Before:** with stubs that keep the old behaviour, 3 of the 4 new tests fail (the fourth checks that the order does not change without confirmed purchases).
- **After:** `node --test tests/*.test.mjs` 26 of 26; `npx eslint .`, `npx tsc --noEmit`, `npm run build` and `npm run verificar-out` pass; `python -m pytest -q` 358 passed on a disposable PostgreSQL 17.
- **Browser (Chrome, local API, synthetic data):** a purchase confirmed through the agent endpoints was the newest of 4 open requests and appeared first, with badge, code and seller. At a card width of 358 px the header does not overflow; not checked on a real phone.

## Independent review and verification (K024, K025)

Reviewer: a separate agent session, not the author, read-only. Reviewed `d66c87b` on 2026-12-02. **Outcome: approve**, no blocking comments. No separate security pass: no CQ-REVIEW-004 area is touched.

- It reproduced the failing run on `afd3912` with its own stub (3 of 4 fail). It reran the frontend checks (pass) and 78 backend tests (`test_agente_api`, `test_contrato`, `test_flujo`; pass). A fresh build matched the committed `out/`. It did not repeat the browser check.
- Non-blocking: (1) the comment on `vendedor` in `api.ts` was inaccurate: corrected in the next commit. (2) The tests cover the helpers, not the JSX: the repository has no component tests. (3) The 100-request limit above deserves a backend follow-up.

## Approval (GOV-AUTH-004)

Granted by the owner in the conversation («Yes, approve»). It does not authorize merging or deploying.

```yaml
id: APR-BANDEJA-COMPRA-01
approver: "Karina Vargas Rios"
granted_at: "2026-12-02T23:18:23-05:00"  # clock read just after the approval
expires_at: "2026-12-09T23:59:59-05:00"
scope:
  - TASK-BANDEJA-COMPRA-01
conditions: "Frontend inbox page, its type, helper and tests, rebuilt frontend/out, and the docs named in the request. Independent review. Commit, push and open a PR; no merge, no deploy."
```

Amended by the owner in the conversation («Yes, update it») to add one file:

```yaml
id: APR-BANDEJA-COMPRA-02
amends: APR-BANDEJA-COMPRA-01
approver: "Karina Vargas Rios"
granted_at: "2026-12-02T23:39:56-05:00"  # clock read just after the approval
expires_at: "2026-12-09T23:59:59-05:00"
scope:
  - TASK-BANDEJA-COMPRA-01
conditions: "Adds the outdated inbox line of docs/make-paso-a-paso.md («Si falla el correo al vendedor»). Everything else as in APR-BANDEJA-COMPRA-01."
```
