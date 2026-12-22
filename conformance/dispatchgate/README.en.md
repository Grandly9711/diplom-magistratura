# Dispatch-permission contract

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The executable contract exercises registration, marking and permission consumption through a supplied factory. Its journal records the order of permitted transitions.

**How to interpret the result**

Match the expected epoch and version to the response. A model run establishes the tested contract for that implementation.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [gate_ports.go · PhysicalClusterID](../../internal/aprime/application/gate_ports.go#L11)

Check or fixture · [suite.go · Run](suite.go#L20)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/dispatchgate
```

<a id="record"></a>

<a id="dispatch-gate-исполнимая-спецификация-портов"></a>

## Dispatch gate: Executable port specification

`Run(t, factory)` checks individual [gate-port](../../internal/aprime/application/gate_ports.go) s with direct calls. Importing a packet does not open the database and does not connect the dispatch to CLI. The only current factory is a test mutex model in `model_test.go`. The initial section was reviewed by [Reviewer](../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-model-2026-10-15.md): no blocking remarks. GR-01/02 fixes are described in [response to implementation](../../handoff/ARCHIVE.en.md#review-response-implementation-gate-model-gr01-gr02-2026-10-15.md) and closed by [Independent Reviewer Reviewer](../../handoff/ARCHIVE.en.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md). A separate [TLA + model](../../formal/dispatchgate/README.en.md) is also considered; the TR-01 addition with the fifth witness awaits a brief recheck.

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence --file run-mutants.py --output tmp/DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence-runner
```

The mutation runner directory should not be available. It applies 19 variants only through temporary Go overlays. Requires a green base, FAIL specific scenario with the expected semantic diagnosis, the absence of build failure/data race and the immutability of hashes source. Historical RED DGR-05 and final results are in [handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-model-2026-10-15.md).

| Cases from the specification | What's testing this cut | What's left open |
|---|---|---|
| DG-01/02 | Both atomic sequences close/marker, common cutoff, two scope of one cluster; concurrent calls | True parent row lock to COMMIT, rollback/WAL, transaction barriers |
| Part DG-05/06/08 | Separation of two PhysicalClusterID, full store key, exact metadata/CAS/command references | Certified roster and resolution of two endpoint s in one cluster, real enrollment/route verification |
| DG-07, DG-28 | Recheck the current claim before marker/consume; failover and new epoch of the same holder. Refused without close only when displaced | DB lease protocol, B13 trusted clock, real rights drainer |
| Part DG-09/10/25 | Fresh consume only once, concurrent/replay/reopened client, same before/after commit error, zero receipts | Process/DB crash, network, COMMIT confirmation and single physical transport |
| Part DG-26 | Refused and exact proof ref, saving marker/hold, banning Refused after consuming, incomplete and substituted use journal | B09 verification/classification, the real hold/budget/finalization |
| Part DG-16/27 | Exact historical replay, abandonment after Changing/incident, new admission epoch, preservation of late-set abort/Changing in both rankings and concurrently | Verifier, P0 continuity, certificate/permit invalidation, platform interlock |

These are the ultimate litmus scenarios. TLA+, exhaustive model checking, DG-03/04, complete DG-11...24, B3 release and conventional advance/resume are not implemented here. Full acceptance of all DG, AC, CT and B3 remains **NOT RUN**, B3 is off.

`Seed` explicitly specifies a qualified Open (P0) for the test only. Runtime enrollment should still start closed. `AssumeAbortBasis` privilegedly installs a synthetic immutable record with exact bindings; this is a model condition, not `valid=true` from caller and not cryptographic verification. Changing trust/use/generation makes the recording inapplicable. `AssumeStage` is also only fixture: Drained translation does not prove completion/continuity.

GR-01: `DispatchRefusal` contains an exact marker without a global ledger CAS from the caller. The Store atomically checks for Unused/disability and assigns the next use-ledger version. Recording another scope does not make such a request obsolete.

GR-02: `AssumeStage` only allows forward setup: Quiescing → Draining/Drained, Draining → Drained, Changing → Validated. `EnterChanging` retains a distinct history of ChangeStarts. A privileged `SetGateProjection` can damage the projection without changing this history. Abort is still obliged to refuse after Changing. The historical journal is checked regardless of the current stage.

`Reopen` changes client wrapper over shared memory. InjectFault sets the commit outcome in the test; no real network fault is entered. `Hold` and `ReservationWrites` are model accounting assertions, but Operation /Effect/Plan journal is not implemented here. Their true atomicity must be checked with the SQL adapter. The use journal is stored and verified separately from the projection; its errors do not become evidence of non-sending. Synthetic roles separate the model's customers, but do not prove PostgreSQL grants or caller authentication.

Neither the Open read, nor the receipt marker, nor the UseAuthorized repeat give I/O. Only a freshly confirmed `ConsumeDispatchUse == nil` can immediately transfer control to a single trusted transport call; there is no transport implementation. Close does not revoke permission granted, and Abort does not clear UNKNOWN/hold.

The extension K22/K23 (roster/incarnation) is checked by a separate [PostgreSQL kernel](../../sql/dispatchgate/README.en.md): DG-29/RG-T13 and DG-30/RG-T14 with real sessions/barriers. The former Go reference model and TLA+ refer to the original K20 slice; The roster/incarnation is not modeled here. SQL scenarios do not automatically extend their scope of evidence.
