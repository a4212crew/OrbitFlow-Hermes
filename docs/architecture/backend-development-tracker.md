# OrbitFlow-Hermes integrated backend development tracker

**Updated:** 2026-11-16. **Status: IMPLEMENTATION COMPLETE — PR REVIEW READY (local Atlas revision; publication/owner gates pending).**
The entire owner-approved [architecture](backend-api-architecture.md) and
[plan](backend-implementation-plan.md) were checked against the completed source,
[acceptance matrix/report](issue-170-pr-readiness.md) and frozen executable gates.
Historical incomplete checkpoints below are preserved; the final closure section
supersedes their next-task instructions. No GitHub Issue/PR lifecycle action is taken.

## Historical published coordination snapshot (iteration7)

- Active task: Issue **#170**, branch `codex/issue-170`, isolated worktree `issue-170`.
- Atlas iteration-7 reviewed published head: `e777c84c0ed2929839ef862aa57f7334f15306d2`,
  also verified as this revision's local HEAD. Exclusive Linux worker, local
  Teleport prerequisites, bounded queue and Alembic 0006 job events are committed
  at that head. The supplied review reports the controller full deterministic
  gate passed; exact count/runtime and independent check-run artifacts were not
  supplied. Changes described in the latest revision section below are uncommitted.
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

## Final implementation/acceptance matrix — 2026-11-15

The complete per-requirement matrix, source/test evidence, risks and recommended PR
title/description are in the [PR-readiness report](issue-170-pr-readiness.md).

| Milestone | Implemented and deterministically validated | External gate |
|---|---|---|
| A | Canonical identity/workbook/scopes/accounts/session/password APIs; replacement/external-edit/audit security | Owner first install/Windows/ACL |
| B | Durable independent core producers and P1–P5/resources/jobs/SSE/cancel/replay | Owner vendor/lab qualification |
| C | Duplicate-preserving full/exact/VLAN MAC, version/evidence compliance, verified backup success/failure attempts and protected downloads | Owner device/data qualification |
| D | Universal applicable retention/catalog/filter/size/adoption/replay, scoped exports, protected owner roots/artifacts/recovery and safe selected cleanup | Owner disk/archive/retention operations |
| E | Original guarded drafts/plans/review/predefined/manual and signed v1 APIs; password/digest/backup/save/Unknown/no-replay | Owner explicit lab execution acceptance |
| F | Typed secured OpenAPI/consumer guide, bounded admission/body/SSE/queue, readiness, safe diagnostics, deployment examples and coordinated private restore | Owner TLS/proxy/Teleport/service/DR drill |

- [x] Phase1 persistent database/identity/target authority and compatibility.
- [x] Phase2 normalized independent scoped projection and generations.
- [x] Phase3 MAC/compliance/backup/history/retention/cleanup.
- [x] Phase4 secure API/authentication/RBAC/audit/diagnostics.
- [x] Phase5 complete implemented resource/action contracts.
- [x] Phase6 durable jobs/SSE/idempotency/cancellation/exports/recovery.
- [x] Phase7 protected existing planning/approval/manual/predefined services.
- [x] Phase8 executable hardening/backup/restore/docs and frozen acceptance checks.

These checks mean implementation/executable acceptance is complete. They do not
claim owner host/live validation, release, merge, publishing or production support
beyond the documented existing vendor contracts. All older incomplete matrices are
historical development checkpoints, not outstanding duplicate implementations.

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

Continue Issue #170 / `codex/issue-170` / PR #171 using the coverage matrix below.
Finish canonical SQLite defaults and historical identity compatibility, scoped
accounts/groups/permissions, and operator-resolvable workbook conflicts. Complete
worker service/readiness/health/cancellation, then remaining capability producers,
extended resources, run registry/retention/cleanup and guarded configuration HTTP
adapters. Finish hardening and public contracts across all eight phases. No
milestone or delivery is fully accepted. This revision is **INCOMPLETE / CONTINUE
SAME ISSUE**, not a request for final Atlas acceptance review.

Run the final full repository gate only against the complete final source and
record exact count/runtime/environment through the controller. Controller-owned
publication of an intermediate checkpoint is not completion. Do not alter Git
markers, orchestration safety, branches, Issues or PR lifecycle. First-install,
Windows, service/TLS, Teleport and lab/live validation remain owner-controlled.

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


## Iteration-7 review response / full-scope coverage audit (2026-11-14)

**INCOMPLETE / CONTINUE SAME ISSUE.** This invocation implements review fixes and
additional workbook administration. It does not implement the complete approved
program. No final acceptance review or merge readiness is requested. The published
worker base is e777c84; the supplied controller pass belongs to that committed
base, not these uncommitted changes. No exact controller runtime/count is inferred.

Concrete corrections:
- `backend/events.py` plus the HTTP route now replay and tail committed progress,
  page at 1000 records, offload database reads, send heartbeats, reauthorize on
  each page/poll and close on disconnect, terminal drain, auth loss or bounded
  connection lifetime. Cursor must be zero or an event of the selected job;
  global ID gaps are valid. Terminal-commit/read races drain the terminal event.
- Job callback requires `requested[position-1] == management_ip`; duplicate
  outcomes fail closed. Refresh now preserves explicit requested address order,
  so strict validation agrees with durable spool positions even for reversed
  workbook selection. Job GET uses a coherent read snapshot without reserving
  the SQLite writer lock. Wrong associations create no invented device failure.
- Workbook administration now creates its first file, lists empty membership,
  deletes targets including the last row, journals/audits intent and preserves
  other sheets. Lost completion audit reconciles first creation without secret
  resubmission. Unknown external changes remain fail-closed for operator review;
  no conflict-resolution override has been implemented.
- Local `tsh status` and key/cert checks remain **prerequisite readiness only**.
  They prove neither Teleport identity authorization nor device reachability.
  Actual shared transport failures remain per-target outcomes. Full service
  lifecycle/health/readiness visibility remains unimplemented; do not equate
  these source changes or mocked readiness tests with live validation.

### Requirement → source → tests → documentation matrix

Every row remains partial or absent. Existing source/test evidence below is not
acceptance of omitted subrequirements. Paths are repository-relative; the
[foundation guide](../operations/api/backend-foundation.md) documents only
implemented contracts. The architecture and implementation plan above continue
to define the entire scope.

| Phase / milestones | Actual source evidence | Deterministic evidence | Documentation / exhaustive outstanding implementation |
|---|---|---|---|
| 1 / A | `backend/database.py`, Alembic 0001–0006, `inventory/sqlite_store.py`, `backend/workbook.py`, `inventory_refresh.py` | `test_backend_foundation.py`, `test_device_inventory.py`, `test_inventory_refresh.py`, `test_backend_workbook.py`: empty DB, identity, failure preservation, injected refresh store, workbook create/list/upsert/delete/empty, journal recovery and external conflict rejection | Foundation guide + CURRENT_STATE. **Missing:** canonical SQLite defaults throughout CLI/reporting, historical device-ID/path/plan compatibility integration without backfill, sanitized target registry reconciliation, identity-conflict administration; operator-selected external workbook conflict recovery. No silent JSON import authorized. |
| 2 / B | `backend/projection.py`, `backend/schemas.py`: normalized library-only interfaces/forwarding/VLAN objects and `bridge_domain_id` | Foundation projection tests cover success/failure/scope/empty/receipt/overlap in isolation; existing vendor fixtures are not collection-to-projection integration | Foundation guide. **Missing:** durable producer envelopes for all core capabilities, independently successful capability publication from real shared collections, authenticated collection jobs, generation/overlap/freshness recovery integrated with retained runs, exact QinQ/EVC/VSI/ALL/NONE end-to-end regression and bounded 1500-device integration. |
| 3 / C | Existing MAC/compliance/backup capability services remain CLI/Python; no extended backend state/API adapters | Existing capability tests protect prior behavior; no extended backend scope/policy/artifact tests yet | Approved design remains target. **Missing:** MAC full/exact/VLAN-scoped saved state; policy/version/evidence-keyed compliance with unable-to-assess; protected backup metadata/artifact authorization and safe downloads; unsupported-family HTTP behavior and corresponding collection jobs/tests. |
| 3 / D | `result_spool.py` existing bounded r.db/manifest + legacy JSONL recovery; inventory API runs retain r.db | Existing spool/recovery tests; inventory job retained-r.db/no-export tests only | Foundation explicitly states no central run service. **Missing:** permanent default retention for every new CLI/workflow run including successful exports, central registry/checkpoints/status/history, crash-safe projection replay and explicit report export, admin selection/confirmation/preview/recheck/delete journal/tombstones, lease/dependency/protected-evidence/path safeguards and old CLI recovery integration. |
| 4 / A,F | `backend/security.py`, `api.py`: local bootstrap, hashed sessions, CSRF, admin-only resources, transactional audit, access/exception/auth logging | Foundation auth/throttle/CSRF/RBAC/error/log/audit tests | Foundation/admin manual/logging contract. **Missing:** accounts/password lifecycle HTTP, roles/permissions and group/device-scope administration, minimum-privilege per-route/artifact authorization, complete rate/availability controls, correlated exception/job/projection diagnostics and mandatory protected audit hardening across all new workflows. |
| 5 / A,B,C,E | Typed saved device detail/interfaces/forwarding/VLAN-object routes, workbook target CRUD | Foundation saved-GET/no-network/schema tests; workbook HTTP create/delete/CSRF tests | Actual foundation OpenAPI + consumer/admin guides. **Missing:** fully typed paginated device list and all scoped saved resources, account/group admin APIs, drafts/plans APIs, MAC/compliance/backups, artifact access and complete independently usable client scenarios/vendor limitations. Saved GETs must remain connection-free. |
| 6 / A,B,D,F | `jobs.py`, `worker.py`, `events.py`: durable bounded inventory queue, exclusive Linux claim/recovery, local prerequisites, live SSE, progressive strict outcomes, retained run/no export | Inventory job integration tests in both address orders; wrong-position/duplicate/unfinished/restart tests; `test_backend_events.py` live/reconnect/1501-event paging/backpressure/disconnect/auth/terminal race tests | Foundation live-SSE contract. **Missing:** cancellation, multi-capability jobs/scope reauthorization, service/worker health/readiness lifecycle and recoverable deployment, durable diagnostic correlation, explicit export jobs, broad crash/restart/corruption/load/security validation. No global SSE connection admission or full stream-error diagnostics yet. |
| 7 / E | Existing protected configuration application services unchanged; **no HTTP integration** | Existing manual/configuration/approval tests are regressions only, not HTTP acceptance | Approved plan remains target. **Missing:** draft/version/input/planning/approval/manual/predefined-template HTTP adapters using existing shared services, explicit execution intent/device permissions, digest/password/backup/confirm/verify/save/Unknown gates, protected audit and no unsafe replay/retry, operator-validation gates and synthetic HTTP security/recovery tests. No configuration commands issued during development. |
| 8 / F | Runtime/dev requirements; initialize/bootstrap/serve/worker/OpenAPI CLI; unreleased OpenAPI snapshot and illustrative systemd guidance | Existing focused security/CLI/schema regressions; no final full-source delivery gate | README, ROADMAP, CURRENT_STATE, foundation/admin/consumer docs. **Missing:** deployable Linux service/TLS/proxy configuration and lifecycle, SQLite backup/restore/migration/recovery procedures and tests, disk/log availability/retention policy, production logging failure hardening, complete typed released OpenAPI and GUI client package, Linux/Windows regression and complete final-source full gate. Owner fresh-install/Windows/Teleport/service/lab/live checks remain PENDING. No GUI scope. |

This matrix includes all A–F / Phases 1–8, and the cross-cutting invariants:
workbook-only credential authority and shared precedence; no secret persistence,
raw output/log leakage, runtime LLM configuration, production changes, or automatic
configuration replay; shared per-device execution and bounded spool consumption;
legacy Python/CLI/vendor/transport behavior; no automatic API Excel export; no
saved GET network activity. Comprehensive security/concurrency/recovery and final
repository tests remain required for the complete implementation, not inferred
from the targeted regressions below.

### Current worker validation

Supplied host Python 3.14.4 at `/home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python`;
required imports passed; `PYTHONPATH=src`; no install, index probe, new venv,
production device, Teleport login or Windows/service validation.
- Earlier affected selection: **581 passed in 11.41s** (workbook/events/foundation/
  refresh/device-access), before later reverse-order regression and conflict test.
- Subsequent seven-file affected selection: **619 passed in 22.84s**, before final
  external-editor regression test; not claimed as final-tree acceptance.
- Live-SSE tests retain real database offloading. An explicit timer in the async
  test scenarios works around this sandbox's thread-to-selector wakeup stall;
  no device or journal mock replaces HTTP integration. This is not evidence of
  deployed proxy/socket behavior. Initial pre-timer test attempts stalled; the
  earlier schema test failed until the actual OpenAPI snapshot was regenerated.
- Final affected-workflow evidence is appended after execution below. Full scope
  is incomplete, so no final complete-delivery/full-repository pass is claimed.


Final unchanged executable-source affected-workflow gate:

```bash
PYTHONPATH=src python -m pytest -q -m 'not scale' tests/test_backend_workbook.py tests/test_backend_events.py tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py tests/test_inventory_refresh.py tests/test_device_reporting.py tests/test_configuration_backup.py tests/test_capability_context.py tests/test_shared_cli.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_manual_configuration.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py
```

**1,342 passed in 153.67s (2:33)**. This includes the final external-editor
conflict, reverse-request-order, wrong-position and live-stream tests. Executable
source and tests did not change during this run. Documentation was updated while
tests ran. `git diff --check`, modified Markdown local file targets and the new
coverage-matrix anchor pass. This selection excludes scale and is not the full
repository/controller gate or full-delivery acceptance. All matrix gaps and owner
validations remain pending; retain the same Issue/branch/PR for continuation.


## Owner-requested recovery checkpoint (2026-11-14)

**INCOMPLETE / CONTINUE SAME ISSUE.** Preserved all existing uncommitted work.
Verified HEAD `e777c84c0ed2929839ef862aa57f7334f15306d2`. Retrieved complete
Issue #170 body and comments through approved read-only `gh issue view` access.
Reviewed approved architecture, implementation plan, logging contract, tracker,
current state and API index. Prior 1,342-test evidence is historical, not acceptance.
Host interpreter `/home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python` imports
all required dependencies. No installation or environment replacement.

New implementation: optional actor-scoped `Idempotency-Key` inventory POST,
Alembic 0007 digest-only permanent receipts committed with queue/audit/events.
Identical ordered-target retries recover the original job, including after restart,
terminal state, full queue or workbook removal. Different selection/order returns
409 `IDEMPOTENCY_CONFLICT`; omitted keys preserve independent submissions.
Authentication/admin/CSRF checks still apply. No collection replay. Cancellation
remains outstanding; idempotency does not solve cancellation/configuration replay.

| Requirement increment | Source | Automated evidence | Documentation |
|---|---|---|---|
| Phase 6 / A,F submission recovery (partial) | `backend/jobs.py`, `backend/api.py`, Alembic `0007_submission_keys` | `test_backend_submissions.py`: concurrent requests yield one job/event/audit; actor isolation, ordered-target conflict, invalid keys, audit rollback, restart/deleted membership, full queue/terminal receipt, 0006 migration, HTTP auth/CSRF/409 | Foundation guide, administration manual, actual OpenAPI |

