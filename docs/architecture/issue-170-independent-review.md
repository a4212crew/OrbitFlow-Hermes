# Issue170 independent pre-PR security and reliability review

Date:2026-11-16. **IMPLEMENTATION COMPLETE — PR REVIEW READY (Atlas revision)**.
All original and latest Atlas findings are resolved in the local revision, with
completed cumulative semantic review and final unchanged-source gates. Historical
reviews/checkpoints below are retained; final Atlas closure at the end controls.
Owner validation/publication remains separate and no production readiness is claimed.

## Findings (historical — all resolved)

### High — unauthenticated login holds the application writer during password work

`src/orbitflow/backend/security.py:54–75` performs expensive PBKDF2 verification
inside `database.transaction()` (`BEGIN IMMEDIATE`). Concurrent unauthenticated
requests serialize all application writers while occupying pooled connections.
Per-name throttling is bypassable using different nonexistent usernames. Several
async API handlers still perform synchronous database writes/connection acquisition
on the event loop (`api.py:963`, account administration, for example). Contention
therefore stalls unrelated requests, cancellation and event delivery, potentially
for the30-second database/pool waits. Offloading login alone does not isolate it.

Offline reproduction: held verification for0.6s in a login thread using a synthetic
nonexistent name, then entered an application write transaction from an asyncio
coroutine. A10ms heartbeat was delayed0.632s. No live services/devices involved.
The injected delay makes the lock ownership deterministic; it is not a throughput
benchmark of real PBKDF2. Static inspection establishes that actual PBKDF2 owns the
same writer reservation.

Correction: reserve/throttle briefly, release before password verification, then
recheck current account/hash/disabled state and finalize session/audit atomically.
Bound global expensive authentication work and connection waiters; offload blocking
DB handlers. Add concurrent unauthenticated-load tests proving bounded API/cancel/
health latency and current-password/revocation races remain safe.

### Medium — export file opening can hang indefinitely under the writer lock

`src/orbitflow/backend/run_exports.py:135–155` opens an export using blocking
`O_RDONLY`, without checking a nonblocking descriptor is a regular single-link
bounded file before hashing. Replacing a generated report with a FIFO passes the
path/symlink test and blocks `os.open` forever, while download holds the application
writer reservation. This requires filesystem modification; it is not a remote
path-selection or authorization bypass.

Offline reproduction called the actual `_open` on a FIFO named report.xlsx in a
private temporary root; it remained blocked until a local writer deliberately
released it. The thread was joined and temporary files cleaned normally.

Correction: use O_NONBLOCK/O_NOFOLLOW, fstat regular-file/link/size checks before
reading, and bounded hashing; retain mandatory authorization/audit. Add FIFO,
special-file, oversized and hardlink tests, including unrelated-writer liveness.

### Medium — report-export descriptors leak when response headers cannot be sent

`src/orbitflow/backend/api.py:1196–1215` uses plain StreamingResponse, with closure
in the not-yet-started generator and a background task. If initial response sending
raises, neither is guaranteed to execute. The already opened descriptor remains
open. Repeated aborted downloads can exhaust process descriptors. This route did
not adopt the descriptor-owning response used for backup/protected artifacts.

Offline reproduction used the same generator/background response pattern and a
synthetic header-send OSError; the file remained open after response failure.
This validates the response-lifecycle defect, not an end-to-end proxy exploit.

Correction: wrap the entire response __call__ in try/finally closing the descriptor,
while preserving live per-block authorization. Add early-send/body-send/disconnect
and permission-revocation tests. Route storage errors through sanitized diagnostics.

## Coverage and limitations

Read the original GitHub Issue170 through gh and the current acceptance report;
examined authentication, scoped administration, manual/predefined execution,
protected artifact registration/download, backup/restore, migrations0024/0025,
request admission, stream admission, export recovery, logging and corresponding
selected tests/contracts. Predefined completed means scheduling/recording completed,
as explicitly documented; it is not by itself evidence of device success, so that
candidate was not reported as a defect.

This risk-focused pass **does not certify the requested exhaustive semantic review
of every modified/untracked file**. The large existing change set still needs a
complete independent all-file/architecture/acceptance cross-check. Historical4200
passing tests were not rerun and cannot disprove these uncovered scenarios. No
claim is made of new comprehensive regression, live/Windows/Teleport/install/DR
validation, absence of all secrets, or complete acceptance coverage.

Exact next action: finish the all-file independent review and resolve these
same-Issue findings with focused race/resource tests, then repeat final frozen
validation before restoring unconditional implementation acceptance. No new feature
scope is proposed. No commit/push/PR/controller/install/live action occurred.


## Correction checkpoint — 2026-11-15

All three original findings have implemented corrections and focused passing
regressions. Login reserves/audits attempts in a short transaction, releases the
connection before PBKDF2, then atomically rechecks account ID/hash/role/disabled
state before session/audit commit. Four nonwaiting process-wide login slots bound
hashing and waiters; reservations retain existing per-name throttling. Account
administration hashing/writes are offloaded from the API loop.

