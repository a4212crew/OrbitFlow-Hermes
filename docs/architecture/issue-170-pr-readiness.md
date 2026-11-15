# Issue #170 PR readiness and acceptance report

Status: **IMPLEMENTATION COMPLETE — PR REVIEW READY**.
All mandatory implementation and executable acceptance criteria passed against
frozen source/tests after the completed semantic review of all166 candidate files.
The [review checklist](issue-170-reviewed-files.md) and
[independent review](issue-170-independent-review.md) record coverage and corrections.
No confirmed blocking finding remains. Owner installation/deployment/live acceptance
remains external; no commit, push, merge or PR creation was performed.

## Implementation summary

One integrated backend program provides canonical initially empty SQLite inventory,
normalized scoped persistent observations, retained evidence and history, local
accounts/device scopes/workbook authority, durable jobs/SSE, protected existing
planning/approval/manual/predefined execution, and single-host operations/recovery.
Existing deterministic vendor capabilities/shared transport/execution are reused.
Saved GETs never connect; HTTP collections do not automatically export Excel.

Independent-review closure additionally isolates login hashing from DB writers with
atomic account rechecks and bounded admission, protects workbook publication against
revocation, validates exports nonblocking with bounded hashing, owns stream descriptors
on every exit, and offloads collection submission. Verified regressions cover these
and immediate post-login revocation.

Final closure adds verified backup failure attempts and atomic audit/replay receipts;
producer-owned protected artifacts with administrator-only integrity-checked access;
HTTP admission/body deadlines, asynchronous login verification, transport-only
readiness wiring; and a complete cookie/CSRF-aware API v1 OpenAPI contract.

## Complete acceptance matrix

“Implemented” describes source and deterministic evidence; external owner gates
are listed separately and are never inferred from synthetic tests.

