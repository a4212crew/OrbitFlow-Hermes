# Approved backend API implementation coordination plan

**Status:** Owner-approved master **planning scope** dated 2026-11-14. **No Codex development Issue authorized by this approval; no code or API implemented by this document.**  
Read first: [approved architecture](backend-api-architecture.md), [logging](api-logging-contract.md), [external API consumer guide](../operations/api/README.md), [current state](../CURRENT_STATE.md), [repository rules](../../AGENTS.md) and [Issue governance](../../.agents/ISSUE_CREATION_RULES.md).

## Delivery boundaries

**Delivery 1 — Persistent Network State and Run Management**: canonical observed SQLite inventory, network observations, collection projection, run history/permanent `r.db`, safe selective cleanup, recoverability.

**Delivery 2 — API Backend Platform**: FastAPI, local authentication/RBAC, device/workbook administration, saved-resource CRUD, durable live jobs/SSE, existing configuration/approval APIs, logging, OpenAPI and deployment.

**Both progress together** as one coordinated backend product; the separate GUI project owns every frontend page and visualization. The frontend agent consumes only released API contracts and current docs; it must not require Python imports, filesystem access or source-code interpretation.

## Decision and implementation principles

- One integrated approved master program **does not waive** one-active-Codex-Issue at a time, focused Issue scope, explicit owner instruction before each development Issue, or explicit owner approval for each PR merge.
- Vertical slices must offer a usable end-to-end **backend** operation, not a standalone empty schema or route. However, feature-safe implementation order, review and regression gates remain mandatory. Revisions stay with the same authorized Issue/PR.
- Codex alone edits code, scripts, tests and executable infrastructure. Atlas owns architecture and may publish reviewable Markdown-only docs. Do not create new documentation-enforcement CI/scripts unless explicitly requested.
- Before the first authorized Issue: recheck GitHub active Issues/PRs and local controller/pending operator validation; reconcile current docs/source/tests and relevant skill routes. Preserve existing run/spool, CLI/menu, target workbook, transport/Teleport, VLAN/interface/database/compliance, MAC, backups, planning and configuration execution contracts.
- Every slice updates affected API models/OpenAPI, safe logging/diagnostic paths, documented examples, operator guide, test fixtures, month devlog, documentation index and CURRENT_STATE only to accurately report verified implementation. Live validation is owner-controlled.

## Phase reference (architecture workstreams, not separate nonfunctional deliverables)

| Phase | Approved content | Minimum acceptance |
|---|---|---|
| 1 Persistent database | New empty SQLite; schema/migrations; stable inventory identity; sanitized target registry | Canonical new inventory refresh succeeds; old supported CLI/Python behavior is protected |
| 2 Core projection | Inventory, interfaces, VLAN objects and forwarding relationships, P1–P5 | Capabilities independently publish by verified scope; stale/failed data cannot clobber valid state |
| 3 Extended projection/history | MAC, compliance, backup metadata; durable `r.db`; run registry and cleanup | Scope-correct saved state, historical query, safe admin-selective deletion |
| 4 API foundation | FastAPI, local accounts, sessions, RBAC, admin, request/exception/audit logging | Auth, permission isolation, error schemas, traceability; no secret disclosures |
| 5 Resource APIs | Device/Excel target admin, inventory/interface/VLAN/MAC/compliance/backup saved queries, drafts/plans | Independent client can read and manage authorized resources without network calls on saved GETs |
| 6 Durable jobs | Queue, restart reconciliation, single/bulk collections, per-device outcomes, SSE, explicit exports | Accepted != completed; no duplicate device work on reconnect; API runs do not auto-export XLSX |
| 7 Planning/execution API | Existing planning, manual and predefined execution/approval/backup/verify/save via secure HTTP | Existing security gates and Unknown semantics remain effective, no auto-replay |
| 8 Backend hardening | Linux deploy/HTTPS, SQLite backup/restore, storage/log monitoring, API contract tests, docs | External client integration ready; existing Windows/Linux CLI regressions protected |

## Coordinated feature slices / development sequence

**Slice A — Secure device inventory API**  
Combine Phase 1 canonical SQLite device identity, workbook target authority, Phase 4 minimal FastAPI/auth/RBAC/request logging, Phase 5 device/inventory queries and admin target CRUD, and exact consumer examples. Build migrations and safe bootstrap. Verify same-serial/different-IP; same-IP/replacement; missing serial; ambiguous duplicate workbook IP; first-install empty state; no credential leak; existing JSON compatibility. Full vertical acceptance: authorized client logs in, gets devices/latest inventory, admin adjusts a target, live inventory refresh through a supported job and retrieves saved facts; CLI inventory/reporting still work. If safe scope requires splitting into internal code tasks, keep one authorized active Issue at a time and do not claim feature delivery until the complete slice works.

