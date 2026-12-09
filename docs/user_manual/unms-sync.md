# UNMS synchronization and product-owned credentials

## Scope and validation boundary

ORBITFLOW-HERMES-T005-P01 r2 extends the same T005 branch and draft PR #4. Credential setup is part of OrbitFlow: **Environment Setting → Credentials & integrations**. UNMS collection remains a separate on-demand administrative CLI. There is no dependency on a running Hermes agent, its local helper, bws.exe or its credential enrollment. The SDK and native-store libraries are optional declared dependencies, not bundled vendor binaries.

Each installation/user enrolls an already-authorized Bitwarden Secrets Manager machine-account access token. A human's personal Bitwarden account is not the bootstrap credential: Secrets Manager access is associated with an organization, project and machine account. Never supply a master password or Password Manager login to OrbitFlow. The program does not create machine accounts/access tokens, modify remote secrets or revoke remote tokens.

Current targets are Windows 11 amd64/Python 3.14.9 and Ubuntu 26.10 amd64/normal CPython 3.14. The Ubuntu test environment is an isolated non-root Docker container using Python 3.14.8, not certification of a native Ubuntu kernel, desktop or deployed service. Any user can install and test the program; each OS identity needs its own authorized connection and protected local data. Shared source and nonconfidential test reports do not mean shared real credentials or public topology storage.

Independent exact-build acceptance is recorded separately. Native Windows private-path spawned lifecycle is unverified on the current shared scratch root. Native SecretService and real private-path spawned lifecycle have container evidence; real SDK authentication, vault/UNMS access, exhaustive controller visibility and production readiness remain NOT VERIFIED. No production migration/promotion is authorized by pilot development approval.

## Installation and entry points

Run from the intended source checkout with its own verified environment. Install both declared manifests; requirements-unms.txt includes the optional secret dependencies. Do not use Hermes runtime packages.