| Requirement / phases / slices | Implementation evidence | Deterministic evidence / acceptance |
|---|---|---|
| Canonical empty state, no historical observation backfill (1/A) | ApplicationDatabase/Alembic; canonical SqliteInventoryStore/factory | test_canonical_inventory, test_backend_foundation, test_direct_sqlite |
| Stable verified identity, aliases/replacement/conflicts, legacy JSON/plan compatibility (1/A) | Shared inventory resolver/reconciliation and explicit legacy path support | test_inventory_refresh, test_canonical_inventory, test_configuration_plans |
| Workbook target/credential authority, serialized atomic audited administration and external-edit recovery (1,4,5/A) | WorkbookTargets and publication journal; target APIs expose membership only | test_backend_workbook, test_backend_authorization, test_backend_review_fixes; transaction-bound current-admin publication and production-path credential redaction |
| Core normalized interfaces/forwarding/VLAN, public bridge_domain_id, independent completeness/empty/scope/generation P1–P5 (2/B) | projection/producers/reporting and retained capture envelopes | test_backend_producers, test_backend_core_jobs, inventory/vendor/model regressions |
| Exact/full/VLAN MAC fidelity and legitimate duplicates (3/C) | MAC/VLAN scope producers/projection/resources/jobs | test_backend_mac_projection, test_backend_mac_jobs, test_backend_vlan_mac |
| Policy/version/evidence-keyed compliance, unable_to_assess and retained findings (3/C) | ComplianceProjection and original compliance evaluator/collector | test_backend_compliance, test_vlan_compliance, methodology/vendor regressions |
| Verified backup successes/failures, monotonic latest attempts, no false identity, protected file references (3/C) | BackupMetadata, migration0024, explicit attempt/capture envelopes and atomic audit | test_backend_backups: failure after success, replay, audit rollback, replacement denial; test_production_paths |
| Preserve every new r.db, historical IDs/legacy reads, CLI registration/retention (3/D) | ResultSpool, run_catalog, registered source vs catalog identities | test_run_catalog, test_backend_runs, test_result_spool/index/direct_sqlite, workflow regressions |
| Catalog filters/pagination/size/history; bounded orphan discovery/adoption without publishing observations (3,5/D) | RunRegistry/RunReconciliation, explicit fingerprint-bound adoption | test_backend_run_catalog_queries, test_backend_run_reconciliation |
| Safe selected cleanup with preview/confirmation/rechecks/leases/dependencies/tombstones (3,5/D) | CleanupService and existing spool removal authority; protected evidence remains refused | test_backend_run_cleanup, test_run_catalog, test_result_spool |
| Protected associated artifact ownership, integrity, scopes and recovery (3,5/D) | Producer-declared immutable roots, migration0025, ProtectedArtifacts; opaque IDs; audited reconcile/download | test_backend_protected_artifacts: cross-account denial, immutable ownership, links/tamper, cleanup refusal; manual/backup/executor integration |
| Explicit authorized offline exports and interrupted-publication recovery (3,5,6/D,E) | ExportService and original report renderers, named admin-only protected reports | test_backend_run_exports, test_backend_manual_operations, test_backend_review_fixes; safe nonblocking bounded hashing and complete response descriptor ownership; no device replay |
| Bootstrap/local auth/password hashing, throttle, sessions/CSRF and password/session lifecycle (4/A,F) | Accounts, backend authorization and typed session endpoints | test_backend_foundation, test_backend_password_lifecycle, test_backend_authorization, test_backend_review_fixes |
| Current roles/groups/physical-device scopes, no replacement-address privilege inheritance (4,5/A) | AccessPolicy/current DB checks before and after identification, protected admin routes | test_backend_authorization, core/MAC/backups; explicit replacement backup command denial |
| Durable jobs/idempotency, independent device/capability/projection outcomes, bounded single scheduler (6/B,C,F) | InventoryJobs/configuration observations/operations, shared queue budget/managed execution | test_backend_submissions/core_jobs/mac_jobs/backups/configuration_observation_jobs and device execution |
| Bounded reconnectable SSE/cursor admission/errors/authorization/restart (6/F) | Durable journals, shared stream delivery/admission and current authorization | test_backend_events, test_backend_stream_admission; configuration operation/manual SSE tests |
| Versioned drafts/catalogue/bound observations/plans/review and provenance (5,7/E) | ConfigurationDrafts/Plans/ObservationJobs with existing validators | test_backend_configuration_drafts/plans/observation_jobs, original planning/recovery suites |
| Existing signed v1 authority authenticity/expiry/rejection/digest/idempotency/audit recovery (7/E) | LegacyApprovals and original ApprovalStore/key/history, migration0023; fixed dry-run | test_backend_legacy_approvals, test_configuration_plans, authenticated installation restore |
| Explicit predefined apply/backup/verify/save and immutable confirmation/no replay (7/E) | Existing ExecutionService with protected backend operation lifecycle | test_backend_configuration_operations, test_configuration_execution, original vendor safety suites |
| Separate manual actual password/digest/backup/grouped-shell/block/save/Unknown contract (7/E) | Existing manual executor; secret-free durable metadata; explicit synchronous confirmation under worker lock | test_backend_manual_operations, test_manual_configuration; no fabricated password authority |
| Durable cancellation, safe boundaries, interruption/restart and truthful terminal states (6,7/F) | Shared cancellation and owning job/configuration state machines; never thread/channel kill/replay | test_backend_cancellation and core/MAC/configuration/manual recovery suites |
| Every HTTP outcome/access/audit; safe causal exception/job/projection diagnostics (4,6,8/F) | Shared SafeFormatter, API access/handled/unknown error diagnostics, job_diagnostics, mandatory transactional audit | foundation/logging/job/configuration diagnostics tests; malformed input/secret-marker/log-failure assertions |
| Global admission, body size/absolute deadline, SSE/queue bounds and descriptor cleanup (8/F) | RequestBodyLimit, shared admission/queue budget, FileStreamResponse, offloaded login | test_backend_request_limits, file-send failure tests, stream admission and queue tests |
| Safe manual Teleport readiness and scoped backend-only Linux service deployment (6,8/F) | Transport-only validated profile; explicit audited local status probe; exclusive API/worker ownership; systemd/TLS examples | test_backend_health_cors, test_backend_deployment; no automatic OTP/login, no reachability claim |
| Consistent application/coordinated private backup/restore, signed keys/metadata/paths/session/no-write-replay safeguards (8/F) | maintenance/installation_backup; no-overwrite new root, SQLite snapshots/integrity/FKs/schema, authenticated authority pairs, protected root relocation | test_backend_maintenance, test_backend_installation_backup, signed recovery; real drill remains external |
| Requirements, installer/bootstrap/startup/API guide and complete generated API v1 contract (8/F) | Existing declared tested runtime/dev constraints, foundation/consumer/admin/operator guides and actual OpenAPI | import verification, snapshot equality, Markdown links/anchors, CLI/deployment checks; clean install external |
| Existing network CLI/Excel/public Python/vendor behavior and 1500-target scale (all) | Optional additive hooks/defaults; no alternate engine/vendor reinterpretation; shared bounded execution/spooling | Full frozen regression and all scale cases below; native Windows/live checks external |

## Final frozen validation evidence

Final fingerprint manifest: `outputs/validation/issue170-final-source-632.json`.
All142 source/test/schema/deployment/dependency/test-configuration SHA256 entries
remained unchanged across all final gates. Subsequent changes are documentation only.

