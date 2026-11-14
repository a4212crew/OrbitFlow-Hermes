# OrbitFlow-Evo integrated backend development tracker

**Updated:** 2026-11-14. **Status: implementation in progress; NOT release/merge ready.**
The entire owner-approved [architecture](backend-api-architecture.md) and
[plan](backend-implementation-plan.md) remain in scope. This checkpoint does not
complete either delivery, any complete internal milestone, or the acceptance matrix.

## Current coordination snapshot

- Active task: Issue **#170**, branch `codex/issue-170`, isolated worktree `issue-170`.
- Starting HEAD inspected: `995ec5417cd108391e58a6c7b13c9fd29ad3e1f4`.
  Implementation changes are uncommitted; Git/PR lifecycle belongs to the controller.
- PR number, GitHub task state and Atlas-reviewed head have not been established
  by this invocation. No commit/push/PR/label/merge action was taken.
- Closed Issues #165/#167/#168/#169 are unimplemented predecessors, not evidence
  of delivery. Their worktrees were not touched.
- Host interpreter: `/home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python`.
  All required imports succeeded. No venv creation, package install, package-index
  probe or fresh-install validation was run. Tests use `PYTHONPATH=src` so the
  host environment's main-checkout installation cannot mask this worktree.
- The same Issue/branch/worktree and one controller-owned PR must carry every
  remaining phase, with same-Issue `codex-revise` reviews. Do not merge this checkpoint.

## Internal milestones — all remain in scope

| Milestone | Implemented evidence in this checkpoint | Outstanding requirements |
|---|---|---|
| A | Empty versioned SQLite/Alembic, opt-in inventory adapter, conservative identity, local first-admin bootstrap, hashed sessions, CSRF, initial RBAC, transactional audit, admin saved inventory and shared access logging | Make SQLite canonical without breaking historical IDs/plans/path APIs; workbook authority/admin atomic writes; groups/device scopes/users/password lifecycle; live inventory job vertical flow; harden auth/availability |
| B | Library-only normalized interface/forwarding/VLAN projection with explicit success/completeness/scope, atomic receipt, overlap ordering and public `bridge_domain_id` | Durable producer envelopes/collection integration, saved typed HTTP resources, complete generation/freshness semantics, job/SSE, 1,500-device integration |
| C | Not implemented | MAC/compliance/backup state, scope/policy/evidence keys, protected artifact/resource APIs |
| D | Not implemented | Retain all new r.db including successful exports; registry, replay/checkpoints, eligible cleanup preview/recheck/journal/tombstones, protected dependencies |
| E | Not implemented | Existing guarded planning/draft/approval/manual/predefined adapters; preserve backup/password/digest/save/Unknown gates; no replay |
| F | Dependency constraints, initial schema snapshot/guide, local administration entry point and focused deterministic tests | Full released typed OpenAPI/consumer scenarios, Linux service/TLS, database backup/restore, restart/corruption/logging/concurrency/load/security hardening, owner validation |

## Eight-phase cross-check

- [ ] 1 — Partial: initial schema and opt-in store only; canonical inventory integration remains.
- [ ] 2 — Partial: transactional library projection only; durable producer integration remains.
- [ ] 3 — Unimplemented extended projections, permanent run registry/retention and cleanup.
- [ ] 4 — Partial: auth/admin reads/audit/access foundation; full permission/security/logging contract remains.
- [ ] 5 — Partial: admin saved inventory only; workbook/groups/drafts/other resources remain.
- [ ] 6 — Unimplemented durable live jobs, SSE, recovery and explicit export.
- [ ] 7 — Unimplemented guarded configuration HTTP adapters.
- [ ] 8 — Partial dependency/docs work; full deploy/recovery/release hardening remains.

## Test evidence

- Initial required module import check: **passed** in supplied host `.venv`.
- `PYTHONPATH=src python -m pytest -q tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py`:
  **53 passed in 13.21s**; 16 backend tests plus existing inventory/logging regressions.
- Tests cover empty/independent SQLite, Alembic initialization/schema rejection,
  concurrent inventory writers, physical identity/replacement/unresolved serial,
  failure preservation, real resolver integration with synthetic runner, audit
  rollback, auth/throttle/CSRF/revocation/RBAC, sanitized 401/403/404/422/500
  correlation/access logs, normalized scope/empty/failure/idempotency/overlap
  projection, domain IDs and exact foundation OpenAPI snapshot.
- Full earlier-checkpoint `PYTHONPATH=src python -m pytest -q`: **3,902 passed,
  25 failed in 1162.28s**. All reported failures are controller external-temp
  safety rejection/cascades: inherited temp root is below `/tmp/.git`.
  Rerunning the three affected controller test files with `TMPDIR=/tmp` produced
  **60 passed, 25 failed** because `/tmp` itself has a Git marker. No controller
  code/test or unrelated marker was changed. **The full gate has not passed.**
  The 53-test final affected-code gate passes separately. Operator must provide
  a permitted non-Git temp root and rerun the final full suite.
- TestClient's host HTTPX/Starlette portal stalled in this restricted environment;
  HTTP tests use HTTPX AsyncClient/ASGITransport without TCP or portal threads.
  This is not a package-index or dependency-import blocker.

## Outstanding operator validations

Fresh Linux/Windows installation from requirements is **pending owner validation**;
commands are in the [foundation guide](../operations/api/backend-foundation.md).
No clean install was attempted by Codex. This pending owner test does not prevent
same-Issue implementation or deterministic review. Linux service/TLS, Windows,
Teleport readiness, actual devices, private captures/spools and configuration
operations are unvalidated. Existing Issue #162 owner validations remain pending.
No GUI or production device operations were performed.

## Exact next action

Continue implementation on **Issue #170 / `codex/issue-170` / the same controller PR**.
Before controller publication, the operator must rerun its full test gate using
an external non-Git temp root. `/var/tmp` has no observed Git ancestor, but is
outside this sandbox's writable roots; do not bypass sandbox permissions or
remove `/tmp/.git`. On an operator host where `/var/tmp` is writable, use
`TMPDIR=/var/tmp PYTHONPATH=src python -m pytest -q` from this worktree (then the
normal controller lifecycle with that safe temp environment). This is a pending
operator validation, not a passed gate.

The next source change must complete milestone A's actual vertical path: canonical
inventory integration that preserves historical IDs/plans/public path compatibility,
serialized/atomic/audited workbook target administration and a durable inventory
refresh job using shared execution/transport with no automatic API Excel export.
Then complete B–F and every unchecked phase above; do not replace this scope with
foundation-only acceptance. Extend Alembic with new revisions rather than editing
the initial revision after a deployed database exists.

If the controller publishes this checkpoint, Atlas must mark Issue #170 with the
remaining requirements and use its `codex-revise` flow to resume this exact branch
and PR. Run the supplied controller only through its normal lifecycle; do not
create another feature Issue/branch/PR. Atlas must audit the whole matrix and
provide operator validations before asking the owner for final merge approval.
