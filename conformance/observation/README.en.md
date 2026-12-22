# Independent Deployment observation

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The witness receives a challenge, reads the Deployment over mTLS and signs its snapshot. A separate process verifies the stored bytes under its own database login.

**How to interpret the result**

Match the request ID, time and witness key before using the result. Independent observation records state at the time of the read.

**Objects and fields**

| Element | How to read it |
|---|---|
| Request and evidence | Target and challenge bind a read to the work for which the snapshot was requested. Compare both with independently retained expectations. |
| Bytes and digest | A digest identifies exact content. The signature and public-key enrollment establish who may attest that content for this purpose. |

Implementation · [service.go · NewCollector](../../internal/aprime/application/observation/service.go#L205)

Check or fixture · [check.py · main](check.py#L179)

[Definitions](../../docs/wiki/entities.en.md#witness) · [Algorithm](../../docs/wiki/workflows.en.md#proof) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 ./conformance/observation
```

<a id="record"></a>

<a id="observationwitness-профиль-сбора-v1"></a>

## ObservationWitness: collection profile of v1

`aprime-witness` handles one request: reads the exact Deployment via mTLS, signs the challenge and actual snapshot Ed25519/DSSE, and atomically stores payload/envelope in PostgreSQL. `aprime-observation-check` is a separate Controller process with its own DB identity; it reads the saved bytes, checks them with the received DSSE backend and the foreign key Witness, then records the result. It is a part of Controller, not a complete Controller /Executor or deployment cycle.

The profile does not claim a match with intent. `declaredTargetDigest` from Effect does not equate to SHA-256 HTTP - answer: FW-03 is open. Presence gives `unavailable`, the exact Kubernetes `404 Status/NotFound` - `currently_absent`. The TLS, timeout, redirect, `403` or `5xx` error does not give snapshot. UID, creationTimestamp, resourceVersion and managers are signed as facts; they do not prove the causality or affiliation of an object to sending an Executor.

FW-04 is open. Signature is verified for explicitly stated proof; proof is not automatically selected. `013_observation_bytes.sql` blocks terminal finalization **profile**, including legacy-shaped proof without byte strings. The public old `submit_evidence` does not accept the new profile; historical profiles retain their API. The privileged operator stays outside this boundary.

<a id="запуск-и-конфигурация"></a>

### Launch and configuration

```sh
aprime-witness --config /run/witness/config.json --request REQUEST_UUID
aprime-observation-check --config /run/controller/config.json --verification VERIFICATION_UUID
```

All files and authority are set by the operator. Witness receives only its signing key, Observe client certificate and its DB certificate. Checker receives a public trust bundle/root and another DB certificate. It fails if you have WitnessPrivateKey or Kubernetes credentials. KUBECONFIG, SA token, system CA and proxy are not used. Non-empty `PG*` variables are rejected by **before** parser pgx so that libpq service/pass files do not become an additional configuration channel. One process is one connection, one request, deadline 30 s, without retry. Losing a response to submit requires reading the request; it is not permission to repeat Effect.

Configuration field names are register-dependent and should match the example exactly. Repeated keys at any level, Unicode/case aliases, `null` and incorrect UTF-8 are rejected prior to public key and connections. Optional fields are skipped; field order, spaces, and JSON escapes of the exact name are not limited. Configuration remains a trusted operator input: rigorous analysis does not verify its origin.

Configuration form Witness (values are replaced by operator; secrets are not given here):

```json
{
  "Purpose": "witness",
  "Scope": {
    "StoreID": "00000000-0000-0000-0000-000000000001",
    "ClusterID": "00000000-0000-0000-0000-000000000002",
    "Namespace": "test-ns",
    "Deployment": "test-app",
    "Container": "app",
    "EndpointDigest": "sha256:<SHA256 канонического HTTPS origin без / в конце>",
    "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf API server>"
  },
  "TrustFile": "/run/witness/trust.json",
  "TrustDigest": "sha256:<SHA256 всего DSSE bundle>",
  "RootPublicKey": "/run/witness/operator.pem",
  "WitnessPrivateKey": "/run/witness/signing.key",
  "Database": {
    "Address": "127.0.0.1", "Port": 5432, "Name": "owned", "User": "witness_login",
    "TLS": {
      "CAFile": "/run/witness/db-ca.pem", "CertificateFile": "/run/witness/db.pem",
      "KeyFile": "/run/witness/db.key", "ServerName": "db.example.test",
      "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf PostgreSQL>"
    }
  },
  "Kubernetes": {
    "Endpoint": "https://127.0.0.1:6443",
    "TLS": {
      "CAFile": "/run/witness/api-ca.pem", "CertificateFile": "/run/witness/kube.pem",
      "KeyFile": "/run/witness/kube.key", "ServerName": "api.example.test",
      "LeafSPKIDigest": "sha256:<тот же pin, что Scope.LeafSPKIDigest>"
    }
  }
}
```

Checker uses `Purpose: controller`, the same external Scope/Trust pins and its Database, without Kubernetes/WitnessPrivateKey. fields, Endpoint is explicitly specified. The database returns digest and identifiers, not URL or credential. Supported by one IP PostgreSQL without DNS/fallback. Both connections require TLS 1.3, normal chain/name/term check and additional leaf SPKI pin. Rotation is a new configuration.

Trust bundle - DSSE with `payloadType=application/vnd.aprime.witness-trust.v1+json`, signed by a separate operator Ed25519 key. Externally, root public key and SHA-256 **everything** bundle are fixed. Payload - canonical struct-JSON from `observationcrypto.TrustDocument`: version `aprime-witness-trust/v1`, UUID KeyID, `purpose=observation_witness`, base64 raw public key, epoch, NotBefore/NotAfter. It is an offline profile of a single key; KMS/HSM, online distribution and revocation root are not implemented. Key file does not protect against root node.

The Signed Observation uses a different payloadType: `application/vnd.aprime.observation.v1+json`. Canonical encoding of v1 is a specific JSON Message/Challenge/Snapshot with UTC RFC3339Nano, defined field order and Go escaping; verification requires byte-for-byte reserialization. This is not a JCS digest desired spec. General DSSE rules implement the adopted backend.

<a id="повторение-проверок"></a>

### Repeated inspections

You need **prearranged** Go >= 1.26, Docker, OpenSSL, Python, module cache, PostgreSQL 18 images and golang: 1.26. Runner does not install anything: `GOPROXY=off`, `GOSUMDB=off`, `GOTOOLCHAIN=local`, Docker `--pull=never` with the already existing image ID. Current local cache: `/tmp/aprime-pg-modcache`, Go: `/usr/local/go/bin/go`. New output directories are required.

```sh
python3 -I -B conformance/observation/check.py --unit --postgres --output /absolute/new-output
```

By the decision of the owner from 06.11.2026, it is allowed to prepare actual ordinary official Docker images; Alpine is not in use. The choice of images is clearly defined:

```sh
docker pull postgres:latest
docker pull golang:latest
python3 -I -B conformance/observation/check.py --unit --postgres \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-latest-output
```

Before creating test environment, the runner checks **both** local images, captures image ID and RepoDigests in the report, then runs containers over ID with `--pull=never`. The missing process image fails to create PostgreSQL. Preparation of /pull is performed separately by the operator; re-moving the tag does not change the already selected image ID. PostgreSQL is currently limited to major 18. Older `postgres:18`/`golang:1.26` values remain defaults to repeat the previous profile. The process image must contain `go`, `sh` and `cat`; the verified executable profile uses the official Go image. The Go version inside the container is written separately from the host compiler. This is a new verification environment; the old evidence is not rewritten.

`python3 -I -B conformance/observation/test_images.py` checks the preparation without real Docker: failure when the missing image and start on the saved ID after permission mutable tag. These checks are also included in `--unit`.

`--unit` runs race/TLS/parser/crypto/application checks and six Go mutants on individual copies. `--postgres` creates a owned PostgreSQL 18, establishes historical inputs and 001 – 013, tests SQL admission and mutant eligibility, then runs the real Go binaries in **separate-container** over mTLS PG and the explicitly test HTTPS API. Positive signatures are checked by OpenSSL. Controller-key, an alien payloadType and a modified signature give `invalid` in the database. SQL-only fixture `valid` with intentionally incorrect bytes is used separately only for SQL guard oracle; it is not considered a cryptographic result.

Kind mode is 06.11.2026-tested on the usual Docker images PostgreSQL 18.6 and Go 1.27.3, kind v0.33.0/node v1.37.0 and kubectl v1.37.1. Explicit Linux profile of the internal IP node is used:

```sh
python3 -I -B conformance/observation/check.py --kind \
  --kind-bin /absolute/kind --kubectl-bin /absolute/kubectl \
  --kind-subnet 172.30.221.0/24 --kind-internal-endpoint \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-kind-output
```

Preflight requires a kind v0.33.0 and an existing `kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5` image. If no image is available, exit 2 **beforehand** PG/cluster, no download. Where available, local image ID and a separate internal Docker network are used. `--kind-subnet` is mandatory: the operator selects an unoccupied private IPv4 /24; this example was free on the run machine. Only the test environment network changes. Its gateway is fixed via read-only `/etc/hosts` of its own node: this eliminates an empty DNS IP in the entrypoint kind without default route at the internal bridge. The settings of Docker daemon, host DNS and existing networks are unchanged.

Docker 26 does not publish a API port from this internal network. In the explicit `--kind-internal-endpoint` profile, the only detectable kind error is the final export of external kubeconfig after the control-plane is ready. Her exit 1 and cause are preserved in the report. Other errors still stop the run. To work, you export your own internal kubeconfig; the address is taken only from the exact live Docker node of the required image/cluster label / network, then independently checked TLS, `/readyz`, server version, RBAC and apiserver audit. Endpoint is fixed before the challenge is issued and remains the only one in Witness config. This is a separate vetted profile; a successful stock `kind create` with loopback-export is not stated here.

If the node image lacks built-in Kubernetes images, the launch should drop, not pump them. Kubeconfig/CSR/namespace/cluster belongs only to test environment; the owner's worker kubeconfig is not readable. The real five RBAC 403, exact GET URI, signature/verification of the two observations and cleanup passed in the specified internal profile. Workload replicas are zero; running Pod/effect doesn't prove that. The results and remaining boundaries are in [06.11 report](../../handoff/ARCHIVE.en.md#handoff-implementation-observation-docker-2026-11-06.md).

Operator credentials, signing keys and TLS keys are removed in cleanup, binary artifacts and private state directories are not included in handoff. Reports and the exact area of the verified is in [handoff](../../handoff/ARCHIVE.en.md#handoff-implementation-witness-runtime-2026-10-28.md).
