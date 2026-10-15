#!/usr/bin/env bash
# Repository gate for Claude's B08 admission slice 8 (A-16). Run from the
# repository root; writes gate.txt next to this script.
export PATH="$PATH:/usr/local/go/bin" GOCACHE="${GOCACHE:-/tmp/diplom-go-cache}"
log="$(dirname "$0")/gate.txt"
printf 'HEAD %s; %s\n' "$(git rev-parse HEAD)" "$(go version)" > "$log"
step() {
  printf '$ %s\n' "$*" >> "$log"
  "$@" >> "$log" 2>&1
  printf 'exit=%s\n' "$?" >> "$log"
}
printf '$ git status --short\n%s\n' "$(git status --short)" >> "$log"
step sha256sum conformance/b08ext/admission_test.go conformance/b08ext/api_test.go scripts/b08-kind-stand.sh scripts/test-b08-kind-stand.sh
step go build -buildvcs=false ./...
step go vet -buildvcs=false ./...
step go vet -buildvcs=false -tags b08 ./...
step go test -buildvcs=false -count=1 ./...
step go test -buildvcs=false -tags b08 -race -count=1 ./conformance/b08ext
step bash scripts/test-b08-kind-stand.sh
step gofmt -l .
step git diff --check
step python3 -I -B handoff/B08-admission-8-evidence-claude-2026-10-16/anchors8.py fe0eb1e
