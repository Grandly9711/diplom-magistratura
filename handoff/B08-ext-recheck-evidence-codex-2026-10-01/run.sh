#!/usr/bin/env bash
# Independent recheck; run from the repository root with installed envtest binaries.
# Overlays refer to this checkout's absolute paths, as recorded in their JSON maps.
set -euo pipefail

RECHECK_EVIDENCE="$PWD/handoff/B08-ext-recheck-evidence-codex-2026-10-01"
RECHECK_STATE_ROOT="$(mktemp -d /tmp/codex-b08ext-recheck.XXXXXX)"
export B08_BIN_DIR="${B08_BIN_DIR:-/tmp/claude-1000/b08/bin/k8s/1.37.0-linux-amd64}"
export B08_STAND_DIR="$RECHECK_STATE_ROOT/stand"
export GOCACHE=/tmp/diplom-go-cache
export APRIME_B08_ENDPOINT=http://127.0.0.1:18001
export APRIME_B08_DISPOSABLE=true
export APRIME_B08_RACE_ROUNDS=200

sources() {
  sha256sum conformance/b08ext/*.go scripts/b08-disposable-stand.sh \
    scripts/test-b08-disposable-stand.sh go.mod
}

cleanup() {
  local result=$? down_result=0 port_result=0
  bash scripts/b08-disposable-stand.sh down --purge > "$RECHECK_EVIDENCE/down-output.txt" 2>&1 || down_result=$?
  printf 'down %s\n' "$down_result" >> "$RECHECK_EVIDENCE/exits.txt"
  awk '$4=="0A" && $2 ~ /:(5CEF|5CF0|674B|4651)$/ {print; occupied=1} END{exit occupied}' \
    /proc/net/tcp /proc/net/tcp6 > "$RECHECK_EVIDENCE/cleanup-check.txt" || port_result=$?
  printf 'ports %s\n' "$port_result" >> "$RECHECK_EVIDENCE/exits.txt"
  if (( down_result != 0 || port_result != 0 )); then result=1; fi
  exit "$result"
}

run_check() {
  local name="$1" expected="$2" actual=0
  shift 2
  "$@" > "$RECHECK_EVIDENCE/$name.txt" 2>&1 || actual=$?
  printf '%s %s\n' "$name" "$actual" >> "$RECHECK_EVIDENCE/exits.txt"
  printf '%s: exit %s (expected %s)\n' "$name" "$actual" "$expected"
  tail -n 5 "$RECHECK_EVIDENCE/$name.txt"
  [[ "$actual" == "$expected" ]]
}

git rev-parse HEAD > "$RECHECK_EVIDENCE/revision.txt"
date -u +%Y-%m-%dT%H:%M:%SZ > "$RECHECK_EVIDENCE/started-utc.txt"
go version > "$RECHECK_EVIDENCE/go-version.txt"
sources > "$RECHECK_EVIDENCE/source-before.sha256"
: > "$RECHECK_EVIDENCE/exits.txt"
trap cleanup EXIT
bash scripts/b08-disposable-stand.sh up > "$RECHECK_EVIDENCE/up-output.txt" 2>&1
cp "$B08_STAND_DIR/manifest.txt" "$RECHECK_EVIDENCE/manifest.txt"
bash scripts/b08-disposable-stand.sh status > "$RECHECK_EVIDENCE/status-output.txt"

run_check baseline 0 go test -race -buildvcs=false -tags b08 -count=1 -v ./conformance/b08ext
export APRIME_B08_RACE_ROUNDS=2
run_check sidecar 1 go test -race -buildvcs=false -tags b08 -count=1 -v \
  -overlay "$RECHECK_EVIDENCE/overlays/sidecar.json" -run '^TestConcurrentK13Update$' ./conformance/b08ext
run_check no-preconditions 1 go test -race -buildvcs=false -tags b08 -count=1 -v \
  -overlay "$RECHECK_EVIDENCE/overlays/no-preconditions.json" -run '^TestConcurrentK13Update$' ./conformance/b08ext
run_check no-enforce 1 go test -race -buildvcs=false -tags b08 -count=1 -v \
  -overlay "$RECHECK_EVIDENCE/overlays/no-enforce.json" -run '^TestPodSecurityRestricted$' ./conformance/b08ext
run_check late-ssa 1 go test -race -buildvcs=false -tags b08 -count=1 -v \
  -overlay "$RECHECK_EVIDENCE/overlays/late-ssa.json" -run '^TestCreateAcrossDeletion$/^late_create_after_replacement$' ./conformance/b08ext
run_check wire-audit 0 go test -race -buildvcs=false -tags b08 -count=1 -v \
  -overlay "$RECHECK_EVIDENCE/overlays/wire-audit.json" -run '^TestCreateAcrossDeletion$/^late_create_after_replacement$' ./conformance/b08ext
awk '
/^REVIEW WIRE:/ {
  n++
  if (n==1) {first_hash=$5; first_size=$6}
  if (n==3) {last_hash=$5; last_size=$6}
}
END {
  if (n!=3 || first_hash!=last_hash || first_size!=last_size) exit 1
  printf "A initial and late K13 request bodies match: %s %s (3 sends: A, B, late A)\n", first_hash, first_size
}' "$RECHECK_EVIDENCE/wire-audit.txt" > "$RECHECK_EVIDENCE/wire-match.txt"
sources > "$RECHECK_EVIDENCE/source-after.sha256"
diff -u "$RECHECK_EVIDENCE/source-before.sha256" "$RECHECK_EVIDENCE/source-after.sha256"
sha256sum --check "$RECHECK_EVIDENCE/source-after.sha256"
