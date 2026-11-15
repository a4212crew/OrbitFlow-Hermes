# Issue #170 PR readiness and acceptance report

Status: **IMPLEMENTATION COMPLETE — PR REVIEW READY (Atlas revision, 2026-11-16)**.
All Atlas findings and approved A–F implementation/executable requirements are
resolved in this local uncommitted revision. Final unchanged-source acceptance:
**4270 non-scale +9 scale =4279 unique passing tests**. Separate94 mocked
orchestration and79 finding regressions also passed and are included in4270.

Review coverage is183 cumulative local candidate files: published head8bcbadc
contained181 (166 latest-revision +15 earlier files), with2 new Atlas modules.
All15 earlier files are explicitly reviewed;155 non-Markdown files stayed frozen
through final gates. Current owner-only validation commands and limitations are
below. No new commit/push/PR/Issue action occurred; this does not certify production
readiness or owner deployment/live acceptance. Historical4225-test evidence is
labelled below; final Atlas gates649–652 supersede it.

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

## Historical frozen validation at published head8bcbadc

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


## Atlas final revision — A–F acceptance and owner handover

This revision resolves Atlas comment6894139996 on the same Issue170/PR171/worktree.
All new results are Codex-executed host evidence in the supplied environment;
independently run selections do not mean independent GitHub CI certification.
No GitHub checks or owner live results are claimed. This local revision remains
uncommitted/unpushed pending separate authorization.
The published head8bcbadc had166 latest-revision files and181 cumulative PR files;
the15 earlier files have now been explicitly checked. The current revision adds
protected_files.py and test_backend_atlas_downloads.py, yielding183 cumulative
reviewed files. No orchestration source changed or operational controller ran.

| Milestone | Implemented acceptance and current evidence | External owner gate |
|---|---|---|
| A | Canonical empty SQLite, verified identity/replacement/history, workbook authority, live account/groups/scopes, session/password lifecycle and transaction-bound audit. Foundation migrations0001–0006/resolver/logging/dependency files included in cumulative review; authorization, canonical inventory, workbook, foundation/password and review-fix suites. | Clean install/native Windows/ACL |
| B | Independent normalized interface/VLAN/forwarding success/completeness and exact scopes, bridge_domain_id, authoritative empty and monotonic P1–P5; producer/core-job/projection/reporting/vendor and1500-target regressions. | Controlled vendor lab qualification |
| C | Duplicate-safe full/exact/VLAN MAC, policy/version/evidence compliance, verified backup attempt/failure provenance; protected downloads now validate bounded immutable bytes and current session/admin before each final send. MAC/compliance/backup/Atlas ASGI security suites. | Vendor/real capture qualification |
| D | Permanent new r.db retention and historical compatibility, catalog/filter/size/history/adoption/replay, authorized explicit exports, protected ownership and audited selected cleanup. Snapshot/hash I/O outside writer locks; metadata/audit commit rechecks; run/cleanup/export/reconciliation/Atlas contention suites. | Owner disk/archive operations |
| E | Existing drafts/observations/plans/review/signed legacy/manual/predefined services reused, explicit creator/password/digest/backup/verify/save gates, no replay of Unknown writes. All configuration/manual/legacy/recovery/vendor suites; no new execution engine. | Explicit controlled lab apply acceptance |
| F | Durable jobs/cancel/restart, one bounded scheduler/shared device execution, bounded HTTP/SSE/queue, causal sanitized diagnostics, manual Teleport readiness, service/TLS examples, coordinated private restore and current OpenAPI/consumer docs. Final4270-case regression, all9 scale cases, independently mocked94 orchestration and79 existing/new finding regressions passed against freeze648. | Actual systemd/TLS/proxy/Teleport/DR |

Atlas1: shared live session/same-account/admin checks protect both sensitive download
paths before the first and subsequent chunks, including the final ASGI send beyond
middleware buffering. Actual ASGI tests revoke logout/expiry/password/role/disabled
state at headers or a deliberately slow first send; no later protected chunk is
transmitted and descriptors close. Audit and no-store/safe diagnostics are retained.

