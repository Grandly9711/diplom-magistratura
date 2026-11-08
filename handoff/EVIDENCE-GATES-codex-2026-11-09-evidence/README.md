# Gate policy correction evidence

Source revision: `71b0a868504439f98899b06e8b08a08c52472b9c`.
Baseline: `d073571e165421f0a25d2ad96ea67b713320627c`.
Author and self-review: one Codex; no independent/general audit or fresh live lab.
See [handoff](../HANDOFF-codex-evidence-gates-2026-11-09.md) for scope and limits.

`manifest.json` records SHA-256/length consistency and Git source pins. It is not
a signed execution receipt. `commands.json`, `policy-replay.json` and the raw logs
record outcomes, including rejected setup attempts in `export-without-git/` and
`export-without-sql/`; neither is counted as a semantic RED.

Reproduce current policies from the repository root:

```sh
python3 -I -B scripts/test-evidence-gates.py -v
python3 -I -B scripts/test-delivery-evidence.py -v
python3 -I -B scripts/check-delivery-evidence.py
```

For the old packet oracle, run the same packet-copy tests with `--legacy` and
select the five methods shown in `packet-red.stderr`: the original packet passes,
the four malformed-log oracles have assertion failures. They mutate/re-hash only
temporary packet copies. The original saved log has no such appended failure.

To repeat the runner/inventory export sequence, export `conformance`, `scripts`
and `sql` from `71b0a868`, `d073571e`, then `71b0a868` into three separate disposable
trees (`git archive`). In each tree use `scripts/test-evidence-gates.py` from
`71b0a868`, then run it with `RunnerExitTests SourceInventoryTests -v`. Provide
`GIT_DIR` pointing at this repository's read-only metadata and `GIT_WORK_TREE`
pointing at the export, as recorded in `policy-replay.json`. Expected exits are
0/1/0; the RED has 110 assertion failures, no test ERRORs. No Git checkout or
original source needs to be changed. This checks policy orchestration using
fixture command receipts, not actual Go/historical/live executions.
