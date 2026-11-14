# OrbitFlow-Evo integrated backend development tracker

**Updated:** 2026-11-14. **Status: implementation in progress; NOT release/merge ready.**
The entire owner-approved [architecture](backend-api-architecture.md) and
[plan](backend-implementation-plan.md) remain in scope. This checkpoint does not
complete either delivery, any complete internal milestone, or the acceptance matrix.

## Current coordination snapshot

- Active task: Issue **#170**, branch `codex/issue-170`, isolated worktree `issue-170`.
- Atlas iteration-3 reviewed / published PR #171 head and this revision starting
  HEAD: `97740ac1c6d233b0fdad7ca4c9c179d3bd8f3af9`. The iteration-3 identity
  revision is published, per the supplied review. Only subsequent changes
  in this worktree are uncommitted; Git/PR lifecycle belongs to the controller.
- Existing controller-managed PR: **#171**, as identified by the supplied Atlas
  review. This revision preserves that PR and Issue #170. No GitHub state was
  independently queried and no commit/push/PR/label/merge action was taken.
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
| A | Empty versioned SQLite/Alembic, opt-in inventory adapter, serial-discovery enrichment, explicit current address ownership and sanitized attempt history, local first-admin bootstrap, hashed sessions, CSRF, initial RBAC, transactional audit, admin saved inventory and shared access logging with pre-dispatch availability check and preserved post-commit outcomes | Make SQLite canonical without breaking historical IDs/plans/path APIs; workbook authority/admin atomic writes; groups/device scopes/users/password lifecycle; live inventory job vertical flow; harden auth/availability |
| B | Library-only normalized interface/forwarding/VLAN projection with explicit success/completeness/scope, atomic receipt, overlap ordering and public `bridge_domain_id`; typed admin-only saved device/interface/forwarding/VLAN-object HTTP reads | Durable producer envelopes/collection integration, complete generation/freshness semantics, job/SSE, 1,500-device integration |
| C | Not implemented | MAC/compliance/backup state, scope/policy/evidence keys, protected artifact/resource APIs |
| D | Not implemented | Retain all new r.db including successful exports; registry, replay/checkpoints, eligible cleanup preview/recheck/journal/tombstones, protected dependencies |
| E | Not implemented | Existing guarded planning/draft/approval/manual/predefined adapters; preserve backup/password/digest/save/Unknown gates; no replay |
| F | Dependency constraints, initial schema snapshot/guide, local administration entry point and focused deterministic tests | Full released typed OpenAPI/consumer scenarios, Linux service/TLS, database backup/restore, restart/corruption/logging/concurrency/load/security hardening, owner validation |

## Eight-phase cross-check

- [ ] 1 — Partial: initial schema and opt-in store only; canonical inventory integration remains.
- [ ] 2 — Partial: transactional library projection only; durable producer integration remains.
- [ ] 3 — Unimplemented extended projections, permanent run registry/retention and cleanup.
- [ ] 4 — Partial: auth/admin reads/audit/access foundation; full permission/security/logging contract remains.
- [ ] 5 — Partial: admin saved inventory/detail/interfaces/forwarding/VLAN objects; workbook/groups/drafts/MAC/compliance/backups remain.
- [ ] 6 — Unimplemented durable live jobs, SSE, recovery and explicit export.
- [ ] 7 — Unimplemented guarded configuration HTTP adapters.
- [ ] 8 — Partial dependency/docs work; full deploy/recovery/release hardening remains.

## Test evidence

### Published iteration-3 controller evidence and current return-contract revision

The supplied Atlas iteration-3 review reports a **passing controller deterministic
suite** for published head `97740ac1c6d233b0fdad7ca4c9c179d3bd8f3af9`.
Exact command, count and runtime were not supplied; no independent GitHub
check-run artifacts were reported. This is controller-reported evidence for that
head, not a gate for subsequent uncommitted changes or delivery acceptance.
The failed worker full gate below remains historical evidence for iteration 3.

Current source returns the committed SQLite context rather than a superseded
capture. The resolver raises `SupersededInventoryError` (a `DeviceInventoryError`)
when committed facts or attempt metadata differ from its capture, preventing
capability/report callers from continuing with obsolete or mismatched session
facts. Identity/address history differences alone are allowed. Supersession does
not create a false failed-collection attempt. This fixes the additional Atlas
contract finding; milestone A and all outstanding A–F requirements remain open.

- Worker focused gate: `PYTHONPATH=src python -m pytest -q tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py`:
  **71 passed in 13.69s**, host virtualenv, synthetic/offline.
