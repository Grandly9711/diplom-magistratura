#!/usr/bin/env bash
# Claude's independent rerun of the Codex runners for RP-03 (15.10.2026).
# Run from the repository root; output directories must not exist.
export PATH="$PATH:/usr/local/go/bin" GOCACHE="${GOCACHE:-/tmp/diplom-go-cache}"
E="$(dirname "$0")"
for pair in \
  rp03:handoff/RP03-expired-key-codex-2026-10-14-evidence/run-mutants.py \
  n04:handoff/N04-expired-read-codex-2026-10-14-evidence/run-mutants.py \
  n05:handoff/N05-cache-control-codex-2026-10-14-evidence/run-mutants.py \
  rp01:handoff/RP01-journal-gates-codex-2026-10-14-evidence/run-mutants.py \
  replay:handoff/AP02-event-replay-codex-2026-10-14-evidence/run-mutants.py \
  store-contract:handoff/AP-FIX-codex-2026-10-09-evidence/run-mutants.py \
  commit-recovery:handoff/STORE-RECOVERY-codex-2026-10-08-evidence/run-mutants.py \
  query-recovery:handoff/STORE-QUERY-codex-2026-10-09-evidence/run-mutants.py; do
  name="${pair%%:*}"; runner="${pair#*:}"
  python3 -I -B "$runner" --output "$E/rerun-$name" > "$E/rerun-$name.out" 2>&1
  echo "exit=$?" >> "$E/rerun-$name.out"
done
echo done > "$E/rerun.done"
