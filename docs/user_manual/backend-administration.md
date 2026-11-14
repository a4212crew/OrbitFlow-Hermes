# Backend foundation administration (Issue #170, unreleased)

The backend is incomplete and must remain on the same Issue/branch/PR for further
implementation. It is not ready for operational deployment. This administration
entry point performs local database/account work, not network configuration.
It is excluded from the interactive network console under the owner's explicit
backend-only/no-GUI scope.

Activate the existing project virtual environment and set the worktree source path:

```bash
source .venv/bin/activate
export PYTHONPATH="$PWD/src"
python -m orbitflow.backend initialize
python -m orbitflow.backend bootstrap --username admin
```

Initialization creates an empty Alembic-managed database at
`data/application/orbitflow.db`; it does not import JSON inventory or old runs.
Bootstrap reads and confirms a hidden 12–1024-character password; it only works
before the first account exists. Do not supply a password as a command argument.

The optional global `--database PATH` must precede the subcommand. Available
subcommands are `initialize`, `bootstrap --username NAME`,
`serve [--host 127.0.0.1] [--port 8000]` and `openapi --output PATH`. Serving uses
one worker and secure cookies, requires an operator-controlled TLS reverse proxy
for authentication, and does not trust forwarded client headers. Admin workbook upsert and durable inventory-job queue endpoints exist. An explicit Linux `worker` command, readiness gate and durable SSE replay now exist;
configuration HTTP endpoints and complete deployment hardening remain unfinished;
serving alone does not execute queued jobs. See the linked API guide for the
managed-worker command, systemd example, evidence counts, SSE replay and limitations.

See the [foundation operator/API guide](../operations/api/backend-foundation.md)
for Linux/Windows new-host installation commands (owner validation pending), exact
HTTP routes, errors, side effects, logs and limitations. The [development tracker](../architecture/backend-development-tracker.md)
is authoritative for remaining work. No production credentials, device operations,
Windows install or Teleport validation were used to test this checkpoint.
