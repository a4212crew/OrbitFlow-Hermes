# Issue #170 backend foundation — unreleased

This detailed reference preserves the Issue170 implementation increments in order.
For the current consolidated contract use the [API v1 consumer guide](backend-v1.md)
and [OpenAPI](openapi-foundation.json); the [acceptance report](../../architecture/issue-170-pr-readiness.md)
records current review/validation and owner gates. Earlier statements that a later
increment is pending are historical, superseded by the later sections and current
guide. This worktree is unreleased; no production deployment/merge is authorized.
The [approved design](../../architecture/backend-api-architecture.md) remains the scope authority.

## Implemented Python services

- `ApplicationDatabase(path='data/application/orbitflow.db')`: explicit
  `initialize()` runs Alembic revisions through `0025_protected_artifacts`; starts empty without legacy
  backfill. WAL, foreign keys, FULL synchronization and 30-second lock waiting.
  `transaction()` reserves the SQLite writer before reads and commits or rolls
  back as a unit. `close()` disposes connections. Unsupported schema versions fail.
  Downgrade refuses destructive deletion: retain an operator-validated backup.
- `SqliteInventoryStore(database, id_factory=None, legacy_identity_path=None)` supports `contexts()`,
  `reconcile(DeviceContext)` and `record_failure(management_ip, attempted_at, error)`.
  Verified vendor/serial matches reuse ID across addresses; replacements receive
  distinct IDs. Serial discovery enriches a serial-less identity only when it is
  the sole historical candidate AND the current address owner, the vendor matches,
  and the capture is strictly newer than both address assignment and saved facts.
  Historical-only, reassigned, ambiguous and stale/equal capture paths cannot
  authorize enrichment. Serial-less captures remain separate unresolved identities.
  For verified serial matches, saved facts advance independently of address
  ownership: delayed captures cannot reclaim a newer assignment or regress newer
  stable facts. Equal capture times preserve the first committed facts/assignment.
  New stable facts can publish while a later failed attempt remains visible.
  `reconcile` returns `(committed_context, events)`, including preserved newer
  facts and attempt metadata, rather than the superseded capture. For live use,
  `DeviceInventoryResolver.resolve` requires the committed facts/attempt metadata
  to match its capture (assigned ID/address history may differ). Otherwise it
  raises `SupersededInventoryError`, a `DeviceInventoryError` subclass exported
  from `orbitflow.inventory`. Stop that device's capability/report work and
  request a new explicit collection; never switch an established session to the
  saved management IP/platform or automatically retry configuration. Supersession
  retains success evidence and does not record a false failed collection.
  Failure preserves good facts and stores fixed `COLLECTION_FAILED`, ignoring
  arbitrary error text. Current address ownership is recorded transactionally with
  successful identity facts and attempt history. Failures affect only that owner;
  historical address membership alone does not prove ownership. Late failures
  cannot replace newer attempt metadata. Attempts before a newer reassignment
  and unknown-address failures retain a null device reference. Existing rows
  are not backfilled into address ownership; collect successfully first. Inputs
  must already be sanitized by the inventory resolver.
- `ProjectionService(database).publish(Capture(...))` atomically records capability
  outcomes and idempotency receipts. Supported capabilities: `interfaces`,
  `forwarding`, `vlan_objects`, and normalized grouped `mac` captures (see below). Records must be the existing normalized dataclasses,
  already sanitized; raw output/dictionaries are rejected. Time must be timezone
  aware. A `None` scope covers the whole capability; string scope covers one exact
  interface identity, or the compact JSON array `[object_type, object_id]` for VLAN
  objects. Complete successful empty capture clears only its covered scope.
  Failed/incomplete captures preserve facts. Capture time, run ID and scope provide
  deterministic ordering; newer exact scopes survive older overlapping full captures.
  `.saved(device_id, capability)` returns per-record run/time provenance, scope
  metadata and latest attempts. Public VLAN objects expose `bridge_domain_id` from
  `VlanObject.domain_id`; vendor models are unchanged.

The inventory job worker now injects SQLite into the shared inventory refresh
workflow without Excel output. Core report producers now publish explicit durable envelopes as described below. Default CLI/report/console observation now selects canonical application SQLite;
explicit JSON inventory paths preserve legacy format/behavior. Only newly verified
collections populate SQLite; historical observations are not imported. Existing
spool cleanup behavior remains unchanged. Full/exact-MAC projection is now implemented below. Compliance/backup projection,
a central catalog for new backend runs is implemented below; universal CLI registration/retention and secure cleanup remain outstanding.

## Dependencies and new-host setup

Implementation uses the owner's installed Python 3.14.4 environment. No sandbox
package installation or index probe was performed. Tested installed backend
versions: FastAPI 0.162.7, SQLAlchemy 2.1.8, Alembic 1.20.1, Uvicorn 0.54.0,
HTTPX 0.28.1, Pydantic 2.14.3 and Starlette 1.10.0. Direct runtime dependencies are declared in root `requirements.txt`;
`requirements-dev.txt` includes HTTPX for deterministic HTTP tests. Existing pytest,
Paramiko and OpenPyXL requirements are retained.

**New-host first installation is operator-managed and pending validation.** From a
clean repository checkout, the operator may run:

Linux:

```bash
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
# Development/test host only:
python -m pip install -r requirements-dev.txt
export PYTHONPATH="$PWD/src"
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
python -m orbitflow.backend serve --host 127.0.0.1 --port 8000
```

Windows PowerShell (CLI compatibility and local development only; production
backend deployment targets Linux):

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = Join-Path (Get-Location) 'src'
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
python -m orbitflow.backend serve --host 127.0.0.1 --port 8000
```

Bootstrap requests a hidden password and confirmation (12–1024 characters). It
creates the first admin once, with PBKDF2-SHA256/600,000 rounds and a random salt.
It refuses when any account exists. Never pass passwords as process arguments.
Use `--database PATH` **before** the subcommand to select an isolated test database.
No credentials or observations are imported. Initialization and schema export
have filesystem effects, but perform no network operations. Backend administration
is outside the interactive network console under the owner's backend-only scope;
no menu or GUI is added.

The listener uses one managed worker, no trusted proxy headers and no Uvicorn
access logger. Default secure cookies require an operator-controlled HTTPS reverse
proxy. Do not transmit login credentials to this loopback HTTP listener across a
network. TLS proxy/service deployment, recovery and load validation remain pending.
Restrict the service account, database directory and logs with OS permissions.
SQLite audit records currently have no independent tamper-resistant archive.

## Implemented HTTP checkpoint

`create_app(database, log_root='outputs/logs', secure_cookies=True)` requires an
initialized database. `secure_cookies=False` is for isolated local tests only.
The [foundation OpenAPI snapshot](openapi-foundation.json) describes this checkpoint,
**not the full released API**. Export the exact running schemas with:

```bash
PYTHONPATH=src python -m orbitflow.backend openapi --output outputs/validation/api/openapi.json
```

| Method/path | Permission | Behavior |
|---|---|---|
| POST `/api/v1/auth/login` | Public | JSON username/password; creates audited 8-hour session, HttpOnly Secure SameSite=Strict host cookie; returns CSRF token and `expires_in` |
| GET `/api/v1/auth/me` | Authenticated | Stable user ID and role |
| POST `/api/v1/auth/logout` | Authenticated + X-CSRF-Token | Atomically audits and revokes current session, 204 |
| GET `/api/v1/devices` | Authenticated, group-scoped | Paginated saved inventory; initially empty; never connects |
| GET `/api/v1/devices/{device_id}` | Authenticated, group-scoped | Saved stable inventory facts; unknown device returns 404 |
| GET `/api/v1/devices/{device_id}/interfaces` | Authenticated, group-scoped | Typed normalized interfaces and provenance/attempts |
| GET `/api/v1/devices/{device_id}/forwarding` | Authenticated, group-scoped | Typed normalized interface VLAN/service profiles and provenance/attempts |
| GET `/api/v1/devices/{device_id}/vlan-objects` | Authenticated, group-scoped | Distinct VLAN/service objects with public `bridge_domain_id` and provenance/attempts |
| GET `/api/v1/system/health` | Admin | SQLite read check; `{"status":"ok"}` |
| GET `/openapi.json` | Public | Foundation schema; no saved device data |

Login accepts only username (1–64 chars), password (1–1024 chars), no additional
fields. Invalid credentials return generic 401; validation returns sanitized 422.
Five attempts per account hash per 60 seconds are permitted, including unknown
accounts; throttled attempts return generic 401. Sessions store token/CSRF hashes,
never plaintext tokens. Bootstrap/login/logout mutations fail if their same-
transaction audit insert fails. Session records are checked on every request.
Account/group administration and saved device scopes are implemented below.
Bearer credentials are not implemented; cookie sessions are the supported contract.
Self-service password rotation is documented below. Password
hashing and SQLite calls currently run synchronously in the ASGI request task;
login throughput/load hardening remains unfinished.

All responses have `X-Request-ID`, `Cache-Control: no-store` and
`X-Content-Type-Options: nosniff`. Errors use
`{"error":{"code":"...","message":"...","request_id":"..."}}`.
Unauthenticated reads return 401 `AUTHENTICATION_REQUIRED`; ungranted device
requests return 403 `PERMISSION_DENIED`; missing/invalid mutation CSRF
returns 403 `CSRF_REQUIRED`; unexpected errors return 500 `INTERNAL_ERROR`.
Unknown paths use sanitized `HTTP_ERROR`. Validation never echoes rejected values.
An unavailable access logger before route dispatch returns sanitized 503
`LOGGING_UNAVAILABLE`; the route has not run. A completion-log failure preserves
the actual response, including cookies and successful mutation status, and adds
`X-Logging-Status: degraded`. A secondary protected audit event records the request
ID and fixed failure category when SQLite remains available. Authentication file
log failures also preserve the committed login/session result. Mandatory mutation
audit remains in the mutation transaction and must succeed. If both diagnostic
sinks fail, independent completion-log persistence is not guaranteed; do not infer
rollback or retry a mutation from degraded file diagnostics.
No CORS origins are allowed by default.

Request-start and request-completion records are written under
`outputs/logs/api/YYYY-MM-DD/access.log` with route template (unmatched path is
`[unmatched]`), method, status, request ID, actor when resolved, duration and result.
Query strings, credential bodies, cookies and arbitrary exception text are omitted.
Unexpected errors have safe category/frame diagnostics in `exceptions.log`.
The shared logger supplies UTC dates, 2 MiB rotation and three backups. Audit
records are transactional SQLite records; file logs are not the audit authority.
Login authentication file events are emitted under `security/YYYY-MM-DD/authentication.log`.
Complete security-event coverage, known-error diagnostic detail, job/projection logging,
independent audit protection and every logging-failure scenario remain incomplete.

An offline smoke/regression check uses synthetic credentials and no TCP/device work:

```bash
PYTHONPATH=src python -m pytest -q tests/test_backend_foundation.py
```

For an operator-controlled HTTPS proxy, check unauthenticated behavior without
sending credentials:

```bash
curl --include https://backend.example.invalid/api/v1/devices
```

Expected: 401, correlation header and `AUTHENTICATION_REQUIRED`. Replace the example
hostname with the test proxy. The saved observation contracts below are implemented; the full released API,
managed job lifecycle/SSE/configuration scenarios and production deployment remain pending.

No device configuration, SSH, Teleport login, production credentials, Windows,
first-install, reverse-proxy or live-device validation was performed by Codex.


## Saved observation consumer contract (iteration-1 revision)

All four detail/resource GETs above require an authenticated session and device
permission. Ungranted IDs return 403 before device lookup. Unknown IDs for admins
return 404 `DEVICE_NOT_FOUND`. Saved GETs perform no transport/readiness checks.
Normalized model fields are represented in the checked-in foundation OpenAPI;
forwarding retains nested service details and tagged VLAN `ALL`/`NONE` strings.
VLAN objects expose `bridge_domain_id`, preserving named domains losslessly.

Every capability response has `data_available`, `items`, `scopes`, `attempts`:

- Never collected: `{"data_available":false,"items":[],"scopes":[],"attempts":[]}`.
- Complete authoritative empty: `data_available:true`, empty `items`, and a
  complete scope record with `source_run_id` and `observed_at`.
- Success: each item includes the normalized fields plus `source_run_id` and
  `observed_at`; scope records identify the exact covered identity or null for
  the full capability. Full and exact scope overlays follow capture ordering.
- Failed/incomplete follow-up: retained successful items and their original
  provenance remain; `attempts` reports `failed` or `incomplete` independently.
  A failure without prior successful data has `data_available:false`.

`scopes` contains preserved successful capture envelopes; use item provenance to
identify the effective source after overlays. No device collection endpoint exists
at this checkpoint: a fresh installation has no devices until a caller uses the
explicit SQLite library adapter. These reads do not imply producer integration.

After the separately documented operator HTTPS/bootstrap setup, this standalone
client can run on Linux or Windows with the dev requirements installed. It uses
no OrbitFlow Python internals, requests a password without echo, and prints only
saved responses (never the session cookie or CSRF token):

```python
import getpass
import httpx

base_url = input("Operator-controlled HTTPS backend URL: ").rstrip("/")
with httpx.Client(base_url=base_url, timeout=30) as client:
    login = client.post("/api/v1/auth/login", json={
        "username": input("Username: "), "password": getpass.getpass()})
    login.raise_for_status()
    csrf = login.json()["csrf_token"]
    try:
        devices = client.get("/api/v1/devices")
        devices.raise_for_status()
        for device in devices.json()["items"]:
            for resource in ("interfaces", "forwarding", "vlan-objects"):
                response = client.get(f"/api/v1/devices/{device['device_id']}/{resource}")
                response.raise_for_status()
                print(resource, response.json())
    finally:
        client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}).raise_for_status()
