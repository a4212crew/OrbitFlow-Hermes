# ROADMAP.md — OrbitFlow Future Work

This file contains future ideas and is not a permanent instruction set.

## Owner-approved backend API and persistence program — 2026-11-14 (Issue #170 in progress)

OrbitFlow-Hermes is strictly backend only; independent GUI projects consume its future versioned HTTP API. The owner has approved implementation under Issue #170; merge remains separately authorized. An unreleased admin workbook-upsert/durable inventory-job integration with typed partial-success outcomes and database/auth/projection foundation with typed saved interface/forwarding/VLAN-object reads, serial discovery, current address attempt ownership and superseded-capture rejection is present in this worktree; all remaining phases stay in scope of the same Issue/branch/PR. Deliveries 1 and 2 progress as integrated backend feature slices: canonical SQLite observed inventory and latest network state; per-run direct SQLite history retained by default; admin-selective cleanup; FastAPI/auth/RBAC; resource, job/SSE and protected configuration APIs; mandatory safe correlated access/exception/job/audit logs; comprehensive OpenAPI and scenario guides for external GUI agents. Keep `devices.xlsx` authoritative for targets/credentials, preserve existing CLI/report/export/transport/configuration gates, and make API live jobs skip automatic Excel output. **Owner delivery update (2026-11-14):** Deliveries 1 and 2 (Phases 1–8) now require **one new full-scope Codex development Issue, one controller-managed branch/worktree, and one final implementation PR**; six slices are internal milestones, not sequential PRs. Original unimplemented Issue #165 was closed as not planned for documentation-first reconciliation. Controller's deterministic suite is mandatory; no PR is complete without full-scope automated coverage, accurate API consumer docs, Atlas review and separately recorded owner live validation. No merge before explicit owner approval. See [implementation coordination](architecture/backend-implementation-plan.md) and [development tracker](architecture/backend-development-tracker.md). See [approved architecture](architecture/backend-api-architecture.md), [implementation plan](architecture/backend-implementation-plan.md), [logging contract](architecture/api-logging-contract.md) and [API consumer guide](operations/api/README.md). Current `main` does **not** implement this new HTTP platform.


Issue #154 implements lab-first ME3600X/ASR920 confirmed execution for Templates
9–13, including complete EVC recreation, fresh safety checks and independent
verification. Existing CLI/API/console and recoverable reporting are reused.
Owner lab and Linux validation remain pending; other families, Manual CLI apply
and automatic rollback/resume remain future work. See the [execution manual](user_manual/configuration-execution.md#me3600x-and-asr920-issue-154).

Items here are not automatically approved implementation tasks. Move an item into an explicit task before Codex implements it.

## Potential Enhancements

- Store daily snapshots in MySQL or PostgreSQL.
- Build a web dashboard for interface changes.
- Add device grouping by region/site.
- Add email reporting for daily changes.
- Add Git-based snapshots of collected raw outputs.
- Add NMS inventory integration.
- Add topology mapping based on LLDP/CDP.
- Add controlled rollback execution only after provisioning has sufficient field testing.
- Add optional RAG/LLM summaries only after deterministic structured parsing is complete.
- Add database-backed history while preserving Excel workflows where still required.
- Add additional inventory sources only through an explicit approved architecture change.
- Expand transport/session abstraction so collectors and provisioners share one stable device-session API.
- Add credential-provider abstraction suitable for both Windows and Linux.
- Add additional vendor/platform skills as OrbitFlow scope grows.

## Universal Configuration Management (Proposed)

Issue #117 implements the initial approved C3750X/C3850/EdgeSwitch predefined
execution milestone with summary confirmation, fresh preflight, independent
verification/save and durable report recovery. See the
[execution manual](user_manual/configuration-execution.md). Deterministic validation
is implemented; owner lab/live validation remains pending. The generic delivery
order below is historical: IOS-XR/other-family execution, Manual CLI execution,
HTTP integration, automatic rollback and drift reconciliation remain future work.

Architecture: [docs/architecture/configuration/](architecture/configuration/README.md). These are prospective phases, not approved implementation issues or completed features.

1. Define and validate a versioned shared Change Plan contract for manual CLI, Excel/CSV, templates and compliance-derived proposals.
2. Build a non-destructive validation and approval boundary, reusing shared device execution, transport, backups and logging.
3. Introduce controlled IOS/IOS-XE execution with mandatory preflight, verified state, explicit save and safe failure/unknown-state reporting; validate in a lab first.
4. Add tested, capability-gated transactional IOS-XR support, then EdgeSwitch and other families as separately scoped work.
5. Add reviewed configuration templates, bulk input and audit-ready UI/scheduling integrations.
6. Add desired-state storage, drift detection and approval-gated reconciliation after implementation maturity.

Automated rollback must remain conditional on vendor capability and field-tested recovery. Configuration concurrency requires its own conservative, explicitly approved policy.

## Approved documentation baseline: template-based configuration planning (2026-10-11)

The earlier generic ordering above is exploratory, not a current implementation plan. Approved future target: [22-template Gap C configuration planning](architecture/configuration/guided-bulk-planning.md). It uses one input worksheet per family/function; live read-only observation and existing-CLI evidence for predefined templates; offline-only Manual CLI; common engineer review and digest-bound immutable plans; reusable service APIs. **Configuration planning v2 is now implemented on `main` as an offline/read-only planning workflow**; consult [the operator guide](operations/bulk-configuration-planning.md) and [template reference](operations/configuration-template-reference.md) for supported commands, scenarios and limitations. Issue #88 and PR #89 were superseded, and the later v2 implementation has merged. **Issue #117 now implements confirmed predefined Catalyst/EdgeSwitch apply, verification and save; rollback and other execution families remain future work. Owner live/lab validation is pending.**

Issue #117 review corrections support real EdgeSwitch Interface VLAN headers with
strict table completeness, require matching standalone switchport target headers,
verify the approved C3750X dot1q change while preserving unrelated settings, and
recognize supplied command-not-found/range rejections. C3850 omits the selector.
Save remains prompt-based with errors separate. Optional capability correlation
retains run/row/digest, target/command, elapsed timing and safe failure diagnostics;
see the [API reference](operations/configuration-execution-api.md). Owner lab validation remains pending.


Issue #117 cumulative owner revision (2026-10-17): execution now uses a concise reusable
operator summary without weakening digest-bound confirmation; protected backups default
to the execution run's `backups/` with relative references (explicit external override
remains supported). Reports group original template rows with fresh pre-row evidence,
actual attempted commands, readable post evidence and independent apply/verification/save
outcomes. Older missing pre-row evidence is Not captured. Short Catalyst access responses
permit only reliable explicit exact-port configuration fallback, with source/warnings;
pure parser unknowns and contradictory operational facts are preserved. See the
[execution manual](user_manual/configuration-execution.md). No completed configuration was replayed; owner lab validation
and merge remain pending.

