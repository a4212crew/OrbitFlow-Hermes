# UNMS inventory integration

ORBITFLOW-HERMES-T005-P01 r1 is implemented in an uncommitted task build; independent acceptance is a separate decision against the exact integrated build, not a claim made by this architecture guide. Live completeness, private live-storage qualification and production readiness are NOT VERIFIED.

The [canonical administrator guide](../user_manual/unms-sync.md) documents the actual commands, flags, dependencies, side effects, errors and current limitations. This first version is a separate local administrative CLI, explicitly excluding interactive-menu, web API/UI, scheduling and Teleport-worker expansion.

## Reusable boundaries

- `orbitflow.secrets`: selector, opaque value, provider protocol and integration registration. `secrets.windows` bridges to administrator-pinned existing Bitwarden helper bytes; it neither enrolls an identity nor creates a general vault-browsing API.
- `orbitflow.integrations.unms.client`: GET-only controller transport, credential parsing, exact HTTPS origin, bounded responses/retries and redacted failures. Current live adapter depends on the existing Windows enrollment; Linux bootstrap is not implemented.
- `collector`: independently enumerates sites/devices/interfaces/links and supervises a child process. No direct device transport or LLM-driven runtime configuration.
- `privacy` / `staging` / `validation`: fail-closed private paths, owned temporary SQLite, sealing and coverage/reference/drift gates. Matching counts do not prove exhaustive visibility.
- `classification`: pure endpoint-oriented v1.2.0 conventions; category, direction, physical/logical layer and health are independent, with unknowns retained.
- `sync` and additive migration `0026_unms_inventory`: controller-scoped normalized generations/history/manual annotations in the existing application DB, separate from physical observed-device identity. Network work occurs outside the writer transaction; CAS, idempotency, audit/receipt and head switch are atomic within the main DB.
- `queries` / `cli`: bounded fixed-query JSON/CSV and explicit collect/preview/promote. Read-only branches never initialize/migrate the DB.

A qualified complete promotion retains disappeared source records with exactly **No longer Available in UNMS**; reappearance restores presence on the same source key without losing history/manual fields. There is no destructive downgrade or force-completeness flag. Production actions are outside pilot approval. Unqualified collections may be previewed, never promoted or used to mark absence.

Synthetic test evidence and code inspection do not prove real helper compatibility, native ACL qualification, a full estate census, hardware behavior or production support. See the guide for qualification and recovery responsibilities.

## Structural comparison and parent integrity

The non-mutating structural projection excludes exactly device `overview.status`, interface `status`, link `state` and site `identification.updated`, including corresponding nested endpoint records. All other currently collected structural fields remain compared. The sealed inventory and its digest retain second-pass observations; neither telemetry exclusions nor two matching passes establish exhaustive visibility or an atomic controller snapshot.

Validation compares explicit endpoint-site and embedded-device-site IDs against the enumerated device's authoritative non-null site. Existing-but-contradictory IDs produce `wrong-parent-link-site` and prevent promotion; missing references remain separate errors. Genuine null/absent authority stays unknown. Rejection preserves prior generations, source head, manual data and audit.
