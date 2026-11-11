---
name: implement-a-prime
description: Implement the A′ diploma/product codebase, from the surviving Jenkins CLI baseline through guarded Kubernetes delivery, independent ObservationWitness, PostgreSQL invariants, DSSE outcome attestation, Argo CD GitOps, formal model, and Recovery Advisor experiment. Use for an implementation milestone, architectural decision, test, migration, or code documentation in this project.
---

# Implement A′

Use the owner's current ADRs and repository as authority. The references here are a compact working map, not a replacement for the actual contract or a claim of implementation.

## Start every milestone

1. Read `AGENT-CONTEXT.md`, `ADR.md`, `ADR-2026-09-29-GITOPS-SCALE.md`, `ADR-2026-09-29-ATTESTATION-INTEROP.md`, and the current task handoff if available. If an essential file is unavailable, say which contract is missing before changing its trust boundary.
2. Inspect `AGENTS.md` at each relevant directory, working tree, diff, tools, and test logs. Distinguish **AS-IS**, **TARGET**, **TESTED**, and **FUTURE**. The 13 September SQL v1 and former Git history are lost; the 12 September snapshot is historical input, not a substitute.
3. Choose one vertical slice with a falsifiable acceptance criterion and negative case. Reproduce an existing failing test before fixing it. For a new invariant, make a meaningful test fail when the rule is removed, then implement and rerun.
4. Keep the scope of this change small. Record commands, exit codes, version/cluster/database under test, and precise limitations. Never report a design diagram, fake Kubernetes API, SQL fixture, or happy path as proof of a live end-to-end property.

## Boundaries and roles

Implementation and Astra are peer technical leads. Each may implement a clearly owned slice. Review the other's diff and propose specific changes **without editing the other's owned files as part of review**. The owner of that slice applies accepted fixes; the reviewer reproduces and verifies. Exchange a short handoff: commit/diff, scope, test evidence, open risks. Do not accept or reject a security finding solely on an agent's authority. Use `review-a-prime` for peer review.

Give Copilot only bounded mechanical work: inventories, fixtures, documentation synchronization, scaffolding from an approved schema, dead-code cleanup. Review its full diff, especially defaults and failure branches, before integration. Use `prepare-a-prime-routine` for assignments. Never route policy, cryptography, SQL privileges, state transitions, target ownership, cluster mutation, or release authorization decisions to Copilot.

Do not assume other agents are connected or running. Hand off files or precise tasks when that channel exists. Avoid concurrent edits of a security-sensitive file.

## Core implementation order

1. Finish M0.2 in the surviving CLI: reproduce the red test, remove both executable `update-context` paths, pass explicit context/target, verify exact scope before effect, retain an explicitly labeled legacy demo. Get a full green Go run and create a **new** baseline, not recovered history.
2. Decide `SecureWorkload` contract, field ownership, release authority, retention/decommission policy, and scoped lease/epoch/CAS before freezing a reconstructed SQL base. Read [GitOps and scale](references/gitops-scale.md).
3. Build asynchronous intent, immutable plan/Effect/Attempt, Guard/PEP, write-ahead `may_have_been_sent`, independent ObservationWitness, verdict-specific finalization, and signed outcome. Read [Trust and state](references/trust-state.md). Keep adapters behind domain/application ports.
4. Add model checking, recovery experiment, and a reproducible journal episode. Read [Research and validation](references/research-validation.md). Deliver a trained Advisor as a thesis result while preserving safe runtime fallback.
5. Prove one GitOps path with envtest and kind plus real Argo CD. Claim production scaling only after the separate two-replica and failure gates. Optional `cilium/ebpf` remains observational; `go-libp2p` needs its own accepted experiment.

## Entity documentation

Describe each new public entity, protocol entry point, adapter, schema object, and test fixture by its **purpose, invocation/lifecycle, data/authority boundary, and failure result**, like the owner's `DishkaPlugin` module example. Document surprising invariants at the code that enforces them; do not repeat type names or write unproved guarantees. Follow [Entity comments](references/entity-comments.md) for Go, Python, SQL, CRD, and model examples.

## End each slice

Provide changed paths, exact observed commands/results, a brief threat or failure check, status of each relevant invariant (`implemented/tested/open`), and one next safe task. A test blocked by missing Go/PostgreSQL/kind is **not run**, never green. Do not conflate a database `valid` assertion with a cryptographic verification.