Export candidates use O_NONBLOCK/O_NOFOLLOW, process ownership/regular-file/
single-link/256MiB bounds, bounded hashing and inode/size/mtime/ctime/path rechecks.
Exports now reuse the descriptor-owning FileStreamResponse with custom content,
retaining per-chunk live session/scope checks and sanitized streaming diagnostics.

New test_backend_review_fixes cases demonstrate no writer held during paused KDF;
password/role/disablement/identity races deny sessions; unknown-name capacity
abuse is bounded; audit failure prevents sessions; lockout survives; FIFO/symlink/
hardlink/oversize/replacement fail closed; header/body/read/revocation/cancellation/
disconnect/success paths close resources; actual export route stops after first
chunk when its session is revoked. The original synthetic scenarios are represented
by these executable regression tests. They do not certify live load/proxy behavior.

Focused correction gate:75 passed in12.88s, XML
`outputs/validation/issue170-review-corrections-626.xml`. Historical4200-test freeze
is invalidated by new source/test changes. Expanded backend gate and its result
are recorded in the tracker. No final full/scale/orchestration gate is claimed.
The [reviewed-file checklist](issue-170-reviewed-files.md) records56 reviewed
entries (candidate inventory captured before the checklist itself was added), with hashes and precise review scope. Unchecked
entries remain required. Next review api.py end-to-end, then remaining backend
lifecycle/ownership/restore code, integration changes, tests, deployment and docs.
Only after all entries are reviewed and defects resolved freeze anew and run all
required final acceptance gates. No PR readiness claim is restored yet.


### Additional high finding found and corrected during continuation

Workbook HTTP mutation authorized only before synchronous workbook locking; a role
revoked while waiting could still publish credentials. The wait also blocked the
ASGI loop. API workbook reads/writes now use the shared thread offload. A new
optional trusted authorization callback is supplied by HTTP for mutations and
checked in both the committed preparation transaction and the publication
transaction. Publication/role recheck/audit share the writer reservation. Existing
local Python callers keep their OS-authorized default. A revoked callback denies
before intent or before replacement; durable prepared intent remains recoverable.
Tests cover both boundaries and an actual concurrent workbook-lock wait/revocation.
This is Issue170 authorization/correctness scope, not a new feature.


Current-source affected acceptance: **283 passed in70.83s**, XML
`outputs/validation/issue170-review-expanded-631.xml`. This includes all backend
suites, canonical inventory and run catalog, including OpenAPI snapshot equality.
Workbook/auth/descriptor focused gate: **33 passed in4.72s**, XML
`outputs/validation/issue170-workbook-review-630.xml`. The earlier75-test focused
gate passed in12.88s (626 XML); earlier expanded280 passed in70.29s (628 XML)
before the workbook correction. These are affected gates, not final issue-wide
acceptance. Interrupted627/diagnostic runs are not counted as passed. Canonical
HTTP test uses the existing selector-timer helper to run real offloaded login
in the restricted sandbox. The reviewed-file count is56; review remains incomplete.


## Final semantic review — 2026-11-15

All166 changed/untracked files (including the checklist itself) are accounted for.
The56 prior checked hashes were verified first. Remaining review covered all API
models/routes/error/access/CSRF/role/SSE/offload boundaries; administrative,
manual/predefined/signed approval and restore ownership/lifecycle; normalized
capability/CLI integration diffs; test contract/assertion inventories, negative
cases and isolation/mocks; deployment/proxy settings; documentation/status/commands
and generated OpenAPI. Per-file review scope is in the checklist; changed-hunk
review of existing modules is distinguished from full new-file review.

Two further API correctness issues were corrected before freeze: collection
submission's workbook/DB wait now runs through the shared thread offload, and an
immediately revoked newly created login session returns401 without setting a cookie
instead of500. Password-change cookie deletion preserves secure __Host attributes.
Two new regression tests plus relevant source contracts passed in a72-test focused
gate (7.84s). Existing predefined partial-save policy is intentionally preserved;
manual stop/no-new-save and Unknown/no-replay contracts remain distinct.

Stale current operator statements that cancellation/configuration/coordinated restore
were unimplemented were corrected. Historical foundation increments are explicitly
labelled and superseded by the consolidated API guide/schema. No new feature scope.

No confirmed blocking defect remains from semantic review.142 non-Markdown files
are frozen in outputs/validation/issue170-final-source-632.json. Final full/scale
runs633/634 are active; all94 mocked orchestration units passed in0.32s (635 XML).
No final acceptance total is claimed until both active runs finish successfully.


## Final independent review closure — 2026-11-15

**IMPLEMENTATION COMPLETE — PR REVIEW READY.** All166 modified/untracked files
are accounted for in the checked review inventory, including self-review of the
checklist. The56 prior reviewed hashes were verified without repeating completed
work. Per-file scope distinguishes full new-file review, existing changed-hunk
review and test contract/fixture/assertion/isolation review; automated execution is
separate evidence. No confirmed blocking correctness/security/data-integrity defect
remains after corrections. This is review readiness, not an absence-of-all-bugs claim.