Atlas2: bounded regular/owner/single-link/path/descriptor validation,128MiB capture/
artifact and256MiB export ceilings; exact initial byte budget plus one growth probe;
inode/device/type/link/owner/size/mtime/ctime/path rechecks; private validated snapshots
prevent later source changes altering actual delivery. No copying/hashing occurs in
backup publication/download, artifact reconciliation/download or export download/
recovery writer reservations. Final short transactions recheck authority/metadata
and audit atomically.10000-entry/256MiB reconciliation preserves prior metadata on
failure. Portable binary reads/no POSIX-only assumption in CLI snapshot code; native
Windows ACL qualification remains pending. Tests cover growth/replacement/modification/
truncation, limits/links/FIFO/owner, contention, immutable delivery, audit failures,
revocation and source/private/raw-descriptor cleanup.

Atlas3: docs index/current navigation distinguish implemented unmerged PR functionality
from main and automated evidence from owner validation; cumulative review now includes
the15 earlier files. Operator/API guides/OpenAPI and November devlog are updated.
No documentation-enforcement script/CI was introduced.337 affected tests passed
in88.94s at640; previous4225-test acceptance is historical until new final gates finish.

### Exact owner-only validation commands — not executed by Codex

Run only on a separately approved non-production host/lab. Replace example host/path
values with owner-approved values; keep credentials/OTP/signing keys out of command
arguments and Git. Read the administration guide and adapt the shipped systemd/nginx
examples before enabling any service. These are pending acceptance steps.

New Linux host (owner first-install, not this supplied Codex environment):

```bash
cd /opt/orbitflow
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
export PYTHONPATH="$PWD/src"
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
python -m orbitflow.backend openapi --output outputs/validation/owner-openapi.json
python -m pytest -q tests/test_backend_foundation.py tests/test_backend_atlas_downloads.py
```

