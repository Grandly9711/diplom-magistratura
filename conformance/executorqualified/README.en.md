# Executor with platform qualification

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The v2 executor uses independent roots for policy and physical-platform qualification. It matches the template, session and active policy for the selected route.

**How to interpret the result**

Test refusal of a correctly signed assertion for another environment. Matching a Deployment name alone cannot identify the target.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [main.go](../../cmd/aprime-executor-v2/main.go)

Check or fixture · [check.py · main](check.py#L255)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/executorqualified/check.py --help
```

<a id="record"></a>

<a id="explicit-dual-root-executor-v2-reference-path"></a>

## Explicit dual-root Executor v2 reference path

`aprime-executor-v2 <trusted-config-v2-or-proxy-v3.json> <retained-request.json>` selects the qualified Create path. The direct route uses the standalone `aprime-executor/v2` bootstrap. Tor exit and native I2P routes require the `aprime-dispatch-proxy/v3` bootstrap and its independent continuity gate in both CLIs. [I2P session enrollment](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md#executor-v2-и-dispatch-proxy-для-i2p). [Tor session enrollment](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md#executor-v2-dispatch-proxy-и-sql). HTTP 201 is transport receipt metadata.

New signed capsule content type: `application/vnd.aprime.executor-policy.v2+json`; document version `aprime-executor-policy/v2`. The closed native DTO is `executorpolicyfile.DocumentV2`: root identity/purpose epoch and short time window, one exact retained Command plus frozen BodyDigest, captured CA/server name, unchanged KeyedPolicy release/artifact material, exact qualification ID/revision/ payload digest, separate qualification envelope and pinned platform key/epoch. Unknown/null/duplicate/aliased fields refuse. Original signed bytes are verified; no reserialization supplies a signature expectation.

The separately configured platform root/key and full enrollment are not chosen from the capsule or PostgreSQL. Both signatures, distinct trust-domain keys, full command/body/owner/exact image/session bindings and primary-clock validity are checked repeatedly. The gate's qualification text is a versioned hash over `qualificationID NUL decimalRevision NUL payloadDigest`; equality grants nothing. The opaque qualified result retains its control domain/root/separation provenance.

`sql/policyhead/001_current_capsule.sql` belongs on an independent management primary, separate from OperationStore storage/CA/credentials. The trusted owner explicitly provisions identity, enrollment, initial history/head and LOGIN/OID scope. Runtime receives only `aprime_policy_head_reader`, exact `current_head` EXECUTE and no core-table/publish/enroll/reset capability. The server rechecks actual SESSION_USER/OID/purpose, scoped enrollment, primary and RC on each read. Owner-only publish locks the old head, checks revision AND digest, appends the next revision and changes current atomically. It also checks actual owner caller identity, so an accidental EXECUTE grant is insufficient.

The runtime reader never writes/advances a head. It reads a fresh confirmed head before and after dual-root checks at every use. Changed/inactive/unavailable/ unconfirmed state returns zero. Missing state never enrolls. Restoring local capsule/config cannot lower the independently retained current head. Restoring the independent authority itself requires an externally fenced incarnation and remains an explicit operational procedure, not a claimed new restore protocol.

The explicit qualified transport independently authenticates its frozen wire before TLS and after handshake, as well as the normal locked/recheck PEP path. All consumed use/budgets/holds remain after refusal or uncertain reply; no retry, redirect, SSA/adoption, refund or automatic re-plan occurs. Current-head client certificate/loaded chain and actual verified server chains are rechecked using the primary clock on each management read, including after COMMIT.

Prepared cached Debian Go1.27.3/PostgreSQL18.6 Docker images are required. There are no pulls, Alpine images, external DBs or user clusters. Use fresh outputs:

```sh
python3 -I -B conformance/executorqualified/check.py \
  --output handoff/new-qualified-v2-live
python3 -I -B conformance/executorqualified/mutate.py \
  --output handoff/new-qualified-v2-mutations
```

The live runner uses actual unchanged OperationStore001–023 producer/Guard/ marker/consume APIs, separate Go processes/credentials, two PostgreSQL instances, two PKIs and a real loopback mTLS server. It checks exact one-POST/no replay, head revocation after completed TLS, restored-file restart refusal, both root signatures, scope and read-only LOGIN/OID/CAS controls. SQL scope/CAS removal must expose named semantic violations and restoration must reject again. Go removal controls run only in copied sources with full restored GREEN.

Platform enrollment, qualification publisher and API response are **fixtures**: the HTTP endpoint is not Kubernetes and namespace/SA/runtime facts are synthetic. This qualifies this integration path, not an actual hardened Kubernetes release, physical trust-domain isolation, automated production publication or independent Pod/default-aware Witness/outcome consumers. Those remain separate acceptance gates. Production rollout and root-custody/OperationStore restore are not enabled. Unpublished changes can be withheld until signed lease expiry (at most120s); published independent head changes refuse at subsequent current checks. These checks do not atomically retract a request already written to Kubernetes.
