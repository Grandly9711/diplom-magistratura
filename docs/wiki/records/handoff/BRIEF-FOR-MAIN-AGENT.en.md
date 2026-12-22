# Principal agent assignment: signature verification evidence and remaining work

<details>
<summary>In other languages</summary>

[Русский](BRIEF-FOR-MAIN-AGENT.ru.md) · **English** · [简体中文](BRIEF-FOR-MAIN-AGENT.zh-CN.md)

</details>

<a id="задание-основному-агенту-проверка-подписи-evidence-и-оставшиеся-работы"></a>

**Clarification 29.09.2026:** working v1 from 13.09 and the former Git story are irretrievably lost. `diplom.zip` is the last remaining archive of code. The 3.1 starting point below about “merging with v1” is outdated: first perform the current [`AGENT-KICKOFF.md`](../../../../handoff/ARCHIVE.en.md#agent-kickoff.md) (`03-AGENT-KICKOFF.md` in the general package: red test → M0.2 → new green Git baseline), then **create a new basic scheme** on the preserved snapshot 12.09 and contracts with new tests. Precise checks of lost v1 cannot be restored by comparing files. The architectural solutions below are retained as target requirements rather than as already implemented functions.

**The decision of the owner of 29.09 on the industrial path:** `ADR-2026-09-29-GITOPS-SCALE.md` takes precedence over the old `FUTURE/OUT` marks for Argo CD, CRD and horizontal scale. After M0.2 and baseline, design the `SecureWorkload` /status, the only writer of Deployment fields, release authorization, prune/finalizer and scope keys/epoch/CAS **before** of the new basic SQL circuit. The one-worker profile is the deployment parameter. For a production-ready application, check two Controller /worker replicas, multiple workloads, failover after possible sending effect, upgrades/restore and load. This is a new target, not a description of the finished Go or SQL. Flux and multi-cluster require separate acceptance.

**Clarification of the result and terms 29.09:** apply `ADR-2026-09-29-ATTESTATION-INTEROP.md` to 10 – 11: in-tototo Statement/v1 + DSSE for external attestation; separate `predicateType` and circuit, unaltered payload for retry KMS, negative tests on subject/target/attempt/request. In the new Go code, an independent observer is called `ObservationWitness`; historical SQL `witness_*` is not renamed mechanically. Neither a conventional Argo commit signature nor a tracking tag gives principal without release authorization.

Date: 2026-09-28. Context: `AGENT-ONBOARDING-PROMPT.md`, `DELTA-BRIEF-FOR-SECOND-AGENT.md`, `pipeline-tool-A-prime-synchronized-2026-09-28.md` (second agent report, corrected). Markup: `[П]` – checked by running or reading the file, `[В]` – output, `[О]` – evaluation.

<a id="1-решение-владельца-записать-в-adr-и-agent-contextmd"></a>

## 1. Owner's decision (write in ADR and AGENT-CONTEXT.md)

**signature verification Witness: Multi-level, point-of-use, vs. pinned key.** Selected as the closest to industrial practice: this is how Sigstore policy-controller, Kyverno and TUF customers verify signatures. The signature is verified where the decision is made, according to root of trust, which is not in the same repository as the data being verified.

1. The **root of trust off the DB.** public key Witness comes with a signed trust bundle (configuration or KMS). `store_metadata.witness_trust_bundle_digest` only stores its digest. `witness_keys` is a link mirror and revocation, not a key source.
2. **Controller** verifies the signature and records the result via `pipeline_api.record_evidence_signature_check`. `valid` is accepted only if the check was against the fixed bundle.
3. **BDB** does not allow active `ResourceBinding` (and in DDL v2 – and Witness – dependent `succeeded` or observed `reconciled_absent`) without writing `valid` over the same `signed_content_digest` valid key of the current trust epoch and the current bundle. revocation keys or bundle changes remove the power from old checks.
4. **Executor PEP** before any binding-based mutation, **freshly** checks the signature of Witness for evidence of this binding key from the fixed bundle. Mismatch: Refuse to dispatch and security incident. Therefore, even a forged verification line through the Controller account leak does not change someone else’s object.
5. **Auditor.** checks offline signatures for `signature_ref` and published test vectors for canonization.

Rejected: Ed25519 check inside PostgreSQL. In pgcrypto Ed25519 no. pgsodium Supabase marked as pending deprecation. pg_ed25519 and plpython3u are niche or insecure extensions of the attack surface. In controlled PostgreSQL, they can often not be installed, that is, this option breaks the portability.

Irrevocable Boundary: Complete capture of the Controller process along with its off-model keys. Mitigation – Executor and auditor are independently verified by pinned key.

Efficiency: An Ed25519 check costs microseconds. Failure to validate only translates this attempt into `INDETERMINATE` or `ATTENTION_REQUIRED`. The main operational risk is the divergence of canonization between Witness, Controller and Executor. It is closed by a single general library of canonization and golden test vectors in `check`.

The received invariant I31 (ADR-2026-09-28-outcome-trust); I25 – I27 do not use: the creation of active binding and `SUCCEEDED` require the signature of Witness over the evidence of this attempt and goal; the next binding mutation requires a repeated signature verification evidence binding to the actual fixed bundle. With revocation, the binding key goes to quarantine, with planned rotation remains in the database, but is not available for mutations until rechecked.

<a id="2-что-уже-сделано-и-проверено"></a>

## 2. What's already done and verified

Run on PostgreSQL 16.13 vs. snapshot scheme **from 12.09** (not working v1 from 13.09). Reproduction – `run-all-strict.sh` (prepared by the second agent: no error suppression, only disposable database `a_prime_test_*`, mutant is counted only for the expected reason), then `run-mutants.sh`. Logs - `RUN-LOG-strict.txt`, `MUTANT-LOG-strict.txt`, `MUTANTS-LOG.txt`. Previous `run-all.sh` deleted: `grep ... || true` could have covered up the migration error.

| File. | Result |
|---|---|
| `migration-2026-09-22-witness-freshness` | applied; first performed; first performed |
| `migration-2026-09-28-witness-roles-signature-check`, revision of 2 | controller/executor/witness roles for Witness-contour; history of `evidence_signature_checks` (`unverifiable` can be repeated, `valid` / `invalid` is final for bundle, `invalid` - forever); fixed digest trust bundle; predicate `evidence_signature_valid`; trigger on binding; `revoke_witness_key` with atomic quarantine; `rotate_witness_trust_bundle` without quarantine and `bindings_pending_signature_reverification` queue; `witness_trust_events` journal; grants |
| `test-2026-09-22-witness-freshness` | 11/11, added the expired challenge test |
| `test-2026-09-28-signature-check` | 22/22 |
| Mutants | All three are killed: no binding-gate, no quarantine at revocation, no `invalid` finality. |

Found and corrected during the run:
- `gen_random_bytes` (pgcrypto) is not visible with a fixed `search_path` function → nonce from `gen_random_uuid()`; pgcrypto dependence is removed.
- In the 22.09 test, `test_log` journal was not available under `SET ROLE`; the R1 test tried to change the append-only `artifact_authorizations` → rewritten to short-lived authorization.
- The basic scheme allows for one `verification_evidence` record per pair of `(operation_id, evidence_id)`: each observation of Witness requires its own evidence object. This is correct, but should be reflected in DATA-DICTIONARY.
- Bootstrap snapshot 12.09 falls on the change of owner identity-sequence - this is a **confirm** message from the second agent about running 13.09. Used a corrected copy of bootstrap.

<a id="3-что-осталось-сделать-по-порядку"></a>

## 3. What's left to do, in order

1. **Reconstruct the baseline after the Go baseline.** Worker v1 from 13.09 is lost. Use the surviving snapshot 12.09 and accepted contracts as input, re-determine ownership and freshness checks in `validate_active_binding`, then adapt 22/28.09 migrations. Write a new full conformance suite, run it along with Witness tests on a one-time PostgreSQL and attach a log. Denote the result as a new reconstruction rather than an equivalent copy of the lost v1.
2. **Go: Checking at the point of use.** General Library of Canonization and Verification for Witness, Controller and Executor. Download the signed trust bundle and check it digest with `store_metadata`. Retest Executor PEP before binding mutation. Test: Check line is forged directly in the database → Executor refuses to dispatch.
3. **DDL v2: `advance_dispatch` and `finalize_attempt(attempt_id, proof_ref)`.** `proof_ref` indicates an immutable typed proof; for Witness, it contains `verification_id`. The procedure checks the basis by the type of verdict (as for attestation in p. 10: for `succeeded` and observed `reconciled_absent`, `pipeline_audit.evidence_signature_valid`; for `failed_no_effect`, the final protocol proof; the terminal state is never taken from the caller parameter. In `invalid`, the attempt remains `INDETERMINATE`, the event is written as a security incident, and the new ObservationRequest is written through a normal cycle.
4. **revocation key and rotation of bundle - SQL made (2 revision), left:** Witness key registration procedure for SecurityOperator; Controller is the `bindings_pending_signature_reverification` rechecking task; Executor PEP refuses bindings from the queue; e2e test "revocation with active binding → quarantine → PEP does not mutate".
5. **Separation of other rights `pipeline_writer`** on controller and executor for 37 tables. The 28.09 migration split rights only for the Witness circuit.
6. **Threat model, 21 scheme.** Account Leakage `pipeline_witness`: Evidence is accepted in the database, but does not give binding without valid verification. Nonce burning: Fake filings waste challenge and contact budget is DoS, not a safety breach.
7. **Charts:**
   - 05 and 24 – after `submit_evidence`: Controller checks signature → `record_evidence_signature_check` → Reconciler Executor PEP is retested before mutation
   - 17 — ER `EVIDENCE_SIGNATURE_CHECKS`;
   - 15 - I31 and tests;
   - 21 - see para. 6;
   - 11 - Witness in a separate zone, as in the 01 scheme.
8. **Documents:**
   - README - I31 (adopted, ADR-2026-09-28-outcome-trust) and reference to ADR;
   - `AGENT-CONTEXT.md` - status Advisor (mandatory diploma result, optional runtime-dependence), I2P as a demo profile, range of invariants;
   - DATA-DICTIONARY is a new table and procedure.
9. **Machine-tested artifacts:** TLA + `NoBlindRedispatch` with arbitrary Advisor plus a mutant with a counterexample. `record_planner_decision`; golden episode.

<a id="4-решения-владельца--приняты-2809-adr-2026-09-28-outcome-trustmd"></a>

## 4. Owner’s decisions – adopted by 28.09 (`ADR-2026-09-28-outcome-trust.md`)

- **I31 accepted.** For the wording, see ADR.
- **`VerifiedOutcomeAttestation`.** Signature KMS in TrustDomain `outcome_attestation`, issuing only after checking the typed base (including the signature Witness for Witness-dependent verdicts), no more than one certification on Attempt. Release idempotent on digest content.
- **Signature of User Intent - FUTURE/OUT.** Authentication, Authorization and Principal Recording, revision and digest are required.
- **Authorizer is the logical component of Controller.**

Added to the list of tasks § 3:

10. **Table `outcome_attestations` and recording procedure.** No more than one saved
    certification for Attempt. The procedure checks the terminal state and conformity proof kind
    `succeeded` and observed `reconciled_absent` require suitable
    `evidence_signature_valid(verification_id)`; `failed_no_effect` may require a final
    protocol proof, `denied` - GuardDecision, `cancelled` - record cancellation before dispatch;
    `attention_required` only detects escalation and does not approve NO_EFFECT. Absolutely.
    The Witness signature requirement for each terminal verdict is wrong. Tests: not allowed
    record a success without valid evidence, proof of someone else's attempt, or two different results
    for one Attempt; honest rejection without Witness evidence remains possible.
11. **Go: Issue and verification of certification.** Canonical contents in ADR (including principal,
    digest Intents, transport, expected CI `client_request_id` or pre-issued
    `operation_id`, `received_at`/`expires_at` for Witness evidence, KMS `Sign`.
    Offline verifier for CI plugin and auditor. Check both signatures where available
    Witness evidence; for other verdicts, check the typed base and signature of Controller.
    Negative Tests: An alien attempt, second identical to digest but foreign CI query.
    Fake `SUCCEEDED` without certification, repeat after KMS failure. Publication only after
    Save and re-return signature verification; when digest matches, return the same bytes.

[Source document](../../../../handoff/BRIEF-FOR-MAIN-AGENT.md)