| Gate | Actual result | Local ignored evidence |
|---|---|---|
| Complete non-scale regression, including mocked orchestration | **4216 passed,9 deselected in748.30s (12m28s)** | outputs/validation/issue170-final-regression-633.xml |
| Every collected scale case, 88/500/1500 targets | **9 passed,90 deselected in788.74s (13m08s)** | outputs/validation/issue170-final-scale-634.xml |
| Independent all-mocked orchestration units | **94 passed in0.32s** | outputs/validation/issue170-final-mocked-635.xml |
| Independent review-finding regressions | **25 passed in3.60s** | outputs/validation/issue170-final-findings-636.xml |

**4225 unique passing tests** =4216+9. The94 mocked and25 finding cases are included
in4216, not additional unique tests. XML independently confirms zero failures,
errors and skipped cases in each completed gate. Four regression/six scale warnings
are existing pytest record_property/xunit2 format warnings, not test failures.
OpenAPI exact equality, API contracts, deployment checks and the relevant security,
authorization/audit/cancellation/persistence/recovery cases pass in the full gate.

All previously eight temp-root blocked orchestration cases actually executed and
passed. Verified private `/var/tmp/issue170-safe-units-602b` and every parent have
no Git marker; production cleanup guards were unchanged. All operational controller/
Codex/GitHub/Git lifecycle actions in these units are mocked. The operational
controller was never launched. Supplied existing interpreter/dependencies were used.

All166 changed/untracked files are accounted for by the reviewed-file checklist,
including its explicit self-review exclusion from self-referential hashing.
Documentation references/anchors, candidate path/credential review and diff integrity
were rechecked after closure. Previous624x/625y acceptance and correction-focused
results remain historical in the tracker/devlog;633–636 supersede them.

Host Python3.14.4; FastAPI0.162.7, SQLAlchemy2.1.8, Alembic1.20.1, Uvicorn0.54.0,
HTTPX0.28.1, Pydantic2.14.3, Starlette1.10.0, Paramiko4.0.0, OpenPyXL3.1.5,
pytest9.1.1. Supplied environment used; no dependency installation/fresh venv test.

## Review/security boundaries and external dependencies

- No live devices/production services or automatic Teleport login/OTP used.
- Owner-managed first install, native Windows/ACL, TLS certificate/proxy/systemd
  runtime, Teleport authorization/reachability, lab device qualification and a real
  coordinated disaster-recovery drill remain pending; synthetic tests do not
  establish those outcomes. Owner remains final technical/merge authority.
- Manual HTTP execution is explicitly synchronous and requires the collection
  worker paused; durable metadata/status/recovery prevent resubmitted writes.
  Protected artifacts are admin-only and not eligible for generic run cleanup.
- Installation bundles contain secrets and signing keys. They are private local
  maintenance artifacts, never ordinary SQLite payloads or generic HTTP exports.
  External custom assets/host TLS/Teleport/software require owner coordination.
- CLI services require a matching explicitly initialized schema; starting a new
  release does not migrate a live managed service implicitly.
- Proposed-file review, high-confidence credential-pattern scan, source fingerprint,
  OpenAPI equality and final documentation/diff checks are recorded in the tracker.
  Ignored runtime `data/`/`outputs/` and external test scratch are not PR content.

## Recommended PR title

Complete integrated backend API, persistent state and protected operations (#170)

## Recommended PR description

Implements the integrated backend program in one change: canonical verified SQLite
inventory and scoped observations, retained run history/recovery/authorized cleanup,
secure local accounts and workbook administration, durable jobs/SSE, protected
existing configuration workflows and single-host deployment/recovery. API reads
use saved state; collections preserve independent outcomes and do not auto-export
Excel. Existing CLI/Excel, public Python and vendor safety contracts are preserved.

Configuration execution retains actual password/digest/backup/verification/save and
Unknown/no-replay safeguards. Protected artifacts and backup contents require
current administrator authorization and durable audit. API v1 OpenAPI and the
consumer/operator documentation cover errors, recovery, scopes and resource limits.

Validation:4216 non-scale regression tests and all9 scale cases passed against
frozen source (4225 unique). All94 mocked orchestration tests and25 review-finding
regressions are included and also passed independently. OpenAPI equality, all166
candidate files reviewed, documentation references,142 frozen fingerprints and
Git diff integrity passed. Owner first-install/Windows/ACL/TLS/proxy/Teleport/lab/DR
validation remains external and unclaimed. No operational controller or Git/GitHub
lifecycle action was performed.


Final review evidence:142 source/test/schema/deployment/dependency/configuration fingerprints
remain unchanged across acceptance. Proposed files contain no runtime/private/temp
paths or unexpected scope. High-confidence credential-pattern scan found no matches;
synthetic fixture credentials/examples remain test data, not production credentials.
No binary/runtime data is proposed. Markdown/link checks and git diff --check passed
after documentation consolidation. There is no mandatory implementation gap carried
forward; the listed owner gates are release/merge decisions, not claimed test passes.
