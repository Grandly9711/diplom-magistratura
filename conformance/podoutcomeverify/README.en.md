# Independent Pod-report verification

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The reader supplies trust roots, expected work and AsOf. The hybrid profile requires P‑256 and ML‑DSA‑44 signatures on one Statement and delegation from a separate root.

Prepare `CONFIG`, `EXPECTED` and `ENVELOPE` from separate sources. `AsOf` specifies historical assessment time. Match `ImageID`, `PodUID`, evidence time and `EnvelopeDigest` against the inputs. Historical success keeps `CurrentTrust=false`. To require a second signature select the strict profile in trusted `CONFIG` and enroll the public delegation. A live assessment needs its own current-state sources and checkpoint.

**How to interpret the result**

Historical success reports CISuccess=true and CurrentTrust=false. Removing, damaging or substituting the required signature causes refusal.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [run.go · ReadConfig](../../internal/aprime/bootstrap/podoutcomeverify/run.go#L70)

Check or fixture · [check-mldsa44.py · invoke](check-mldsa44.py#L17)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

Use the Go version from go.mod, OpenSSL with ML‑DSA‑44 and the archived Git evidence. The cryptography article gives the CLI build and refusal criteria.

```sh
python3 -I -B conformance/podoutcomeverify/check-mldsa44.py --verifier tmp/bin/aprime-pod-outcome-verify
```

<a id="record"></a>

<a id="independent-present-pod-v2-outcome-consumer"></a>

## Independent present-Pod v2 outcome consumer

`aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE` reads bounded public files only. It authenticates actual P256/DSSE BEFORE Statement decoding, then checks independent exact CI/plan/terminal/work/node/head/qualification pins, actual Witness and platform Ed25519, protected Pod projection and the original receipt/ challenge/deadline. Separate signed purpose/root states must be active and fresh at explicit `Trust.AsOf`; signer issuedAt cannot renew proof. Only the unchanged present-Pod/v2 `succeeded / fields_match / unknown / unbound` profile is accepted.

Exit0 plus `CISuccess=true, CurrentTrust=false` describes the exact request at that explicit assessment time. It is historical knowledge under the named roots/ snapshots, not current wall-clock trust, causal authorship, ownership, no-effect, a new binding or retry permission. Error gives exit1 and empty stdout; usage2. V1 absence profiles and their separate non-success CLI remain unchanged.

Public `bootstrap/podoutcomeverify.Config` contains:

- `Version="aprime-pod-outcome-consumer/v2"`;
- `Trust`: the existing public scope/AsOf/limits, Outcome authority/root/state file pins, and independently rooted Witness bundle/state pins;
- `Qualification`: `RootPublicKey` PEM path, independent `Anchor` and full `Expected` physical spec/binding/separate-key enrollment.

Expected input is the complete independently retained `podoutcome.Expected`: CI context, plan/terminal versions and `Pod` work/node/head/qualification. The JSON-omitted Intent.Template is restored from retained Pod.Work.Template only. Do not construct expected values or roots from the candidate. Inline root bytes, credentials/endpoints/unknown fields, null and ambiguous aliases refuse.

`aprime-pod-outcome-current verify CONFIG EXPECTED ENVELOPE` additionally requires fresh primary mTLS reads of an independent active policy head and a separate floor CAS, Linux checkpoint persistence and process wall-clock samples. Exact head is rechecked before/after crypto and after persistence. No config AsOf, offline/static-floor fallback, KMS/OperationStore/Kubernetes capability exists. Exit0 includes `Outcome.CISuccess=true, CurrentTrust=true` and the confirmed `Checkpoint` receipt. This means bounded fresh known trust at the reported time, not knowledge of unseen revocations or a distributed multi-authority snapshot.

Read `EvidenceReceivedAt` and `ImageID` alongside `AsOf`, `ValidUntil` and `CurrentTrust`. The current CLI nests these fields under `Outcome`. A refused verification exits with an error and emits no result. The local delayed revocation experiment reuses the same signed envelope in both modes. A second check runs the historical CLI with public reports from two archived clusters, each with its own retained roots and expected target. [Commands and observations](../../docs/trust-revocation.en.md)

The current config has `Version="aprime-pod-outcome-current/v2"`, `CheckpointDirectory`, initial independently retained `Floor`, `Verification` (the public config above with AsOf omitted/zero), `FloorAuthority` service/ incarnation and `Database`, and `HeadAuthority.Pin` plus a distinct `Database`. Each connection fixes IP/port/name/LOGIN/TLS; PG* ambient inputs refuse. Runtime has only floor writer and policy-head reader TLS keys, no outcome/Witness/root signing key or token. The preprovisioned0700 checkpoint has0600 lock/head.json; missing/corrupt state never initializes itself. Existing v1 checkpoint/floor and signed key-state formats are reused as data protocols, never as a v1 verifier.

`... adopt CONFIG PURPOSE PUBLICATION` persists an actual signed deny independent of outcome/head validity. `... recover CONFIG` requires the separately registered read-only floor recovery LOGIN. Adoption/recovery exit0 is administrative, not CI success. Lost remote CAS COMMIT returns zero; remote may be ahead, local state is not silently repaired, verification cannot repeat blind CAS. Explicit recovery only copies the authenticated exact head forward. Known deny stays deny after expiry and old config; restoring local cache cannot lower the external floor.

Production root custody/distribution, active refresh/new-key enrollment, full floor/head-authority restore and wall-clock integrity remain separate gates. V2 SecurityOperator-to-snapshot publication is not added here; root-signed v2 status provisioning/delivery is an independent obligation. Current verification uses known fresh snapshots, not an OperationStore accepted/status assertion. Pod facts describe a bounded eight-read interval, not an atomic or runtime measurement. General audit remains deferred.

The Docker runner composes real qualified Executor/kind/Cilium/Witness/PG/OpenBao UBI with one marker-backed v2 signature and an independent consumer. Extra valid outer signatures over malicious fixtures are explicitly operator KMS re-signs, not production marker issuance. Current tests use distinct primary floor/head credentials, real lost COMMIT and explicit recovery/rollback/deny cases. All services then stop before the public-only network-none offline matrix. Mandatory cleanup and source pins cannot be waived. Named source controls use complete GREEN → named semantic RED → complete restored GREEN, not a coverage claim.

```sh
python3 -I -B conformance/podoutcomeverify/check.py --output <new-directory> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet <owned-unused-subnet> \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podoutcomeverify/mutate.py --output <new-directory>
```

<a id="экспорт-квитанции-из-operationstore"></a>

### receipt exports from OperationStore

When preparing a new public profile, the signer role owner can read the previously accepted Attempt ID certification. A separate new profile directory pre-places `config.json`, `expected.json` and public materials. In the command below, `$reader_profile` belongs to the database credentials holder, `$attempt_id` is taken from the expected work. The renaming is performed only with the code 0.

```sh
aprime-pod-attestation-read "$reader_profile" "$attempt_id" > "$profile/receipt.pending" &&
    mv "$profile/receipt.pending" "$profile/receipt.json"
```

The registrar checks the entire JSON with `Historical=true` and `Attestation.Replayed=true`, correlates the signed envelope with the expected work, and pins the SHA-256 of all bytes of the file along with the final string translation. For previously saved flat receipt signature, registration by its original bytes is also supported. The publisher receives a public directory, independently stored digest registration and its own Kubernetes API profile. [Reading team](../../cmd/aprime-pod-attestation-read/main.go) · [Review of two archival readings](test-registration.py)

<a id="сохранение-и-восстановление-публикации"></a>

### Preservation and restoration of publication

One registration links the historic Pod v2 result to one generation `SecureWorkload`. In preparation, the operator specifies `Target` with fields `ClusterIdentity`, `Namespace`, `Name`, `UID` and integer `Generation`, as well as `EnvelopeDigest` from an independently stored copy of the envelope. The first three target fields are checked for the expected operation. The ownership of UID and the generation of this operation is determined by the operator. In archival experiments, Kubernetes API gives UID and generation to the test resource.

The public profile directory must contain `config.json`, `expected.json` and `receipt.json`. Paths to public keys and signed documents in the configuration should be allowed at each run. The first command is executed when registering in a trusted environment with a previously prepared binding file and a free exit path. The second one is performed during recovery. In the example, commands are run inside a disposable container.

```sh
aprime-pod-outcome-verify --prepare-registration "$profile" --binding "$binding" > "$profile/registration.json"
aprime-pod-outcome-verify --registered "$profile" --pin "$enrolled_pin"
```

After successful preparation, the operator retains accurate bytes. `registration.json` and pass it on SHA-256 species `sha256:<64 строчных hex-символа>` publisher through an independently protected configuration. When restarting, `enrolled_pin` is taken from this configuration. Pin covers the translation of a line at the end of the manifesto. Replacing absolute paths, `AsOf` time, or formatting any of the three input files requires separate registration. Substituting the most independent pin goes beyond experience.

| Step. | What the consumer checks | Observable result |
|---|---|---|
| Preparation | Expected work, independent roots, DSSE, metadata receipt and time of historical assessment | stdout contains a manifest version of `aprime-secureworkload-publication/v1` with values `Binding`, `ConfigDigest`, `ExpectedDigest`, `ReceiptDigest` |
| A new process | First the pin manifesto, then SHA-256 of the same bytes of the three files that it will disassemble. Then sign and link the report to the operation. | Code 0 and JSON with `Target`, `StoredAt` and `Outcome`. The historic result of `Outcome.CurrentTrust=false` |
| Changed receipt, target or estimated time | Comparison with independently saved bytes | Code 1, diagnostic message in stderr, empty stdout |
| Registration is consistent with files, but the signature is corrupted | Cryptographic verification of the saved envelope | Code 1, empty stdout |

To repeat from the root of the project, run `sh conformance/gitopshealth/run-docker.sh`. The `pod-publication-registration` step extracts public data from the Git history and triggers CLI by a separate process for each validation. Step `secureworkload-envtest` measures `PUT /status` calls on local API and rereads the object. The original `aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE` mode is also included in positive control. [Test CLI](test-registration.py) · [Experience with Kubernetes API](../gitopshealth/README.en.md)

<a id="регистрация-по-попытке-operationstore"></a>

### Registration for an attempt at OperationStore

To register a version of `aprime-secureworkload-publication/v2`, the trusted party collects five public entries. Each entry provides a separate basis for verification.

| File. | Origin and verification |
|---|---|
| `config.json` and `expected.json` | Pre-registered keys, historical verification time and expected work including cluster, purpose, intent, plan, operation, effect and attempt. |
| `attempt.json` | One JSON from `pipeline_api.read_secureworkload_attempt(intent_id, revision, attempt_id)` under LOGIN acceptance. Contains the first adopted UID and generation, digest specifications, release resolution and affiliation of the attempted operation. |
| `release-envelope.json` | Precise bytes of DSSE resolution, whose signature is verified at acceptance. Their SHA-256 is verified with `Operation.ReleaseEnvelopeDigest` from 037 exports. |
| `receipt.json` | Complete stdout `aprime-pod-attestation-read` from a separate trusted subscriber channel. `Historical=true` and `Attestation.Replayed=true` are required. The verifier checks the signatures of the Pod result, its own digest, Attempt ID and times. |

Inside the environment with a staff team, specify in `profile` the prepared catalog. The `registration.next` path is designed to run in a new directory. After successful verification, save the digest manifesto in a secure publisher configuration. For the new process, `enrolled_pin` is taken from this configuration.

```sh
aprime-pod-outcome-verify --prepare-store-registration "$profile" > "$profile/registration.next" && mv "$profile/registration.next" "$profile/registration.json"
aprime-pod-outcome-verify --registered "$profile" --pin "$enrolled_pin"
```

After restarting, the verifier reconfirms the bytes of all five inputs, outputs the binding from the acceptance export and checks the signed result. The v1 profile with operator binding uses the previous format. Cluster A and B materials allow for verification of agreed signatures and failures when cross-filing. UID and the generation in these archival controls set the local test environment. [CLI checks](test-registration.py) · [Experience with the new DB](../releaseadmission/README.en.md#попытка-принятой-операции)
