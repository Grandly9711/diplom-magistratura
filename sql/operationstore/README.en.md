# OperationStore migration chain

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

OperationStore retains operations, attempt versions, evidence, jobs and SecureWorkload enrollment. Numbered migrations specify who can write and which transitions are permitted.

Migrations 001–013 define attempt journaling and base admission. Migration 014 retains release context and 015 covers executor dispatch. Migrations 024–028 connect Pod evidence, selection, finalization, freezing and classical signing. Migrations 029–035 add state publication and transport profiles. Migrations 036–040 connect SecureWorkload intake, attempt, plan closure and finalizer. For each transition identify the login, record and reader before granting database privileges.

**How to interpret the result**

Establish the schema version, role and store identity before interpreting a result. A new build must preserve consumed versions and signed bytes.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [039_secureworkload_finalizer.sql · pipeline_admission.enroll_lifecycle_before_intake](039_secureworkload_finalizer.sql#L21)

Check or fixture · [001_attempt_invariants.sql · pipeline_core.enforce_attempt_fsm](001_attempt_invariants.sql#L15)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
python3 -I -B conformance/operationstore/postgresql/test-receipts.py
```

<a id="record"></a>

<a id="postgresql-инварианты-попытки-свидетельства-и-журнал-поверх-снимка-1209"></a>

## PostgreSQL: Invariants of Attempt, Evidence and Journal over snapshot 12.09

07.11.2026 DLC: The new Create-only [`015_executor_dispatch.sql`](015_executor_dispatch.sql) connects admitted `001–014` with gate `001 + 003`, actual preparation/budget reservation/marker and the real Go Executor PEP. This is an explicit disposable profile, not a production upgrade; the previous SQL has not changed. [Contract and teams](../../conformance/executorjoin/README.en.md), [self-remark](../../handoff/ARCHIVE.en.md#handoff-implementation-executor-join-2026-11-07.md).

Reviewer’s slice, 16.10.2026, is instructed by the owner to close the SQL restrictions named in the article. The task is [WIP](../../handoff/ARCHIVE.en.md#wip-reviewer-sql-attempt-invariants-2026-10-16.md).

Implementation 16.10: After [peer-review](../../handoff/ARCHIVE.en.md#review-implementation-sql-attempt-invariants-2026-10-16.md), the runner is enhanced by SAI-01/02: someone else's proof does not complete absence/NO_EFFECT, terminal row does not accept diagnostic UPDATE; three mutants are added. SQL migration itself has not changed. The actual acceptance of the supplement is in [Implementation report](../../handoff/ARCHIVE.en.md#handoff-implementation-sql-attempt-review-fixes-2026-10-16.md).

`001_attempt_invariants.sql` – **Conformance migration on top of historical entry**: The 12.09 target circuit and the 28.09 package from [`handoff/witness-signature-check-2026-09-28/`](../../handoff/witness-signature-check-2026-09-28). The package includes role bootstrap, research logging and Witness 22.09 and 28.09 migrations. This is not a lost v1 from 13.09, nor is it an accepted operation store base. The package files don't change. CLI and Go do not use migration codes.

<a id="что-закрыто"></a>

### That's closed.

| Rule. | It was in the database. | Stallo |
|---|---|---|
| R1. `effect_attempts` machine (diagram 09 [ARCHITECTURE-REPORT](../../handoff/ARCHITECTURE-REPORT.en.md)) | `pipeline_writer` with the rights UPDATE and INSERT could translate the attempt `proposed → failed_no_effect` or insert it immediately terminal. After that, the 12.09 trigger allowed the same Effect (I14) to be attempted. | The `effect_attempt_fsm` trigger on INSERT and UPDATE. The attempt starts only from `proposed` without sending. Transitions - only in the diagram, with `state_version + 1`. The `may_have_been_sent` marker and its time are not removed or rewritten. Without transition, the projection does not change, the terminal line is unchanged. |
| R2. Verdict with proof | Moving to `succeeded` is not related to a certificate | Trigger `effect_attempt_verdict_proof`. `succeeded` requires evidence of Witness of this attempt (`matches`, `verified`, `observed`, `present`) with a recorded valid signature verification (`evidence_signature_valid` of 28.09). `reconciled_absent` requires the same evidence of current absence. `failed_no_effect` requires receipt of this attempt with `absence_proven` or evidence Witness `no_effect_proven` with valid valid validation. |
| R3. The Age of Request | `submit_evidence` checked the trust epoch key, but not the request | The request must be issued in the current trust epoch. |
| R4. `observation_requests` for addition only | `state` and `answered_at` were replaced by UPDATE. `UPDATE … SET state='expired'` in front of `RAISE` rolled back along with the error, and the expired request forever looked like `issued` | The query line is unchanged (UPDATE and DELETE are rejected even by the owner). The answer is written in `pipeline_audit.observation_request_answers`; the primary key excludes the second answer. Status reads from `pipeline_api.observation_request_status`: `answered` It comes from a magazine. `stale_epoch` и `expired` computational |

`submit_evidence` retains the same signature, owner, rights and error texts, so the 22.09 and 28.09 tests are also applicable after migration.

<a id="права-и-ошибки"></a>

### Rights and mistakes

- There are no new recording rights for runtime roles. The answer log is written only by `submit_evidence` (`SECURITY DEFINER`, owner of `pipeline_owner`). Read it `pipeline_auditor` and `pipeline_backup`. Status representation is available in Controller, auditor and backup.
- The R1 trigger is executed from the challenging role and reads only `OLD`/`NEW`. R2-`SECURITY DEFINER` trigger from `pipeline_owner`: `pipeline_writer` has no reading of the Witness tables, and outwardly the trigger gives only “accept” or “reject”.
- Rule Failure – SQLSTATE `23514` with rule text. Change of an immutable string is `55000 … is append-only`. Direct recording of runtime to new objects is `42501`.

<a id="002-состояние-attempt-и-журнал-в-одной-транзакции"></a>

### 002: Attempt state and log in one transaction

Implementation Supplement, 16.10: [`002_attempt_journal.sql`](002_attempt_journal.sql) is applied after `001`, **beforehand**. Migration takes `ACCESS EXCLUSIVE` to Attempts and their journal, requires both tables to be empty and refuses `23514` if history already exists. Backfill and an update to the existing store are not implemented; the current line is not issued as a restored log. This is the same conformance profile of the historical package, without connecting to Go CLI.

`AFTER INSERT OR UPDATE` records genesis with `seq=0` and each state change to an existing `pipeline_audit.attempt_transitions`. `seq=state_version`; the transition continues with **Attempt, the old version and the old state**. If the log entry error rolls back the entire operator of the projection change. Diagnostic UPDATE without a change of state does not create a transition. FSM, Guard, dispatch and verdict-proof rules still check `001` and historical package. `002` doesn't weaken them.

The trigger writes from `pipeline_owner`, with fixed `search_path` and full table names; the direct function call is closed. Runtime is stripped of INSERT/UPDATE/DELETE/TRUNCATE journal (`42501`); auditor and backup retain SELECT. The historical append-only trigger continues to reject UPDATE/DELETE even in the owner (`55000`). Owner/superuser and independent WORM-export remain outside this protection. `actor_epoch` is epoch from projection, and event/reason describes a change in the database; they do not certify the author or replace proof.

The **The transaction contract:** caller executes UPDATE with the expected state and version, checks the number of rows, and completes COMMIT. Recording the log follows UPDATE automatically; the second INSERT from the caller is no longer needed and is prohibited. The return of UPDATE does not mean COMMIT. For the external I/O, there remains the same obligation to first fix `may_have_been_sent`. Losing a response to COMMIT does not allow Effect to be repeated; it is not a validation of an external dispatch.

Acceptance `002`: **4 expected RED, 14/14 mutants, 18/18 GREEN**, all **15 `001` scripts and two historical SQL regressions**. Separate LOGIN s test both CAS race outcomes under the READ COMMITTED with a lock server check: COMMIT winner leaves waiting 0 lines; The ROLLBACK allows it to complete a single transition. Checked independent Attempts, ROLLBACK, savepoint, log failure in the operator with two Attempts and backend completion to COMMIT. This is the author's self-review Implementation; independent rechecking is not declared. [Report and limitations](../../handoff/ARCHIVE.en.md#handoff-implementation-attempt-journal-2026-10-16.md).

<a id="003-выбранный-witness-proof-cas-и-повтор-завершения"></a>

### 003: selected Witness proof, CAS and completion replay

Implementation DLC: [`003_witness_finalize.sql`](003_witness_finalize.sql) is placed after `001`/`002`, before the first Attempt. Installation on a non-empty table is rejected by `23514` with no remaining DDL/ACL. API available only by Controller:

```sql
SELECT * FROM pipeline_api.finalize_witness_attempt(
    :attempt_id, :expected_state, :expected_version, :verification_id
);
```

Caller transmits a specific `verification_id`; final state does not transmit. `matches/verified/observed/present` gives `succeeded`, `currently_absent/absent` gives `reconciled_absent`. The Proof must refer to this Attempt and have the current recorded valid valid validation. Another valid record of the same attempt does not legitimize the selected unchecked/unverifiable/invalid proof or proof of another Attempt. Verification remains metadata gate from the historical package, not cryptography.

| result | Meaning. |
|---|---|
| `applied` | Projection, log transition and selected proof are recorded in the current transaction; caller still has to complete COMMIT |
| `replayed` | Same initial expected state/version and proof have already completed Attempt; saved historical result returned |
| `conflict` | Expectations are not matched or another proof/expectation is already saved; no changes are made. |
| `not_found` | Attempt not available; no changes |

`witness_finalizations` invariably links Attempt, its log transition, `verification_id` and specific `signature_check_id`. First, UPDATE creates a transition through `002`, then write proof with immediate FK. `SET CONSTRAINTS ALL IMMEDIATE`, let's say. The error of any step rolls back all three components. Runtime cannot write a table directly. The direct writer transition to these two terminal states is closed; the new API runs from `pipeline_owner`. Owner/superuser remains outside this boundary.

API only supports **READ COMMITTED**, while other isolation levels reject `22023`. It blocks Attempt FOR UPDATE, selected evidence FOR UPDATE and strings trust_state, store_metadata, witness_keys FOR SHARE to COMMIT. This is consistent with existing signature check record locks and trust metadata changes: after waiting, the check is performed on current data. The finalizers separates the shared locks. Timeout / Error requires you to complete the transaction and restore the result; the application must specify limited lock/statement/idle-in-transaction timeouts. The industrial profile of LOGIN is not established by this conformance-slice.

**Replay is not a new resolution:**, after revoke API, returns the fact of completion by exact previous arguments. New mutations and external validation require their ongoing verifications. The application’s discarding of the response after autocommit and repeating the same arguments were tested; the loss of the COMMIT network packet and the crash PostgreSQL were not modeled.

Acceptance: **2 expected RED, 14/14 mutants, 23/23 GREEN, 31/31 regressions**: 12 compatible `001` scripts, 17 journal scripts and two historical SQL sets. The three older direct writer-success/absence scenarios have been replaced with explicit API proof, binding and terminal immutability checks. There are **7 Server Lock Barriers** new races: two orders of finalizers; changing key/bundle/epoch/invalid-check before completion; completing before revoke. The change of epoch is the privileged fixture, not the new SecurityOperator API. [Report and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-witness-finalize-2026-10-16.md).

<a id="дополнение-rollback-доверия-concurrent-replay-и-check-binding"></a>

#### rollback Trust, Concurrent Replay and Check binding

After `fac189d`, a separate loader [`finalize_recovery.py`](../../conformance/operationstore/postgresql/finalize_recovery.py) adds seven scenarios and two mutants to the original profile. SQL and the previous runners do not change. Reception: **2 RED, 16/16 mutants, 30/30 GREEN, 31/31 regressions**, all previous cases saved.

Added four pending trust-change ROLLBACK, two competitive identical calls (COMMIT → replayed, ROLLBACK → applied), and a validation of the selected signature_check_id on another valid valid validation of the other Attempt. The new scripts have six additional server lock barriers. The two new mutants demonstrate an incorrect replay result and the preservation of someone else's check with the correct terminal state; it is not claimed that they passed the entire previous set. [Handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-finalize-recovery-2026-10-16.md).

A separate [new-store specification](../../handoff/ARCHIVE.en.md#witness-finalization-store-boundary-implementation-2026-10-16.md) distinguishes between stable command, current access key and historical read, links Operation /Effect/Attempt CAS, scope/lease and common gate. This is TARGET with no new ports, runtime, or accepted schema. Extended historical run does not check its matrix FZ-01... 20.

<a id="воспроизведение"></a>

### Reproduction

We need Python 3 and Docker. The image is the same fixed digest PostgreSQL 18.6 as the [SQL - Gate cores](../dispatchgate/README.en.md); the runner does not download it.

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
```

For `001` + `002`, in a separate new catalog:

```sh
python3 -I -B conformance/operationstore/postgresql/journal.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py ATTEMPT-JOURNAL-implementation-2026-10-16-evidence --file audit.py --output tmp/ATTEMPT-JOURNAL-implementation-2026-10-16-evidence-runner
```

For `001` + `002` + `003`, in the new directory:

```sh
python3 -I -B conformance/operationstore/postgresql/finalize.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-implementation-2026-10-16-evidence-runner
```

Extended recovery profile, in the new catalog:

```sh
python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence-runner
```

The `finalize.py` uses the same isolated test environment, puts three migrations in front of fixture and shoots precise inputs. Its RED on the `002` shows direct writer-success/absence. Installation /ACL/NULL UUID additionally tested [`probe.py`](../../handoff/ARCHIVE.en.md#witness-finalize-implementation-2026-10-16-evidence) in a separate container. This script uses a new fixed `probe` directory next to it and refuses if the directory already exists; saved results are not overwritten.

`journal.py` reuses test environment and `check.py` scenarios, sets migrations before fixture, and stores accurate snapshot of all SQL/Python inputs. His four RED s on the `001` show no genesis and transitions, direct fake INSERT and projection independence from log failure. The `--red-only` only starts this phase. The mutant is counted by its oracle and SQLSTATE: two enhanced positive path checks are called exact failure. timeout, setup or other error does not kill. `audit.py` checks saved hashes, SQLSTATE and lock barriers, does not run Docker and does not replace live runs.

Runner `check.py` creates its own container without a network or ports. The database templates are collected as follows: 28.09 packet, fixture 13.09-subset combed, Witness key, then `001`. Each script runs in a separate copy of the template via LOGIN `opstore_writer`, `opstore_controller` and `opstore_witness`. Its phases:

1. **RED.** For forbidden records, the base without migration must have a **accept** operator (SQLSTATE 00000), and the scenario must fail its oracle. `expiry_derived` checks for another defect: late submit already receives 23514, but once rejected the request is mistakenly read as issued. RED status does not imply acceptance of late evidence. The reinforced set contains 12 demonstrations of 11 records and 1 incorrect derived status.
2. **Mutants.** Altered migration must fail its named oracle: accept a forbidden entry, reject an acceptable path, or issue an incorrect status. `no_effect_witness_ignored` makes the rule stricter and is tested in a positive way. Setup/timeout or rejection for any other reason is not considered mutant killing.
3. **GREEN.** All scenarios take place on unchanged migration, including positive pathways to `succeeded`, `reconciled_absent`, `failed_no_effect` and repeat after NO_EFFECT.
4. **Regression.** Tests 22.09 and 28.09 are completed after the migration.

<a id="004-evidence-этого-target-и-после-dispatch"></a>

### 004: evidence of this target and after sending

The Reviewer slice, 22.10.2026, closes FW-01/FW-02 [freelance](../../handoff/ARCHIVE.en.md#review-reviewer-journal-finalize-k24-2026-10-22.md) for the R2 trigger from `001`. [`004_witness_evidence_binding.sql`](004_witness_evidence_binding.sql) is placed after `001`/`002`/`003`; existing strings are not rewritten, DDL is executed under the `SHARE ROW EXCLUSIVE` lock of the Attempts table.

The private predicate `pipeline_audit.witness_evidence_bound(attempt, verification)` is true only if the evidence responds to the challenge of this attempt, observes `resource_id` of its Effect, and the challenge is issued by **later** of the first transition of the journal `executing → verifying/indeterminate`. Time magazine puts the trigger `002`; `dispatched_at` from the writer is not used. R2 requires a predicate in all three Witness branches. The receipt branch for `failed_no_effect` has not changed.

Closed: The Witness response received before or during sending, as well as the answer about another Deployment, no longer closes the attempt as `failed_no_effect`, does not open the retry of the same Effect, and does not allow `003` to output `succeeded`/`reconciled_absent`.

No. `005` remains open to the owner `003`: R2 check out **anyone** The second time the proof is attached, the same sentence `finalize_witness_attempt` saves the selected non-attached proof (information scenario) `selected_gap`). Correction – Call a predicate for the selected `p_verification_id`. FW-03 (`expected_digest` to Effect) and FW-04 (freshness/last response) are not solved. It's supposed to be a monotonous DB watch. A request sent after timeout indeterminate SQL does not distinguish between fencing executor.

Runner `binding.py` checks: RED on `001–003` (6 scenarios), 5 mutants, GREEN (9), regression of all `001`/`002`/`003` scripts and 22.09/28.09 tests. [Report.](../../handoff/ARCHIVE.en.md#handoff-reviewer-witness-evidence-binding-2026-10-22.md).

<a id="005-привязка-именно-выбранного-proof"></a>

### 005: the binding of the selected proof

The implementation add-on to `004`: [`005_selected_witness_binding.sql`](005_selected_witness_binding.sql) is installed after `001–004`, before the first Attempt is created. Under `ACCESS EXCLUSIVE` checks for the presence of a private predicate `004` and an empty Attempts table; failure - `23514`. Online upgrade and correction of previous terminal lines are not implemented.

In `finalize_witness_attempt`, a `witness_evidence_bound(p_attempt_id,p_verification_id)` call is added after receiving the selected evidence. Having another suitable proof no longer allows you to save an early proof or proof about another Deployment. Failure does not change Attempt, the log and the saved ending. The rest of the body functions, owner, rights, CAS, trust locks and historical replay are saved from `003`.

The common boundary of `004/005` is the first exit from executing. Evidence, requested after indeterminate, can be used in reconciling. This is not the “last answer” rule or a window of freshness. FW-03/FW-04 remains open. Repeating an already saved completion returns the historical result and does not reauthorize the proof.

RT-01 is closed with the addition `006` (`275725e`): the purpose and identity of the already created Effect are immutable. The guard `005` itself requires this protection; on a chain without a `006` writer, it can still retarget the Effect. Independent acceptance in [review of Implementation](../../handoff/ARCHIVE.en.md#review-implementation-effect-identity-2026-10-22.md). TI-01 remains open: the original purpose and Guard can be written in circumvention of the accepted intention/plan; see section `006` below.

```sh
python3 -I -B conformance/operationstore/postgresql/selected_binding.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence --file probe.py --output tmp/SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence-runner
```

The first runner requires a refusal for the selected unbound proof when the same attempt already has another tied proof of the same verdict; checks for an accurate SQLSTATE, diagnostic message, and data immutability. The second checks installation failures and the previous seven recovery scenarios on `001–005`. [Report and acceptance limits](../../handoff/ARCHIVE.en.md#handoff-implementation-selected-witness-binding-2026-10-22.md). [Independent `004` recheck](../../handoff/ARCHIVE.en.md#review-implementation-witness-evidence-binding-2026-10-22.md).

<a id="006-неизменяемая-цель-effect"></a>

### 006: the immutable objective of Effect

Reviewer slice for RT-01: [`006_effect_identity_immutable.sql`](006_effect_identity_immutable.sql) is set after `004` (and `005`) under `SHARE ROW EXCLUSIVE` to `effects`; without `004` fails from `23514` to DDL. The `effect_identity_immutable` trigger allows only `state`, `state_version` and `updated_at` to be changed in `pipeline_core.effects` (allowlist: a new column is unchanged until it is entered). Any other change by any role, including the owner and superuser, is deflected from `23514 effect identity is immutable`, and the modified columns are listed in DETAIL. Without this, the writer could retarget Effect, and the predicate `004` along with guard `005` took proof of an alien Deployment. Substitution, registered before installation, is not detected.

```sh
python3 -I -B conformance/operationstore/postgresql/effect_identity.py --output <новый каталог>
```

Runner shows RED on `001–005` for three RT-01 tracks, changing each identity column and super-user substitution; kills 5 mutants by a named oracle. GREEN – on `001–006`, the swap routes – also on `001–004+006`. The regression includes all `001–005` scenarios, `003` recovery and 22.09/28.09 historical tests. `004` scripts go without `005` because `005` fails earlier and with its diagnosis. [Report.](../../handoff/ARCHIVE.en.md#handoff-reviewer-effect-identity-2026-10-22.md). [Independent Review of Implementation](../../handoff/ARCHIVE.en.md#review-implementation-effect-identity-2026-10-22.md) on `03f8675`: `006` accepted for historical profile, RT-01 closed. Repeat runner and additional probe (new column, exact DETAIL, function bytes) - exit 0.

`006` only covers **change** targets. Writer can still use **create** Effect for an arbitrary purpose: an off-plan resource added to the adopted plan or a Deployment of the same name on another cluster. He can insert a Guard solution. This is TI-01 (High, owner of Implementation). [goal-study](../../handoff/ARCHIVE.en.md#review-reviewer-target-integrity-2026-10-22.md). Therefore, `004–006` proves "proof of the recorded purpose of this Effect" rather than "about the correct goal." There are negative tests of the current chain: direct recording of runtime roles in Witness tables and attempts to bypass triggers (`session_replication_role`, `DISABLE TRIGGER`, `CREATE TRIGGER`) get `42501`.

<a id="007-scoped-admission-и-печать-плана-ti-01"></a>

### 007: scoped admission and plan printing (TI-01)

[`007_plan_admission.sql`](007_plan_admission.sql) implements a narrow boundary on the historical conformance scheme `001–006`. GREEN author’s checks, an independent review of the implementation is expected; TI-01 is not closed yet. [Contract with PB-01 Answers... PB-07](../../handoff/ARCHIVE.en.md#plan-admission-store-boundary-implementation-2026-10-22.md), [evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-plan-admission-2026-10-23.md). Claims of available writer crawling in the previous sections refer to a profile up to `007`.

The platform registers scope (owner/cluster/namespace) and real LOGIN with a single purpose. The new NOLOGIN groups are `pipeline_intake`, `pipeline_planner`, `pipeline_observer`, and `pipeline_guard`. worker uses `pipeline_writer`. Each API checks `SESSION_USER` against a closed registry. Runtime is devoid of raw DML in intent/plan/resource/cluster/session/run/Operation/Effect/Attempt/binding, observation and guard. Membership, SET ROLE and GUC are not substitutes for registry.

API takes intent, creates scoped session, prepares/complement/prints plan, outputs Effect from item, offers Attempt, records observation and Guard, performs CAS reserve/marker/classification or cancels Operation. The head lock blocks new work on the old revision. After seal inventory is unchanged; digests is calculated by the server. There is no more than one Effect item. The repeat rule remains the new Attempt rule of the same Effect. Guard is associated with artifact authorization and policy intention, fresh observation and computed digests; these links are re-checked before the reserve/marker. Owned Update saves container/binding/UID/RV and waits for the current trust/key.

```sh
python3 -I -B conformance/operationstore/postgresql/admission.py --mutants --output <новый каталог>
python3 -I -B conformance/operationstore/postgresql/admission_extra.py --output <другой новый каталог>
```

Runner creates PostgreSQL without external endpoint and removes its container. The first set is 52 GREEN and 20 killed mutants; the second is 10 GREEN and 3 failure installation. The pre-probe `001–006` repeated seven erroneous tracks and successful legal controls (a total of eight go to executing). The positive path uses the individual LOGIN/API and the real SQL Witness submit/check/finalize; signature bytes remain metadata - fixture. Admin is used only for bootstrap/fault injection, not in place of Guard API.

Operator-only installation on selected disposable test environment, after `006` and `005`, with previous writers stopped and no unfinished historical dispatch. The error rolls back DDL and ACL. Old plans do not receive seal, old rows do not automatically qualify. FK has been added to the new Effects with `NOT VALID`, and the historical lines have not been rewritten. It's not an online upgrade. The former Go writer baselines use a profile up to `007`; the production wiring of the new API is not yet available. Selected working session API worker/observer from platform-owned cluster/scope, before the owner responds to this option.

The Seal and SQL marker are not external I/O. resolution; these release signatures, TLS pin/PEP, general gate/hold/scoped lease integration, FW-03/FW-04 and industrial migration remain separate tasks. The old broad reading rights do not prove scoped confidentiality. The global fence of the historical circuit is not replaced by scoped lease.

<a id="008-authorizer-и-platform-fence-ad-01ad-02"></a>

### 008: Authorizer and platform fence (AD-01/AD-02)

[`008_admission_authority.sql`](008_admission_authority.sql) is set after `007`. Closes runtime raw DML in `pipeline_security`, `evidence_objects`, fence/epochs and access to sequence epoch. `pipeline_authorizer` and `pipeline_coordinator` are separate roles and purpose/scope in the registry; an extra EXECUTE in the writer does not replace them. [Handoff and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-admission-authority-2026-10-23.md).

Authorizer records metadata external DSSE checks on operator-owned mirror bundle `release_authority`: pin/version, active/current policy, one signer and limited term. Precise envelope/payload bytes are maintained. SQL does not verify the signature or meaning of JSON; the true Go verifier and independent PEP are still TARGET. The first profile rejects multi-signer policies. Substitutions already recorded before installation are not detected. Test bytes are not real DSSE proof.

The Coordinator performs CAS advance/renew of the global historical era and server-timed lease, with atomic stable-command receipt. Replay does not extend lease. Marker is serialized with rotation/renewal via fence/epoch locks. This is not scoped production lease. Worker A no longer operates a global fence.

```sh
python3 -I -B conformance/operationstore/postgresql/admission_authority.py --output <новый каталог>
```

The author's result is 2 RED on `007`, 15 GREEN, 4 mutants, 55 regressions on `008`, 1 installation failure without `007`; all containers removed, exit 0. An independent replay is expected. TI-01 stays open on AD-03...AD-05: the ephemeral session is still linked to the plan in `007`, the lifecycle denial/cancel/status requires the next cut on `a20c0c1` solutions.

AD-06 remains trust boundary: worker inserts the final no-effect receipt and can open the retry of the same Effect. The target Executor performs a conditional record: owned Update by UID / `resourceVersion`, Create only in the absence of an object. This SQL-test environment Kubernetes does not cause and does not prove these preconditions. Completion proof B09 is not closed by the observation of previous RV.

<a id="009-release-scopecurrent-pin-и-явный-platform-coordinator"></a>

### 009: release scope/current pin and explicit platform coordinator

[`009_release_authorization_scope.sql`](009_release_authorization_scope.sql) fixes AU-01/AU-02/AU-03 from the re-review of `008`. Installation after `008` on disposable test environment stopped without admitted intentions. Old core rows are retained; legacy authorization without release_checks does not qualify. Attempt to install already accepted intent fails transactionally.

Intake outputs the registered scope from owner/cluster/namespace and requires an Authorizer verification of the same area at the current pin, policy, signer, trust epoch and deadline. Guard repeats this test on record/reserve/marker. Removed arbitrary 10-minute freshness ArtifactAuthorization: valid_until is equal to the declared signed notAfter within the signer term. signature verification /meaning DSSE and matching the predicate to the target intent remains the task of Go verifier/PEP.

A separate operator-owned platform_coordinators entry is required for a global fence; one coordinator-purpose workspace is not enough. The dedicated platform scope is used, the scoped epochs/leases is still TARGET. Moving helpers and the new registry are cleared of all actual ACL, including direct LOGIN grants and DEFAULT PRIVILEGES, then issued only to public API permissions.

```sh
python3 -I -B conformance/operationstore/postgresql/release_scope.py --output <новый каталог>
```

Author's result: 3 RED on `008`, 17 GREEN, 6 mutants, 70 regressions on `001–009`; two additional ACL RED/GREEN and two installation failures. General gate 11/11; GitHub-hosted run was not observed due to lack of access to API. [Handoff and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-release-scope-2026-10-26.md). `009` independent acceptance completed in `f0b1b1e`: AU-01... AU-03 closed. TI-01 remains open. AD-03/AD-04/AD-05, per-Attempt coordinator sessions and the new Operation outcome are not yet included in this section.

<a id="010-закрытие-допуска-отдельно-от-исхода-operation-ad-05"></a>

### 010: Closing the tolerance separately from the outcome of Operation (AD-05)

[`010_operation_outcome.sql`](010_operation_outcome.sql) is set after `009` without accepted plans. `operation_closures` is the first cause of cancellation/replacement. The possibly unclassified Attempt leaves the public status of `indeterminate` without terminal_at. Selected Witness finalization atomically updates the outcome of Operation; late cancellation does not erase success, and current absence does not mean historic NO_EFFECT.

Public step/finalizer wrappers take head → Operation → plan → Attempt; previous implementations remain private. The actual straight and default ACL are removed, then the public API is issued only by the writer/controller capability. A projection error rolls back Attempt, a log, and selected proof in a single transaction. Installation failure saves the original definitions, OID, owner, ACL and triggers. This is an offline metadata profile, not a production upgrade or a signed outcome.

```sh
python3 -I -B conformance/operationstore/postgresql/operation_outcome.py --output <новый каталог>
```

Author's summary: 2 RED on `009`, 26 GREEN, 7 mutants of behavior/rights, 85 regressions, 3 installation verification and 3 their mutant; current gate 11/11, actionlint exit 0. Workflow contains a separate runner step; hosted run was not executed. Independent acceptance of AD-05 is performed by Reviewer in `afd1b29`. AD-03/AD-04 and FSM Attempt are not changed. [Handoff and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-operation-outcome-2026-10-26.md).

<a id="011-owner-search_path-и-регистрация-роли-по-oid"></a>

### 011: Owner search_path and Role Registration in OID

[`011_authority_hygiene.sql`](011_authority_hygiene.sql) is applied after `010` without accepted plans. The operator qualifies the current principal/platform entries by role_oid; this is not a reconstruction of the missing story. Runtime should be the same as SESSION_USER name and OID. The renaming closes access, the recreated role does not inherit the previous entry. Platform OID is validated separately, and NAME-only legacy session body is closed private ACL.

All functions of the five managed schemas, regardless of owner, including invoker helpers and triggers, receive pg_catalog first, pg_temp last; only trusted managed schemas are retained. revocation TEMPORARY in PUBLIC is a separate duty of bootstrap for each database. The Shadow test intentionally returns TEMP for an amplified negative scenario.

```sh
python3 -I -B conformance/operationstore/postgresql/authority_hygiene.py --output <новый каталог>
```

The author's result after correction HY-01 (`6819f93`): 4 RED on `010`, 7 GREEN, 8 mutants (including the former filter pipeline_owner), 4 installation, 111 regressions; general gate 11/11, actionlint exit 0. New CI step added; hosted run not observed. Independent acceptance of `011` is expected. AD-03/AD-04, a new shared store, crypto and the role of OID in a separate gate profile are not covered by this migration. [Handoff and evidence](../../handoff/ARCHIVE.en.md#handoff-implementation-authority-hygiene-2026-10-26.md).

<a id="границы"></a>

### Boundaries

- Receipt writes `pipeline_writer` itself, so R2 for `failed_no_effect` catches the process of missing the proof rather than the malicious writer. `evidence_signature_valid` is a Controller recorded verification, not a database cryptography (I31).
- In `001`, there is no communication with `attempt_transitions`. `002` closes state/state_version, but does not fully replay all Attempt fields, typed causes and evidence.
- The `002` tested two outcomes of a single CAS race under the READ COMMITTED and independent Attempts. CAS remains behind the challenger; the full set of FSM, store/scope/lease contract races and other isolation levels are not covered.
- Completion backend to COMMIT is verified; crash PostgreSQL/host, WAL durability and loss of response to COMMIT are not verified.
- `003` only implements two Witness verdicts. API of the remaining outcomes, scope/store/lease authorization, full replay fields and industrial migration remain TARGET. The `003` race set is limited to the listed orders, not all combinations of confidence changes.
- The `003` failure rolls back the SQL operator; there is no separate durable /security incidents bounce log here.
- `reconciled_absent` in this profile always requires Witness; there is no unobserved variant.
- TRUNCATE of new and old journals is closed only by rights, as in 12.09: line triggers.

<a id="012-устойчивый-план-session-attempt-и-coordinator-cancellation"></a>

### 012: Sustainable plan, session Attempt and coordinator cancellation

[`012_attempt_sessions.sql`](012_attempt_sessions.sql) implements the AD-03/AD-04 owner’s decision from 26.10.2026 on top of the adopted `011`. The v2 plan does not contain the ephemeral session/epoch; coordinator issues a grant with OID issuer/beneficiary. Each physical Attempt has a separate immutable session, a new Guard and an epoch binding. One plan on the revision is saved.

`cancel_admitted_attempt(uuid,bigint,bigint,text)` available coordinator/platform for `proposed` и `reserved`. Compatible `cancel_proposed_attempt` remains strictly for `proposed`. Worker only completes recorded Deny/NoOp via `finish_admitted_attempt`; universal `RecoveryBeforeDispatch` is deleted. Both cancellations check current epoch/CAS, `not_committed`, priority Deny/NoOp and cause predicate by clock/epoch/head database under the same head → Operation → plan → Attempt → fence locks that reserve.

| Reference state | Technical reasons | The ultimate causes |
|---|---|---|
| proposed | SessionExpiredBeforeReserve, EpochChangedBeforeReserve, GuardAllowExpiredBeforeReserve | AuthorizationExpiredBeforeReserve, OperationCancelled, OperationSuperseded |
| reserved | SessionExpiredBeforeDispatch, EpochChangedBeforeDispatch, GuardAllowExpiredBeforeDispatch | AuthorizationExpiredBeforeDispatch, OperationCancelled, OperationSuperseded |

A technical cancellation permits a fresh Attempt/session/Guard. Terminal reasons forbid new Attempt. `OperationSuperseded` requires the head of the N+1 revision; one closure record is not enough. Authorization expiration is displayed as `rejected` in `pipeline_api.operation_status`; the historical string Operation stores `cancelled` with the exact cause, without changing the old CHECK. SE-02: The technical reason is rejected if authorization has already expired, there is a closure or the head has switched to N+ 1: a clear end cause is required. `reject_expired_operation(OperationID, expected_version, expected_epoch)` is available in coordinator/platform with expired authorization and no live Attempt. Every previously sent Attempt must be `failed_no_effect`; unspecified or otherwise sent work blocks the failure. Under head → Operation → plan → fence locks, she writes immutable `operation_rejections`, closure and public `rejected` atomically. Rejection prior to the first Attempt and relinquishment after technical cancellation no longer require changing the history of Attempt. The marker for `failed_no_effect` is stored as history; such a refusal terminates the right to the next reserve, does not declare the past Attempt unsent. In a mixed history with UNKNOWN, denial is prohibited; proven outcomes are not rewritten. This is API cleanup, not an automatic expiry tracking process.

Abolition, Proof, Journal and Atomic Projection. Guard is not recorded after cancellation. Go FSM, diagram 09 and SQL FSM retain common transitions. `effect.Replay` receives `proposed → cancelled`.

SE-01: runtime is deprived of DML on budget_accounts, budget_reservations, recovery_episodes and cooldowns, including direct LOGIN/column grants. Receipt is permissible only after the marker and from the real LOGIN/OID anchored worker. That doesn't prove external effect. The owner’s decision from 28.10 is a variant of 2: reservations and budget withdrawals remain TARGET. fixture reserve after cancellation remains reserved; reserved_value is not decreasing. This is not claimed to be a fulfilled guarantee.

attempt_sessions.py has been added to CI. Predecessor RED of both solutions is read from immutable evidence packages with SHA-256 verification. Git history native runner is not required. `--only name[,name]` runs a subset, not the entire profile. The presence of a separate aprime_gate is rejected until qualified ledger binding: general runtime circuit, PEP/TLS/Ed25519/DSSE, scoped lease/HA this migration does not implement. `001–011` and previous evidence have not been rewritten. [First decision](../../handoff/ARCHIVE.en.md#handoff-implementation-attempt-sessions-2026-10-26.md); [matrix and SE-01](../../handoff/ARCHIVE.en.md#handoff-implementation-cancellation-matrix-2026-10-28.md); [Operation and SE-02 failure](../../handoff/ARCHIVE.en.md#handoff-implementation-operation-expiry-2026-10-28.md).

The historic bootstrap after `012` does not restart: it restores the broad rights of `pipeline_writer`. Native runner checks the catalog of its disposable test environment, including column grants.

SE-03: [failure after proven failed_no_effect](../../handoff/ARCHIVE.en.md#handoff-implementation-no-effect-expiry-2026-10-28.md) retains the previous sending and proof, terminating only further admission.


<a id="новый-runtime-collection-profile-013"></a>

### New runtime collection profile (013)

`013_observation_bytes.sql` adds after 012 scoped/OID Witness gateway and immutable payload/envelope bytes for real Go processes. The old `submit_evidence` retains historical profiles but refuses the new `deployment-read-v1`/`aprime-observation/v1` profile; the new gateway checks nonce, DB expiry, scope/key and atomically stores bytes and proof. Terminal finalization is prohibited until FW-04, including legacy-shaped proof without byte row. It is a functional profile over the historical chain, not a single production installer. SQL itself does not check for Ed25519.

The code, verified boundaries and NOT RUN kind/govulncheck are in [handoff runtime](../../handoff/ARCHIVE.en.md#handoff-implementation-witness-runtime-2026-10-28.md); launch is in [conformance/observation](../../conformance/observation/README.en.md).

<a id="captured-response-и-last-issued-inspection-016"></a>

### Captured response and last-issued inspection (016)

`016_observation_matching.sql` is installed after `013–015` on a clearly owned, quiescent store without the previous v1 collection challenges. Adds immutable exact response bytes with atomic record signed answer and scoped per-Attempt ordinal. Latest-issued read does not select the old favorable proof if new unanswered, invalid or without body. Issuance uses NO KEY UPDATE compatible with FK KEY SHARE; inspection is SHARE. SQL is not a substitute for signature verification and the comparison of desired fields. The `013` ban on terminal finalization collection profile is maintained. [Profile and reproduction](../../conformance/observationmatch/README.en.md).

<a id="typed-nonterminal-selection-017"></a>

### Typed nonterminal selection (017)

`017_observation_selection.sql` after 016 adds immutable metadata selection and per-Attempt head/version. Scoped Controller API repeats the latest-round, Attempt /Operation/epoch/selection CAS and freshness under parent/Attempt/evidence / trust locks; the application reverts the actual signature/body in the same transaction. Stable ID supports read-only recovery of lost COMMIT reply. This is not terminal proof: Attempt /Operation, budgets/holds and ResourceBinding are not changed, the ban of 013 is preserved. SQL metadata does not replace cryptography. [Contract and reproduction](../../conformance/observationselection/README.en.md).

<a id="qualified-observed-absence-terminal-consumer-018"></a>

### Qualified observed-absence terminal consumer (018)

`018_observed_absence_finalization.sql` after 017 allows only the new qualified verification → reconciled_absent path: exact current selection, actual application signature/body recheck and SQL currentness/CAS under one terminal transaction. State/journal/Operation projection, signature check and both atomic proof records. Old Raw Collection API is still failing without a new qualified record. Attempt retains NO KEY UPDATE compatible with FK KEY SHARE queued issuer. No historical NO_EFFECT, same-Effect retry, UID binding, hold/budget refund or external attestation. Existing SQL 001 – 017 sources and evidence are unchanged. [Contract and reproduction](../../conformance/absencefinalization/README.en.md).

<a id="unsigned-outcome-preparation-reader-019"></a>

### Unsigned outcome preparation reader (019)

`019_absence_outcome_read.sql` after 018 adds only scoped Controller RC read API for qualified reconciled_absent proof. Checks terminal journal, selected proof/head/latest round, current trust /check/freshness and returns exact bytes + frozen admitted context. Actual signature and independently retained CI context are re-checked by Go consumer. SQL 001 – 018 sources are not changed. No record of status/certification, signer, KMS, retry, release hold or refund. [Contract and reproduction](../../conformance/outcomepreparation/README.en.md).

<a id="outcome-authority-and-exact-payload-freeze-020"></a>

### Outcome authority and exact payload freeze (020)

`020_outcome_authority_freeze.sql` adds separate outcome SecurityOperator LOGIN/OID/scope, epoch/revision/policy mirror and immutable payload + audit event on Attempt. Actual external root/Witness/CI verification is performed by Go under RC locks. SQL compares context/raw bytes, payload SHA-256 and exact DSSE PAE SHA-256; equal replay saves the first issuedAt and canonical command, conflict fails. Authority rotation/revoke is serialized via head SHARE to payload COMMIT and does not change the Witness /artifact epoch. Historical lookup after lost COMMIT does not issue signing permission. KMS/signed envelope/publication is not yet available. SQL 001 - 019 sources and historical evidence are not changed. [Contract and reproduction](../../conformance/outcomefreeze/README.en.md).

<a id="marker-backed-outcome-kms-signing-021"></a>

### Marker-backed outcome KMS signing (021)

`021_outcome_kms_signing.sql` adds a separate signer capability, a one-time funded outcome SecurityOperator round limit, an immutable write-ahead marker with two possible KMS contacts and one accepted envelope + audit event on Attempt. A confirmed COMMIT marker precedes I/O; loss of response does not return the limit and does not allow repeated I/O over the same marker. Explicit retry can only sign the same frozen bytes. Go repeats actual root/Witness/CI/frozen-byte checks, KMS SPKI correspondence and ECDSA/DSSE verification under RC locks to acceptance COMMIT. SQL labels are not cryptographic. Historical envelope lookup does not issue a signing grant or current CI assurance. SQL 001 – 020 sources are unchanged; offline CI consumer/publication remains a separate gate. [Contract and reproduction](../../conformance/outcomesign/README.en.md).
<a id="022-trust-state-publication"></a>

## 022 trust-state publication

`022_trust_state_publication.sql` adds owner-enrolled immutable streams, actual LOGIN/OID/stream publisher enrollment, scoped Witness revokers, and an atomic SecurityOperator event outbox. Only revoked/suspected snapshots can be published by the separate one-shot Go service. Original root crypto, current source rechecks and durable monotonic local delivery are mandatory at use; SQL labels alone authenticate no signature. See `conformance/truststatepublish/README.md` and `handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md` for provisioning and limits.

<a id="036-первая-приёмка-secureworkload"></a>

### 036. First SecureWorkload reception

A registered LOGIN with the role of `pipeline_secureworkload_intake` receives a policy and stored release context for re-validation in Go. Through `pipeline_api.admit_secureworkload`, it atomically records the accepted intent and observed UID and generation. During the lifetime of the query domain, the pair “control domain, clientRequestID” and the issue envelope may correspond to only one such reception. The history of normal acceptance scheme saves without adding UID retroactively.

The scheduler assigns Operation ID at a later date. `pipeline_api.read_secureworkload_operation` reads intent and revision communication only in the caller acceptance area. Field composition, positive control, CR re-creation and competitive replays check local test environment. [SQL](036_secureworkload_intake.sql) · [Commands and criteria](../../conformance/releaseadmission/README.en.md#первая-приёмка-secureworkload)

<a id="037-принадлежность-попытки-принятому-поколению"></a>

### 037. Belonging to the Attempt of the Adopted Generation

Once an attempt is made, LOGIN receives `pipeline_api.read_secureworkload_attempt(intent_id, revision, attempt_id)`. The function maps CR's stored origin, sealed plan, operation, effect and acceptance attempt. Returns a public record with these identifiers, UID and generation, storage identity and digest release permissions. For foreign domain or incompatible audits and attempts, `23514` returns.

The stored link is available for historical verification after the next generation is adopted. The issuance of a signed result establishes a separate reading from the 028 scheme under the signer’s account. The status publisher has the file export and rights to the named Kubernetes object. [Migration](037_secureworkload_attempt.sql) · [Verification with separate LOGIN](../../conformance/releaseadmission/README.en.md#попытка-принятой-операции)

<a id="038-закрытие-допуска-при-удалении-зарегистрированного-secureworkload"></a>

### 038. Closing the Admission When Deleting Registered SecureWorkload

The operator assigns a separate LOGIN group `pipeline_secureworkload_retainer` and retains its name, OID, plan and Kubernetes API group in `pipeline_admission.secureworkload_retain_principals`. This role has one application power, the `pipeline_api.retain_secureworkload(store_id, plan_id, observed)` call. The gateway matches the reader’s observation with UID and the first generation of 036, blocks the current revision and operation, and records the first receipt at the same time as the closing. On replay, it returns `already_closed`. When closed earlier, `closed_elsewhere` returns in another way with original authorship. The classification of an attempt remains with the existing projection mechanism. [Migration](038_secureworkload_retain.sql) · [Testing and Account Requirements](../../conformance/releaseadmission/README.en.md#автоматическое-закрытие-допуска-retain)

<a id="039-финализатор-для-зарегистрированного-uid"></a>

### 039. finalizer for registered UID

In the Retain v2 profile, the operator pre-enters the physical cluster, UID, domain, namespace, name and API group into `pipeline_admission.secureworkload_lifecycles`. The insert is serialized with the first take of 036. For a signed `aprime/deployment-template-bytes/v1` profile, SHA-256 is used for exact UTF-8 bytes of `spec.deploymentTemplate` string, including line translations. For a profile that signs all `spec` in the Go JSON representation, the operator specifies its exact name in `full_spec_profile` when registering for UID. The gateway compares the name from the immutable release context and verifies one selected fingerprint. If there is a mismatch, the `blocked` phase is selected. Once the plan is created, the operator links a separate LOGIN and its OID to the plan and the API group through the 038 registry and issues the `pipeline_secureworkload_finalizer` group.

The `pipeline_api.manage_secureworkload_finalizer` gateway uses a registered primary database and an operation state. In phase `pinning`, a new attempt may be proposed. The backup and the first send marker require `pinned` fixed after the original UID with the controller key named GET. When removed, the tolerance of the original plan is closed. Existing budgetary reserves, preparations for shipment, undisassembled attempts and active or quarantine anchorages require a separate decision of their owner. In safe Retain, the primary database retains cause and time in the `releasing` phase. The next GET without the original UID key confirms `released`. Phase and time can be compared to the primary snapshot from local experience. [Scripts and teams](../../conformance/releaseadmission/README.en.md#финализатор-retain-v2)

<a id="040-retain-phase-version"></a>

### 040. Retain phase version

The controller reads the registered plan's phase version on the primary before its named GET. The store compares the version under lock. A changed phase produces a `retry` receipt with the old and current versions. The next reconciliation reads both systems again. Each reconciliation has a 45-second deadline and issues at most one decision and one conditional PATCH. Apply migration 040 and deploy both replicas from the current build.

Deploy migration 040 with both replicas from the current build. A legacy publisher cannot submit an observation without a version. The store can reopen the metadata step for an inherited `released` row when it sees the same terminating UID with the finalizer still present and confirms the original closure and settled work. The first receipt stays intact. A `blocked` plan still needs operator review. [Migration](040_secureworkload_lifecycle_version.sql)

<a id="041-secureworkload-plan"></a>

### 041. SecureWorkload plan preparation

A separate LOGIN with purpose `planner` and role `pipeline_secureworkload_planner` calls `pipeline_api.prepare_secureworkload_plan`. Before admission it returns `Pending`. Under the current revision lock it checks the CR binding, envelope digest and current database policy. Replaying one PlanID returns the same active operation ID. A conflict aborts the transaction. This role cannot append inventory or seal the plan. [Migration](041_secureworkload_plan.sql) · [Operator guide in Russian](../../cmd/aprime-secureworkload-intake/OPERATIONS.md#plan)
