# OrbitFlow-Evo integrated backend development tracker

**Status:** Owner-approved implementation **plan**, not completed implementation.  
**Updated:** 2026-11-14.  
**Plan:** [backend architecture](backend-api-architecture.md) | [one-PR coordination](backend-implementation-plan.md) | [external API consumer contract](../operations/api/README.md).

## Current coordination snapshot

- Previous development Issue: [#165](https://github.com/a4212crew/OrbitFlow-Evo/issues/165), **closed as not planned**, no Codex execution/PR from that issue. Closure is retained as GitHub audit history, not deletion.
- Next task: after this **documentation-only PR is merged**, create the owner-authorized **replacement full-scope development Issue**, labeled `codex-task`. Record its number here in the **same Codex PR** once the controller starts work; **do not create another standalone doc PR solely to synchronize the number**.
- Development method: **one active Codex Issue; one `codex/issue-<number>` branch/worktree; one implementation PR**, with all eight phases and six internal milestones. Controller may create the one PR before all features are implemented. Only the owner can authorize its final merge.
- GitHub state and local controller/worktree state must be checked fresh before each start/resume; this static note is not a substitute for live inspection.
- Pending validation from earlier workflows, including Issue #162 Linux/live/private-capture validation, remains pending unless separately confirmed by the owner. The new program must not claim it passed.

## Internal milestone progress (all are in scope of the ONE implementation PR)

| Milestone | Technical scope | Current verified status | Required completion evidence |
|---|---|---|---|
| A | SQLite observed inventory, secure local API auth/RBAC, workbook target admin, initial live inventory jobs, API logs | **Not implemented** | Full flow tests + schema, audit and operator docs |
| B | Interface/VLAN state projections P1–P5, saved endpoints, collection jobs, SSE | **Not implemented** | Scope/freshness/QinQ/EVC tests and API examples |
| C | MAC, compliance, backup metadata and APIs | **Not implemented** | Scoped-MAC, compliance, safe protected-backup tests |
| D | Persistent historical `r.db`, registry, replay, audited admin cleanup APIs | **Not implemented** | Recovery, retention, path safety and audit tests |
| E | Guarded planning/manual/configuration execution HTTP APIs | **Not implemented** | Immutable-plan, approval/digest, save/Unknown tests; owner-live pending |
| F | Linux deployment, storage/restart hardening, full OpenAPI scenarios, regressions | **Not implemented** | Full deterministic tests, deployment/manual validation matrix |

## Eight-phase cross-check (internal engineering checklist)

- [ ] 1 — SQLite schema, migrations and canonical inventory; no historical backfill
- [ ] 2 — Verified device/feature/scope-safe inventory/interface/VLAN projection
- [ ] 3 — MAC/compliance/backup projections; all new `r.db` retained, admin selective cleanup
- [ ] 4 — FastAPI, secure bootstrap/authentication, RBAC, every-call logging, exception/audit diagnostics
- [ ] 5 — Versioned resource, device group/target CRUD, state and input-draft APIs
- [ ] 6 — Durable live jobs, SSE and restart recovery; no automatic API XLSX export
- [ ] 7 — Protected configuration planning, approval, manual and predefined execution APIs
- [ ] 8 — Deployment, complete GUI-agent consumer docs and end-to-end hardening/regressions

**Completion definition:** no required capability or scenario silently omitted; full deterministic suite and relevant targeted tests pass; accurate OpenAPI and documented real examples; explicit limitations, operator Linux/Windows/live instructions; independent Atlas review, then **explicit owner merge authorization**. Synthetic tests cannot establish production/live validation.

## Mandatory update after each controller/Atlas cycle

Codex updates this file inside the **same implementation PR**, with no separate feature PRs:

1. Current Issue, PR, branch, controller state, last reviewed head SHA.
2. Per-milestone completion evidence and exact test commands/results, and failures/blocked items.
3. Pending owner read-only/live validation, explicitly untested hardware/vendors.
4. The **exact next operator/controller step** and expected result; if further work is needed it remains on the same Issue/PR using `codex-revise`.
5. Any material deviation requiring owner architectural approval, before implementing the deviation.

Atlas checks this tracker in every PR review and ensures the next action is supplied in its user reply. No autonomous background progress is implied.

## Next operator action (as of this documentation edit)

1. Review/merge the documentation-only PR (owner has pre-authorized its merge in the 2026-11-14 instruction).
2. Have Atlas create and label the replacement full-scope GitHub development Issue **only after the documentation merge is verified**.
3. On the Linux workstation, sync clean `main`, preview `python scripts/orchestration_v2/controller.py --dry-run`, then run `python scripts/orchestration_v2/controller.py`. Follow the newly created Issue number.
4. If controller publishes the implementation PR early, do **not** merge; Atlas verifies scope and uses same-Issue revisions until all requirements and testing evidence are complete.
