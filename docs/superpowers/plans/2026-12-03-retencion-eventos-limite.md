# TASK-LIMITE-01: delete expired rate-limit rows of every prefix

**Type:** BUGFIX with a security review · **Priority:** P2 · **Status:** DONE, verified locally by the independent reviewer · **Accepted by:** Karina Vargas Rios, in the conversation, 2026-12-03T02:28:41-05:00 · **Requirements:** SR-10, SR-24, BR-20

**Root cause.** `LimitadorPG.permitir` deletes expired rows only for the key it checks, and `borrar_eventos_vencidos` deleted only the prefix `pedido24h:`. The IP address of a visitor who never returned stayed in `eventos_limite` for ever (personal data, Ley 1581).

**Change.** `pedidos.borrar_eventos_vencidos`, which the follow-up loop already runs every 10 minutes, deletes rows of every prefix older than `HORAS_EVENTOS` = 25 hours. The limits do not change.

| Key | Window |
|---|---|
| `login:` | 60 s |
| `olvide:`, `restablecer:`, `contrasena:`, `sol:`, `ped:` | 600 s |
| `pedido24h:` | 24 h (longest) |

- **No migration.** The index starts with `clave`, so the job scans the table, which holds about 25 hours of rows after the first run.
- **Locks.** The job and `LimitadorPG` can now delete the same rows. The job waits 500 ms at most, less than PostgreSQL's default `deadlock_timeout` of 1 s, and tries again in the next run. This makes a deadlock that fails a visitor's request very unlikely, not impossible: it needs a run longer than about 500 ms (most plausibly the first one), a returning key with two or more rows older than 25 hours, and the opposite lock order. The limits are not affected.
- **First run after deployment.** It permanently deletes every row older than 25 hours. Backups made before keep them.

## Approval (GOV-AUTH-004, GOV-AUTH-007)

```yaml
id: APR-LIMITE-01
approver: "Karina Vargas Rios"   # in the conversation
granted_at: "2026-12-03T01:36:28-05:00"
expires_at: "2026-12-10T23:59:59-05:00"
scope:
  - TASK-LIMITE-01
conditions: >
  Branch fix/retencion-eventos-limite from feat/pedido-web 9e42cd7. Files: app/reglas/pedidos.py,
  app/integraciones/seguimiento.py, tests/test_pedidos.py, tests/test_multiproceso.py, docs/design/data-model.md,
  docs/security/threat-model.md, docs/design/pedido-web.md, docs/design/domain-model.md and this file.
  Local tests with an own PostgreSQL container and local commits. No push, pull request, merge, deployment or migration.
```

## Evidence (local, PostgreSQL 17, Python 3.12)

| Run | Command | Result |
|---|---|---|
| RUN-2026-12-03-01, baseline `9e42cd7` | `python -m pytest -q` | 618 passed |
| RUN-2026-12-03-02, new tests on the old code | `python -m pytest -q tests/test_pedidos.py -k "eventos or 24_horas or afloja or ventana or se_rinde"` | 6 failed, 5 passed |
| RUN-2026-12-03-03, same command with the fix | same | 11 passed |
| RUN-2026-12-03-04, whole suite with the fix | `python -m pytest -q` | 624 passed |
| RUN-2026-12-03-05, whole suite after merging `feat/pedido-web` `3211a22` (merge `8ec358c`) | `python -m pytest -q` | 784 passed |

The project has no `docs/test-runs`, so only the results are kept here. Not verified: behaviour on staging or production.

## Independent review

A separate agent session reviewed `e3ff0ba` with a security pass and reproduced RUN-02 (6 failed, 5 passed) and RUN-03 (11 passed); `tests/test_multiproceso.py`: 24 passed. It did not rerun the whole suite. It requested changes: a stale 24-hour sentence in `data-model.md` (blocking) and an overstated deadlock guarantee (non-blocking). Both are corrected in the next commit, which changes only text.

The same reviewer approved `e3ff0ba` and `6bf881c` with no remaining findings.

After that review, `feat/pedido-web` `3211a22` was merged without conflicts, and the paragraph of `pedido-web.md` that listed this problem as pending was removed. The reviewer has not seen that removal.
