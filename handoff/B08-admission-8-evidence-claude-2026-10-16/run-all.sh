#!/usr/bin/env bash
# Runs slice 8 on its own kind stand with audit, detached from any terminal
# session; the runner writes into a new directory. Go is not on PATH in
# non-interactive zsh.
cd /home/user/code/university/magistr/diplom
export PATH="$PATH:/usr/local/go/bin" GOCACHE="${GOCACHE:-/tmp/diplom-go-cache}"
E=handoff/B08-admission-8-evidence-claude-2026-10-16
python3 -I -B $E/run-admission8.py --bin-dir $HOME/.local/aprime-b08-bin --output $E/kind > $E/kind.runner.stdout 2>&1
echo "runner exit=$?" >> $E/kind.runner.stdout
