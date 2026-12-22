# Running Pod profile v2 — proposed decision and contract diff

<details>
<summary>In other languages</summary>

[Русский](PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.ru.md) · **English** · [简体中文](PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.zh-CN.md)

</details>

<a id="running-pod-profile-v2--proposed-decision-and-contract-diff"></a>

Status: **PROPOSED / NOT ACCEPTED / NOT ENABLED IN A′**. Owner task slice5. The existing closed v1 codec, signed bytes/goldens, consumers, FSM and formal invariants remain unchanged. The separate candidate scripts below are experiments, not an accepted Executor PEP or evidence that the current v1 runs hardened Pods.

<a id="selected-exact-policy"></a>

## Selected exact policy

Choose one small Linux Create profile, `aprime/deployment-template-bytes/v2`. It uses a dedicated namespace/enrolled target and exactly one running replica. There is no optional weakening or arbitrary Kubernetes field escape hatch.

| Field | v1 AS-IS | Proposed v2 |
|---|---|---|
| Profile discriminator | v1 only in current Executor | Explicit v2 opt-in, externally pinned schema/profile digest |
| Deployment replicas | Optional, nonnegative int32 | Required integer1; upper bound1;0 is a separate decommission concern |
| Strategy | Unsupported in v1 wire | Required exactly Recreate; namespace Pod quota1 |
| Names/labels | Existing target/label checks | Exact enrolled namespace/name/container/owner; DNS label names≤63; selector/template `app` equal target name |
| Pod ServiceAccount | Unsupported in v1 wire | Explicit `app-runtime`, separately provisioned, no resource RBAC, token automount=false on SA and Pod |
| Pod privilege | Cannot express in v1 wire | runAsNonRoot=true, UID/GID10001, RuntimeDefault seccomp |
| Container privilege | Cannot express in v1 wire | Explicit same nonroot UID/GID, allowPrivilegeEscalation=false, readOnlyRootFilesystem=true, drop[ALL], no added capabilities/privileged |
| Resources | Unsupported in v1 wire | Requests CPU10m/memory16Mi/storage16Mi; limits CPU100m/memory64Mi/storage64Mi, exact canonical quantities |
| Image | Pinned digest | One independently enrolled exact immutable image/container; IfNotPresent; no tag resolution |
| Additional Pod inputs | Closed v1 fields | No volumes/PVC/Secret/hostPath/projected tokens, env/envFrom, commands/args, init/ephemeral/extra containers, imagePullSecrets, host namespaces or runtimeClass |

These conservative resource values qualify the tiny approved probe, not arbitrary applications. Larger workloads need another reviewed version/policy, not widened limits during a failed test. Linux/UID/image compatibility, enforcing CNI, PSA, admission and quota are explicit platform prerequisites, not assumptions supplied by the workload. `app-runtime` must be independently enrolled with actual SA UID and no effective direct/group/cluster grants; recreation requires requalification.

The machine-readable proposed body schema is [`profile.schema.json`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/profile.schema.json). Every object is closed. The body itself remains a Kubernetes Deployment; its profile/version is in the independently signed authorization, not an unknown Kubernetes top-level field. v1 is not extended to accept these fields.

<a id="exact-bytes-and-affected-consumers"></a>

## Exact bytes and affected consumers

Freeze the exact valid UTF8 Create body, rejecting BOM, duplicate/null/unknown fields and unsupported types. `SpecDigest = SHA256(exact frozen body bytes)` under the explicit v2 discriminator. The fixture writer uses deterministic compact JSON; the verifier hashes retained bytes rather than reserializing caller input. Adding security/resource fields changes the body and digest. Old authorization, plan/template hashes, DSSE PAE, frozen outcomes and goldens cannot be reused or updated in place to certify the new profile.

An accepted implementation needs these separate changes:

