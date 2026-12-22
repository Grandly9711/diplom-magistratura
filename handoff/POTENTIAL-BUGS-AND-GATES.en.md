# Candidates for bugs and unverified warranties - pipeline-tool A′

<details>
<summary>In other languages</summary>

[Русский](POTENTIAL-BUGS-AND-GATES.md) · **English** · [简体中文](POTENTIAL-BUGS-AND-GATES.zh-CN.md)

</details>

<a id="кандидаты-на-баги-и-непроверенные-гарантии--pipeline-tool-a"></a>

Date: 28.09.2026; owner specification: 29.09.2026. `diplom.zip` is the last surviving code archive; SQL's working v1 from 13.09 and Git's history is lost. B01-B16 refers to **separate SQL/Witness- kit on snapshot 12.09**, which is not found in the Go archive; they are not found in this CLI. `Подтверждённый пробел` means no implementation or verification in the kit, not proof of operation. `Гипотеза` requires reproduction; do not correct it only according to the verifier. For the status of the archive, see `DIPLOM-ZIP-STATUS-2026-09-28.md`.

29.09 refinement: The new `ADR-2026-09-29-GITOPS-SCALE.md` makes the Argo CD /CRD and horizontally scales the mandatory **product**. The P01 – P05 checks below are new project gates, not found runtime vulnerabilities of legacy CLI.

Format specification: `ADR-2026-09-29-ATTESTATION-INTEROP.md` takes the in-tototo Statement/v1 + DSSE and the name `ObservationWitness`. P06 – P09 below refers to a new implementation, not to tests performed.

<a id="находки-по-присланному-go-архиву-diplomzip"></a>

## Findings from the Go archive (`diplom.zip`)

| ID | Status | Reason and verification before correction |
|---|---|---|
| G01 | **Confirmed discrepancy with TARGET-A**, P0 | Generation causes `validateKubernetesTargetOptions(options, false)` (`internal/cli/run.go:179,403–424`), so for `--deploy`, the missing exact target does not block generation. `--namespace` is the default `default` (`:271`). Reproduce on a fixed fixture project: Generated Jenkinsfile with `--deploy` without `--kube-context/--workload/--container`; the result must be explicitly attributed to legacy demo or rejected by the A′ path before recording/acting. Do not break the `analyze` Safe Mode. |
| G02 | **Confirmed discrepancy with TARGET-A**, P0 | `internal/cli/run.go:450–455` transmits the exact target to config, but `internal/generator/generator.go:615–616,673–714,761–767` generates commands without using these fields. Negative fixture: two Deployment s in namespace, a neighboring sidecar, an alien object with the same name after recreate, an incorrect context/cluster. Save public fail closed for `ImageInjectionWorkloads` (`generator.go:148–152`); do not include it until there is separate evidence of ownership and narrow mutation. |
| G03 | **Confirmed Contract Difference**, P0 | `docs/master-architecture-plan.md:9–32,294–310` describes SQLite, TTL/delete, Onion/I2P publication and ML optional; the late `handoff/AGENT-CONTEXT.md` defines PostgreSQL, narrow A′, I2P demo and mandatory ML result. Before encoding a new function, make a `AS-IS/TARGET/FUTURE-OUT` matrix, fix the applicable ADR, and remove the old plan from the role of an automatic A′ specification. |
| G04 | **Confirmed loss of history and v1**, P0 | The last surviving `diplom.zip` code archive does not contain `.git`, `.sql`, Witness /Controller/Executor, Advisor, and TLA+. The owner confirmed the loss of v1 from 13.09 and its previous history. Further SQL-base will be a new reconstruction of the remaining requirements, 12.09 snapshot and migrations with verification of each modified invariant, and the first Git commit will be a new baseline. |
| G05 | **Known limitation, unproven defect**, P1 | M0.5 is an opt-in fault test for `internal/integration/kubernetes_resilience*.go`; Astra/Fable reports do not contain live runs. Check only on an isolated cluster and with fault credentials; do not transfer delete/scale/restart to A′ recovery. The code-confirmed useful template is the UID-linked observation and JSON Patch UID test for the test mutation, not the universal Kubernetes transaction. |
| G06 | **The open challenge from the report**, P1 | `docs/coordination/ASTRA_STATUS.md`: M0.3b Kubescape exit left as `failed_or_denied`. Do not classify this as a completed security policy check prior to the fixed version and the real CLI test. |
| G07 | **Hypothesis at the Context Border**, P1 | The Integration utility uses `scopedKubernetesRunner` and `scopedKubectlArgs` (`internal/integration/kubernetes_resilience.go:173–177`, `kubernetes.go:378–389`), the deploy generator does not. Check on a fake runner and then an isolated cluster that no live path is complete without the selected context/cluster, and that `--cluster` does not conflict with context. You cannot declare the resilience utility itself “not scoped” based on its internal `runner(..., "kubectl", ...)`: wrapper adds scope. |
| G08 | **Confirmed remnants of context switching**, P0 for M0.2 | Two executable calls are `internal/generator/generator.go:610` and `scripts/check-pipeline-on-project.sh:301`. There are also unused `minikubeStartConfig.updateContextArgs` (`internal/integration/integration.go:448–450`) and old behavior tests (`integration_test.go:136,156`, `generator_test.go:524`). After fixing, check with the dummy `minikube`/`kubectl` that generation, shell helper and observe/Bootstrap do not change the global kubeconfig and use an explicitly selected target. There is no log of the reported red test in the archive; its name and cause are not yet known. |