Focused final-source gate: **138 passed in 22.91s**, supplied host Python 3.14.4:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_submissions.py tests/test_backend_foundation.py tests/test_backend_workbook.py tests/test_backend_events.py tests/test_inventory_refresh.py tests/test_device_inventory.py tests/test_logging.py
```

The exhaustive A–F / Phase 1–8 matrix above remains authoritative; only inventory
submission idempotency is removed from missing items. All other requirements
remain open: canonical inventory/historical compatibility; target/identity conflict
administration; users/groups/device scopes; core/extended capability producers,
projections and jobs; retained every-workflow runs, registry/replay/export/protected
cleanup; guarded planning/configuration HTTP; cancellation, health/readiness,
diagnostics, availability, deployment/TLS/backup/restore, final client/security/
recovery/load validation. Owner first-install, Windows, Teleport, service and
live-device checks remain PENDING. No full repository/controller gate is claimed.
Controller use was prohibited; no Git/GitHub mutation or production operation.

**Exact next action:** continue same worktree/Issue #170, preserving every
uncommitted file. Read this checkpoint and exhaustive matrix; finish canonical
SQLite inventory across CLI/reporting with historical identity/path/plan tests,
then scoped user/group administration and cooperative cancellation, then real
collection producers and remaining B–F. After full implementation run the full
final-source suite directly; leave controller/owner acceptance pending until
permitted. Do not commit/push/create PR or claim PR readiness.


Final unchanged executable-source affected-workflow gate: **1,353 passed in
169.81s (2:49)**, Linux host Python 3.14.4, supplied virtualenv, `PYTHONPATH=src`:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m 'not scale' tests/test_backend_submissions.py tests/test_backend_workbook.py tests/test_backend_events.py tests/test_backend_foundation.py tests/test_device_inventory.py tests/test_logging.py tests/test_inventory_refresh.py tests/test_device_reporting.py tests/test_configuration_backup.py tests/test_capability_context.py tests/test_shared_cli.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_manual_configuration.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py
```

This includes actual OpenAPI snapshot equality. `git diff --check` and modified
Markdown local file targets pass. Source/tests remained unchanged throughout this
run; documentation was updated during it. This is an affected sixteen-file gate,
not the full repository, scale, controller or complete-delivery gate. All other
matrix gaps and owner validations above remain open. **INCOMPLETE / CONTINUE SAME
ISSUE; NOT PR READY.**


## Canonical inventory / scope / core producer continuation (2026-11-14)

**INCOMPLETE / CONTINUE SAME ISSUE.** Original Issue body retrieved read-only;
all prior uncommitted SSE/workbook/idempotency work preserved. No controller,
Git/GitHub mutation, dependency install, production service or live-device access.
Host interpreter/dependency imports rechecked successfully. HEAD remains e777c84.

### Completed increments and exact evidence boundaries

| Acceptance area | Executable increment | Tests | Documentation |
|---|---|---|---|
| A / Phase 1 canonical defaults | Shared `inventory/factory.py` selector; default application SQLite across refresh/report/MAC/compliance/backup/planning/manual/predefined execution CLI and new console profiles. Explicit JSON paths/profiles remain legacy compatibility. Fresh unique vendor/serial adopts only historical ID; no old facts/address import; ambiguity/conflict fails closed. Offline planning does not migrate/connect. Unpooled CLI connections close per operation. Runtime application state ignored by Git. | `test_canonical_inventory.py` real CLI -> resolver -> SQLite -> saved HTTP, reporting -> real resolver/store, concurrent serial writes, empty initialization/failure no backfill, unique/ambiguous/conflicting/missing/vendor-mismatch identity, explicit JSON and offline no mutation. `test_configuration_plans.py` existing approved plan/digest/authority survives fresh canonical ID reuse. | README, default paths in affected manuals/API docs, foundation Python contract, CURRENT_STATE, ROADMAP |
| A,F / Phases 4–6 scopes | Alembic 0008; `backend/authorization.py`; audited account create/update/password reset/disable/role, atomic last-admin protection/session revocation; device groups with explicit user/device grants; typed paginated device list; scoped saved reads, operator job submission/status/SSE and worker per-connection scope recheck; admin-only workbook/system; administrative run_path hidden for operators. | `test_backend_authorization.py` HTTP auth/CSRF/escalation/mixed-scope denial, dynamic grant revocation, physical replacement/current ownership, concurrent last-admin demotion, audit rollback, session invalidation, pre-connection worker denial without a false inventory failure. Existing SSE/security/queue regressions. | Updated actual OpenAPI, foundation permissions/errors/examples, admin manual, API index |
| B / Phase 2 durable real producers (partial) | `backend/producers.py` and `reporting.py`: versioned normalized capability envelopes committed per-device in shared r.db; independent interfaces/forwarding/VLAN-object success/failure; full-scope authoritative empty; projection after complete collection and before Excel; idempotent bounded offline replay from retained evidence; successful runs with envelopes retained. Existing JSON/legacy report records are not backfilled. | `test_backend_producers.py` actual report workflow with real resolver/store, normalized capability fixtures: P1/P2 empty/failure, repeated receipts/no networking, Excel failure preserves projection/evidence, nested QinQ/named VSI/ALL/NONE and credential redaction. Capability services are synthetic fixtures; not live vendor validation or complete B acceptance. | Foundation producer/replay contract, README, CURRENT_STATE/ROADMAP |

Files changed this continuation (in addition to preserved prior work):
- `.gitignore`; `backend/api.py`, `database.py`, `jobs.py`, new `authorization.py`,
  `producers.py`, Alembic `0008_device_groups.py`.
- `inventory/__init__.py`, `sqlite_store.py`, new `factory.py`; `inventory_refresh.py`,
  `reporting.py`, `mac_lookup.py`, `vlan_compliance.py`, `configuration_backup.py`,
  `environment.py`; configuration `cli.py`, `execution.py`, `execution_cli.py`,
  `manual.py`, `v2/cli.py`, `v2/observation.py`; four device workflow scripts.
- New `test_canonical_inventory.py`, `test_backend_authorization.py`,
  `test_backend_producers.py`; updated `test_inventory_refresh.py`,
  `test_configuration_plans.py`, `test_backend_foundation.py`,
  `test_manual_configuration.py` (scan application SQLite bytes as well as r.db;
  no secret assertions removed).
- README, CURRENT_STATE, ROADMAP, tracker/devlog, foundation/index/OpenAPI,
  backend admin manual, affected workflow/default-path manuals and existing
  supported MAC/manual/configuration execution API references.

### Validation so far

- Canonical initial gate after adapting deliberate defaults: **249 passed in
  14.14s** (canonical/device inventory/refresh/plans/backend foundation/console).
- Scope integration gate: **206 passed in 16.58s** (authorization/foundation/
  events/submissions/canonical/refresh/console), before final producer work.
- Initial broad affected gate: **1420 passed / 12 failed in 159.46s**. All twelve
  failures were existing manual secret scanners reading application SQLite as
  UTF-8 text. The scanner now scans all bytes, including application DB/WAL/SHM,
  preserving every secret assertion. This failed gate is not claimed as passing.
- Producer/scope/canonical/foundation/manual focused gate: **254 passed in 19.95s**,
  after scanner correction. Command:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_producers.py tests/test_canonical_inventory.py tests/test_backend_authorization.py tests/test_backend_foundation.py tests/test_manual_configuration.py -k 'not scale'
```

### Remaining mandatory acceptance (all on this same Issue)

- **A:** sanitized target registry/identity-conflict administration; operator-selected
  external workbook conflict reconciliation. Existing explicit JSON/profile mode
  deliberately keeps legacy store semantics; it does not publish to an unrelated
  SQLite database. No silent migration/backfill. Broader historical-path/capacity/
  Windows acceptance remains pending; do not call all A accepted.
- **B:** authenticated durable core collection jobs (current queue remains inventory
  only), exact-scope producer requests and full vendor/family fixture integration,
  independent scope/freshness recovery with central run checkpoints, bounded
  1500-device producer integration. Projection P1–P5 library tests are not proof
  of every producer contract. Report replay supports explicit new envelopes only.
- **C:** MAC/compliance/backup projection/jobs/saved APIs, policy/evidence identity,
  unable-to-assess, unsupported-family behavior, protected metadata/artifact access.
- **D:** universal retained new r.db for all workflows/exports (only core reports
  with envelopes now add success retention); central registry/history/status,
  projection replay/checkpoints/export APIs; admin preview/confirmation/recheck/
  journal/tombstone cleanup with leases/dependencies/protected evidence/path safety.
  Existing low-level explicit cleanup remains possible and is not that service.
- **E:** guarded HTTP drafts/plans/approval/manual/predefined adapters and every
  existing identity/digest/password/backup/confirm/save/verify/Unknown/no-replay
  protection, explicit operator validation gates; no device writes during tests.
- **F:** self-service password/session lifecycle; static role/permission discovery
  and any required custom permission administration; account/group hard-deletion
  decisions without audit loss; paginated account/group lists, bounded SSE admission,
  broad availability/rate controls and correlated job/projection diagnostics;
  cancellation/restart/health/readiness/service lifecycle; deployable Linux TLS/
  proxy/services, backup/restore/migration/corruption/disk/log hardening and tests;
  final released typed OpenAPI/client guide and final-source full regression/load/
  security/architecture/documentation checks. Current scoped grants apply to
  implemented saved/core inventory resources, not absent artifact/configuration APIs.
- Owner/controller validation remains **PENDING**: fresh install, native Windows,
  service/TLS/proxy, Teleport identity/reachability, lab/live devices and controller
  full gate. Active sessions may drain after revocation; cancellation is absent.

**Exact next task:** finish authenticated core capability collection jobs using
these durable producer envelopes and existing queue/shared worker; add exact-scope
requests and reauthorization while preserving inventory-only queue compatibility.
Then extend MAC/compliance/protected backups and complete central run management,
protected configuration HTTP, cooperative cancellation and operational hardening
in dependency order. Keep this same worktree and preserve every uncommitted file.
Do not rerun devices to replay projection. No commit/push/new PR/controller unless
explicitly authorized. Run final-source full repository gate only when full
implementation is complete; keep external acceptance pending until performed.


Final review refinement: denied pre-connection authorization now has explicit
`stage=authorization`, `error_category=permission_denied`, and leaves successful
saved inventory attempt/status untouched because no device was contacted.
Added crash-after-first-projection replay test: completed r.db remains available,
first receipt is reused and later capabilities publish without another connection.
Focused final-source gate: **138 passed in 12.51s**:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_producers.py tests/test_backend_authorization.py tests/test_backend_foundation.py tests/test_inventory_refresh.py tests/test_configuration_plans.py
```

The preceding expanded 21-file affected gate passed **1,514 in 170.01s** before
this final authorization-category refinement and extra projection-resume test;
it is historical evidence for that earlier source. The expanded repeat runs below. During it, final review also added sanitized
SQLAlchemy-error handling to offline v1 CLI and a corrupt-SQLite/no-write/no-secret
regression. That final narrow change is covered by the subsequent focused gate,
not attributed to the already-running broad gate.
No full-suite/controller/scale or owner validation is inferred.


### Final checkpoint validation and handover

Expanded affected-workflow repeat: **1,515 passed in 174.92s (2:54)**:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m 'not scale' tests/test_backend_producers.py tests/test_backend_authorization.py tests/test_backend_foundation.py tests/test_backend_events.py tests/test_backend_submissions.py tests/test_backend_workbook.py tests/test_canonical_inventory.py tests/test_device_inventory.py tests/test_inventory_refresh.py tests/test_operations_console.py tests/test_device_reporting.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_configuration_backup.py tests/test_configuration_plans.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py tests/test_manual_configuration.py tests/test_logging.py tests/test_capability_context.py tests/test_shared_cli.py
```

This repeat began before the last offline-CLI SQLAlchemy-error refinement/new
corrupt-file test. That narrow final-source change, authorization denial and
projection-resume regressions passed the final focused gate: **139 passed in
15.83s**, same five-file command above (`test_configuration_plans`,
`test_backend_producers`, `test_backend_authorization`, `test_backend_foundation`,
`test_inventory_refresh`). No executable/test changes followed that focused run.
Do not label the 1,515-test result an unchanged-final-source full gate or infer
full program/scale/controller/owner acceptance. OpenAPI snapshot equality is in
both gates; modified Markdown local file targets, new compatibility/producer
anchors and `git diff --check` pass.

A test-generated empty `data/application/orbitflow.db` was observed (zero devices,
users, jobs and audit events); application state is now ignored by Git, alongside
existing JSON/configuration state. It is runtime state, not a tracked fixture.
No unrelated worktree/state was removed. No secret data was inspected or printed.

**INCOMPLETE / CONTINUE SAME ISSUE.** Completed increments, files, remaining A–F
criteria and exact next task are above. Resume with durable authenticated core
capability jobs using the existing queue/worker and report envelopes; add optional
no-export collection and exact scope metadata/reauthorization without creating a
second execution engine. Then continue C–F and outstanding A administration.
All uncommitted prior/current code is preserved. Do not claim PR readiness,
commit/push/create PR, invoke controller or perform live device operations.


## Core HTTP / partial MAC resources / SSE hardening continuation — 2026-11-14

**INCOMPLETE / CONTINUE SAME ISSUE.** Recovered existing source, tracker and complete
original Issue #170 body via approved read-only GitHub CLI. Existing uncommitted
work preserved; local HEAD remains e777c84. Required dependencies imported in
`/home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python` (Python 3.14.4). No install,
controller invocation, Git/GitHub mutation, production service or live-device work.

### Implemented acceptance increments

| Phase / milestone | Actual source | Deterministic evidence | Documentation / scope boundary |
|---|---|---|---|
| 2,5,6 / B | `backend/jobs.py`, `api.py`, `producers.py`, `reporting.py`, Alembic `0009_core_jobs`: core HTTP POST/GET/SSE via existing queue/worker; canonical selected capabilities and exact scopes; no-export collection; independent per-capability rows and projection state; receipts bind kind/selection/scope; durable append -> outcome -> collection completion -> projection callbacks. | `test_backend_core_jobs.py`: real HTTP/queue/producer/store, full then exact authoritative empty preserves peers, partial independent capabilities, projection failure with completed successful device counts, cross-kind idempotency, scope/selection validation, no recollection after restart, viewer/mixed scope denial and operator grant revocation, wrong-scope callback rollback; **1500-target** shared scheduler/spool/projection with configured limit 5, every durable position exactly once. | Actual OpenAPI; foundation core request/response/errors/Linux/PowerShell guide; admin manual/index/README. Vendor services/contexts are synthetic in scale test; full real parser-to-producer fixtures for every family remain open. No Excel on HTTP jobs. No cancellation implied. |
| 3,5 / C (partial MAC) | `backend/mac_projection.py`, `observation_models.py`, `projection.py`, `schemas.py`, `api.py`, `mac_lookup.py`, Alembic `0010_mac_metadata`: fresh full/exact-MAC CLI capture -> retained normalized r.db -> P1–P5 saved projection -> group-scoped offline HTTP. Duplicate MacEntry observations preserved, normalized kinds/domain/attachment/ifindex retained, table/scoped/selection source totals atomic with facts. | `test_backend_mac_projection.py`: full/exact empty/failure/duplicate/CPU/source totals, failed Excel with offline idempotent replay, VLAN-filtered publication excluded, authenticated/granted/revoked saved GET, five-group standalone Python compatibility, invalid metadata rollback, **concurrent capture between facts/metadata reads** yields coherent snapshot. Existing MAC fixtures regress unchanged. | Foundation saved-MAC/replay contract, MAC public API/manual, OpenAPI. VLAN-filtered projection and MAC HTTP collection jobs remain absent; no VLAN inferred from domain IDs, no historical row backfill, no C completion claim. |
| 4,6,8 / F (partial availability/diagnostics) | `backend/stream_admission.py`, `events.py`, `api.py`: nonwaiting 32/app and 8/account SSE admission; release on normal completion/disconnect/exception/pre-body ASGI send failure; fixed retryable stream_error with last cursor unchanged and sanitized request/actor/job diagnostic through shared logging. `projection.saved` deferred read transaction keeps facts/attempts/metadata coherent without SQLite writer reservation. | `test_backend_stream_admission.py`: service/account isolation, no waiter buildup, idempotent release, pre-body and body send failures, synthetic journal failure, actual HTTP 503 and sanitized diagnostic; existing paging/reconnect/backpressure/revocation tests. Concurrent snapshot regression as above. | Foundation admission limits/retry/distributed limitation and admin guide; no proxy/socket/distributed-load acceptance, full rate/diagnostic hardening or job cancellation claim. |

### Files changed in this continuation

- Modified: `backend/api.py`, `jobs.py`, `producers.py`, `projection.py`, `schemas.py`,
  `events.py`; `reporting.py`, `mac_lookup.py`.
- New: `backend/mac_projection.py`, `observation_models.py`,
  `stream_admission.py`; migrations `0009_core_jobs.py`, `0010_mac_metadata.py`;
  tests `test_backend_core_jobs.py`, `test_backend_mac_projection.py`,
  `test_backend_stream_admission.py`.
- Docs: README, CURRENT_STATE, ROADMAP, this tracker, November devlog;
  API index/foundation/OpenAPI and MAC Python API; backend admin/MAC manuals.
  Existing core/MAC console workflows are reused; backend-only HTTP adapters
  remain excluded from a new console action. No GUI assets or new skill/CI scripts.
- Prior uncommitted canonical/auth/workbook/idempotency/envelope/CLI work remains.

### Tests executed / attribution

All commands use supplied host virtualenv, `PYTHONPATH=src`, Linux, synthetic
transport/capabilities and local temporary SQLite/workbooks; no production service.

- Initial inventory/core-producer/receipt/auth regressions: **68 passed in 11.24s**.
- Initial core HTTP gate: **52 passed in 5.84s**.
- Core route/1500/scope gate: **8 passed in 7.28s** before final wrong-scope test.
- MAC integration/core/foundation gate: **239 passed in 11.28s**.
- An intermediate SSE gate failed because the new tests passed a coroutine rather
  than its callable into the existing `run_scenario` helper (1 failed / 61 passed,
  one unawaited-coroutine warning). Corrected test invocation; no warning/failure
  is hidden as a pass. Follow-up multi-feature gate: **311 passed in 22.32s**.
- Expanded focused compatibility/security gate: **288 passed in 19.67s**, before
  final read-snapshot refinement.
- Broad 28-file affected gate: **1,770 passed in 189.66s**, started before the final
  shared-read-snapshot change and concurrency regression; not final-source evidence.
- Final focused snapshot/core/MAC/SSE/foundation gate: **58 passed in 11.86s**:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_mac_projection.py tests/test_backend_stream_admission.py tests/test_backend_core_jobs.py tests/test_backend_foundation.py
```

