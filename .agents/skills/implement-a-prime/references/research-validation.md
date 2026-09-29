# Thesis experiment and validation

## Formal properties

- Model Operation/Effect/Attempt, uncertainty after `may_have_been_sent`, independent evidence, trust/epoch change, arbitrary untrusted Advisor proposal, and exact target ownership in TLA+.
- Check `NoBlindRedispatch` and relevant isolation/safety properties. Run an intentionally weakened mutant that produces a recorded counterexample. Explain the model's abstraction boundary and compare each modeled transition to code and SQL tests. A model-only pass is not runtime proof.

## Advisor experiment

- Train and evaluate a Recovery Advisor as a mandatory thesis output. Its entire proposed action space is `ObserveAfter(delta, observationProfile)` or `ABSTAIN`; it cannot reconcile, retry, mutate, abort, replan or switch transport. Guard masks candidates and rechecks the exact selected action; RulesPolicy fallback handles abstention/unavailability safely.
- Pre-register the main comparison Learned versus TunedRules, with Learned+Abstain and justified baselines. Partition episodes by environment/time to prevent leakage. Record seeds, versions, data provenance, contact budgets, rejection/UNKNOWN handling, metrics, confidence intervals and a reproducible journal episode.
- Do not claim “rules without manual tuning” from a single site. That transfer claim requires tuning both on A and evaluating on B unchanged. A negative H2 result is a valid thesis result; report it honestly.

## Transport and optional probes

- Transport profile is chosen by the user and bound to authorization; no hidden fallback. `direct_mtls` and one Tor profile are thesis targets; I2P is interface demonstration. `go-libp2p` is OUT until a hypothesis and ADR justify it. Peer identity is not deployment authorization.
- After one complete journal-recoverable episode, `github.com/cilium/ebpf` may provide optional Linux observations. A sensor outage or event loss yields unknown/unavailable, never success, NO_EFFECT or Witness proof. Baseline must work with sensor disabled. Measure incremental value and overhead before inclusion.

## Evidence for a gate

Preserve test command, environment/version, exit code, and meaningful assertion. Use real PostgreSQL for migration/grant/concurrency checks, Go verifier vectors and malicious substitutions, Kubernetes API conformance for conditional SSA, envtest for operator mapping and kind+Argo e2e for GitOps. A fake cluster is useful for isolated logic, not a production claim. Mark each gate `passed`, `failed`, `not run`, or `blocked`.
