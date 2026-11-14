# OrbitFlow-Evo integrated backend development tracker

**Updated:** 2026-11-14. **Status: implementation in progress; NOT release/merge ready.**
The entire owner-approved [architecture](backend-api-architecture.md) and
[plan](backend-implementation-plan.md) remain in scope. This checkpoint does not
complete either delivery, any complete internal milestone, or the acceptance matrix.

## Current coordination snapshot

- Active task: Issue **#170**, branch `codex/issue-170`, isolated worktree `issue-170`.
- Atlas iteration-6 reviewed published head: `e6f8e7a5a60264a5410d62eadaf875fa291f6e70`.
  Workbook/job integration, Alembic 0005 and partial-outcome fixes are published. The supplied review reports a passing
  controller full deterministic gate for that head; exact count/runtime and
  independent check-run artifacts were not supplied. Changes following that
  review are this uncommitted revision, not a completed delivery.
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
| A | Empty versioned SQLite/Alembic, opt-in inventory adapter, serial-discovery enrichment, explicit current address ownership and sanitized attempt history, local first-admin bootstrap, hashed sessions, CSRF, initial RBAC, transactional audit, admin saved inventory, shared access logging, explicit exclusive Linux read-only worker/readiness and durable bounded SSE replay | Make SQLite canonical without breaking historical IDs/plans/path APIs; canonical workbook-to-observation integration/defaults; target deletion/creation of empty workbooks; groups/device scopes/users/password lifecycle; cancellation, complete readiness/health visibility and deployment hardening; harden auth/availability |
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
- [ ] 5 — Partial: admin saved inventory/detail/interfaces/forwarding/VLAN objects and workbook target read/upsert; full CRUD/groups/drafts/MAC/compliance/backups remain.
- [ ] 6 — Partial durable inventory queue, exclusive Linux worker/readiness, durable bounded SSE replay and interrupted-claim reconciliation; cancellation, complete multi-capability jobs and explicit export remain.
- [ ] 7 — Unimplemented guarded configuration HTTP adapters.
- [ ] 8 — Partial dependency/docs work; full deploy/recovery/release hardening remains.

## Test evidence

### Historical return-contract revision, published in iteration 4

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
- The subsequent supplied Atlas iteration-4 review reports the controller gate
  **passed** for published return-contract head `8232ea7f201de829cc3eaee876ed777adb526071`.
  Exact count/runtime/environment were not supplied. This does not validate the
  later workbook/job changes.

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

Continue Issue #170 / `codex/issue-170` / PR #171. Milestone A remains incomplete.
Finish canonical SQLite defaults in inventory refresh/reporting while preserving
explicit legacy JSON paths, historical IDs and approved plan behavior. Complete
workbook CRUD and users/groups/device scopes. Extend the explicit exclusive Linux inventory worker with cancellation and
complete readiness/health/job diagnostics; retain its tested readiness and
restart/SSE behavior. Then complete B–F and every unchecked
phase. Do not accept this partial revision as Delivery 1/2 completion.

The controller must run the final full deterministic suite in its permitted
external non-Git temp environment and record exact count/runtime/environment.
Do not remove Git markers or weaken orchestration safety checks. The supplied
iteration-6 controller pass validates e6f8e7a, not these later source changes. Atlas must continue the same-Issue `codex-revise` flow;
no new Issue, branch, PR or merge is authorized.

## Subsequent workbook/job revision (2026-11-14, implementation partial)

Alembic 0003/0004 add credential-free inventory jobs and workbook publication
journals. Admin authenticated/CSRF-protected target upserts preserve other workbook
content, reject duplicate/invalid IP membership and publish through serialized,
private, atomic staging. Intent is audited before replacement; hash reconciliation
handles lost completion audit without rewriting. Manual concurrent editors are
outside the advisory lock and must be excluded operationally. Filesystem/SQLite
publication is not a single transaction; unknown external edits fail closed.

