# AGENTS.md — OrbitFlow-Evo

OrbitFlow-Evo is a multi-vendor network automation platform for ISP operations.

## 1. Permanent Operating Rules

1. Keep changes scoped to the approved task and preserve unrelated working behaviour.
2. Never commit, log, or expose passwords, OTPs, private keys, tokens, production credentials, or raw secret-bearing device output.
3. Runtime network behaviour must be deterministic; do not use an LLM at runtime to invent device configuration.
4. Keep vendor-specific behaviour isolated. Platform/OS family and device family/capability profile are separate concepts.
5. Higher-level workflows must reuse shared transport, inventory, capability, application, and logging interfaces instead of duplicating lower-level logic.
6. Separate observation, analysis, planning, apply, verification, and recording where practical.
7. Configuration changes require explicit user intent and default to non-destructive behaviour.
8. One failed device/input row must not terminate a safe batch unless continuing creates risk.
9. Keep operator console output concise; detailed sanitized diagnostics belong in module-owned logs.
10. Add/update deterministic tests when behaviour changes. State any untested limitation.
11. Do not silently redesign architecture outside task scope.
12. Normalized capability models are authoritative for reusable cross-vendor observation. A routed audit/analysis skill may derive validated audit facts from preserved saved-configuration relationships and evidence, but reporting/workflow layers must not perform ad-hoc vendor reinterpretation.
13. Do not create synthetic interface identities solely from VLAN, L2VPN, VSI, bridge-domain, or other service references.
14. For every meaningful feature, fix or behaviour change, follow `.agents/skills/documentation-management/SKILL.md`: append the monthly devlog and update affected operator, public API, README and function documentation. Update `docs/CURRENT_STATE.md` only when the implementation/validation baseline changes.
15. All multi-device flows use shared device execution; feature modules must not create independent worker pools. Each worker owns one target device and that device's context, session, CLI and intermediate results; reusable capabilities stay single-device and independent of concurrency.
16. Shared persistence, reporting and logging are synchronized or aggregated in their owning layer. Large runs use shared bounded execution-result spooling/consumption instead of retaining unbounded full-run results.
17. Follow the approved target filesystem convention: persistent state under `data/` (e.g. `data/inventory/inventory.json`); generated files under `outputs/` (`reports/<report>/`, `backups/<type>/`, `validation/<type>/`, `logs/<module>/YYYY-MM-DD/`, `runs/<task>/<run-id>/`). Do not claim paths were migrated unless source confirms it.

## 2. Architecture Boundaries

Keep transport, inventory/identity, execution/spooling, normalized capabilities, vendor parsing, analysis, reporting, logging and configuration execution separated. Workflows must reuse existing shared interfaces rather than duplicate them.

## 3. Safety and Roles

- Read-only operations may run normally; configuration changes require explicit user intent.
- Never place production credentials in GitHub Issues, AI prompts, logs, or repository files.
- **User** — product owner, network architect, final technical and merge authority.
- **Captain America** — coordinates approved project work, supplies Antman the exact project folder/base/worktree assignment, owns the tracker and independent acceptance tests, and publishes an accepted branch/PR to the named approved GitHub target when the authorized writer is verified. Captain America does not implement source code, scripts or tests.
- **Antman** — sole implementer of approved source-code, executable-script and test changes. Antman creates the assigned local Git worktree, works only there, runs the code-test-fix cycle, updates required documentation, and returns the exact worktree path and evidence to Captain America.
- Antman must not commit, push, create PRs, merge, release or deploy. After Antman's worktree passes Captain America's independent acceptance checks, Captain America owns the commit and branch/PR publication, limited to the repository and scope named in the exact approved plan. Verify remote state before reporting publication as complete.
- No agent or controller may auto-merge. Only the User may authorize merge of the exact reviewed PR head and the exact production release through the established approval path.
- Only **one active Antman development task per repository** at a time. Never create/materially update a GitHub development Issue without explicit owner instruction; never merge without explicit owner approval.

## 4. Context Loading

Keep default context small.

- Always read this `AGENTS.md` first.
- Use the Skill Routing table below to choose the skill(s) directly relevant to the task.
- A skill mentioning, linking, or depending on another skill does **not** mean the referenced skill must be loaded.
- Treat adjacent-skill references as capability ownership guidance, not automatic context dependencies.
- After targeted source inspection, load an additional skill only when the task actually modifies that capability or the implementation must cross that capability boundary.
- Using another capability through its existing public interface is not, by itself, a reason to load that capability's skill.
- Read `docs/CURRENT_STATE.md` only when current implementation/validation status, limitations or active state matters.
- Read architecture documents only when the task changes or depends on that architecture.
- Historical devlogs are write/history targets, not default implementation context; read them only when historical detail is directly relevant.
- Prefer targeted searches/reads. Avoid broad repository ingestion and repeated full diffs/large command output.

## 5. Skill Routing

