# UNMS inventory synchronization — local administrator guide

## Status and scope

ORBITFLOW-HERMES-T005-P01 r1 adds a local CLI and reusable secret-provider, UNMS HTTP client, staging, classification, and application-database services. This is an uncommitted development build, not a production release. The repaired build has builder full-suite evidence (4,438 passed, 25 capability-dependent skips, zero failures/errors) and 133 independently passed focused tests. These are Windows/synthetic results. The separately approved synthetic CLI lifecycle probe also passed collect, preview, promote and query with matching digests/source head and successful temporary-data cleanup. Final acceptance is a separate exact-build decision; these observations do not certify live readiness. Skipped Linux ownership and unavailable FIFO/symlink/UID cases are not passes. Live helper execution through this new adapter, private live-storage qualification, exhaustive controller coverage and production readiness are **NOT VERIFIED**. Prior successful research requests do not certify this implementation.

This workflow reads the controller; it does not log into devices, require Teleport, configure devices, schedule synchronization, or add a web endpoint. The approved first version uses a separate local administrative CLI, not the interactive operations menu or Linux Teleport worker. That explicit scope exclusion does not claim menu integration.

## Prerequisites and secret handling

Use a project virtual environment with `src` selected as the application source. Install the declared base and optional UNMS requirements in that environment:

```powershell
.\.venv\Scripts\python.exe -I -m pip install -r requirements-unms.txt
$env:PYTHONPATH = "$PWD/src"
$env:PYTHONNOUSERSITE = "1"
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli --help
```

The current credential adapter requires the already-enrolled Windows account, existing administrator-pinned `bot_secrets.py`, its bootstrap and Bitwarden CLI dependencies, and the approved project. Do not copy DPAPI files into this repository. Linux secret bootstrap is not implemented. Pure-service tests or POSIX path checks do not establish a supported Linux live synchronization installation.

`SecretSelector` selects exactly one literal name or UUID. `SecretsProvider.get_secret` returns a non-printing, non-picklable `SecretValue`; only trusted consuming code calls `reveal()`. `Registration` binds an integration to a selector/provider; it is not server-enforced vault isolation. The UNMS worker uses exact name `unms-main`. There is no arbitrary-secret CLI/API. Future integrations require their own authorized registrations.

`WindowsBotVaultProvider` verifies configured helper bytes against the configured SHA-256, requires the expected project, and restricts helper imports. Helper updates require an independently reviewed pin update. The existing helper may internally list accessible secrets; neither application registration nor hash pinning reduces upstream machine-account permissions. Runtime retrieval occurs within the collector process. Rotation is picked up on later runs; Python does not guarantee memory erasure. No password/token belongs in the configuration below, shell arguments, reports, staging or Git.

The vault composite must supply `UISP_BASE_URL`, `UISP_API_TOKEN`, `CF_ACCESS_CLIENT_ID`, and `CF_ACCESS_CLIENT_SECRET`. Optional `UISP_TIMEOUT` is a finite number from 1 to 45 seconds, default 30; `UISP_VERIFY_SSL` must be `true` if present. No redirects, browser login conversion, environment proxy/netrc authentication, or TLS downgrade are used.

## Trusted configuration and storage

`--config` names a protected UTF-8 JSON file, at most 1 MiB. Required nonempty string keys are `source_id`, `origin`, `visibility`, `helper_path`, `helper_sha256`, and `project_id`; only optional `coverage` is additionally accepted. `source_id` is the durable controller identity. `origin` is the independently authorized HTTPS origin, without path/query/userinfo and with only the default HTTPS port. `visibility` identifies the reviewed scope/permission configuration, not a token value. Helper path, lowercase SHA-256 and expected project are trusted installation metadata, not caller-supplied import paths.

Sanitized schema illustration, not a working installation or a coverage certificate:

```json
{
  "source_id": "controller-example",
  "origin": "https://controller.example.invalid",
  "visibility": "reviewed-scope-reference",
  "helper_path": "C:/approved-tools/bot_secrets.py",
  "helper_sha256": "REPLACE_WITH_REVIEWED_64_LOWERCASE_HEX_DIGEST",
  "project_id": "REPLACE_WITH_AUTHORIZED_PROJECT_ID"
}
```

