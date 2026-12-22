# Finalizing an attempt from Pod evidence

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The finalizer reads the selected Pod-presence proof and reassesses it for Create. A qualified match permits recording verifying → succeeded.

**How to interpret the result**

The terminal record attests to observed state. Resource ownership and causal authorship require separate evidence.

**Objects and fields**

| Element | How to read it |
|---|---|
| Identity and version | The operation ID groups related work and the attempt ID singles out one execution. Its version distinguishes a reread from a new transition. |
| Effect journal | A transition entry records what the database committed. An uncertain external effect requires reconciliation before the next decision. |

Implementation · [service.go · Details](../../internal/aprime/application/podfinalization/service.go#L59)

Check or fixture · [check.py · main](check.py#L251)

[Definitions](../../docs/wiki/entities.en.md#attempt) · [Algorithm](../../docs/wiki/workflows.en.md#states)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/podfinalization/check.py --help
```

<a id="record"></a>

<a id="qualified-present-pod-terminal-consumer"></a>

## Qualified present-Pod terminal consumer

This opt-in stage consumes `qualified_present_pod/v1` selections from025 and derives only Create-only `verifying -> succeeded`. Success here records the independently observed intended state. Signed Pod evidence still has unknown historical effect/causal authorship. No active ResourceBinding, owned Update, hold/budget release, effect retry, KMS, CI success or external outcome is enabled.

The new026 qualification is a separate proof kind, never a reinterpreted legacy Deployment frame or valid label. The004 legacy verdict predicates are copied literally with one explicit preceding alternative for this transaction's exact qualified Pod completion. Historical001–025 sources and frozen formats remain unchanged. The old FSM, terminal immutability, journal and Operation projection still run. No old generic collection finalizer accepts the new proof.

Authorize verifies actual Witness DSSE, the complete selected binding/current head and latest answered round, closed native v2 Pod projection, qualification, current key/epoch/deadline and independent retained CI/intake/plan/body. The qualification's actual physical cluster and control domain must match retained CI pins; matching attacker-supplied CI and DB copies is insufficient. Only Create with no prior UID/binding qualifies; matching annotations are not adopted as ownership. A separate finalizer capability is required in addition to024 Controller LOGIN/OID/purpose/scope enrollment. Selector, Witness and old read roles have no finalization grant; the finalizer has no selector writer grant.

Finalize reloads admitted parents, NO KEY UPDATE Attempt, current request/trust, store/fence/lease and selected head inside a new primary RC transaction. It repeats real crypto/current authority and exact retained-context checks. The same stable command/selection/proof and all caller CAS pins must still agree. The qualified row records the current transaction ID; a historical row cannot permit another transition. Qualification, state, journal/projection and an immutable receipt commit together. Deferred journal/receipt FKs prevent an orphan qualification; late failure rolls everything back. No row-lock upgrade to UPDATE is introduced after FK KEY SHARE.

SQL checks metadata, currentness, tuple references and privileges. It does not verify Ed25519. An authorized DB credential can call its API without the Go callback and assert false DB `succeeded`; this remains untrusted metadata. The live adversarial case demonstrates that boundary explicitly. Only the legitimate application performs the actual verification. Every future external attester must independently verify exact raw proof/retained context/current authority; it must not trust this row or the DB state. Existing v1 outcome refuses v2.

The primary and independent head PostgreSQL authorities have no shared atomic transaction. Actual head/qualification checks are fresh at use; a completion does not lease those external authorities against later change. No future signing permission follows. The upcoming v2 freeze/sign/verification profile must re-resolve all authority and verdict-specific proof at its own use site.

```sh
aprime-pod-finalize <config.json> <retained.json> <request.json>
aprime-pod-finalization-read <config.json> <command-uuid>
```

The strict existing Controller-only Pod config supplies explicit primary and independent head credentials; Kube/signing fields refuse. Actual inspection uses a separate primary clock connection from the terminal transaction. Request holds independent CI/context, plan and command/selection/version pins; retained holds exact work/head/qualification. Template bytes are restored from retained input, then compared with the immutable admitted body. Never bootstrap trusted inputs from the candidate DB row. Only a confirmed receipt is printed.

Lost COMMIT acknowledgement returns zero, even if the terminal transaction persisted. The separate scoped stable-command reader labels its response Historical and returns the original immutable receipt, including after proof/ head/key expiry or revocation. It performs no current crypto approval. Missing lookup does not prove rollback; there is no automatic resubmission or reopening.

Unit tests use real DSSE/qualification over explicit memory ledgers and synthetic public fixtures; they prove no live property. The owned live runner composes real Executor v2, kind/Cilium, Pod Witness, selector and distinct finalizer/head LOGINs. It checks context/CAS supersession, late-write rollback, actual lost COMMIT, queued issuer/competing authorizations, scope/OID/RC/ACL, key/head revocation and wrong-key bytes through actual metadata APIs. A separate OpenSSL negative checks the wrong signature. Pause hooks exist only in `fixture/main.go`.

```sh
python3 -I -B conformance/podfinalization/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.109.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podfinalization/mutate.py --output <new-controls>
```

Source inventories and cleanup are mandatory. Copied-source controls require full GREEN -> named semantic RED -> restored full GREEN. Author evidence and specific detections do not constitute independent acceptance/completeness. Only cached pinned Docker assets are used; no Alpine, user cluster, download or KMS.
