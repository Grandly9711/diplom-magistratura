# Signed publication of a deny event

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The publisher reads the SecurityOperator event and checks the stream purpose. Its signed publication binds the state to that event for an enrolled reader.

**How to interpret the result**

Publication at the source and adoption of the revocation by the client have separate timestamps.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [service.go · New](../../internal/aprime/application/truststatepublish/service.go#L121)

Check or fixture · [check.py · main](check.py#L212)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -buildvcs=false -count=1 ./conformance/truststatepublish
```

<a id="record"></a>

<a id="securityoperator-event--signed-trust-state-publication"></a>

## SecurityOperator event → signed trust-state publication

This is a one-shot **deny-only** publisher for the v1 offline KeyState profile. 022 atomically captures actual enrolled outcome revoke or Witness suspect/revoke events. It requires 001–021 and an owned, quiescent migration installation. Historical migrations/evidence are unchanged. Active enrollment, restoration, periodic refresh, root rotation and network distribution are separate protocols.

`aprime-trust-state-publish <publisher-config.json>` freezes exact canonical payload bytes with confirmed COMMIT, signs with this purpose's explicit operator Ed25519 root file, actually verifies the signature/current event at acceptance, then installs a public bundle under current source locks. Failure exits 1 with empty stdout; usage exits 2. Success exits 0 **for delivery only**, never CI deployment success. There is no implicit retry, credential discovery or daemon. The outbox is automatic; an operator invokes the publisher for the known stream.

The root's PKCS8 private file must be regular, owned by the process UID, 0600, without leaf symlinks/hard links. This is trusted operator file custody, **not root KMS/HSM protection**. Only this separate publisher receives the file and a purpose-specific publisher DB mTLS credential. Existing Controller, Witness, outcome KMS signer and public consumer configurations do not receive them.

<a id="operator-provisioning"></a>

### Operator provisioning

Provision outside runtime, using explicit public pins and a previously signed active KeyState plus its original signed authority/Witness delegation. The baseline is historical enrollment; its expiry is not refreshed. Current event state is fixed to 30 seconds and must fit within external root validity.

As the migration owner, insert one row into `trust_state_streams` with its exact baseline JSON, snapshot/scope/purpose/key/bundle/root pins, baseline epoch/revision and (outcome only) authority ID. Insert its `trust_state_heads` row at the baseline revision with `blocked=FALSE`. Enroll the actual publisher LOGIN and its current `pg_roles.oid` in `trust_state_publishers` for that stream, and grant only the `pipeline_trust_state_publisher` group. These definitions are append-only; runtime cannot enroll or reset them. A recreated LOGIN with a different OID is refused.

For an enrolled Witness key, additionally enroll its actual revoker LOGIN/OID/key in `witness_state_operators`, with the existing `pipeline_incident_responder` group. Caller-supplied `actor_ref` is ignored for authorization/provenance. Outcome revokers retain 020's independent LOGIN/OID/scope enrollment and group.

Preprovision one trusted 0700 output directory with regular 0600 `lock` and `head.json`, owned by the publisher UID. The initial head is a public JSON object:

```json
{"State": "<complete decoded baseline KeyState object>",
 "Anchor": "<external StateAnchor object, without RootPublicKey>",
 "Envelope": "<standard-base64 exact baseline DSSE envelope>"}
```

The strings above are placeholders for **objects**, not a runnable example. Head revision/stream identity are a trusted initial floor. Missing state never auto-initializes. Path ancestors and the filesystem/owner are trusted; rollback of the whole directory is not fenced. The full schema is `Publication` in `application/truststatepublish`; the live fixture provisions actual objects.

The strict configuration schema is `bootstrap/truststatepublish.Config`: `Anchor`, `AuthorityID` (empty for Witness), `RootPublicKey`, `RootPrivateKey`, `BaselineFile`, `DelegationFile`, `OutputDirectory`, and explicit `Database` address/port/name/user/TLS. Public baseline digest and root digest are external pins. `Database.TLS` follows the existing CA/client certificate/key, server name and leaf SPKI pin profile. PG environment variables are refused. The live harness contains a complete owned provisioning example; it never exports private keys.

<a id="delivery-and-consumer-boundary"></a>

### Delivery and consumer boundary

The file contains `State`, `Anchor`, base64 `Envelope`, `PayloadDigest`, and database-captured `Source`. Only the v1 KeyState is root-signed. Source provenance is outside that payload and is **not an offline cryptographic event proof**. Installation uses flock, file fsync, atomic rename and directory fsync. Same revision requires the identical whole bundle; epoch/revision rollback, stream changes and equal-revision forks refuse. Replay cannot extend event validity.

A new source event makes older SQL publications unavailable through the current gateway. Unsupported bundle/authority rotation blocks publication. Revoked Witness status cannot be weakened to suspected/active through its legacy API. Witness revoke keeps its legacy epoch; its snapshot revision advances.

The consumer must independently adopt the new Anchor's envelope digest and minimum epoch/revision, decode Envelope into its StateFile, and retain its previously trusted public root. SQL acceptance alone verifies no signature: a compromised publisher DB credential can poison an immutable row (availability), but the real publisher checks crypto before file delivery. Old distributed active bytes with old pins may remain usable until their old expiry. Instantaneous global revocation, remote publication and a consumer's persistent checkpoint are not provided by this slice.

<a id="focused-qualification"></a>

### Focused qualification

```sh
go test -buildvcs=false -count=1 ./conformance/truststatepublish
python3 -I -B conformance/truststatepublish/mutate.py --output <new-directory>
python3 -I -B conformance/truststatepublish/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

The live profile owns and cleans disposable Docker PostgreSQL, kind and UBI OpenBao resources. It produces one actual KMS outcome before revocation, uses separate purpose-root/publisher mounts, drives actual SecurityOperator SQL events, checks root signatures independently with OpenSSL, and consumes public inputs with network disabled. Initial active snapshots are operator fixtures. It checks source/outbox rollback, late acceptance failure, actual blocked event delivery, stale prepared signature, all three actual COMMIT reply losses, SQL-accepted bad signature refusal, role/OID separation, non-RC refusal (with an actual SQL semantic removal and restored positive check), rotation blocking and actual 30-second expiry. It does not perform a general/independent audit or claim workload rollout/image execution; replicas are zero and the owned test requires no workload Pods.

Unit failure models are labeled separately from actual PG transactions. Mutation controls require named semantic RED, baseline PASS and restored PASS; setup or compile failures never count. Fsync success is exercised, but abrupt process/host crash and injected fsync/rename failures are not qualified by this profile.