Provision protected storage through a separately authorized operator process before live use. The code does not fix ACLs. Windows qualification rejects grants outside the current identity, Administrators and SYSTEM; POSIX checks require current ownership and no group/other permission bits. Links/reparse points are rejected. These checks are not an OS sandbox or proof against all concurrent privileged changes. Main DB, configuration, staging and redirected exports need appropriate protection. Synthetic fixture results are not live ACL qualification.

## Commands and side effects

Common entry point: `python -m orbitflow.integrations.unms.cli`. Subcommand is required; no global credential flags exist. Parse errors use argparse behavior. Operational failures return exit 1 with a fixed redacted JSON error and `live_completeness: NOT VERIFIED`; no raw provider/HTTP exception is printed. Successful commands return exit 0. Output is stdout: redirect only into an approved protected destination.

### collect

Required `--config PATH`, `--stage-root PATH`. Optional `--expected-head RUN_ID` defaults to no previous head; supply the current source head for an update. Optional `--retain-stage` retains a sealed stage for subsequent preview/promotion; without it, the owned stage is removed on normal context exit. An interrupted process may leave an owned orphan requiring safe recovery.

```powershell
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli collect --config C:/protected/unms.json --stage-root C:/protected/unms-stage --retain-stage
```

This performs controller GETs and writes only temporary staging, never the application DB. Successful transport/collection is not a completeness certificate. The result includes a safe run/validation summary; retained output additionally reports `stage_path` and a 24-hour retention limit. A dedicated root reserves one collection/stage at a time; retained stages occupy that reservation. Do not manually delete unknown files or another producer's active stage.

Demonstrated API route family: `/nms/api/v2.1/nms/version`, `/sites`, `/devices`, `/data-links`, and `/devices/{id}/interfaces`. Collection enumerates sites/devices independently and queries interfaces for every listed device, including offline or unlinked devices. It records all returned link states. A failed interface request is not an empty interface list.

The default client is serial, rate-limited to two requests/second, with at most three attempts for eligible transient GET errors, 10-second connect and configurable read timeouts. Request/run supervision defaults to 60 seconds/5,400 seconds; request/decoded-response/staging/memory limits fail closed rather than truncate. The code uses a child collector process and Windows Job Object memory containment when available; failure to establish containment fails the collection. These mechanisms are not new authorization boundaries.

### Structural consistency versus observations

Collection compares two independently enumerated passes using a non-mutating structural view. Four contextual observations are excluded from that comparison: device `overview.status`, the interface `status` object, link `state`, and site `identification.updated`. The same exclusions apply to corresponding records embedded in link endpoints; this is not a wildcard removal of every field called status or time. Other collected identity, assignment, category/type, name/description, address, endpoint, link type/origin and controller-version fields remain structural.

The sealed generation retains the second pass's collected observations, including those four fields; the comparison view never replaces the staged inventory. Health/counter refreshes alone do not force a retry. Matching structural passes are a consistency check, not proof of an atomic controller snapshot or exhaustive access.

### preview

Required `--stage PATH` identifies a retained `stage.sqlite`:

```powershell
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli preview --stage C:/protected/unms-stage/unms-RUN_UUID/stage.sqlite
```

Prints run/source/digest/validation metadata. It verifies the stage and retention lease, does not recollect, and does not construct, create, initialize, or migrate the main application DB. Unqualified coverage remains visible as ineligible; preview never marks entities absent.

### promote

Required `--config PATH`, `--stage PATH`, `--database PATH`. This mutates the application database. **Production migration/promotion is outside the current pilot approval.** Use a disposable nonproduction application DB for build acceptance. Existing schema initialization/migration is a separate administrative action with services stopped and a validated backup/restore path; promote never upgrades the schema itself.

```powershell
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli promote --config C:/protected/unms.json --stage C:/protected/unms-stage/unms-RUN_UUID/stage.sqlite --database C:/protected/nonproduction/orbitflow.db
```

