# Backend foundation administration (Issue #170, unreleased)

This unreleased backend remains in the same Issue/branch/PR for review. Production
deployment requires the owner acceptance listed in the current report. This administration
entry point performs local database/account work, not network configuration.
It is excluded from the interactive network console under the owner's explicit
backend-only/no-GUI scope.

Activate the existing project virtual environment and set the worktree source path:

```bash
source .venv/bin/activate
export PYTHONPATH="$PWD/src"
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
```

Initialization creates an empty Alembic-managed database at
`data/application/orbitflow.db`; it does not import JSON inventory or old runs.
Bootstrap reads and confirms a hidden 12–1024-character password; it only works
before the first account exists. Do not supply a password as a command argument.

The optional global `--database PATH` must precede the subcommand. Available
subcommands are `initialize`, `bootstrap --username NAME`,
`serve [--host 127.0.0.1] [--port 8000]` and `openapi --output PATH`. Serving uses
one worker and secure cookies, requires an operator-controlled TLS reverse proxy
for authentication, and does not trust forwarded client headers. Admin workbook list/create/upsert/delete and durable inventory-job queue endpoints exist.
Missing/header-only workbooks have empty membership; first upsert creates the file.
Deleting a target removes its credential row and preserves saved observations. An explicit Linux `worker` command, local prerequisite gate and reconnectable live SSE now exist;
protected configuration HTTP endpoints and deployment examples are implemented;
serving alone does not execute queued jobs. See the linked API guide for the
managed-worker command, systemd example, evidence counts, SSE cursor/heartbeat/authorization contracts and limitations.

See the [foundation operator/API guide](../operations/api/backend-foundation.md)
for Linux/Windows new-host installation commands (owner validation pending), exact
HTTP routes, errors, side effects, logs and limitations. The [development tracker](../architecture/backend-development-tracker.md)
is authoritative for remaining work. No production credentials, device operations,
Windows install or Teleport validation were used to test this checkpoint.

## Recovering a lost inventory submission response

Supply an optional `Idempotency-Key` header on inventory-refresh POST requests.
Use a fresh random identifier (1–128 ASCII letters/digits or `.`, `_`, `:`, `-`)
for each intended submission. Retry with the same authenticated account, key and
ordered address list, plus a valid CSRF token, to retrieve the original job in its current
state without queuing another collection. A different selection with the same
key returns 409 `IDEMPOTENCY_CONFLICT`. A retry still requires an enabled session and current job/target authority. Receipts survive restarts and have no automatic expiry. Requests without
the header continue to create independent jobs. Use the explicit cancellation endpoint below; submission retry is not cancellation.


## Accounts and scoped device access

Enabled admins can list/create/update accounts at `/api/v1/users` and
`/api/v1/users/{username}`, and replace explicit account/device group membership at
`/api/v1/device-groups/{name}`. See the foundation guide for all input limits,
password reset/session revocation, last-admin protection and copy-ready examples.
Operators may read granted devices and queue refreshes at their current owned
workbook addresses; viewers may only read granted saved state. Revocation affects
future checks/connections and SSE polls. It does not interrupt an active device
session. Empty groups revoke access without deleting facts or evidence.

Default collection CLI paths and new console profiles now use
`data/application/orbitflow.db`. Existing profiles/explicit JSON paths stay in
legacy compatibility mode. The new database starts empty; fresh verified
vendor/serial can reuse a unique historical ID without importing old facts.


## Core collections and stream recovery

