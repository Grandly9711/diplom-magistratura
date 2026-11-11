---
name: review-a-prime
description: Independently review an A′ diploma/product change by Implementation, Astra, or Copilot, including security invariants, PostgreSQL transitions, Kubernetes ownership, Go cryptography, DSSE attestation, Argo CD, and scientific claims. Use when receiving another agent's diff, reported bug, refactoring opportunity, test result, or milestone acceptance request; produce reproducible read-only findings without silently editing the reviewed slice.
---

# Review A′

Implementation and Astra are peer leads. Review the other's change from its actual diff and test evidence. Do not edit the reviewed owner's files during a review; suggest a small correction or refactor and let the owner apply it. One lead may separately own a different implementation slice. Copilot's routine diffs receive a full lead review every time; a second lead spot-checks failures or security-adjacent changes.

## Review loop

1. Record revision/diff, scope, local instructions, ADR version, and claimed test environment. Read the changed code plus callers, grants and relevant tests. Separate AS-IS and TARGET.
2. Form a falsifiable claim. Find the shortest trace, concrete input or interleaving, exact file/line and the invariant at risk. Run the smallest meaningful test when tooling is available. A hypothetical flaw without a reproducer is a hypothesis, not a verified bug.
3. Try to disprove your own finding: inspect surrounding policy, database constraints, role permissions, startup configuration, and alternate execution paths. Do not accept another agent's report as fact, nor dismiss it by authority.
4. Report each item with severity, evidence, expected/actual result, minimal fix, and a negative test that would detect regression. Mark `confirmed`, `plausible—needs test`, or `not reproduced`; state commands and exit codes.
5. After the owner fixes it, inspect the new diff and run the reproducer again. Reopen if failure persists. Never silently merge a security claim into a general cleanup.

## Focused review maps

- Before a trusted dispatch, inspect exact TargetSpec and ownership, split Observe/MutateOwned credentials, Guard/PEP, epoch, budgets, marker before I/O, and absence of blind retry. See [Adversarial cases](references/adversarial-cases.md).
- For SQL, inspect grants and SECURITY DEFINER search path, append-only rules, `valid` signature-record limitations, concurrent claims, revocation/rotation, and verdict-specific proof. For Go, verify actual Ed25519/DSSE bytes and independent use-site checks. A database fixture never proves Go crypto.
- For GitOps, inspect Argo versus A′ field ownership, CR generation/deduplication, authorization provenance, finalizer/retain, stale status, two-replica race and failover.
- For thesis claims, compare test environment and samples to claims; inspect TLA+ mutant counterexample, Learned versus TunedRules setup, leakage and advisor action space.
- For a refactor, preserve externally observable behavior and denial paths; report potential simplifications with expected impact, without altering the peer's code.

## Output contract

Use this compact format per finding:

`ID | severity | status | file:line@revision | input/interleaving | expected → actual | invariant | reproducer/test | suggested fix`.

End with reviewed scope, tests **observed** (or `not run`), unresolved assumptions, and the next owner. Do not claim zero bugs merely because a review found no counterexample. Review comments are advice until reproduced and resolved; high-severity uncertainty stays open in the handoff.
