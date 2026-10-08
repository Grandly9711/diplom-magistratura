# Read-only review evidence

08.10.2026, Codex. Reviewed source `admission_test.go` SHA-256:
`dfe7e932803249c5cbe734ed864f91ca9dd1fb3090e3e83f8cd49162d8d12ecc`.
All eight b08ext Go files and the stand script stayed unchanged during review.
Findings and suggested fixes are in `../REVIEW-codex-b08-admission-2026-10-08.md`.

`live-final/baseline.txt`: unmodified six-case admission suite, 6/6 PASS.
`live-final/author-*.txt`: all six peer mutants killed semantically.
`live-final/a09-malformed-kind.txt`: unrelated real HTTP 400 responses pass A-09.
`live-final/a01-retained-replicas.txt`: incorrect K13 migration passes A-01.
For every overlay there is a `.diff`; temporary Go replacements were removed
by Python TemporaryDirectory, with no changes to peer source files.
`live-final/run.json` records exact commands, exits and source stability.
Runner exit 0 means the review ran successfully; the two green adversarial
cases are findings, not acceptance of the peer slice.

`live/` retains the initial infrastructure failure: /version connection refused
after a background proxy exited with its exec session. It exercised no admission.
The proxy was restarted in a persistent PTY for the successful review, then stopped.
The disposable kind node and stand directory were deleted; k3s was not used.
Only the non-secret stand manifest is preserved, never kubeconfig or certificates.

To reproduce, first create a new stand with an unused proxy port:

```sh
B08_BIN_DIR=/home/user/.local/aprime-b08-bin \
  B08_STAND_DIR=/tmp/aprime-admission-new-stand B08_PROXY_PORT=18012 \
  bash scripts/b08-kind-stand.sh up
```

The proxy must remain running. In an execution environment that terminates
background children, keep it in a separate foreground session with this
stand's explicit kubeconfig and the same port. Then run:

```sh
GOCACHE=/tmp/diplom-resume-go-cache APRIME_B08_DISPOSABLE=true \
  python3 handoff/REVIEW-codex-b08-admission-2026-10-08-evidence/run-review.py \
  --endpoint http://127.0.0.1:18012 --output /tmp/aprime-admission-new-review
```

Output must not already exist. After reviewing the logs, stop that proxy session
and remove only the stand just created:

```sh
B08_BIN_DIR=/home/user/.local/aprime-b08-bin \
  B08_STAND_DIR=/tmp/aprime-admission-new-stand \
  bash scripts/b08-kind-stand.sh down --purge
```

Loopback/Docker access requires execution outside the filesystem/network sandbox.
The test environment is fixed at kind/Kubernetes v1.37.0 with the pinned image
from `stand-manifest.txt`; no supported-version matrix or production A′ proof
is inferred from these results.