The final unchanged-source broad repeat is recorded below after completion.
None of these selections is the whole repository/controller or nine expensive
scale-marked cases. The new 1500-target core test is included (not scale-marked);
existing scale cases remain required at final complete-delivery acceptance.

### Remaining mandatory A–F acceptance

The prior exhaustive matrix still applies, with the implemented increments above.
Do not repeat core HTTP/full-exact scope, full/exact-MAC publication or SSE admission.

- **A / Phase 1,4,5:** sanitized workbook target registry and identity-conflict
  administration; owner-selected external workbook-conflict reconciliation;
  complete historical-path/identity/plan and native Windows acceptance. Explicit
  JSON/profiles remain deliberately compatible, without silent observation import.
- **B / Phase 2,5,6:** complete actual vendor parser-to-producer coverage for all
  supported families/unsupported behavior and freshness/overlap recovery integrated
  with central checkpoints. Core full/exact HTTP and 1500 bounded synthetic flow
  are now implemented, but do not alone complete all B acceptance.
- **C / Phase 3,5,6:** validated VLAN-scoped MAC publication/overlap and MAC HTTP jobs;
  VLAN configuration compliance with policy/version/evidence identity and
  unable-to-assess; backup metadata/protected artifact authorization/downloads;
  corresponding durable jobs, family/support/security and recovery tests. Current
  saved MAC resource exposes normalized raw entries, not invented VLAN/physical
  mappings. Connection/identity failure before a verified MAC envelope is not a
  fabricated device-level MAC result.
- **D / Phase 3,6:** universal default retention of every new r.db across all CLI
  exports; central registry/history/status/projection checkpoint/replay/export;
  admin explicit selected preview/confirmation/recheck/journal/tombstone cleanup
  with leases, dependencies, protected evidence and path safety. Retained source
  paths and trusted-local Python replay are not run/artifact HTTP services.
- **E / Phase 5,7:** guarded HTTP inputs/drafts/versions/plans/approval/manual and
  predefined execution via existing services, preserving identity/digest/password/
  backup/confirm/save/verify/Unknown/no unsafe replay and operator validation gates.
  No configuration-changing commands are permitted during development.
- **F / Phase 4,6,8:** durable cooperative cancellation; full account/session/password
  lifecycle and role/permission discovery/administration; account/group pagination;
  queue poison/corruption/startup recovery and diagnostics; worker health/readiness/
  service lifecycle; safe Teleport prerequisite vs authorization distinctions;
  broader request/rate/storage availability and job/projection diagnostics;
  deployable Linux TLS/proxy/services, SQLite backup/restore/migration/corruption,
  disk/log policy/recovery; complete typed released OpenAPI/client package and
  final-source full repository/scale/security/concurrency/recovery/architecture/docs
  gates. SSE admission/journal failure handling is only one hardening increment.
- **External acceptance PENDING:** owner first install, native Windows, service/TLS/
  proxy/socket behavior, Teleport identity/reachability, lab/live devices, controller
  full final gate (controller expressly prohibited here). No such pass inferred.

**Exact next task:** implement validated MAC VLAN-scope publication and MAC HTTP
collection jobs on the existing queue/worker, then compliance and protected backup
resources/jobs. Preserve full/exact-MAC duplicate/totals and P1–P5 invariants; use
existing normalized enrichment proofs, never domain-number inference. Continue
central run registry/retention/replay/export/safe cleanup, guarded configuration
HTTP, durable cancellation and full service/recovery hardening in this same Issue.
Preserve all uncommitted source/tests/docs, and do not commit/push/create a PR,
invoke controller, install dependencies or operate live devices. No PR readiness.


### Final unchanged-source affected regression

**1,771 passed in 201.99s (3:21)**, supplied host Python 3.14.4, Linux,
`PYTHONPATH=src`. Executable source and tests were unchanged throughout this
repeat; documentation was updated while it ran. Exact command:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m 'not scale' tests/test_backend_core_jobs.py tests/test_backend_mac_projection.py tests/test_backend_stream_admission.py tests/test_backend_producers.py tests/test_backend_authorization.py tests/test_backend_foundation.py tests/test_backend_events.py tests/test_backend_submissions.py tests/test_backend_workbook.py tests/test_canonical_inventory.py tests/test_device_inventory.py tests/test_inventory_refresh.py tests/test_operations_console.py tests/test_device_reporting.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_configuration_backup.py tests/test_configuration_plans.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py tests/test_manual_configuration.py tests/test_logging.py tests/test_capability_context.py tests/test_shared_cli.py tests/test_device_execution.py tests/test_result_spool.py tests/test_interface_capability.py tests/test_vlan_capability.py
```

This includes the final MAC/read-snapshot concurrency regression, ABI compatibility,
scoped core jobs, 1500-target producer and SSE admission/journal error tests.
Actual OpenAPI snapshot equality passes. Modified Markdown local file targets,
new core/MAC/admission anchors and `git diff --check` pass. This is an affected
28-file selection, **not** the full repository/controller/full-delivery or all
scale-marked gate. All remaining A–F and external acceptance above remain open.

**INCOMPLETE / CONTINUE SAME ISSUE — NOT PR READY.** The detailed next task,
changed files and remaining matrix are in this continuation section. Preserve all
uncommitted work and continue MAC VLAN scope/jobs, extended compliance/backups,
central runs, guarded config HTTP, cancellation and hardening in dependency order.
No controller, commit/push/PR, install, production service or live device operation.

## VLAN MAC / MAC jobs continuation — working checkpoint (2026-11-14)

Preserved all prior uncommitted work; original Issue body and routed MAC/docs
skills reviewed, host imports passed. Implemented separate `mac_vlan` saved views
using normalized enrichment proof, strict VLAN/exact-MAC scope identities,
authoritative empty/overlap isolation and incomplete proof preservation. Added
MAC HTTP POST/GET/SSE on the existing queue/worker with no Excel, kind/filter-bound
idempotency, scoped authorization, per-capability incomplete status and v1 replay
compatibility. Migration 0011 owns mapped-MAC metadata. Full/raw MAC and standalone
five-group Python contracts stay compatible; no domain-number inference.

Focused gate: **68 passed in 11.97s** (`test_backend_vlan_mac.py`,
`test_backend_mac_jobs.py`, `test_backend_mac_projection.py`,
`test_backend_core_jobs.py`, `test_backend_foundation.py`, PYTHONPATH=src, supplied
host Python 3.14.4). Earlier legacy/producer selection: 208 passed in 9.79s;
pure proof/scope tests: 11 passed in 0.34s. Actual OpenAPI regenerated. This is a
working checkpoint, not final acceptance; final docs/regression follow.

Next in this session: central backend-run registration/history and audited explicit
projection replay on retained evidence. Universal CLI retention and protected
selected cleanup, compliance/backups, configuration HTTP, cancellation and other
A–F/owner validations remain open. No controller/install/Git mutation/live devices.


## Central backend-run catalog / recovery continuation — 2026-11-14

**INCOMPLETE / CONTINUE SAME ISSUE.** Working VLAN/MAC checkpoint above remains
implemented. Added actual central registration/history/audited replay for new
backend job sources, without claiming universal CLI retention or cleanup.

| Acceptance increment | Source | Tests | Docs / remaining boundary |
|---|---|---|---|
| C / Phases 3,5,6: validated VLAN MAC + MAC jobs | `backend/mac_scopes.py`, `mac_projection.py`, `observation_models.py`, `projection.py`, `schemas.py`, `api.py`, `jobs.py`, `mac_lookup.py`; Alembic `0011_vlan_mac` | `test_backend_vlan_mac.py`, `test_backend_mac_jobs.py`: duplicate/other-VLAN/raw-view isolation, full/exact overlap order, incomplete/empty/failure/receipt semantics, service/bridge numeric IDs are not VLAN proof, strict input, HTTP auth/CSRF/current scope, callback-time revocation without inventory failure, separate transport permission failure, v1 compatibility, audit rollback, projection failure/restart without recollection | Foundation MAC request/view/errors/curl/PowerShell and Python contract, updated OpenAPI, MAC manual/API. Uses existing normalized enrichment only. Separate raw and mapped authorities remain explicit. Compliance/protected backups and full vendor integration remain open. |
| D / Phases 3,5,6: central new-backend-run history and replay (partial) | `backend/runs.py`, `jobs.py`, `api.py`, replay adapters; Alembic `0012_retained_runs` | `test_backend_runs.py`: registration/history/pagination/path omission, source-kind/protected-task/trusted-root/link guards, leased/bounded replay, projection recovery/receipts preserving original job history, mandatory intent audit rollback, lost completion reconciliation, interruption metadata recovery without recollection, current admin permission through replay, actual HTTP admin/CSRF/opaque IDs | Foundation run catalog/replay guide and operator manual. Only new backend inventory/core/MAC runs register. No silent historical import, universal CLI registration/retention, export/download or destructive cleanup. |
| F / Phase 8: source corruption refusal (partial) | Run catalog validates source task/lifecycle/completeness and catches SQLite source corruption; replay maps known read failures safely | Corrupt SQLite, protected task substitution and missing lifecycle metadata mark registered source unavailable and block replay without device access | Fixed availability/error contracts; not a full SQLite restore/corruption recovery/deployment solution. |

### Changed files in this session

- New: `backend/mac_scopes.py`, `backend/runs.py`, migrations
  `0011_vlan_mac.py`, `0012_retained_runs.py`; tests `test_backend_vlan_mac.py`,
  `test_backend_mac_jobs.py`, `test_backend_runs.py`.
- Updated: backend `api.py`, `jobs.py`, `mac_projection.py`, `projection.py`,
  `producers.py`, `observation_models.py`, `schemas.py`; `mac_lookup.py`.
- Updated `tests/test_inventory_refresh.py` fixtures to use their declared trusted
  run root and a valid real ResultSpool for synthetic callback tests. Assertions
  for strict outcomes/interruption were preserved, not bypassed.
- Updated README, CURRENT_STATE, ROADMAP, API index/foundation/OpenAPI, MAC API and
  manual, backend administration manual, tracker and November devlog.
- All earlier uncommitted work preserved; no branch/worktree/controller/lifecycle,
  dependency installation, production service or live-device operations.

### Verification before final broad repeat

- VLAN/MAC integration gate: **68 passed in 11.97s**; pure scope/proof gate:
  **11 passed in 0.34s**. Earlier legacy MAC/core selection: 208 passed in 9.79s.
- Initial run integration gate: **92 passed / 3 failed in 19.27s**. Failures were
  old synthetic callback fixtures creating a source outside the configured root
  or an empty directory instead of a valid spool. Updated fixtures to respect the
  new trusted-root/source contract while preserving their outcome assertions.
  Follow-up inventory/core/MAC gate: **60 passed in 16.81s**.
- Catalog/MAC/VLAN gate: **23 passed in 3.26s**; interruption/replay integration:
  **115 passed in 22.32s**; refined connection authorization gate:
  **125 passed in 22.02s** (before final source-manifest validation refinement).
- Broad affected gate: **1,798 passed in 195.63s**, before source corruption
  refinement. Final corruption/read-only replay focused gate: **120 passed in
  22.45s**, using tests for runs, MAC jobs/VLAN, foundation, refresh and core jobs.
  Final source repeat follows below; no earlier result is relabelled final-source.

### Remaining acceptance across A–F

- **A:** sanitized target registry/identity-conflict administration, explicit external
  workbook conflict reconciliation, complete historical-path and Windows/operator
  acceptance. Existing canonical/default and explicit JSON compatibility work is
  preserved and must not be reimplemented or silently migrated.
- **B:** complete parser-to-producer/family and unsupported/freshness/overlap recovery
  evidence integrated with central checkpoints. Existing core full/exact HTTP,
  independent projections and 1500-target synthetic test remain implemented.
- **C:** saved policy/version/evidence-keyed compliance with unable-to-assess,
  protected backup metadata/artifact permissions/downloads and jobs; complete
  unsupported-family/operator validation. MAC full/exact/VLAN jobs/views, duplicate
  fidelity and proof/incomplete semantics are now implemented; do not redo them.
- **D:** universal new CLI run registration/default r.db retention (including all
  successful exports), owner-scoped history, explicit report export/download and
  dependency/protected-evidence state; admin-selected cleanup preview/confirmation/
  recheck/lease/path guards, journals/tombstones and old CLI recovery integration.
  Current catalog supports new backend jobs only, trusted-root metadata and
  explicit core/MAC replay. Inventory source replay is intentionally unsupported;
  there is no unsafe identity backfill. Registration audit failure prevents device
  collection and leaves retained evidence discoverable through job run provenance;
  full orphan adoption/recovery remains pending. No deletion/expiry added.
- **E:** existing guarded input/draft/version/planning/approval/manual/predefined
  configuration HTTP adapters, every password/digest/identity/backup/confirm/save/
  verify/Unknown/no-unsafe-replay contract and operator gate. No live device writes.
- **F:** durable cooperative cancellation; full session/password/permission lifecycle
  and account/group pagination; broad queue poison/corruption/availability/rate and
  job/projection diagnostics; worker/service health/readiness; deployable Linux
  TLS/proxy/services, SQLite backup/restore/migration/disk/log recovery; final typed
  released client package and final-source full repository/scale/security/recovery/
  architecture/documentation gates. Existing source/corruption refusal and leased
  idempotent replay do not replace backup/restore or deployment validation.
- **External PENDING:** owner first install, native Windows, service/TLS/proxy/socket,
  Teleport authorization/reachability and lab/live validation; controller full gate
  remains prohibited in this invocation. No such results are inferred.

**Exact next implementation task:** finish central run management: extend the
catalog safely to all new CLI/workflow sources and make retained r.db the default
through the owning shared spool layer without observation backfill; preserve
historical CLI recovery/exports. Add protected/dependency state before enabling
explicit export/download and selected cleanup preview/confirm/recheck/journal/
tombstones. Do not auto-expire or delete configuration evidence. Then continue
protected configuration HTTP, durable cancellation, remaining compliance/backups
and operational hardening in dependency order. Preserve the same worktree and all
uncommitted code. No commit/push/PR/controller/install/live-device actions.


### Final unchanged-source evidence for VLAN MAC / backend-run continuation

**1,801 passed in 193.49s (3:13)**, supplied host Python 3.14.4, Linux,
`PYTHONPATH=src`. Source/tests were unchanged throughout this final repeat;
documentation was updated during it. Exact affected 31-file command:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m 'not scale' tests/test_backend_vlan_mac.py tests/test_backend_mac_jobs.py tests/test_backend_runs.py tests/test_backend_core_jobs.py tests/test_backend_mac_projection.py tests/test_backend_stream_admission.py tests/test_backend_producers.py tests/test_backend_authorization.py tests/test_backend_foundation.py tests/test_backend_events.py tests/test_backend_submissions.py tests/test_backend_workbook.py tests/test_canonical_inventory.py tests/test_device_inventory.py tests/test_inventory_refresh.py tests/test_operations_console.py tests/test_device_reporting.py tests/test_mac_lookup.py tests/test_vlan_compliance.py tests/test_configuration_backup.py tests/test_configuration_plans.py tests/test_configuration_execution.py tests/test_configuration_v2_approved_services.py tests/test_manual_configuration.py tests/test_logging.py tests/test_capability_context.py tests/test_shared_cli.py tests/test_device_execution.py tests/test_result_spool.py tests/test_interface_capability.py tests/test_vlan_capability.py
```

