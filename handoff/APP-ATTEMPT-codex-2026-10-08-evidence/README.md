# Application Attempt proposal evidence

Scope and limitations: [handoff](../HANDOFF-codex-application-attempt-2026-10-08.md).
Current acceptance evidence is `mutants-final/run.json`, with exact source
hashes, green core race baseline and 23 semantic overlay failures. `mutants/`
is the earlier unaccepted runner result; it must not be used as acceptance.

Repeat from the repository root, using a **new** output directory:

```sh
GOCACHE=/tmp/diplom-resume-go-cache python3 \
  handoff/APP-ATTEMPT-codex-2026-10-08-evidence/run-mutants.py \
  --output /tmp/aprime-application-mutants-new
GOCACHE=/tmp/diplom-resume-go-cache go build -buildvcs=false ./...
GOCACHE=/tmp/diplom-resume-go-cache go vet -buildvcs=false ./...
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 ./...
gofmt -l internal/aprime/application
```

The full suite includes legacy local `httptest` servers and needs permission to
listen on loopback; the sandbox failure and successful external rerun are both
preserved. B08 tags/live stands are not exercised by these commands. All model
store identities, claim data and proof refs are test assertions, not real trust.

`before-gate.txt` is the deliberate red test before the Operation gate was added;
`after-gate-race.txt` precedes the additional coherent foreign-effect fixture.
The final baseline, full race and manifest apply to the complete current sources.
