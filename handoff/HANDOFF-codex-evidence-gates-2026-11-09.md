# Evidence gate corrections — 9 November 2026

Owner request: reproduce and fix the three P2 findings from the supplied evidence
review, alone with self-review and local commits. General/independent acceptance
remains deferred. Baseline: `d073571e165421f0a25d2ad96ea67b713320627c`.

| Finding | Change | Observed test | Status |
|---|---|---|---|
| Cleanup false still prints PASS/exits 0 | `51a6a18c`: all 17 current live runners propagate mandatory failure through their entry point | Actual delivery main with fixture Lab; all runner footers/entries, positive and negative cases | FIXED / TESTED orchestration |
| Rehashed Go log with FAIL accepted | `382a1b06`: new current delivery checker, Git-pinned historical assertions plus strict raw Go lifecycles and separate named RED policy | Original packet accepted; four tampered copies fail new policy after being accepted by old policy; 18 regression methods pass | FIXED / TESTED saved consistency |
| Current source inventory omits inputs | `71b0a868`: cmd, root Go/module/workspace files, complete declared source/test trees including arbitrary assets; drift sampled after every command | 14 fixture input types, add/delete, restoration between commands, output placement and bytecode controls | FIXED / TESTED orchestration |

Current commands:

```sh
python3 -I -B scripts/test-evidence-gates.py -v
python3 -I -B scripts/test-delivery-evidence.py -v
python3 -I -B scripts/check-delivery-evidence.py
```

The first two contain 12 and 18 methods respectively. Before fixes, cleanup had
86 semantic assertion failures, packet-copy probes had four, inventory had 24.
An additional export replay at fixed revisions ran the same 12 runner/inventory
methods GREEN (`71b0a868`) → RED (`d073571e`, 110 assertion failures, no setup
errors) → restored GREEN (`71b0a868`). This sequence concerns the new policy
regressions; older domain mutation runners were not rewritten here.

The supplied reviewer's inventory reproducer now observes 22/22 cmd files and
root go.sum pinned, and `sources_unchanged=false` after mutation. Its cleanup
probe sees main return 1 and no PASS. Its wrapper itself ignores main's return
and exits 0; our regression also executes the actual runner entry point and
checks process exit 1. This was a fixture cleanup failure, not a real Docker leak.

Use `scripts/check-delivery-evidence.py` for current delivery-packet acceptance.
The verifier inside the 8 November packet intentionally remains historical and
still has its old weakness when directly invoked. The new checker verifies its
bytes against `d073571e`, retains the original assertions with optimization
disabled and checks seven green Go streams plus their named RED controls. It
rejects replacement verifier code before executing it. Hash consistency is not
proof of execution or log authenticity.

Evidence is in `EVIDENCE-GATES-codex-2026-11-09-evidence/`: source snapshots,
original reproducers' output, RED/GREEN stderr, export replay and self-review.
The first two export attempts lacked necessary fixture context (Git metadata
and SQL import inputs). They are preserved as rejected setup attempts, not RED
detections. The successful replay exported conformance/scripts/sql and supplied
read-only Git metadata; semantic assertions do not rely on that metadata.

Self-review checked Python syntax, diff whitespace, exact current source pins,
the 17-runner AST scope and no Go changes. Git comparison shows no changes to
27,712 tracked files across 128 pre-existing evidence directories. Seventy
unversioned files in those directories have no baseline Git bytes for comparison;
they were not edited or promoted to recovered historical evidence.

No fresh Go race, Docker/kind/PostgreSQL/KMS or full historical gate was run for
these Python/orchestration fixes. The known missing historical revision remains
BLOCKED / NOT REPRODUCED. Source hashing samples command boundaries; it is not an
immutable checkout, does not detect changes restored within one command, and
does not pin external tools/module caches/ambient configuration. There is no
claim of independent architecture acceptance or complete mutation coverage.

Next owner-requested work: `security/DEVELOPER-TASK-2026-11-09.md` (external review
directory), starting with k3s administrative kubeconfig and Jenkins capabilities.
