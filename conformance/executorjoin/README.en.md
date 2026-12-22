# Connecting admission to execution

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The stand carries admitted work from authorization and Guard through SQL preparation, reservation, marking and consumption. The tested Create receives the original plan and session profile.

**How to interpret the result**

Operation, attempt and reservation IDs must refer to the same work. Check each committed write separately from the API response.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [015_executor_dispatch.sql · aprime_gate.lock_admission_bridge](../../sql/operationstore/015_executor_dispatch.sql#L22)

Check or fixture · [check.py · main](check.py#L337)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/executorjoin/check.py --help
```

<a id="record"></a>

<a id="admissionguard--executor-pep"></a>

## Admission/Guard → Executor PEP

Create-only conformance bridge in `sql/operationstore/015_executor_dispatch.sql`. It joins actual admitted 001–014 work to dispatchgate 001 + 003, instead of operator-created synthetic preparations/reservations. This is an owned disposable profile, not a production upgrade or acceptance of every NeGNU SHUE invariant. One author implements and self-reviews it; the owner deferred general/independent audit.

The subsequent [owned kind Create profile](../executorkind/README.en.md) runs the same runtime and SQL against actual Kubernetes with separate client credentials, RBAC and a static lab admission scope policy. This runner retains its loopback API purpose; it does not acquire Kubernetes evidence by association.

<a id="authority-and-lifecycle"></a>

### Authority and lifecycle

Operator enrollment remains explicit: matching store UUID, the qualified mapping of operationstore `canon-v1` to gate integer version 1, registered physical cluster, target membership, Open/profile qualification, producer LOGIN/OID and a **separate** executor LOGIN/OID. `dispatch_lanes` is empty on installation. No old preparation is qualified, and no runtime API creates enrollment, membership or Open.

1. Existing real Go Authorizer/intake/Guard verify frozen release DSSE and the independently retained Context against current external policy. Existing SQL APIs create the immutable plan, effect, per-Attempt session and Guard.
2. A scoped coordinator pins its issued session's captured credential digest and funds one bounded attempts/contact episode per admitted intent revision. Exact funding retry cannot replenish it or extend its deadline. Session capture remains an assertion checked independently by PEP policy and actual TLS; neither a DB digest nor a coordinator call is production enrollment.
3. `reserve_admitted_dispatch` authenticates the producer LOGIN/OID and derives the complete command from actual admitted rows. Caller supplies references, never replacement Context/template/plan/digests/Guard/target/owner/session. One attempt and one Kubernetes contact are reserved atomically with the real `proposed → reserved` step, gate preparation and executor pin.
4. A distinct executor uses `CommitAdmittedMarker` with external store/cluster pins. In one confirmed primary transaction, it repeats live checks, spends both reservations conservatively, commits real `reserved → executing` / `may_have_been_sent`, and records gate marker / Unused / hold / association. Raw gate marker is owner-only except for the trusted bridge definer. Marker replay returns metadata and never grants a send.
5. Existing PEP consumes once under another primary transaction. The joined gate snapshot validates actual admitted Attempt, current head/Operation, immutable binding, Guard/observation/session/lease/epoch/release pins and the complete reservation/counter set. Mandatory real release/artifact signature and exact-body checks run again. Post-COMMIT and post-TLS rechecks use this same joined snapshot, not the frozen gate projection alone.
6. The transport performs the existing one exact mTLS Deployment POST. Copies, replay, redirects, retry and fallback cannot acquire a second call. Response metadata does not finalize an outcome or create a ResourceBinding.

The budget profile charges exactly one attempt and one **Kubernetes** contact for this Create. DB calls are control-plane checks, not these contact charges. Account counters must equal the complete reservation set, and limits must agree with the immutable coordinator grant. No runtime direct DML is allowed. Spending at the write-ahead marker deliberately overcounts an invocation refused before HTTP; there is no release/refund API in this slice. Elapsed/cost/route budgets, cooldowns and full recovery policy are still open.

SQL lock order is gate store/parent/claims → intent head → Operation → plan / Attempt → binding/trust/session → budgets, held through the owning transaction. The private gate-owner lock helper keeps UPDATE rights on gate identity/parent out of `pipeline_owner`. This bridge extends that trusted NOLOGIN definer's cross-schema privileges; it does not grant them to executor/producer LOGINs.

After the write-ahead marker, 010 correctly projects Operation to `indeterminate`. The new private sent-attempt check repeats current authority for that exact executing Attempt; old APIs still require active admission. It never reopens an Operation, creates a new Effect or treats uncertainty as NO_EFFECT. Existing cancellation's conservative refusal of gate cohosting remains; joined cancellation, classification and release are separate work.

<a id="reproduce"></a>

### Reproduce

Requires cached ordinary Debian `golang:latest` and `postgres:latest` images and the exact modules from go.mod/go.sum in `/tmp/aprime-pg-modcache`. No pull, Alpine, external DB endpoint or kubeconfig is accepted. Tags are resolved to image IDs. Each output directory must be new. Choose a known unused private /24 explicitly.

```sh
python3 -I -B conformance/executorjoin/check.py \
  --output /tmp/joined-pep-evidence --subnet 172.30.223.0/24
```

The stand has both kernels on an owned PostgreSQL 18 Docker instance. Separate non-root read-only Go processes use authorizer, intake, guard and executor client certificates. Producer/coordinator calls use real LOGIN-scoped SQL APIs through the owned container's local test harness; that local path is not mTLS evidence. The DB stays on an internal Docker network without published ports. PEP uses its explicit private DB IP and an owned loopback Python mTLS API from host networking. The API is **not Kubernetes**. Actual client credentials are distinct from the OpenSSL release/artifact signer keys, which never enter runtime mounts/evidence.

The post-TLS revocation oracle requires a completed verified mTLS accept, a new client snapshot query in the owned PG statement log **after** the SNI hook, a consumed use, and zero HTTP. Thus an unrelated TLS handshake failure cannot stand in for a final PEP refusal. The owned test-PKI fault proxy drops backend COMMIT completion separately at the marker and consume stages; it is not a MITM proof.

Two optional semantic controls intentionally return exit 1 with a named `AssertionError`, after a passing complete positive path:

```sh
python3 -I -B conformance/executorjoin/check.py --output /tmp/join-link-red \
  --mutant link --case attempt --subnet 172.30.224.0/24
python3 -I -B conformance/executorjoin/check.py --output /tmp/join-budget-red \
  --mutant budget --case budget --subnet 172.30.225.0/24
```

These change only the SQL string installed on a new owned stand. Expected diagnostics are `actual-attempt-bypassed-PEP` and `actual-budget-bypassed-PEP`, with one forbidden request to the owned API. Setup, compile, timeout or unrelated failure never counts as detection. Source SQL in the repository is unchanged.

<a id="boundaries"></a>

### Boundaries

This replaces preparation/reservation surrogates only in the explicit 015 profile. The isolated gate runner retains its original purpose. Historical SQL 001–014, dispatchgate 001–003 and previous evidence are preserved.

Operator current-policy files, physical enrollment/qualification, clock health and absent-target preflight are fixtures. Signed trust-bundle loading, production Controller/CRD/Argo intake, actual Kubernetes/RBAC mutation and full budgets remain open. The exact full JSON body profile and custom artifact permission retain the [first PEP slice's limits](../executor/README.en.md); they do not implement JCS or OCI provenance/transparency. Owned SSA/adoption stay refused pending verified Witness/binding and FW-03/FW-04. No complete server-side fence or exactly-once effect is claimed; late revocation still needs independent reconciliation.
