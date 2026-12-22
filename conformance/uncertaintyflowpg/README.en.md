# Recovering from an ambiguous write

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The application flow combines reading, a conditional write and a PostgreSQL reread. It checks both operation and attempt versions.

**How to interpret the result**

Identify the committed entry during recovery. A timeout alone cannot establish the transaction outcome.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [service.go · New](../../internal/aprime/application/uncertainty/service.go#L75)

Check or fixture · [run.py · main](run.py#L64)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --help
```

<a id="record"></a>

<a id="прикладной-сценарий-фиксации-неопределённого-исхода"></a>

## Application scenario of fixation uncertain outcome

AS-IS: `internal/aprime/application/uncertainty.Service` reads one precise attempt through an existing `AttemptQueryService`, outputs a junction through `Effect.Advance`, and invokes its narrow `Writer` once. `uncertaintyport.Adapter` transfers the team to the already proven `uncertaintywriter.Writer`. Older packages and SQL have not been changed. The application package has been moved to 23.10 in `internal/aprime/application/uncertainty`. Previous evidence is checked on a fixed Git revision via the current gate; their inventories/hashes is not changed. Related: adapter → application scenario → application ports/domain.

Profile: Only the first attempt of `executing`, Effect v3/Attempt v2, with the transition to `indeterminate`, v4/v3. Versions come from reading. Caller only transmits AttemptKey, AttemptID, and GateKey; the physical parent remains the statement that SQL checks for stored attachment under lock.

Cancelled or replaced Operation allows classification of possible shipment. A closed gate does not prevent such recording. A new claim can record uncertainty with its own valid key and authority. Inactive registration, expired lease, change of claim or CAS between reading and writing, other people's authority and incorrect parent lead to the failure of SQL.

`Record` returns Effect only after nil writer and context check. This is a confirmed transition projection, not the new snapshot database. On every mistake, the result is zero. `ErrWriteUnconfirmed` accompanies any writer error, including the known SQL failure, and cancellations seen after a call. The cause is stored in the error chain. Such a response does not imply rollback or permission to resend. To recover metadata, the caller separately calls `AttemptQueryService` with a valid key and a suitable context. There is no replay or recovery inside the service. The `Record` repeat after the `indeterminate` is saved gets `ErrUnsupported` to the writer. This is not an idempotent API success rate.

<a id="историческая-приёмка-18102026"></a>

### 18.10.2026's historic take

- PostgreSQL 18.6, Go 1.27.1, pgx 5.11.0, race binary: 20 scripts, 22 PASS receipts (20 sub-cases, parent, bridge configuration check).
- Real-life individual LOGIN s for reading and writing; historical reading via PostgreSQL adapter, service, bridge, and writer are connected in a single test process.
- Create/Update, matching local ID foreign domain, closed/cancelled/superseded, rights, parent, retirement, new claim. Operator captures a change in version or epoch **between** by completing reading and writing – this is a test of stale snapshot, not a load test of competitive workers.
- Error before COMMIT, after real COMMIT, cancellation after COMMIT, real deferred failure commit-profile. A separate reading checks the full typed snapshot; both possible outcomes prohibit `BeginAttempt`. These are controlled driver faults, not TCP rupture or Kubernetes failure.
- Complete 16 table reconciliation; after success, only the desired attempt, Effect and one journal entry with the original Input and authenticated actor change. Prefix and neighboring records are saved. There are no automatic reads/re-write.
- 2/2 live mutant transmission of CAS and 9/9 overlay service mutants caught for specific failures, without compile error / SKIP / panic / timeout.
- 17/17 general audits, including 12 of previous auditors At the root of 21, the test package passed; the new 43 PASS receipts service. The only previous optional test SKIP is the Groovy runtime, which is not counted as a pass.

<a id="перепрогон"></a>

### Overdrive

Every `--output` must be a new directory. Docker runner uses only its own container with a pre-existing image of `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`, without network, published ports, bind mounts and downloads; only removes it.

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --output /tmp/aprime-uncertainty-flow-baseline
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_operation_cas --output /tmp/aprime-uncertainty-flow-op-cas
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_attempt_cas --output /tmp/aprime-uncertainty-flow-attempt-cas
python3 -I -B conformance/uncertaintyflowpg/review.py --output /tmp/aprime-uncertainty-flow-controls
python3 -I -B scripts/check-aprime.py --live-postgres --output /tmp/aprime-uncertainty-flow-current
```

Old `verify.py` and straight `audit.py` belong to the former layout/evidence. Their historical assertions run the pinned profile of the current gate; the new layout does not require editing old packets. The transfer comparison is in [`HANDOFF-implementation-uncertainty-layout-2026-10-23.md`](../../handoff/ARCHIVE.en.md#handoff-implementation-uncertainty-layout-2026-10-23.md).

Runner for the expected negative control returns 0 only when the exact semantic drop of the specified test; internal Go exit with 1. The auditor checks the saved bytes and results, rather than running a fresh database or issuing an independent acceptance. The author's analysis and rejected launch are described in [`HANDOFF-implementation-uncertainty-service-2026-10-18.md`](../../handoff/ARCHIVE.en.md#handoff-implementation-uncertainty-service-2026-10-18.md).

<a id="границы"></a>

### Boundaries

Author's review is underway. Not implemented are general `Advance`, full `AttemptStore`, Guard/dispatch-prefix workflow recording, production worker, Ed25519, Argo CD signature or sending to Kubernetes. SQL remains a conformance scheme. The live test environment starts with a prefix created by the fixture operator. C5 hold is missing in this scheme and is not proven by this cut. The commit-profile check saves the known trust boundary to the SQL adapter; it has not become a protection against arbitrary SQL caller.

The next narrow step is to record the receipt of receipt: without inferring `succeeded` from the API response, and retaining the same discipline of CAS, journal, and undefined COMMIT.
