# Inbox: purchases confirmed by WhatsApp (TASK-BANDEJA-COMPRA-01)

**Type:** FEATURE · **Status:** IN_REVIEW · **Playbook:** K082 · **Base:** `afd3912`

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