Includes the final corrupt-source/schema refusal, VLAN MAC proof/overlap and MAC
HTTP job validation/authorization/audit/recovery, catalog leased replay and callback
permission classification. Actual OpenAPI snapshot equality passes, as do modified
Markdown local targets/new API anchors and `git diff --check`. This is not the full
repository/controller/all-scale or full-delivery acceptance gate. Prior 1,798-test
result precedes final corrupt-source validation and is retained as historical
worker evidence only. All remaining A–F and external dependencies above remain.

**INCOMPLETE / CONTINUE SAME ISSUE — NOT PR READY.** Next task remains universal
new CLI/workflow run registration/default retention plus protected/dependency-aware
export and selected cleanup, preserving existing recovery and all configuration
evidence. Then guarded configuration HTTP, cancellation, compliance/backups and
operational hardening. All prior/current code remains uncommitted in this worktree;
no controller, dependency install, GitHub mutation, PR, production service or
live-device operation occurred.

## 2026-11-15 continuation — universal retention and protected run lifecycle

**INCOMPLETE / CONTINUE SAME ISSUE. Work in progress; no PR readiness claim.**
Original Issue #170 and the prior checkpoint were recovered; all prior source,
tests and uncommitted work were preserved. No controller, installation, device
operation, commit, push or PR was performed.

| Phase D acceptance increment | Actual implementation evidence | Verification |
|---|---|---|
| Universal new CLI registration and default retained `r.db` | Shared `run_catalog.py`, `ResultSpool.create/consume`; all nine application tasks; migration 0013; distinct central UUID/physical identity; backend worker scope attaches atomically instead of duplicating CLI rows | `test_run_catalog.py`: nine tasks, no observation backfill, short identities across roots, mandatory registration audit; existing refresh/report/compliance/configuration recovery regressions |
| Scoped history and protected evidence | `RunRegistry.list_for/get_for` filter current owned job/target membership before pagination; default configuration/backup protection; explicit audited admin protect; nullable CLI job provenance and tombstones | `test_backend_run_exports.py` scoped history, ownership, revoked grants; existing run HTTP admin/viewer/CSRF and protected metadata tests |
| Protected report export/download and interrupted publication | `run_exports.py` whitelist offline inventory/interface/MAC/compliance renderers, source lease, intent/dependency/prepared digest/ready audit, opaque files, current authorization and integrity checked downloads, explicit stopped-export recovery | Export tests cover duplicate MAC rows, publication, source retention, ownership/role/protection/permission revocation, path/symlink/digest denial, failed generation and lost completion reconciliation, actual HTTP XLSX/download/CSRF |
| Selected cleanup, safeguards and recovery | `run_cleanup.py`; exact 1–100-ID expiring preview/digest/confirm; audit before mutation; per-run writer recheck/source lease, protection/dependencies/complete projection, known files and fingerprint; same-operation cleanup marker, deletion journal/tombstone, no automatic expiry | Cleanup tests cover success/idempotency/history/other files, changed/unknown/busy/linked/protected/dependent sources, pre-mutation audit failure, completion loss, partial permission-denied removal, expiry/digest/role/HTTP CSRF |

Current focused evidence: **42 passed in 8.39s** (run registry, cleanup, exports,
CLI catalog) before subsequent documentation/import/comment changes. Shared-spool,
refresh/report/compliance gate: **218 passed in 76.11s**. Expanded configuration,
backup, MAC, console and foundation gate: **1,201 passed / 1 failed in 94.28s**;
sole failure was the deliberately stale OpenAPI snapshot, now regenerated. Earlier
intermediate failures were old auto-delete expectations and test fixture/API
misuse; they were corrected rather than weakening legacy cleanup guards.
A full non-controller/non-scale repository run is currently executing; record its
exact final output below before claiming validation. Scale tests remain pending.

Files added this continuation: `run_catalog.py`, `backend/run_cleanup.py`,
`backend/run_exports.py`, migration `0013_run_retention.py`,
`tests/test_run_catalog.py`, `tests/test_backend_run_cleanup.py`,
`tests/test_backend_run_exports.py`. Existing `backend/runs.py`, `jobs.py`, `api.py`,
core/MAC projection, shared spool, offline exporters, retention expectations and
OpenAPI were extended. Prior work in those files remains intact. Affected API,
admin/operator guides, README/current state/roadmap and November devlog must remain
consistent with final test evidence.

### Remaining mandatory acceptance (supersedes the earlier next-task pointer)

- **A/B:** retain prior canonical inventory/scoped/core-job completion evidence;
  outstanding full account/password/session lifecycle, pagination/external-edit
  conflict resolution, complete capability freshness semantics and final scale/
  integration acceptance still require exhaustive original-Issue reconciliation.
- **C:** compliance saved normalized resources/jobs with policy/evidence keys,
  protected backup metadata/artifact access and jobs, plus any remaining extended
  resources from the original Issue. Existing VLAN MAC fidelity/proof work is done.
- **D:** verify this increment against all original lifecycle requirements; add
  catalog task/module/completeness filters and aggregate size/disk summaries from
  the architecture retention contract; historical/orphan adoption and reconciliation tooling, explicit protected
  configuration artifact/resource associations and remaining dependency-owner
  integrations are not claimed complete. Generic report export deliberately
  rejects configuration/backup evidence. Retention defaults and current CLI
  recovery are implemented; no automatic destructive cleanup is authorized.
- **E:** guarded input/draft/version/planning/approval/manual/predefined HTTP
  adapters and all password/digest/identity/backup/confirm/save/verify/Unknown and
  no-unsafe-replay gates remain. No configuration device execution is permitted
  in this session.
- **F:** durable cooperative cancellation, complete operational diagnostics and
  readiness, Linux TLS/proxy/services, SQLite backup/restore/migration/disk/log
  recovery, released typed client and final-source full applicable security/
  recovery/scale/architecture/documentation gates remain.
- **External pending:** owner installation/acceptance, Windows, service/TLS/proxy,
  sockets where unavailable, Teleport reachability and lab/live-device acceptance.
  The prohibited controller gate is not represented as passed.

**Next exact action:** finish review/validation of the new run lifecycle: ensure a
pre-mutation cleanup denial does not permanently bind a run to stale selection;
validate migration of a real 0012 catalog; complete unchanged-source regression,
scale and documentation/OpenAPI checks and record exact results. Finish the
remaining retention metadata/filter/size summary contract before implementing
protected configuration HTTP adapters in existing service dependency order,
followed by durable cancellation and the remaining C/F acceptance. Do not restart
completed inventory/core/MAC implementations or mutate Git lifecycle state.


### Regression recovery notes for this continuation

- The initial full non-controller/non-scale repository run stopped at **10 failed,
  3,414 passed, 9 deselected in 421.05s**. Four direct-store tests still assumed
  automatic deletion; legacy fixtures now explicitly omit the new retention flag,
  and new-source tests assert retention followed by explicit removal. The inventory
  validation script had a real post-export `run.remove()` bypass; it now honors
  default retention. Other failures were methodology dual-export cleanup and old
  pre-canonical inventory path/factory assertions. None required device access.
- Corrected targeted regression: **68 passed, 3 deselected in 1.59s** for inventory
  validation, methodology resolution, production paths and direct SQLite.
- Latest export integration gate: **10 passed in 3.90s**, including coherent
  inventory snapshot export and mandatory pre-render audit failure rollback.
- The final broader repeat uses a new `outputs/validation/` pytest base directory
  because `/tmp` had limited free space. No existing temp/run files were deleted.
  Source/test/contract fingerprints are recorded in generated
  `outputs/validation/issue170-retention-source-fingerprints.json`; compare them
  after validation. Source is frozen until the final result is recorded.
- All **304** checked local Markdown links/anchors now resolve. Four pre-existing
  broken anchors in affected guides were redirected to the actual published
  template-reference matrix and report owner-validation section. `git diff --check`
  passes. OpenAPI snapshot was regenerated through the backend CLI.

### Final guard and contract review

The shared cleanup guard now also checks owning application metadata for
pre-0013 registered sources whose manifest lacks `cataloged`/`retain`. The legacy
cutoff helper cannot delete those cataloged runs without selected cleanup;
custom-database trusted Python callers use `catalog_scope(database)`. A regression
removes both flags from a real registered source, proves cutoff/direct removal
refusal, then verifies audited confirmation still succeeds. Typed 409 responses
are declared for new export/protection routes and OpenAPI was regenerated.

Post-guard focused foundation/run/spool/direct-store gate: **138 passed,
3 deselected in 15.37s**. Scale gate: **9 passed, 90 deselected in 845.42s
(14:05)** across direct SQLite, historical JSONL index and full configuration
recovery/review/preparation, with 88/500/1,500 records and bounded Python memory.
That scale run preceded the last cleanup-authority guard and 409 declarations;
these do not change the scale pipeline, but final acceptance still needs the full
final-source scale gate after all Issue implementation is complete. Do not claim
all-Issue final regression or owner acceptance from these partial increments.

A final non-controller/non-scale whole-test-directory repeat was started after
that guard and snapshot change with source/tests/contracts frozen. Its exact
command/result and remaining next task are recorded in the final continuation
checkpoint below. Generated final fingerprint evidence is under
`outputs/validation/issue170-retention-final-source-fingerprints.json`.

The next broader repeat reached **3,995 passed / 3 failed, 9 deselected in
633.49s**. The three failures were stale test contracts, not new device/runtime
failures: two freshness wrappers did not accept the existing exporter `cleanup`
keyword, and progress expected automatic deletion rather than retained source
path. Their corrected gate is **22 passed in 1.08s**. A complete frozen-source/
test repeat is running after those final test-only corrections; the earlier
in-flight repeat may still report the already-imported old test definitions.
No passing final-source whole-suite result is inferred until recorded below.

### Durable continuation checkpoint while final regression runs