HTTP refresh acceptance persists only unique workbook IPs. The internal worker
claims durably, rechecks membership, uses shared execution/transport/resolver into
SQLite, retains r.db and does not export Excel. Saved GETs do no network work.
Interrupted claims are marked, never automatically replayed. Completed is batch
termination, not a claim of all-device success. Serving alone does not run jobs.
Synthetic tests exercise the real HTTP-to-queue-to-worker-to-saved-state path,
connection-failure isolation, no export, retained evidence, concurrent workbook
upserts, lost completion audit and mandatory audit rollback. Canonical CLI/report
integration and scopes are still open; this is **not a completed milestone A**.

Revision validation (host `/home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python`,
Python 3.14.4, Linux, `PYTHONPATH=src`, no installs/network/live devices):
- Focused final-source backend/inventory/refresh/logging gate: **105 passed in
  21.22s** (`tests/test_inventory_refresh.py tests/test_backend_foundation.py
  tests/test_device_inventory.py tests/test_logging.py`).
- Broader affected-workflow `-m 'not scale'` gate: **1,318 passed in 185.17s**.
  It used the same thirteen-file selection recorded above. Two subsequent
  mandatory-audit tests and final workbook bounds/HTTP-upsert assertions are
  covered by the focused gate; the broad run began before those edits, so it is
  not represented as an unchanged-final-tree full gate.
- `git diff --check` passes. At that worker checkpoint the full controller gate was pending; Atlas iteration 5 subsequently reports it passed for c560828 (no count/runtime supplied).
- No independent Actions artifact, fresh-install, Windows locking, Teleport,
  deployment or device validation is claimed.

Final unchanged-source affected-workflow gate: **1,320 passed in 175.61s (2:55)**,
using the thirteen-file `-m 'not scale'` command above. This includes the final
HTTP workbook assertions, credential bounds and both mandatory-audit rollback
tests. Source/tests did not change during this run. This is an affected-workflow
gate, not the entire repository suite; the subsequent Atlas iteration-5 review reports a controller pass for c560828; exact count/runtime were not supplied. Updated documentation local link targets and `git diff --check` pass.


## Iteration-5 review response (2026-11-14, partial implementation)

Alembic 0005 adds durable per-device outcome projections and `partial` batch state.
Job GET/POST now include typed outcomes, success/failure counts, run provenance
and fixed safe error categories. Outcomes are committed as shared-runner results
finish; spool provenance commits before collection, retaining discoverable evidence
if later processing fails. A batch with failures cannot report all-success completed.
Workbook errors after replacement return 409 `PUBLICATION_UNKNOWN`, requiring
read-back/journal reconciliation rather than blind credential-write retry. Target
GET now has a typed response; actual OpenAPI is regenerated.

Historical worker evidence for published iteration 5 remains **105 focused** and
**1,320 affected** tests, distinct from its controller-reported passing full gate.
This revision's test evidence is recorded below. No fresh-install, deployment,
Windows, Teleport or device validation occurred.

Historical iteration-5 next action was a same-Issue revision for exclusive
worker ownership/lifecycle/readiness, bounded queue and SSE/cancellation/recovery;
complete canonical CLI compatibility and target CRUD/scopes before B–F. These
review fixes do not finish Milestone A or either delivery. All unchecked phases
and owner validations above remain open; no release/merge readiness is claimed.

Published iteration-6 worker validation: focused host gate **108 passed in 22.14s**
(`test_inventory_refresh`, `test_backend_foundation`, `test_device_inventory`,
`test_logging`). The thirteen-file affected-workflow `-m 'not scale'` gate passed
**1,322 tests in 160.30s**; it began before the final enum/409 schema refinements
and additional migration regression. Those final edits are covered by the focused
gate; the broader result is not described as an unchanged-final-tree gate.
`git diff --check` and affected Markdown local file targets pass. Controller's
full final-source gate was pending at that worker checkpoint; Atlas iteration 6
subsequently reports a pass for published e6f8e7a without exact count/runtime.
All tests were offline/synthetic with the
supplied host virtualenv and `PYTHONPATH=src`.


