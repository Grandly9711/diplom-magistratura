#!/usr/bin/env bash
# Runs slice 2 on its own kind stand, then Codex's admission recheck on another,
# detached from any terminal session; each step writes into a new directory.
cd /home/user/code/university/magistr/diplom
E=handoff/B08-admission-2-evidence-claude-2026-10-09
python3 -I -B $E/run-admission2.py --bin-dir $HOME/.local/aprime-b08-bin --output $E/kind > $E/kind.runner.stdout 2>&1
echo "runner exit=$?" >> $E/kind.runner.stdout
python3 -I -B handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output $E/admission-recheck > $E/admission-recheck.stdout 2>&1
echo "runner exit=$?" >> $E/admission-recheck.stdout