Requires matching source configuration, a sealed eligible stage, matching current coverage policy, current expected source head, and a fresh run (at most 5,400 seconds from start). All normalized facts, history/presence, shared audit, durable receipt and source-head switch commit in one main-DB transaction. Before commit, failure preserves the previous generation; a committed receipt is authoritative after a crash. Same-run/same-digest replay is idempotent; conflicting digest or stale head fails. Do not blindly recollect/replay after an uncertain outcome: query retained run receipts first. After a successful receipt, the recognized owned stage is removed; cleanup failure may still require receipt inspection rather than assuming no commit.

Coverage requires reviewed controller version/origin, visibility, independent evidence, filtering/pagination evidence, supported interface families and exact expected source keys. This is deployment-specific qualification, not arbitrary free-text permission to force promotion. There is no `--force`. Source membership changes require updated independently justified coverage evidence, not copying observed keys merely to pass the gate. Two matching passes/counts do not prove hidden estate visibility. Structural drift, incomplete requests, broken explicit references or unqualified scope prevent promotion. A genuine null endpoint is preserved as unknown. The collection window is not an atomic controller snapshot.

A non-null endpoint site ID or embedded device-site ID that contradicts the enumerated device's non-null authoritative site ID is a blocking `wrong-parent-link-site` finding, even when both site IDs exist and coverage is otherwise qualified. Broken references remain separate findings. A genuine null/absent assignment or endpoint remains unknown rather than an invented contradiction. Rejected promotion does not change the existing generation, head, manual data or audit.

Missing entities are retained with exactly **No longer Available in UNMS**, separate from online/offline health. Same-key reappearance restores presence while preserving history/manual data; changed IDs/interface names are not automatically the same entity. Imported controller identity remains separate from physical vendor/serial observation identity; name/IP alone never merges them. No destructive migration downgrade is provided: use an operator-validated backup restored to a new path.

### query

Required `--database PATH`, `--source ID`, `--kind KIND`. Kinds: `sites`, `devices`, `interfaces`, `links`, `run-summary`. Optional `--limit` defaults 100, valid 1–500; `--offset` defaults 0, valid 0–1,000,000; `--site ID`; `--device ID`; `--format json|csv`, default JSON. Device filters apply to devices/interfaces/links, not sites; use run-summary without inventory filters. Output/time are bounded (8 MiB/five-second query deadline).

```powershell
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli query --database C:/protected/nonproduction/orbitflow.db --source controller-example --kind links --limit 100 --format json
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli query --database C:/protected/nonproduction/orbitflow.db --source controller-example --kind devices --format csv
```

Queries use read-only SQLite and a pinned read transaction, return the source head and bounded rows, and do not create/migrate a missing DB. Inventory queries retain empty sites, offline/unlinked devices, unused interfaces and absent records instead of inner-joining them away. Link rows include endpoint names/types/interface descriptions, address provenance and oriented classifications. CSV contains structured nested values serialized as JSON, not a flattened spreadsheet report. Protect exports and treat source strings as data in downstream spreadsheet tools.

## Classification, history and limitations

The classifier ports established v1.2.0 naming/tracing conventions, using controller display names and evidence, not live forwarding tests. Same-device/same-interface markers differ from physical loops; REC/OLT endpoint-specific overrides do not imply reciprocal copies. Switch direct category Others can coexist with structural ULK. Physical Layer 2 and logical intersite MPLS Layer 3 evidence remain distinct. Bounded or missing traversal evidence stays unresolved; multiple routers/roots remain discrepancies rather than inventory deletion.

Controller management `ipAddress`, alternate `ipAddressList` and interface addresses retain separate source roles. Raw address spelling is preserved; no guessed management address or fabricated reachability claim is made. Controller version 2.4.220 and response shapes were observed during prior research, not a normative universal schema. Do not infer exhaustive family/pagination/token coverage from that observation.

For implementation boundaries see [UNMS integration architecture](../integrations/unms-sync.md). For general maintenance see [backend administration](backend-administration.md). Builder full regressions and the synthetic CLI lifecycle probe have the bounded evidence stated above. The probe invokes the Python CLI entry function with fake collection, mocked configuration/private-path checks and a disposable database; it does not exercise real credentials, HTTP, OS privacy qualification or the collector supervisor. Independent exact-build acceptance is recorded separately; live qualification remains NOT VERIFIED.
