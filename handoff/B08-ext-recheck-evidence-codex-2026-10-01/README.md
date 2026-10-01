# Independent B08-ext recheck evidence, 01.10.2026

This directory records Codex's independent recheck after Claude's EXT-01/EXT-02
fixes. See [acceptance review](../REVIEW-codex-b08ext-recheck-2026-10-01.md).
It is separate from the evidence of the original findings.

- `revision.txt`, `started-utc.txt`, `go-version.txt`, `manifest.txt`: provenance.
- `source-before.sha256`, `source-after.sha256`: identical reviewed sources,
  including stand scripts and go.mod; paths are relative to the repository root.
- `baseline.txt`: all four live tests with `-race`, 200 Create and 200 Update rounds.
- `sidecar.txt`, `no-preconditions.txt`, `no-enforce.txt`, `late-ssa.txt`: four
  expected behavioral mutant failures. No reviewed oracle was removed.
- `wire-audit.txt`, `wire-match.txt`: first and late K13 A request bodies have
  identical SHA-256 and byte count after serialization; late request is 422,
  replacement B retains protected state and managedFields.
- `overlays/`: complete review copies and Go overlay maps. JSON paths refer to
  the original checkout; adjust paths before use in another checkout.
- `exits.txt`, `up-output.txt`, `status-output.txt`, `down-output.txt`: lifecycle
  and test exit codes. `cleanup-check.txt` is empty because no target port was
  LISTENing after teardown; its exit code is recorded as `ports 0`.
- `artifact-hashes.sha256`: hashes of all other files here, relative to the root.

Exact commands are in `run.sh`. It creates a new disposable bare stand, runs
baseline and mutants sequentially, and tears down using an EXIT trap.
It requires installed envtest binaries and permission to use loopback sockets.
Re-running it replaces this directory's logs; copy it first to preserve this run.

Original sources stayed unchanged. Credentials and kubeconfig are not archived.
This bare v1.37.0 evidence does not close B08/B3 or establish production A′.
