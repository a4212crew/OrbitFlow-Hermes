# Approved API logging, exception diagnostics and audit contract

**Status:** Approved **target**; Issue #170 now contains an unreleased access/exception/login logging foundation. The full job/projection/security/availability contract remains incomplete; see the [tracker](backend-development-tracker.md).
**Parent:** [backend architecture](backend-api-architecture.md). **External developer:** [API contract](../operations/api/README.md).

## Existing implementation baseline

`src/orbitflow/logging.py` already provides a shared module/date structured JSON log writer, safe formatter, UTC timestamps, rotation, module-specific scopes, sanitized exception chains (category/errno/repository frame), and constrained Paramiko dependency logging. Current default root is `outputs/logs`, with module path `<root>/<module>/YYYY-MM-DD/<filename>.log`. Current rotating handler is 2 MiB with three backups, and logger docs forbid writing arbitrary exception messages, credentials, raw device output or sensitive object reprs. `run_timing.py` emits stage timing and inherits configured log roots. Adapt these components, not ad-hoc handlers.

The target directories are, beneath the **configured root**:
- `api/YYYY-MM-DD/access.log` — one sanitized completion record **per received HTTP call**, including handled/validation/auth failures.
- `api/YYYY-MM-DD/exceptions.log` — detailed sanitized unexpected and known exception diagnostic events.
- `security/YYYY-MM-DD/authentication.log` — login/authorization/security outcomes.
- `jobs/YYYY-MM-DD/jobs.log` — queue/execution/outcome/recovery/projection lifecycle.
- Existing transport/inventory/reporting/configuration/compliance module paths remain intact.

The unreleased Issue #170 foundation creates `api/access.log`, `api/exceptions.log` and `security/authentication.log` in the dated directories above; `jobs/jobs.log` now contains exclusive-worker lifecycle/outcome/projection/terminal/recovery diagnostics; the owning job adapters include safe correlated exception diagnostics. Multiple API worker processes must not concurrently write into an unsafe shared rotating handler; initial single managed worker/scheduler or a safe cross-process logging mechanism is required.

## Structured access outcome

Mandatory safe fields: `timestamp` (UTC), `event`, `request_id`, `method`, **matched route template** (never raw credential-bearing path/query), `http_status`, `result` (success/rejected/failed), `duration_ms`, authenticated stable `actor_id` if known, safe `client_ip` only through trusted-proxy attribution rules, and optional `job_id`, `run_id`, `error_code`, `exception_id`. Response headers expose `X-Request-ID` and error responses include that ID. A request accepted as `202` is an HTTP success, **not** proof that its asynchronous network job succeeded.

Never log raw bodies, URL query strings, cookies, authorization headers, passwords, OTP, access tokens, device credentials, raw command output, configuration backup contents, SQL parameters, arbitrary exception strings, local variables, or attacker-controlled user IDs before normalization. Login failures with unknown user must not reveal existence or credential values. Reject unsafe proxy headers unless proxy is explicitly trusted.

### Example successful access event — illustrative, not runtime output

```json
{
  "timestamp":"2026-11-14T00:15:20Z",
  "level":"INFO",
  "event":"request_completed",
  "request_id":"req-example-a73f",
  "actor_id":"user-example-12",
  "method":"GET",
  "route":"/api/v1/devices/{device_id}/interfaces",
  "http_status":200,
  "result":"success",
  "duration_ms":43
}
```

## Exception diagnostics and public error responses

For known failures, log safe `error_code`, `workflow`, `stage`, `exception_category`, `exception_id`, `request_id`, `job_id`/`run_id` where available, `errno`, repository-relative `file/line/function` chain, sanitized known explanation, operator resolution, and commit/retry disposition. Unknown exceptions retain category and safe frame chain but **not** raw `str(exc)` nor raw traceback text. Preserve current safe `SafeFormatter` exception-chain behavior; expand allowlisted metadata intentionally, with redaction tests.

A public error envelope should contain stable `code`, `message`, `request_id` and optional `action`, `retryable`, `exception_id`; it must not disclose internal stack traces or secrets. Maintain accurate HTTP status mapping (e.g. validation 422, unauthenticated 401, forbidden 403, conflict 409, service unavailable 503, unexpected 500), with exact supported mappings confirmed by implemented tests.

### Example safe failure response — illustrative only

```json
{
  "error": {
    "code": "TELEPORT_SESSION_UNAVAILABLE",
    "message": "Live network collection is unavailable because the backend Teleport session is not ready.",
    "action": "Ask an administrator to check the server Teleport session.",
    "retryable": false,
    "request_id": "req-example-c92d",
    "exception_id": "exc-example-4512"
  }
}
```

No specific current `environment.validate_session` exception type or source line is claimed by this example.

## Async jobs and audit

A job submission API event and a later job outcome are **different** facts. Correlate submission `request_id`, `job_id`, per-device `run_id`, projection checkpoint and final success/partial/error status. SSE reconnect must not repeat a job or create duplicate execution.

Security-critical actions also write durable **application audit records**: login/session changes, account/role/permission updates, Excel target credential updates (without values), planning/execution authorizations, configuration apply, run deletion, and system settings. Audit should retain who/what/when/result and safe before/after metadata. A protected mutation must fail closed if its required audit entry cannot be durably committed. File log rotation is not a substitute for the authoritative audit trail.

Operational log retention is independent of protected run/evidence retention and needs a documented administrator-operated archive/cleanup process. No automated destructive retention task is authorized by this design.

## Deterministic tests and documentation

Tests must cover exactly one access outcome for every response class; correlation header/error matching; per-job versus per-request outcomes; concurrent requests and log isolation; safe filtering of credentials, malformed URLs, malicious headers and exception cause chains; rotation/UTC path; handler cleanup; logger write failures; failed audit transaction blocking protected writes; cross-platform path semantics where relevant; and consistent status/error codes with OpenAPI examples.

Each implemented API reference must state method, permission, side effects, expected logs, error codes, response examples and how an operator searches a request/job/run/exception ID. Avoid invented source line numbers and unsupported runtime examples.


## Implemented iteration-1 revision failure semantics

The foundation now emits request-start before dispatch and completion after it.
Pre-dispatch access sink failure returns 503 without calling the route. Completion
sink failure preserves the route response and its cookies, adding
`X-Logging-Status: degraded`; secondary audit records a fixed category and request
ID when possible. Authentication file logging cannot turn committed session changes
into an apparent HTTP failure. Required protected mutation audit still fails the
mutation transaction. Simultaneous SQLite/file diagnostic failure cannot guarantee
an independent completion record; operator storage recovery remains necessary.

Issue170 final closure: handled API failures now use the shared safe exception
formatter with request/exception/error-code/route/workflow correlation. Predefined,
manual and observation execution use output-neutral job lifecycle/causal diagnostics;
required audit stays in its owning transaction. Admission/body deadlines preserve
access outcomes; file download errors retain safe correlation and descriptor cleanup.
No raw request body/query/header/exception message or captured device content is
introduced by these diagnostic paths. Final executable evidence is in the
[acceptance report](issue-170-pr-readiness.md); real proxy/service logging acceptance
remains an owner host check.
