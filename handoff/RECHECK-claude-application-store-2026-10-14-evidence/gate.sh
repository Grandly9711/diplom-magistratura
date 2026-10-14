#!/usr/bin/env bash
# Repository gate for Claude's 14.10 recheck of the Codex AP-01/AP-02 response and query recovery.
# Run from the repository root; writes gate.txt next to this script.
export PATH="$PATH:/usr/local/go/bin" GOCACHE="${GOCACHE:-/tmp/diplom-go-cache}"
log="$(dirname "$0")/gate.txt"
printf 'HEAD %s; %s\n' "$(git rev-parse HEAD)" "$(go version)" > "$log"
step() {
  printf '$ %s\n' "$*" >> "$log"
  "$@" >> "$log" 2>&1
  printf 'exit=%s\n' "$?" >> "$log"
}
printf '$ git status --short\n%s\n' "$(git status --short)" >> "$log"
step go build -buildvcs=false ./...
step go vet -buildvcs=false ./...
step go vet -buildvcs=false -tags b08 ./...
step go test -buildvcs=false -count=1 ./...
step go test -buildvcs=false -race -count=1 ./internal/aprime/... ./conformance/attemptstore
step gofmt -l .
step git diff --check
