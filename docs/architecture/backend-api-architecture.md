# Approved backend-only API and persistent-state architecture

**Status:** Owner-approved target architecture (2026-11-14); **not implemented by this documentation change**.  
**Repository:** `a4212crew/OrbitFlow-Hermes`.\
**Source of truth for current behavior:** source/tests, then [CURRENT_STATE](../CURRENT_STATE.md).  
**Consumer guide:** [API consumer contract](../operations/api/README.md).  
**Implementation coordination:** [backend implementation plan](backend-implementation-plan.md).  
**Logging detail:** [API logging contract](api-logging-contract.md).

## Boundary and outcomes

OrbitFlow-Hermes is **backend only**. It owns the Python network engine, persistence, business services, secure HTTP API, local authentication/RBAC, durable jobs and SSE, logging, deployment and API documentation. Any WebGUI/mobile/OSS/BSS client is **a separate project**. Do not add React/Vue/Angular, frontend build pipelines, browser pages, or UI code to this repository.

The finished service must enable an independent frontend to administer users and authorized target entries, browse latest-known network facts, launch supported single/bulk collections, follow jobs and inspect history, and use supported configuration planning/execution **without importing Python internals**. OpenAPI is the machine-readable HTTP source of truth after implementation; documentation examples must be synchronized with implemented schemas/tests. No HTTP API, application SQLite or frontend exists merely because this plan is approved.

## Target technology and deployment

- One Linux backend host at first; Python + FastAPI, JSON over HTTPS, versioned `/api/v1` resources, documented OpenAPI, and SSE for reconnectable progress.
- One application SQLite database, **proposed path** `data/application/orbitflow.db`, SQLAlchemy 2.x and Alembic migrations. Use a single managed durable SQLite-backed job scheduler initially; do not introduce Redis, Celery, PostgreSQL, Kubernetes or microservices absent a later owner decision.
- Existing `ResultSpool` per-run `r.db` persists normalized sanitized execution outcomes in a central writer as device outcomes arrive; `manifest.json` remains a compatibility checkpoint. New runs no longer use authoritative JSONL. Preserve legacy JSONL reads.
- `data/input/devices.xlsx` remains authoritative for authorized device target IPs and credentials; required columns currently `management_ip`, `username`, `password`, optional `secret`. Credential provider precedence and duplicate-IP rejection in existing public flows must be preserved. Admin API workbook writes must be validated, serialized, atomic and audited. No secrets in ordinary SQLite state, HTTP response, logs or documentation.
- Teleport is logged into **manually** by an operator on the backend server using existing `tsh login`. Do not automate OTP or login. Distinguish server-side session readiness from reachability; failed readiness blocks new live network work, not login or saved-state browsing.
- Serve the backend behind TLS/reverse proxy with trusted-proxy controls; use secure local user bootstrap, password hashing, revocable sessions, CSRF protection for cookie-authenticated mutations, allowlisted CORS and permission-scoped non-browser credentials where supported.
- CLI and supported Python contracts, Windows usage, device behavior, and safety mechanisms remain functional. API-triggered collections do **not** automatically generate Excel; applicable existing CLI/console workflows still do. An explicit export can render retained run evidence later.

## Persistent network-state model

**Start empty.** There is no import/backfill of old run results or inventory observations. The new canonical *observed* inventory is SQLite. Migration/compatibility must preserve historical identity references, public inventory path parameters and approved plans; never silently reinterpret old identities. Target membership and physical identity are separate authorities.

Logical application tables (exact physical tables/constraints belong to the authorized implementation):
- `devices` (stable `device_id`, verified identity and latest inventory), `device_addresses`, `target_registry` (sanitized membership, **not credentials**), `identity_conflicts`.
- `interfaces`, `interface_vlan_state` (retain full normalized tagged/untagged/QinQ/EVC/service relationships, do not synthesize actual interfaces), `vlan_objects` (`object_type` + `object_id`, named domains distinct); persistent public field **`bridge_domain_id`** maps losslessly from the existing generic `VlanObject.domain_id`, including named VSI/domain identities. Do not rename vendor model fields as an unreviewed side effect.
- `mac_entries` with complete-vs-exact-MAC/VLAN-scoped observation semantics; `compliance_assessments` and `compliance_findings` keyed by policy/evidence identity, preserving `unable_to_assess`; `configuration_backups` with metadata and *protected-file reference only*.
- `observation_status` (per device/capability/scope, last success, attempt, completeness and freshness); `runs` (registered historical evidence), `projection_checkpoints` (idempotent publication), `cleanup_operations`; `users`, `roles`, `permissions`, `sessions`, `jobs`, `job_events`, `audit_events`, and configuration input/draft metadata as needed.

Device reconciliation preserves verified physical identity: same verified vendor/serial with new IP reuses ID; same IP with different verified serial is a distinct identity/replacement; hostname alone never proves physical identity; conflicting or serial-less evidence must not be guessed. Removing an Excel target deauthorizes that target without deleting observations/evidence.

## Projection contract P1–P5

