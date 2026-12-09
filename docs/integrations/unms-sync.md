# UNMS integration and product-owned credentials

ORBITFLOW-HERMES-T005-P01 r2 keeps the same feature branch and draft PR #4. The [canonical administrator guide](../user_manual/unms-sync.md) owns exact setup, command/config contracts, recovery and validation limits. This is on-demand local/SSH operation, not a web/scheduled/Teleport-worker integration or production release.

## Reusable modules

- `secrets.__init__`: exact selector, opaque value, registration and fixed public error-code contracts.
- `secrets.config`: protected, bounded version-1 nonsecret connection/binding TOML, separate from the closed Teleport profile; validated serialization, temporary file/fsync/atomic replacement.
- `secrets.bootstrap`: explicitly selected current-user Windows Credential Manager or Linux SecretService, with no plaintext/discovery/unlock fallback.
- `secrets.administration` / `console`: local connection metadata, hidden enrollment, versioned replacement/recovery, literal binding, masked status, confirmed supervised read-only probe and separately confirmed local removals. No remote vault mutation.
- `secrets.bitwarden`: optional SDK, per-retrieval client/no disk-state file, identifier-only name lookup or direct UUID get, membership/value validation and sanitized failures.
- `secrets.factory`: currently supports the registered UNMS binding; constructs native store/provider in the supervised child. Generic contracts remain reusable without granting arbitrary vault access.
- `integrations.unms.client` / `collector`: exact-origin HTTPS GET transport and independent inventory passes, startup/request/run/memory containment, fixed status IPC and reaped child. No raw secret in arguments/IPC.
- `privacy` / `staging` / `validation`: native qualified paths, owned SQLite generation, sealing, coverage/reference/structural gates. No force-completeness switch.
- `classification`: pure endpoint-oriented v1.2.0 rules with explicit unknowns and separate direction/category/layer/health.
- `sync` / additive migration `0026_unms_inventory`: normalized source generations/history/manual associations, atomic CAS/idempotency/audit/receipt/head change in the existing application DB; physical identity remains distinct.
- `queries` / `cli`: bounded JSON/CSV collect/preview/promote/query; offline branches do not retrieve credentials, and read-only branches never initialize/migrate a missing DB.

## Security and compatibility

The runtime no longer invokes Hermes's helper, bws.exe or DPAPI enrollment. The historical `secrets.windows` adapter remains for legacy/test compatibility, not the new collection factory. Old helper collection configuration fails with migration-required; it is never silently imported. Optional dependency installation is declared in requirements-secrets.txt and requirements-unms.txt, not copied vendor artifacts.

An installation-scoped reference is not an OS-user isolation boundary or an upstream vault permission boundary. Users enroll authorized machine-account tokens, not master passwords. Metadata is nonsecret but protected; native token storage is per OS identity. Replacement uses new versions and retained references, not a distributed transaction. Interruption after metadata commit retains the selected version; unknown commit state retains the new owned version for explicit recovery. No automatic remote revocation or prior-version deletion.

Linux requires a validated same-user local D-Bus/SecretService session. SDK startup/retrieval is owned by the supervised child and bounded to at most 60 seconds. The collector forwards only validated platform session references; no token/proxy/debug overrides. No service/bootstrap/host-ACL provisioning is performed by the feature.

## Inventory invariants and evidence

The pure structural view excludes only device overview.status, interface status, link state and site identification.updated, including nested endpoint projections. Sealed second-pass observations stay intact. Contradictory non-null endpoint/device-site identities block promotion; genuine null authority remains unknown. Qualified disappearance uses exactly **No longer Available in UNMS**, with reappearance/history/manual data preserved. Two matching passes do not prove exhaustive visibility or an atomic controller snapshot.

Windows affected tests and Ubuntu 26.10 Docker userland tests are separate evidence. Container-native SecretService and POSIX spawned lifecycle results do not certify a native Ubuntu kernel/desktop/service deployment. Windows private-path lifecycle remains unqualified on the shared scratch root; no host ACLs were changed or privacy checks mocked to turn that skip green. Real SDK authentication/vault/UNMS completeness and production readiness remain NOT VERIFIED. Final exact-build acceptance belongs to the execution evidence, not this architecture description.
