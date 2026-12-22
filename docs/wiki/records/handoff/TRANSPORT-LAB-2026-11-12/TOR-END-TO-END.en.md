# Receiving A′ via Tor exit

<details>
<summary>In other languages</summary>

[Русский](TOR-END-TO-END.ru.md) · **English** · [简体中文](TOR-END-TO-END.zh-CN.md)

</details>

<a id="сквозная-приёмка-a-через-tor-exit"></a>

Scenario for a separate training circuit after reinstallation. Basic revision of `e9c4a172` implementation. The living stages have the status of `NOT RUN`. Verified profile is `tor_exit_tls`. One Create via proxy v3 communicates with independent Witness and v2 outcome. After the revocation key, the same outcome is checked again with the new trusted checkpoint.

<a id="подготовка-после-переустановки"></a>

## Preparation after reinstallation

1. Restore Git from [transfer-pack](MIGRATION.en.md). Compare `SHA256SUMS`, `HEAD.txt` and refs. In working [007 migration](../../../../../sql/operationstore/007_plan_admission.sql), the condition compares type JSON to `'object'`. An archived control diff with a damaged condition remains a separate replicator.
2. Prepare [Whonix-Gateway and Workstation](DEPLOY.en.md#tor-на-whonix). The lab uses a single internal NIC. On Gateway, select SOCKS5 listener `10.152.152.10:9153` for Lab. The adapter sends `05 01 00` and expects `05 00`. Check ACL for the exact Lab address and turn off the transparent TCP/DNS. Perform [T0 and ISO](ACCEPTANCE.en.md) before issuing permits. On the host, block a direct path to both public origins and IPv4/IPv6. control addresses
3. Register two different HTTPS origins under the control of the test environment owner. The first leads to a narrow mTLS input of the real one-time Kubernetes and is associated with the cluster's registered identity, namespace, ServiceAccount, and exact permitted routes. Create and Observe have different client credentials and credentials. The second origin leads to read-only mTLS feed. Use separate names, TLS pins and reader certificate. Raw API Kubernetes, DB, KMS and control remain closed. The TLS sample on the HTTPS-controlled service and requests to the real Kubernetes are recorded separately.
4. Place authority endpoints on explicitly assigned private addresses or loopbacks inside the Lab, with separate LOGIN and pinned mTLS. Publisher and relay must reach the same OperationStore over their scoped connections. For the publisher on the feed node, pre-confirm this private route within the existing isolation. Write it in the test environment schema and check it with the rest of the links before Create. If there is no route, leave the live chain `NOT RUN`. Allowed accesses to the database, head, floor and KMS are considered separately from the SOCKS streams to the two origins. Keep separate kubelet and registry records for [matrix](ACCEPTANCE.en.md#kubernetes-registry-и-результаты).
5. On the new test database, apply in the order of [OperationStore 001–035](../../../../../sql/operationstore). Prior to 015, prepare the roles and schemas of 001/003 from [Dispatch Gate](../../../../../sql/dispatchgate). Raise the individual [Policy Head](../../../../../sql/policyhead/001_current_capsule.sql), [Dispatch Authority](../../../../../sql/dispatchfence), [anchor](../../../../../sql/dispatchanchor/README.en.md), [continuity register](../../../../../sql/dispatchcontinuity/README.en.md) and [floor 001–004](../../../../../sql/checkpointfloor). To restore the existing circuit, follow [transference](MIGRATION.en.md). Verify receipt continuity, incarnations, source floor and exact checkpoint bytes before launch. Use separate learning scope, keys and registrations, including active Outcome and Witness baseline, `outcome_attestation` stream, publisher job and delivery enrollment. Input structure directories are [fixture Executor v2](../../../../../conformance/executorv2kind/check.py), [Registration of publisher](../../../../../conformance/truststatejob/README.en.md) and [Registration of relay and consumer](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md).
6. At the controlled node, prepare [Tor - Publication profile](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.en.md). Publisher mounts a general directory for recording, feed reads it through read-only bind. Compare `StreamID`, exact HTTPS authority and SPKI dedicated reader. Check [TCP - spread 443 → 8444 and TLS -pins](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.en.md#tcp-проброс-и-сверка-пинов). Raise feed and ingress before issuing short permissions. `PUBLICATION_ENV` indicates the env of the target node.
7. Prepare and run in Lab [Tor - schedule](../../../../../scripts/docker-delivery/README.en.md#пара-для-tor-lab). `DELIVERY_ENV` indicates a completed env file, images prepared according to the schedule instructions. Compare service/incarnation/checkpoint/enrollment and SnapshotID. The initial empty cycle does not advance floor and checkpoint. Keep the initial registration and active deadlines sufficient for all teams, including re-checking after revocation.

~~~sh
delivery_compose=scripts/docker-delivery/compose.yaml
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" config
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" up -d --no-build --pull never
~~~

<a id="1-авторизация-и-create-через-proxy-v3"></a>

## 1. Authorization and Create through proxy v3

1. Keep the exact CI context, intent revision, name, image digest and signed release authorization for `tor_exit_tls`. The signed `aprime-platform-qualification/v1` links the target to the UID cluster, namespace and ServiceAccount, CA/SPKI and `spec.target.endpointDigest`. The plan uses `aprime/deployment-template-bytes/v2`. Confirm the absence of Deployment over a separate Observe-only access via a fixed SOCKS. After release/admission, create a plan, issue a session, seal a plan, and link 404 surveillance to the exact plan and Attempt. Get a confirmed Guard Allow. Use scoped roles and current policy head pin.
2. For worker, issue a `issue_admitted_session` by transferring a workload route to `config_digest` digest. This is `sha256:<hex>` from UTF-8 string `"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress`. The coordinator calls `pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)` from [032](../../../../../sql/operationstore/032_tor_exit_dispatch.sql). The digest certificate is considered from the DER Create sheet certificate. In trusted `aprime-dispatch-proxy/v3`, check `Executor.Session.Profile`, `Executor.Session.EndpointDigest`, `Executor.Kubernetes.Endpoint`, `SOCKSAddress`, TLS CA/name /SPKI, independent head and continuity enrollment.
3. Select `fund_dispatch_budget`, execute `reserve_admitted_dispatch` under worker and prepare an accurate request from the confirmed result and retained inputs. If the marker is not already written, `MarkerVersion` is set in the current version to commit within the proxy. If you have already recorded the marker, use confirmed MarkerID and `MarkerVersion=0`. Register Work with Dispatch Authority on an independently withheld request and verify `Work` in proxy v3, anchor and registry prior to call. The `describe-work` command outputs the registration material. The entry form and marker fixation are shown in [fixture proxy](../../../../../conformance/dispatchrestore/check.py).
4. Perform one call under the role of proxy. Match the marker in OperationStore to the network I/O with Use in Dispatch Authority, recorded after TLS and re-checking authority before POST.

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

The criterion is the code 0, `UseCommitted=true`, `Response.StatusCode=201`, one independent Use and one exact POST in the target log. Record UID created by Deployment, customer identity and accurate digest Work/teams. Lab expects one SOCKS CONNECT with a domain name and an origin port, followed by TLS 1.3 on the same thread. External target sees Tor exit. If the answer is uncertain, save the marker, use and logs, move to reconciliation and eliminate repetition of the old Work.

<a id="2-независимый-witness-и-terminal"></a>

## 2. Independent Witness and Terminal

1. Wait for Ready on a qualified node and transfer Attempt to `verifying` via `pipeline_api.step_admitted_attempt` with the current version. Register scoped LOGIN Witness for `observer` and `pod_principals` with a separate signature key. To do this, LOGIN will issue a separate `issue_admitted_session` with the same intent and revision. `config_digest` is equal to `sha256:<hex>` from `"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. `credentialDigest` is calculated from the DER leaf read-only client.
2. The controller issues a challenge via `pipeline_api.issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. [033](../../../../../sql/operationstore/033_tor_pod_observation.sql) enters the route, [035](../../../../../sql/operationstore/035_i2p_pod_observation.sql) saves the Tor entry point. The session window covers the challenge from TTL to 60 seconds. In `aprime-pod-process/v1`, pin issued `Kubernetes.ObserveSession.ID`, `Digest` and `CredentialDigest`, the same workload origin/SOCKS and a separate Observe mTLS. In `pod-retained.json`, save the Work, node, head and qualifications. Collect and independently verify the response before the next round. `POD_REQUEST_ID` — UUID challenge.

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. Compare the exact DSSE bytes with `read_current_pod_observation(AttemptID)`. Under scoped selector, assemble `selection-request.json` with stable `SelectionID` and `Conditions` from `load_pod_selection(AttemptID)`. Finalizer uses the same SelectionID, stable `CommandID`, retained `Context, PlanID, PlanDigest` and conditions from `load_pod_finalization(AttemptID, SelectionID).Live.Conditions`.

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-selection-read selector.json "$SELECTION_ID"
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

The criterion is one answered round, eight GET counted through eight fresh SOCKS/TLS- connections and a separate client, one accepted DSSE signature. Check UID chain Deployment → ReplicaSet → Pod, re-read the same Deployment, image digest and `DesiredState=fields_match`. Finalizer confirms `State=succeeded` and Attempt versions of /Operation, the effect history remains `unknown`, resource `unbound`. Save `VerificationID`, `SelectionID`, finalization `CommandID` and the `Record.Binding.ValidUntil` deadline.

<a id="3-фиксация-payload-kms-и-независимый-v2-consumer"></a>

## 3. Payload Fixing, KMS and Independent v2 Consumer

Hold `aprime-outcome-authority/v2` for the exact scope highlighted root, P-256 SPKI and immutable KMS key version. Use separate scoped credentials freeze and signer and only the KMS token. SecurityOperator allocates the budget through `pipeline_api.fund_pod_outcome_signing(AttemptID, rounds)`. Freeze and sign queries use one `Outcome` and different stable `CommandID`. `Outcome.FinalizationID` is `CommandID` finalization, `AttemptVersion` is its `Version`, and `OperationVersion` is its field of the same name. `Context, PlanID, PlanDigest` is taken from the retained CI/plan.

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

Verify `Frozen.Payload` with decoded DSSE `payload`, save `PayloadDigest`, `SigningInputDigest` and `EnvelopeDigest`. For the new signature, one GET metadata immutable key and one POST Sign are expected after the confirmed marker. Compare KMS audit with Attempt. If the result is uncertain, check the `aprime-pod-attestation-read` and KMS audit before further decision.

In the signed v2 payload check `tor_exit_tls` and `target.endpointDigest` Kubernetes from Witness and qualification. Consumer collects `expected.json` independently from CI/plan, Pod and terminal versions. `current-consumer.json` and `Fetch.Consumer` in `follow.json` indicate a single incarnation of floor, the same enrollment, baseline, head, and checkpoint physical catalog with its environment paths. Offline codes are expected to be 0, `CISuccess=true` and `CurrentTrust=false` with explicitly specified `Trust.AsOf`. The current check returns the code 0, `Outcome.CISuccess=true`, `Outcome.CurrentTrust=true` and confirmed checkpoint. Write down `Outcome.ValidUntil` and the original floor/checkpoint **afterward** pair of successful current-testing. All roles use different identities according to [consumer contract](../../../../../conformance/podoutcomeverify/README.en.md).

<a id="4-отзыв-подтверждённая-публикация-и-доставка"></a>

## 4. revocation, Confirmed Publication and Delivery

1. Immediately after a positive current decision, SecurityOperator captures the signed `revoked` via `pipeline_api.set_pod_outcome_authority(expected_revision, doc, envelope, root_digest)`. Use the previous authority revision for CAS, same scope, key and root, new revision and larger epoch. Outbox and job must have the same source revision and a separate stream revision. `EVENT_REVISION` take from `Event.Revision` job status for prepared SnapshotID. Compare `Event.Source.Revision` with receipt revocation. Prepare `publish-until.json` with this anchor, root, baseline, delegation and `OutputDirectory` shared directory. Publisher runs on the feed node in the original 30-second window `Event.IssuedAt ≤ время < Event.NotAfter`.

~~~sh
publication_compose=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

2. In Lab, watch the regular launches of `aprime-pod-trust-state-delivery-relay relay.json` and `aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation` on schedule. Relay only publishes a confirmed `completed` publisher report. Contrast `Pin` with SnapshotID, revision, epoch, envelope digest and the source window. `run-next` confirms the claim, opens SOCKS to a fixed **feed** origin and makes one `GET /v1/trust-state/<SnapshotID>`. Save the original digest **workload** in the signed scope. Feed route digest and TLS pins protect receipt and are kept separate from workload. The `completed` report must appear in the original window and match one floor CAS record and a local checkpoint. Compare `Result.Sequence` with previous sequence + 1, `Result.Digest` with floor, exact bytes deny envelope with publisher, Witness snapshot with previous head. The window time is not extended by restarting.

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

3. With the same `expected.json`, `outcome-envelope.json` and `current-consumer.json` repeat `verify`. Use the same checkpoint that serves `run-next`. The call should end with 1 code and empty stdout to previously stored `Outcome.ValidUntil`, with valid baseline, the same available head and floor. Verify the authentic `revoked` snapshot on disk and make sure that the failure saves a new floor/checkpoint. pair If the original proof window has already expired, record the delivery result separately and leave the revocation denial causal verification unconfirmed. For a new experience, prepare a fresh learning scope and a new key. If necessary, historical offline verification uses the original `AsOf` and the retained original snapshot.

~~~sh
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

<a id="отрицательные-контроли-и-журнал"></a>

## negative control and magazine

Controls are performed on proprietary purposes with separate Work, challenge or stream over [observational matrix](ACCEPTANCE.en.md).

| Monitoring | Criterion of refusal |
| --- | --- |
| Guard, other people's profile/session/target or unavailable continuity | Zero unauthorized POST s. When opted out before independent Use, the Use log is saved. Compare the stored local marker and the failure stage. |
| SOCKS refused, TLS CA is incorrect / name /SPKI or origin gives redirect | The process track contains only the permitted attempt to SOCKS. Zero Direct TCP, DNS and Redirected Target Addresses In step TLS, zero received HTTP requests are rejected. One already sent POST remains counted. |
| Alien Observe Session or TLS Witness | Zero accepted Witness signatures for this challenge. Write-offs correspond to the actual stage. |
| Replace expected profile/target or envelope bytes | An independent verifier gives out the 1 code and an empty stdout. Save the original positive control for the same retained inputs. |
| Publisher report is missing or its window has expired | There is no production for this revision and floor promotion. Check separately the file, confirmed report and queue. |
| SOCKS feed refused, switched pin route or TLS feed | For a separate new publication, worker refuses, feed and adoption readings are not available. Zero direct TCP/DNS. Floor sequence/digest and bytes checkpoint match the state just before the attempt. |
| Repeat completed delivery or return of the old checkpoint | Repeat does not receive a new claim. In a separate copy, the old checkpoint does not pass current-checking with the external floor saved. The explicit `recover`, in a separate role, returns the exact head and maintains a revocation failure. |

For each experience save `run_id`, revision, component versions, UTC, exit code, sanitized stdout/stderr, ID, digests and receipt. Match the dial/resolver track in Lab, the Gateway external capture, Tor exit and logs of both HTTPS origins. Consider DNS on an authority point for a fresh name, expected sockets of internal authorities and node traffic separately. Attach the exact signed outcome and snapshot, floor and checksums of checkpoint before/after, then compose `SHA256SUMS`. Private keys and raw sensitive tracks are stored separately. [Delete test environment](DEPLOY.en.md) and record the result of the cleaning. Living PASS requires all four stages, the observed revocation failure and the mandatory negative control.

<a id="офлайн-проверка-перед-запуском"></a>

## Offline check before launch

From the root of the repository, with already prepared Go, cache modules, Python and Compose, run tests and static rendering.

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestV2TransportBootstrap|TestTorCaptureRejectsForeignRouteAndCredentials|TestTorExitTransportThroughPEP|TestTorPodReaderFixedChargedGETs|TestPodOutcomeExactFrozenBytesAndReplay|TestPodConsumerIndependentExpectedRefusals|TestTorOutcomePublicationRelayAndRunNext|TestTorScheduleProfile|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow)$' \
  ./internal/aprime/bootstrap/executor ./internal/aprime/adapters/kubemutate \
  ./internal/aprime/adapters/kubeobserve ./conformance/podobservation \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish &&
python3 -I -B conformance/deliveryschedule/check-config.py
~~~

Create and Observe checks use synthetic SOCKS/mTLS. Bootstrap to separately check configurations before connecting to the database. A separate Tor delivery test checks positive v2 outcome, signed publication, relay and `run-next` with local SOCKS, regular mTLS feed, queue and floor models, file checkpoint and failure of the same outcome after revocation. In SOCKS, SPKI and route pin controls, checkpoint is stored, direct connections are not available and DNS is not. The publication profile checks RO mount feed, atomic head change and failure at the original 30 boundary of seconds. Compose renders with the Engine socket missing. [Offline TCP check-up - throw-out](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.en.md#офлайн-проверка) uses temporary loopback ports. Live access via Tor exit, real PostgreSQL/Kubernetes/KMS and schedule timings under load remain `NOT RUN`.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md)
