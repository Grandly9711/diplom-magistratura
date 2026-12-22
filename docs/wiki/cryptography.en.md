# NeGNU SHUE — transport confidentiality, image publishers and outcome signatures

<details>
<summary>In other languages</summary>

[Русский](cryptography.ru.md) · **English** · [简体中文](cryptography.zh-CN.md)

</details>

[Home](../../README.en.md) · [Entities](entities.en.md) · [Modules](modules.en.md)

A single release raises three questions. Someone may keep a recording of a session, a registry may serve another publisher’s image, or a reader may receive a report from an unenrolled signer. Each decision has its own trusted inputs and observations.

| Question | Who decides | What to observe |
|---|---|---|
| Who could read a recording of today’s session in the future? | The TLS 1.3 client and server negotiate a key-exchange group | The completed handshake group at both ends and the server GET count |
| Who published the image about to run? | Target Kubernetes admission evaluates registry evidence and publisher identity | Three API decisions for an enrolled, missing and foreign signature |
| Who attested to the observed outcome? | The NeGNU SHUE public verifier checks a signed Statement against an independently retained request | Exit code, envelope and payload digests, `AsOf`, `CISuccess` and `CurrentTrust` |

[Transport](#tls) · [OCI admission](#image) · [Keys and report](#signature) · [Reproduction](#reproduce)

<a id="tls"></a>

## Session confidentiality

ML‑KEM contributes to session key establishment. A hybrid group combines it with a classical key exchange. With trusted endpoints this addresses an observer recording traffic today to try to decrypt it much later. Certificates authenticate peers. Chain, name, time and pinned public-key checks apply alongside group negotiation. [Client options](../../internal/aprime/adapters/securetls/config.go#L95) · [Go TLS groups](https://go.dev/src/crypto/tls/common.go)

Set `"RequireHybridKeyExchange": true` in the client TLS options for the particular service. Omitting it uses Go’s group policy. The Linux fixture exercised `PodFeedConfig.Open → Fetch` with the direct route to a pinned loopback mTLS HTTPS service. The cases varied the server’s offered group and the client flag. The client traced handshake completion. The server read the group in its HTTP handler. The successful response was the two-byte body `{}`. [Transport test](../../conformance/truststatedelivery/handshake_test.go)

| Reader policy | Server offer | Group at client and server | GETs | Client body bytes |
|---|---|---|---:|---:|
| Default | X25519MLKEM768 | X25519MLKEM768 | 1 | 2 |
| Default | X25519 | X25519 | 1 | 2 |
| Hybrid required | X25519MLKEM768 | X25519MLKEM768 | 1 | 2 |
| Hybrid required | SecP256r1MLKEM768 | SecP256r1MLKEM768 | 1 | 2 |
| Hybrid required | SecP384r1MLKEM1024 | SecP384r1MLKEM1024 | 1 | 2 |
| Hybrid required | X25519 | Client recorded handshake failure | 0 | 0 |

In the last case the client reached TLS. A zero group in the log means no successful handshake was recorded. The production server’s choice requires a trace from that connection.

<a id="image"></a>

## Admitting an image by publisher

An NeGNU SHUE release authorization binds the CI request, target and image digest. The supplied Jenkins rule requires the container reference to be on an operator allowlist. The Retain manifest also pins a digest. Those checks establish which bytes were authorized for this work. Authenticating the publisher requires a separately enrolled registry policy and trusted identity such as an OIDC issuer/subject pair or a public key. [Jenkins admission](../../k8s/jenkins/admission.json#L83) · [Initial enrollment](../../k8s/jenkins/policy-parameters.yaml) · [Retain manifest](../../k8s/argocd/retain-pair/kustomization.yaml) · [Sigstore policies](https://docs.sigstore.dev/policy-controller/overview/)

1. Before testing, record the target namespace, applicable policy, trusted publisher, registry and three digests of a test application. One artifact is signed by the authorized publisher, one is unsigned and one is signed by a different publisher. If a separate digest allowlist applies, enroll all three in the test scope. Keep the Pod template and other fields identical.
2. Submit each Pod with `kubectl create --dry-run=server -f CASE.yaml -o json`. Retain the cluster context, API result, digest and linked audit event with its `auditID`. Verify the admission service covers this namespace and supports dry runs. Server dry-run invokes supporting admission and does not persist the Pod. [Kubernetes dry-run semantics](https://kubernetes.io/docs/reference/using-api/api-concepts/#dry-run)
3. Expect acceptance, refusal for a missing signature and refusal for a foreign signer. RBAC failure, a registry outage, unsupported dry-run or an unmatched policy leaves the publisher question open. Establishing that the application actually ran additionally requires its observed imageID and Pod state. The inspected evidence does not contain these three decisions from the target cluster.

<a id="signature"></a>

## Authority and signed bytes

The base signer requests ECDSA P‑256 from a KMS. Its envelope builder accepts an ASN.1 DER signature of 8 to 80 bytes. The legacy verifier searches the DSSE signature array for a valid P‑256 signature. A valid classical signature can therefore pass even when an adjacent new signature is damaged. The verifier operator opts into the exact profile `aprime-pod-outcome-consumer/p256-mldsa44/v1` independently of the candidate. [Classical signer](../../internal/aprime/adapters/outcomecrypto/envelope.go) · [Authority check](../../internal/aprime/adapters/outcomecrypto/authority.go#L45) · [Strict verifier](../../internal/aprime/adapters/outcomehybrid/verify.go#L113)

| Object | Who provisions it and what it binds |
|---|---|
| Classical policy | The operator pins the original authority envelope and Ed25519 root. The signed document constrains purpose, scope, validity and P‑256 signer. |
| Independent ML‑DSA‑44 root | The operator obtains its public key through a trusted channel. The root signs a delegation binding SHA‑256 of the exact classical authority document to SHA‑256 of the second signer’s public key. |
| Configuration `MLDSA44` | The strict profile requires an array containing exactly one entry. `RootSPKI` and `SignerSPKI` are different public keys in DER SubjectPublicKeyInfo. `Delegation` is the raw root signature. JSON encodes each value in standard base64. |
| Statement and DSSE PAE | Both signers authenticate the same encoded type and payload. ML‑DSA‑44 uses an empty context and a 2,420-byte raw signature. The `keyid` hint cannot select a trusted key. |
| Receipt and new envelope | The original database receipt identifies its classical envelope. Co-signing preserves the Statement bytes and changes the outer envelope digest. The second envelope is issued separately. |

The strict verifier requires both signatures and still checks the expected image, actual witness evidence, qualification and signed key states. Successful historical verification returns `CISuccess=true`, `CurrentTrust=false` at independently specified `AsOf`. Replacing trusted verifier configuration with the classical profile changes policy. Protect enrollment and update it if the second key is revoked. Witness, platform qualification and status publications continue to use their respective enrolled algorithms. [FIPS 204, key and signature sizes, Table 2](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf#page=26) · [RFC 9881 public-key encoding](https://www.rfc-editor.org/rfc/rfc9881.html)

```mermaid
flowchart TD
    O["Trusted operator configuration"] --> C["Verify Ed25519 authority policy"]
    O --> R["ML-DSA root verifies signer delegation"]
    C --> P["Verify P-256 over exact DSSE PAE"]
    R --> M["Verify ML-DSA-44 over the same PAE"]
    P --> A{"Both signatures and expected release verified?"}
    M --> A
    A -->|Yes| V["Historical verdict at AsOf"]
    A -->|No| E["Refusal with no result JSON"]
```

<a id="reproduce"></a>

## Local reproduction

Use Linux, the Go version in `go.mod`, available pinned dependencies, Git history containing the public fixture, Python and OpenSSL with ML‑DSA‑44. Run from the repository root in a prepared container. The fixture creates fresh temporary keys, reuses an authentic archived P‑256 report and obtains the second signature from independent OpenSSL. [CLI interoperability test](../../conformance/podoutcomeverify/check-mldsa44.py) · [Adapter regressions](../../internal/aprime/adapters/outcomehybrid/verify_test.go)

```sh
go test -count=1 -v -run '^TestFeedKeyExchange$' ./conformance/truststatedelivery
go test -count=1 ./internal/aprime/adapters/outcomehybrid
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/aprime-pod-outcome-verify ./cmd/aprime-pod-outcome-verify
python3 -I -B conformance/podoutcomeverify/check-mldsa44.py --verifier tmp/bin/aprime-pod-outcome-verify
```

The local run checked 16 CLI decisions, including a classical control, hybrid success, reversed signature order, missing and damaged signatures, a foreign signer and an invalid delegation. For each of the three main negative controls, the strict CLI returned exit 1 and empty stdout. Removing the additional signature requirement in a separate sensitivity check caused all three corresponding regressions to fail.

For your own envelope, obtain the delegation and message bytes with the commands below. The root owner checks the authority document and signer public key before signing `delegation.pae`. The enrolled signer signs `outcome.pae`. Both use pure ML‑DSA‑44 with an empty context. Supply the strict version and one enrollment in `strict.json`. Signing keys remain with their owners. [CLI entry points](../../cmd/aprime-pod-outcome-verify/main.go) · [Envelope assembly](../../internal/aprime/bootstrap/podoutcomeverify/cosign.go)

Use a fresh working directory and add the built CLI’s directory to `PATH`. `root.der` and `signer.der` contain previously checked public keys. Each OpenSSL signing command runs under its respective fixture key owner. Only public inputs and signatures pass between those roles.

```sh
aprime-pod-outcome-verify --mldsa44-delegation-input authority.json signer.der > delegation.pae
openssl pkeyutl -sign -rawin -inkey "$ROOT_KEY" -in delegation.pae -out delegation.sig
aprime-pod-outcome-verify --mldsa44-signing-input classical.json expected.json original.json > outcome.pae
openssl pkeyutl -sign -rawin -inkey "$SIGNER_KEY" -in outcome.pae -out outcome.sig
python3 -I -B - <<'PY'
import base64
import json
from pathlib import Path

def public_bytes(name):
    return base64.b64encode(Path(name).read_bytes()).decode("ascii")

config = json.loads(Path("classical.json").read_text())
config["Version"] = "aprime-pod-outcome-consumer/p256-mldsa44/v1"
config["MLDSA44"] = [{
    "RootSPKI": public_bytes("root.der"),
    "SignerSPKI": public_bytes("signer.der"),
    "Delegation": public_bytes("delegation.sig"),
}]
with Path("strict.json").open("x") as target:
    json.dump(config, target)
PY
aprime-pod-outcome-verify --mldsa44-assemble strict.json expected.json original.json outcome.sig > hybrid.json
aprime-pod-outcome-verify strict.json expected.json hybrid.json
```