G01 – G04 and G08 are grounds for boundary marking and M0.2 operation; this is not an allegation of compromising current legacy CLI users. G05 – G07 requires a separate check where specified. Go tests were not started in this analysis: there is no `go` in the environment. The SQL tests were not carried out here either.

<a id="p0--входные-ворота-для-кода"></a>

## P0 - Entrance gate for code

| ID | Type | Where to find | Risk and verification |
|---|---|---|---|
| B01 | Confirmed kit gap | Migration 22.09 completely replaces `validate_active_binding`; report § 10, task § 3.1 | v1 from 13.09 has been lost and its function cannot be compared. When creating the **new** base scheme, separately restore from the surviving contracts the ownership and freshness checks; then adapt the Witness migration and run a new full conformance suite on the **disposable** PostgreSQL. Tests on snapshot 12.09 do not confirm the equivalence of lost v1. |
| B02 | Confirmed kit gap | Preserved `operation-store-target.postgresql.sql`, I23 report, task § 3.3 | snapshot 12.09 allows the choice of terminal state to call; a target `finalize_attempt(attempt_id, proof_ref)` with immutable typed proof is not yet available. Check for failure to attempt to declare `succeeded` via runtime DB role without valid Witness evidence; for `failed_no_effect`, check for separate final protocol proof. Caller does not convey the final status. |
| B03 | Confirmed kit gap | § 3.2/4, report § 12 | Go - signature verification in Controller and Executor PEP are not included in the files provided. Fake `valid` entry when only the DB account is compromised must not allow mutation. Test: a line substitution in the test database, then a proven failure of **dispatch**. |
| B04 | Confirmed kit gap | ADR § 2, task § 10 – 11 | `outcome_attestations`, a separate trust domain and an offline verifier have not yet been implemented. CI must reject only `SUCCEEDED` from the database, signature of someone else's attempt and certification of a second request with the same digest but different expected `client_request_id` / `operation_id`. Do not consider the Controller time field as evidence of freshness. |

<a id="p1--проверить-на-рабочем-коде-и-ddl"></a>

## P1 – check on working code and DDL

| ID | Type | Where to find | Risk and verification |
|---|---|---|---|
| B05 | The boundary hypothesis | `migration-2026-09-28-witness-roles-signature-check.postgresql.sql`, function `pipeline_audit.evidence_signature_valid` | The predicate compares `wk.trust_epoch` to the current, but not `c.trust_epoch`; nor is the equality of `c.witness_key_id = ve.witness_key_id` and `c.checked_key_material_digest = wk.public_material_digest` expressed. The insertion procedure establishes connections, but subsequent changes to the metadata key/age can revive the old check. To specify the permitted registration/transition operations and create negative tests after changing epoch/key material. Evaluate the need to check `not_after` at the point of use. |
| B06 | Confirmed kit gap | § 3.5; 28.09 Migration Grants | The `pipeline_writer` division is made only for the Witness circuit. After integration, check `GRANT`/`REVOKE` on all tables and procedures including `SECURITY DEFINER`, `search_path`, schema rights and direct DML. Criterion: Controller DB does not get bypassed through the old common role. |
| B07 | Confirmed kit gap | ADR and AGENT-CONTEXT; `accepted_intents`/`operations` of the old snapshot | In snapshot DDL, there are no explicitly dedicated fields for authenticated principal, selected transport profile and CI `client_request_id`. The former working v1 is unavailable; identify these fields in the **new** baseline and link to the exact intent revision and canonical attestation bytes; two separate digest-like queries must be different. |
| B08 | Confirmed kit gap | Report I05 and § 12 | The server-enforced laboratory test is not shown UID/resourceVersion precondition SSA on supported versions API server. SSA PATCH can create a missing object. Check stale UID/RV, race deletion and re-creation, someone else's ownership and exact mutation scope; in the absence of a server warranty update should fail closed. |
| B09 | Confirmed kit gap | Report § 5 / § 12, diagram 07 | There is no complete table of permissible `NO_EFFECT_PROVEN` for each effect. `NotFound`, after a possible shipment, only proves the current absence. For each protocol proof, require origin, reference to Attempt and a test that the misinterpretation does not allow blind redispatch. |
| B10 | Risk of the race recognized by architecture | PEP, revocation Witness key, rotation of trust bundle | Verifying epochs immediately before sending does not revoke an already departed Kubernetes request. Separately check the race between relocation and commit `may_have_been_sent`, quarantine dependent bindings and reconciliation after response/timeout. Do not promise Kubernetes fencing or exactly-once. |
| B11 | Confirmed kit gap | Migration `rotate_witness_trust_bundle`, view `bindings_pending_signature_reverification` | SQL creates a queue/stop list, but the Controller recheck worker and lock in Executor have not yet been presented. After scheduled rotation, the affected bindings should remain visible but not allow mutation until a new `valid` check is made. |