**Slice B — Interface/VLAN state and jobs**  
Publish normalized actual interface records and distinct VLAN objects/forwarding profiles with `bridge_domain_id` public field; preserve exact QinQ, EVC, bridge-domain, VSI and ALL/NONE semantics. Full/scoped capture completeness metadata, per-capability outcomes. Add saved-state GET, read-only collection POST/job, SSE progress, stable errors and fixtures. Verify 1,500-device synthetic runs and failed device/capability isolation where existing scale tests support it.

**Slice C — MAC, compliance and backups**  
Preserve scoped exact-MAC/VLAN vs complete capture semantics; per-policy/version compliance including `unable_to_assess`; backup metadata while protected contents stay in filesystem. Add resource/action APIs, permissions, error/job documents and tests. Do not silently expose raw backup content.

**Slice D — Run registry and selective cleanup**  
Retain all new `r.db` by default, including successful Excel report runs; preserve `manifest.json` compatibility and legacy JSONL reads. Index runs, projection/checkpoint and protected-dependency states; expose history/results and secure admin preview/delete. Preserve current `cleanup_stale_runs` safety and existing export recovery. No auto-expiry. Confirm deleted evidence is marked unavailable while latest-state provenance/audit remains intact.

**Slice E — Planning/configuration API**  
Expose current guarded planning, drafts, approvals, manual and predefined execution via API adapters, no alternative execution engine. Retain manual-password, summary-digest, backup, save/verify/Unknown and cancellation safety. Add authorization, stable outcome/error schemas, auditable execution logs and exact scenario docs. Explicit owner operator validation required before claiming live support.

**Slice F — Backend release hardening**  
Harden managed single-host deployment, TLS proxy trust, SQLite WAL/backup/restore/migration and disk/log retention strategy; cross-platform CLI regression, 401/403/409/422/503/500 cases, auth/CSRF, concurrency, restart recovery, database corruption, logging failures and performance. Publish versioned OpenAPI and complete API consumer package with tested samples and vendor limitations.

The order may be adjusted only to honor genuine dependencies while retaining complete backend slice outcomes and governing one-issue queue.

## System-wide acceptance requirements

1. No frontend assets or UI implementation in repo; all supported client operations through versioned HTTP API.
2. Fresh persistent network state starts empty; validated collections populate it; no historic backfill.
3. Existing Excel credential authority and safe physical identity reconciliation preserved.
4. Source `r.db` committed per completed outcome, **retained by default**, and safely replayable for projection without rerunning a device.
5. Full/partial/scoped capture, freshness, latest-attempt failures and authoritative empty states never conflated.
6. Admin can preview and manually delete selected **eligible** runs without deleting latest state or protected evidence.
7. API GETs saved state without live device access; explicit live job returns durable job identity; reconnect does not duplicate execution.
8. API-triggered collection does not auto-export Excel; established CLI/console exports and public Python APIs stay compatible.
9. Local authentication, backend RBAC, device scopes, safe Teleport readiness, security audit, and existing config approval/save safeguards.
10. Every HTTP call has sanitized correlated log; every exception has safe useful diagnostics; job outcome is independently logged; audit failures block security-critical changes.
11. Every implemented endpoint has tested OpenAPI models, relevant success/empty/partial/failure/recovery examples, permissions, default inputs and error/limitation docs; GUI developer can integrate without Python source inspection.
12. Deterministic regression tests plus owner-executed Linux/Windows/live checks; monthly devlog and truthful CURRENT_STATE. Never claim production or live validation from synthetic tests.

## Coordination gates

**Architecture/docs (current):** Atlas documentation-only branch and reviewable PR. Owner approval of master design authorizes recording decisions, **not development Issue creation, merge or device configuration**.

**Before each Codex Issue:** explicit owner instruction; verify zero competing active development work including PR review/operator validation; check source/skills/docs; create focused `codex-task` Issue following current controller instructions. Do not batch-create all Issues.

**After each Codex PR/revision:** Atlas validates source and tests, provides exact automated and operator/Linux/Windows commands, reviews API examples/OpenAPI/logging/doc completeness, requests same-Issue revisions if required. Owner performs live validation; owner specifically approves the identified PR before merge.

**Frontend handoff:** Only after an endpoint is implemented and validated, its released OpenAPI and API guide become the actual frontend integration authority. Planning examples remain explicitly illustrative.
