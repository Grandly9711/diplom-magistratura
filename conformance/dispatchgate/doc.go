// Package dispatchgate specifies the narrow dispatch-gate port contract using
// an explicitly supplied isolated fixture. Run performs no enrollment, migration
// or tool installation. Its included test-only reference model serializes whole
// calls under a mutex; this is executable transition coverage, not PostgreSQL
// locking, durability, authentication, proof verification or Kubernetes fencing.
//
// Synthetic qualified Open and abort verification records are privileged test
// assumptions. There is no runtime SetOpen or proof-valid flag. The suite checks
// bindings and permission history conditional on those assumptions. Actual
// verifier/continuity, clock, Guard, budget, grants, B3 and transport gates remain
// separate; a restarted client shares memory rather than surviving process loss.
package dispatchgate