## Iteration-6 review response (2026-11-14; partial, not merge ready)

Published base is `e6f8e7a5a60264a5410d62eadaf875fa291f6e70`, verified locally.
Atlas reports a full controller pass for that head, without count/runtime or
independent check-run artifacts. The preceding 108-focused/1,322-affected results
are historical worker evidence, not that controller result. The changes described
here are the subsequent uncommitted same-Issue revision.

- Added explicit Linux `worker` command: database-specific exclusive kernel lock,
  startup/interruption reconciliation without replay, SIGTERM drain, per-job local
  Teleport prerequisite and enabled-admin reauthorization. Device work continues
  through shared execution/transport/resolver. HTTP `serve` still never runs jobs.
- Queue bound: 100 queued/running jobs, 1500 addresses/job, 503 `QUEUE_FULL`.
- Added requested/completed/unfinished and collection-state metadata, coherent
  state/outcome snapshot reads and duplicate/invalid callback rejection. Run-level
  failure never converts unfinished work into failed device outcomes.
- Alembic 0006 journals committed job/outcome events transactionally. Admin SSE
  replay is bounded to 1000 events per connection; cursor reconnect and restart
  preserve history without collection. Existing jobs receive migration checkpoints.
- Updated actual OpenAPI, operator/consumer guides, administration manual, README,
  current state, roadmap and November devlog. Linux systemd example is documented,
  not installed or live-validated. No package install or production operation.

Focused worker evidence before the final response-media refinement: **115 passed
in 21.32s**, same four-file backend/inventory/refresh/logging selection, supplied
host Python 3.14.4 and `PYTHONPATH=src`. Final affected-workflow evidence follows.
Controller full final-source gate remains required; no new full pass is claimed.

**Exact next action:** continue on Issue #170 / branch `codex/issue-170` / PR #171.
Complete canonical SQLite CLI/reporting compatibility, workbook CRUD and scoped
users/groups/authorization before claiming Milestone A complete. Add cancellation,
readiness/health visibility and full job diagnostics/service hardening. Then finish
B–F: real independent capability producers/P1–P5; MAC/compliance/protected backups;
central retained every-workflow run registry/replay/export/dependency-safe cleanup;
all guarded configuration HTTP bridges; released OpenAPI/client guide and deployment/
recovery/security/load validation. Inventory-job run paths are not a central run
registry and are not artifact download authorization. Keep all prior unimplemented
phase checkboxes open. First-install, service/TLS, Teleport, live device and native
Windows validations remain pending with the owner. This revision does not satisfy
the complete review, Delivery 1/2 or final acceptance; further same-Issue revision
is required. No new Issue/branch/PR or merge is authorized.


Final focused unchanged-source gate: **116 passed in 21.44s**, covering
`tests/test_inventory_refresh.py tests/test_backend_foundation.py
 tests/test_device_inventory.py tests/test_logging.py` with `PYTHONPATH=src`.
The thirteen-file affected-workflow `-m 'not scale'` run passed **1,330 tests in
153.90s**; that run started before final Linux-only marker, cursor validation,
SIGTERM-before-claim refinements and the additional restart/CLI regression.
Those refinements are covered by the final focused gate. It is not represented as
an unchanged-final-source affected-workflow gate. A final repeat follows.
Worker help, actual OpenAPI snapshot equality, modified Markdown file targets and
`git diff --check` pass. No full repository gate or operator validation is inferred.


Final unchanged-source thirteen-file affected-workflow gate (same explicit command
recorded above, `-m 'not scale'`): **1,331 passed in 152.14s (2:32)**, supplied
host Python 3.14.4 virtualenv, Linux and `PYTHONPATH=src`. This includes the final
worker/cursor/signal refinements and added restart/CLI regression. Source/tests
were unchanged throughout this repeat. Final focused gate: **116 passed in
21.44s**. These are deterministic affected-workflow gates; the controller must
still run its full repository gate. No scale, fresh-install, service, Teleport,
Windows or live-device validation is inferred from this selection.
