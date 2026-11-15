# OrbitFlow backend API v1 — independent client guide

This is the current Issue170 API consumer contract. Use the checked-in
[OpenAPI v1 schema](openapi-foundation.json) for exact closed request/response
models, defaults, bounds, parameters and status codes. The stable schema filename
is retained for compatibility; its current info version is1.0.0. The
[implementation and acceptance report](../../architecture/issue-170-pr-readiness.md)
records final tests and external owner gates. This guide grants no production
execution or merge authorization. No frontend or Python imports are required.

## Authentication and permissions

Deploy behind HTTPS using the [Linux package](backend-foundation.md#linux-service-and-tls-proxy-package).
An operator runs local database initialization/bootstrap; there is no public
bootstrap endpoint. Login with JSON username/password at `POST /api/v1/auth/login`.
Retain the secure HttpOnly `__Host-orbitflow` cookie and returned `csrf_token` in
memory. Send `X-CSRF-Token` on every authenticated POST/PUT/DELETE. OpenAPI declares
SessionCookie and CSRFToken together for these methods. Login itself is public.
The loopback-only insecure-cookie test setting is not the deployment default.
Sessions expire after8hours, are revocable and are checked against current roles.
Authentication permits at most4 simultaneous login verifications per managed API
process, without waiting for a hashing slot. Capacity rejection uses the same401
response as unsuccessful login; retry with backoff. Attempts remain durably
throttled per account name. Hashing holds no application database connection;
current account/hash/role/disablement is rechecked before session creation.
`GET /api/v1/auth/me` reads identity; password rotation revokes all sessions.

| Client operation | Required current authority |
|---|---|
| Saved device/inventory/interface/VLAN/forwarding/MAC/compliance/backup metadata | Authenticated viewer/operator/admin with physical-device group scope; admin covers all |
| Explicit inventory/core/MAC/compliance/backup collection | Operator/admin with refresh scope for **every** selected workbook target, plus CSRF |
| Job status/SSE/cancel | Current permitted operator/admin and job/target scope; cancel also enforces owning actor/admin rules |
| Users/groups/target workbook administration | Administrator, plus CSRF for mutations |
| Run history | Administrator; operators see only permitted job-backed read-only history, not arbitrary CLI/protected configuration history |
| Read-only report exports | Scoped operator/admin; named protected configuration/manual/backup reports require admin |
| Configuration drafts/plans/review/legacy signed decisions/predefined/manual execution | Administrator plus separate workflow-specific intent/digest/password/creator gates |
| Raw backup/protected artifact download, artifact reconciliation, history adoption/cleanup | Administrator; explicit audited action and CSRF on mutations |
| Health and readiness | Administrator; readiness is an explicit audited CSRF-protected POST |

Workbook edits recheck current administrator authority after waiting for the
workbook lock and inside both preparation and publication transactions. Lock waits
and account-administration password work run outside the ASGI event loop.

Groups bind physical device IDs, not old IP ownership. Replacement hardware does
not inherit a previous device's grants. Recheck identity/targets after403 or a
replacement. A role does not authorize a configuration write by itself. Raw target
credentials, signing keys, raw configuration and device output are not ordinary
saved-resource JSON. Raw protected files have separate audited admin download APIs.

## Read saved state and start explicit work

1. Read `/api/v1/devices` and device detail; use returned opaque device IDs.
2. Read `/devices/{device_id}/interfaces`, `/forwarding`, `/vlan-objects`,
   `/mac-addresses`, `/compliance`, `/backups` as needed. GET never refreshes or
   connects. Use `data_available`, completeness, `observed_at`, `source_run_id` and
   latest attempts; empty/unavailable/stale/failed are distinct states.
3. Submit a collection POST with unique ordered `management_ips` from authorized
   workbook membership. Optional Idempotency-Key is actor-bound; retry the exact
   original body/key to recover the same durable job. A changed binding returns409.
4. 202 means accepted, not collected. Poll the matching job resource or attach its
   `/events` SSE stream. Inspect independent device/capability/collection/projection
   outcomes; completed request/export does not establish successful device work.
5. Explicitly cancel through `/jobs/{job_id}/cancel` when appropriate. Cancellation
   drains active reads and stops further dispatch; it does not undo completed work.
   Restarted read jobs become interrupted/cancelled, never silently replayed.
6. Read saved resources again after successful publication. HTTP collection never
   auto-creates Excel; explicitly request a retained report export when needed.

Core supports selected capabilities and exact scopes. MAC full/exact/VLAN views
preserve legitimate duplicate records and source totals; scoped work cannot erase
unrelated facts. Public VLAN object field `bridge_domain_id` maps the normalized
model without conflating named domains with numeric VLANs. Compliance selectors
include exact policy ID and normalized content digest, preserving unable_to_assess.
Backup metadata includes successful captures plus `latest_attempt`; the paginated
`/devices/{device_id}/backups/attempts` records verified failures without erasing
previous good files. Unverified identities never acquire invented canonical facts.

## SSE and recovery

Streams emit durable IDs, event kind and JSON data. Reconnect using Last-Event-ID
from the last fully consumed event; zero starts bounded replay. Foreign/invalid
cursors are rejected. Authorization is rechecked while streaming. Honor retry
intervals and heartbeat comments; authorization_expired means reauthenticate;
stream_error means inspect status and reconnect from the last real ID. SSE ends
on terminal drain or bounded lifetime and never resubmits device work.
Default admission:32 global streams,8/actor, within64 active HTTP requests.

Run IDs are opaque API references; physical source IDs are preserved separately.
History discovery/adoption is explicit admin metadata reconciliation, not
observation backfill. Cleanup requires exact eligible selection, preview digest,
confirmation and current rechecks; protected evidence/dependencies are refused.
Offline projection replay/export uses retained evidence and never reconnects.
Failed export publication can be recovered by export ID without rendering again.
Export download accepts only owned, regular single-link files up to256MiB; FIFO,
link, size or integrity changes fail closed. Export hashing is bounded. Descriptors
close on header/body failure, disconnect or authorization loss; current session
and scope are rechecked before each streamed chunk.

## Configuration workflows

- Structured drafts/template catalogue → immutable versions → explicit observation
  job or retained bound evidence → persisted plan → versioned review → separate
  summary-bound predefined preparation and creator confirmation. Editable review is
  not execution authority. Existing platform/identity/backup/verification/save and
  partial-save rules remain enforced by the original executor.
- Separate legacy v1 plans use existing signed ApprovalStore/key/history and exact
  digest/expiry/decision bindings. Retry the same operation ID to reconcile a lost
  completion audit. V1 remains fixed dry-run/non-executable; approval does not grant
  apply authority. Missing/tampered/rejected/expired authority fails closed.
- Manual configuration is opt-in, requires the actual local manual password and
  exact ordered row/settings digest, and sends literal structurally bounded CLI.
  Keep password/CLI in request memory; they are never placed in a durable queue.
  Pause the managed worker before synchronous manual confirmation. One owned shell
  per grouped device, backup and original block/save rules apply. Any failed block
  prevents a new automatic save on that device; explicit engineer persistence may
  already have occurred. No rollback is implied.

Inspect durable operation state/outcomes/events after a lost response. Never
resubmit consumed/Unknown configuration writes. Explicit recovery reconciles
abandoned work under leases; uncertain writes remain Unknown and require review.
See the detailed [predefined](backend-foundation.md#protected-predefined-preparation-and-durable-execution-operations)
and [manual contract](backend-foundation.md#protected-manual-http-lifecycle-issue-170-increment)
for exact schemas/settings; the complete OpenAPI includes every implemented route.

## Protected associated artifacts

Producer-owned roots are registered before networking for backups, manual captures/
reports and predefined backups. Clients cannot register paths or transfer ownership.
Admin POST `/runs/{run_id}/artifacts/reconcile` explicitly snapshots a stopped
owner's files; GET `/runs/{run_id}/artifacts` pages opaque metadata. Download only
through `/protected-artifacts/{artifact_id}/download`. Cross-account operators/
viewers are denied; admins are privileged and their access is audited. Active
owners, path/link/hardlink changes, integrity mismatch and unavailable files are
refused. Snapshot bounds:10000 entries,128MiB/file,256MiB total. Generic cleanup
cannot remove these files. Catalog artifact_size_bytes counts indexed associated
bytes outside the source directory, avoiding double-counting contained backups.
These are last-verified metadata, not a guarantee a privileged OS user has not
changed storage. Reconcile explicitly after an authorized offline report change.

## Errors, limits and diagnostics

All responses carry X-Request-ID, no-store and nosniff. Error JSON contains stable
code/message/request_id, never credentials/raw output/stack traces. Keep the request,
job, operation, run or export ID for operator lookup in sanitized access/exception/
job logs and mandatory app audit.

| Status | Client action |
|---|---|
| 401 | Sign in; do not assume invalid/unknown account details |
| 403 | Check current role/device scope/CSRF/password/creator authority; do not retry as another actor |
| 404 | Resource/evidence/artifact unavailable; inspect owning history, never guess paths |
| 408 | Request body exceeded its absolute read deadline; retry a complete bounded request |
| 409 | Binding/review/state/ownership/expiry conflict; inspect authoritative state before a new intent |
| 413 /422 | Reduce body or correct the closed schema/input; validation does not authorize partial writes |
| 503 | Admission/queue/stream/storage/logging unavailable; use IDs to inspect any existing committed outcome before retry |
| 500 | Contact operator with request ID; never blindly repeat configuration writes |

Defaults:16MiB body;30s absolute body-read deadline;64 active HTTP requests;
100 pending/running shared jobs;1500 collection targets. Admission is acquired
before reading a body and released on completion/disconnect/cancellation. A manual
execution or SSE stream holds its request slot. Body-read timeout does not kill
an already authorized device operation. Login password verification is offloaded
with durable rate/session/audit behavior preserved. Returned download descriptors
close even if headers/body delivery fails; stream exceptions are safely correlated.

`serve --max-active-requests` allows1–1024; `--max-request-bytes` allows1–64MiB;
`--body-read-timeout` allows finite seconds in(0,300]. API construction validates
limits before serving. `--transport-profile` configures explicit local readiness
without enabling manual execution; `--manual-profile` also enables the separate
manual gate. The two profiles are mutually exclusive. GET health never probes
Teleport. Readiness does not prove device reachability or authorize login/OTP.

## Installation and operator handover

Follow the [installer/bootstrap/startup guide](backend-foundation.md) and
[private coordinated restore procedure](backend-foundation.md#coordinated-offline-installation-bundles).
Managed API/worker require an explicitly initialized matching schema; do migrations
with services stopped and a matching-release backup. Review systemd/TLS examples
before host installation. Owner must validate clean installation, native Windows
clients/ACL, TLS/proxy buffering/certificates, Teleport/lab access and a real DR drill.
The backend host is Linux; Windows network CLI/client support does not imply a
Windows daemon. No synthetic result proves production device compatibility.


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