Issue #117 iteration 3: execution summaries group findings by source sheet/row ranges
without nested evidence; template reports expose individual input columns, compact
checks and linked complete detail, and preserve manifest run identity after relocation.
Presentation alone suppresses tagged/membership overlap warnings. Optional structured
progress drives immediate flushed CLI stages and five-second waiting updates without
accessing channels or replaying writes; Python API calls remain quiet by default.
Fallback field/source and journal warning messages survive shared safe log formatting.
Owner live/lab validation and protected skill reconciliation remain pending.

## MAC lookup delivery (Issue #130)

Read-only MAC snapshots, operational XR attachment lookup, exact mapping, two-action operator workflow and offline workbook recovery are implemented with deterministic sample tests. Owner-operated family/Linux validation remains pending; MAC/bridge-domain skill routing is included on this PR branch. See [manual](user_manual/mac-address-lookup.md) for exact limitations; no device writes or peer following are included.

## Manual Configuration — Issue #156

Separate Excel multiline-row execution is implemented on this branch with deterministic synthetic validation; owner-operated Windows/Linux lab validation is pending. New planning inputs omit legacy Manual CLI; historical immutable plans/reports retain compatibility. XR commit/candidate ownership and Huawei entry/save completion remain explicit unsupported gaps; Junos is unsupported. See the [manual](user_manual/manual-configuration.md).

Issue #156 usability revision on this branch: blank cell separators are accepted,
manual workbooks use the shared numbered chooser, and one consolidated workbook is atomically refreshed after each device finishes,
with all input rows, device summaries and named receive-only capture hyperlinks.
Run/report/backup folders use short timestamp names; captures live beside the workbook; run journals retain structured audit evidence
and legacy offline recovery. See the [manual](user_manual/manual-configuration.md). Owner lab validation is pending.

Issue #156 literal manual CLI correction is implemented on this branch; automatic
row save remains success-only while explicit engineer persistence executes literally.
Owner evidence confirms ME3600X/ASR920 saves in run 20261026_120437; EdgeSwitch was
rejected before connection. Fresh EdgeSwitch lab validation remains pending; see
the [manual correction checks](user_manual/manual-configuration.md#fresh-edgeswitch-correction-validation-owner-only).


## Issue #170 backend delivery — current worktree

The integrated backend API v1 is implemented in this Issue170 worktree; final
frozen-source acceptance results are recorded in the linked report. It provides
canonical verified SQLite inventory and scoped P1–P5 observation projection;
MAC/compliance/backup history, durable jobs/SSE/idempotency/cancellation; audited
accounts/groups/workbook authority; retained runs/replay/exports/selected cleanup;
existing protected v2/predefined/manual and signed v1 workflows; producer-owned
protected artifacts; resource admission/readiness, safe diagnostics and coordinated
private backup/restore. Existing CLI/Excel/vendor contracts remain supported.

The eight temporary-directory-blocked tests now execute in a verified dedicated
non-Git temporary root without changing guards. All94 independently mocked
orchestration unit tests pass; the operational controller and real Git/GitHub/
Codex lifecycle were not launched. Final full/scale source fingerprints, exact
counts, API/security and documentation evidence are in the acceptance report.

Owner first installation, native Windows/ACL, Linux service/TLS/proxy/certificates,
Teleport/lab and a real coordinated DR drill remain external and unclaimed.
Review readiness is distinct from owner release/merge approval. No commits, pushes,
PR creation, dependency installations or live-device operations were performed.

The [acceptance report](architecture/issue-170-pr-readiness.md) distinguishes
implemented and deterministically validated scope from owner-controlled release
checks. Other proposed enhancements above are not silently included in this Issue.
