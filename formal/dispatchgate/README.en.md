# Formal dispatch-gate model

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

Model state includes a participant, a marker and consumption of a permit. TLC explores transitions within the selected configuration bounds.

**How to interpret the result**

When citing a run, give the configuration, invariant and model bounds. Model checking cannot establish the behavior of a deployed database or cluster.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [DispatchGate.tla · Init](DispatchGate.tla#L47)

Check or fixture · [check.py · main](check.py#L156)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

<a id="record"></a>

<a id="ограниченная-tla-модель-dispatch-gate"></a>

## Limited TLA + model of dispatch gate

Implementation slice, 16.10.2026: K20 and adopted K22/K23 [specification gate/store](../../handoff/ARCHIVE.en.md#dispatch-gate-store-boundary-implementation-2026-10-15.md). The original K20 model was independently reviewed by Reviewer: GR-01/02 closed by [check-up](../../handoff/ARCHIVE.en.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md), TR-01 closed by [cross-check](../../handoff/ARCHIVE.en.md#recheck-reviewer-tr01-2026-10-15.md). **Enrollment extension independently reviewed by Reviewer without blocking remarks** ([review](../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md)), commit `555c056`; the sensitivity limitation of TL-01 is described below. Runtime's not connected.

`DispatchGate.tla` describes atomic store junctions, process-local permit and physical shipping. `CHECK_DEADLOCK FALSE` is explicitly chosen: closed gate, UNKNOWN and exhausted end boundaries allow for a stop. Fairness and temporary liveness properties are not available. This is a safety model checking of finite configurations, not proof of progress or an unlimited system.

<a id="воспроизведение"></a>

### Reproduction

You need Java and a separate official [tla2tools.jar v1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4). Runner does not download anything and checks SHA-256.

```text
936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
```

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /absolute/path/to/tla2tools.jar \
  --output /tmp/aprime-dispatch-gate-tlc-new
```

Output should be missing. OpenJDK `25.0.4.1`, TLC `2.19`, one worker, BFS, fingerprint polynomial 0, seed 1, heap 768 MB. In this sandbox, the built-in RMI TLC requires local sockets permission. The tool is stored outside the repository; hash anchors the tool, not an independent certification of the supplier. Official [TLC documentation](https://github.com/tlaplus/tlaplus/blob/master/general/docs/current-tools.md).

First, 23 weakened copies must breach their named invariant (RED), then 8 baseline exhaust the queue without violations (GREEN). These are followed by 10 individual reachability witnesses and 4 order discernment checks. Counterexample is accepted only with exit 12, the name of the desired invariant and trace. parse/setup/Java error, other cause, timeout and suspension are not accepted. Baseline/control-holds requires exit 0 and an empty queue. Check hashes before/after and sleep host on wall/monotonic each case and full bundle.

Each case saves effective `.tla`/`.cfg`, command, hashes, log and trace. metadata TLC is created in its own temporary directory and deleted. TLC uses fingerprints, the logs have a collision risk assessment. The equivalence of Go/SQL/TLA+ has not been proven. The `go test ./...` does not run this model.

<a id="конечные-конфигурации"></a>

### Final configurations

All eight test **27 invariant**, with no state/action constraints, simulations or depth limits. Boundaries are defined by finite constants.

| Config | Area. |
|---|---|
| `DispatchGate` | Former K20: 1 cluster, 2 physical queries, claim/trust 1... 2, 1 change |
| `Isolation` | Previous K20: 2 cluster, 1 request, 1 change to cluster |
| `UnknownContinuity` | Previous K20: 1 request, continuity unknown, base not issued |
| `TwoChanges` | Previous K20: 1 query, 2 sequential change |
| `CorruptProjection` | Previous K20: privileged regression Changing → Drained with retained history |
| `Roster` | 1 cluster/query, roster 1... 2, incarnation 1, claim/trust 1, 1 admission change |
| `Registration` | 1 cluster /2 request, roster/incarnation 1... 2, claim/trust 1, 1 admission change |
| `RegistrationIsolation` | 2 cluster, 1 request, roster/incarnation 1... 2, admission changes disabled (`MaxChanges=0`) |

In the first five, new versions are limited to one: registration transitions are disabled, the previous K20 is re-checked. Isolation of the new registration does not replace the previous verification of the admission pause of the two clusters. The exact states/depth/timing is in [final run](../../handoff/ARCHIVE.en.md#dispatch-gate-registration-tla-implementation-2026-10-16-evidence). Old accepted runs are saved with their effective sources.

<a id="переходы-и-границы"></a>

### Transitions and borders

| Action. | Meaning and verifiable condition |
|---|---|
| `Prepare`, `CommitMarker` | Immutable command/marker binds gate/admission/claim and roster/incarnation. Guard/target/route/reservation to externally verified |
| `Consume` | Unused → UseAuthorized once on current versions; lost reply does not give local permit |
| `Send`, `Restart` | One trusted call consumes permit; restart loses only local permit, use is not reset |
| `Refuse` | Unused after gate/roster/incarnation closure/disablement or displacement claim; expiry insufficient; shared ledger without caller CAS |
| `ChangeRoster` | Easy path K23 under the common atomic boundary: the same apiserver without restart - the premise of the platform. Old /proofs stale commands, permit not revocable |
| `AnnounceGeneration` | K22: closed gate, qualified=false, bindings recheck; Unused → Refused, UseAuthorized is saved as a separate unknown=true |
| `Incident` | Certified detection of base loss, including UID/TLS/incarnation mismatch SuspendUntrusted, without automatic reopening |
| `Complete` | Sufficient exact B09 proof of physical completion is an external premise. UNKNOWN classification is not removed in the new incarnation. |
| `Close`, `StartDrain` | General closure cutoff and Draining; stage differs from immutable barrier |
| `IssueBasis`, `Certify` | External continuity and complete completion; basis/certificate links roster/incarnation, trust and ledger |
| `BeginChanging`, `Abort` | Current certificate or cancellation prior to Changing with sufficient immutable P0; new abort generations, retention hold/late-set/history |
| `ReplaceClaim`, `Expire`, `InvalidateTrust` | Claim /lease/proof invalidation; not revocation already issued permit |
| `ProjectionRegression` | Only corruption config; regression does not erase changingEver |

The new incarnation does not have the action of requalification/resume: Closed or Suspended remains in case of an incident. Real bindings are represented by one recheck flag per cluster. Full registry, authenticated roles, endpoint/TLS/UID, platform ad verification, and unannounced restore are not modeled.

<a id="safety-чувствительность-и-свидетели"></a>

### Safety, Sensitivity and Witnesses

The 19 of the previous invariants are supplemented by eight: current registration at commit/use, availability of a roster disability denial, registration certificate at Changing, closing/loss of /recheck qualification after the announcement, rejection of the old Unused, UNKNOWN of the old UseAuthorized and absence of UNKNOWN in another cluster. Checks. commit/use look-up **at the time of issue** do not require the same as a later registration: the permit already issued remains late.

23 mutants include 13 of the former and 10 of the new: lost roster guards at marker/consume/refusal/certificate, auto-open, retention qualification, recheck/refusal/UNKNOWN skip and change markers of another cluster.

The **Sensitivity boundary TL-01.** model has no reopening after the AnnounceGeneration/Incident: qualified in the Prepare /CommitMarker/Consume and incarnation in the CommitMarker/Consume and Refuse are absorbed by the Open test. Three copies without these guards in Registration exhaust the same 519 192 state without violation ([reviewer](../../handoff/ARCHIVE.en.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md)). Therefore, their need for individual mutants is not confirmed; roster guards are distinguishable, since the easy roster change leaves Open. When adding requalification, individual incarnation/qualified guards mutants will be needed.

10 reachability witnesses are tested separately from PASS safety: five previous ones (late send, send after supersession, lost consume reply, abort with UNKNOWN, refuse when failover) and five new ones:

- `NoSendAfterRoster`: Prepare → Marker → Consume → ChangeRoster → Send.
- `NoSendAfterGeneration`: Prepare → Marker → Consume → AnnounceGeneration → Send.
- `NoOpenRosterRefusal`: Marker of the previous version receives Refused at Open.
- `NoMixedGenerationStates`: the ad rejects one Unused and leaves another UseAuthorized with UNKNOWN; the incarnation at the time of refusal is taken into account.
- `NoStaleRosterCertificate`: Drained certificate remains history after roster change and does not give Changing a new resolution.

`rosterAtSend`/`incarnationAtSend` and `refusalRoster`/`refusalIncarnation` are historical observations, not guards. The rejection version excludes false positive on Refuse → ChangeRoster. This is separately verified by the control copy: refusal on the old roster is prohibited in it. The old tester gave a false witness, the corrected exhausts the queue without violation.

Two more control copies prohibit ChangeRoster/AnnounceGeneration if you have a permit. In each late shipment, an exit 0 becomes unattainable, and a Send → change of registration remains achievable (exit 12). These are four order differentiation checks, **not** proposed protocol change or revocation permit.

`NoBlindRedispatch` refers to a single physical /marker. Same-Effect retry, Operation lifecycle, Advisor, Witness protocol, Argo CD, ordinary P1 resume, requalification, specific SQL locks/WAL/restore and transport retry are not verified. The atomicity of store actions and the adequacy of proof are given by the environment.

[SQL K22/K23](../../sql/dispatchgate/README.en.md) is independently verified by the Reviewer; the formal model does not automatically extend the SQL/Go acceptance area. Full DG/AC/CT/B3 - NOT RUN, B3 is off. The final handoff of the new cut is [here](../../handoff/ARCHIVE.en.md#handoff-implementation-dispatch-gate-registration-tla-2026-10-16.md).