```

No automatic retry is used. On degraded logging, preserve the response and its
request ID and ask the administrator to inspect logging/audit health. A mutation
success still establishes its result; do not repeat it merely to obtain a log.

## Inventory job and workbook revision (unreleased)

Admin-only `GET /api/v1/targets` returns `{"items":["192.0.2.1"]}` from the
configured workbook (default `data/input/devices.xlsx`), never credentials.
`PUT /api/v1/targets/{management_ip}` requires CSRF and JSON `username`, `password`
(required secret strings, 1–1024 characters), optional `secret` (up to 1024).
It upserts a literal-cell row and returns 204 without credentials. Omitted `secret`
preserves an existing cell; an empty secret clears it. The workbook must already
exist with the required columns and at least one valid target. Only IP addresses
are accepted by these new administration/job interfaces. Existing CLI loaders
retain their prior contracts. Unknown columns and other sheets are preserved.
Duplicate IPs or headers and empty required credentials reject publication.
Backend writes use a cross-process advisory lock, private same-directory staging,
file synchronization, atomic replacement and a credential-free SQLite hash journal.
Durable audited intent precedes replacement; completion audit follows it. These
are separate filesystem/database commits. A lost completion audit can mean the
workbook was changed despite an error response. After replacement, failures
return HTTP 409 `PUBLICATION_UNKNOWN`; do not blindly retry a credential change.
Perform an authenticated GET targets to trigger hash reconciliation, then have
an administrator inspect the protected journal/audit before another write.
GET deliberately returns only addresses; it does not confirm credential values. The next locked administration
read/write reconciles the pending intent by content hash without rewriting the
workbook. An unexpected external edit fails closed for operator review. Manual
editors must not edit concurrently; they do not participate in the advisory lock.
Deletion and empty-workbook creation are supported as described below;
current physical-device group scopes are documented below.

`POST /api/v1/inventory-refresh-jobs` requires authorized admin/operator + CSRF and JSON
`{"management_ips":["192.0.2.1"]}` (1–1500 unique current workbook IPs).
It returns 202 with a typed job resource (including `job_id` and initially `state="queued"`); it performs no network
work in the HTTP request. `GET /api/v1/inventory-refresh-jobs/{job_id}` returns
a typed saved resource, or 404 `JOB_NOT_FOUND`. Fields include `job_id`, `state`,
`run_path` (admin-only run provenance, nullable before spool creation), fixed
`error_category` (nullable), `succeeded`, `failed`, and ordered `outcomes`.
Each outcome has input `position`, `management_ip`, `status`, `stage`,
`error_category` and `attempted_at`. Device errors use `device_failure`; pre-connection authorization denial uses
`permission_denied` without updating inventory attempt state; orchestration
failure uses `refresh_failed`, without arbitrary exception text. Outcome rows commit
as devices finish and are available through polling even while state is running.
A mixed batch finishes `partial`; all failed is `failed`; all successful is
`completed`. A run-level failure can coexist with successful device outcomes.
The run path is registered before collection and retained on later failure.
Queue states: queued, running, completed, partial, failed, interrupted.
Pre-0005 jobs preserve their original state and run path; their outcomes are not
backfilled. Empty outcomes for those historical jobs do not establish success.
422 `INVALID_TARGETS` rejects invalid selection; no credentials enter the queue.
Saved GETs never invoke transport.

Clients may send `Idempotency-Key`, an opaque case-sensitive ASCII identifier
containing 1–128 letters, digits, `.`, `_`, `:`, or `-`. Generate a fresh random
key for each intended submission and retain it while recovering a lost response.
Retries by the same authenticated actor with that key and identical **ordered**
targets return 202 with the original job and its **current** state, including after
restart, completion or removal of a workbook target. They do not repeat device
work or queue audit/events. A different target list or order returns 409
`IDEMPOTENCY_CONFLICT`; invalid keys return 422 `INVALID_TARGETS`. Authentication,
admin authorization and CSRF remain required on retries. Keys are actor-scoped;
only a digest is stored, transactionally with the accepted job and audit. Receipts
have no automatic expiry. An absent header preserves independent submissions.
Use a random identifier, never a credential, as a key. For example, add
`-H 'Idempotency-Key: inventory-request-001'` to a submission and reuse it only
to recover that request. This does not implement running-job cancellation.

Worker integration currently uses the internal Python service
`InventoryJobs(database, workbook, run_root=..., log_root=...).run_next(transport_config,
execution_config=None, authorize_actor=False)`. This compatibility-level internal
caller does not enforce account authority unless requested; the managed command
always sets `authorize_actor=True`. Do not run another caller alongside it.
One managed caller claims a queued job transactionally,
revalidates workbook membership, and invokes the existing shared refresh runner,
transport and resolver with `SqliteInventoryStore`. It returns the typed job resource or `None`
when no queued job exists. It retains the new run, including `r.db`, and generates
no Excel. Credentials are read at execution time. At exclusive worker startup,
`recover()` marks prior running claims interrupted, without replay. An operator
must make a new explicit request after reviewing interrupted evidence. An explicit Linux worker lifecycle/readiness gate and bounded durable SSE replay
are implemented as described below. Cooperative read/write cancellation and the
separate protected configuration lifecycles are now implemented in the later
sections. The HTTP server alone does not consume collection queues. Complete
service hardening/acceptance remains open; this is not a released service. No operator should run it against
production as part of validating this revision.

The underlying refresh API adds `inventory_store=None`, `export=True`, and
`target_addresses=None`, `on_spool_created=None`, and `on_attempt=None`; existing calls retain JSON/export behavior. An injected
store is used for all identity reads/writes. `export=False` returns the retained
run directory instead of an XLSX path. `target_addresses` restricts the rows from
the same loaded workbook snapshot, preserves the supplied address order for
one-based spool/callback positions, and rejects missing/duplicate selections.
`target_positions` retains its previous behavior. Canonical CLI/reporting defaults
remain unfinished; there is no legacy import or identity backfill.

Linux and PowerShell clients can use these same JSON contracts over the configured
TLS endpoint. The existing installation/bootstrap/start commands above remain
applicable; the separate Linux worker command is documented below. The OpenAPI
snapshot includes the added routes. Native Windows locking, live transport,
first-install and deployment validation remain operator-only pending work.

Optional synchronous callbacks receive the created spool directory before device
execution and each sanitized attempt tuple after its spool append, respectively.
A callback exception aborts the collection and preserves evidence; it must not be
used to authorize device configuration or to log credentials. API jobs use these
callbacks for durable provenance and device outcome progress.


## Managed Linux inventory worker and evidence completeness (iteration 6 revision)

The HTTP `serve` process never launches device work. An operator may explicitly
start the separate **read-only inventory** worker on the same Linux host, as the
same dedicated account with the same working directory and database/workbook.
It uses the existing shared bounded device execution and SQLite inventory store;
no configuration apply or Excel export is launched.

```bash
export PYTHONPATH="$PWD/src"
python -m orbitflow.backend --database data/application/orbitflow.db worker \
  --workbook data/input/devices.xlsx \
  --proxy teleport.example.net:443 --cluster example-cluster \
  --bastion-host example-bastion --bastion-user automation \
  --teleport-key-path /home/orbitflow/.tsh/keys/example/key \
  --teleport-cert-path /home/orbitflow/.tsh/keys/example/key-cert.pub \
  --config orbitflow.toml
```

Use actual operator-selected routing and active identity paths, never passwords
in command arguments. Optional `--tsh-path` defaults to `tsh`. `--config` defaults
to `orbitflow.toml` and loads the existing execution settings; `--workbook` defaults
to `data/input/devices.xlsx`. Global `--database` precedes `worker`. The worker is
Linux-only; existing Windows CLI and HTTP client contracts remain unchanged.
The owner's backend-only service scope excludes this daemon from the interactive
network menu. It is an explicitly selected service, not another console workflow.

Before claiming each job, the worker requires both Linux identity files and a
successful local `tsh --proxy=... status` (10-second timeout, output discarded).
Missing/expired/unavailable readiness leaves jobs queued and polls every two
seconds. This is a session prerequisite, not proof of target reachability or
certificate/cluster compatibility. The operator performs `tsh login` manually;
OTP/login is never automated. The submitting account must still be an enabled
administrator when work starts, and workbook membership is rechecked. Scope
administration remains unfinished; all job HTTP endpoints currently require admin.

A nonblocking kernel lock beside the resolved application database excludes a
second managed worker before recovery. Do not remove/replace this lock file or
run independent internal `run_next` callers alongside the daemon. On exclusive
startup, running claims become interrupted without replay. SIGTERM drains the
current batch then stops; KeyboardInterrupt marks the interrupted claim. A hard
kill leaves evidence for next-startup reconciliation. Reconnect never resubmits
work. Review retained evidence before an explicit new collection request.
The pending queue is bounded to 100 queued/running jobs; additional HTTP submissions
return 503 `QUEUE_FULL`. Each job accepts at most 1500 unique workbook addresses.

For operator-controlled service testing, adapt this systemd unit using an absolute
project/venv path and the command's actual nonsecret routing/identity arguments:

```ini
[Unit]
Description=OrbitFlow read-only inventory worker
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=orbitflow
WorkingDirectory=/opt/orbitflow
Environment=PYTHONPATH=/opt/orbitflow/src
ExecStart=/opt/orbitflow/.venv/bin/python -m orbitflow.backend --database data/application/orbitflow.db worker --proxy teleport.example.net:443 --cluster example-cluster --bastion-host example-bastion --bastion-user automation --teleport-key-path /home/orbitflow/.tsh/keys/example/key --teleport-cert-path /home/orbitflow/.tsh/keys/example/key-cert.pub
Restart=on-failure
RestartSec=5
KillSignal=SIGTERM
TimeoutStopSec=infinity
UMask=0077
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

Owner installation/start and TLS deployment validation are pending. Unlimited stop
time allows the read-only batch to drain; an operator hard stop deliberately leaves
an interrupted job. Packaged API/worker/TLS examples and local health/disk metrics
are now provided below; actual host deployment and monitoring acceptance remain
owner-dependent. Back up the application database through a consistent
SQLite backup process together with protected workbook and retained evidence; do
not copy only the live WAL database file or delete retained runs manually.

Job responses now include `requested`, `completed`, `unfinished`, and
`collection_state`: `not_started`, `collecting`, `complete`, `incomplete`.
`completed` counts persisted device outcomes; `failed` counts proven failed device
outcomes only, never unfinished targets. `requested = completed + unfinished` and
`completed = succeeded + failed`. `complete` requires normal batch completion,
all recorded outcomes and no run-level error. A `failed`/`interrupted` job may have
successful outcomes and unfinished targets; even zero unfinished with a callback
or finalization error remains `incomplete`. These metadata do not claim projection
or export completion. Pre-migration jobs have no invented outcome history.

Authorized `GET /api/v1/inventory-refresh-jobs/{job_id}/events` returns
`text/event-stream`. A connection replays committed events in pages of at most
1000, then tails new progress while the job is queued/running. There is no
per-client event queue: ASGI send provides backpressure, and the next page is
read only after the current page is consumed. Database reads run off the event
loop; status reads use a read snapshot without reserving SQLite's writer lock.
An idle stream sends comment heartbeats about once a second. It closes after
terminal events are drained, client disconnect, authorization loss, or a 60-second
connection lifetime checked between pages. Slow-client transport timeouts must
also be configured on the reverse proxy. Reconnect after `retry: 1000` milliseconds
using `Last-Event-ID`; persist IDs and deduplicate on reconnect. Fetch terminal
job GET and stop reconnecting when terminal progress has been consumed.

Zero starts replay. Other cursors must name an event belonging to this job;
foreign, future, malformed, negative or overflowing cursors return 422
`INVALID_EVENT_CURSOR`. Global event IDs can have gaps within a job; this does
not imply lost progress. Events are retained across restart. Unknown job is
404 `JOB_NOT_FOUND`. Authorization is checked on reconnect and each page/poll;
revocation/expiry after HTTP headers emits `authorization_expired` with empty
JSON data and closes. Sign in again before reconnecting. No network collection
is triggered by events GET. Polling GET remains available for clients without SSE.

Events use `id`, `event` (`accepted`, `state`, `outcome`, or migration `checkpoint`)
and JSON `data` fields `event_id`, `kind`, `state`, `completed`, `succeeded`,
`created_at`. Event records commit in the same transaction as job/outcome changes;
rollback never publishes them. Fetch the job resource for requested/unfinished,
error and complete per-device details. Old jobs receive a truthful current-state
migration checkpoint, not fabricated past events. Cursor IDs are global but replay
is strictly filtered to the selected job. Client example (Linux; PowerShell uses
`curl.exe` with the same arguments and a protected cookie jar):

```bash
curl --no-buffer --cookie /protected/session.cookies \
  --header 'Last-Event-ID: 0' \
  'https://backend.example.net/api/v1/inventory-refresh-jobs/JOB_ID/events'
```

No service start, Teleport login, native Windows test, live device test or fresh
installation was performed by Codex. Retained inventory-job provenance is not the
central all-workflow run registry; the new backend-only catalog/replay subset is documented below. Artifact access/export/cleanup remain unavailable.
Canonical CLI defaults, target deletion/empty creation, users/groups/device scopes,
all producer integrations and remaining milestones B–F require same-Issue revision.


### Empty workbook bootstrap and target deletion (unreleased)

`GET /api/v1/targets` returns `{"items":[]}` for a missing or valid header-only
workbook. It does not create the workbook. Admin/CSRF-protected
`PUT /api/v1/targets/{management_ip}` creates the first workbook and required
headers atomically when absent. Its existing credential body and 204 response
remain unchanged; created credential files use private temporary-file permissions.

`DELETE /api/v1/targets/{management_ip}` requires an administrator session and
`X-CSRF-Token`, has no body, and returns 204 with no content. It removes target
authority and its credential row, preserving other workbook sheets, observations,
historical IDs, plans and run evidence. Absent target deletion is idempotent and
audited. Deleting the final row leaves a valid header-only workbook; ordinary
collection APIs still reject empty selections. A queued job rechecks membership
before collection and fails closed if its target was removed. Deleting a target
does not interrupt already issued device work; operator coordination is required.

