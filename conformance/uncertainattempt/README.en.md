# Recording an uncertain dispatch

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The SQL function moves the first attempt from Executing to Indeterminate and journals the transition when the external effect is still unknown.

**How to interpret the result**

A reread must show the recorded uncertainty. This state alone cannot authorize another mutation.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [writer.sql · write_api.lock_uncertainty_context](writer.sql#L9)

Check or fixture · [run.py · main](run.py#L348)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/uncertainattempt/run.py --help
```

<a id="record"></a>

<a id="первая-запись-неопределённого-исхода"></a>

## First entry of uncertain outcome

**AS-IS, prototype:** SQL `write_api.record_dispatch_uncertainty` retains one junction **Executing → Indeterminate** of the first Attempt. It is a separate overlay over the previous authority/projection/writecontext/initial-attempt fixtures, not production migration and not total `AttemptStore`/`Advance`.

**TESTED:** PostgreSQL 18.6, Go 1.27.1; 38 GREEN scripts, 14/14 negative control, one separate expected RED without adding journal entry. 53 separate databases, 106 server function receipts, 7 confirmed `pg_blocking_pids` barriers, 13 validated download results via real Go Decode/Replay/query. 1207 SQL calls refer to all test environment including setup/observation/negative calls; this is not the number of successful transitions. Author's review.

<a id="узкий-контракт"></a>

### Narrow contract

The call has 16 parameters:

```sql
SELECT write_api.record_dispatch_uncertainty(
  store_uuid, schema_version, canonicalization_version,
  domain_id, placement_id, scope_id, physical_cluster_id,
  worker_id, epoch, operation_id, effect_id, plan_id,
  expected_operation_version, expected_effect_version,
  attempt_id, expected_attempt_version
);
```

The caller trust adapter opens the primary **READ WRITE / READ COMMITTED** transaction with `synchronous_commit=on` limited to lock/idle timeout and saves this profile to COMMIT. In test environment lock timeout 4s, idle transaction timeout 10s. `RETURNS void` completes the SQL call; durable success is only possible after COMMIT. Lost response COMMIT requires a new scoped read/reconciliation, automatic repetition is prohibited. The Runtime Go adapter for this call is not yet available.

A successful challenge requires:

- the actual `SESSION_USER` /OID matched by worker and **separate write grant** of the exact domain/placement/scope; the role of `uncertainty_writer` only allows this entry point, a private helper is not available;
- full store pin and path Placement → parent → Operation → Effect → Plan;
- blocking **gate → claim → Operation → Effect → Attempt**, current holder/epoch, unexpired lease, CAS Operation /Effect/Attempt;
- one Attempt: number 1, version 2, state executing, may_have_been_sent; Effect version 3; zero Receipt /Outcome and no completion
- The three-part journal `BeginAttempt / GuardAllow / DispatchCommitted`. Check the original Input in its entirety, versions, binding, types and non-empty links Guard/Command/Reservation. This check implements only this prefix, arbitrary history SQL does not lose;
- saved Plan /accepted Intent; printable ASCII references are inherited from initial-writer, the keys are native UUID, without aliases;
- registration `active`. Operation can be active/cancelled/superseded, including cancel/superseded flags. Gate can be closed or suspended: the record of uncertainty does not require a new permission to send. Completed/rejected Operation and retired registration are not included in this narrow profile.

SQL itself outputs the base-free `dispatch_uncertain`, Attempt version 3 and Effect version 4. Add exactly one journal entry with worker/epoch/**LOGIN OID** and DB time. Old entries, Guard/Command/Reservation, may_have_been_sent, Operation, gate, claim and proof metadata are saved. Protected checks are repeated before exit, including fresh lease after the last DML/trigger wait.

The cancellation of the operation and the closure of the gate allow classification by [contract § 6.2 / § 7](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) and [gate boundary](../../handoff/ARCHIVE.en.md#dispatch-gate-store-boundary-implementation-2026-10-15.md). The checkpoint private classification has been added; the previous checkpoint **new** Attempt with the mandatory active Operation has not been changed.

| SQLSTATE | Meaning. |
|---|---|
| PDU01 | Inappropriate transaction profile |
| PWC02 | No authority or full key of the /store pin |
| PDU02 | Claim /lease/CAS, registration/Operation or retained context are not suitable |
| PDU03 | Unsupported expected versions/Attempt or corrupted prefix |
| PIA04 | Existing deferred guard spotted sync-off at COMMIT |
| 42501 | No EXECUTE/Private spreadsheet access/SET ROLE rights |

Deferred constraint trigger on UPDATE protects against **casual** post-call `synchronous_commit=off`. It does not seal the profile: the `SET CONSTRAINTS ALL IMMEDIATE; SET LOCAL synchronous_commit=off; COMMIT` path is successfully replicated by a separate boundary case. Preserving the profile until commit remains the responsibility of the trusted adapter. Lease is tested after the last DML, not a separate commit-time hook.

<a id="прогон-и-проверка"></a>

### Run and check

From the root of the repository, with the installed Docker and already existing image:

```sh
python3 -I -B conformance/uncertainattempt/run.py --output /tmp/aprime-uncertainty-new
python3 -I -B conformance/uncertainattempt/verify.py --output /tmp/aprime-uncertainty-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit UNCERTAIN-ATTEMPT
```

The Output Directory should be new. Runner creates only its own `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c` container without network, ports/mounts, downloads and input DB endpoint, then removes it along with volumes. Local trust verifies LOGIN roles, not TLS/password authentication.

The Fixture helper builds the expected Executing/Indeterminate through a real `Effect.Advance` before launching the PostgreSQL; the operator spreads the fields into scalar rows. The initial Guard/Dispatch is **fixtures**, and production writers of these steps are not added. SQL does not receive a caller aggregate, event, basis, next state or journal. Go checks the uploaded read document, including the same-Effect retry ban. This is psql→file→Go, not runtime database/sql writer.

create/update, the same local IDs of different stores, closed/suspended, cancel/supersession, rollback, null/stale keys, other people's LOGIN/missing grant, RO/RR/sync-off, retired/expired/replaced claim and new recovery worker, retained Intent/Plan and eight prefix damages are tested. The new actor does not rewrite the previous prefix. Repeat after commit is rejected. INSERT journal error injection rolls back previously modified projection/version.

Racing: Writer commit/rollback in front of second writer lease expires while waiting for parent and after DML; grant is withdrawn or Operation CAS is changed while the writer waits for gate. Wait is confirmed by the server, the expiration is checked by the DB clock. The Footprint of positive scenarios and rollback are compared across all 16 tables.

14 controls weaken the journal/state/dispatch/Input/counter/actor, history reconciliation, Attempt /Operation/Effect CAS, scope authority and final lease fence; two add incorrect active Operation /open gate requirements. The latter catch a failure of correct classification, not an unauthorized entry. In dangerous controls, the test catches a received call/wrong footprint; not all such transactions are brought to COMMIT. Setup failure, other SQLSTATE, crash and timeout are not counted as detection.

<a id="границы"></a>

### Boundaries

Full `AttemptStore`, generic Advance/retry, immutability production enrollment, Guard/PEP/budget/controller, C5 holds, proof/signature Witness, physical Kubernetes outcome and TCP/HA/WAL loss verification are not included in this cut. The correct prefix confirms the structural consistency of metadata, not the cryptography of Guard/Command, and not that the request was sent. Substitution of the agreed prefix scheme by the operator/owner outside this trust boundary.

Runtime does not have direct DML, and the former journal remains append-only. The Owner/DB server is trusted; all future claim/membership/lifecycle writers are required to follow the same locking order and immutability rules. The complete conformance on PostgreSQL is not achieved. The old fixed cuts of /core did not change.

Next step: narrow Go adapter of this call with zero/reload behavior at unconfirmed commit; then expand the transition family with a separate reception.
