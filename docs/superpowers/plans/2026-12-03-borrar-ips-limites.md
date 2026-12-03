# TASK-LIMITE-02: delete expired rate-limit rows (main only)

**Type:** BUGFIX with a security review · **Priority:** P2 · **Status:** IN_REVIEW · **Requirement:** SR-10

**Root cause.** `LimitadorPG.permitir` deletes expired rows only for the key it checks. The IP address of a visitor who never returns stays in `eventos_limite` for ever (personal data, Ley 1581).

**Change.** The follow-up loop deletes rows of every prefix older than `HORAS_EVENTOS` = 25 hours, every 10 minutes, also without Make. The limits do not change (`login:` 60 s; `olvide:`, `restablecer:`, `contrasena:` and `sol:` 600 s). No migration.

- **Why 25 hours.** The same age as TASK-LIMITE-01 on `feat/pedido-web`, whose daily order limit counts 24 hours, so production does not change again when web ordering arrives.
- **Cost.** The index starts with `clave`, so the job scans the table, which holds about 25 hours of rows after the first run.
- **Locks.** The job waits 500 ms at most for a locked row and tries again in the next run. A deadlock that fails one visitor's request is very unlikely, not impossible.
- **First run after deployment.** It permanently deletes every row older than 25 hours. Backups made before keep them.
- **Web ordering.** `feat/pedido-web` has its own `pedidos.borrar_eventos_vencidos` and a `limpiar` with two deletions. When it merges main, keep one function for these rows (this one) and both deletions in `limpiar`.

## Approval (GOV-AUTH-004, GOV-AUTH-007)

```yaml
id: APR-LIMITE-02
approver: "Karina Vargas Rios"   # in the conversation
granted_at: "2026-12-03T09:25:58-05:00"
expires_at: "2026-12-10T23:59:59-05:00"
scope:
  - TASK-LIMITE-02
conditions: >
  Branch fix/borrar-ips-limites from origin/main 13b4084: the cleanup job, its tests, data-model.md, threat-model.md and this
  file. Push and one pull request to main. No merge, deployment or migration.
```

## Evidence (local, PostgreSQL 17, Python 3.12)

| Run | Command | Result |
|---|---|---|
| RUN-2026-12-03-06, new tests on the old code | `python -m pytest -q tests/test_multiproceso.py` | 8 failed, 17 passed |
| RUN-2026-12-03-07, same command with the fix | same | 25 passed |
| RUN-2026-12-03-08, whole suite with the fix | `python -m pytest -q` | 509 passed |

Not verified: behaviour on staging or production.