Linux (`curl.exe` on PowerShell accepts the same arguments; use a protected
cookie jar and a CSRF value obtained from login):

```bash
curl --request DELETE --cookie /protected/session.cookies \
  --header "X-CSRF-Token: $CSRF_TOKEN" \
  'https://backend.example.net/api/v1/targets/192.0.2.1'
```

Unauthenticated requests return 401; missing/invalid CSRF or non-admin returns
403; invalid IP or invalid workbook returns 422 `INVALID_TARGET`. Lost completion
recording after replacement returns 409 `PUBLICATION_UNKNOWN`; read back targets
for journal reconciliation before retrying. Unknown external-editor contents
remain blocked for operator review; this revision provides no automatic conflict
resolution or HTTP journal override. All target mutations journal intent and audit
before replacement; mandatory audit failure prevents publication. Do not edit the
workbook concurrently outside the administration lock. Native Windows locking,
first-install and live authorization remain owner validations pending.

The shared `orbitflow.targets.load_targets(path, *, isolate_invalid=False,
allow_empty=False)` permits valid header-only files only with explicit
`allow_empty=True` for administration. Default collection behavior still raises
`ValueError` when no device rows exist; missing/invalid required headers still fail.


## Canonical inventory and historical compatibility

`orbitflow.inventory.open_inventory_store(path='data/application/orbitflow.db',
writable=True)` is the common selector used by inventory refresh, interface/VLAN
reports, MAC lookup, compliance, backups, predefined observation/execution, Manual
Configuration and offline v1 plan creation. `.db`, `.sqlite`, `.sqlite3` select
application SQLite; other explicit paths retain the legacy JSON contract.
Writable SQLite calls initialize/migrate before device work, while
`writable=False` requires an existing database and never migrates. Offline v1
plan creation uses this mode and never connects. Unpooled workflow connections
close after each operation; the API retains its managed connection pool.

New operator CLI defaults and newly created console profiles use the application
path. Existing console profiles and explicit `--inventory-path old.json` (v1:
`--inventory old.json`) remain unchanged. To opt into SQLite in an existing
profile, deliberately set `paths.inventory = "data/application/orbitflow.db"`.
Do not rename a JSON file to `.db`; select a new path and collect afresh.

The conventional `data/application/orbitflow.db` layout checks its sibling
`data/inventory/inventory.json` solely for historical physical IDs, only when a
fresh successful observation proves a unique matching vendor/serial. It copies
only that ID, and saves fresh facts and newly observed addresses. Uncollected and
failed targets do not gain historical observations. No hostname/IP-based ID
adoption occurs. Duplicate serial matches or an ID already used by another
physical device fail closed. Explicit custom SQLite paths have no implicit JSON
reference unless their layout is the conventional one; Python callers may supply
`legacy_identity_path` to `SqliteInventoryStore` explicitly. Existing plan JSON,
approvals, artifact paths and JSON snapshots are never rewritten. ID compatibility
does not waive fresh execution identity, digest, approval or backup checks.

## Account, group and scope administration

These are implemented unreleased routes, rather than the illustrative target
routes in the consumer index. All mutations require session authentication and
`X-CSRF-Token`; all administration requires the enabled `admin` role. Protected
account/group mutations recheck admin authority inside their audit transaction.

| Route | Inputs and result |
|---|---|
| `GET /api/v1/users` | `items` of `user_id`, `username`, `role`, `disabled`; never hashes/passwords |
| `PUT /api/v1/users/{username}` | JSON `role` (`admin`, `operator`, `viewer`), `disabled` (strict boolean, default false), optional `password` (12–1024 characters); password required for new users; returns sanitized account |
| `GET /api/v1/device-groups` | `items` of `group_id`, `name`, sorted `user_ids`, sorted `device_ids` |
| `PUT /api/v1/device-groups/{name}` | Replace explicit `user_ids` (default empty, max 1000) and `device_ids` (default empty, max 1500); IDs must exist and be unique; returns the group |

Names contain 1–64 ASCII letters/digits/underscore/hyphen. Empty group membership
revokes grants without deleting observations, accounts, history or audit. Unknown
members/invalid names return 422 `INVALID_GROUP`; invalid accounts/passwords return
422 `INVALID_ACCOUNT`. Unknown JSON fields are rejected. Removing/demoting the
last enabled admin returns 409 `LAST_ADMIN_REQUIRED`, including concurrent changes.
Changing password/role/disabled status revokes that user's sessions. Group edits
take effect on the next permission check without requiring a new login.
Mandatory audit failure rolls back account/group writes and returns a safe 500
(or 503 if diagnostics are unavailable), never a successful mutation response.

| Role | Saved state | Inventory collection | Administration |
|---|---|---|---|
| admin | All devices | All current workbook targets | Accounts, groups, workbook, health |
| operator | Explicit group device IDs | Group devices at their **current** owned workbook address | Denied |
| viewer | Explicit group device IDs | Denied | Denied |

Scopes grant physical device IDs, not historical IP membership. Newly unknown
addresses need admin collection before assigning a saved-device group. Address
replacement does not grant access to the replacement hardware. Neither groups nor
these groups grant configuration execution. Implemented configuration routes
require separate current administrator authority and explicit workflow safeguards.
Job permissions are checked before queueing, at managed-worker start, and before
each device connection; a revoked target cannot start another connection. Work
already using an open session may finish; no forced connection teardown or
cancellation is implemented. A pre-connection denial records an authorization-stage failed
outcome with `permission_denied`; it does not change saved inventory collection
status or pretend a device collection occurred.

`GET /api/v1/devices?limit=100&offset=0` now returns typed
`{"items":[],"total":0,"offset":0,"limit":100}` for empty authorized state.
`limit` is 1–500; offset is 0–2147483647. Rows sort by stable device ID; total and
page use one database snapshot. The added pagination fields and default page size
replace the prior unreleased unbounded device list contract. Per-device inventory,
interfaces, forwarding and VLAN-object GETs enforce the same groups; ungranted
IDs return 403 `PERMISSION_DENIED`. Admin nonexistent IDs return 404. Saved reads
remain connection-free. All saved metadata for a granted physical device, including
its observed address history, is within that grant.

Operators can submit inventory jobs only for permitted targets and inspect only
their own jobs while all targets remain permitted. Admins inspect all jobs.
Viewers cannot inspect jobs. Operator job responses set administrative `run_path`
to null. SSE checks current session and job scope on every page/poll; revocation
emits `authorization_expired` and closes. Permission failure before opening SSE
returns 403. Successful inventory POST still means accepted (202), not collected;
API collection never auto-exports Excel. Idempotent retries still require current
scope even if the key's receipt exists.

Example account/group administration after obtaining an admin cookie and CSRF
token (substitute real opaque IDs returned by saved-resource APIs):

```bash
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -H 'Content-Type: application/json' \
  -X PUT --data '{"user_ids":["USER_ID"],"device_ids":["DEVICE_ID"]}' \
  https://backend.example.net/api/v1/device-groups/edge
```

```powershell
$headers = @{ 'X-CSRF-Token' = $csrf }
$body = @{ user_ids = @('USER_ID'); device_ids = @('DEVICE_ID') } | ConvertTo-Json
Invoke-RestMethod -Method Put -WebSession $session -Headers $headers -ContentType 'application/json' -Body $body -Uri 'https://backend.example.net/api/v1/device-groups/edge'
```

For password creation/reset, supply a protected request body using the schema
above; avoid shell command history containing passwords. Only admins currently
reset passwords; self-service password changes, custom role/permission management,
account/group hard deletion, session listings, broader rate limits and complete
artifact/configuration authorization remain pending. User/group lists are not yet
paginated. No service/TLS, Windows, Teleport or live-device validation is claimed.


## Core report producer and offline replay (partial Milestone B)

Default SQLite-backed `reporting.run_report` captures interfaces, forwarding and
VLAN objects independently through existing capability services. Successful
verified vendor/serial inventory is required. Each per-device report outcome now
includes version-1 capability envelopes after the existing four payload fields;
legacy exporters continue to use their existing fields. Envelopes contain normalized
records, verified device ID, capture-start UTC timestamp, explicit full scope,
success and complete-for-scope. They are sanitized and committed in `r.db` before
projection. A failed interface capture cannot prevent successful VLAN publication,
or erase existing interface facts. A successful empty capture is authoritative.
Unverified serial-less devices still report through existing CLI behavior but do
not publish reusable cross-vendor state. Explicit JSON compatibility runs retain
their earlier behavior and do not project into an unrelated application database.

After durable collection completes, and **before** Excel export,
`orbitflow.backend.producers.replay_core_report(spool_path, database)` publishes
one device at a time from retained evidence using existing P1–P5 receipts. It
returns the number of envelopes processed (including idempotent receipts). It
requires an existing application database and a trusted local completed
`interface_vlan_report` run. There is no HTTP path/download adapter. Older report
records without envelopes are skipped, never backfilled. Projection failure leaves
the run intact for offline retry; Excel failure does not undo saved observations.
New reports with capability envelopes retain their source run even after successful
Excel export. Other workflows and reports without envelopes still have their
prior retention behavior; universal retention/all-workflow registration remains open. A backend-run catalog/replay subset is now implemented below.
An explicit low-level `export_report_spool(..., cleanup=True)` still requests
cleanup under the existing spool safeguards; this is not dependency-aware admin
cleanup and must not be represented as that completed milestone.

```python
from orbitflow.backend.database import ApplicationDatabase
from orbitflow.backend.producers import replay_core_report

database = ApplicationDatabase('data/application/orbitflow.db')
try:
    processed = replay_core_report('outputs/runs/interface_vlan_report/RUN_ID', database)
finally:
    database.close()
```

This replay performs no device access or Excel export. Do not retry collection to
recover a projection failure. Exact interface/QinQ/named-domain/ALL/NONE facts
come from normalized capability models; report rows are not reinterpreted. Core HTTP jobs and exact-scope producers are now implemented below, including
a bounded 1500-target synthetic producer integration. Central replay/checkpoint
administration and complete vendor collection fixtures remain outstanding. This is not full B acceptance.


Offline v1 planning against a corrupt/unavailable SQLite inventory returns its
existing sanitized refusal/exit-code 2; it does not repair or overwrite that
file, connect to a device, or expose database exception details. This tested
refusal is not a complete SQLite backup/restore/corruption recovery service.


## Core HTTP collection jobs

`POST /api/v1/core-collection-jobs` is an authenticated, CSRF-protected read-only
collection request for admins or scoped operators. It shares the existing bounded
SQLite queue and exclusive managed Linux worker with inventory refresh. No second
scheduler/pool or device execution engine is introduced. The service command
`python -m orbitflow.backend worker ...` now processes both request kinds. Server
`serve` still only accepts/reads requests; it never runs jobs itself.

Request JSON (unknown fields rejected):

```json
{
  "management_ips": ["192.0.2.1"],
  "capabilities": ["interfaces", "forwarding", "vlan_objects"],
  "scopes": {
    "interfaces": "GigabitEthernet0/1",
    "forwarding": "GigabitEthernet0/1"
  }
}
```

- `management_ips`: required, 1–1500 unique current workbook IPs, preserving order.
- `capabilities`: optional; defaults to all three shown, 1–3 unique values. This
  field is a set with deterministic canonical order. MAC/compliance/backups are
  not core-job capability values.
- `scopes`: optional object mapping selected capabilities to null/full or one exact
  normalized identity, 1–256 characters without control characters. Omitted keys
  are full capability scope. Interfaces/forwarding use the exact saved model name;
  no vendor-specific interface guessing or synthetic interface is introduced.
  `vlan_objects` scope is a JSON string encoding `[object_type, object_id]`, e.g.
  `"[\"vsi\",\"named-domain\"]"`. The service canonicalizes pair whitespace.
  Scope for an unselected capability is invalid. Full capture followed by saved
  GET supplies exact keys for clients that do not already know the identities.

It returns **202**, typed `CoreJob`, before any networking. Optional
`Idempotency-Key` follows the inventory contract and binds actor, ordered targets,
request kind, capability set and scopes. Changed kind/selection/scope returns 409
`IDEMPOTENCY_CONFLICT`. Invalid selections/scopes/workbook targets return 422
`INVALID_TARGETS` (schema violations: 422 `INVALID_INPUT`); ungranted/mixed-scope
selection returns 403 `PERMISSION_DENIED`; combined queued/running capacity 100
returns 503 `QUEUE_FULL`. Same-key retries still require current permission.

`GET /api/v1/core-collection-jobs/{job_id}` returns the typed saved job, with the
same admin/operator-own-job/current-target permission rule as inventory jobs.
The wrong request-kind URI returns 404 `JOB_NOT_FOUND`. `.../{job_id}/events` uses
the same live SSE journal/cursor/reconnect/revocation semantics and limits below.
SSE events retain lifecycle/per-device counters; pull job detail to inspect
per-capability collection and projection status. Neither saved GET nor reconnect
starts or repeats device work.

Additional response fields:

| Field | Meaning |
|---|---|
| `capabilities`, `scopes` | Canonical accepted selection |
| `capability_outcomes` | Ordered position/address/device ID/capability/scope with collection `status` (`success`, `failed`, `not_collected`) and `projection_status` (`pending`, `published`, `superseded`, `failed`, `incomplete`, `not_applicable`) |
| `projection_state` | `not_started`, `pending`, `complete`, `incomplete`; complete means all capability outcomes reconciled, not that they all collected successfully |
| `collection_state` | Persisted collection completion, independent of projection; may be `complete` on a terminal failed projection job |

