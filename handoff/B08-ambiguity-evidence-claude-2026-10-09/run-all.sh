#!/usr/bin/env bash
# Runs kind, bare and the admission recheck one after another, detached from
# any terminal session; each step writes into its own new directory.
cd /home/user/code/university/magistr/diplom
E=handoff/B08-ambiguity-evidence-claude-2026-10-09
python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py --stand kind --bin-dir $HOME/.local/aprime-b08-bin --output $E/kind > $E/kind.runner.stdout 2>&1
echo "runner exit=$?" >> $E/kind.runner.stdout
python3 -I handoff/B08-ambiguity-evidence-claude-2026-10-08/run-ambiguity.py --stand bare --bin-dir $HOME/.local/aprime-b08-envtest/k8s/1.37.0-linux-amd64 --output $E/bare > $E/bare.runner.stdout 2>&1
echo "runner exit=$?" >> $E/bare.runner.stdout
python3 -I handoff/RECHECK-codex-b08-admission-al01-al02-2026-10-08-evidence/run-recheck.py --output $E/admission-recheck > $E/admission-recheck.stdout 2>&1
echo "runner exit=$?" >> $E/admission-recheck.stdout