**INCOMPLETE / CONTINUE SAME ISSUE — NOT PR READY.** Preserve the same worktree
and all existing uncommitted changes. The current final repeat (after all final
source and stale-test corrections) is:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m 'not scale' --ignore-glob='tests/test_orchestration*' --basetemp=outputs/validation/issue170-retention-final-20261115-473e1fda --tb=short --maxfail=10
```

Do not reuse a populated `--basetemp` when resuming: pytest clears its designated
directory. Choose a new unique child under `outputs/validation/` to preserve prior
evidence. No tests require production credentials/devices. The orchestration
controller and its lifecycle tests remain excluded. Final source/test/OpenAPI
fingerprints (244 files) match the generated final manifest. The broader run
started before this one may report stale already-imported test definitions; it
is superseded by this exact final command. Record final stdout below when done.

Additional changed files from broad-regression recovery:
`scripts/live_validate_inventory_batch.py` (retention fix),
`tests/test_direct_sqlite.py`, `tests/test_production_paths.py`,
`tests/test_live_validate_inventory_batch.py`,
`tests/test_methodology_resolution.py`, `tests/test_run_freshness.py`,
`tests/test_workflow_progress.py`. No device commands or orchestration operation
were executed. The only external command was read-only `gh issue view 170`.

**After recording final validation, exact next implementation batch:** complete
remaining Phase D retention contract in `backend/runs.py`, `run_catalog.py` and
`backend/api.py`: task/module/completeness metadata, validated history filters
before pagination, and bounded aggregate size/storage summaries with current
scope and protected/unavailable/deleted counts. Preserve opaque/public IDs and
never expose arbitrary paths. Add source/authorization/size tests and update the
OpenAPI snapshot/guide. Then finish historical/orphan reconciliation and explicit
protected artifact/dependency integration as required by the original approved
architecture. Continue existing protected configuration services as HTTP adapters,
then cooperative durable cancellation, compliance/backup resources and F hardening.
Do not redo completed inventory/core/MAC capability implementations. All A–F gaps
and external pending gates listed above remain mandatory, and final all-Issue
regression/scale/security/owner acceptance must be repeated after the last change.

## Final continuation checkpoint — 2026-11-15 run lifecycle increment

**INCOMPLETE / CONTINUE SAME ISSUE — NOT PR READY.**

### Verified final evidence

- **3,999 passed, 9 deselected in 614.42s (10:14)** for the exact final
  non-controller/non-scale whole-test-directory command recorded above, using
  `issue170-retention-final-20261115-473e1fda`. All final source/test/OpenAPI files
  remained unchanged during this run (244-file fingerprint comparison matches).
  Includes actual HTTP, authorization/CSRF, persistence/migration, recovery,
  export integrity/duplicates, cleanup refusal/interruption/retry, canonical paths,
  freshness, CLI/console, configuration safety and vendor capability regressions.
- **138 passed, 3 deselected in 15.37s** in the post-guard focused gate
  (`test_backend_runs`, `test_backend_run_cleanup`, `test_backend_run_exports`,
  `test_run_catalog`, `test_backend_foundation`, `test_result_spool`,
  `test_direct_sqlite`, `-m 'not scale'`). Last stale-test fixes additionally
  passed **22 tests in 1.08s**, now also included in the 3,999 final result.
- **9 passed, 90 deselected in 845.42s (14:05)** in the separate scale gate:

  ```bash
  PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q -m scale tests/test_direct_sqlite.py tests/test_result_index.py tests/test_configuration_indexed_pipeline.py --basetemp=outputs/validation/issue170-retention-scale-20261115-2f64cbd7 --maxfail=3
  ```

  Covers 88/500/1,500-record bounded-memory direct storage, legacy index and full
  configuration recovery/review/preparation. This scale result predates the final
  cleanup-authority guard/409 declarations and test-only stale-expectation fixes;
  those changes do not alter the exercised scale pipeline. Repeat final-source
  scale/all applicable gates after completing the remaining Issue requirements.
- Actual generated OpenAPI snapshot equality passes inside the final suite;
  all **304** checked local Markdown links/anchors resolve; `git diff --check`
  passes. No fresh installation, controller, native Windows, Teleport/device,
  deployment/TLS/proxy or owner acceptance is inferred.
- Superseded in-flight repeat (old imported test definitions): **3,996 passed /
  3 failed, 9 deselected in 620.33s**. Its only failures were the three stale tests
  already corrected before the final passing repeat. It is not final evidence.

### Completed acceptance in this increment

New shared-spool retention and all nine application CLI registrations; preserved
physical identities/legacy recovery and metadata-only canonical indexing; backend
job attachment without duplicate registration; scoped owned-run history; protected
configuration/backup classification and audited additional protection; offline
inventory/interface/MAC/compliance report exports with durable intent/digest/ready
journals, protected downloads and stopped-publication recovery; exact selected
admin cleanup preview/confirmation/recheck, dependency/protection/path/contents/
lease guards, interrupted deletion recovery and provenance-preserving tombstones.
Pre-0013 registered sources cannot bypass selected cleanup through the owning
catalog's legacy cutoff/removal helpers. Inventory validation's explicit deletion
bypass is fixed. OpenAPI and affected documentation are updated. No commit, push,
merge, PR, orchestration or live device operation occurred.

### Remaining acceptance and exact next action

The outstanding A–F list above remains authoritative. **Next implement the
remaining D catalog task/module/completeness metadata, validated filters before
pagination and bounded aggregate size/storage summaries**, with current scoped
permissions and protected/unavailable/deleted counts. Target `backend/runs.py`,
`run_catalog.py`, typed HTTP models/routes, tests and the API guide/snapshot.
Then finish required historical/orphan reconciliation and protected artifact/
dependency-owner integrations, protected configuration HTTP, durable cancellation,
compliance/backup resources/jobs and F operational/logging/deployment/recovery
hardening. All mandatory original acceptance must be reconciled and final-source
regression/scale/security gates rerun before PR readiness. External owner/install/
Windows/service/Teleport/lab gates remain explicitly pending, never passed.

All code remains uncommitted in the same Issue #170 worktree. Preserve it and the
prior implementation; do not restart completed inventory/core/MAC work. No new
dependencies or additional worktrees are needed. The commands/changed files and
continuation sequence immediately above are sufficient to resume this same Issue.

## 2026-11-15 continuation — catalog queries, protected plan persistence, cancellation

**INCOMPLETE — RESUME REQUIRED if this session ends before the remaining scope.**
All prior implementations and uncommitted files are preserved. Original Issue and
approved backend architecture/plan were recovered; supplied interpreter imports
all installed dependencies. No controller/install/device/Git lifecycle operation.

| Acceptance increment | Implementation | Verified focused evidence |
|---|---|---|
| D catalog filters/module/completeness/size totals | `backend/runs.py` bounded cursor scan after current scope, exact validated filters before pagination/count; recognized source/scratch file sizes, unknown contents refused; typed `/runs/summary` plus metadata | 7 new catalog query tests; 36 existing run/export/cleanup tests passed |
| E protected immutable planning and optimistic versioned review (partial) | migration 0014, `backend/configuration_plans.py`, admin/CSRF API; existing BulkPlan validation/save/load/evaluate_decisions; protected filesystem commands/evidence, metadata-only SQLite; review versions/CAS, source dependency and audit, never execution authority | 3 new plan tests: real HTTP/auth/CSRF/sanitized invalid input, persistence, concurrent conflict, audit rollback, no device work |
| F durable read-only cancellation | migration 0015 reconstructs constrained job table under deferred FKs preserving event triggers and all child rows; durable receipts, audited queue/running requests, terminal/restart/SSE integration; shared opt-in executor stops refill and drains active outcomes | Queued idempotency/no-network, active target drain/stopping later targets, restart/no replay, role denial/audit rollback, migration FK/child/event preservation, actual HTTP/CSRF; additional 2-worker drain test |

Latest focused expanded gate **99 passed in 17.44s**: cancellation, configuration
plans, catalog queries, foundation/OpenAPI, SSE/events, submission receipts, core
jobs, MAC jobs and shared execution. Earlier combined gate **45 passed in 7.23s**
covered run replay/0012 migration and shared execution with the new increments.
The 0012 reconstruction fixture now removes subsequent empty schema tables before
replaying migration; no production migration was weakened. Initial cancellation
HTTP scope/import error was fixed before the passing gate. Current OpenAPI snapshot
was regenerated after routes/migrations. Final full repository/scale/orchestration
acceptance is still pending until implementation is complete.

Remaining: D historical/orphan reconciliation and protected artifact/dependency
owner integration, disk free-space diagnostics; E input/draft/approval/preparation/
manual/predefined execution HTTP adapters preserving password/digest/backup/save/
Unknown and write-safe cancellation; C compliance and protected backup projections,
resource/artifact endpoints/jobs; A session/password/group pagination/external-edit
conflict/freshness gaps from prior matrix; F backup/restore, diagnostics/logging,
rate/availability/resource hardening, Linux deployment/TLS and released client
package. Owner installation/Windows/Teleport/lab/deployment checks remain pending.
Continue the next batch automatically: protected offline SQLite backup/restore
maintenance, then remaining configuration APIs and extended resources. No complete
acceptance or PR readiness is claimed.

### Follow-on work in the same continuation

- Implemented local SQLite snapshot/new-path offline restore in
  `backend/maintenance.py` and `backend/__main__.py`. Snapshot uses SQLite backup,
  private staging, integrity/FK/schema checks and mandatory intent/completion audit.
  Restore checks digest/manifest/paths, refuses destination/sidecars, revokes all
  sessions and interrupts queued/running jobs rather than replaying an old queue.
  Coordinated external workbook/authority/artifacts are explicitly outside this
  application-only snapshot and remain mandatory operator recovery dependencies.
- Added self-service current-password verified rotation, atomic hash/audit/session
  revocation, durable five-attempt/60s throttling, and bounded admin user/group pages
  preserving legacy Python list APIs. New HTTP/maintenance behavior is documented.
- `tests/test_backend_maintenance.py` and password lifecycle tests: **6 passed in
  3.12s**. Combined cancellation/plans/catalog/runs/cleanup/exports/shared executor
  and maintenance gate: **87 passed in 14.61s**. These are focused increments, not
  final acceptance. A broader authentication gate stalled and is being isolated;
  no result is inferred. Original 3,999-test and nine-scale results are historical.
- Current source files added this session: `backend/configuration_plans.py`,
  `backend/maintenance.py`, `cancellation.py`, migrations 0014/0015, and tests for
  catalog queries, configuration plans, cancellation, maintenance and password
  lifecycle. Existing API/jobs/execution/security/authorization/CLI/catalog and
  OpenAPI were extended; prior work remains preserved.

**Current next action:** isolate the authentication gate stall, then continue
protected configuration preparation/execution HTTP adapters through existing
services, extended compliance/backup resources and jobs, historical/orphan artifact
reconciliation, structured job/projection diagnostics, deployment and remaining F
hardening. Independently safe orchestration unit tests are now authorized by the
latest user instruction, but the controller itself remains prohibited. Final full
regression/scale and release/owner acceptance are still pending; **INCOMPLETE**.

## Resume checkpoint — catalog, configuration persistence, cancellation and hardening

**INCOMPLETE — RESUME REQUIRED.** This session advanced through multiple dependency
batches and is ending at its practical context limit, not because all requirements
are complete. Preserve this exact worktree and all prior/current uncommitted work.
No automatic future session/supervisor is claimed.

### Current acceptance matrix and implementation evidence

| Area | Completed in this continuation | Remaining mandatory work |
|---|---|---|
| D catalog | Scoped exact filters before pagination/count; module and nullable collection completeness; bounded recognized-file size/count summaries; typed routes | Historical/orphan reconciliation and protected artifact/dependency-owner integration; exhaustive retention/recovery acceptance |
| E configuration | Protected immutable v2 plan import/metadata/content; existing planner validation and decision evaluation; optimistic versioned merged review; protected source dependency; audit; no execution authority | Input/draft generation/versioning, approvals, protected preparation/confirmation and durable manual/predefined execution HTTP lifecycle using existing services; original password/digest/identity/backup/verify/save/Unknown/no-replay gates |
| F read-only cancellation | Durable receipt and cancelled state; queued cancellation, active worker drain/no refill/no fabricated outcomes, restart reconciliation, event/SSE terminal compatibility, audited role/ownership/CSRF | Configuration-write-safe cancellation integration; remaining recovery/resource/availability scenarios and final acceptance |
| A account lifecycle | Self-service current-password verification/rotation, atomic audit and all-session revocation, five-attempt/60s throttle; bounded current-admin user/group pages | Complete remaining session/permission/target-conflict/freshness acceptance review from original scope; do not infer the entire A milestone is closed |
| F recovery | Consistent application-only SQLite snapshots; protected digest/size manifest; new-path offline restore refusing overwrite/sidecars/links, integrity/FK/release checks, session revocation and pending-job interruption | Coordinated workbook/source/capture/configuration authority backup/restore, broader migration/disk/corruption recovery, owner disaster-recovery validation |
| F diagnostics/security | Exclusive-worker lifecycle/source/outcome/projection/recovery logs, API job correlation, output-neutral diagnostic failure handling; typed local health/worker-lock/storage metrics; explicit audited server-configured Teleport status; exact HTTPS CORS allowlists including logged/sanitized preflight/error handling | Generic diagnostics across every future capability/job/config flow; remaining availability/rate/proxy/deployment hardening and released client package |
| C and remaining architecture | Prior complete MAC/VLAN/core behavior preserved | Compliance policy/evidence-keyed saved resources/producers/jobs; protected backup metadata/artifact resources/jobs; all remaining original A–F/eight-phase criteria |

### Files and compatibility

Added runtime files: `backend/configuration_plans.py`, `backend/maintenance.py`,
`backend/health.py`, shared `cancellation.py`, migrations
`0014_configuration_plans.py` and `0015_job_cancellation.py`.
Extended `backend/api.py`, `runs.py`, `jobs.py`, `authorization.py`, `security.py`,
`__main__.py` and shared `execution.py`. Existing public CLI/Python flows remain
unchanged outside explicit new APIs/options and opt-in cancellation. Runtime
passwords/secret-bearing commands are not stored in application SQLite; protected
plan evidence stays in generated private files. Signed configuration authority
and real execution/password/save behavior were not replaced or bypassed.

Added tests: `test_backend_run_catalog_queries.py`,
`test_backend_configuration_plans.py`, `test_backend_cancellation.py`,
`test_backend_maintenance.py`, `test_backend_password_lifecycle.py`,
`test_backend_job_diagnostics.py`, `test_backend_health_cors.py`.
Updated prior 0012 migration reconstruction fixture for later schema tables and
HTTP failure injection for the new paginated service. Two older async scenarios
now use the existing `run_scenario` timer helper because this sandbox does not
reliably wake a selector after real AnyIO offload. No authorization/offload was
mocked or disabled. Two stale in-flight test processes were interrupted after
isolating that wakeup problem; no passing result was claimed for them.

Updated actual OpenAPI, foundation guide, administration manual, API logging
contract, README/current state/roadmap/API index and November devlog. Local backup/
restore is OS administration outside the interactive device-console workflow.
POSIX private-mode assertions and Linux-only managed-worker lock checks explicitly
distinguish unsupported Windows checks; Windows ACL/owner validation remains pending.

### Exact validation evidence

Latest combined backend-focused command:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend*.py tests/test_device_execution.py tests/test_run_catalog.py -m 'not scale' --basetemp=outputs/validation/issue170-backend-freeze-83dd9 --maxfail=4 --tb=short
```

**202 passed in 62.41s**. Includes actual OpenAPI snapshot equality, all backend
security/scope/CSRF/persistence/recovery/HTTP tests, existing job/core/MAC/retention
regressions, shared execution and new increments. This is a focused affected gate,
not the complete repository/final acceptance suite. After platform-only test
marker/assertion review, current health/CORS/maintenance tests additionally passed
**10 tests in 3.29s**. Diagnostic/cancellation focused gate **8 passed in 2.02s**;
health/CORS/diagnostic gate **9 passed in 2.56s**.

Independent safe orchestration tests:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_orchestration_v2_preflight.py --basetemp=outputs/validation/issue170-preflight-unit-785df --tb=short
```

**4 passed in 0.03s**, with external tools/Git/auth calls mocked. No controller,
Codex runner, Git commit/push/PR, installation or live-device command executed.
Other orchestration tests still need safety inspection and independent execution
where they do not violate the explicit controller/Git lifecycle restrictions.

All **308** checked local Markdown links/anchors resolve; `git diff --check`
passes. The earlier 3,999 full non-controller regression and nine scale tests are
historical baseline only; they were not repeated after these substantial changes.
Final full applicable regression/scale/security/orchestration acceptance is still
required after completing the remaining implementation and final code freeze.

### Next exact implementation action

Finish E through the existing protected services, starting with an admin/CSRF
execution-preparation endpoint that loads a registered plan and exact review
version, rechecks its digest, and invokes
`orbitflow.configuration.execution.ExecutionService.prepare`. Persist an opaque
operation/reference and summary digest with mandatory audit and protected evidence
dependencies; never treat review intent as execution authority. Then integrate
explicit confirmation/durable lifecycle via the existing `confirm` and separate
`configuration.manual.execute` APIs, preserving the actual local profile-password,
summary/digest, fresh identity, workbook credential authority, protected backup,
verification/save and Unknown/no-replay gates. Do not store passwords, plaintext
credential commands or raw secret-bearing output in ordinary job/SQLite state.
Configuration cancellation must use existing safe boundaries, never arbitrary
thread/channel interruption or automatic write replay.

Continue automatically through C compliance/backups, D historical/orphan recovery,
remaining A/F diagnostics/security/deployment and exhaustive original acceptance.
Use focused tests per batch; save checkpoints; only run full final acceptance
against the complete final source. Reuse a new unique pytest base directory rather
than clearing existing evidence. External pending owner gates: coordinated first
installation/disaster recovery, native Windows/ACL, Linux service/TLS/proxy,
Teleport authorization/reachability and lab/live acceptance. None are passed.
No commits, pushes, PR creation, other-worktree edits or orchestration controller.

## 2026-11-15 continuation — protected predefined execution operations

**INCOMPLETE; continuing remaining implementation.** Original Issue, latest
checkpoint, AGENTS and configuration/documentation/device-execution skills were
recovered. Prior work is preserved; supplied dependencies import without install.

| E/F acceptance increment | Actual implementation | Evidence |
|---|---|---|
| Protected preparation | migration 0016, `backend/configuration_operations.py`, typed admin/CSRF routes; exact immutable plan digest/review/settings, existing ExecutionService.prepare, committed intent/audit before authority, idempotent opaque operation ID, protected dependencies/private authority root | New preparation/auth/stale-review/audit/HTTP tests; lost completion explicit recovery test |
| Durable predefined execution | explicit summary-bound apply:true -> audited 202 queue; one managed worker alternates read/config queues, current permission/workbook checks at connection/command boundaries; original one-shot executor preserved | Actual original safety engine with synthetic sessions, fresh gates/backup/verification/save and replay refusal; existing executor regression gate 224 passed |
| Cancellation/recovery | per-operation OS lease, safe command/dispatch cancellation, active drain, unknown on abandoned execution with no replay; restore converts all nonterminal config intent to unknown | Cancellation, restart, revocation and restored-intent tests; protected retained outcomes and paginated status events |

Initial new gate **7 passed in 2.51s**. Combined existing executor/run/cancellation
regression **224 passed in 12.88s**. Backend operation/plans/cancellation/maintenance/
foundation/run gate **67 passed in 14.52s**. Additional lost-preparation, restore,
revoked-actor tests are running; record final result before claiming validation.
OpenAPI regenerated. No live transport, controller, dependency/Git lifecycle action.

Files added: `backend/configuration_operations.py`, migration
`0016_configuration_operations.py`, `tests/test_backend_configuration_operations.py`.
Extended API, managed worker/CLI, existing executor optional authorization callback
and read-only confirmation inspection, restore safeguards and migration fixtures.
No alternate execution engine, manual-password bypass or automatic write replay.
Remaining entire A–F scope still applies: next continue input/draft/observation and
manual adapters, C compliance/backup resources/jobs, D historical/orphan/artifact
recovery and F complete diagnostics/deployment/client/acceptance. Do not repeat
completed inventory/core/MAC implementations or claim PR readiness.

### Same-session continuation after the owner's `+`

Continued beyond preparation/execution into structured drafts, shared retained
provenance validation and durable read-only configuration-observation jobs. Added
migrations 0017–0019, `backend/configuration_drafts.py`,
`backend/configuration_observation_jobs.py` and `backend/queue_limits.py`.
Existing catalogue/planner, observation collector, shared scheduler/cancellation,
retained sources, workbook provider and SSE/admission are reused. No vendor parser,
independent worker pool, live device call or alternate configuration engine.

| Remaining-E/F increment | Evidence |
|---|---|
| Input/draft/versioning/catalogue | Closed existing template validation, private immutable input versions/CAS, catalogue metadata, protected historical reads, normalized request digest, offline plan builds; 3 initial draft tests passed |
| Bound evidence planning | Shared `configuration.v2.recovery.validate_retained_observation` preserves original CLI validation and enforces complete exact request/layout/target/outcome/identity/age proof; stale/mismatched/unbound sources fail closed |
| Read-only observation HTTP jobs | Exact draft/version receipt, hashed idempotency keys, workbook authority/runtime credentials, audited registration before networking, durable strict outcome association, protected run IDs, independent completeness, cancellation/restart and reconnectable SSE |
| Scheduler/resources | One managed worker rotates ready write/observation/read queues; shared 100-pending/running budget; separate write settings remain bound to summary; typed health per-queue counts |
| Forward schema preservation | 0019 repairs early empty partial 0018 schemas with no reset; complete populated schemas preserve jobs, receipts and event IDs/FKs. Missing provable counts with existing partial jobs fail closed rather than inventing metadata |

Important correctness review: preparing actor must confirm; other admins can
cancel/recover with correct actual audit identity. Source association/protected
run dependency/audit commits before the first connection via the original
executor's optional on_started hook. Missing source audit prevents networking.
Unknown/consumed authority never resets. Public operation run ID enables safe
correlation; no raw filesystem/authority reference is exposed. State SSE shares
admission and authorization checks; actual outcome records remain independent.
Restore marks all nonterminal write intents unknown and interrupts read-only
observation jobs. Zero selected rows finish without loading unrelated credentials.

Latest broad affected gate (current source): **599 passed in 119.77s (1:59)**:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend*.py tests/test_configuration_execution.py tests/test_configuration_recovery.py tests/test_bulk_configuration_v2.py tests/test_device_execution.py -m 'not scale' --basetemp=outputs/validation/issue170-predefined-observation-final-54fa0 --maxfail=4 --tb=short
```