1. **P1 success**: publish only proven, complete-for-scope, normalized observations. Failed or ambiguous collection never erases valid previous facts. Successful *authoritative empty* collections may clear covered facts.
2. **P2 isolation**: success is evaluated independently per device **and capability**; successful interfaces may publish when VLAN parsing fails. An overall report-level partial failure is not evidence each component failed.
3. **P3 scope**: an exact-MAC, VLAN-filtered, single-interface or other scoped lookup may only replace that exact covered scope. Never delete unrelated full-snapshot facts; distinguish partial observations from coherent full snapshots.
4. **P4 idempotency**: deterministic publication receipt (run, device, capability, scope and generation) is committed atomically with its state updates. Retrying a projection never reruns device commands.
5. **P5 monotonicity**: older overlapping observations cannot overwrite newer authoritative facts; compare true capture generation/timestamps with deterministic tie handling, including scope coverage.

Each published record links to `source_run_id`, `observed_at` and capability/scope. Capture metadata must explicitly distinguish failure, success, completeness and authoritative empty result; if present run payloads cannot prove this, Codex must extend their envelopes without changing established reports. Publish **after durable collection completion**, independent of Excel success. Recover safely after crash via retained `r.db`; reconcile abandoned/incomplete jobs without automatically replaying uncertain configuration writes. A projection failure leaves the original committed run intact.

## Historical runs, retention and cleanup

**Retain each new `r.db` by default**, including successful report runs; no scheduled or automatic age-based deletion initially. Run registry lists run ID, task, module, timestamps, lifecycle, path validated under approved roots, completeness/projection status, size and protection/availability state.

A reusable backend retention service exposes listing/filtering, size summary, detail, preview eligibility and explicit selection+confirmation deletion to admin HTTP and allowed Python callers. A secure delete rechecks permissions, lifecycle/leases, projection completion, dependencies, protected audit/configuration evidence and path safety at commit time; it journals success/failure per run and never touches arbitrary files, backup captures, signed approvals, or protected configuration evidence implicitly. Existing `cleanup_stale_runs` and `ResultSpool.consume` safety must be respected and adapted, not bypassed. Deletion makes historical evidence unavailable, but retains source-run provenance in latest state and an audit tombstone.

Independent retention policy for API logs/audit and protected assets must be documented; unlimited run retention needs disk monitoring and an admin-selectable cleanup path.

## API resource and execution boundary

The backend will support versioned resources for auth/current identity; users/roles/permissions/device groups; target CRUD (workbook-backed), device inventory; interface/VLAN/forwarding facts; MAC lookup; compliance; backup metadata/artifact downloads; configuration drafts/plans/approvals/manual execution; historical runs and cleanup; jobs and SSE; system health; and admin-only Teleport readiness. Only operations actually supported by vendor/platform are advertised. Every state-changing HTTP operation requires server-side permission validation and appropriate audit evidence.

Saved-state GETs never open SSH/Teleport sessions. Explicit POSTs start live work and return a durable job reference (`202` denotes *accepted*, not collected). Job state and per-device outcomes are distinct from request success, with reconnectable event IDs, safe cancellation and restart recovery. Frontend API clients never operate file paths or import backend modules. Preserve existing manual/password/approval/digest/backup/save/Unknown safeguards; no config auto-retries after unknown execution outcome.

## Logging, errors, and traceability

Follow [API logging contract](api-logging-contract.md) using the shared `orbitflow.logging` foundation and configured operational root (current default `outputs/logs`). Every HTTP request, including auth failures and handled exceptions, produces a sanitized structured access outcome with request/correlation ID, route template, method, status, duration and safe identity metadata. Known errors map to stable public codes with precise safe operator action; diagnostics preserve sanitized category, causal chain, errno, repository frame locations, workflow stage, job/run IDs and projection/commit disposition. Never log credential bodies, raw query strings, authorization/cookie headers, raw device outputs or arbitrary exception messages. Log write failure must not silently bypass mandatory security/destructive-action audit.

## Definition of done and governance

Every meaningful backend API change ships its OpenAPI schema, precise permissions, request/response models/defaults, examples for success/empty/partial/forbidden/error/recovery where relevant, SSE format, diagnostics, tested curl/Linux/PowerShell requests where supported, affected guides, README, monthly devlog and truthful CURRENT_STATE update. See [consumer guide](../operations/api/README.md).

**Delivery strategy revised by owner 2026-11-14:** Deliveries 1 (persistent network state/run management) and 2 (API backend) must be implemented under **one authorized Codex development Issue, one controller-managed `codex/issue-<number>` branch/worktree, and one final implementation PR**. Phases 1–8 / internal slices A–F remain engineering milestones **inside that one PR**, not separate Issues or merges. This is an explicit exception for this program to the ordinary focused-Issue preference, not an exception to one-active-Issue safety. The controller may open the PR before all milestones are finished; it is not complete/merge-ready until all approved requirements, deterministic tests, documentation and owner-required live validation are reviewed. Continue unfinished milestones and fixes via same-Issue `codex-revise`; do not silently narrow scope or split PRs. Codex alone owns executable code, scripts and tests; Atlas may publish reviewable Markdown-only docs. No implementation PR merge without explicit owner approval; owner conducts live validation. The owner expressly authorized documentation reconciliation and replacement Issue creation in this sequence. See [implementation plan](backend-implementation-plan.md) and [tracker](backend-development-tracker.md).
