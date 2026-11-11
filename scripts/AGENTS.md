# Scripts Context

This directory contains A′ source gates, disposable stand runners and isolated CI helpers.

It also contains Python 3.12+ A′ gates. `check-aprime.py` checks current Go
sources and delegates to `check-historical-evidence.py` for revision-pinned
stored protocol evidence. `test-historical-evidence.py` tests that verifier's
integrity policy. These scripts never rewrite old packets or claim a fresh
runtime/independent review from stored logs. Docker is used only by the existing
owned runners when `--live-postgres` is supplied to the current gate.

The `current-aprime-v2` source inventory includes `cmd/`, root Go files and
module/workspace manifests, and every file in the declared source/test trees
(including JSON, schemas, digests and extensionless assets). Git internals and
generated Python bytecode are excluded. Reports must be outside those trees.
Each command records observed drift; restoration by a later command cannot
erase it. This is boundary sampling, not an immutable checkout or proof against
changes made and restored entirely inside one command.

Use `python3 -I -B scripts/check-delivery-evidence.py` for current acceptance of
the preserved 8 November delivery packet. It exports the packet from Git and
checks raw Go failures and lifecycles alongside the historical verifier. The verifier and manifest inside
the old packet remain historical; do not edit or rehash them to add this policy.
`test-evidence-gates.py` and `test-delivery-evidence.py` test these policies on
disposable fixtures/copies; they do not constitute fresh Go/Docker/KMS runs.

## Runtime helpers

- The B08 stand scripts use owned disposable Kubernetes instances for the
  optional conformance profiles.
- `ci-isolated-build.sh` builds the public `aprime-verify` executable in the
  registered disposable build agent with its prepared source and module cache.
- `ci-observer-config.py` creates the scoped observer client from a short-lived
  TokenRequest and explicit public HTTPS/CA. Its output belongs to the separate
  trusted observer.

## Change Guidance

- Keep scripts POSIX-adjacent Bash with `set -euo pipefail`.
- Keep usage text current when adding flags or environment variables.
- Be careful with cleanup paths and Kubernetes resource names; many callers use these scripts from Jenkins.
- Quote variables that may contain paths, service names, or comma-separated option values.
