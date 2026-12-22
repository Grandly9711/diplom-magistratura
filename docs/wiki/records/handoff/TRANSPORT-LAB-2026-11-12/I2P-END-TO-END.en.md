# End-to-end acceptance of A′ via native I2P

<details>
<summary>In other languages</summary>

[Русский](I2P-END-TO-END.ru.md) · **English** · [简体中文](I2P-END-TO-END.zh-CN.md)

</details>

<a id="сквозная-приёмка-a-через-нативный-i2p"></a>

Scenario for a separate training circuit after reinstallation. Basic revision of `bf27554a` implementation. The living steps below have the status of `NOT RUN`. For offline preflight, [synthetic peer testing](#офлайн-проверка-перед-запуском) is used.

The verifiable chain runs from Create-approved via proxy v3 to Pod-signed surveillance and independent v2 outcome verification. SecurityOperator then revokes the test outcome key. `relay` carries the pin-confirmed snapshot revocation, `run-next` receives the snapshot itself through a separate I2P feed, and the consumer checks the same outcome again.

<a id="подготовка-после-переустановки"></a>

## Preparation after reinstallation

1. Restore the repository from [transfer-pack](MIGRATION.en.md), check `HEAD.txt`, refs, and `SHA256SUMS`. `jsonb_typeof(doc)<>'object'` is expected in the working migration of [007](../../../../../sql/operationstore/007_plan_admission.sql). The control patch from the kit is used in a separate copy to reproduce the failure.
2. Prepare a separate [pair of Lab/Gateway](DEPLOY.en.md) and controlled target node. Compare images, NIC, routes, IPv4/IPv6- fencing, clocks and checkpoint surveillance [I0, I1 and ISO](ACCEPTANCE.en.md). For each experience, record a unique `run_id`, accurate revision, Kubernetes/CNI/runtime, versions of Go, Docker, Compose, PostgreSQL, KMS and i2pd. Synthetic roles, data, keys, and test namespace are isolated from the restored circuit.
3. Prepare two full public I2P Destination. The first leads to a narrow mTLS-point test Kubernetes with closed API and separate Create/Observe identities. The second leads to read-only `aprime-trust-state-serve`. For each Destination, check TLS-name `.b32.i2p`, CA, SPKI and digest of the full SAM route. The TLS ingress target is associated with the actual API, Kubernetes audit and UID cluster. In the journal, record client identity and permitted path.
4. Prepare [catalogue](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.en.md) on the target host. Publisher writes it, feed reads the same directory through read-only bind. Pick up the feed and check the public head before the start of the 30-second window. Use separate Destination feed from backend to loopback
   8444. Publisher connects via scoped mTLS to the original OperationStore.
5. Verify the availability of local PostgreSQL and KMS endpoint from their authorized processes to explicitly specified mTLS addresses. Place these connections in a private circuit. From the Lab to the external network, only SAM to the Gateway is visible for the I2P part. Control ports, Docker socket, DB and direct Kubernetes endpoint are not published in the Lab network. The Kubernetes and feed route pins are for different purposes.

On the new training database, apply [OperationStore 001–035](../../../../../sql/operationstore) migrations in order and verify owners, roles and OID. For `aprime_gate`, prepare [001/003 roles and schemas](../../../../../sql/dispatchgate) before applying `OperationStore 015`. Independent databases require [Policy Head](../../../../../sql/policyhead/001_current_capsule.sql), [Dispatch Authority](../../../../../sql/dispatchfence), [anchor](../../../../../sql/dispatchanchor/README.en.md), [continuity register](../../../../../sql/dispatchcontinuity/README.en.md) and [floor 001–004](../../../../../sql/checkpointfloor). To restore existing databases, use `MIGRATION.md` with an old source fencing, receipt registry checking and current floor/checkpoint. Incarnation mismatches, sequence/digest or unconfirmed continuity leave the affected process closed. Operator acceptance steps are performed on separate training scopes. Live fixtures for [v2 kind](../../../../../conformance/executorv2kind/check.py) and [delivery](../../../../../conformance/deliverydispatch/check.py) serves as a handbook for registrations and login formats. Their regular direct launch measures a different route.

<a id="подготовить-до-выдачи-коротких-разрешений"></a>

### Prepare before issuing short permits

| Member | Independent entry and authority |
| --- | --- |
| Release /Intake/Guard and Coordinator | Signed release authorization for exact CI context, intent revision, name, image, digest and `i2p_destination_tls`. Signed `aprime-platform-qualification/v1` for Executor v2 with real namespace/SA UID, API CA/SPKI and I2P route digest. Prepare a profile, sealed plan, budgets, separate LOGIN and head pin. |
| Proxy v3 | Trusted `proxy.json` and independently held `dispatch-request.json`. Separate Create-only mTLS client, scoped worker, policy head, Dispatch Authority, anchor and registry. All three independent checks are ready before the first authorised Create. |
| Witness and controller | Separate read-only Kubernetes client for eight requests, separate scoped LOGIN/OID Witness and signature key, public-only inspector and separate powers for selection/finalization. To Withhold `pod-retained.json` from trusted Work, node, head and qualification. |
| Freeze, signer and SecurityOperator | Delegation `aprime-outcome-authority/v2`, highlighted root, scope and one fixed P-256 SPKI/immutable KMS key version. Freeze and signer use their own scoped SQL/Head credentials. Signer receives only the token of the desired version. Before experience, prepare a regular way to sign and apply the test revocation. |
| Publisher, relay, consumer | Prior to revocation register active Outcome and Witness baseline, `outcome_attestation` stream and job, separate Publisher/relay-reader/enqueuer/worker/recovery LOGIN/OID. Consumer gets public-only roots, independent head and floor. Relay and worker are bound by the same SnapshotID and the same floor service/incarnation/checkpoint/enrollment.. |

[Bindings I2P](A-PRIME.en.md#транспорт-i2p_destination_tls) · [Registration of publication](../../../../../conformance/truststatejob/README.en.md) · [Delivery and Docker configuration](../../../../../scripts/docker-delivery/README.en.md#пара-для-i2p-lab).

<a id="1-create-через-proxy-v3"></a>

## 1. Create through proxy v3

1. The operator checks for the absence of a target by an individual Observe with a 404 response, the absence of the previous Create/Use for the new Work, and fixes the original floor/checkpoint. First get positive SAM STREAM/TLS control on the exact target from the Lab. The HELLO SAM is a separate availability check.
2. With the current release/qualification, go through admission and prepare a plan, issue a worker session via `issue_admitted_session`, record a preflight no-goal seal plan, and get a confirmed Guard Allow for Attempt. The coordinator anchors the session through `pin_i2p_dispatch_session` over [034](A-PRIME.en.md#executor-v2-и-dispatch-proxy-для-i2p) and allocates a budget to reserve/commit dispatch. In a trusted configuration, `aprime-dispatch-proxy/v3` verify `Executor.Session.Profile`, `Session.EndpointDigest`, SAM, TLS-name, CredentialDigest, exact Work and scoped continuity enrollment.
3. Under the role of proxy in an isolated circuit, perform one call. Hereinafter, file names indicate prepared inputs of a particular role. Output and exit code are stored separately for each call.

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

The criteria for a positive experience are the code 0, `UseCommitted=true`, HTTP 201, one independent Use for the exact Work /command digest and one POST Create in the goal log. Match the UID audit created by Deployment, the mTLS client and the exact target with Work. Set primary marker to Kubernetes I/O and independent Use after TLS and validate authority before POST. Separately record connection attempt A′ and native router traffic. A proxy failure may contain JSON with zero receipt. If the answer is lost, compare ledger and independent Use, then proceed to the stipulated reconciliation.

<a id="2-witness-selection-и-terminal"></a>

## 2. Witness, selection and terminal

1. Wait for Ready at a qualified operator surveillance node. After a confirmed response, scoped worker translates Attempt to `verifying` via `pipeline_api.step_admitted_attempt` with the current version. Prepare a separate Observe session for the same intent/revision., the Controller issues a round through `pipeline_api.issue_i2p_pod_observation` over [035](A-PRIME.en.md#независимый-observationwitness-для-i2p). `ObserveSession` from the given context is fixed in `witness.json`. The session covers the challenge window, and its TTL on 035 does not exceed 60 seconds.
2. Collect and verify actual surveillance before issuing a new round. `POD_REQUEST_ID` - UUID of the issued challenge. The controller reads the confirmed `read_current_pod_observation(AttemptID)` record to match receipt with the exact DSSE bytes and the primary time.

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. Under scoped selector, get current `Conditions` from `load_pod_selection(AttemptID)` and form `selection-request.json` with stable `SelectionID`. Finalizer uses the obtained SelectionID, the conditions from `load_pod_finalization(AttemptID, SelectionID).Live.Conditions`, stable `CommandID` and independently held `Context, PlanID, PlanDigest`.

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

The criterion is one `answered` round with eight confirmed write-offs, eight GET with a separate Observe client on fresh SAM/TLS- streams, one DSSE Witness signature and `DesiredState=fields_match`. Check the Deployment → ReplicaSet → Pod connection over UID, Deployment immutability between readings, expected image digest and time window. Finalizer returns `State=succeeded` and a confirmed version of Attempt /Operation. The effect history remains `unknown`, the resource `unbound`. Save `VerificationID`, `SelectionID` and `CommandID` finalization. The `Record.Binding.ValidUntil` time is calculated by `aprime-pod-selection-read`. After refusal or uncertain COMMIT use the corresponding historical read on ID and record the outcome.

<a id="3-freeze-kms-и-независимая-проверка-v2"></a>

## 3. Freeze, KMS and independent v2 verification

Create freeze and sign queries with one `Outcome` and different stable `CommandID`. `Outcome.FinalizationID` is taken from `CommandID` receipt finalization, `AttemptVersion` from `Version`, and `OperationVersion` from the field of the same name. `Context, PlanID, PlanDigest` is taken from the independently held CI/plan. SecurityOperator allocates a limit through `fund_pod_outcome_signing(AttemptID, rounds)` once. Complete freeze, sign and first current check before the initial selected proof deadline, including expiry qualification, head, keys and baseline snapshots.

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

Compare `Frozen.Payload` bytes with DSSE `payload` after Base64 decode. Save `PayloadDigest`, `SigningInputDigest` and `EnvelopeDigest`, marker/charges record and KMS audit. For the new signature, one GET metadata immutable key and one POST Sign after the COMMIT marker are expected. The context and terminal in payload capture `i2p_destination_tls`, and `target.endpointDigest` coincides with the Witness route and qualification. If the sign is uncertain, check `aprime-pod-attestation-read` and KMS before making a further decision.

`expected.json` assembles an independent consumer of CI/plan, `Pod` and confirmed terminal versions. Expectations, root pins and time for offline checks are selected outside the envelope. The offline result must be `CISuccess=true, CurrentTrust=false` with `Trust.AsOf` held. The current result should be `Outcome.CISuccess=true, CurrentTrust=true` with a confirmed checkpoint and a fresh independent head. The `Outcome.ValidUntil` and the floor/checkpoint **afterward** current success. Their sequence/digest form the starting point for the next stage. [Entry of independent consumer](../../../../../conformance/podoutcomeverify/README.en.md).

<a id="4-публикация-и-доставка-отзыва"></a>

## 4. Publication and delivery of revocation

1. In Docker, the I2P Lab host fills [schedule](../../../../../scripts/docker-delivery/README.en.md#пара-для-i2p-lab) with real registrations, local image tags and paths. Feed reads the public head in advance on its Destination with `AuthorityPort=443` and a separate reader mTLS. On the target host, verify [server tunnel and TLS pins](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.en.md#сверка-туннеля-и-tls-пинов) with `run-next` before feed launches. Both planners run to the Create stage. Waiting for an empty queue should not advance floor/checkpoint.

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml config
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml up -d --no-build --pull never
~~~

2. Immediately after a positive current test, SecurityOperator applies the signed `revoked` version via `pipeline_api.set_pod_outcome_authority` with the previous revision as CAS, the same scope and key, new epoch and revision. From `Event.Revision` to job status get `EVENT_REVISION`. Run the publisher on this ID within its original window. The first two Compose commands are executed on the target host with `PUBLICATION_ENV`, the rest in the Lab with `DELIVERY_ENV`.

~~~sh
publication_profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

   The workers teams are scheduled to be `aprime-pod-trust-state-delivery-relay relay.json` and `aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation`. Watch one completed publisher report and one immutable production. `Pin` relay, queue and claim are the same in snapshot, revision, epoch, envelope digest and time. `run-next` performs GET only to the fixed Destination feed and the path of this snapshot. The delivered signed snapshot matches the digest with the publisher. The completed report and the precise checkpoint bytes confirm that the independent floor is one step away from the starting point.
3. Repeat `aprime-pod-outcome-current verify` with **equally** expected and outcome envelope. 1 code and empty stdout are expected. For causal verification of failure to conduct a call to the previously recorded `Outcome.ValidUntil`, with the same active head, available floor and operating infrastructure. Match the failure with an already saved authenticated revocation and confirm that the failure has not advanced the floor. If the window has expired, record the fact of delivery separately, and leave the experience of failure due to revocation unconfirmed. The new experience requires a new training run with fresh authorizations and appropriate deadlines.

<a id="отрицательные-контроли-и-фиксация-результата"></a>

## negative control and fixing the result

| Monitoring | What to save for a solution |
| --- | --- |
| Unconfirmed continuity or unavailable SAM | Fresh Work for a single target after positive network calibration. If you refuse continuity to independent Use, zero new Use and Create are expected. When SAM fails, there is no POST and a direct fallback. Local markers may be retained. Repeat the old Work is not used. |
| TLS pin or Observe session | Dilute preflight failure to dial and handshake failure to the controlled target. There is no unauthorized POST, and there is no valid Witness signature. Registered write-offs reflect the actual stage of withdrawal. |
| Alien expected profile/target and modified envelope | An independent verifier returns 1 and an empty stdout. Signed v2 outcome remains the same for control with incompatible expected. |
| The Publisher Report is not yet available. | Relay shows pending/opt-out, there is no enqueue and floor promotion for revision. Verify the differences between the installed file, the confirmed report and the queue. |
| Alien pin or `run-next` replay | On a separate learning stream, a mismatch between digest or the signed scope gives up to floor CAS. The completed task does not receive a repeat claim, the counter and digest checkpoint are saved. |
| Old local checkpoint restored | On the stopped test consumer, restore the previously saved file only in a separate copy. To maintain an independent floor, `verify` refuses. After a separately authorized `recover`, verify the exact new head and revoked outcome. |

All network controls use only their own goals and the original [observational matrix](ACCEPTANCE.en.md). For each step write `run_id`, role, UTC-time, exit code, identifiers, sha256 and only sanitized stdout/stderr. In the package put release and qualification pins, receipt Use/Create, Witness DSSE, terminal/freeze/KMS receipt, accurate outcome and snapshot revocation, reports relay/worker and floor before/after. Check the connectivity of ID, time and digest, then compile `SHA256SUMS`. Secrets, private keys, full access configurations and raw sensitive tracks are stored separately. Complete the test environment removal by [removal](DEPLOY.en.md), record the cleanup and preservation of the independent floor, checkpoint, and source archives. A positive chain result requires confirmation of all four live stages, observed revocation failure and mandatory controls.

<a id="офлайн-проверка-перед-запуском"></a>

## Offline check before launch

Run from the root Git on installed Go, Python, OpenSSL 3 and Compose. Both cache must already exist. `--output` provides a new proof directory.

~~~sh
python3 -I -B conformance/i2pacceptance/check-offline.py \
  --output "$OFFLINE_EVIDENCE" --module-cache "$GO_MODULE_CACHE" --build-cache "$GO_BUILD_CACHE"
~~~

The report requires actual PASS for selected packages and tests. It links synthetic release, SAM/TLS, Create and Observe, exact v2 signatures, publication and delivery of revocation on database models, real checkpoint file, static rendering of Compose, and reconciliation of separate Destination and TLS feed tunnel pins on temporary certificates. Reconciliation is recorded in `feed-tunnel.log`. The mandatory `generated-config` step then opens the `feed.json` and `follow.json` generated by the same Go code used by feed and `run-next`. It compares SnapshotID, HTTPS authority and local listener, collects mTLS and a fixed route from temporary PKI. The stage is completed before network connections. Failure to download makes all preflight red. The stage log is `generated-config.log`.

Mandatory Go scripts regenerate the pair for an already busy loopback port of the SAM test. The route record and TLS pins are downloaded from the resulting JSON. SAM checks the exact commands and Destination, then transmits the mTLS stream to the regular HTTPS feed. For local feed, a temporary port is allocated, while HTTPS retains the 443 port. `run-next` uses a standard I2P client, snapshot signed validation, and real-world checkpoint file. The queue and independent floor are represented by test models.

Valid snapshot leads to `completed` with one floor advance and checkpoint. A signed snapshot with someone else's route is rejected after reading. If SAM fails and TLS-pin substitutions, feed does not read snapshot, adoption does not begin. The server’s pin changes to `follow.json`, the reader’s pin changes separately to `feed.json`. To swap the server SPKI, the test recalculates the digest route so that SAM receives the stream and the failure occurs on mTLS. When only `Destination` is replaced in `follow.json`, the route capture stops before SAM. In a separate scenario, the test recalculates the name `.b32.i2p` and digest of the route, after which the local SAM rejects `STREAM CONNECT` to someone else's Destination. When only `SAMAddress` is replaced in `follow.json`, the test substitutes another listening loopback port and stores the original `RouteDigest`. `run-next` rejects the configuration before connecting to either of the two SAM addresses.

When `TLS.ServerName` is replaced with `follow.json`, the test takes the name `.b32.i2p` of another Destination and recalculates `RouteDigest` by the substitute name. The original Destination remains in `follow.json`. `run-next` checks the name with hashes of this Destination and rejects the route to SAM.

A single scenario replaces only `RouteDigest` in `follow.json` with another SHA-256 value in a valid format. `run-next` rejects a mismatch at the route capture stage. The test checks for zero connections to SAM, DNS requests and direct TCP connections, as well as no reading of feed and adoption. Floor model coincides with the original, checkpoint coincides byte.

Two separate substitutions change TLS files on the reader side of the original `follow.json`. The CA file gets an additional valid root, keeping the feed trusting. The reissue of reader certificate changes DER and retains the previous key and CA. A mismatch between `CADigest` or `CredentialDigest` stops `run-next` from reaching SAM and reading feed. Two more scripts use the original TLS files and replace one field in `follow.json`. One changes only `CADigest`, the other changes only `CredentialDigest`. In both cases, `run-next` rejects route capture to SAM.

The reader key swap scenario uses the original certificate and another valid private key from the temporary PKI. `run-next` rejects key mismatch with certificate prior to SAM, feed reading and adoption.

The reader certificate expiration scenario saves the original certificates, keys and pins. The TLS feed test clock is set a second after the NotAfter reader certificate until its CA is valid. Route capture and SAM are coming through. Feed rejects mTLS before reading snapshot, adoption does not begin, the task gets attention_required.

The feed certificate expiration scenario uses an expired sheet certificate with the same CA, DNS SAN and key. The pins in the generated pair remain the same. OpenSSL checks the certificate inside its previous window of validity. In the test, SAM accepts the session and Destination, and the TLS client rejects the expired certificate at the current time before reading snapshot and adoption. Task gets attention_required.

At the expiration of the term, CA feed presents a normal valid leaf with the original SPKI. Temporary follow.json anchors digest precisely to expired CA. OpenSSL verifies this chain when both certificates are valid. At the current time, route capture and SAM pass, and the TLS client rejects the chain before reading snapshot and adoption. Task gets attention_required.

When the CA period expires, only the trusted root of the client chain changes to feed. The reader presents the working sheet, its DER and SPKI coincide with the pins of the generated pair. OpenSSL checks the chain in the previous CA action window. Route capture and SAM pass, and feed rejects the chain on mTLS before reading snapshot and adoption. Task gets attention_required.

To check the onset of reader certificate, the TLS feed test clock is set to NotBefore for a second. CA is valid at this point, the original certificates, keys and pins are the same. Route capture and SAM are coming through. Feed rejects the chain on mTLS before reading snapshot and adopting, the task gets attention_required.

To verify the NotBefore certificate, feed presents a sheet with a future start of action and the original CA, DNS SAN and key. The pins stay the same. OpenSSL checks the chain at the NotBefore boundary. At the current time, SAM accepts the route and TLS the client rejects the certificate before reading and adoption. Task gets attention_required.

To verify NotBefore, CA feed presents the original working sheet. Temporary follow.json anchors CA bytes with future NotBefore and the original SPKI sheet. OpenSSL checks the chain at the NotBefore CA boundary. At the current time, SAM accepts the route, and TLS the client rejects the chain prior to reading and adoption. Task gets attention_required.

To verify NotBefore CA, the reader feed downloads a trusted root with a future start of action. The reader presents the original working sheet with the matching DER and SPKI. OpenSSL checks the chain at the NotBefore CA boundary. At the current time, SAM accepts the route and feed rejects the chain to mTLS before reading and adoption. Task gets attention_required.

To verify the EKU reader, a valid certificate with serverAuth is issued with the original CA and key. Temporary follow.json anchors the DER of this sheet, the reader's pin SPKI matches. Route capture requires clientAuth and rejects the certificate to SAM, reading feed and adoption. Task gets attention_required.

For verification, EKU feed presents a valid certificate with clientAuth at the source CA, key and DNS SAN. OpenSSL confirms the chain for clientAuth and the exact name. Route capture and SAM take place at matching pins. The TLS client requires serverAuth and rejects the certificate before reading feed and adoption. Task gets attention_required.

Tracking the entire call checks for no DNS requests and direct TCP connections. In each failure scenario, the previous floor and exact checkpoint bytes are checked. Results are recorded in `go.jsonl`, the temporary PKI is deleted after running.

The remaining Go tests use local peers. Compose only addresses the missing socket. Real I2P uplink, Kubernetes, SQL, KMS and Docker schedules are tested in a separate future live run.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md)
