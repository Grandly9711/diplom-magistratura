# OperationStore recovery fence — proposed decision

<details>
<summary>In other languages</summary>

[Русский](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.ru.md) · **English** · [简体中文](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.zh-CN.md)

</details>

<a id="operationstore-recovery-fence--proposed-decision"></a>

Status: **OPEN DESIGN / NOT IMPLEMENTED / NOT ACCEPTED**. Prepared for slice6 of the owner's security task. Current supported behavior remains: **no resume after OperationStore rollback or lost markers**. Nothing here changes the accepted FSM, I01–I31/K15–K24, current capsules or existing source/evidence.

<a id="current-boundary-and-selected-proposal"></a>

## Current boundary and selected proposal

The primary operation/gate store holds marker/use/hold facts. Ordinary restart preserves that authoritative durable order. A backup can restore the same UUID, OID, gate, lease and Unused row after an external request has already left. The current consumer checkpoint/floor protects public trust-state revisions; the Executor policy checkpoint protects policy revisions. Neither protects physical dispatch once-only behavior. A UUID change or restore flag in the same restored database does not fix this. This is an unsupported-mode release gate, not a newly demonstrated live exploit.

Select a separate **Dispatch Authority** with linearizable, durable one-use records and recovery epochs, plus a separately controlled mutation proxy as the only holder of API mutation credentials. The authority's storage, credentials, administration and recovery procedure must be independent of OperationStore. Restoring both together, trusting a mirrored DB flag, or deploying both under one unqualified host administrator does not establish independence. Recovery of the authority's own monotonic store remains closed until separately qualified.

This deliberately changes the future last-hop contract: Executor no longer has a direct Mutate credential/network path. The proxy is a PEP, not a retry worker or source of outcome. Its crash/ambiguous response burns the request opportunity. Kubernetes still supplies observation only; 409, existence or a retained receipt cannot authorize another POST. Implementing this choice needs owner acceptance, new ports/profiles and an explicit formal-model refinement.

<a id="proposed-external-records-and-protocol"></a>

## Proposed external records and protocol

`DispatchAuthority/v1` owns these append-only facts:

| Record | Bound fields and effect |
|---|---|
| Enrollment | AuthorityID, logical StoreLineageID, ScopeID, current RecoveryEpoch, enrolled primary/proxy/issuer identity digests and status |
| Work | Stable external WorkLineageID, independently authorized intent/release revision, exact scope/target/action/plan/template/request digests; a new Attempt UUID cannot mint another Work |
| Use | WorkLineageID + dispatch ordinal, epoch, one-use PermitID, marker/command/request digests, proxy identity and sequence; terminal Authorized/Refused/Uncertain fact, never reset to Unused |
| Recovery | Prior/new epoch, operator ceremony ID, old credential/route fences, reconciliation commitments and final opening decision |

The work lineage is registered from independently retained accepted intent/release authority, not inferred from a restored PG row or supplied by an Executor. A new UUID, freshly signed capsule or changed Attempt number for the same lineage is not new work. New legitimate work requires separate external authorization and current epoch enrollment. The authority checks exact target/action/digests and does not expose arbitrary key/value writes to runtime actors.

Before I/O, the proxy authenticates the enrolled caller, rechecks current epoch, policy and exact request, then consumes its authority Use in a confirmed durable transaction. Its one live invocation may emit at most that one request. Lost consume reply, crash before/after send, timeout and a recovered historical receipt produce no retry. Restart cannot turn an old Authorized record into fresh I/O authority. There is no cached/offline permit fallback. A missing authority, unknown lineage, stale epoch or unsupported profile stops before external I/O.

No atomic transaction with Kubernetes is claimed. Failure after consume and before send sacrifices liveness. Failure after send requires independent Witness reconciliation. A deliberate subsequent operation is a new reviewed authorization with explicit relation to the uncertain work; it is never a blind redispatch.

<a id="recovery-lifecycle-and-old-primary-fencing"></a>

## Recovery lifecycle and old-primary fencing

