# Backend HTTP API consumer contract — future frontend implementers

Current contract: [Backend API v1 independent client guide](backend-v1.md), with
[complete OpenAPI](openapi-foundation.json) and
[Issue170 acceptance/PR report](../../architecture/issue-170-pr-readiness.md).
Earlier foundation increments below are historical implementation checkpoints.

**Current implementation:** API v1 is documented by the guide/schema above.
The material below is retained approved design history; illustrative endpoint
names/roles/examples are not runtime declarations. Use the current guide and
OpenAPI for integration, and the acceptance report for exact validation.


Start with [backend architecture](../../architecture/backend-api-architecture.md), [API logging](../../architecture/api-logging-contract.md), [implementation coordination](../../architecture/backend-implementation-plan.md), [current implemented capabilities](../../CURRENT_STATE.md), and existing supported Python API documentation in [operations](../). This file will become the entry point for independent GUI developer agents. **No GUI code belongs in OrbitFlow-Hermes.**

## Consumer rules

- Target prefix `/api/v1` over HTTPS; JSON request/response by default. Published OpenAPI is authoritative for **implemented** HTTP method/path, required fields, schema defaults, allowed values, pagination and error responses. Exported artifacts are explicit downloads with documented media types.
- Authenticated users have backend-verified RBAC and **device-group scope**. Roles proposed initially: administrator, engineer, operator, viewer; do **not** assume a role grants a specific action absent the documented permission matrix.
- Browser clients use secure HttpOnly sessions, CSRF token on mutations, and trusted origin/CORS settings; non-browser clients use separately defined scoped authentication. Do not store passwords or access tokens in local storage. Login to backend never logs into Teleport.
- A saved-state GET **never runs a network command**. No data may mean `never_collected`, `empty_authoritative`, `not_applicable`, `unavailable`, `failed_latest_attempt`, or insufficient scope; distinguish these via explicit data availability and completeness metadata.
- An explicit POST may queue live read-only collection and return HTTP 202 and job ID; use the job endpoint/SSE for actual execution results. Job status includes queued/running/completed/partial/failed/cancelled/unknown and separately states collection, state projection and optional export.
- No Excel generation is triggered automatically by an API collection. CLI and console report formats remain unchanged. Retained `r.db` may be queried/exported or explicitly deleted only if eligible.
- Never infer vendor support from endpoint existence: consume per-device supported capability metadata and structured unsupported/not-applicable outcomes.
- Any configuration apply requires all existing summary/digest/approval/manual-password/confirmation/backup/save contracts in addition to HTTP RBAC; unknown post-write state is **not** silently retried.

## Target endpoint inventory (NOT yet available)

| Domain | Proposed URI pattern | Actions and key permissions |
|---|---|---|
| Auth | `/api/v1/auth/login`, `logout`, `me`, `change-password` | Local login, session management |
| Users/RBAC | `/api/v1/admin/users`, `roles`, `permissions` | Admin-only CRUD and scoped assignment |
| Devices | `/api/v1/devices`, `/devices/{device_id}` | Scoped list/get; admin target CRUD and credential update |
| Groups | `/api/v1/device-groups` | Admin group membership; scoped visibility |
| Inventory | `/api/v1/devices/{device_id}/inventory` | Last successful identity/context |
| Interfaces | `/api/v1/devices/{device_id}/interfaces` | Latest saved interface status/description |
| VLANs | `/api/v1/devices/{device_id}/vlans`, `/interfaces/{interface_name}/vlan-state` | Objects, tagged/untagged, QinQ/BD/EVC, precise scope |
| MAC | `/api/v1/devices/{device_id}/mac-addresses` | Latest saved MAC results and scope filters |
| Compliance | `/api/v1/devices/{device_id}/compliance` | Policy identity, assessment, findings, `unable_to_assess` |
| Backups | `/api/v1/devices/{device_id}/backups` | Metadata, permission-protected downloads |
| Jobs | `/api/v1/jobs`, `/jobs/{job_id}`, `/jobs/{job_id}/events` | Explicit live runs, results and SSE/cancel |
| Runs | `/api/v1/runs`, `/runs/{run_id}/results` | Retained historical run evidence |
| Cleanup | `/api/v1/admin/runs/cleanup-preview`, `cleanup` | Admin selection + confirmation + audit |
| Drafts/plans | `/api/v1/configuration/drafts`, `plans` | Input/versioning/planning, supported templates |
| Execution | `/api/v1/configuration/executions` | Existing guarded prepare/confirm/apply/recovery |
| System | `/api/v1/health`, `/admin/teleport/status`, `/admin/audit-events` | Health, read-only readiness, protected audit |

Do not treat this route inventory as a guarantee of exact method, path, defaults or platforms; all public routes need stable Pydantic/OpenAPI schemas during implementation.

## Required common result metadata

Each saved observation response must expose: stable `device_id`, capability, `data_available`, `scope`, `complete_for_scope`, `last_success_at`, `source_run_id`, `last_attempt_at`, `last_attempt_status`, and safe `last_attempt_error_code` when relevant. For paginated endpoints provide total/cursor or offset plus continuation contract. Do not conflate a failed refresh with an empty authoritative result.

Errors use a stable typed envelope, response `X-Request-ID`, and correct 401/403/404/409/422/503/500 semantics. Known errors include safe action/retryability; internal exception details are searchable by authorized operators via request/exception ID and protected logs, never returned as raw stack traces.

## Illustrative scenario fixtures (design examples; not real responses)

### 1. First use, before a successful interface collection

```http
GET /api/v1/devices/device-example-001/interfaces
```

```json
{
  "device_id": "device-example-001",
  "capability": "interfaces",
  "data_available": false,
  "scope": "full_device",
  "complete_for_scope": false,
  "last_success_at": null,
  "source_run_id": null,
  "last_attempt_status": "never_collected",
  "items": [],
  "total": 0
}
```