Existing device `outcomes`, `completed`, `succeeded`, `failed`, `unfinished` count
target processing. A device with any requested capability failure is a failed
device outcome; independently successful capabilities can still publish. Any
successful capability in such a failed batch makes overall state `partial`.
Failures before collection have `not_collected` capability outcomes, without
inventing empty authoritative data. Verified vendor/serial is required for reusable
state. Failure after complete collection/projection can produce `state=failed`,
`error_category=collection_failed` with successful device outcomes: this is an
orchestration/projection error, not proof those devices failed. Collection and
projection metadata explicitly distinguish this situation. Pending projection
rows and retained r.db support operator recovery without rerunning collection;
central recovery API is still pending.

Worker permissions/workbook membership are rechecked, with device-scope checks
immediately before connection. It invokes existing shared report collection with
`export=False`, selected capabilities/scopes, injected application inventory,
quiet presentation and durable callbacks. It skips report-only aggregation and
Excel rendering. Per-device outcomes commit after their sanitized r.db append;
capability rows share the outcome transaction. Wrong positions, duplicates or
scope associations fail closed without invented device failures. Collection
completion commits before projection; source r.db is retained even if publication
fails. Shared `InventoryJobs.run_root` applies to both kinds (default
`outputs/runs/inventory_refresh`); core manifests have task `interface_vlan_report`.
No application path is an authorized artifact download endpoint.

Python service additions: `InventoryJobs.submit(..., capabilities=None, scopes=None)`
keeps inventory semantics when capabilities is None; selected values create a core
job. `reporting.run_report(..., export=True, inventory_store=None,
capabilities=None, scopes=None, authorize_target=None, on_spool_created=None,
on_attempt=None, on_collection_complete=None, on_projection=None)` keeps prior
CLI export behavior by default; no-export returns retained spool path. Callback
failure propagates and retains evidence. `on_attempt(position,address,payload)`
runs on the owner after durable append; collection completion and projection
callbacks follow their corresponding durable commits. These are service adapters,
not a new operator CLI action or configuration execution authorization.

Example using an existing authenticated cookie/CSRF token:

```bash
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -H 'Idempotency-Key: core-example-001' \
  -H 'Content-Type: application/json' --data '{"management_ips":["192.0.2.1"],"capabilities":["interfaces"],"scopes":{}}' \
  https://backend.example.net/api/v1/core-collection-jobs
```

```powershell
$body = @{ management_ips = @('192.0.2.1'); capabilities = @('interfaces'); scopes = @{} } | ConvertTo-Json
$headers = @{ 'X-CSRF-Token' = $csrf; 'Idempotency-Key' = 'core-example-001' }
Invoke-RestMethod -Method Post -WebSession $session -Headers $headers -ContentType 'application/json' -Body $body -Uri 'https://backend.example.net/api/v1/core-collection-jobs'
```

The 1500-target synthetic test covers bounded shared scheduling, all positions,
committed capability projection and no missing outcomes. It uses synthetic device
contexts/capability outputs, not 1500 live devices or vendor completeness acceptance.

## Saved MAC observations (partial extended resources)

`GET /api/v1/devices/{device_id}/mac-addresses` is typed, offline and subject to
the same physical-device grants as the other saved resources. Ungranted IDs return
403; admin unknown IDs 404. Before collection it returns `data_available=false`,
empty `items`, `scopes`, `attempts`, `metadata`. Fresh full-table or exact-MAC
CLI/Python `run_lookup` collections using SQLite now commit explicit versioned
MAC envelopes in retained r.db and project independently of Excel success.
Direct `collect_device` defaults to its existing five row groups and exception
contract; internal `capture=True` opts into the trailing envelope.

Items group by normalized MAC with an `entries` list of original normalized
`MacEntry` observations. Duplicate entries remain distinct; CPU/static/remote,
original type/kind, attachment, domain, slot scope and ifindex remain preserved.
No physical interfaces or VLANs are inferred from numeric domain/service IDs.
Each group carries source-run/time provenance. An exact-MAC authoritative empty
clears only that MAC; a full authoritative empty clears covered full state.
Failed MAC table capture preserves earlier facts and records a failed capability
attempt independently of successful inventory/enrichment. Connection/identity
failures before a verified MAC capture do not invent a physical MAC outcome.
Optional enrichment failure does not invalidate a complete raw normalized table.

`metadata` contains latest source totals per published scope: `scope`,
`source_run_id`, `observed_at`, `table_total`, `selection_total`, `scoped_totals`
(label/count pairs), and `source` (the collection command, never raw output).
Selection count counts preserved entries in that scope. A table-supplied total
is not compared to VLAN address space or replaced by a selected count. Mixed full
and newer exact scopes retain separate provenance; older metadata is not proof
of one coherent fresh full snapshot. Facts, attempts and metadata are read in one
deferred SQLite snapshot without reserving the writer lock.

`orbitflow.backend.mac_projection.replay_mac_run(spool_path, database)` projects
completed new MAC evidence without network/Excel, returns processed-envelope
count, and uses existing generation/receipt ordering. Legacy row-only runs are
skipped, never backfilled. Full/exact-MAC source evidence remains after successful
or failed export. Validated VLAN views and MAC HTTP collection jobs are now
implemented below. Compliance/backup projection, protected artifact downloads
and complete C acceptance remain outstanding. Existing vendor
command candidates remain pending owner live validation as documented in the MAC
capability guide.

## Bounded event-stream admission and failure recovery

One app/managed HTTP process admits at most **32 active SSE streams**, at most
**8 per authenticated account**, across inventory and core job routes. It rejects
excess connections immediately with 503 `STREAM_LIMIT` rather than queueing
unbounded waiters. Close an existing stream and reconnect later using its last
committed event ID. The 60-second lifetime, bounded 1000-event pages, heartbeats,
client backpressure and permission rechecks still apply. Admission is released on
normal completion, disconnect, exception or a failed ASGI send before body
iteration starts. This is per app process; it is not a distributed admission limit.
Initial supported deployment remains one HTTP worker process.

Python `create_app(..., max_event_streams=32, max_event_streams_per_actor=8)` accepts
integer service limits: total 1–256, per-account 1–total. Authentication, job scope
and cursor validation precede admission. This does not implement complete service
rate limiting, scheduling fairness or deployment/proxy/socket load acceptance.

A journal/status read failure after HTTP headers emits:

```text
event: stream_error
data: {"code":"EVENT_STREAM_UNAVAILABLE","retryable":true}
```

The stream then closes, without an invented event ID or an arbitrary exception
message. Retry the stream with the last committed ID; do not resubmit collection.
The API logs a sanitized exception chain with request/actor/job correlation in
`api/YYYY-MM-DD/exceptions.log`; failed diagnostic logging attempts the existing
fixed-category secondary audit. A simultaneous loss of both sinks remains an
availability limitation. Authorization loss still emits `authorization_expired`.
An SSE transport/journal failure never changes the durable job's execution state.


For trusted Python MAC projection producers, `Capture.metadata` must accompany
successful `mac` captures with exactly `table_total`, `selection_total`,
`scoped_totals`, `source`; totals are nonnegative integers and selection total
must equal preserved entry count. Records are `MacGroup(mac, entries)` wrappers
around normalized `MacEntry` values, with normalized MAC association enforced.
Invalid metadata rolls back facts, attempts and receipt together. Use
`mac_capture`/`replay_mac_run` for the existing workflow rather than constructing
metadata from Excel rows. Core capability selection still defaults to exactly
interfaces/forwarding/VLAN objects; adding MAC persistence does not change the
core HTTP enum or default collection commands.


## Validated VLAN MAC views and MAC collection jobs

`POST /api/v1/mac-collection-jobs` uses the existing durable bounded queue,
exclusive worker, current workbook authority and admin/scoped-operator refresh
permission. It requires a valid session and CSRF token. It is read-only on devices
and never generates Excel automatically. Saved GET/reconnect never starts work.

```json
{"management_ips":["192.0.2.1"],"mac":"aabb.ccdd.eeff","vlan":100,"xr_location":"0/RP0/CPU0"}
```

| Input | Contract |
|---|---|
| `management_ips` | Required ordered list, 1–1500 unique authorized workbook IPs |
| `mac` | Optional/null; existing normalizer accepts dotted, colon and four-digit hyphen forms, canonicalizes lowercase colon notation; omitted means all MACs |
| `vlan` | Optional/null; strict JSON integer 1–4094, rejecting booleans, floats and numeric strings; omitted selects the raw full/exact-MAC view |
| `xr_location` | Optional, default `0/RP0/CPU0`; existing MacService validation accepts numeric slot/RP CPU location, never arbitrary CLI |

Unknown body fields are rejected. Invalid schema inputs return 422 `INVALID_INPUT`;
invalid MAC/location/selection or workbook targets return 422 `INVALID_TARGETS`.
Unauthorized/mixed device scopes return 403; missing CSRF returns 403; global queue
capacity returns 503 `QUEUE_FULL`. Optional `Idempotency-Key` binds actor, ordered
targets, job kind, canonical MAC/VLAN/location. A changed filter/kind returns 409
`IDEMPOTENCY_CONFLICT`; equivalent MAC notation recovers the same request.

202 returns typed `MacJob`: existing counts/device outcomes plus `kind=mac`,
canonical `mac`, `vlan`, `xr_location`, capabilities/scopes, capability outcomes and
separate projection/collection state. Raw selection uses capability `mac` and
null/exact-MAC scope. Mapped selection uses `mac_vlan` and compact JSON pair
scope `[vlan, mac-or-null]`, e.g. `[100,null]`. Job detail and live events are at
`GET /api/v1/mac-collection-jobs/{job_id}` and `.../{job_id}/events`, with existing
cursor, stream admission, ownership/current scope and revocation rules. A job ID
on a wrong kind URI returns 404. Operators never receive administrative run paths.

The worker uses the shared `run_lookup(..., export=False, inventory_store=...)`.
This returns retained r.db and skips Excel. It loads credentials at execution,
rechecks target permissions immediately before connection, and records outcomes
only after durable append. Failed permission checks before connection are
`stage=authorization`, `permission_denied`, `not_collected`; they do not change
successful inventory status. A transport `PermissionError` is separately a
collection/device failure. The existing session/context/shared MAC/interface/VLAN/
bridge services are reused; no vendor parser or worker pool is duplicated.

For a VLAN view, only existing `enrich` results prove membership. Raw bridge-domain,
EFP, PW/internal IDs or service-name digits are never interpreted as VLANs by
publication. Every relevant raw entry must have a proven nonempty normalized
VLAN relationship for complete coverage. An exact-MAC filter limits this coverage
check to that MAC; an unrelated unknown MAC cannot invalidate its exact scope.
A recognized empty raw table proves an empty VLAN selection. Unknown/ambiguous
mapping yields `status=incomplete`, `projection_status=incomplete`, and a target
outcome with `incomplete_scope`; previous covered facts remain. This is not a
connection failure or a successful authoritative empty. Independent table success,
complete scope and projection success remain separate facts.

`GET /api/v1/devices/{device_id}/mac-addresses?vlan=100` reads the mapped view,
returning the typed VLAN variant with root `vlan=100` and items containing `vlan`.
It enforces the same saved-device grants and stays offline. Without `vlan`, GET
reads the existing raw full/exact-MAC variant. These are distinct authorities: raw table capture does not
prove VLAN mappings, so neither view silently replaces the other. Within mapped
views, full VLAN scope replaces only that VLAN; exact MAC+VLAN replaces only that
pair; other VLANs/MACs survive. Capture generations/receipts preserve newer exact
facts against older overlapping full-VLAN captures. Duplicates, original entry
fields and source table/scoped/selection totals remain intact. Empty, unavailable
and incomplete states retain their distinct facts/attempts/provenance.

Version-2 durable MAC envelopes include capability, scope and completeness. Existing
version-1 full/exact-MAC envelopes remain replayable; row-only legacy runs are not
backfilled. Pure Python `mac_capture(..., vlan=None, observations=None)` uses
normalized enrichment objects for VLAN proof. `run_lookup` adds `export=True`,
`inventory_store`, `authorize_target`, `on_spool_created`, `on_attempt`,
`on_collection_complete`, `on_projection`; default CLI output and standalone
`collect_device` five-group behavior stay compatible. `replay_mac_run` accepts a
trusted run path (or an already leased ResultSpool), with optional publication
callbacks/authorization used by the registry. It never connects or exports.

```bash
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -H 'Idempotency-Key: mac-vlan-example-001' \
  -H 'Content-Type: application/json' --data '{"management_ips":["192.0.2.1"],"vlan":100}' \
  https://backend.example.net/api/v1/mac-collection-jobs
```

```powershell
$body = @{ management_ips = @('192.0.2.1'); vlan = 100 } | ConvertTo-Json
$headers = @{ 'X-CSRF-Token' = $csrf; 'Idempotency-Key' = 'mac-vlan-example-001' }
Invoke-RestMethod -Method Post -WebSession $session -Headers $headers -ContentType 'application/json' -Body $body -Uri 'https://backend.example.net/api/v1/mac-collection-jobs'
```

Candidate vendor command/live invocation validation remains owner-controlled.
This implements MAC scope/job functionality, not compliance/backup resources or
all extended-resource acceptance.

## Central backend-run catalog and audited replay (partial run management)

New inventory/core/MAC job runs register in application SQLite before device
collection, atomically with the job's run pointer and `run_registered` audit.
Registration validates configured roots, no symlink traversal, run identity,
source-job kind and allowed read-only tasks. Completed jobs synchronize collection/
projection state; exclusive-worker interruption recovery reconciles incomplete
catalog records without repeating device work. Existing historical CLI/job source
paths are not automatically imported into this catalog.

Run history allows enabled admins and scoped operators. Operators see only their
own backend jobs whose targets remain authorized through current device groups.
CLI and protected runs remain admin-only. Replay, protection and cleanup require
admin; every mutation also requires CSRF. Viewers cannot browse run history.

