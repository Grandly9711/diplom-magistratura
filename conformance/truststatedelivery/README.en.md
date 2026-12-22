# Delivering one signed trust state

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The profile pins the HTTPS service, server key and reader credentials. After Open, Fetch follows the selected route and hands the publication to verification.

For a direct client a completed TLS event contains the group ID. For SOCKS, count dials to the numeric proxy, direct dials, DNSStart and service GETs separately. An expired or not-yet-valid reader certificate is assessed locally. Each certificate fixture computes its own `CredentialDigest` from DER so a pin mismatch cannot masquerade as a validity check.

**How to interpret the result**

With hybrid exchange required, a classical-only peer fails TLS before GET. Count connection attempts, HTTP requests and accepted signed state separately.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [pod.go · Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44)

Check or fixture · [handshake_test.go · TestFeedKeyExchange](handshake_test.go#L24)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
go test -count=1 -v -run '^TestFeedKeyExchange$' ./conformance/truststatedelivery
```

<a id="record"></a>

<a id="one-shot-signed-trust-state-delivery"></a>

## One-shot signed trust-state delivery

This slice serves one public publisher stream through an isolated read-only mTLS feed, then fetches one purpose into the existing floor-fenced consumer. It does not issue new active state, poll repeatedly or claim global latest knowledge.

```sh
aprime-trust-state-serve <serve-config>
aprime-trust-state-fetch <fetch-config> observation_witness
aprime-trust-state-fetch <fetch-config> outcome_attestation
```

Fetch exit 0 is administrative durable adoption only. Errors exit 1 with empty stdout; usage exits 2. No fetch result is an outcome/CI clearance. The ordinary fenced verifier retains valid absence exit 3 / CISuccess=false. A listening feed and HTTP 200 do not prove root trust, freshness or absence of newer revocations.

<a id="separate-provisioning"></a>

### Separate provisioning

`bootstrap/truststatedelivery.ServeConfig` contains concrete IP `Address`, `Port`, registered lower-case DNS `ServerName`, enrolled `StreamID`, `Directory`, and `TLS` with `CAFile`, `CertificateFile`, `KeyFile`, `ClientSPKIDigest`. The feed gets only the public publisher head/lock directory read-only, dedicated transport server certificate/key and explicit reader CA/pin. It gets no root signing key, publisher/producer DB, floor DB, KMS or Kubernetes credentials. The operator owns directory/path ancestors, 0700 directory and 0600 regular head/lock under the process UID; leaf symlink/hard-link/unknown JSON refuses. Missing streams are not initialized. Only Linux file security is qualified.

The server requires TLS 1.3, actual client CA/time/clientAuth verification and the registered client leaf SPKI. It exposes exactly `GET /v1/trust-state/<StreamID>` with registered `Host: <ServerName>:<Port>`. Non-GET, wrong Host, encoded aliases, absolute-form targets, query/empty-query targets refuse before reading the file. No directory listing, redirect, conditional/active-refresh endpoint or cookies are supplied. Session tickets are disabled. The ready JSON `Stage="listening"` means only listener bind; every request separately reads the bounded public file. Read captures one complete atomic publisher version without changing revision, signed time, status, TTL or delivery authority. It does not verify root crypto.

`bootstrap/truststatedelivery.FetchConfig` contains `Consumer`, which is the existing strict [fenced config](../checkpointfloor/README.en.md), and `Feed`: explicit IP `Address`, `Port` and normal `securetls.Options` (`CAFile`, `CertificateFile`, `KeyFile`, `ServerName`, `LeafSPKIDigest`). The fetcher mounts its public roots/baselines, one cache, scoped floor writer credential and a separate read-only feed mTLS credential. Server and reader transport keys are independent of purpose signing roots and floor transport credentials.

The purpose argument selects `Consumer.Consumer.Outcome.State.SnapshotID` or `Consumer.Consumer.Witness.State.SnapshotID`. No response body/header or feed configuration field may select the purpose/root/stream. There is no input URL, query, header override, DNS resolver/failover, ambient proxy/credential, plaintext, redirect, decompression, connection reuse or automatic retry. New connections must verify normal CA/name/time and exact registered server leaf SPKI. Trust and credential rotation require new explicit provisioning/processes.

<a id="transfer-and-adoption"></a>

### Transfer and adoption

One fresh connection performs a fixed-route HTTPS GET. Only complete status 200 `application/json` identity bytes, 1..65536 bytes, can reach adoption. 204/304, redirects, wrong type/encoding, oversized/truncated body, TLS/network/timeout uncertainty refuse with no partial delivery, file fallback or implicit recovery. Unsigned publisher State/Anchor/Source and HTTP Date/ETag do not confer authority.

The current core performs actual root signature/identity/stream/key/bundle/scope and epoch/revision/status checks under process clock and local lock. Unknown deny must be fresh; active refresh, older state/forks and weakened deny refuse. Known expired deny replay preserves the SAME signed bytes/window; HTTP does not renew it. The independent exact floor read/CAS commits before local fsync/rename/ directory-fsync and fresh remote reconfirmation, with post-I/O core clock checks. Only that confirmed administrative receipt is printed.

A lost floor COMMIT after HTTP success may leave authority ahead and cache old. Fetch gives no receipt and does not retry/roll back. Further normal calls refuse; explicit recovery uses the separately enrolled read-only floor identity. A deny already persisted never disappears because later I/O or response delivery failed.

<a id="qualification"></a>

### Qualification

```sh
go test -buildvcs=false -count=1 -run '^TestDelivery' ./conformance/observationmatch
python3 -I -B conformance/truststatedelivery/mutate.py --output <new-directory>
python3 -I -B conformance/truststatedelivery/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B scripts/check-delivery-evidence.py
python3 -I -B scripts/test-delivery-evidence.py
```

For the preserved 8 November delivery packet, use the current `scripts/check-delivery-evidence.py` above. The packet's original verifier is historical and omits explicit failure rejection. The current checker pins that verifier to Git, keeps its original assertions and checks every claimed-green Go stream for failures and complete package/test lifecycles. Named RED streams must close the selected failed test and package with the expected diagnostic; a build failure cannot satisfy that oracle. Disposable-copy regressions rehash modified logs to ensure hashes and recorded exit codes alone cannot grant acceptance. This checks saved consistency, not log authenticity, fresh runtime or independent coverage. Historical packet files and manifests remain unchanged.

Go tests use actual localhost TLS/X.509, production HTTP adapters, actual root signatures and real file persistence. Authority/transfer-error/cancellation wrappers are explicit models. Negative cases include both SPKI pins, name/route, HTTP status/redirect/type/encoding/size/truncation/timeout, actual wrong root, proxy environment and a leaf symlink. A raw authenticated HTTP regression has semantic RED before the canonical-target fix and GREEN afterward. Seven guard controls require named failures, baseline/restored PASS; setup/build failures are not detections.

The owned live profile reuses actual PostgreSQL/kind/OpenBao outcome production, SecurityOperator events and purpose-root publishers. Feed processes mount only public output plus separate transport credentials and no writable source mount. Actual mTLS GET/root/floor/local adoption and sticky denial are exercised for both purposes, with bad CA/name/server SPKI/unenrolled client SPKI, malformed/bad-root files and unsigned misleading hints. Registered TLS fault endpoints (explicitly fixture responders, not production server behavior) send 202/304/type/gzip/size/ truncated/slow responses. A compiled redirect mutant follows a second GET and actually adopts a valid known deny, triggering the named semantic oracle; the original client refuses again. Ambient proxy is ignored under a direct positive control. Real feed stop/restart and lost floor CAS COMMIT require no fallback and explicit read-only recovery. After producer shutdown, actual expiry rejects an unseen deny while known replay preserves its original signed window.

Replicas=0/no workload Pods; image execution/rollout are not qualified. External operator identity issuance, recurring polling/refresh/availability policy, active issuer/restoration/new-root rotation, globally unseen revocations, HA/load, physical storage/power loss and whole-world rollback are outside this profile. A compromised/restored feed can withhold updates. Initial roots, transport enrollment, independent floor authority, filesystem/owner and clock remain trust assumptions. Work/self-review are by one Implementation; general/independent audit remains deferred.