Frontend: show **not collected**, not "0 interfaces". Do not automatically start live collection on a GET.

### 2. Latest successful interfaces

```json
{
  "device_id": "device-example-001",
  "capability": "interfaces",
  "data_available": true,
  "scope": "full_device",
  "complete_for_scope": true,
  "last_success_at": "2026-11-14T00:10:00Z",
  "source_run_id": "run-example-001",
  "last_attempt_status": "success",
  "total": 2,
  "items": [
    {"interface_name":"GigabitEthernet1/0/1","description":"Core Uplink","admin_status":"up","oper_status":"up"},
    {"interface_name":"GigabitEthernet1/0/2","description":"Access Switch","admin_status":"up","oper_status":"down"}
  ]
}
```

Frontend: display saved observation timestamp, not device current-time inference.

### 3. Explicit live job submission (HTTP 202)

```http
POST /api/v1/jobs
Content-Type: application/json
```

```json
{"workflow":"interface_collection","device_ids":["device-example-001"]}
```

```json
{
  "job_id":"job-example-205",
  "status":"queued",
  "workflow":"interface_collection",
  "status_url":"/api/v1/jobs/job-example-205",
  "events_url":"/api/v1/jobs/job-example-205/events"
}
```

Frontend: 202 only confirms accepted submission. Reconnect to durable event stream on page reload. Real contract must specify idempotency key, allowed workflows, per-device authorization and queue limits.

### 4. Partial network collection

```json
{
  "job_id":"job-example-205",
  "status":"completed_with_errors",
  "collection":{"total_devices":3,"successful_devices":2,"failed_devices":1},
  "projection":{"status":"completed","published_devices":2,"preserved_previous_devices":1},
  "run_id":"run-example-205"
}
```

Frontend: show a completed **partial** job, then read per-device results. The one failed device's saved state is not erased.

### 5. Failed refresh but valid earlier state remains

```json
{
  "device_id":"device-example-001",
  "capability":"interfaces",
  "data_available":true,
  "complete_for_scope":true,
  "last_success_at":"2026-11-13T09:00:00Z",
  "source_run_id":"run-example-old",
  "last_attempt_at":"2026-11-14T09:00:00Z",
  "last_attempt_status":"failed",
  "last_attempt_error_code":"DEVICE_CONNECTION_FAILED",
  "items":[{"interface_name":"GigabitEthernet1/0/1","oper_status":"up"}]
}
```

Frontend: show last-known facts **and** failed refresh warning.

### 6. Permission denied (HTTP 403)

```json
{"error":{"code":"PERMISSION_DENIED","message":"You do not have permission to execute this operation.","request_id":"req-example-64ca"}}
```

Frontend: do not retry or reveal hidden admin details.

### 7. Teleport prerequisite unavailable (illustrative HTTP 503)

```json
{"error":{"code":"TELEPORT_SESSION_UNAVAILABLE","message":"Live collection is unavailable because the backend Teleport session is not ready.","action":"Contact an administrator to check the server session.","retryable":false,"request_id":"req-example-c92d"}}
```

Frontend: saved-data queries and UI login can remain usable.

### 8. Scope-specific MAC lookup

A latest `mac_vlan` scoped observation is **not** a claim that the entire device MAC table was collected. A GUI must use returned `scope`/`complete_for_scope` and never infer that other addresses were absent. Exact response shape is deferred to verified normalized MAC model in implementation.

### 9. Historical run cleanup

An admin previews selected run IDs, sees eligible/blocked results with reason and estimated reclaimed bytes, then explicitly confirms those exact eligible IDs. A changed lease/dependency between preview and delete must block deletion; each result returns status and audit reference. Protected configuration evidence and backup contents are never silently removed. Exact request/confirmation schema must be made explicit in OpenAPI.

### 10. Configuration apply and unknown outcome

A prepared, digest-bound configuration request requires valid role, target permissions and existing execution gates. If device save is uncertain or connection drops after issue, represent `Unknown`, retain protected evidence and **do not auto-replay**. Exact supported workflows and commands must be documented from current implementation at API integration time.

## Full public API documentation acceptance standard

For **every actually implemented endpoint**, publish: method/path; permission and device-scope rule; purpose and side effects; prerequisites; exact typed fields/defaults/validation/precedence; supported single/bulk scenarios/platforms; example curl request, Bash and PowerShell commands where applicable; 2xx response; valid empty; partial; authentication/authorization failures; transport and validation errors; interrupted/recovered state; stable error codes; job/SSE schema; log/correlation IDs; limits; and meaningful data freshness/scope semantics. Clearly mark unsupported cases `not_supported`.

OpenAPI source schemas and deterministic response fixture tests must match every published example. Do **not** invent commands, supported vendors, or exact results to fill missing implementation details. When developing the external GUI, use the versioned released OpenAPI plus these verified guides, **not** examples in this proposed-design section as if already running.

## API logging and troubleshooting

Every call gets `X-Request-ID`; find corresponding safe access records under configured `outputs/logs/api/YYYY-MM-DD/access.log` and exception records under `api/YYYY-MM-DD/exceptions.log` (proposed target). Job/run IDs join `jobs` and existing module logs. Only backend administrators may inspect protected logs; frontend users receive safe error codes and user actions, never raw tracebacks. See [logging architecture](../../architecture/api-logging-contract.md).


Current implementation, test evidence and owner-dependent checks are consolidated
in the [API v1 guide](backend-v1.md) and
[acceptance report](../../architecture/issue-170-pr-readiness.md).
Linux deployment examples are in the [operations package](backend-foundation.md#linux-service-and-tls-proxy-package).