| Endpoint | Result |
|---|---|
| `GET /api/v1/runs?limit=100&offset=0` | Typed page `items,total,limit,offset`; limit 1–500, offset 0–2147483647; newest registration first, run-ID tie order |
| `GET /api/v1/runs/{run_id}` | Typed metadata or 404 `RUN_NOT_FOUND` |
| `POST /api/v1/runs/{run_id}/replay` | Explicit projection replay; 200 `run` metadata and `processed` envelope count (including reused receipts) |

Metadata exposes opaque run/job IDs, task, lifecycle state, projection state,
current source availability, size in bytes (null when unavailable), registration/
update timestamps. It omits filesystem paths and source contents. Available source
state reflects its current manifest, with interrupted incomplete jobs marked
interrupted and explicit replay markers retained for reconciliation. List count
and page share a database snapshot; filesystem availability/size are current
best-effort observations, not a filesystem transaction. Missing/invalid/out-of-root
or linked source is unavailable rather than an arbitrary-path read. API clients
supply only registered opaque IDs, never filesystem paths.

`RunRegistry(database, roots=None)` defaults to trusted `outputs/runs`,
`outputs/reports` and `outputs/backups` under the service working directory. Worker registration trusts its operator-configured
`InventoryJobs.run_root`. For a custom deployed root, explicitly configure the
matching trusted app root via `create_app(..., run_roots=(... ,))`; HTTP clients
cannot change roots. The default worker root remains
`outputs/runs/inventory_refresh` for all collection kinds, with manifest task
identifying inventory/core/MAC. Public Python registry reads are trusted-local;
HTTP enforces current role/ownership/group authorization and mutation audit.

Replay takes the existing shared OS-released source lease before its audited
intent, is nonwaiting, and allows at most one replay per registry/app instance.
Busy/incomplete sources, active collection and unsupported replay (including
inventory evidence without capability envelopes) return 409 `RUN_NOT_REPLAYABLE`.
Only `interface_vlan_report` and `mac_table` normalized envelopes may publish;
configuration/protected tasks register metadata but cannot replay here. Admin authority is
rechecked before every publication and capability checkpoint update. Repeated
replay uses durable receipts, updates projection checkpoints and preserves the
original job outcome/error history. It never retries device collection, exports
Excel, replays configuration, downloads or deletes evidence.

Source unavailable returns 503 `RUN_UNAVAILABLE`. A known replay read/publication
failure returns safe 503 `REPLAY_FAILED`; retained evidence and prior receipts
remain for recovery. Mandatory intent audit failure prevents publication. If
publication committed but completion audit/recording failed, 409
`REPLAY_RECORDING_UNKNOWN` requires catalog/audit reconciliation. A stale replay
marker can resume only after acquiring the source lease; a dead process releases
that lease. Replaying again is idempotent and cannot repeat device work, but do
not treat a failed HTTP response as proof no state was published. Failed replay
has a durable `run_replay_failed` audit when the audit store remains writable.
Simultaneous loss of database/audit requires operator recovery; it is not claimed
as a successful completed operation.

```bash
curl -b cookies.txt 'https://backend.example.net/api/v1/runs?limit=25&offset=0'
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -X POST \
  https://backend.example.net/api/v1/runs/RUN_ID/replay
```

```powershell
Invoke-RestMethod -WebSession $session -Uri 'https://backend.example.net/api/v1/runs?limit=25&offset=0'
Invoke-RestMethod -Method Post -WebSession $session -Headers @{ 'X-CSRF-Token' = $csrf } -Uri 'https://backend.example.net/api/v1/runs/RUN_ID/replay'
```

The initial backend-run catalog/replay subset above is extended by migration
0013 and the CLI retention/export/cleanup contract below. Automatic expiry remains
disabled; historical unregistered sources keep their local recovery semantics.

### Universal CLI retention, protected exports and selected cleanup (2026-11-15)

Migration `0013_run_retention` preserves existing catalog/job identities and adds
CLI provenance, protection, export journals, dependencies and cleanup tombstones.
All new shared-spool runs retain `r.db` after successful output. The nine
application tasks (inventory refresh/validation, interface/VLAN report, MAC,
compliance, backup, configuration observation/execution and manual configuration)
register before collection. CLI catalog UUIDs are separate from existing physical
run names, including short names that repeat across different roots. Existing
historical CLI manifests remain recoverable without implicit inventory import or
renaming. Configuration/backup/observation/manual evidence is protected by default.
No age-based automatic expiration or arbitrary path adoption occurs.

Registration audit failure prevents collection. A failed secondary catalog
lifecycle checkpoint cannot invalidate an already published CLI report: source
manifests remain authoritative and a fixed warning requests reconciliation. Run
metadata includes `source_run_id`, nullable `source_job_id`, `origin` (`cli` or
`backend`), `protected` and nullable `deleted_at`. Tombstones remain browsable;
job/device history is unchanged. Source paths and source contents are never public.

| Endpoint | Authorization and result |
|---|---|
| `POST /api/v1/runs/{run_id}/protect` | Admin + CSRF; permanently retain additional evidence; 409 if already selected for cleanup/deleted |
| `POST /api/v1/runs/{run_id}/exports` | Admin or owning scoped operator + CSRF; offline XLSX from complete inventory/interface/MAC/compliance source; returns export metadata |
| `GET /api/v1/runs/{run_id}/exports?limit=100&offset=0` | Same current role/ownership/target scope; page `items,total,limit,offset` (1–500, offset 0–2147483647) |
| `GET /api/v1/run-exports/{export_id}` | Same current scope; metadata with `export_id,run_id,state,digest,size_bytes,created_at` |
| `GET /api/v1/run-exports/{export_id}/download` | Same scope and live session; integrity-checked XLSX, `Cache-Control: no-store`; permissions rechecked between stream chunks |
| `POST /api/v1/run-exports/{export_id}/recover` | Same scope + CSRF; reconcile stopped publication under source lease, never rerender or reconnect |
| `POST /api/v1/runs/cleanup/preview` | Admin + CSRF; body `{"run_ids":["REGISTERED_ID"]}`; 1–100 unique IDs |
| `POST /api/v1/runs/cleanup/{operation_id}/confirm` | Same admin + CSRF; body `{"confirmation_digest":"64_LOWERCASE_HEX"}` from preview |

Exports generate opaque UUID `.xlsx` files only under
`outputs/reports/retained_runs`; clients cannot supply paths. Configuration,
raw backup captures and raw databases are not generic report exports. The later
protected-report increment permits only named admin-only offline report renderers;
other protected evidence remains refused. Durable
`started` intent and dependency precede generation, `prepared` records digest/size
before publication, and audited `ready` enables download. Failed/aborted requests
may leave `started`/`prepared`; inspect paginated history and call recovery. It
verifies published bytes before accepting lost completion; otherwise marks the
stopped operation `failed` and releases its cleanup dependency. Private staged
files are preserved for operator investigation, never served as ready artifacts.
These exports preserve original failure records and legitimate duplicate MAC rows.
Downloads remain available after source cleanup, subject to current authorization.

Cleanup previews include per-run eligibility/reason/fingerprint, an operation ID,
confirmation digest and ten-minute expiry. Confirmation binds the exact selection
before filesystem mutation, then rechecks authorization, active jobs, projection,
protection, dependencies, trusted roots, symlinks, known file contents and source
fingerprint under the shared nonwaiting lease. Incomplete or busy evidence and
unknown contents are denied. Protected dependencies never authorize recursive
removal. Only recognized source/scratch files are removed; other run/output files
are untouched. Each result is `deleted` or `denied` with a fixed reason. Tombstones
and mandatory per-run audit preserve provenance. Confirming the same operation is
idempotent; partial deletion resumes only its own durable cleanup marker. If
filesystem removal finished before completion recording failed, retry reconciles
`absence_reconciled` without claiming this process removed the bytes. Preview
expiry applies before confirmation; confirmed recovery does not silently select
new runs. A mismatch/expiry is 409 `CLEANUP_CONFIRMATION_INVALID`; permission loss
is 403. Export conflicts are 409 `EXPORT_CONFLICT`; unavailable/integrity failures
return sanitized 503 `EXPORT_UNAVAILABLE`. No network/device operation occurs.

Backend HTTP administration remains outside the CLI console; existing console
collection/recovery entries automatically use shared registration and retention.
Remaining work includes historical/orphan adoption/reconciliation tooling,
protected configuration resource APIs, compliance/backup HTTP resources and jobs,
durable cancellation, full operational hardening and final owner/deployment gates.
This increment does not complete Issue #170.

Pre-0013 registered manifests also require catalog cleanup authority even without
new retention markers. Trusted Python callers using a custom application database
must use `orbitflow.run_catalog.catalog_scope(database)` around legacy cutoff/
removal helpers; the default CLI scope uses `data/application/orbitflow.db`.
HTTP cleanup uses its explicitly configured registry and selected-operation
capability. Unregistered historical sources keep their earlier local recovery and
cleanup behavior; neither path grants HTTP callers arbitrary filesystem access.

### Catalog queries, protected plans and cooperative cancellation (Issue #170 continuation)

`GET /api/v1/runs` now accepts exact `task`, owning Python `module`, `origin`
(`cli`/`backend`), lifecycle `state`, `projection_state`, `availability`
(`available`/`unavailable`/`deleted`), `protected` and `collection_complete` filters.
Unknown task/module/state values return 422 `INVALID_RUN_FILTER`. Current role/
owned-target scope and all filters apply before pagination and total counting.
Run metadata adds `module` and nullable `collection_complete`; unavailable/deleted
sources have unknown completeness. Source paths remain private.

`GET /api/v1/runs/summary` accepts the same filters and permissions. It returns
`total,available,unavailable,deleted,protected,collection_complete,
collection_incomplete,collection_unknown,known_size_bytes,unknown_size_count`.
Sizes include only recognized run/scratch files. Linked/unknown contents are
unavailable, never followed or included as authorized artifacts. Catalog rows are
processed in bounded cursor batches; results do not retain an entire catalog in
memory. Filesystem-derived fields are best effort within the current catalog
snapshot, not an atomic filesystem snapshot. These are source-artifact totals;
whole-volume free-space monitoring remains operational hardening work.

Migration `0014_configuration_plans` adds protected immutable plan metadata and
versioned decision intent. Admin + CSRF can `POST /api/v1/configuration/plans`
with `content` (the existing canonical v2 BulkPlan content, maximum 8 MiB UTF-8)
and optional registered `source_run_id`. The existing planner revalidates before
persistence; supplied observations remain planning input, not execution evidence.
Source references must identify retained configuration observation evidence and
create a cleanup-blocking dependency. They are provenance references, not proof
that client-supplied planning input matches the observation. Plans use private
UUID directories under `outputs/runs/configuration_api`, with protected files;
commands/evidence stay out of application SQLite. Only metadata and validated
review decisions are indexed. No arbitrary filesystem path input is accepted.

Admin-only `GET /api/v1/configuration/plans/{plan_id}` returns metadata;
`GET .../{plan_id}/content` additionally returns revalidated content with
`Cache-Control: no-store`. `POST .../{plan_id}/reviews` accepts
`expected_digest`, `expected_version` (starts at zero), and a row-ID decision map
of `Pending`/`Approve`/`Reject`. Existing decision evaluation is reused, prior
review intent is merged, and concurrent/stale versions return 409 `PLAN_CONFLICT`.
Each committed review increments the version and is audited. Metadata includes
`plan_id,actor_id,digest,source_run_id,version,created_at,review` and always
`execution_authorized:false`. Review digest binds the evaluated review content;
this does not replace signed authority or any existing execution gate. Invalid
plans/reviews return sanitized 422 `INVALID_PLAN`; unavailable plan artifacts
return 404 `PLAN_UNAVAILABLE`; storage failures return 503. Failed responses can
follow committed metadata, so reconcile using the plan ID/version before retry.
Import/review never opens a device session or issues configuration. Input/draft,
approval, preparation and actual protected execution HTTP adapters remain pending.

Migration `0015_job_cancellation` preserves job children/events while adding the
`cancelled` terminal state and durable cancellation receipts. Any current admin or
owning scoped operator may `POST /api/v1/jobs/{job_id}/cancel` with CSRF. Queued
jobs become cancelled immediately, without collection. Running jobs record a
`cancellation_requested` event, stop dispatching new targets, drain active workers
and retain completed outcomes; no fabricated device failures fill unstarted rows.
Responses include `cancellation_requested`; terminal error category is `cancelled`.
The generic cancellation response has the inventory job fields; kind-specific
job GETs retain capability details. Repeated accepted cancellation is idempotent;
requesting cancellation after an otherwise terminal job returns 409 `JOB_TERMINAL`.
A missing/unauthorized job returns 403 without disclosing ownership. Restart
reconciliation marks requested, abandoned work cancelled, never silently replays it.
SSE drains the durable cancelled terminal event before closing. Incomplete source
collection remains retained and cannot be replayed as complete evidence. If all
collection finished before cancellation won the final transaction, truthful
completed collection/projection facts remain available alongside cancellation.
The shared executor's opt-in cancellation scope never forcibly interrupts active
device work. Configuration write cancellation/Unknown handling requires separate
integration with existing safe execution boundaries; it is not enabled here.

These are backend administration APIs, not new interactive-console workflows.
Existing CLI/console behavior remains unchanged outside opt-in cancellation.

### Local application backup and offline restore

The OS-authorized backend administration CLI provides consistent SQLite snapshots;
there is no public raw-database download or live restore API. Run from the project
root with the installed environment (PowerShell: set `$env:PYTHONPATH='src'`):

```bash
PYTHONPATH=src python -m orbitflow.backend --database data/application/orbitflow.db backup --output-root outputs/backups/application
PYTHONPATH=src python -m orbitflow.backend --database data/application/restored.sqlite restore --snapshot outputs/backups/application/SNAPSHOT_ID
```

