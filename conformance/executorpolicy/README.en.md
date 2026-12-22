# Executor policy and session

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The verifier reassesses the signed policy and independently enrolled session. The operator supplies endpoint identity and trusted key.

**How to interpret the result**

A changed version, route or authority must stop use of the old command before the write.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [checkpoint_linux.go · OpenCheckpoint](../../internal/aprime/adapters/executorpolicyfile/checkpoint_linux.go#L27)

Check or fixture · [check.py · main](check.py#L126)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/executorpolicy/check.py --help
```

<a id="record"></a>

<a id="signed-executor-policy-and-captured-session"></a>

## Signed Executor policy and captured session

This author-owned slice implements the external policy source used by the single-use Create PEP. General/independent audit remains deferred. It adds no SQL migrations and changes neither the admission/Guard kernel nor outcome rules. The [implementation profile](../../docs/wiki/records/handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.en.md) states the trust and freshness limits.

`go build ./cmd/aprime-executor` builds the strict one-command entry point:

```sh
aprime-executor /explicit/bootstrap.json /explicit/retained-request.json
```

Bootstrap and request are separate closed JSON schemas defined in `internal/aprime/bootstrap/executor/run.go`. Bootstrap pins the policy authority, policy path, independent checkpoint directory, session reference, Kubernetes endpoint and explicit Kubernetes/PostgreSQL mTLS material. Request holds only Expected, base64 Template and MarkerVersion. Endpoint, keys and credential paths never come from request or PostgreSQL. Unknown, duplicate, aliased, null or malformed fields refuse before capabilities. JSON acceptance is not authorization.

The dedicated policy root signs a DSSE envelope with payload type `application/vnd.aprime.executor-policy.v1+json`. Its closed Document schema is in `internal/aprime/adapters/executorpolicyfile/source.go`: exact Command, body hash, policy grants and actual public keys, captured session/CA/name, revision and a validity window no longer than 120 seconds. The root is distinct from release and artifact keys; DSSE keyid is only a hint. The production source verifies the actual signature and reloads at every check, including after TLS. Mandatory release/artifact validation, joined SQL consume and the opaque single-use send capability remain in the path.

Provision the checkpoint explicitly as the runtime UID: a 0700 directory with 0600 regular `lock` and `head.json` files. Head is the separately trusted initial `{"PolicyID":"…","Revision":1,"Digest":"sha256:…"}`; its digest hashes the exact decoded signed payload bytes. Deployment supplies this initial trusted floor. Runtime never creates missing state, selects its own initial revision or resets the floor. Keep this directory outside the request/policy publisher's writable mounts and retain it across process restarts. Authenticated, timely higher revisions advance it before granting policy, even on revocation or a command mismatch. Same revision with different bytes and lower revisions refuse. Linux flock, file/directory fsync and atomic replacement serialize acceptance; non-Linux checkpoint construction fails closed.

TLS material is loaded once into a sealed handle. Source metadata and transport use those same captured bytes even if a path rotates. Each returned transport config is detached; chain/name/time/SPKI checking still occurs at real TLS. Session IDs, cluster identity, qualification and initial floor remain upstream trusted assertions; this is not an enrollment/qualification service.

The program emits Result on stdout even on error. Exit 0 means transport metadata is available, including HTTP 403/409. UseCommitted=false means consume was not confirmed; it never proves unused state. Nothing here retries a request, adopts an existing Deployment or produces an outcome verdict.

Run the owned ordinary Debian Docker profiles with cached `golang:latest` and `postgres:latest` images (actual image IDs are recorded). No Alpine is used:

```sh
python3 -I -B conformance/executorpolicy/check.py --output /new/evidence/loopback
python3 -I -B conformance/executorpolicy/check.py --output /new/evidence/kind \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/executorpolicy/mutate.py --output /new/evidence/mutations
```

Each output must be absent. The check runner provisions owned internal networks and disposable PG/kind, separates authority private keys from runtime mounts, mounts bootstrap/request read-only and checkpoint writable, and verifies cleanup. It preserves public capsules, checkpoints, process results and SQL transcripts. The loopback profile proves post-TLS revocation and a separate-process rollback refusal. The kind profile repeats actual Create 201/409/RBAC 403 with replicas=0 and no Pods. The mutation runner changes isolated copies without network and requires the intended Go test's assertion to fail; build/setup errors do not count.

The source is an offline short lease: withholding an unseen new revision can preserve an older signed policy until expiry. It offers no instant online revocation, trusted-owner filesystem restore fence, authority enrollment/root rotation, OCI/JCS provenance, Witness matching or FW03/FW04 outcome completion.