Also **23 passed in 9.69s** in dedicated observation/operation recovery tests;
**42 passed in 15.74s** in operation/observation/cancellation/run/maintenance gate;
independent fully mocked orchestration preflight **4 passed in 0.02s**. Actual
OpenAPI equality is included in the 599 gate. Earlier in-flight gate reported
590 passes/1 stale migration-fixture failure while the new schema was being added;
its fixture was updated and that failure is superseded by the passing current
run. No full repository/scale acceptance is inferred from these focused gates.


### Durable continuation checkpoint — 2026-11-15 configuration lifecycle

**INCOMPLETE — RESUME REQUIRED.** Preserve the entire existing dirty worktree,
including untracked source/migrations/tests. This checkpoint supersedes the older
next-action instruction to implement predefined preparation: that functionality
and structured observation are now implemented; do not recreate them.

Completed this session: protected predefined preparation/confirmation/execution,
actor-bound summary authority, durable cancellation/restart unknown/no-replay,
protected outcomes/state SSE, immutable draft versions/catalogue and bound plan
construction, durable observation jobs/idempotency/strict persisted outcomes/SSE,
shared queue budget/fair scheduler, restoration safety and forward migrations
0016–0019. The last source fix checks worker stop again between empty queues,
preventing another dispatch after stop. New regression covers that boundary.

Changed files for this session (in addition to all preserved previous changes):
`backend/configuration_operations.py`, `configuration_drafts.py`,
`configuration_observation_jobs.py`, `queue_limits.py`, migrations 0016–0019,
backend API/worker/CLI/health/maintenance/jobs; shared configuration executor
optional inspection/authorization/started callbacks, observation optional source/
attempt callbacks and reusable recovery provenance validator. Added three matching
backend configuration test modules; updated run/cancellation migration fixtures.
OpenAPI, foundation/admin/execution guides, README/current state/roadmap/API index
and November devlog reflect these increments. See preceding tables for evidence.

Verified focused final source: **24 passed in 9.57s** (operation and observation
modules), with machine-readable evidence at
`outputs/validation/issue170-config-resume-final-721d.xml`. Previous broad affected
source gate: 599 passed in 119.77s; the final worker-stop regression was added
subsequently. A fresh final affected gate writes
`outputs/validation/issue170-config-final-evidence-a69d.xml`; record its actual
result below before ending. The earlier tool response for another gate was lost
on context compaction, so no passing count is inferred from it. The fresh run
replaces that missing evidence. Safe mocked preflight: 4 passed in 0.02s.
310 local Markdown target paths resolve; Git diff whitespace check passes.
These are affected gates, **not full Issue #170 acceptance**.

Exact next implementation task: finish the separate protected Manual Configuration
HTTP preparation/confirmation/lifecycle through `configuration.manual.summary`,
`manual_auth.authorize` and `configuration.manual.execute`. Read the existing
manual architecture/API and current executor before designing its adapter.
The original executor currently performs actual local-profile PBKDF2 password
verification on every execute and owns its internal cancellation event; a durable
worker must not persist plaintext passwords or replace that gate with a fabricated
profile/hash. Resolve the authenticated handoff explicitly, with no automatic
write replay or durable secret-bearing CLI in ordinary SQLite/logs. Preserve one
shell per grouped canonical IP, protected backup, literal bounded CLI, mandatory
journal, no automatic save after any failed block, Unknown on ambiguous writes,
explicit summary confirmation and current admin/workbook authority checks.
Add synthetic success/denial/secret-redaction/cancel/restart tests and contract/docs.
This manual HTTP adapter is not implemented by the predefined operation service.

Remaining mandatory issue areas (reconcile exact original issue and matrix; this
is not a substitute for its complete acceptance criteria):

- E: manual adapter above; original signed-authority/approval integration gaps;
  executable cancellation/recovery and progress coverage across every supported flow.
- C: policy/version/evidence-keyed compliance saved projections/resources/jobs,
  unable_to_assess semantics and P1–P5; protected backup metadata/artifact APIs/jobs.
- D: historical/orphan reconciliation and complete artifact/dependency ownership;
  safe catalog size summaries for configuration captures/authority artifacts without
  enabling their generic deletion; remaining retention/export/recovery cases.
- A/F: remaining workbook external-edit/conflict/freshness and session/permission
  boundaries; coordinated application/workbook/source/capture/authority restore;
  migration/disk/corruption/concurrency/resource/security diagnostics and deployment
  acceptance; complete released API and independent-client guide.
- Final acceptance: complete applicable regression, scale/security, independently
  safe orchestration tests, OpenAPI equality/docs/anchors/diff checks after the
  last implementation change. Historical 3,999/nine scale are not current proof.

External owner/infrastructure gates remain pending: fresh deployment and coordinated
restore, native Windows/ACL, managed Linux service/TLS/proxy, Teleport authorization/
reachability and owner lab/live acceptance. No controller, live devices, dependency
installation, commit/push/merge/PR, reset/clean or other-worktree action was performed.


Final session evidence: **600 passed in 119.77s (0:01:59)** against unchanged final
source, including the worker-stop regression and actual OpenAPI snapshot equality:

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend*.py tests/test_configuration_execution.py tests/test_configuration_recovery.py tests/test_bulk_configuration_v2.py tests/test_device_execution.py -m 'not scale' --basetemp=outputs/validation/issue170-config-final-evidence-a69d --junitxml=outputs/validation/issue170-config-final-evidence-a69d.xml --maxfail=4 --tb=short
```

Machine-readable JUnit result is preserved at the path above. Final local Markdown
path **and anchor** check: 310 resolved; `git diff --check` passes. No mandatory
remaining feature or final full-suite/scale/external acceptance is marked complete.
Session stops at its practical context boundary with this durable checkpoint;
resume the same worktree at the manual adapter task above, then remaining A–F.

## 2026-11-15 resumed increment — manual execution, compliance/backups, hardening

Original Issue #170 and authoritative backend architecture/implementation plan
were reread; all prior dirty tracked/untracked work was preserved. The prior
600-test baseline was historical evidence, not full issue completion. Used the
supplied host venv and read applicable configuration/documentation/audit skills;
no dependencies, controller, live devices or Git lifecycle operations.

| A–F criterion advanced | Actual implementation and verification |
|---|---|
| E manual protected APIs | Migration0020, `backend/manual_operations.py`; real local profile password verification before summary and again by existing sender; actor-bound, 15-minute exact row/settings digest; admin/CSRF; raw CLI/password never queued or persisted in ordinary application SQLite. Opt-in `serve --manual-profile`; confirmed request executes synchronously under the same Linux worker lock, requiring the managed worker paused. Safe compatibility choice preserves actual password authority rather than fabricating a worker credential. |
| E cancellation/outcomes/recovery | Existing manual sender gains optional boundary authorization/cancellation and export suppression, preserving standalone defaults. One grouped shell/device, backup, no-new-save-after-error, receive capture and Unknown/no-replay rules unchanged. Durable cancel/state journal, row/save/unsafe-cleanup reads, bounded reconnectable SSE; lease-protected recovery/startup and restored manual intent Unknown. Synthetic actual-sender, wrong actor/password/CSRF, changed digest, consumed intent, command cancellation/no save, busy worker, active lease, secret-free storage/logging and password throttling/audit tests. |
| C compliance | Migration0021, `backend/compliance_projection.py`; explicit collector envelope with exact normalized policy content digest, true capture time, evidence hash, source run/position. Only normalized finding fields enter SQLite; raw excerpts remain retained. P1–P5/version isolation/authoritative empty and unable_to_assess, all assessment dispositions/history, offline validated replay. Existing collector/evaluator/vendor resolver reused; HTTP jobs use existing durable shared worker/idempotency/scope/SSE/cancellation. |
| C backups | Migration0022, `backend/backup_metadata.py`; protected fsynced capture files plus verified-device metadata/reference only. Existing collector gains export=False and callbacks for shared jobs; CLI export default preserved. Scoped paginated metadata, separate audited admin-only download, opened-descriptor hash/size/link/root checks, no-store attachment. Backend registration preserves backup protection. Audited offline metadata replay never recaptures or makes protected sources cleanup-eligible. |
| F resource hardening | `backend/request_limits.py`: decoded streamed request-body bound before validation, Content-Length not trusted; fixed correlated413/400 envelopes and access logging without bodies. Default16MiB/configurable1–64MiB; manual8MiB command bound. Manual password denial/throttling audited, five failures/actor/minute; health/queue budget include active manual lifecycle. |

Files added this increment: manual/compliance/backup/request-limit services above,
migrations0020–0022, `tests/test_backend_manual_operations.py`,
`test_backend_compliance.py`, `test_backend_backups.py`,
`test_backend_request_limits.py`. Extended API/CLI/jobs/runs/health/maintenance/
queue limits, existing manual/compliance/backup collectors; migration reconstruction
fixtures in backend cancellation/observation/runs tests now correctly remove later
schema objects before replaying older versions. Updated OpenAPI, foundation/
manual/admin/compliance/backup docs, README/current state/roadmap/API index/devlog.

Focused results: **372 passed in79.76s** collector/manual/backup/extended gate;
**17 passed in7.26s** protected API/events/input-limit gate; **33 passed in13.98s**
post-fix migration/manual-stream gate. Independent fully mocked orchestration
preflight **4 passed in0.03s**. 315 modified-Markdown local paths/anchors resolved;
`git diff --check` passes. Earlier broad gate had four failures (three stale schema
reconstruction fixtures and manual SSE release argument); fixed, focused gates
passed. A later partial gate was explicitly stopped after protected backup replay/
descriptor-ownership review; no completed passing count is inferred for it.

Current refreshed affected gate (must record actual final result):

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend*.py tests/test_configuration_execution.py tests/test_configuration_recovery.py tests/test_bulk_configuration_v2.py tests/test_device_execution.py tests/test_manual_configuration.py tests/test_configuration_backup.py tests/test_vlan_compliance.py -m 'not scale' --basetemp=outputs/validation/issue170-remaining-backend-406f --junitxml=outputs/validation/issue170-remaining-backend-406f.xml --maxfail=4 --tb=short
```