`backup` requires an existing database, commits mandatory audit intent, uses
SQLite's backup API (including committed WAL state), verifies integrity/references/
schema and writes private `application.sqlite` plus digest/size manifest under a
new UUID directory. Completion recording failure reports uncertainty and preserves
evidence; do not assume a failed command means no snapshot was published. Partial
files are never automatically restored. Snapshot files require OS protection:
they contain account/session hashes and all indexed application metadata.

`restore` is an **offline maintenance operation** into a new path. Stop HTTP,
workers and configuration activity before operator-managed cutover. It verifies
fixed artifact names, no symlink traversal, manifest digest/size, full integrity,
foreign keys and matching schema version. Existing destinations and `-wal`/`-shm`
sidecars are refused; there is no overwrite flag or automatic file deletion.
Restored sessions are revoked and queued/running jobs become interrupted (or
cancelled when already requested), so an old queue cannot repeat work. Reconcile
observations, incomplete runs and outstanding requests explicitly before starting
services. Keep the original installation intact for rollback. Failed staging is
private and retained for investigation, never served automatically.

An application snapshot is only **one part** of disaster recovery. Coordinate the
authoritative workbook, retained source/artifact directories, protected backup
captures, configuration approvals/confirmation stores and their separate keys,
local profiles and TLS/service configuration. A database snapshot does not capture
these files or authorize replay of uncertain configuration. Migration to another
schema release and whole-installation restoration remain operator-managed;
restore requires a matching release first. No first-install, live service,
Windows or owner disaster-recovery validation is inferred from synthetic tests.

### Password rotation and administration pagination

Authenticated users may `POST /api/v1/auth/password` with CSRF and closed fields
`current_password` and `new_password` (12–1024 characters, different from current).
Current-password verification is required; a successful transaction changes the
salted hash, audits the action and revokes **all** sessions, including the caller.
204 clears the cookie; sign in again with the new password. Wrong/currently changed
accounts return 403 `PASSWORD_VERIFICATION_FAILED`; invalid new input returns
422 `INVALID_PASSWORD`. Verification permits five attempts per actor per sixty
seconds; further attempts return the same 403 and an audited throttle event.
No password value enters audit/logs/responses. Mandatory audit failure rolls back
the hash/session update. Existing admin password resets retain their protections.

Admin `GET /api/v1/users` and `GET /api/v1/device-groups` accept `limit` (default
100, range 1–500) and `offset` (default 0, range 0–2147483647). Responses retain
`items` and add `total,limit,offset`, counted in the same authorized read snapshot.
Ordering is username/name then stable ID; invalid bounds return 422. Legacy
trusted Python `Administration.users()`/`groups()` list behavior is unchanged;
HTTP uses the bounded `page` service. No credential/hash fields are returned.

### Correlated worker diagnostics and local health

The exclusive managed worker records lifecycle, registered source ID, per-target
outcome, per-capability projection disposition and terminal/recovery events via
the shared rotating `jobs/YYYY-MM-DD/jobs.log`. Records correlate `job_id`, safe
source `run_id`, input position, stage/capability and fixed status/error category.
Arbitrary exception text, credentials and raw device output are excluded. The API
process does not write this worker-owned rotating file; it logs authorized job
submission/detail/cancellation correlation through `api/access.log` and mandatory
application audit/events. Worker file-log failure cannot rewrite committed job
outcomes; it attempts a fixed `job_diagnostics_unavailable` audit. Shared log
rotation remains 2 MiB/three backups; archive dated directories under OS admin
control, separately from protected run/evidence retention. Generic projection and
other remaining job-kind diagnostics still require completion in this Issue.

Admin-only `GET /api/v1/system/health` returns typed local database/schema status,
job counts by state, the managed Linux worker lock state and volume total/free
bytes, without filesystem paths or device calls. `worker` is `running`,
`not_running`, `unavailable` or `unsupported`; saved API health does not imply
network execution readiness. Missing storage metrics produce `degraded` status;
unavailable database diagnostics return sanitized 503 `SYSTEM_UNAVAILABLE`.

Admin + CSRF `POST /api/v1/system/teleport/readiness` records mandatory audit and
calls only the server-configured readiness callback. Default HTTP configuration
has no callback and returns `configured:false,ready:false`. A managed ASGI factory
may pass `teleport_readiness=lambda: teleport_ready(transport_config)` using the
existing worker prerequisite function; clients cannot submit a shell command,
credential path or transport configuration. Responses always declare
`reachability_tested:false`. Session status is not target reachability or verified
authorization, and no login/OTP automation is provided. Callback errors return
`ready:false` with fixed sanitized diagnostic category. No device SSH is attempted.

### Explicit frontend CORS origins

`create_app(..., allowed_origins=(), teleport_readiness=None)` defaults closed.
`serve --cors-origin https://ui.example.net` enables one exact HTTPS frontend
origin; repeat at most sixteen times. Wildcards, embedded credentials, whitespace,
invalid ports and origin paths/query/fragments are rejected at startup. Only
GET/POST/PUT/DELETE/OPTIONS and Content-Type/X-CSRF-Token/Idempotency-Key/
Last-Event-ID request headers are allowed. Credentials remain enabled only for
matched origins; X-Request-ID/X-Logging-Status are exposed. Preflight denials use
400 `CORS_NOT_ALLOWED` and have the same sanitized access completion log as other
calls. Allowed origins can read sanitized errors, including responses produced
by outer access/error handling; unknown origins receive no access grant.

CORS does not grant a role, device scope or CSRF exemption. Secure, HttpOnly,
SameSite=Strict session cookies remain unchanged; use a same-origin reverse proxy
or same-site HTTPS frontend deployment. This is backend configuration, not a GUI.
Linux TLS/proxy/service installation and owner validation remain pending; the CLI
continues binding to loopback by default and refuses forwarded-header attribution.

PowerShell local-maintenance examples (activated installed environment):

```powershell
$env:PYTHONPATH = 'src'
python -m orbitflow.backend --database data/application/orbitflow.db backup --output-root outputs/backups/application
python -m orbitflow.backend --database data/application/restored.sqlite restore --snapshot outputs/backups/application/SNAPSHOT_ID
```

`SNAPSHOT_ID` is the UUID printed by a successful backup, not arbitrary manifest
content. Stop services and coordinate protected artifacts/authority before cutover;
these examples do not constitute live recovery validation.

### Protected predefined preparation and durable execution operations

Admin + CSRF may `POST /api/v1/configuration/plans/{plan_id}/preparations` with
`expected_digest`, exact `expected_version` (at least 1) and optional `settings`.
Defaults reuse `ApplySettings`: one device, command timeout 30s, save timeout 300s,
connection-start interval 1s, retry delay 5s. HTTP bounds are 1–10 devices,
positive timeouts up to 3600s, intervals/delays 0–60s; unknown fields are rejected.
Preparation loads/revalidates the immutable registered plan and exact review,
invokes the existing `ExecutionService.prepare`, and creates no device session.
Review intent alone remains non-executable. The response binds an opaque
`operation_id` and `summary_digest` to the existing exact selected/skipped summary.
Authority references/filesystem paths and credentials are never public.

Preparation intent/audit commits before authority creation. Repeated identical
actor/plan/review/settings requests recover the same operation; lost completion
remains `preparing`, discoverable via paginated
`GET /api/v1/configuration/plans/{plan_id}/operations?limit=100&offset=0` (1–500).
Admin `GET /api/v1/configuration/operations/{operation_id}` returns state/summary,
review/source digest, cancellation flag, timestamps and `requires_review`.
`POST .../{operation_id}/recover` can explicitly finish idempotent offline
preparation. It never repeats uncertain device execution; an abandoned running
operation becomes `unknown` under its released OS lease. Active operations return
409 `EXECUTION_BUSY`. Failed audit prevents new authority/queue changes. Source
run dependencies protect retained planning/execution evidence from generic cleanup.

`POST /api/v1/configuration/operations/{operation_id}/confirm` requires CSRF,
matching `summary_digest` and explicit strict `apply:true`. It rechecks current
administrator permission and unchanged review/digest, commits mandatory audit,
and returns **202 queued**, not success of any device operation. Retrying a queued
confirmation is idempotent. Other consumed/terminal states are 409
`EXECUTION_CONFLICT`; no reset/replay endpoint exists. The queue is bounded to 100
pending/running predefined operations. Credentials are loaded from the authoritative
workbook only at execution, never accepted or persisted in this HTTP request.

The existing exclusive managed worker now alternates ready predefined and read-
only jobs, under its existing manual Teleport prerequisite. A default server with
no worker only queues work. The predefined path invokes the existing one-shot
`ExecutionService.confirm`: digest/source checks, fresh identity/privilege/target/
prerequisite and protected backup, approved CLI, verification, original EXEC/save
and Unknown behavior remain authoritative. Current admin status, workbook target
membership and cancellation are checked before connection and new approved
commands. Revocation/cancellation never forcibly interrupts an in-flight command,
changes approved CLI or retries uncertain writes. Original partial-save/cleanup
policy remains; an unusable session remains Unknown rather than blindly saving.
The standalone executor's optional `authorize_target(address)` callback defaults
to None, preserving existing CLI behavior.

`POST .../{operation_id}/cancel` is audited. Before claim it prevents execution;
during execution it stops later commands/dispatch at safe boundaries, drains active
workers and retains completed evidence. `cancelled` or `unknown` after claim sets
`requires_review:true`; cancellation is not rollback and may follow real writes.
Readiness/restart recovery never automatically requeues configuration work.
Application database restore marks all nonterminal configuration intents unknown
and revokes sessions, including formerly awaiting/queued intents, because restored
state cannot prove whether later device writes occurred.