- Worker affected-workflow gate: `PYTHONPATH=src python -m pytest -q -m 'not scale' tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py tests/test_inventory_refresh.py tests/test_device_reporting.py tests/test_configuration_backup.py tests/test_capability_context.py tests/test_shared_cli.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_manual_configuration.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py`:
  **1,314 passed in 153.49s (2:33)**, no network/device operations.
- Full final-source controller gate is **pending** for the uncommitted revision;
  the published iteration-3 controller pass does not validate these new changes.

### Iteration-2 publication recovery and published iteration-3 identity revision

The supplied Atlas review records owner validation of published head
`50060ed5866df0711e889fd3392a0edbae6acec3`: `PYTHONPATH=src python -m pytest -q`
**3,942 passed, zero failures, in 1028.19 seconds**, plus passing
`git diff --check`. This is independently supplied **operator evidence**, not a
controller rerun or a test of subsequent uncommitted source. The controller's
final gate was not rerun during that one-time publication recovery. Earlier
worker failures below remain historical evidence, not the current published
head's validation status. Functional completion is still absent.

Published iteration-3 identity revision: serial enrichment requires the sole
historical candidate to be the current address owner, with matching vendor and
a strictly newer capture. Historical-only/reassigned/ambiguous/stale paths cannot
reuse an unresolved ID. Verified serial matches update facts independently of
address assignment time; stale/equal facts cannot regress the latest snapshot,
and a delayed success preserves newer failure-attempt metadata. This change does
not make the adapter canonical or complete milestone A.

- Published iteration-3 focused host gate: `PYTHONPATH=src python -m pytest -q tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py`:
  **66 passed in 13.58s**, synthetic/offline only.
- Historical iteration-3 worker full gate: `PYTHONPATH=src python -m pytest -q`:
  **3,924 passed, 25 failed in 1010.80s (16:50)**. All failed IDs are in the
  same orchestration temp-root safety/cascade family: seven codex-runner,
  seventeen controller and one lifecycle test. The guard rejects supplied
  `/tmp/orbitflow-issue-170-codex-0v2owvhu` as Git-contained. No guard, Git marker,
  orchestration code or test was changed. This worker gate **failed**; the owner
  iteration-2 pass does not apply to it. The supplied iteration-3 review now
  reports a subsequent controller pass for published head `97740ac`, as recorded
  above; count/runtime were not supplied.
- Current `git diff --check` and modified-document local file-link checks pass.


### PR #171 iteration-1 revision

- `PYTHONPATH=src python -m pytest -q tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py`:
  **59 passed in 13.56s**, supplied host Python 3.14.4 virtualenv, Linux,
  synthetic/offline only.
- Full final-source command `PYTHONPATH=src python -m pytest -q`:
  **3,917 passed, 25 failed in 1223.86s (20:23)**, no skipped/errors reported.
  Host Python **3.14.4**, Linux WSL2 x86_64, supplied project virtualenv.
  All failures are in `test_orchestration_v2_codex_runner.py` (7),
  `test_orchestration_v2_controller.py` (17), and
  `test_orchestration_v2_lifecycle.py` (1): the controller rejects
  `/tmp/orbitflow-issue-170-codex-6_rkhz7f` as a Git-contained OS temp root;
  downstream expected-lifecycle assertions then fail. This is the same failure
  family documented at the previous worker checkpoint. No guard or Git marker
  was changed. **This worker full gate failed**; controller-safe rerun remains
  required for this revision. Source/tests were unchanged throughout the run.
- `git diff --check` and updated-document local file-link checks pass.
- Added tests prove serial-less to verified-serial identity stability, ambiguous
  history isolation, address replacement failure ownership, late-failure and
  stale-address-capture isolation, rollback of identity/address/attempt writes,
  preserved login/logout outcomes under post-commit file-log failure, and saved
  HTTP normalized/provenance/authoritative-empty/failed-attempt contracts.
- Foundation OpenAPI regenerated from actual response models; snapshot equality
  passes. No dependency installation or device/Teleport operation occurred.

Atlas's supplied iteration-1 review reports that the **controller full gate
passed for the prior checkpoint**. Exact controller count/runtime/artifacts were
not supplied here; that statement is not a final-source gate for this revision.
The worker failure evidence below is historical and distinct from that report
and the supplied iteration-2 owner pass above.

### Earlier checkpoint (historical worker evidence)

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
  code/test or unrelated marker was changed. **That earlier worker full gate did not pass.**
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
For this uncommitted return-contract revision of **PR #171**, the controller must run its full test gate using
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

Atlas must keep PR #171 open and mark Issue #170 with the
remaining requirements and use its `codex-revise` flow to resume this exact branch
and PR. Run the supplied controller only through its normal lifecycle; do not
create another feature Issue/branch/PR. Atlas must audit the whole matrix and
provide operator validations before asking the owner for final merge approval.