<a id="p2--доступность-эксплуатация-и-исследовательские-ворота"></a>

## P2 – Availability, Operation and Research Gateway

| ID | Type | Where to find | Risk and verification |
|---|---|---|---|
| B12 | Known risk of availability | `submit_evidence`, report § 5 | Nonce is spent prior to Controller cryptographic verification. Fake filings can exhaust the contact budget. Measure the failure limit and restore the challenge; do not pass this risk off as a safety breach. |
| B13 | The time hypothesis | `statement_timestamp()` in migration, ClockPort in the report § 10 | In PostgreSQL, `statement_timestamp()` captures the beginning of the SQL command, and `clock_timestamp()` changes when executed. Check the long command on the `expires_at` border, the server policy of the window and the discrepancy with ClockPort; document the selected time point. |
| B14 | Known risk of availability | History of `evidence_signature_checks` | `invalid` permanently bans `valid` for the same evidence. In case of a crypto-verifier bug, recovery requires new evidence and incident procedure. `unverifiable` should remain repeatable. Check the classification of temporary errors. |
| B15 | Operational Risk of Test Script | `run-all-strict.sh` | The script makes `dropdb --if-exists` for any name using the `a_prime_test_*` template. Run only on an isolated PostgreSQL test, with a new unique name and an explicit PGHOST; the prefix alone does not guarantee that an existing database is unnecessary. |
| B16 | Confirmed kit gap | Report I30, assignments § 3.9 | There are no TLA+ models and mutants, `record_planner_decision`, golden episode, and complete ML H2 test. Check separately from SQL security; do not call these results performed by the existence of diagrams. |

<a id="продуктовые-ворота-gitops-и-масштабирования-пока-не-реализованы"></a>

## GitOps product gate and scaling (not yet implemented)

| ID | Status | Negative testing |
|---|---|---|
| P01 | Possession requirement | Argo applies `SecureWorkload` CR, A′ one writes belonging to Deployment fields; enable Argo self-heal and make sure it doesn't roll back A′ or create a second effect. Matrix writer on fields up to CRD. |
| P02 | Requirement to receive intent | Substitute CR with the same Git revision but with someone else's principal, `client_request_id`, target or transport; Guard rejects to dispatch. Argo SA /signature commit without release authorization does not give the right to someone else's purpose. |
| P03 | Competitiveness requirement | Two Controller replicas receive one watch event; the old owner after losing the lease and the new one simultaneously attempt to send effect. Check out epoch/CAS, durable `may_have_been_sent`, lack of blind redispatch and honest UNKNOWN. |
| P04 | Requirement for lifecycle | Delete CR from Git with prune: in the `retain` profile, workload is saved; in `decommission`, without authority/proof is not deleted. finalizer does not remain forever without a documented operator procedure. |
| P05 | Operating requirement | Two workloads without cross-influence; CRD/DB upgrade and rollback, backup/restore, loss status update, queue overload and measured SLO. Separately check two clusters before promising multi-cluster. |
| P06 | Interoperability requirement | Valid DSSE envelope with custom predicate is stored/retrieved by a selected Archivista. Chainloop check separately on its published external ingest API, without presumption of support. The local offline verifier rejects the signature over another payloadType, `subject`, Attempt, target, request and revoked key. |
| P07 | The idempotence requirement | KMS returns timeout after signing or before replying: the repeat uses the same saved Statement/digest bytes and does not create a second accepted outcome for Attempt. A string in a database or Argo Healthy without a validated envelope is not a success of CI. |
| P08 | Descent requirement | A Git-signed commit/Argo tracking tag or a fake revision annotation does not allow someone else's target. Verify release authorization c principal, exact revision, digest spec, CR UID/generation, target, transport and `client_request_id` to dispatch. |
| P09 | Status/audit requirement | The outdated `observedGeneration` does not give Argo Healthy for the new CR; the change in Deployment by a third-party actor is tracked by a separate audit/sensor and binding comparison. Drift/abstract is not declared as automatically proven `Foreign` or causal authorship. |

<a id="правило-проверки-сообщений-об-ошибках"></a>

## Rule for verification of error messages

Each verification report shall contain ID, path/line or commit, premises, minimum reproduction, expected and actual result, affected invariant and proposed correction check. The second agent reproduces a serious inference independently; the controversial hypothesis is left open until tested. The absence of an error in one run does not prove the safety of all interleavings.

Reference primary sources: PostgreSQL 16 `CREATE FUNCTION` (safe `SECURITY DEFINER`): https://www.postgresql.org/docs/16/sql-createfunction.html; PostgreSQL date/time functions: https://www.postgresql.org/docs/16/functions-datetime.html ; Kubernetes API concepts (resourceVersion and Apply behavior in the absence of an object): https://kubernetes.io/docs/reference/using-api/api-concepts/.