Native Windows client/CLI qualification (PowerShell; managed server stays Linux):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "$PWD\src"
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
python -m orbitflow.backend openapi --output outputs/validation/owner-openapi.json
icacls data
icacls outputs
```

Qualify private data/capture/bundle ACLs against the owner's account policy; do not
infer ACL protection from a POSIX-mode mock. Use existing workflow guides for a
controlled known-device report/backup and explicit approved lab execution. No generic
command here authorizes production collection or configuration apply.

Linux service/proxy/Teleport checks after adapting/installing examples and performing
manual login/OTP under the actual service account:

```bash
systemd-analyze verify /etc/systemd/system/orbitflow-api.service /etc/systemd/system/orbitflow-worker.service
sudo nginx -t
sudo -u orbitflow /usr/local/bin/tsh --proxy=teleport.example.net:443 status
sudo systemctl daemon-reload
sudo systemctl start orbitflow-api.service orbitflow-worker.service
sudo systemctl status orbitflow-api.service orbitflow-worker.service
curl --config /etc/orbitflow/owner-curl.conf https://orbitflow.example.net/api/v1/system/health
curl --config /etc/orbitflow/owner-curl.conf --request POST https://orbitflow.example.net/api/v1/system/teleport/readiness
```

The owner-managed private curl config supplies the authenticated cookie and CSRF
header; never commit it or log its contents. Health/readiness does not establish
vendor reachability. Perform separate approved lab collection and verify target
scope, backup/verification/save/no-replay behavior through the current API guide.

Coordinated DR drill with API/worker and all CLI writers stopped; destination paths
must not exist and must be outside the source installation:

```bash
cd /opt/orbitflow
sudo systemctl stop orbitflow-api.service orbitflow-worker.service
PYTHONPATH=src .venv/bin/python -m orbitflow.backend --database data/application/orbitflow.db backup-installation --installation-root /opt/orbitflow --destination /srv/orbitflow-owner-dr/bundle-170
PYTHONPATH=src .venv/bin/python -m orbitflow.backend restore-installation --bundle /srv/orbitflow-owner-dr/bundle-170 --destination /srv/orbitflow-owner-dr/restored-170
.venv/bin/python -c "import sqlite3; c=sqlite3.connect('file:/srv/orbitflow-owner-dr/restored-170/data/application/orbitflow.db?mode=ro',uri=True); assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]; assert not c.execute('PRAGMA foreign_key_check').fetchall(); assert c.execute('SELECT count(*) FROM sessions').fetchone()[0]==0; print('integrity, references and session revocation verified'); c.close()"
```

Do not start restored workers or replay writes automatically. Inspect restored paths,
retained evidence, signed authority, interrupted reads and Unknown writes before an
explicit owner-controlled cutover. Bundle/software/TLS/Teleport/external custom assets
need coordinated operator handling. Actual drill success is not claimed here.


## Final Atlas acceptance evidence — 2026-11-16

All three Atlas findings are resolved. The shared outer ASGI send guard covers
backup captures, producer artifacts and report exports; direct role/disablement
changes with surviving session rows are also tested.54 new Atlas regression cases
plus25 previous review-fix cases pass independently and within the full suite.
No mandatory implementation or executable acceptance gap remains.

| Final gate | Actual result / exit | Local ignored evidence |
|---|---|---|
| Complete non-scale, including security/authorization/persistence/cancel/recovery/configuration safety/OpenAPI/deployment and all mocked units | **4270 passed,9 deselected,4 existing JUnit warnings in775.78s (12m55s), exit0** | outputs/validation/issue170-atlas-regression-649.xml |
| Every scale case, 88/500/1500 targets | **9 passed,90 deselected,6 existing JUnit warnings in794.04s (13m14s), exit0** | outputs/validation/issue170-atlas-scale-650.xml |
| All independently mocked orchestration units | **94 passed in0.29s, exit0** | outputs/validation/issue170-atlas-mocked-651.xml |
| All previous/new review finding regressions | **79 passed in25.20s, exit0** | outputs/validation/issue170-atlas-findings-652.xml |

4279 unique =4270+9;94/79 overlap the full regression and are not added again.
XML independently confirms zero failures/errors/skips in every final gate. Existing
record_property/xunit2 format warnings are not failures. Initial interrupted643
(350 cases before KeyboardInterrupt, exit2) and644 (exit130) were invalidated by
the buffered-export correction, and are not acceptance passes. Old evidence was
preserved; every final evidence path is new.

All155 hashes in outputs/validation/issue170-atlas-freeze-648.json remain unchanged.
The cumulative183-file reviewed checklist includes its explicitly unhashed self-
review; all182 other entries are refreshed. OpenAPI exact equality, documentation
references/anchors, scoped/text-only proposed paths and Git diff checks passed.
Cumulative credential scan classified one unchanged, intentionally invalid PEM
marker fixture in tests/test_aggregation.py:118 (sanitization regression), not a
real key; no unexpected credential material or private/runtime artifact was found.

These are local Codex-executed host results in the supplied environment, not
independently verified GitHub CI or owner host/lab outcomes. Clean installation,
native Windows/ACL, actual systemd/TLS/proxy, Teleport connectivity/authorization,
controlled vendor lab and actual coordinated DR remain pending. Exact commands
above require owner-controlled non-production environments and protected inputs.

Limitations retained: manual confirmation is synchronous with the managed worker
paused; uncertain writes never replay; predefined partial-save policy is unchanged;
private delivery uses bounded temporary disk space and fails closed on storage
failure; partial downloads are invalid; Windows ACL/runtime qualification and OS-
administrator authority-store rollback protection are not inferred from tests.
No independent device pool, new execution engine, controller code change or runtime
LLM behavior was introduced. No install/live/production operation or publication.

Next: owner reviews this consolidated local revision and separately authorizes
commit/push on the existing branch/PR171. Do not create another PR or run the
unreliable controller. No merge or Issue170 closure is authorized.
