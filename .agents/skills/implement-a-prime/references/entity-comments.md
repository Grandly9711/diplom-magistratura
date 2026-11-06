# Descriptions of written entities

The owner's example explains why `ExampleDishkaPlugin` exists, how Airflow discovers it, which scope it wires, and where providers come from. Apply that **behavioral** standard in this codebase. Keep comments accurate and compact; when the code changes, update the contract and examples together.

## Required shape

For a module/package, public type, important function, SQL procedure/table, CRD field, or TLA+ action, describe where useful:

1. Purpose and invariant, in plain language.
2. Who creates/calls/observes it and when.
3. Input/output, ownership and trust boundary.
4. What happens on ambiguity, absence or failure.

Start exported Go declarations with their exact identifier for Go doc. Do not copy an entire ADR into comments. An ordinary field needs a short description only when its semantics are not obvious; security fields always deserve precise scope. Avoid assertions stronger than the tested implementation.

```go
// ObservationWitness observes one exact Deployment after a possibly sent attempt.
// The Controller issues a challenge, and this component signs an observation bound
// to the target and Attempt with its own key. An unreachable API produces an
// unverifiable observation; it never turns an Executor receipt into success.
type ObservationWitness interface {
    Observe(ctx context.Context, challenge Challenge) (SignedEvidence, error)
}
```

```go
// SubmitIntent accepts an authenticated, exactly scoped desired change and returns
// an Operation ID before dispatch. Repeated requests with the same stable key
// resolve to that Operation; result publication is a separate read path.
func (s *Service) SubmitIntent(ctx context.Context, in Intent) (OperationID, error) { /* ... */ }
```

For SQL, add `COMMENT ON TABLE/FUNCTION` and a compact concurrency/privilege note near the definition. State the caller role, required proof, lock/epoch condition, and rejected states. For `SecureWorkload` OpenAPI descriptions, explain desired versus observed state, `observedGeneration`, ownership, and retention semantics. For fixtures, say what property the case falsifies; for TLA+, say which real event a transition abstracts.

Review comments with tests: a docstring about independent verification is wrong if the Executor can fabricate the evidence or the database accepts an unverified binding.
