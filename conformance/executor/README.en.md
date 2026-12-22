# Executing a single Create

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The executor matches the expected command to the stored attempt, rechecks policy and commits permission use before writing. The transport then receives authority for a single API call.

**How to interpret the result**

Count committed use, transport contact and Kubernetes response separately. Establishing image execution requires an observation.

**Objects and fields**

| Element | How to read it |
|---|---|
| Enrolled inputs | The target, authorized image digest, plan and participant authority define the decision scope. Compare them with the requested operation before execution. |
| Admission record | The attempt or marker ID links the decision to the dispatch journal. A subsequent observation establishes the actual resource state. |

Implementation · [service.go · Claim](../../internal/aprime/application/executor/service.go#L160)

Check or fixture · [check.py · main](check.py#L271)

[Definitions](../../docs/wiki/entities.en.md#plan) · [Algorithm](../../docs/wiki/workflows.en.md#admission) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/executor
```

<a id="record"></a>

<a id="executor-pep-first-create-slice"></a>

## Executor PEP: first Create slice

Developer conformance for `application/executor`, `executorpolicy`, `executorcodec`, `executorstore` and `kubemutate`. This is one author's self-review; independent review and the general audit are deferred by the owner.

This runner describes the isolated 001 + 003 profile. The subsequent explicit [operationstore 015 bridge](../executorjoin/README.en.md) connects real admitted preparations and attempt/contact budgets to the same PEP. `executorstore` also exposes its optional confirmed admitted-marker API; it is not used by this isolated runner and is not permission to send.

The falsifiable rule is: **one newly confirmed primary consume COMMIT may reach one exact Deployment POST, after current authority is checked again following TLS.** Replay, copied capability, uncertain COMMIT, stale authority, invalid signature or unsupported mutation must never acquire another physical call.

<a id="composition-and-authority"></a>

### Composition and authority

- The pure service retains an independent complete intake Context and command. It compares them with the immutable prepared binding, checks current gate/roster/incarnation/worker/epoch, Guard decision, lease and session expiry, then calls mandatory real checks within the consume transaction.
- `executorpolicy` verifies real release DSSE over the saved exact bytes and the existing release Expected profile, then a **separate** Ed25519-signed artifact permission. Keys, purpose/status/window/epoch, profile qualification and captured session come from `Source.Current` at each check. No DB `valid` flag or cached Guard Allow grants permission. Source must be an independently authenticated current local authority; its production loader is still open.
- The custom artifact predicate binds one SHA-256 subject, domain, issuer, key, policy version, epoch, deploy action and expiry. It does not assert OCI provenance, registry identity or transparency inclusion.
- `aprime/deployment-template-bytes/v1` binds SHA-256 of the **full exact Deployment JSON bytes**. It is a narrow lab profile, not the proposed SecureWorkload/JCS projection. The closed codec accepts only apps/v1 Deployment, exact name/namespace/owner annotation, matching labels, optional nonnegative replicas, and one named container with an immutable image digest. Ambiguous JSON, aliases, null, extra fields and unsupported pod options refuse. It never reserializes the retained body.
- `executorstore` uses one explicit primary mTLS connection and READ COMMITTED transaction, checks under parent/claim locks, and returns success only for a confirmed fresh consume. `003_executor_pep.sql` extends **isolated dispatchgate 001**, leaving 001/002 and operationstore 001–014 unchanged. New operator-only OID and immutable preparation pins are initially empty. SQL cannot check DSSE; the executor role and trusted Go process remain part of the trust boundary.
- After consume, the service rechecks. Its opaque command has no public constructor; copies share a single Claim. The transport authenticates dedicated MutateOwned credentials, CA/name/SPKI and the explicit IP endpoint, rechecks again after TLS, then sends one fixed POST. Proxy, HTTP/2, redirects, connection reuse, automatic retry and fallback are disabled or refused. No replacement path, body, target, credential or profile can be supplied through the command.

`Result.UseCommitted=false` means **unconfirmed**, never proof of an unused marker. A lost COMMIT reply can leave the use committed and false. Any confirmed consume stays consumed even on post-TLS refusal, HTTP 409 or lost response. HTTP response/status/body digest is transport metadata, not a deployment verdict, ResourceBinding, proof of NO_EFFECT, or permission to resend/release the hold. Late revocation after the last check is not fenced at the Kubernetes server.

<a id="run"></a>

### Run

The runner accepts only its owned DB and loopback API. It never uses a kubeconfig or an external DB URL. Cached ordinary Debian Docker images are required; there is no pull and no Alpine. `/tmp/aprime-pg-modcache` must contain the exact `go.mod`/`go.sum` modules. Build uses no network. Image tags are resolved to IDs before runtime; each new output directory must be absent.

```sh
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -count=1 ./conformance/executor \
  ./internal/aprime/application/executor ./internal/aprime/adapters/executorcodec
python3 -I -B conformance/executor/check.py --output /tmp/pep-new-evidence
python3 -I -B conformance/executor/mutate.py --output /tmp/pep-new-mutants
```

`runtime_test.go` composes actual crypto, strict codecs and loopback mTLS HTTP with a **fake ledger**. `check.py` builds a Go process in Docker and runs it with **real PostgreSQL 18**, a real use ledger, OpenSSL-generated signatures and an owned Python mTLS HTTP fixture. The Go runtime is non-root, read-only, has no signer keys, and uses host networking solely for explicit owned loopback endpoints. The API fixture is **not Kubernetes**. Public evidence contains requests/policies/public keys and SQL/process receipts; temporary signing/client private keys are destroyed. The PG fault proxy owns test PKI and drops a real backend COMMIT completion; it is a fault fixture, not a hostile-MITM experiment.

The live suite checks exact POST/no replay, bad release signature, foreign command, artifact purpose, Guard Deny, wrong TLS pin, redirect, AlreadyExists, lost HTTP response, post-TLS revocation, stale gate/lease/worker/OID, and lost COMMIT response with committed use/no HTTP/no replay. Mutation runner changes temporary source copies only; a compile/setup error never counts as detection.

<a id="open-product-work"></a>

### Open product work

Preparation/claims/reservations/qualification in this gate profile are privileged synthetic fixtures. Their real producers, full budget/hold accounting and the joined bridge from release-admission operationstore 001–014 are not implemented by this slice. A generated local policy file is an operator assertion, not a signed trust-bundle loader, enrollment or a trusted Controller intake pipeline. The developer process deliberately has no production CLI integration.

Owned SSA Update and adoption fail closed pending verified Witness/binding and FW-03/FW-04. Tor profiles, actual Kubernetes mutation/RBAC/SSA, independent outcome classification and production deployment remain open. Existing witness collection restrictions are unchanged. Passing this suite does not close all K4/K12 gates.