The original high login writer/hash issue, medium FIFO opening and medium early-send
descriptor issue, plus high workbook lock/revocation race, all have deterministic
passing regressions. Final API fixes also cover offloaded submission, immediate
post-login revocation401 and secure cookie deletion. Original predefined partial-
save policy, manual stop/no-new-save and Unknown/no-replay safeguards are preserved.

Final unchanged-source regression:4216 passed in748.30s; all9 scale cases passed
in788.74s;94 independent mocked orchestration cases passed in0.32s;25 independent
review-finding cases passed in3.60s. The latter two are included in4216. Total4225
unique tests, zero failures/errors/skips. Existing JUnit format warnings only.
XML633–636 and142-file fingerprint manifest632 are in ignored outputs/validation/.
OpenAPI exact equality and deployment/security/recovery cases pass in the full gate.

All142 frozen non-Markdown fingerprints are unchanged. All current Markdown
references/anchors, checklist coverage, proposed-file paths, credential-pattern scan
and diff integrity were checked. No runtime/private/temp/binary artifact is proposed
for inclusion; synthetic fixture credentials are not production credentials.

External owner clean install/native Windows/ACL/service/TLS/proxy/Teleport/lab and
real disaster-recovery drills remain pending. No dependency installation, controller
operation, live device/production service access or commit/push/PR/merge occurred.
**Next action: owner/Atlas PR review using the readiness report; no automatic or
unauthorized lifecycle action.** All earlier resume instructions are superseded.


## Atlas comment6894139996 — revision review

All three Atlas findings are implemented in this existing worktree. The current
PR-readiness report records the complete A–F matrix and exact owner commands.
Protected chunk rechecks run at the actual outer ASGI send as well as before yield;
a slow-send regression explicitly permits prefetch before revoking access. Private
bounded snapshots make source mutation after audit irrelevant to transmitted bytes.
Hash/copy I/O is outside owning DB writer reservations; final authority/metadata/audit
are rechecked atomically. Growth/content/path/size/owner/link and descriptor-error
scenarios have deterministic regression coverage. No new device engine/pool.

Paginated GitHub scope verified181 cumulative files at8bcbadc, not just its166-file
latest revision. All15 earlier foundation files (dependencies, migrations0001–0006,
resolver/logging, indexes and aggregation test) are reviewed explicitly. Current
scope183 includes the2 new Atlas modules. New full freeze/gates remain required;
337 affected tests passed in88.94s at640. No source publication or controller work.


Corrected freeze648 is now the final acceptance source. Report exports also share
the outer final-send guard, preserving current operator/device scope across slow
middleware sends. An actual ASGI logout-after-prefetch case was added.647 focused
passed125 in29.95s;155 source/test/schema/deployment/configuration files are frozen.
Full649/scale650/findings652 are active; mocked651 passed94 in0.29s. Interrupted
643/644 gates are excluded from acceptance. No final completion claim until exit0
and verified complete results. Scope and owner handover are in the current report.


## Final Atlas review closure — 2026-11-16

All Atlas comment6894139996 corrections pass final acceptance: live session/same-
account/admin checks before each protected final send; immutable bounded private
snapshots with descriptor/path/owner/link/size/timestamp checks; no source copy/hash
under owning writer reservations; atomic final permission/metadata/audit checks;
reconciled current API/operator/index documentation and cumulative review scope.
The final-send guard also fixes slow-prefetch report exports. Existing configuration
backup/password/digest/verification/save/Unknown/no-replay policies remain intact.

Published8bcbadc review coverage is now corrected from only166 latest-revision
files to181 cumulative files including15 earlier files. The local Atlas revision
adds2 modules, total183; reviewed-file inventory covers them all. Every original
A–F/phase1–8 acceptance criterion has implementation/test evidence in readiness.
No confirmed blocking implementation/security/data-integrity defect remains.

Actual final gates:4270 non-scale passed in775.78s;9 scale passed in794.04s;
94 independently mocked orchestration passed in0.29s;79 original/new review cases
passed in25.20s. The latter2 selections overlap4270;4279 unique tests total.
Every process exit0, zero XML failures/errors/skips; existing JUnit-format warnings
only. Source/test/schema/deployment/configuration freeze648 contains155 unchanged
hashes. Interrupted invalid643/644 runs are excluded, with their partial outcomes
preserved in the tracker. No evidence path was overwritten.

OpenAPI equality, all cumulative file/contract/review evidence, documentation paths/
anchors and diff checks passed. No unexpected credential or unrelated/private/temp
artifact was found. One pre-existing invalid PEM marker fixture in aggregation
sanitization tests is explicitly classified; no actual key material was exposed.
These are Codex host results, not independent GitHub checks or owner live evidence.

This revision remains uncommitted/unpushed; no PR/Issue/controller lifecycle action,
controller module modification, dependency install or live-device/production access.
Owner clean install/native Windows/ACL/systemd/TLS/proxy/Teleport/lab/real DR are
pending. The readiness report contains exact owner commands and limitations.
Next: separately authorized owner review/publication on the same branch/PR only.
All earlier continuation instructions are superseded; no mandatory work is deferred.
