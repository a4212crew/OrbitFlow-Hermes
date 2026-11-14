# Issue #170 backend foundation — unreleased

This is an **incomplete implementation checkpoint**, not the completed Delivery 1
or Delivery 2 release. Do not deploy it as an operational API or build a production
GUI against it. The [tracker](../../architecture/backend-development-tracker.md)
identifies remaining same-Issue work. The [approved design](../../architecture/backend-api-architecture.md)
remains the scope authority.

## Implemented Python services

- `ApplicationDatabase(path='data/application/orbitflow.db')`: explicit
  `initialize()` runs Alembic revisions through `0002_identity_attempts`; starts empty without legacy
  backfill. WAL, foreign keys, FULL synchronization and 30-second lock waiting.
  `transaction()` reserves the SQLite writer before reads and commits or rolls
  back as a unit. `close()` disposes connections. Unsupported schema versions fail.
  Downgrade refuses destructive deletion: retain an operator-validated backup.
- `SqliteInventoryStore(database, id_factory=None)` supports `contexts()`,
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
  `forwarding`, `vlan_objects`. Records must be the existing normalized dataclasses,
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
workflow without Excel output. Projection producers are not yet wired. The
SQLite adapter is opt-in; JSON inventory paths, IDs, approved plans, CLI report
exports and existing spool cleanup behavior remain unchanged. Consequently SQLite
is not yet the canonical observed inventory. No MAC/compliance/backup projection,
run registry, replay or secure cleanup service exists at this checkpoint.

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
| GET `/api/v1/devices` | Admin | Saved inventory `items`, initially empty; never connects |
| GET `/api/v1/devices/{device_id}` | Admin | Saved stable inventory facts; unknown device returns 404 |
| GET `/api/v1/devices/{device_id}/interfaces` | Admin | Typed normalized interfaces and provenance/attempts |
| GET `/api/v1/devices/{device_id}/forwarding` | Admin | Typed normalized interface VLAN/service profiles and provenance/attempts |
| GET `/api/v1/devices/{device_id}/vlan-objects` | Admin | Distinct VLAN/service objects with public `bridge_domain_id` and provenance/attempts |
| GET `/api/v1/system/health` | Admin | SQLite read check; `{"status":"ok"}` |
| GET `/openapi.json` | Public | Foundation schema; no saved device data |

Login accepts only username (1–64 chars), password (1–1024 chars), no additional
fields. Invalid credentials return generic 401; validation returns sanitized 422.
Five attempts per account hash per 60 seconds are permitted, including unknown
accounts; throttled attempts return generic 401. Sessions store token/CSRF hashes,
never plaintext tokens. Bootstrap/login/logout mutations fail if their same-
transaction audit insert fails. Session records are checked on every request.
No bearer credential, user CRUD, device groups/scopes or password-change routes
are implemented yet. Saved inventory is therefore restricted to admin. Password
hashing and SQLite calls currently run synchronously in the ASGI request task;
login throughput/load hardening remains unfinished.

All responses have `X-Request-ID`, `Cache-Control: no-store` and
`X-Content-Type-Options: nosniff`. Errors use
`{"error":{"code":"...","message":"...","request_id":"..."}}`.
Unauthenticated reads return 401 `AUTHENTICATION_REQUIRED`; viewer/operator saved
inventory requests return 403 `PERMISSION_DENIED`; missing/invalid mutation CSRF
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

All four detail/resource GETs above require an admin session. Unauthenticated
requests return 401; other roles return 403 before device lookup. Unknown IDs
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
Deletion, empty-workbook creation and user/device scopes remain unimplemented.

`POST /api/v1/inventory-refresh-jobs` requires admin + CSRF and JSON
`{"management_ips":["192.0.2.1"]}` (1–1500 unique current workbook IPs).
It returns 202 with a typed job resource (including `job_id` and `state="queued"`); it performs no network
work in the HTTP request. `GET /api/v1/inventory-refresh-jobs/{job_id}` returns
a typed saved resource, or 404 `JOB_NOT_FOUND`. Fields include `job_id`, `state`,
`run_path` (admin-only run provenance, nullable before spool creation), fixed
`error_category` (nullable), `succeeded`, `failed`, and ordered `outcomes`.
Each outcome has input `position`, `management_ip`, `status`, `stage`,
`error_category` and `attempted_at`. Device errors use `device_failure`; orchestration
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
are implemented as described below. Cancellation and complete service hardening
remain unimplemented; the HTTP server alone only queues jobs. This is not a released service. No operator should run it against
production as part of validating this revision.

The underlying refresh API adds `inventory_store=None`, `export=True`, and
`target_addresses=None`, `on_spool_created=None`, and `on_attempt=None`; existing calls retain JSON/export behavior. An injected
store is used for all identity reads/writes. `export=False` returns the retained
run directory instead of an XLSX path. `target_addresses` restricts the rows from
the same loaded workbook snapshot and rejects missing/duplicate selections.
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
an interrupted job. HTTP service/reverse proxy deployment and complete health/disk
monitoring remain outstanding. Back up the application database through a consistent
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

Admin-only `GET /api/v1/inventory-refresh-jobs/{job_id}/events` returns
`text/event-stream`. Every connection replays at most 1000 committed events and
closes; EventSource reconnects after the advertised `retry: 1000` milliseconds.
Pass `Last-Event-ID` to resume strictly after that nonnegative integer cursor.
Persist event IDs, deduplicate reconnects, and stop reconnecting after obtaining a
terminal job GET. A cursor above SQLite's signed 64-bit maximum or malformed cursor
returns 422 `INVALID_EVENT_CURSOR`; unknown job is 404 `JOB_NOT_FOUND`.
Authorization is checked on every reconnect. An empty replay has only the retry
line. No network collection is triggered by events GET.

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
central all-workflow run registry; artifact access/export/cleanup remain unavailable.
Canonical CLI defaults, target deletion/empty creation, users/groups/device scopes,
all producer integrations and remaining milestones B–F require same-Issue revision.