| Boundary | Required versioned change |
|---|---|
| CR/spec/intake contract | New closed profile choice and schema; no arbitrary raw PodSpec field; release issuer independently binds v2 body/schema digest and exact target/artifact |
| Authorizer/release policy | Explicit v2 canonicalizationVersion/profile digest in independent policy/predicate; preserve full sourceRevision/configRepository/intentRevision/locator context and current authority/time checks |
| Plan/Guard/capsule | Retain v2 discriminator, exact body/profile digest and current independently signed PlatformQualification ID/revision/digest; no DB-selected trust anchor |
| Executor codec/transport | A separate v2 validator selected only by qualified policy; current ValidateCreate/v1 stays closed; byte-preserving Create and existing marker/use/charge/no-retry rules stay intact |
| Server admission | Validate direct Mutate calls and post-mutating-admission Controller-created Pods, not just client codec; exact target/image/SA/security/resources/replica restrictions plus namespace quota |
| Observation matching | Compare all v2 security/SA/resource fields using qualified default/quantity semantics, not only image/name; detect mutation/injection after admission |
| Running-Pod observation | New bounded independent Pod/owner-UID observation profile/capability; current exact Deployment-only Witness is not silently given namespace-wide Pod/Secret rights |
| Outcome codec/verifier | Versioned context/profile commitment if claiming these properties; old v1 outcome does not retrospectively assert Pod hardening |
| Platform qualification | Exact API/admission/CNI/runtime/SA enrollment and freshness/rollback policy; unsupported/unknown prerequisites refuse dispatch before Mutate I/O |

Actual server-generated revision/status/default metadata is outside the signed Create body. The admission/matching projection must distinguish permitted server bookkeeping from owned security fields. New API versions/fields or mutating webhooks require qualification; typed CEL accepting YAML is not a proof of a closed raw-wire schema. The candidate CEL probes security fields; a complete default-aware v2 PEP/observer remains a future implementation gate.

Runtime v2 enrollment must have an independent current PlatformQualification, binding the namespace, SA UID, image, admission/binding/parameter hashes, PSA, quota, CNI/runtime and tested API tuple. Missing/expired/forked/unsupported qualification or a failed prerequisite means no v2 dispatch. No fallback to v1, auto-enrollment, broader credentials, skipped validation or budget/TTL increase is permitted. A local label or successful Mutate-credential read cannot mint that authority. Dispatch/authority/fencing invariants are preserved; their model impact must be reviewed as an explicit refinement before implementation acceptance.

<a id="runnable-candidate-probes"></a>

## Runnable candidate probes

[`probe.py`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe.py) generates a temporary Ed25519 fixture key and actual DSSE PAE signatures. It accepts the valid body, then independently verifies the signature on each of16 prohibited bodies before requiring policy refusal. Corrupted signature and removal of the token-opt-out constraint are separate controls. Merely corrupting a signed body is not counted as a policy test. This standalone proposed payload type is explicitly an experiment and is accepted by no production v1 release/dispatch consumer.

[`probe_live.py`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py) provisions a separate owned namespace, explicit create-only Mutate principal, app SA, quota and candidate Deployment/Pod admission policies on the previously qualified Cilium stand. It submits the same correctly signed prohibited bodies directly to the API while bypassing the client policy, checks explicit403, removes/restores one binding with a named acceptance control, then inspects the actual Running Pod and runtime UID/capabilities/token/socket absence. The approved probe's CMD is inside its sealed fixture image; no container command override or Secret mount is needed.

The legacy Jenkins policy predicates are copied under **different candidate names/namespace**, with additional v2 constraints. This does not make the Jenkins profile an A′ release authority or qualify the existing signed workload path. All private signing/token material remains temporary, no user cluster is used, and mandatory cleanup/source drift failure returns nonzero.

Prepared Docker-only commands and concrete observations are in the candidate bundle's README/evidence. The initial offline contract probe passed16 actually signed policy negatives and the signature/removal controls. Live observations are recorded separately; they do not implement v2 in the product.

<a id="acceptance-still-required"></a>

## Acceptance still required

After owner acceptance, implement the versioned ports/codecs/schema/consumer and platform-enrollment slice, then qualify the complete real A′ path. At minimum: valid hardened Create; token/foreign SA/root/privilege/host namespaces/Secret/ capability/image/resource/replica refusals both in client and direct API; actual post-admission Pod; correct signatures over invalid requests; default/quantity and injected-Pod detection; unsupported platform refuses before Mutate contact; no v1 reinterpretation; existing Guard/PEP/single-use/freshness/DSSE/floor/no-retry negative tests remain green. Each critical removal needs named RED and restored GREEN. Candidate probes do not close these future integration/release gates.

[Source document](../../../../handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md)