The existing managed worker now processes inventory and core capability jobs.
`POST /api/v1/core-collection-jobs` accepts authorized workbook addresses and an
optional unique selection of interfaces/forwarding/VLAN objects with exact normalized
scopes. It returns 202 without connecting or exporting Excel; inspect job GET/SSE
for actual collection and projection outcomes. A projection failure can coexist
with completed successful device collection. Use retained evidence for recovery,
not another collection submission. Full request/error examples are in the
[foundation guide](../operations/api/backend-foundation.md#core-http-collection-jobs).

SSE is bounded per app/account (32/8 defaults). On 503 STREAM_LIMIT, close a prior
stream before reconnecting. A retryable stream_error closes the connection; retain
the last event ID and reconnect to the same job. Do not interpret stream failure
as device failure. Service/proxy/live validation remains owner-managed; durable cancellation uses
`POST /api/v1/jobs/{job_id}/cancel`.


## MAC jobs and registered run recovery

`POST /api/v1/mac-collection-jobs` accepts authorized targets plus optional MAC,
strict integer VLAN and approved XR location. It uses the existing worker and
never auto-exports Excel. VLAN publication needs complete normalized membership
proof; incomplete proof preserves previous facts. Use saved MAC GET with `?vlan=`
for the mapped view, without that query for the raw full/exact view. The
[foundation contract](../operations/api/backend-foundation.md#validated-vlan-mac-views-and-mac-collection-jobs)
defines validation, duplicates, permission/error and recovery semantics.

New CLI and backend job evidence registers before collection. Scoped `/api/v1/runs`
and `/runs/{run_id}` list paginated metadata without filesystem paths. Explicit
CSRF-protected `POST /runs/{run_id}/replay` republishes completed core/MAC envelopes
from retained evidence, under the shared lease and mandatory audit; it never
recollects a device or retries configuration. Busy/incomplete/unsupported sources
return 409; unavailable sources return 503. A completion-recording ambiguity needs
catalog/audit reconciliation before retry. See the
[run catalog guide](../operations/api/backend-foundation.md#central-backend-run-catalog-and-audited-replay-partial-run-management)
for exact defaults, commands and custom trusted roots. The retention/export/
selected-cleanup increment below extends this initial catalog.

## Retention, report exports and selected cleanup

New CLI and backend runs retain their source database even after successful
exports. Admins can browse all registered metadata; operators see only their own
currently scoped backend jobs. Protected configuration/backup evidence cannot be cleaned through generic routes.
Only named protected report exports are available, to audited administrators. Historical physical run names,
configuration artifacts and existing recovery commands remain unchanged.

Use the [run retention API guide](../operations/api/backend-foundation.md#universal-cli-retention-protected-exports-and-selected-cleanup-2026-11-15)
for offline report exports/downloads and admin cleanup preview/confirmation. Review
preview eligibility and the exact selected IDs before confirming. Unknown files,
active/incomplete collection, pending projection, dependencies and protected runs
are denied. Keep the operation ID for retry after an interrupted response; retry
reconciles the same selection, never broadens it. No automatic expiration deletes
source evidence. Generated report files are separate from source cleanup.

## Catalog queries, account lifecycle and local recovery

Run history supports exact task/module/lifecycle/projection/origin/availability/
protection/completeness filters before pagination. `/api/v1/runs/summary` returns
scoped counts and known artifact bytes, preserving unknown/unavailable sizes.
Administration user/group lists now include `total,limit,offset`; the default
page is 100, maximum 500. Password rotation requires the current password plus
CSRF and revokes all sessions, including the caller; sign in again afterward.

Protected plan import/review endpoints persist the existing validated v2 plan and
versioned Pending/Approve/Reject intent. They never authorize device execution;
execution adapters and all existing confirmation/password/backup gates remain
separate. Read-only queued/running jobs accept durable cancellation through
`POST /api/v1/jobs/{job_id}/cancel`: active devices drain safely, later devices
remain unfinished, and restart cannot replay cancelled work.

The backend administration CLI now supports `backup --output-root` and offline
`restore --snapshot` into a new `--database` path. It refuses overwrites, verifies
snapshots and revokes copied sessions/queued work. Protect snapshots and coordinate
workbook/configuration authority/captures/source files separately. See the
[maintenance and endpoint contracts](../operations/api/backend-foundation.md#local-application-backup-and-offline-restore)
for Linux/Windows commands, recovery limitations and current pending validation.
Admin health/explicit Teleport readiness and exact HTTPS CORS origins are described
in the same foundation guide; saved health never connects to a device. Backend
maintenance/HTTP administration is outside the interactive device console.

## Protected configuration workflow

The backend supports structured versioned drafts, retained-source/read-only
observation jobs, bound plan construction/review and predefined preparation/
confirmation through the existing engine. See the
[configuration input and observation contract](../operations/api/backend-foundation.md#structured-drafts-and-bound-observation-jobs).

Configuration observations return 202 and never auto-export Excel. The completed
protected run binds the exact draft inputs. Preparation does not execute; the
preparing actor separately confirms the exact summary with explicit apply intent.
A single ready worker fairly rotates supported queue classes. Actual row,
verification and save outcomes are separate from workflow completion. Cancellation
may follow writes; unknown/interrupted configurations are never automatically
replayed. Literal manual-password execution uses the separate opt-in adapter below.
All owner/live/deployment validation remains pending unless separately recorded.


The [manual HTTP lifecycle](../operations/api/backend-foundation.md#protected-manual-http-lifecycle-issue-170-increment)
is opt-in through `serve --manual-profile`; pause the managed worker during manual
confirmation, keep its operation ID and never resend consumed/Unknown writes.
Password/CLI remain in memory, with durable status and safe cancellation. The
[extended resources](../operations/api/backend-foundation.md#compliance-and-configuration-backup-resources)
cover policy-versioned compliance jobs/history and protected backup jobs/metadata.
Only audited administrators download raw captures; ordinary saved reads expose
metadata. HTTP collections do not auto-create Excel. Whole-installation coordinated
backup/restore is implemented below; actual DR and deployment acceptance remain owner-managed.


The [legacy signed authority](../operations/api/backend-foundation.md#signed-legacy-v1-planning-and-approval)
is now available through protected offline HTTP planning/decision/verification.
[History discovery/adoption](../operations/api/backend-foundation.md#explicit-retained-history-discovery-and-adoption)
registers selected evidence without publishing observations or moving files.
[Coordinated offline bundles](../operations/api/backend-foundation.md#coordinated-offline-installation-bundles)
cover private data/outputs and new-root recovery with signed keys, session revocation
and Unknown write intent handling. Stop API/worker/CLI writers; protect bundle
credentials and run an owner-approved drill before production cutover.

Current closure details are consolidated in the [API v1 client guide](../operations/api/backend-v1.md)
and [acceptance/PR report](../architecture/issue-170-pr-readiness.md). Verified backup
failures now have durable latest-attempt/history metadata without erasing good
captures. Producer-owned protected artifacts have explicit admin reconciliation,
opaque downloads/integrity checks and immutable ownership; they remain excluded
from generic cleanup. Global request/body/SSE/queue limits and transport-only
readiness are configurable/documented. Stop services and explicitly initialize the
matching schema before managed startup; no live schema upgrade is implicit.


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
