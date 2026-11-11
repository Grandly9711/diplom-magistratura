---
name: prepare-a-prime-routine
description: Prepare and check narrowly scoped Copilot work for the A′ diploma/product repository. Use when delegating inventory, fixtures, documentation, approved-schema scaffolding, safe mechanical refactoring, or other routine tasks to Copilot, and when reviewing its diff before integration. Keep trust, security and scientific decisions with Implementation and Astra.
---

# Prepare A′ routine work

Copilot is a routine contributor; Implementation and Astra remain peer technical leads. Do not assume an external Copilot session exists. Produce a copyable task when direct delegation is unavailable, and review returned code before integration.

## Assign only bounded work

Suitable tasks: inventory `CLI flag → consumer → test`, locate every generated Kubernetes command, reproduce documentation from accepted ADRs with `AS-IS/TARGET/TESTED` labels, prepare golden/negative fixture **data** from a lead-approved schema, add descriptive comments, format code, remove an explicitly listed unused helper, update generated CRD boilerplate from a signed-off contract, or refactor repetitive nonsecurity code without changing behavior.

Never delegate choices or unsupervised edits to Guard/PEP, trust-bundle, signatures/canonicalization, KMS/DSSE, SQL grants or SECURITY DEFINER, transition/NO_EFFECT rules, cluster or target ownership, release authority, capability scoping, transport fallback, or proof of scientific claims. Copilot may draft fixtures for these interfaces after the exact format is approved; a lead checks every fixture against the contract. Keep refactor and behavioral fix in separate diffs.

## Copyable task contract

Provide all of the following before dispatch:

```text
Goal and status: <one routine artifact; AS-IS or TARGET>
Read: <specific files, AGENTS.md, accepted ADR excerpt>
Allowed paths: <short explicit path list>
Forbidden edits: <trust/state/auth/cluster mutation paths>
Inputs: <approved contract, fixture/example, exact baseline revision>
Acceptance: <observable content, tests/formatting, no changed behavior>
Deliver: <diff, changed paths, commands with exit codes, questions and limits>
Stop and ask the lead when the task reveals a policy ambiguity or a failing safety test.
```

For M0.2, examples include the flag/consumer matrix, exact inventory of executable `update-context`, and only **after a lead decides behavior** cleanup of its dead helper plus focused tests. For later phases, use approved CRD/schema field descriptions, SQL test fixture preparation, DSSE golden fixture **data**, journal episode indexing, and reproducibility metadata. Copilot must not claim that fixtures establish cryptographic or production correctness.

## Documentation standard

Require a brief explanation on each public entity, important module and fixture: why it exists, who invokes it and when, what it reads or writes, which authority it has, and what failure or UNKNOWN means. Follow the owner's `DishkaPlugin` example rather than restating the symbol name. Go exported comments begin with the identifier; SQL/CRD descriptions use their native documentation fields. Comments must match code and tests, not future architecture.

## Lead review after each task

1. Inspect **all** changed files and `git diff --check`; ensure paths stay inside allowance and no code bypasses a denial or changes defaults.
2. Re-run affected tests; inspect assertions for actual negative coverage rather than tautologies. Record exit codes and any missing tool. Ask the other lead for a focused spot check whenever a mechanical edit touches a trust-adjacent path.
3. Reject or split a diff that mixes cleanup with policy, terminal states, privileges or transport behavior. The lead owns the correction; Copilot can retry only on another exact routine assignment.
4. In the handoff state the accepted diff, tests, remaining uncertainty, and lead reviewer. Do not call an unreviewed Copilot output complete.