Windows PowerShell:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install -r requirements-dev.txt -r requirements-unms.txt
.\.venv\Scripts\python.exe -I -m pip check
$env:PYTHONPATH = "$PWD/src"
.\.venv\Scripts\python.exe -m orbitflow.menu --profile C:/OrbitFlow-private/configuration-profile.toml
.\.venv\Scripts\python.exe -m orbitflow.integrations.unms.cli --help
```

Ubuntu (with the intended Python/venv and native credential service available):

```bash
python3 -m venv .venv
.venv/bin/python -I -m pip install -r requirements-dev.txt -r requirements-unms.txt
.venv/bin/python -I -m pip check
export PYTHONPATH="$PWD/src"
.venv/bin/python -m orbitflow.menu --profile /home/operator/orbitflow-private/configuration-profile.toml
.venv/bin/python -m orbitflow.integrations.unms.cli --help
```

The sample profile paths are placeholders, not existing installations. Creating/enrolling the OS store, qualifying storage or installing host services is a separate operator action. Bare menu/UNMS help and offline preview/query do not require the optional SDK/store imports. Credentials setup does not require a valid Teleport profile or session. The metadata file is `secret-bindings.toml` beside the selected `--profile` path; the existing Teleport profile's closed schema is unchanged.

## Native storage prerequisites

Windows explicitly uses Windows Credential Manager through pywin32-ctypes with local-machine persistence. That persistence retains the item for the same OS identity on that machine; it does not grant all Windows users access. Linux explicitly uses SecretStorage/SecretService with an existing unlocked default collection. OrbitFlow never silently selects a fallback backend, creates/unlocks a collection or weakens ACLs.

Linux validates `HOME`, `XDG_RUNTIME_DIR=/run/user/<uid>` and exactly `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus`: same-user ownership, safe directory permissions, a real local socket and no linked ancestors. A desktop is not mandatory, but an SSH session without the correct same-user credential-service session will fail closed. Unattended/systemd-service enrollment is outside this revision.

Configuration directories/files and topology staging/database paths must pass native private-path checks. On POSIX this means current-user ownership and no group/other permissions on protected storage; Windows checks allowed DACL principals and rejects links/reparse paths. Do not chmod/changing ACLs on unrelated shared locations to satisfy a test. Use separately qualified per-user storage for real deployments. The tool does not encrypt topology SQLite; filesystem privacy remains necessary. Python secret wrappers reduce accidental display/serialization; they are not guaranteed memory zeroization or a per-agent security sandbox.

## Environment Setting → Credentials & integrations

1. **Configure Bitwarden connection.** Enter a connection name, fixed region `us` or `eu`, organization UUID, project UUID and explicit backend `windows-credential-manager` or `linux-secret-service`. Confirm saving nonsecret metadata. Existing connection identity is not overwritten; create another name to change it.
2. **Enroll/replace local bootstrap token.** Select the connection and enter only an already-authorized machine token through hidden input, then confirm. If hidden terminal input is unavailable, the operation fails rather than echoing. Do not paste tokens into command arguments, chat, ordinary profile files or logs.
3. **Bind UNMS selector.** Select a connection and an exact UUID (preferred) or exact literal name. Names are not trimmed; a name can contain leading/trailing spaces or equal a navigation word. Ctrl-C cancels literal entry. Exact-name lookup uses identifier records, rejects ambiguity and then retrieves one exact secret. ID/organization/project/name/value checks still apply; a configured project is not a separate upstream permission sandbox.
4. **Masked status.** Reports connection count and configured/unverified binding state without loading a token, constructing the SDK or displaying selectors/token values. Configuration alone is not proof of vault permissions or UNMS completeness.
5. **Confirmed read-only binding test.** A separate confirmation retrieves the bound secret once in a supervised child and returns status only. It does not call the controller or establish exhaustive inventory visibility.
6. **Remove local UNMS binding.** Removes the local association only; the bootstrap token and remote secret remain.
7. **Separately remove local bootstrap token.** Requires connection name, an exact current/retained local reference UUID and separate confirmation. It does not revoke the remote token.

Token replacement writes a new UUID store version before switching metadata; prior versions remain until separately removed after verification. Cancellation/failure before metadata commit preserves the old selection and compensates only the newly owned version where possible. If interruption follows the atomic metadata rename, the new selection is retained and a committed-before-interruption diagnostic is returned. If commit state cannot be reread, retain the new version and its reported nonsecret cleanup reference for review. There is no atomic transaction spanning OS credential storage and TOML, no guaranteed rollback after commit and no automatic deletion of prior versions. Retained-reference metadata is bounded (128 entries). Local token removal deletes only the native-store item: it does not prune retired_references or recover metadata capacity. At the limit, further replacement fails closed. Configure a new named connection, enroll an already-authorized token, rebind UNMS and verify it before separately removing owned old store items. Do not manually edit protected metadata or assume token cleanup resets the limit.

## Bitwarden secret value contract

The UNMS client consumes the bound secret's existing composite value with these exact fields; replace placeholders in Bitwarden itself, never in this repository:

```text
UISP_BASE_URL=https://controller.example
UISP_API_TOKEN=<controller API token>
CF_ACCESS_CLIENT_ID=<Cloudflare service client ID>
CF_ACCESS_CLIENT_SECRET=<Cloudflare service client secret>
```

Retrieval uses a per-call SDK client, no SDK disk-state file, fixed cloud region endpoints and sanitized application errors. No remote writes or general-purpose secret-export/menu browsing endpoint exists. The controller client enforces the configured exact HTTPS origin, TLS verification, no redirects or inherited proxy/debug overrides, bounded request/response/retry budgets and redacted failures. Secret values stay out of spawn arguments/IPC, ordinary application configuration, database payloads and console output by design; tests do not certify real endpoint behavior.

## Source configuration and commands

Create a protected JSON source configuration outside Git. This is the version-2 shape; the absolute paths/origin and visibility fingerprint must be installation-approved values. Coverage may be omitted for unqualified collection/preview, never to force promotion.

```json
{
  "version": 2,
  "source_id": "unms-main",
  "origin": "https://controller.example",
  "visibility": "reviewed-token-visibility-fingerprint",
  "bindings_path": "C:/OrbitFlow-private/secret-bindings.toml",
  "binding": "unms"
}
```

On Ubuntu use an approved absolute Linux `bindings_path`, not the Windows example. The CLI does not enroll credentials. Legacy helper collection configurations receive `migration-required`; no helper/enrollment import occurs. Existing legacy source metadata can still be validated for offline promotion, but all usual source/coverage/schema checks remain. Migrate by configuring a new product-owned connection and source file; do not copy DPAPI material or expose existing values.

Use the relevant environment's Python executable in place of `python` below. These illustrative commands are not permission to contact a controller or modify production:

```text
python -m orbitflow.integrations.unms.cli collect --config SOURCE.json --stage-root PRIVATE_STAGE_ROOT --retain-stage
python -m orbitflow.integrations.unms.cli preview --stage ABSOLUTE_STAGE_PATH
python -m orbitflow.integrations.unms.cli promote --config SOURCE.json --stage ABSOLUTE_STAGE_PATH --database DISPOSABLE_APPLICATION.db
python -m orbitflow.integrations.unms.cli query --database DISPOSABLE_APPLICATION.db --source unms-main --kind devices --limit 100 --offset 0 --format json
```

`collect` independently enumerates sites, devices, interfaces for every device and links, then compares two passes with one bounded retry. It does not update the application DB. Child startup is bounded to at most 60 seconds, with existing request/run/memory limits and verified termination/reaping. Only validated platform session references are passed to Linux children; tokens and arbitrary environment overrides are not. Collection preserves empty sites, offline/unlinked devices and unused interfaces. Genuine null/unknown values remain distinct from invalid identities.

With `--retain-stage`, output includes the producer's stage path and a 24-hour retention-limit value. That value is a limit for operator-managed retention, not a running purge daemon. Without retention, the owned temporary producer is cleaned after output. `--expected-head` binds a collection to the expected prior source head; omit only for the intended initial-head semantics. Do not replay stale generations by editing retained files.

`preview` returns run/source IDs, digest and validation summary from a retained sealed stage, without opening/initializing/migrating the application DB. `promote` separately checks trusted source identity, unchanged reviewed coverage and sealed-stage eligibility; it never upgrades schema as a side effect. Initialize the application schema through the existing explicit administration procedure, with services stopped and a verified backup/restore path, before disposable promotion testing. The additive inventory migration is `0026_unms_inventory`; downgrade requires an operator-validated backup restore to a new path.

Qualified promotion atomically switches normalized controller-scoped generations with CAS/idempotency/audit/receipt checks. Prior physical observations and manually maintained fields are separate and preserved. Eligible disappeared source records are retained with exactly **No longer Available in UNMS**, separate from online/offline health. Same-key reappearance restores presence/history; changed IDs/names are not guessed identity continuity. Successful CLI promotion removes only the verified matching producer directory after durable receipt.

`query` uses read-only SQLite and a pinned read transaction; it never creates/migrates a missing DB. Kinds: `sites`, `devices`, `interfaces`, `links`, `run-summary`. Options include bounded `--limit`/`--offset`, `--site`, `--device` and `--format json|csv`. Empty/offline/unlinked/unused/absent inventory is retained instead of inner-joined away. Link rows include endpoint names/types/descriptions, oriented classifications and address provenance. CSV embeds nested structured fields as JSON; it is not the historical flattened Excel export.

## Structural, classification and completeness safeguards

Structural comparison is a pure view excluding exactly device `overview.status`, interface `status`, link `state` and site `identification.updated`, including corresponding embedded endpoint records. Other collected identity, hierarchy, assignment, category/type, description/name, address, endpoint, link type/origin and controller-version fields remain structural. The sealed inventory retains the selected second-pass observations, not the stripped comparison view.

Existing-but-contradictory non-null endpoint-site or embedded-device-site IDs relative to the enumerated authoritative device site yield `wrong-parent-link-site` and block promotion. Broken references are separate errors; genuine null/absent authority remains unknown. Rejection preserves prior generations, source head, manual data and audit.

Classification follows endpoint-relative v1.2.0 conventions; category, ULK/DLK direction, physical/logical layer and health stay distinct. REC/OLT overrides, loop distinctions and bounded-traversal uncertainty must not be turned into fabricated forwarding evidence. Management `ipAddress`, alternate `ipAddressList` and interface addresses retain separate provenance. Observed controller version/API shapes are version-specific evidence, not a universal schema guarantee.

Promotion/absence marking requires independent coverage evidence bound to controller origin/version, visibility, filtering/pagination, interface families, adapter version and exact expected source keys. Copying observed keys to satisfy the gate is not independent evidence. Matching passes/counts do not certify hidden inventory or an atomic controller snapshot. There is no force bypass: unqualified collection permits preview only.

## Errors, recovery and validation

Administrative failures use fixed/sanitized codes and nonzero exits, without raw backend/HTTP bodies or credential-bearing tracebacks. Missing optional dependencies, missing/ambiguous bindings, unavailable/locked stores and invalid session references require fixing the named prerequisite, not enabling a plaintext fallback. Preserve the last accepted database generation on collection/validation/promotion failure. Review retained run/receipt evidence before retrying an uncertain outcome; do not rewrite digests or delete a previous good database.

Credential-free focused tests can be selected with `python -m pytest tests -k 'unms or secrets or environment or menu or console' -q -rs`; complete `python -m pytest -q -rs` includes required scale tests. Use explicit worktree imports, isolated dependencies and fresh disposable basetemp/report paths. Platform skips must be inventoried, not counted as passes. Native secure-store tests touch only newly owned nonconfidential test sentinels and verify removal; real enrollment/vault/UNMS access remains a separately authorized operator action.

The corrected pre-documentation snapshot has independently observed Windows affected results of 365 passed/6 capability skips and Ubuntu-container results of 369 passed/2 Windows-only skips, zero failures/errors. The container uses real SecretService, native POSIX privacy checks and a real spawned offline lifecycle with fake provider/HTTP data; it has no host mounts or test-time external network. These are scoped observations, not final integrated/full-suite or production acceptance. See [integration boundaries](../integrations/unms-sync.md), [console guide](interactive-operations-console.md) and [backend administration](backend-administration.md).