Admin `GET .../{operation_id}/outcomes?limit=100&offset=0` (limit 1–100) returns
independent per-device/row status, verification status and save status from retained
normalized evidence, without raw captures/command responses. `completed` means the
execution workflow finished, not every row verified/saved. Paginated state-event
replay is `GET .../{operation_id}/events?after=0` (up to 1000 records; after must
be zero or this operation's known event ID). Invalid foreign cursors are 409.
Missing/protected artifacts are 404 `EXECUTION_UNAVAILABLE`, invalid requests are
422 `INVALID_EXECUTION`, storage failures are sanitized 503. Inspect the known
operation after uncertain responses; never infer no write occurred from failure.

These routes cover the existing **predefined** executor, not literal Manual
Configuration or a new vendor engine. Manual-password APIs, complete draft/input/
observation adapters, remaining resource coverage and final owner/deployment gates
remain outstanding. Synthetic tests do not authorize or establish live support.

#### Operation identity, source audit and live events

Operation metadata also exposes the preparing `actor_id` and nullable opaque
`run_id`. Only the preparing actor can confirm that operation; other current
admins may inspect/cancel/recover it, with their actual identity recorded in audit.
Worker start/finish/recovery is attributed to the worker. The run pointer,
backend origin, protected dependency and mandatory source audit commit before
any device connection. Lost recording cannot authorize networking. Reading an
operation never creates a missing confirmation authority; unavailable authority
requires operator recovery. Zero selected rows finish without loading unrelated
target credentials or connecting to a device.

`GET /api/v1/configuration/operations/{operation_id}/stream` streams the durable
state journal as SSE (`event: state`, numeric `id`, JSON state/time), supporting
`Last-Event-ID`. Zero starts replay; other cursors must belong to this operation.
Admission shares existing global/per-actor limits with collection streams; expired
permission closes with `authorization_expired`. Stream faults are sanitized and
reconnectable. After terminal drain it closes; open after queued confirmation to
tail execution. This is state lifecycle streaming, not fabricated per-command
progress. Use protected outcomes for actual row/save status; partial/unknown run
evidence remains retained for authorized operator inspection.

### Structured drafts and bound observation jobs

Admin `GET /api/v1/configuration/templates` returns the existing catalogue version,
IDs, family/function, required/optional input names, worksheet labels and whether
the family has predefined execution support. Rendering/validation stays in the
existing catalogue/planner. Unsupported/provisional planning families do not gain
execution support through this metadata.

Admin + CSRF `POST /api/v1/configuration/drafts` accepts closed `requests` (1–5000)
and optional full `layout`. Each request has `template_id`, `inputs`, optional
`sheet_order` (0–22, default 0), `row` (3–5002, default input index + 3), `row_id`
and `source_inputs`. Existing template types/ranges/secret/identity checks apply;
unknown fields are rejected before persistence. Normalized input files are private,
immutable and at most 8 MiB; SQLite keeps only digest/path/version metadata.
`GET .../drafts/{draft_id}?version=1` reads exact historical input; absent version
selects latest. `POST .../{draft_id}/versions` accepts `expected_version` plus new
requests/layout, atomically rejects stale versions with 409 `DRAFT_CONFLICT`, and
preserves prior versions. Creation/update times refer to the draft container.

`POST /api/v1/configuration/drafts/{draft_id}/plans` accepts `expected_version`,
optional `source_run_id` and `max_evidence_age` (1–86400s, default 3600). Without
source it creates an offline plan; missing-evidence blockers remain and no live
validation is claimed. With a registered configuration observation source, it
requires complete collection, exact request/layout/error binding, target order,
truthful success/failure envelopes, matching identity and fresh evidence. The
same validator is shared with existing CLI recovery. Unbound historical evidence
is not automatically imported or authorized. Failed observations remain unable
to assess, never invented success. Planning never reconnects. The result is the
existing protected plan resource, still `execution_authorized:false`.

For live read-only evidence, admin + CSRF
`POST /api/v1/configuration/drafts/{draft_id}/observation-jobs` accepts strict
`expected_version` and optional `Idempotency-Key` (same 1–128-character rules as
other collections). Returns **202 queued**, credentials never accepted/stored.
The receipt is actor/key bound to exact draft/version; retries preserve job ID
and reject changed requests with 409 `OBSERVATION_CONFLICT`. Select 1–1500 unique
predefined targets with unambiguous authoritative workbook membership; legacy
manual-only drafts do not create observation jobs. The managed worker invokes the
existing `configuration.v2.observation.collect`, using shared bounded execution,
current authorization before each connection, fresh identity/capabilities and
protected normalized snapshots. It never auto-exports Excel or writes device
configuration. Run registration/audit precedes networking; outcome association
checks run after durable source append. Completion requires all expected durable
outcomes and a complete source, not merely a returned collector call.

`GET /api/v1/configuration/observation-jobs/{job_id}` returns job/draft/version/
actor/state, opaque `run_id`, independent outcomes/counts and nullable source
completeness. `POST .../{job_id}/cancel` records durable cancellation and safely
drains active reads. Restart leaves abandoned work interrupted/cancelled rather
than replaying it. `GET .../{job_id}/events` provides bounded reconnectable SSE
with existing global admission, cursor, authorization and terminal-drain behavior.
Use the completed job's `run_id` with the draft plan-build endpoint, then review,
prepare and separately confirm. Saved GET/build paths do not connect to devices.

The scheduler fairly rotates confirmed predefined execution, configuration
observation and inventory/core/MAC queues through **one managed worker**. One
application-wide budget caps queued/running work across these classes at 100;
config writes retain their separate summary-bound concurrency setting (default 1).
Local health exposes separate configuration-operation and observation-job counts.
Restoration interrupts pending observation jobs and marks all nonterminal write
intents unknown; no old configuration queue is silently replayed.

Migrations 0016–0018 add these metadata/journals and efficient queue/event indexes.
0019 normalizes early in-development observation schemas without deleting draft,
receipt, outcome or event history. An early partial schema containing jobs but no
provable target counts fails closed for explicit reconciliation; no target counts
or device facts are invented. Standard complete schemas preserve all rows and
foreign keys. Back up/stop services using the matching release before upgrades.
The subsequent increment below implements literal manual-password APIs and extended
compliance/backup resources. Signed legacy approval adapters, full reconciliation/
deployment and final acceptance remain mandatory in this same Issue.

Example structured input (use an existing authenticated admin cookie/CSRF token
and an authorized workbook target; no credentials in this body):

```bash
curl -b cookies.txt -H "X-CSRF-Token: $CSRF" -H 'Content-Type: application/json' \
  -d '{"requests":[{"template_id":"c3750x.vlan_database.v2","inputs":{"management_ip":"192.0.2.117","vlan_id":445,"name":"Customer"}}]}' \
  https://backend.example.net/api/v1/configuration/drafts
```

```powershell
$body = @{ requests = @(@{ template_id = 'c3750x.vlan_database.v2'; inputs = @{ management_ip = '192.0.2.117'; vlan_id = 445; name = 'Customer' } }) } | ConvertTo-Json -Depth 6
$draft = Invoke-RestMethod -Method Post -WebSession $session -Headers @{ 'X-CSRF-Token' = $csrf } -ContentType 'application/json' -Body $body -Uri 'https://backend.example.net/api/v1/configuration/drafts'
```

Expected result is a protected draft at version 1 with normalized requests and
request digest. POST its observation-jobs action with `{"expected_version":1}`,
poll/SSE the accepted job until terminal, then build using its `run_id`. Do not
build from an interrupted/incomplete source. Review uses the returned plan ID and
exact digest/version. Preparation returns the exact summary digest; only a later
explicit `{"summary_digest":"DIGEST_FROM_PREPARATION","apply":true}` confirmation
queues writes. Missing authorization/CSRF is 401/403; stale input/receipt/authority
is 409; invalid template/secret-bearing input is fixed 422 without echoed input.
A failed/unknown/cancelled operation requires inspection, never blind replay.

## Protected manual HTTP lifecycle (Issue #170 increment)

The separate manual sender is now exposed without placing a password or authored
CLI in a durable job. Enable it explicitly with
`python -m orbitflow.backend serve --manual-profile data/sys_config/configuration-profile.toml`.
The existing validated console profile supplies routing and the real salted manual
password hash. This route requires Linux. Stop the managed collection worker
before manual confirmation: the confirmed request owns the same exclusive worker
lock, reuses shared bounded execution and drains before releasing ownership.
A busy worker returns 409 without consuming the intent. This intentionally long
HTTP operation requires a suitable proxy timeout; a dropped response never grants
permission to retry writes. Keep the operation ID and inspect it on reconnect.
No CLI/console menu changes are needed: their existing manual workflow remains.

All routes require a current administrator; all POSTs require the session CSRF
header. `POST /api/v1/configuration/manual/preparations` accepts `rows` (1–1500),
`password`, `concurrency` (1–5, default 1), and optional `settings`. Each row contains
unique `source_row` >=2, canonical `management_ip`, and literal multiline `commands`
(maximum 32767 characters). Total authored command bytes are limited to 8 MiB.
No semantic command allowlist is imposed. Structural validation and authoritative
workbook membership apply. The actual manual password is checked before returning
summary metadata. Five failed verifications per actor/minute throttle subsequent
checks; failures/throttles are audited without passwords.

Capture settings in seconds: `first_response=10`, `inactivity=1`, `maximum=30`,
`setup_timeout=30`, `save_timeout=60`; finite values in (0,300], with maximum
strictly greater than first_response and inactivity. Settings and sorted original
row identities bind the returned `summary_digest`. The response includes counts,
opaque `operation_id`, state, preparing actor, 15-minute expiry and nullable run ID;
it excludes authored CLI, passwords, paths and configuration output.

`POST /api/v1/configuration/manual/operations/{operation_id}/confirm` resubmits the
same rows/password/concurrency/settings plus `summary_digest` and strict Boolean
`apply:true`. Only the preparing actor can confirm. This returns 200 with the
actual durable lifecycle after the existing sender returns, rather than 202 queue
acceptance. The existing executor independently checks the real local password
again, takes its protected backup, uses one shell per grouped IP and preserves
its original block/finalization/save rules. HTTP suppresses automatic Excel
creation; sanitized journals, outcomes and receive captures remain retained.

`GET /api/v1/configuration/manual/operations/{operation_id}` reads status.
`GET .../outcomes?limit=100&offset=0` pages independent per-row command/save and
unsafe-cleanup outcomes without raw CLI or transcripts. `GET .../events?after=0`
reads up to 1000 durable state events; `GET .../stream` provides shared bounded SSE
with `Last-Event-ID`, actor revalidation and global/per-actor admission limits.
These are lifecycle events, not per-command progress messages.
`POST .../cancel` durably requests cancellation, checked before connection/new
commands/save and during bounded receive; active device cleanup drains normally.
Any failed/interrupted block suppresses a new automatic save on that device.
Explicit engineer save/commit may already have persisted changes; cancellation
never implies rollback. `POST .../recover` marks an abandoned running operation
Unknown only when its OS lease is free. Managed HTTP startup does the same.
Never replay consumed, expired, cancelled or Unknown intents. Restoring application
SQLite marks outstanding manual intents Unknown. Inspect retained evidence before
preparing any new change. `partial` and `unknown` require engineer review; even
Completed/Saved does not establish independent configuration verification.

Example preparation shape (use an in-memory secret supplied by the operator;
never save real passwords or credential-bearing CLI in example/request files):

```json
{
  "rows": [{"source_row": 2, "management_ip": "192.0.2.1",
            "commands": "interface Gi0/1\n description Customer\n exit"}],
  "password": "<operator supplies in memory>", "concurrency": 1
}
```

401 means sign in; 403 `MANUAL_DENIED` requires current admin/password/target
permission; 409 `MANUAL_CONFLICT` requires inspection of digest/expiry/state or
pausing the worker; 422 rejects input; 503 requires local profile/storage review.
An exception after confirmation leaves Unknown rather than reporting success.
The manual API remains opt-in; default installations return 503 for these routes.
Synthetic tests do not establish new vendor or live-device support.

## Compliance and configuration-backup resources

`POST /api/v1/compliance-collection-jobs` accepts ordered unique `management_ips`
(1–1500) and the existing closed schema-version-2 compliance `policy` object.
`POST /api/v1/backup-collection-jobs` accepts only `management_ips`.
Both require refresh permission for every target, CSRF, workbook authority and
manual server Teleport readiness in the existing managed worker. Optional
`Idempotency-Key` uses the same actor-bound receipt/conflict semantics as core jobs.
202 is acceptance only; neither API path automatically exports Excel.

`GET /api/v1/compliance-collection-jobs/{job_id}` and
`GET /api/v1/backup-collection-jobs/{job_id}` return typed independent device,
capability, collection and projection states. Their `/events` suffix provides
existing reconnectable SSE. `POST /api/v1/jobs/{job_id}/cancel` uses the same durable
safe read-only cancellation/recovery as inventory/core/MAC jobs. Other collection
route types cannot retrieve these IDs. Queue budget and scheduler are shared.

Compliance reuses the existing policy provider, collectors and family audit
resolvers. A policy content digest identifies its exact normalized version;
separate versions never overlay one another. Each assessment has a deterministic
replay identity, capture time, source run/position and evidence digest. Sanitized
full findings/evidence stay in retained r.db; application SQLite contains normalized
rule/interface/status/health/missing/reason fields and the evidence hash, without
raw configuration excerpts. `unable_to_assess` remains distinct from compliant,
non_compliant and not_applicable. Failed/incomplete/older publication cannot replace
newer valid facts; a successful authoritative empty result clears that exact policy
version only. Offline audited run replay uses the retained envelope and never
reconnects. Legacy results without explicit envelopes are not inferred/backfilled.

`GET /api/v1/devices/{device_id}/compliance?policy_id=...&policy_digest=...` requires
current device-read permission. Both selectors are required; digest is 64 lowercase
hexadecimal characters. Response has `data_available`, nullable `assessment` and
nullable `latest_attempt`. Empty/unobserved is not Pass. Assessment preserves
source run, observed_at, evidence identity and normalized findings.
`GET /api/v1/devices/{device_id}/compliance/history?limit=100&offset=0` pages all
retained assessment dispositions; limit 1–100, default100. Saved reads never collect.

`GET /api/v1/devices/{device_id}/backups?limit=100&offset=0` uses the same device-read
scope and returns `backup_id`, source run/position, device, capture time, size and
SHA-256. No contents or filesystem paths are returned. Successful capture metadata
publishes only for a verified physical identity, after durable collection; the
source is protected against generic run cleanup. Captures are fsynced private files.
`GET /api/v1/configuration-backups/{backup_id}/artifact` is a separate admin-only,
mandatorily audited download: binary attachment with no-store/nosniff headers.
The server opens and hashes a descriptor, rejecting altered, missing, linked,
hardlinked or outside-root references. Missing/changed artifacts return 404 without
rewriting historical metadata. Authorization/audit denial never opens a response
stream. Do not display or log its raw body as ordinary API JSON.

Standard authentication/scope/CSRF and idempotency errors apply; invalid policies
return 422 without echoing input. Partial device failure retains valid independent
results. Restart interrupts these read-only jobs without silently repeating them.
Existing standalone CLI compliance/backup report output remains enabled.

## Bounded HTTP request bodies

All HTTP bodies, including requests without a trustworthy Content-Length, are
bounded to 16 MiB before JSON parsing. Oversized input returns 413
`REQUEST_TOO_LARGE`; duplicate/invalid/mismatched length or ambiguous framing
returns 400 `INVALID_REQUEST_FRAMING`. Access outcomes and correlation headers are
preserved without logging the body. The Python app factory can explicitly lower
`max_request_bytes` (1–64 MiB). This does not replace the target/row/queue/SSE limits.
Migrations 0020–0022 add secret-free manual intents/events, compliance history and
protected backup references. Application-only snapshot/restore still requires
coordinated protection of workbook, retained evidence, captures and authority files.

## Linux service and TLS proxy package

Reviewable deployment configuration is provided in
[API service](../../../deployment/systemd/orbitflow-api.service),
[exclusive worker service](../../../deployment/systemd/orbitflow-worker.service),
[routing environment example](../../../deployment/systemd/backend.env.example)
and [nginx TLS example](../../../deployment/nginx/orbitflow.conf.example).
These files were not installed, activated or tested against production services.
The examples assume an owner-provisioned `/opt/orbitflow` release and existing
compatible `/opt/orbitflow/.venv`; the service account `orbitflow` has its real
passwd home at `/var/lib/orbitflow`. Adapt paths/identities before installation.

Both units use a non-root account, private umask, strict read-only system view,
explicit writable application/output/Teleport directories, no privilege escalation,
private tmp and bounded task count. Source and venv remain read-only to the daemon.
Pre-create `data/`, `outputs/` and `/var/lib/orbitflow/.tsh` with service ownership
and private permissions; keep the authorized workbook and protected profile private.
The service account must have its Teleport certificate provisioned by a human
operator; the daemon never performs login/OTP. Its actual `tsh` path in the worker
unit must match the provisioned host. The routing environment contains references,
not passwords or private key contents. Protect it with root/service-group ownership.

The API binds loopback only, preserves secure cookies, disables trust of arbitrary
forwarded headers and does not opt into manual execution by default. To enable
manual HTTP, add `--manual-profile` through an operator-reviewed systemd override;
pause the worker during manual confirmation and restart it afterwards. The worker
owns the existing durable queues and single OS lock. Services use the same working
directory/database/output roots. Stop signals drain active work; a forced timeout
or process kill leaves read-only work interrupted and uncertain writes Unknown.
Do not treat a service restart as permission to replay configuration.

The nginx file belongs in its `http` include context: it defines the safe method
map/access format and TLS server. Set the actual server name/certificate paths and
TLS certificate renewal process before enabling it. Only TLS1.2/1.3 are enabled.
It forwards `/api/v1/` to loopback, disables buffering/cache for SSE, clears
forwarded attribution, caps bodies at16MiB and allows long manual responses.
Its access log records generated proxy/backend request IDs, normalized method,
status and duration, including failures rejected before the app. It excludes raw
URLs/query strings, headers and bodies. The separate nginx error sink is suppressed
because nginx messages may include request URLs; correlate safe access status with
application diagnostics instead. Provision private log permissions/rotation and
monitor both sinks/disk. No unaudited proxy authentication replaces app RBAC/CSRF.

After owner provisioning/installing adapted unit files, run these host checks
manually (not executed by Codex):

```bash
sudo systemd-analyze verify /etc/systemd/system/orbitflow-api.service /etc/systemd/system/orbitflow-worker.service
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl start orbitflow-api.service
curl --silent --show-error --output /dev/null --write-out '%{http_code}\n' https://orbitflow.example.net/api/v1/identity
```

Expected unauthenticated app status is401. Then use documented login/CSRF saved
reads and admin local health; do not start device jobs to smoke-test deployment.
Start the worker only after manual server Teleport readiness and approved target
access. Test SSE buffering, certificate renewal, forced restart/no-write-replay,
permission/disk failures and coordinated restore on owner-controlled infrastructure.
These remain pending; static CLI/security configuration tests do not establish
systemd/nginx syntax on the target distribution, TLS trust, reachability or live
vendor compatibility. Native Windows supports documented CLI/API clients, not these
Linux daemon units.

## Signed legacy v1 planning and approval

The v1 contract remains offline, fixed dry-run and non-executable. It is distinct
from v2 editable review and the separately confirmed predefined/manual executors.
All following routes require a current administrator; POST requires session CSRF.
`POST /api/v1/configuration/legacy/plans` accepts `{ "request": ... }`, where request
is the existing closed v1 normalized request documented in
[offline Change Plans](../../architecture/configuration/offline-plans.md#supported-operations-and-sources).
Use actual canonical saved inventory IDs/identity; there is no refresh/network call.
The service invokes the existing planner, rejects secrets/unknown fields/unsupported
operations, persists a private immutable plan and returns plan_id/digest/plan/actor/
created_at with `execution_authorized:false`. `GET .../{plan_id}` revalidates its
immutable digest before returning it. No caller-supplied paths or actor labels exist.

`POST /api/v1/configuration/legacy/plans/{plan_id}/decisions` accepts only:

```json
{
  "operation_id": "26fac403-7288-474d-8582-a327a2bfc46b",
  "expected_digest": "<64 lowercase hex characters from the reviewed plan>",
  "decision": "approved",
  "expires_at": "<future timezone-aware ISO-8601 timestamp>"
}
```

Generate a fresh UUID for a new decision and retain it for exact retries. Approved
requires future aware expiry; rejected/expired require absent/null expiry. The
existing ApprovalStore signs the actual authenticated actor and optional operation
identity into its original history chain under `data/configuration/approval.key`.
Existing signed records and standalone calls remain compatible. The app commits
mandatory pending intent first; authority mutation and completion audit are
serialized against account changes. The same ID binds actor/plan/digest/decision/
expiry and cannot be repurposed. A lost completion response is reconciled by retrying
that exact body: the signed record is authenticated and reused, not duplicated.
If authority/key/history disappeared, do not recreate it or blindly issue another
approval. Request operator reconciliation. Matching a historical expired signed
operation can reconcile its audit; verification still rejects expired authority.

`GET .../{plan_id}/decisions?limit=100&offset=0` returns authenticated signed history
metadata with total/limit/offset; limit1–100. `GET .../{plan_id}/approval` verifies
current original expiry/rejection/history and returns approved actor/expiry only
when valid, still `execution_authorized:false`. Reads use read-only SQLite and
never initialize a missing authority. Missing plan/authority404, auth/scope403,
operation/digest conflict409, invalid/rejected/expired/tampered authority409,
input422, storage/audit completion uncertainty503; error bodies omit raw content.
An administrator controlling both key and DB can replace/roll back authority,
as in the existing local v1 contract; this is not an external timestamp/notary.

With the authenticated cookie jar/CSRF setup above, a Linux client submits a safe
normalized request file (no credentials; IDs must match saved inventory):

```bash
curl --fail-with-body -b "$COOKIE_JAR" -H "X-CSRF-Token: $CSRF" -H 'Content-Type: application/json' --data-binary @legacy-request.json "$BASE/api/v1/configuration/legacy/plans"
```

The file wraps the documented full v1 request in `request`. A PowerShell client
uses its existing WebRequestSession and `Invoke-RestMethod -Method Post -WebSession
$Session -Headers @{ 'X-CSRF-Token'=$Csrf } -ContentType 'application/json' -Body
$Body -Uri "$Base/api/v1/configuration/legacy/plans"`; `$Body` is that JSON string.
Use `[guid]::NewGuid().ToString()` for operation IDs and an aware future timestamp.
No API decision grants permission to execute a v1 dry-run plan.

## Explicit retained-history discovery and adoption

`POST /api/v1/runs/discovery` is an admin/CSRF-only bounded inspection of configured
trusted roots (default outputs/runs, outputs/reports, outputs/backups). It returns
up to500 candidates after visiting at most10000 directory entries, with `truncated`
when bounded. Symlink roots are refused, linked children are not followed, oversized
manifests (>64KiB), unsupported/unavailable/busy sources are skipped. Each candidate
has an opaque candidate_id, preserved physical source_run_id, task, completeness,
manifest fingerprint and nullable registered_run_id; no server path is exposed.
A truncated search is not proof no further evidence exists. Operators may narrow
server-owned roots for a separate bounded inspection; no client-supplied path exists.

`POST /api/v1/runs/adoptions` accepts `candidate_id` and `fingerprint` from that
inspection. It rescans/revalidates, leases the source and commits the actual admin
adoption audit with the catalog entry. Exact retries reuse the same catalog identity;
changed fingerprints/source identities/deleted-source bindings fail409, absent
candidates404. No file is moved, no physical ID rewritten, no observation imported,
no device work/replay/export/cleanup launched. Historical evidence is merely made
visible in history. Protected tasks remain protected. All actions are audited.

Protected run size inspection now counts bounded regular files in the owned run
directory, including legitimate summaries/journals/captures, without granting
cleanup eligibility. Separate artifacts outside that directory require their own
owner metadata; this is not an installation-wide disk usage claim.

Explicit retained report exports also support admin-only configuration execution,
manual execution and backup failure reports using existing offline renderers.
The existing `/runs/{run_id}/exports` lifecycle, completion checks, durable intent,
publication/digest/recovery and audited download apply. Ordinary protected core
runs remain blocked; operators/viewers cannot export protected configuration.
Protection is retained, Unknown is never reclassified and no collection runs.
Existing report capture links retain their original relative filesystem semantics;
this export is not permission to download arbitrary linked server files.

## Coordinated offline installation bundles

Two local OS-authorized Linux commands complement application-only snapshots:

```bash
python -m orbitflow.backend --database /opt/orbitflow/data/application/orbitflow.db backup-installation --installation-root /opt/orbitflow --destination /mnt/private/orbitflow-bundle-unique
python -m orbitflow.backend restore-installation --bundle /mnt/private/orbitflow-bundle-unique --destination /opt/orbitflow-restored-unique
```

Stop API, worker and standalone CLI writers first. Managed API startup holds a
new API OS lock; maintenance takes both API/worker locks, the workbook lock, run
leases and an application writer reservation. It refuses active managed services,
linked/hardlinked/special files and recursive destination placement. Source roots
are fixed installation `data/` and `outputs/`; the application DB must belong to
data. Bounds:100000 files,32MiB manifest. The bundle uses consistent SQLite backups
for SQLite components, private fsynced files, source-change checks and SHA-256/size
manifest entries. It includes authorized workbook, local profiles/authority keys,
application state, retained source/capture/report/log files under those roots.
The destination is exclusive and must be outside the source installation.
Backup commands require the matching initialized schema; they no longer silently
migrate a database before taking a backup. Initialize/migrate separately with all
services stopped, after preserving a known matching-release backup.

Bundles contain credentials and signing keys. Treat the entire bundle as private
operator-controlled backup storage, never a run export or downloadable API result.
Digest checks detect corruption, not replacement of the whole bundle by its owner.
No source code/venv, systemd/nginx/TLS files or external Teleport credentials are
implicitly copied: provision the matching software/host configuration and perform
manual Teleport login separately. Custom evidence outside installation data/outputs
requires explicit owner-managed coordination; restore refuses external recorded
artifact references instead of silently losing them.

Restore verifies bounded relative paths, duplicates, file hashes/sizes, SQLite
integrity/FKs/schema and signed approval key/history pairs before cutover. It writes
only into an absent new root, revokes sessions, interrupts pending reads, preserves
cancellation, marks outstanding manual/predefined writes Unknown and relocates
registered internal artifact references. Original physical/digest/history identities
and signed keys survive. A successful restore writes/fsyncs `RESTORE_COMPLETE.json`.
Failure preserves partial evidence with no automatic cutover/overwrite/cleanup;
absence of the completion marker forbids treating it as a completed restore.
Review unknown intents and protected evidence before any fresh execution.

Provision the matching release around the restored data/outputs, configure its new
root paths, validate private permissions, signed authority and saved API reads, and
only then perform an owner-selected service cutover. Do not copy a restored old
queue into a running installation or infer live validation from synthetic tests.
Real installation/drill, Windows ACL, TLS/proxy, Teleport and lab checks remain
owner-dependent and pending. Existing Windows network CLI workflows are unchanged;
managed API ownership and these maintenance commands are Linux service operations.


## Final API v1 closure increments

Use the [current independent client guide](backend-v1.md) as the concise v1 entry
point; the detailed preceding contracts remain available at their stable paths.
OpenAPI now explicitly declares SessionCookie/CSRFToken security, public login and
combined cookie+CSRF requirements for protected mutations. Runtime info version1.0.0
identifies this completed API contract candidate, not owner production qualification.

Migration0024 adds verified backup attempt history/atomic replay receipts and audit.
Failed capture/write/authorization attempts preserve previous successful file
metadata; newest attempt is chosen by aware capture generation/run identity.
`GET /devices/{device_id}/backups` additionally returns nullable latest_attempt;
`GET /devices/{device_id}/backups/attempts?limit=100&offset=0` pages attempts with
source_run_id/position/device_id/observed_at/status/stage. Device-read scope is required.
Unverified/serial-less targets never acquire fabricated canonical identity; their
existing standalone capture/report behavior remains usable. Backup/compliance/core/
MAC collection rechecks authorization after resolved identity, before capability
commands, so replacement IP ownership never inherits old-device collection grants.

Migration0025 records producer-owned protected artifact roots and immutable file
snapshots. Admin POST `/runs/{run_id}/artifacts/reconcile`, GET
`/runs/{run_id}/artifacts`, GET `/protected-artifacts/{artifact_id}/download` expose
only opaque IDs/metadata and separately audited binary contents. POST requires CSRF.
No HTTP caller supplies a path or transfers another owner's root. Active source or
bound violation409; missing/changed/link/hardlink artifact404; non-admin403. Snapshot
limits10000 entries/128MiB per file/256MiB total. Integrity and audit commit precede
streaming; descriptor closure covers early send failure and disconnect. Protected
roots stay ineligible for generic cleanup. Catalog artifact_count and
artifact_size_bytes reflect indexed associated files; bytes already inside source
run size are excluded from the additional total. Private coordinated restore
relocates these ownership roots with their owning retained source, never outside
installation data/outputs.

The global HTTP admission default64 is configurable with --max-active-requests
(1–1024). A30-second absolute body-read deadline is configurable via
--body-read-timeout ((0,300] finite seconds), independent of the existing16MiB
--max-request-bytes (1–64MiB). Exhausted admission503 REQUEST_LIMIT occurs before
body consumption; slow/incomplete body408 REQUEST_TIMEOUT; both preserve sanitized
access/correlation. Active requests/streams retain a slot until cleanup, including
cancellation. Expensive login verification uses existing threadpool execution.
Limits validate at app creation. Managed API/worker startup requires a matching
explicitly initialized schema; no live schema migration is performed by startup.

`serve --transport-profile data/sys_config/configuration-profile.toml` configures
the existing explicit readiness probe without enabling manual execution. It is
mutually exclusive with --manual-profile, which also configures routing. The
probe remains local tsh status with manual login/OTP and no reachability claim.
Known handled failures now have safe exception IDs/causal frames correlated with
request ID, error code, route template and workflow; arbitrary messages/bodies/
queries/credentials remain excluded by the shared formatter.


## Atlas final revision — protected delivery contract

Protected backup/artifact delivery revalidates the current session, same account
and current administrator role before every chunk, including before the first
chunk. Logout, expiry, password/session revocation, demotion or disablement aborts
the stream without another protected chunk. Checks also guard the final ASGI send
outside middleware buffering. Report exports share the final-send guard and retain
current session/operator/device-scope checks. An already started response closes on failure; clients
must not treat a partial body as a valid download. No-store, sanitized diagnostics,
mandatory audited access and descriptor cleanup remain enforced.

Backup/artifact delivery is limited to128MiB per file; report exports to256MiB.
Only owned regular single-link files from the registered root/path are accepted.
Source reads are bounded by the initial permitted byte count plus one growth
probe; inode/device/type/link/owner/size/mtime/ctime and path identity are checked
before and after validation. Growth, replacement, content changes, links or special
files fail closed. Streaming reads a private validated snapshot, so later source
modifications cannot alter delivered bytes. Temporary copies are private, bounded,
automatically closed/unlinked under outputs/runs/artifact_delivery; they are not
new retained sources or ordinary exportable artifacts. Disk exhaustion fails closed.

Snapshot copying/hashing and artifact reconciliation run outside application writer
reservations. Authorization/metadata/ownership are rechecked in the short final
transaction with mandatory audit before delivery/publication. Reconciliation is
bounded to10000 entries and256MiB total, publishing atomically only after success;
prior inventory remains intact on failure. Native Windows uses portable path/link/
descriptor checks and binary reads; POSIX enforces service UID ownership. Native
Windows filesystem ACL qualification remains an external owner check.