Use this table to choose the skill(s) directly relevant to the task. Start there; expand to an adjacent skill only when task/source evidence shows that capability must also change.

| Task | Skill |
|---|---|
| Teleport, jumphost, SSH/Paramiko transport | `.agents/skills/jumphost-connectivity/SKILL.md` |
| Device identification, platform detection, identity reconciliation | `.agents/skills/device-inventory/SKILL.md` |
| Multi-device execution, concurrency limits, worker/resource isolation, execution results | `.agents/skills/device-execution/SKILL.md` |
| Excel/list input and credential precedence | `.agents/skills/excel-inventory/SKILL.md` |
| Interface collection/parsing/change tracking | `.agents/skills/interface-collector/SKILL.md` |
| VLAN observation and VLAN state | `.agents/skills/vlan-observation/SKILL.md` |
| MAC observation, snapshot lookups and exact attachment/physical/VLAN composition | `.agents/skills/mac-observation/SKILL.md` |
| IOS-XR operational bridge-domain attachment observation and exact lookups | `.agents/skills/bridge-domain-observation/SKILL.md` |
| Saved-configuration VLAN audit/compliance, family-specific relationship validation, audit findings | `.agents/skills/vlan-configuration-audit/SKILL.md` |
| Interface/VLAN Excel reporting and batch report composition | `.agents/skills/device-reporting/SKILL.md` |
| Runtime/module logging and dependency-log routing | `.agents/skills/runtime-logging/SKILL.md` |
| Access VLAN provisioning | `.agents/skills/access-vlan-provisioning/SKILL.md` |
| Change Plans, configuration validation, engineer-selected templates, approval gates and approved device apply/verification/save design | `.agents/skills/configuration-management/SKILL.md` |
| Cisco IOS / IOS-XE / IOS-XR CLI behaviour | `.agents/skills/cisco-network-cli/SKILL.md` |
| Huawei VRP CLI behaviour | `.agents/skills/huawei-network-cli/SKILL.md` |
| Ubiquiti EdgeSwitch CLI behaviour | `.agents/skills/ubiquiti-network-cli/SKILL.md` |
| Legacy local Codex-controller internals and tests (not the Antman delivery workflow) | `.agents/skills/codex-orchestration/SKILL.md` |
| Interactive operations console, local environment profile and menu registration of user-executable workflows | `.agents/skills/interactive-operations-console/SKILL.md` |
| Documentation updates for every meaningful development/fix; document relocation and references | `.agents/skills/documentation-management/SKILL.md` |

The documentation-management skill applies across meaningful Antman development tasks; read only affected documentation. In any legacy skill that still names Atlas/Codex, this file defines the active project roles: Captain America coordinates/reviews, and Antman implements within the approved worktree. The Codex orchestration skill applies only to separately authorized maintenance of the legacy controller, not Antman tasks.


## 6. Antman Development and Git Lifecycle

1. One approved development task uses one unique branch and local Git worktree. Captain America assigns the canonical project/repository path, approved base commit, worktree destination under `C:/Users/a4212/AI-WORK`, and task branch. Antman verifies the source repository and creates the worktree from that base; it must not edit the primary checkout. A worktree is not an OS security boundary.
2. Antman owns implementation and self-tests in the assigned worktree. It returns the project path, exact worktree path, branch/base/ready commit, project-specific Python environment when applicable, changed-file summary, commands/results, and remaining limitations.
3. Captain America personally reviews and independently tests the same worktree. Defects return to Antman for in-scope correction and re-test; Captain America then verifies the exact corrected worktree.
4. After acceptance PASS, Captain America may commit and publish the accepted branch/PR only to the registered GitHub target and publication scope named in the approved plan, using a verified authorized writer. Read back the remote branch/PR before reporting it posted. If the writer or target is unavailable or unverified, leave the local worktree intact and report publication blocked.
5. No automatic merge. The User must separately approve the exact reviewed PR head for merge; production release requires its own separate approval. A push or PR is not a merge or release.
6. The configured AI-WORK path and Git worktree are workflow organization only. Local tools run with the Windows user's permissions; do not treat these paths as filesystem isolation or access control.

The existing local Codex controller (`python scripts/orchestration_v2/controller.py`) is a separate legacy workflow. Do not use it for Antman assignments; controller changes or use require a separately approved task.

## 7. Documentation

- Documentation ownership, monthly devlogs, operator-facing scripts/API descriptions and link maintenance: `.agents/skills/documentation-management/SKILL.md`.
- Current documentation navigation: `docs/README.md`. **Existing paths remain unchanged until an approved migration.**
- Captain America reconciles approved decisions in relevant Markdown before creating or materially updating an explicitly authorized development Issue, and reviews documentation completeness before GitHub publication.
- Antman updates affected documentation and the devlog in the same assigned worktree as implementation; follow the documentation-management skill for affected files and truthful test/validation status.
- No new documentation-enforcement scripts or CI checks without owner request. Never load all historical documents by default.