Authority state is `Closed → Fencing → Reconciling → Enrolled → Open`, with an irreversible epoch advance before re-enrollment. Runtime cannot open it. An ordinary restart in a current enrollment does not create an epoch or erase Use.

1. Close affected scopes at the external authority. Record the monotonic recovery event and refuse all old/new Use requests while recovery is incomplete.
2. Isolate the old primary and every old Executor/proxy route. Revoke/replace old DB, policy issuer, proxy and Kubernetes mutation credentials as relevant. Check **every** API/proxy endpoint and existing channel. A new leaf or chmod does not revoke old certificates; CA/RBAC/network/session fences must actually prevent old requests. A surviving route keeps the scope Closed.
3. Drain or terminate in-flight old channels and inventory every old authorized request. Authority epoch checking alone cannot recall an already emitted request or close the check/send race. Unknown in-flight work remains uncertain; opening cannot reauthorize its lineage. Persist fence evidence independently.
4. Restore PG offline/read-only for classification. Compare its markers/uses with the independent authority and retained external request facts. Missing local facts are imported as uncertainty/history, never repaired into Unused/open. Old capsules and old identity/OID labels remain unusable in the new epoch.
5. Independently observe each affected target, including deletion/recreation and UID differences. Witness facts do not grant release authority. Resolve or quarantine each old lineage; incomplete coverage prevents opening that scope.
6. Enroll fresh primary/issuer/proxy identities and pins in the new epoch. Test old credentials/capsules against all routes, then allow only newly authorized work. Opening is a separately authorized, recorded ceremony, never restore startup.

The proxy network boundary and request-time PEP must enforce this topology. An old direct Kubernetes client credential surviving outside the proxy would defeat the design; its revocation and route denial are mandatory acceptance conditions.

<a id="contract-impact-and-required-acceptance"></a>

## Contract impact and required acceptance

Future capsule/dispatch profiles must explicitly bind AuthorityID, StoreLineageID, WorkLineageID, RecoveryEpoch, PermitID, authority sequence and the request/plan/target digests. v1 profiles retain their semantics and cannot enter restore-enabled mode. Changes belong to new application ports/adapters, external authority schema, proxy/session enrollment and new protocol versions; no automatic upgrade or legacy fallback. Current no-retry and conservative charge rules remain.

The model must represent the independent Use event, burn-before-send, old/new primary epochs, proxy route fencing, restore and unknown in-flight requests. Model checking and lab fault injection are separate gates; a diagram is not a proof.

All following tests are **NOT RUN / future implementation acceptance**:

| Trace | Required observation |
|---|---|
| Normal send, ordinary process/DB restart | Same authorized work emits no second request; distinct newly authorized work still works |
| Snapshot before local consume, confirmed external send, restore snapshot | Old lineage cannot consume/send again, including same old capsule/UUID/OID/lease while still time-valid |
| Delete first created object, then restore | No second POST/new UID; 409 from an existing object cannot substitute for the no-send oracle |
| Mint new capsule/Attempt UUID from rolled-back state | External lineage/epoch rejects it before I/O |
| Concurrent old/new primary, old valid credentials and kept-alive channels | Old routes actually refuse; exactly one external authority order; no old-epoch emission after fencing completes |
| Crash/lost reply before or after authority consume | At most one request; ambiguity burns opportunity and requires reconciliation |
| Authority unavailable, restored or ambiguous continuity | Scope Closed, zero send, no same-database fallback |
| Authorized recovery with complete fencing/reconciliation | Old lineage remains burned; fresh enrolled identities and independently approved new work operate |
| Remove epoch/lineage/route fence separately | Named no-send oracle fails; restore the rule and replay the full green trace |

Evidence must include real request counts and bytes, authority/PG histories, credential/channel denials, source pins, ordinary-restart positives and mandatory cleanup. Timeouts/setup failures do not qualify as a fence. Until these gates and owner acceptance, the existing **no-resume-after-rollback** restriction remains.

[Source document](../../../../handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md)