Concurrent applicable synthetic scale gate (record actual result, not inferred):

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_configuration_indexed_pipeline.py tests/test_direct_sqlite.py tests/test_result_index.py -m scale --basetemp=outputs/validation/issue170-remaining-scale-404d --junitxml=outputs/validation/issue170-remaining-scale-404d.xml --tb=short
```

**Still INCOMPLETE; not PR ready.** Next exact implementation action after validating
this increment: inspect existing v1 `ApprovalStore`/signed authority and protected
plan public contracts; implement admin/CSRF HTTP adapters that preserve existing
signing key, digest/expiry/rejection/tamper and secret rejection gates. Do not replace
existing v1 authority with editable v2 review intent. The prior instruction to
implement manual preparation is superseded by this increment, not silently removed.

Continue remaining original scope: D historical/orphan reconciliation, complete
artifact/dependency ownership and protected configuration size/history/recovery;
A workbook external-edit/conflict/freshness/security gap audit; C/E exhaustive new
producer partial-failure/restart/authorization/evidence fixtures and explicit report
exports where supported; F coordinated workbook/application/authority/capture/
retained-source backup/restore, disk/corruption/migration diagnostics, Linux service/
TLS/proxy operational package, independent consumer examples/contract and full
logging/acceptance matrix review. Existing manual confirmation is intentionally a
long synchronous HTTP operation, not a password-bearing durable queue; preserve
its explicit worker-pause and reconnect/no-replay contract in deployment acceptance.
Full applicable regression/security/scale and independently safe orchestration
acceptance must run after all mandatory implementation, not merely this increment.
Owner fresh-install, native Windows/ACL, managed service/TLS/proxy/Teleport and
lab/live/coordinated-disaster-recovery validations remain pending, never passed.

Refreshed final increment affected gate: **975 passed in229.13s (0:03:49)**,
JUnit `outputs/validation/issue170-remaining-backend-406f.xml`. This includes actual
OpenAPI equality, new protected backup metadata replay, audit-commit descriptor
cleanup and manual state SSE. Source remained unchanged throughout the gate;
concurrent scale execution means this timing is not a dedicated performance
benchmark. Earlier partial gate403c was stopped deliberately after code review;
only the completed406f result is counted. This is the complete selected affected
gate, not the full repository/final issue acceptance suite.

Continued into F during scale validation: reviewable Linux API/worker systemd units,
routing-reference example and nginx TLS/SSE/body-limit configuration now exist in
`deployment/`. The proxy logs safe scalar outcomes including pre-app failures,
without query/header/body data. Units match actual CLI, use non-root/private state/
read-only source and same managed database/worker ownership; manual stays opt-in.
`tests/test_backend_deployment.py`: **2 passed in0.39s**, subprocesses only invoke
local CLI `--help`. No daemon installed/started. The 975 affected gate preceded
only these deployment files/tests/docs; application Python source is unchanged.
Systemd/nginx target-host syntax/runtime/TLS/certificate/permission/restore tests
remain owner-dependent. See foundation Linux package section for exact steps.

### Context-boundary handoff for this increment

**INCOMPLETE — RESUME REQUIRED.** All previous and new tracked/untracked work is
preserved in this exact worktree. Latest application-source affected gate975 passes,
new deployment checks2 passes, mocked preflight4 passes, actual OpenAPI equality
passes, modified-Markdown path/anchor check320 passes and diff whitespace passes.
No final full repository acceptance has been run or claimed. New deployment tests
were added after the975 gate; they passed separately without application changes.

Scale command404d completed before handoff: **9 passed,90 deselected,6 warnings
in753.97s (0:12:33)**, including 1500-target cases. JUnit evidence:
`outputs/validation/issue170-remaining-scale-404d.xml`. Warnings concern existing
record_property/xunit2 formatting, not assertion failures. All session test
processes have finished. Preserve these artifacts; later source changes require
appropriate fresh validation rather than inferring permanent acceptance. No
supervisor or automatic subsequent session is claimed.

Next implementation remains the guarded v1 signed planning/approval HTTP adapter.
Source review completed: `configuration.create_plan`/`ChangePlan`/save/load and
`ApprovalStore.decide/verify` in `configuration/approvals.py`; v1 remains offline,
fixed dry-run and non-executable. Preserve the real separate approval.key and
signed transaction/history chain, exact plan digest/expiry/rejection/tamper checks.
An authenticated backend actor must supply the signed actor identity, not request
labels. Add durable audit intent/completion and reconciliation for cross-store
approval writes; a completion failure must not quietly lose or repeat an authority
mutation. GET verification must not create/recreate missing authority. Use canonical
SQLite inventory snapshots for plan creation without SSH, immutable private plan
artifacts and no caller-selected paths. Test unauthorized/no-artifact, digest/
identity/source validation, secret rejection, expired/rejected/missing-key/tampered
records, interrupted approval recording and idempotent recovery before advertising
support. Existing v2 review and predefined/manual execution are distinct contracts.

Then continue all remaining D/A/C/E/F requirements listed above; prioritize
historical/orphan and protected artifact ownership/size/recovery, coordinated full
installation backup/restore, diagnostic failure/concurrency/security scenarios,
complete consumer/deployment package and original acceptance cross-check. Do not
restart completed inventory/core/MAC/manual/compliance/backup implementations.
Pending owner-managed host/live checks remain explicitly pending. No commit/push/
PR, installation, controller, live-device, reset/clean or other-worktree actions.


Final increment summary: affected regression975; synthetic scale9; independent
safe mocked preflight4; deployment configuration/CLI2 all passed. OpenAPI equality,
320 local Markdown paths/anchors and diff checks passed. No mandatory remaining
signed-authority/reconciliation/restore/diagnostic/final-acceptance gap is closed by
these counts. Resume at the exact v1 adapter action above. **INCOMPLETE — RESUME REQUIRED.**

## 2026-11-15 continuation — signed authority, coordinated restore, reconciliation

Preserved the complete pre-existing dirty worktree. Reread Issue170, current tracker,
AGENTS, applicable configuration/documentation skill contracts, original authority
and related source/tests. Supplied host dependencies import; no install/controller/
live device/Git lifecycle/other-worktree operation.

| Scope | Implemented evidence in this continuation | Acceptance limits |
|---|---|---|
| E signed legacy authority | Migration0023; `backend/legacy_approvals.py`; canonical offline immutable v1 plan creation/get; actual authenticated actor; admin/CSRF signed decisions/history/verification; exact operation binding, original signing key/history/digest/expiry/rejection, transactional duplicate prevention, committed app intent and cross-store completion reconciliation. Original v1 remains fixed dry-run/non-executable; v2 review/apply distinct. | Original OS-admin whole-authority replacement/rollback limitation remains. No key/history recreation on GET or missing previously signed authority. |
| Recovery | `backend/service_lifecycle.py` adds Linux managed API ownership; `installation_backup.py` and local backup-installation/restore-installation commands bundle private data/outputs, snapshot SQLite components, validate hashes/schema/FKs/signed key-history pairs, exclusive new-root restore, relocate internal artifact references, revoke sessions, preserve cancellations/Unknown/no replay. Services/CLI writers must be stopped; API/worker/source/workbook/application reservations enforce managed exclusion. | Matching release/source/venv and external TLS/Teleport/host configuration provisioned separately. Custom out-of-installation assets require owner coordination. Host/DR drill not performed. |
| D recovery/catalog | `run_reconciliation.py`: bounded trusted-root discovery and fingerprint-bound explicit audited adoption; physical source IDs preserved, no observations imported. Source lease and current authorization prevent active/stale/unauthorized adoption. Protected size inspection accepts legitimate summaries/journals/captures without deletion authority. | At most500 candidates/10000 visited entries, truncation explicit. Out-of-run protected artifact/dependency ownership and aggregate sizes still require complete owner integration; no installation-wide size claim. |
| Protected report recovery | Existing offline manual/execution/backup failure renderers integrate with durable ExportService for named admin-only protected report types. Other protected exports remain refused; protection/Unknown preserved, no network, existing publication/digest/audit recovery reused. | Workbook capture links retain original filesystem semantics; this is not arbitrary linked-file download authorization. |
| F diagnostics | Shared safe `job_diagnostics.py` correlates predefined/manual/observation execution lifecycle/exception chains and output-neutral diagnostic failures; mandatory app audit remains separate. Read-only signed authority validation API preserves legacy compatibility. | Complete known HTTP-error diagnostic metadata audit, global request admission and all remaining release/host criteria still need acceptance review. |

New source: `legacy_approvals.py`, `installation_backup.py`, `service_lifecycle.py`,
`run_reconciliation.py`, `job_diagnostics.py`, migration0023. Extended backend API,
CLI, registry, report exports, configuration operation/observation/manual diagnostics,
original ApprovalStore optional operation IDs/read-only history/validate, and backup
renderer optional existing-spool input. Updated old migration reconstruction fixtures
for0023 and added corresponding backend authority/backup/reconciliation/diagnostic
suites. New docs include actual OpenAPI, foundation contract, offline v1 authority,
admin guide and November devlog. Existing prior work is not reset/replaced.

Focused evidence across bounded batches:50 legacy/original plan;78 legacy/migration/
plan;13 signed/install recovery;58 authenticated restore/plan;16 protected size;
11 discovery/adoption/restore;129 protected exports/backup/manual;33 configuration
diagnostic/lifecycle;285 backend/legacy/catalog gates passed at their recorded source
snapshots. Not inferred to be final whole-issue acceptance.

First expanded non-orchestration run513m: **4084 passed,1 failed,9 deselected,
4 warnings in648.05s**. Real compatibility defect: a successful serial-less backup
capture tried publishing an unverified canonical backup identity. Fixed capture
producer eligibility (also compliance) to require verified vendor/serial before
emitting extension envelopes. Existing CLI capture/failure workbook still succeeds;
no fake identity/publishing bypass. Production-path regression now explicitly checks
no canonical backup metadata is fabricated. Post-fix focused gate516p:
**173 passed in41.94s**. Nine scale cases514n passed in763.80s before this last guard
fix, so fresh final-increment suites are running below; do not count old scale as
final-source proof.

Safe orchestration inspection: preflight/lifecycle/Codex-runner unit functions use
mocked GitHub/process actions and local temp fixtures; controller and real Git
lifecycle tests excluded. Safe unit gate519s: **40 passed,8 deselected in0.11s**;
preflight alone4 passed in0.02s. The8 excluded tests require an OS temp directory
outside Git: this environment has a read-only `/tmp/.git` marker, and existing
safety guard correctly refuses it. Earlier unfiltered unit selection had40 passes/
8 such failures. Do not alter/remove the marker, bypass safety or claim these8
passed. A suitable owner-approved non-Git writable OS temp root is required.

Current post-final-collector-fix source freeze gates (record actual completion):

```bash
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests --ignore-glob='tests/test_orchestration*' -m 'not scale' --basetemp=outputs/validation/issue170-full-after-identity-fix-517q --junitxml=outputs/validation/issue170-full-after-identity-fix-517q.xml --maxfail=5 --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_configuration_indexed_pipeline.py tests/test_direct_sqlite.py tests/test_result_index.py -m scale --basetemp=outputs/validation/issue170-scale-after-identity-fix-518r --junitxml=outputs/validation/issue170-scale-after-identity-fix-518r.xml --maxfail=2 --tb=short
```

### Exact remaining work after this increment

**INCOMPLETE — not PR review ready.** The old next-action to implement signed legacy
adapters is superseded by actual implementation above. Continue remaining original
A–F acceptance rather than recreating completed APIs.

Next exact task found in acceptance audit: complete durable backup failure-attempt
projection for *verified* devices. Today successful metadata is stored, failures
remain in retained spool/job outcomes, but backup capture failure after verified
identity does not retain that identity in an explicit attempt envelope/saved-resource
latest-attempt status. Add a normalized safe attempt envelope (no capture contents
or credentials), durable idempotent receipt/history and current latest-attempt saved
metadata, preserving good previous backups and monotonicity. Unverified/serial-less
capture remains usable for CLI without inventing canonical identities. Test known-
identity capture/write failure, failure after success, stale replay/receipt, identity
replacement and unknown identity, no auto-Excel HTTP, cancellation/restart and scope.
Update OpenAPI/docs and rerun appropriate tests.

Then D: finish ownership/dependency/size/recovery integration for protected associated
artifacts outside source run directories, ensuring no cleanup of unrelated files or
signed/configuration evidence. F: add/verify bounded global HTTP admission (body/SSE/
queue bounds exist), complete sanitized known-error/job/exception correlation and
release consumer/deployment checks. A: explicitly reconcile existing workbook external-
edit/conflict/freshness and current scope/session tests against all original criteria;
record evidence instead of treating older blanket pending lists as implementation
requirements. Audit every original Phase1–8/A–F row, close remaining executable gaps,
then freeze and run complete applicable regression/scale/security/contract/docs/
independently safe orchestration. Owner fresh install, native Windows/ACL, Linux
service/TLS/proxy/Teleport and lab/coordinated DR remain pending; no live/production
validation is claimed. No automatic supervisor/future session is claimed.

Post-fix full non-orchestration gate517q completed against unchanged application
source: **4085 passed,9 deselected,4 warnings in681.85s (0:11:21)**.
Evidence `outputs/validation/issue170-full-after-identity-fix-517q.xml`.
Warnings are existing record_property/xunit2 formatting. The first513m backup
compatibility failure is superseded by this passing post-fix gate. The separate current-source scale518r gate completed: **9 passed,90 deselected,
6 warnings in791.49s (0:13:11)**. Evidence
`outputs/validation/issue170-scale-after-identity-fix-518r.xml`. Warnings concern
existing JUnit property formatting. Both final-increment test processes finished;
no running validation process or inferred future result remains.

Remaining-F audit detail for continuation: the HTTP factory supports a server-
configured Teleport readiness callback, but managed `serve` does not yet expose a
transport-only profile option/wire that callback. Add a validated server-owned
transport profile/readiness wiring without enabling manual execution or automating
login. Also move expensive login password verification off the ASGI event task
through the existing threadpool interface when implementing global request
admission; preserve durable rate/session/audit semantics and test concurrency,
cancellation/disconnect and logging behavior. Do not weaken current safety to make
infrastructure-blocked orchestration tests pass.


### Practical context-boundary continuation checkpoint

**INCOMPLETE — RESUME REQUIRED.** Preserve this exact worktree and every existing
tracked/untracked file. Completed signed v1 adapters, coordinated offline private
installation recovery, explicit history reconciliation, protected report exports,
protected size inspection, configuration diagnostics and serial-less CLI publication
compatibility fix are recorded above. Do not repeat them. Latest unchanged-source
non-orchestration regression4085 passes and scale9 passes; safe independent units40
pass with8 infrastructure-blocked cases explicitly excluded. OpenAPI equality is
part of the passing full gate;325 local Markdown paths/anchors and diff checks pass.
No controller/Git lifecycle/install/live or production service action occurred.

The next exact implementation task remains verified-device backup failure-attempt
projection described above, then protected out-of-run artifact ownership, global
HTTP admission/login isolation/transport-only readiness, remaining known-error
correlation and full original acceptance review. Keep signed authority fixed dry-
run and actual password/backup/digest/save/Unknown/no-replay contracts unchanged.
After further source changes rerun relevant gates, then final complete regression/
scale/safe orchestration/contract/docs/security/deployment checks after all mandatory
implementation. Existing current full/scale passes are a strong baseline, not
proof the still-open criteria are complete. Owner install/Windows/TLS/Teleport/lab/
DR and8 blocked external-temp cases remain pending. No automatic supervisor or
subsequent session is claimed.


## Final acceptance closure — 2026-11-15

**IMPLEMENTATION COMPLETE — PR REVIEW READY.** The current A–F/phase1–8 matrix
above and [complete requirement report](issue-170-pr-readiness.md) supersede all
historical pending implementation/next-task entries. No mandatory implementation
or independently executable acceptance criterion remains open.

Final changes include migrations0024/0025, durable verified backup failure-attempt
history with atomic audit/replay, producer-owned protected artifacts and cross-account
denials, bounded HTTP admission/absolute body deadlines, offloaded authentication,
explicit-schema managed startup, transport-only readiness and cookie/CSRF OpenAPI.
Source/test/deployment/dependency freeze records136 SHA256 fingerprints in
`outputs/validation/issue170-frozen-source-624x.json`; all remained unchanged through
the final suites. Documentation-only closure follows that freeze.

Final executed commands used the supplied existing interpreter, no installations:

```bash
TMPDIR=/var/tmp/issue170-safe-units-602b PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests -m 'not scale' --basetemp=outputs/validation/issue170-frozen-regression-624x --junitxml=outputs/validation/issue170-frozen-regression-624x.xml --maxfail=5 --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_configuration_indexed_pipeline.py tests/test_direct_sqlite.py tests/test_result_index.py -m scale --basetemp=outputs/validation/issue170-frozen-scale-625y --junitxml=outputs/validation/issue170-frozen-scale-625y.xml --maxfail=2 --tb=short
```

- Complete non-scale regression: **4191 passed,9 deselected in801.90s**;4 existing
  JUnit `record_property` format warnings. Includes all94 mocked orchestration units.
- Scale: **9 passed,90 deselected in859.23s**;6 existing JUnit-format warnings;
  includes1500-target cases. Total unique passing tests: **4200**.
- Independent mocked orchestration selection: **94 passed in0.31s**, XML
  `outputs/validation/issue170-mocked-orchestration-final-617q.xml`; included in4191,
  not additional unique tests. Both final full/scale processes exited successfully;
  XML independently confirmed zero failures/errors/skips.
- The eight previously blocked cases actually passed. The environment's read-only
  `/tmp/.git` marker correctly triggered the existing containment guard. Approved
  private `/var/tmp/issue170-safe-units-602b` was verified outside Git worktrees;
  `TMPDIR` selects it without changing or bypassing production safety protections.
  All operational Git/GitHub/Codex actions in these unit cases are mocked; the
  operational controller was never launched.
- OpenAPI exact equality, authorization/audit/recovery/deployment/security cases
  passed in the complete suite. Markdown paths/anchors, `git diff --check`, frozen
  fingerprints, proposed-file paths and high-confidence credential scan passed.
  No runtime data/outputs/venv/cache files are proposed for inclusion.

External owner gates remain explicitly pending: clean dependency installation,
native Windows/ACL qualification, actual service/TLS/proxy/Teleport configuration,
controlled vendor lab execution and operational backup/restore DR drill. Synthetic
tests do not certify these environments. No live devices/production services,
commits/pushes/PR creation/merge or controller lifecycle actions occurred.

**Next exact action:** owner/Atlas review of the linked acceptance report and its
recommended PR title/body, followed only by separately authorized lifecycle work.
No further implementation-resume task or automatic supervisor is asserted.


## Independent pre-PR review — 2026-11-15

**CHANGES REQUIRED.** The [independent review](issue-170-independent-review.md)
supersedes the earlier unconditional closure: one high and two medium resource/
concurrency findings were reproduced offline. Source/test files remain unchanged;
historical full-suite results remain valid for their scenarios, not these gaps.
The requested exhaustive all-file semantic review is still incomplete. Next: finish
that review, correct login writer-lock/event-loop starvation, export FIFO blocking
and early-send descriptor leaks, add focused tests, then repeat final acceptance.
Draft review is reasonable with explicit known blockers; merge/deployment approval
is not given. No Git lifecycle operation occurred.


## Continuation checkpoint — review corrections, 2026-11-15

**INCOMPLETE — RESUME REQUIRED.** All previous source/work is preserved. This
checkpoint supersedes earlier next-task and unconditional PR-ready statements.
The original Issue170 was retrieved with gh; authoritative scope remains unchanged.

### Completed this continuation

1. Original high auth writer contention: short durable attempt/audit reservation;
   no DB connection while PBKDF2; final atomic account ID/hash/role/disabled recheck;
   process-wide four-slot nonwaiting login admission. Existing per-name throttle,
   session/CSRF/password protections remain. Account administration offloaded.
2. Original export FIFO finding: O_NONBLOCK/O_NOFOLLOW; regular/single-link/current
   process-owner/256MiB size validation; bounded hashing and post-read inode/path/
   size/mtime/ctime checks. Existing containment/ownership/audit retained.
3. Original descriptor finding: exports reuse descriptor-owning FileStreamResponse
   with custom generator, keeping per-chunk live session/scope authorization and
   safe error diagnostics. Header/body/read/cancel/disconnect/revocation/success
   regressions prove closure. Actual endpoint revocation stops after first chunk.
4. Additional high workbook race found and fixed: stale HTTP admin authorization
   after waiting on workbook lock. Optional trusted mutation authorization callback
   is checked in both intent and publication writer transactions; replacement,
   current-role check and publication audit share the writer reservation. HTTP
   workbook operations are offloaded; existing trusted local Python defaults stay
   compatible. Tests cover both check boundaries and real lock-wait revocation.
5. Current semantic review is recorded per file/hash/scope in
   [reviewed-file checklist](issue-170-reviewed-files.md):56 checked entries.
   The rest remain unchecked; no claim of exhaustive review is made. A stale
   projection module docstring was corrected. No new out-of-scope feature added.

### Changed in this continuation

Source: backend/security.py, run_exports.py, file_response.py, api.py, workbook.py,
projection.py (docstring only). Tests: new test_backend_review_fixes.py (23 cases)
and test_canonical_inventory.py (existing sandbox selector helper for real async
login). Documentation: independent review, PR-readiness report, this tracker,
new reviewed-file checklist, backend-v1 guide, CURRENT_STATE and November devlog.
Original uncommitted files and all previous migrations remain intact.

### Verification actually performed

- 75 focused tests passed in12.88s: review-corrections-626.xml (before workbook fix).
- 280 backend/canonical/catalog tests passed in70.29s: review-expanded-628.xml
  (before workbook fix).
- 33 review/workbook/authorization tests passed in4.72s: workbook-review-630.xml.
- **283 backend/canonical/catalog tests passed in70.83s** after the final source
  change: review-expanded-631.xml. Includes exact OpenAPI equality and relevant
  authorization/audit/recovery cases. XML lives under outputs/validation/ with
  issue170- prefixes; ignored evidence is not proposed commit content.
- Original synthetic failure conditions now have deterministic passing regression
  cases (paused hash allows another writer; FIFO rejected without writer; header
  send closes descriptor). No throughput/live/proxy benchmark is claimed.
- Earlier627/diagnostic runs were interrupted at a sandbox selector wakeup stall;
  no passing total is claimed. Using the existing run_scenario helper in canonical
  HTTP tests resolved it; login/DB work remains real.
- Markdown references/anchors and git diff --check pass at the recorded snapshots.
  No dependency installs, controller execution, live devices/production services
  or Git/GitHub lifecycle mutation occurred.

### Exact remaining work / next action

1. Resume **full api.py semantic review from line1**, including every request/
   response model, route, authorization/offload boundary, errors/access/SSE and
   secrets contract; selected routes were examined but the file is still unchecked.
2. Review every remaining unchecked checklist entry. Prioritize protected ownership,
   configuration execution/manual/legacy approval, coordinated restore and remaining
   integration changes, then test sufficiency, deployment and all changed docs.
   Checked hashes identify carried-forward evidence; invalidate any checked entry
   whose contents change. Checklist itself must be checked for inventory completeness
   at final closure; new/modified documentation also needs final review.
3. Fix additional confirmed defects within Issue170 and add relevant regressions.
   No original three finding remains without an implemented correction; broader
   review may discover more. Do not reimplement the completed fixes.
4. Only when review/corrections are complete freeze source/tests anew and run the
   full non-scale suite, all9 scale cases and all94 safe mocked orchestration
   units using a verified private TMPDIR outside all Git worktrees (previously
   approved /var/tmp/issue170-safe-units-602b). Use new unique basetemp/XML names;
   never let pytest erase previous evidence. No operational controller is needed.
5. Recheck OpenAPI equality, Markdown links/anchors, source fingerprints, candidate
   paths/secrets, diff integrity, acceptance matrix and PR title/body. The old
   624x freeze/4200-test total does not certify the newly changed source/tests.
6. Owner clean install/native Windows/ACL/TLS/proxy/Teleport/lab/actual DR gates
   remain pending and unclaimed. No commit/push/PR is authorized.

No automatic next session/supervisor is claimed. Continue this exact worktree.


## Final review/freeze checkpoint — 2026-11-15

All166 modified/untracked files are reviewed and inventoried, carrying forward the
verified56 prior reviews. Current semantic scope/notes are in the reviewed-file
checklist. No confirmed blocking finding remains. Additional API fixes before
freeze: offload collection submission workbook/DB waits, return401 if a just-issued
session was revoked before response, preserve secure password-change deletion
cookie attributes. New tests passed with the focused72-test gate in7.84s.
Documentation inconsistencies were corrected; historical increments remain labelled.

Source/tests/schema/deployment/dependency/test configuration freeze:142 SHA256 entries
in outputs/validation/issue170-final-source-632.json. Final whole non-scale regression
633 and9-case scale634 are running against this freeze. Independent all-mocked
orchestration635 completed:94 passed in0.32s. Original private TMPDIR containment
verified including every parent; no guard changed or operational controller run.

If interrupted: preserve the active gate evidence, inspect outputs/validation/
issue170-final-regression-633.xml and issue170-final-scale-634.xml for actual final
results; do not claim passed if processes did not finish. Then verify frozen142
fingerprints, all candidate/checklist coverage and Markdown references/diff/secret/
path checks; update reports/current state/devlog with actual final results. No source
changes after freeze are authorized merely for documentation. If a real defect or
failed test requires a source correction, invalidate this freeze and rerun required
final gates. No commit/push/PR/merge/install/controller/live action is permitted.


## Final independent review and executable acceptance closure — 2026-11-15

**IMPLEMENTATION COMPLETE — PR REVIEW READY.** This closure supersedes every
historical incomplete/next-task checkpoint above. All166 proposed files are
reviewed/accounted for in the reviewed-file checklist. No confirmed blocking defect
or mandatory implementation/executable acceptance gap remains. The acceptance
matrix and independent review report record source/test/contract evidence.

Corrections preserve every previous implementation. The three original review
findings and additional workbook race are fixed/tested, as are final API submission
blocking and immediate session-revocation error handling. Source/tests were frozen
before final acceptance; all142 manifest632 hashes remain unchanged afterward.
Only review/evidence documentation changed during/after final validation.

Final exact executed gates (existing supplied interpreter; no installs):

```bash
TMPDIR=/var/tmp/issue170-safe-units-602b PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests -m 'not scale' --basetemp=outputs/validation/issue170-final-regression-633 --junitxml=outputs/validation/issue170-final-regression-633.xml --maxfail=5 --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_configuration_indexed_pipeline.py tests/test_direct_sqlite.py tests/test_result_index.py -m scale --basetemp=outputs/validation/issue170-final-scale-634 --junitxml=outputs/validation/issue170-final-scale-634.xml --maxfail=2 --tb=short
TMPDIR=/var/tmp/issue170-safe-units-602b PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_orchestration_v2_preflight.py tests/test_orchestration_v2_lifecycle.py tests/test_orchestration_v2_codex_runner.py tests/test_orchestration_v2_git.py tests/test_orchestration_v2_controller.py --basetemp=outputs/validation/issue170-final-mocked-635 --junitxml=outputs/validation/issue170-final-mocked-635.xml --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_review_fixes.py --junitxml=outputs/validation/issue170-final-findings-636.xml --tb=short
```

- Non-scale: **4216 passed,9 deselected,4 existing JUnit warnings in748.30s**.
- All scale: **9 passed,90 deselected,6 existing JUnit warnings in788.74s**.
- Independent mocked orchestration: **94 passed in0.32s**, including all eight
  formerly blocked tests. These94 are also included in4216.
- Independent findings: **25 passed in3.60s**, also included in4216.
- **4225 unique passing tests**. Every process exited0; XML independently confirms
  zero failures/errors/skips. All9 collected scale cases were selected.
- OpenAPI equality, relevant security/audit/recovery/deployment cases passed in the
  full gate.142 frozen hashes, all166 candidate/checklist coverage, Markdown paths/
  anchors, high-confidence credential scan, scoped proposed paths and diff checks
  passed. Ignored outputs/data/venv/cache/temp artifacts are not PR content.

Owner clean-install/native Windows/ACL, actual systemd/TLS/proxy/Teleport/lab and
coordinated DR acceptance remain external and unclaimed. They are disclosed owner
release gates, not falsely passed synthetic validations. No operational controller,
live devices/production services, dependency installation, commits/pushes/PRs/merges
were used. The same existing Issue/worktree and prior work remain intact.

**Next exact action:** owner/Atlas reviews the ready report and recommended PR
metadata, followed only by separately authorized controller/GitHub lifecycle work.
There is no remaining implementation-resume task or automatic supervisor claim.


## Atlas final revision checkpoint — 2026-11-16

All three Atlas corrections are implemented and reviewed on the existing worktree.
Shared bounded immutable delivery snapshots and live guard through the final ASGI
send cover backups, producer artifacts and report exports. Hash/copy work is outside
writer reservations; current metadata/authority and mandatory audit recheck atomically.
Current A–F acceptance matrix and exact pending owner commands are in PR readiness.
Published review scope was166 latest-revision versus181 cumulative files; the15
prior files are explicitly reviewed. Current cumulative scope183 adds2 new modules.

Affected337-case gate passed in88.94s (640);91 current security/contract/deployment
cases passed in23.55s (641). Initial freeze642/full643/scale644 were invalidated and
stopped when final-send protection was extended to report exports too. Full643
reported350 passing cases before KeyboardInterrupt and exited2; scale644 exited130;
neither is a final pass. Independent mocked645 passed94 in0.28s and findings646
passed78 in24.63s at that earlier snapshot; repeat them for the corrected freeze.
No old evidence was overwritten. No controller code/operation or live activity.

Next: complete focused647 after the buffered export revocation case, verify all
source/docs/cumulative review entries, freeze648, then run full non-scale649,
all9 scale650, mocked651 and findings652 against unchanged source. All evidence
paths are new under outputs/validation/ with issue170-atlas- prefixes. Use the
existing owner interpreter/PYTHONPATH and verified private non-Git TMPDIR for
mocked orchestration. Finish XML exit/count/duration checks, source fingerprints,
OpenAPI/docs anchors, scope/credential/diff checks and final reports. No commit,
push, merge, PR/Issue lifecycle, installs, controller or live-device operations.


## Corrected Atlas acceptance running — 2026-11-16

All implementation/review/documentation corrections are complete. All A–F criteria
were rechecked without reducing scope;183 cumulative files reviewed (181 at published
8bcbadc =166 latest +15 earlier, plus2 new Atlas modules). Focused647 passed125
in29.95s after the final buffered-export guard fix. No source edits after freeze648.

Current immutable155-file source/test/schema/deployment/configuration manifest:
outputs/validation/issue170-atlas-freeze-648.json. New final gates:

- Full non-scale649: active exec session85030, XML issue170-atlas-regression-649.xml.
- All9 scale650: active exec session58708, XML issue170-atlas-scale-650.xml.
- Independent mocked651: **94 passed in0.29s**, exited0; XML issue170-atlas-mocked-651.xml.
- Existing/new findings652: active exec session35175, XML issue170-atlas-findings-652.xml.

Paths are beneath ignored outputs/validation/. Supplied owner interpreter and
PYTHONPATH=src were used; full/mocked runs select verified private non-Git TMPDIR
/var/tmp/issue170-safe-units-602b. No containment checks were bypassed. No controller
source modified or operational controller invoked. Earlier643/644 interrupted
runs are not final acceptance; evidence remains intact.

If interrupted, first inspect current sessions/XML for actual completion (do not
infer pass from a partial XML or progress dots), verify155 frozen fingerprints,
then record exact exit/count/durations. Verify schema equality/docs links/anchors,
183-file cumulative checklist, credential/unexpected-file/path/diff integrity, and
update readiness/independent review/current state/November devlog. Only after all
final gates pass restore IMPLEMENTATION COMPLETE — PR REVIEW READY. No commits,
pushes/merges/PR/Issue lifecycle, installs or live/production operations authorized.
Owner clean-install/native Windows/ACL/systemd/TLS/proxy/Teleport/lab/DR remain
pending; exact owner commands are in the readiness report. No auto-resume promise.


## Final Atlas consolidated acceptance closure — 2026-11-16

**IMPLEMENTATION COMPLETE — PR REVIEW READY.** This closure supersedes all earlier
in-progress/continuation states. All three Atlas findings and every approved A–F /
phase1–8 implementation/executable criterion are satisfied. Current readiness report
contains complete matrix, per-finding resolution, actual tests, exact owner commands
and retained limitations. No scope was dropped or split into another Issue/PR.

Cumulative review is183 local candidate files, not merely the166 in the previous
latest revision. Published head8bcbadc contains181 cumulative files (15 earlier
foundation/dependency/migration/resolver/logging/index/test files explicitly reviewed).
Two new Atlas modules bring local scope to183. All155 non-Markdown hashes from
freeze648 remain unchanged; only final documentation/evidence updates followed.

Final commands (owner-provided interpreter, worktree PYTHONPATH; no installs):

```bash
TMPDIR=/var/tmp/issue170-safe-units-602b PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests -m 'not scale' --basetemp=outputs/validation/issue170-atlas-regression-649 --junitxml=outputs/validation/issue170-atlas-regression-649.xml --maxfail=5 --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_configuration_indexed_pipeline.py tests/test_direct_sqlite.py tests/test_result_index.py -m scale --basetemp=outputs/validation/issue170-atlas-scale-650 --junitxml=outputs/validation/issue170-atlas-scale-650.xml --maxfail=2 --tb=short
TMPDIR=/var/tmp/issue170-safe-units-602b PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_orchestration_v2_preflight.py tests/test_orchestration_v2_lifecycle.py tests/test_orchestration_v2_codex_runner.py tests/test_orchestration_v2_git.py tests/test_orchestration_v2_controller.py --basetemp=outputs/validation/issue170-atlas-mocked-651 --junitxml=outputs/validation/issue170-atlas-mocked-651.xml --tb=short
PYTHONPATH=src /home/maxlee/Projects/OrbitFlow-Evo/.venv/bin/python -m pytest -q tests/test_backend_review_fixes.py tests/test_backend_atlas_downloads.py --junitxml=outputs/validation/issue170-atlas-findings-652.xml --maxfail=3 --tb=short
```

Results:4270 passed/9 deselected/4 existing JUnit warnings in775.78s; all9 scale
passed/90 deselected/6 existing JUnit warnings in794.04s;94 mocked units passed
in0.29s;79 finding cases passed in25.20s. All exit0 and XML zero failures/errors/
skips.4279 unique tests;94 and79 selections overlap4270. No double counting.
Earlier invalid643 exited2 after350 passing cases/KeyboardInterrupt;644 exited130.
They were stopped for the final buffered-export guard correction and are not passes.
All new evidence uses fresh paths; old evidence remains intact.

Implementation: shared live final-send authorization for backups/artifacts/exports;
service-owned regular/single-link/size/path/inode/timestamp validation; bounded private
immutable snapshots; no source hashing/copying in writer reservations; current
metadata/permissions and audit rechecked atomically; bounded atomic reconciliation;
portable supported CLI code.54 new deterministic Atlas cases plus25 previous review
regressions cover slow-prefetch logout/expiry/password/role/disablement (including
surviving session rows), growth/replacement/content/truncation/limits/special files/
links/ownership, immutable transmitted bytes, DB contention, audit and descriptor
failures. No new execution engine or independent device worker pool.

Cumulative checklist, OpenAPI equality, documentation references/anchors,155 source
fingerprints, scoped text-only candidate paths and git diff integrity passed.
Credential scan had one unchanged invalid synthetic PEM fixture at aggregation
sanitization test line118; it was classified and retained, with no unexpected
credential/private/temp/binary artifact found. No production key/output was exposed.

Host-executed evidence is not independent GitHub CI or owner qualification. Owner
clean installation/native Windows/ACL/systemd/TLS/proxy/Teleport/controlled vendor
lab/real DR remain pending; exact commands and limitations are in readiness.
This Atlas revision is uncommitted/unpushed. No controller invocation/modification,
new branch/worktree/Issue/PR, package install, live/production or GitHub mutation.

**Next exact action:** owner reviews the consolidated local revision and separately
authorizes commit/push on codex/issue-170 / existing draft PR171. Do not run or
troubleshoot the unreliable controller; its repair is separate. No merge/Issue
closure is authorized. No remaining mandatory implementation/executable task and
no automatic follow-up supervisor/session are asserted.
