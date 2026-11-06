# Adversarial review cases

Use these as prompts for a reproducer, not as assertions that the repository currently has a bug. Confirm each against actual code and accepted ADRs.

## Intent, dispatch, recovery

- Omitted/wrong cluster identity, namespace, Deployment/container, missing target, changed UID/RV, foreign object or extra sidecar. Check all legacy generators and trusted paths, not only the CLI happy path.
- Changed global kubeconfig by `update-context` or implicit context; Observe invokes Bootstrap; executor reaches a broad `apply` route.
- Crash after commit of `may_have_been_sent`, receipt timeout, stale lease owner, replayed watch event, budget reserved twice. Check if another worker dispatches while effect may already exist.
- `NotFound` treated as historical NO_EFFECT; retry/replan reuses wrong Effect or old Guard authorization.

## Evidence, SQL, signing

- Executor can manufacture its own evidence; Witness evidence has wrong target, plan, Attempt, nonce, key, received time or expired challenge; a stolen Controller DB role inserts a `valid` row.
- Signature marked `unverifiable` then reverified; `invalid` later accepted; revoked Witness key leaves active binding writable; rotated bundle leaves it usable without recheck.
- Pre-dispatch denial incorrectly requires Witness signature; `failed_no_effect` accepted from caller-provided terminal state; forged `SUCCEEDED` read from DB and signed without rechecking proof.
- DSSE verification reconstructs JSON before signature; wrong payloadType/PAE/key purpose; KMS retry serializes different Statement; CI accepts another request's `client_request_id`, revision, target or transport; old revocation state misrepresented as current.
- SECURITY DEFINER function runs with attacker-controlled search_path; runtime role can DDL, DELETE, TRUNCATE or bypass procedure; SQL test masks migration error with `|| true`.

## GitOps and research

- Argo and Executor both own Deployment fields; prune/ownerReference deletes workload; stale `observedGeneration` yields Healthy; status update requeues another effect.
- Two replicas claim same scope; expired worker still mutates; one scope's epoch or budget leaks into another. Test crash after marker, not only graceful leader handoff.
- Advisor candidate includes RECONCILE/RETRY/SELECT_ROUTE or action before Guard mask; unavailability removes fallback. Model accidentally excludes arbitrary Advisor; mutant passes instead of generating a counterexample.
- Learning and rules baselines tune on the test environment, metrics hide UNKNOWN, repeated episodes leak between train and evaluation. A claim of production or interoperability is backed only by fake APIs or a design document.
