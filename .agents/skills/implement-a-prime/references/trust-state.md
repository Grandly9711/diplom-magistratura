# Trust and state contracts

Read the owner's current `ADR.md`, `AGENT-CONTEXT.md`, and implementation brief before editing this protocol. These are targets until demonstrated in the actual repository.

## One guarded effect

- Accept one authenticated, exactly scoped intent: cluster identity, namespace, Deployment, container, immutable OCI digest, principal, revision/digest of intent, unique `client_request_id`, transport profile. GitOps production also requires verifiable release authority for the exact revision and target.
- Classify `AbsentTarget`, fresh `OwnedTargetSnapshot`, `Foreign`, `Ambiguous`, or `Unsupported`. A target name is not ownership. Only exact absent create or previously bound owned update may proceed.
- Revalidate ArtifactAuthorization, trust epoch, clock, cluster identity, exact immutable plan, authorization/Guard decision, PEP capability, scope and epoch. Observe and MutateOwned use separate credentials. Never let Advisor choose an effect or route.
- Persist immutable Operation → Effect → EffectAttempt, Guard decision, budget reservation and `may_have_been_sent` **before** external I/O. An ambiguous dispatch has state UNKNOWN; do not blind-retry. Reconcile from independent evidence; retry the same Effect only after conclusive protocol-specific NO_EFFECT. `NotFound` now does not prove no historical effect.
- Kubernetes Create treats AlreadyExists as re-read/re-plan. Owned update uses conditional UID and resourceVersion enforced by the server, SSA manager `force=false`, and a tested conformance gate on supported Kubernetes versions. Do not use broad `kubectl apply` as trusted mutation.

## ObservationWitness and SQL

- ObservationWitness is a separate observer/signing principal. Its fresh challenge-bound evidence ties expected state, target, Attempt, key, trust bundle and DB-received freshness. A Controller record claiming `valid` is necessary for binding/finalization but is not itself a signature check (I31). Executor re-verifies at each use site; auditor/CI verifies independently.
- `unverifiable` may be retried; `valid` and `invalid` are final for that bundle; `invalid` remains permanently invalid. Key revocation atomically quarantines dependent active bindings; planned bundle rotation invalidates prior checks and queues re-verification without quarantine, while Executor blocks mutation until current verification.
- `advance_dispatch` and `finalize_attempt(attempt_id, proof_ref)` must derive transitions from typed proof. `succeeded` and witnessed `reconciled_absent` require valid Witness evidence. `failed_no_effect` requires authoritative final NO_EFFECT under its effect-specific protocol. Other honest terminal denials may occur before dispatch and must not require a Witness signature.
- Split Controller, Executor, ObservationWitness, and SecurityOperator privileges. SECURITY DEFINER, search_path, grants, append-only history, store identity, scope keys, epoch/CAS and uniqueness deserve negative/concurrent SQL tests. Run strict migrations only against a disposable, explicitly named database; never conceal failures with `|| true`.

## External outcome

- `VerifiedOutcomeAttestation` uses in-toto Statement/v1 in DSSE with project-versioned predicate. Subject includes immutable OCI digest; predicate binds `client_request_id`, principal, revision/intent digest, exact target, transport, Operation/Effect/Attempt, verdict and **verdict-specific** proof. Avoid invented UID for a resource that was absent.
- Serialize Statement bytes once per Attempt and retain them across KMS retry. Sign exact DSSE PAE bytes using distinct `outcome_attestation` trust domain; publish only after successful signature. The database outcome alone is not an externally trusted result. CI checks DSSE, purpose/epoch/revocation, context and proof offline; it accepts success only on matching `succeeded` with valid Witness evidence. Controller-issued time is informational; DB `received_at` and challenge expiry govern freshness.
- Record KMS failure/retry, mismatch of `subject`, `client_request_id`, target, attempt, old trust bundle, malformed payload, invalid Witness signature, and stolen database-only Controller credential as negative scenarios. Do not claim protection against complete Controller plus KMS-authority takeover.
