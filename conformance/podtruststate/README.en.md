# Publishing deny events for two roles

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

Outcome-authority and witness revocation events enter separate streams. The publication binds purpose, revision and cryptographic key identity.

**How to interpret the result**

The consumer accepts its enrolled stream only. Crossing the freshness boundary requires a new trust decision.

**Objects and fields**

| Element | How to read it |
|---|---|
| Assessment time and purpose | Assessment time, key purpose and the status stream constrain the verdict. The same report can have different verdicts at different times. |
| Revision and checkpoint | Revision and digest jointly identify accepted state. A current-trust claim also depends on freshness and revocation status. |

Implementation · [029_pod_trust_state_publication.sql · pipeline_admission.capture_pod_outcome_trust_state](../../sql/operationstore/029_pod_trust_state_publication.sql#L65)

Check or fixture · [check.py · main](check.py#L258)

[Definitions](../../docs/wiki/entities.en.md#checkpoint) · [Algorithm](../../docs/wiki/workflows.en.md#trust) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatepublish
```

<a id="record"></a>

<a id="v2-securityoperator--signed-state--fenced-consumer"></a>

## v2 SecurityOperator → signed state → fenced consumer

This deny-only slice connects actual `027` v2 outcome authority events and Witness suspect/revoke events to separate `029` streams. It uses the existing root-signed `aprime-offline-trust-state/v1` data protocol and generic checkpoint format. It adds no active issuer, restoration, refresh, new signing profile or implicit v1/v2 interpretation. Existing migrations001–028 and packets stay intact.

Commands:

```sh
aprime-pod-trust-state-publish <publisher-config>
aprime-trust-state-serve <serve-config>
aprime-pod-trust-state-fetch <fetch-config> outcome_attestation
aprime-pod-trust-state-fetch <fetch-config> observation_witness
aprime-pod-outcome-current verify <consumer-config> <expected> <envelope>
```

Publication/fetch exit0 confirms one administrative operation; it never grants CI success. Error exits1 with empty stdout; usage exits2. The independent current v2 verifier alone can return `CISuccess=true, CurrentTrust=true`, after original CI/Pod/Witness/qualification checks, current head, signed state and floor checks. Unknown/missing/expired state or ambiguous persistence gives no fallback/retry.

<a id="provisioning-and-authority"></a>

### Provisioning and authority

Use an owned, quiescent database migration installation through029. The operator enrolls an immutable original active state, exact v2 authority/Witness delegation, root/scope/key/bundle pins in `pod_trust_state_streams`; an initial revision in `pod_trust_state_heads`; actual publisher LOGIN/OID/stream rows in `pod_trust_state_publishers`. Grant only `pipeline_pod_trust_state_publisher`. Witness SecurityOperator additionally needs actual LOGIN/OID/key enrollment in `pod_witness_state_operators` and existing `pipeline_incident_responder`. The scoped outcome operator uses027's existing LOGIN/OID/scope protocol. Runtime publishers cannot enroll, revoke sources, reset heads, mutate raw tables, call legacy publisher APIs, sign outcomes or contact Kubernetes.

`bootstrap/truststatepublish.PodConfig` has exact Version `aprime-pod-trust-state-publish/v2` and `Publisher`, using the existing explicit publisher config fields (Anchor, AuthorityID, root public/private file paths, BaselineFile, DelegationFile, OutputDirectory, Database mTLS). The root private PKCS8 file is process-owned, regular0600, no leaf symlink/hard link, with matching public root/digest. This remains an explicit operator file capability; production root custody/KMS/HSM, issuer identity lifecycle and backups remain separate work.

The public output is a provisioned0700 stream directory, regular0600 head/lock. Source provenance is captured in the source transaction using actual LOGIN/OID; caller actor_ref cannot select it. Only KeyState is root-signed. Unsigned State/Anchor/Source display fields are not offline signed event proof or trust.

The feed reuses `truststatedelivery.ServeConfig`: public head/lock read-only and separate feed server/client-CA/SPKI credentials, with no root or database keys. `truststatedelivery.PodFetchConfig` contains Version `aprime-pod-trust-state-fetch/v2`, Consumer (explicit `podoutcomecurrent.Config`, Version `aprime-pod-outcome-current/v2`) and Feed (explicit IP/port/server-name/CA/client-cert/key/server-SPKI). The argument selects the original trusted purpose/stream. No response field, redirect or URL selects roots/profiles/credentials. The fetch process needs public inputs, one local checkpoint, scoped independent floor writer and feed-reader credentials only; no head, publisher/producer, Kubernetes or outcome KMS credential is used.

<a id="failure-semantics"></a>

### Failure semantics

Source-before-stream locks and READ COMMITTED serialize capture/load/freeze/ accept/delivery. Exact canonical payload commits before root signing; actual root verification and current source checks precede acceptance and local installation. The immutable outbox fixes a30-second event-time window; replay cannot renew it. Source target/root changes and unsupported rotations block the enrolled stream. Old distributed bytes can still be retained; global instantaneous revocation is not claimed. No active refresh, polling or restoration protocol is supplied.

Fetch authenticates the root-signed deny and original enrollment, then confirms remote floor CAS and local fsync/rename/directory-fsync before a receipt. A lost COMMIT reply may leave the independent floor ahead. Normal calls refuse; explicit `aprime-pod-outcome-current recover` uses the separately enrolled read-only recovery identity. Recovery restores the exact signed deny. Old cache/config/feed active bytes cannot remove it. Known deny can be replayed after expiry using the same exact signed window; a first unseen expired deny refuses. Whole-world rollback, physical crash/HA, independent feed/floor administration and clock trust remain outside the qualified lab.

<a id="reproduction"></a>

### Reproduction

Use cached Debian Go/PostgreSQL/kind/UBI OpenBao only; these scripts never download images or dependencies. Go conformance tests are actual crypto plus explicitly labeled ledger models. The live profile uses one real Create201, eight independent Witness reads, one real KMS envelope, actual SecurityOperator source transactions, separate mTLS credentials, production publisher/feed/floor consumers, actual reply losses and SQL lock races. This does not qualify production deployment or a full architecture audit. Author/self-review are solo; general audit is deferred.

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatepublish
python3 -I -B conformance/podtruststate/mutate.py --output <new-directory>
python3 -I -B conformance/podtruststate/mutate_cli.py --output <new-directory>
python3 -I -B conformance/podtruststate/check.py --output <new-directory> \
  --kind <cached-kind> --kubectl <cached-kubectl> \
  --kind-subnet <owned-subnet> --cilium-manifest <cached-manifest> \
  --oci-directory <cached-oci>
```

The live harness composes `podoutcomeverify.Lab.enroll` after provisioning the producer and029. The original consumer `setup` still runs its original complete current/offline matrices; no inherited producer method is overridden. Failed setup/oracle drafts remain failed evidence, never semantic security detections.
