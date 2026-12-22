# v2 Automatic Delivery After Confirmed Publication

<details>
<summary>In other languages</summary>

[Русский](APRIME-V2-DELIVERY-DISPATCH.md) · **English** · [简体中文](APRIME-V2-DELIVERY-DISPATCH.zh-CN.md)

</details>

<a id="автоматическая-доставка-v2-после-подтверждённой-публикации"></a>

Apply [031](../sql/operationstore/031_pod_trust_state_dispatch.sql) after [030](../sql/operationstore/030_pod_trust_state_jobs.sql) in OperationStore and [004](../sql/checkpointfloor/004_v2_delivery_dispatch.sql) after [003](../sql/checkpointfloor/003_v2_delivery_jobs.sql) on an independent floor. Configure [publication v2](../conformance/truststatejob/README.en.md) and [delivery](../conformance/deliveryjob/README.en.md) with the original snapshot ID.

<a id="полномочия"></a>

## Credentials

The owner of OperationStore assigns a separate mTLS LOGIN client to read the confirmed publication for an already registered task stream.

~~~sql
GRANT pipeline_pod_trust_state_relay_reader TO relay_reader;
INSERT INTO pipeline_admission.pod_trust_state_relay_readers (snapshot_id, login, role_oid)
SELECT :'snapshot_id', rolname, oid FROM pg_roles WHERE rolname = 'relay_reader';
~~~

The floor owner assigns another LOGIN to the production for the already registered checkpoint, enrollment, incarnation and purpose. Consumer uses existing LOGIN with `aprime_floor_delivery_worker` and `aprime_floor_writer`.

~~~sql
GRANT aprime_floor_delivery_enqueuer TO relay_enqueuer;
INSERT INTO floor_core.delivery_enqueuers
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, login, role_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose', rolname, oid
FROM pg_roles WHERE rolname = 'relay_enqueuer';
~~~

Relay only receives two dedicated certificates and a connection configuration. Consumer gets access to independent floor, HTTPS-feed, public roots and its local checkpoint. Publisher stores its OperationStore certificate and private root separately. Incarnation created by floor restoration requires separate flow recording and LOGIN/OID..

<a id="запуск"></a>

## Run

[profile Docker Compose](../scripts/docker-delivery/README.en.md) is available for regular launch.

Supervisor can run relay and consumer in parallel prior to publication. Use your own configurations for each stream and receiver.

~~~sh
aprime-pod-trust-state-delivery-relay RELAY_CONFIG
aprime-pod-trust-state-delivery-job run-next FOLLOW_CONFIG outcome_attestation
~~~

For Witness, transmit `observation_witness` and its flow configuration. In relay configuration, specify the following fields with exact names.

| field | Meaning. |
|---|---|
| `Version` | `aprime-pod-trust-state-delivery-relay/v2` |
| `Scope` | `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID`, `Purpose`, `SnapshotID` |
| `Source`, `Floor` | One `Address` (IP), `Port`, `Name` (BD), `User` and `TLS` with `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` and `LeafSPKIDigest` |
| `Policy` | `MaxAttempts` (1 – 16), `DelayMilliseconds` (1 – 5000), `MaxElapsedMilliseconds` (1 – 30000), `AttemptMilliseconds` (1 – 15000, within the total budget). |

The `run-next` uses the existing `aprime-pod-trust-state-follow/v2` configuration. Its `Policy` sets the queue waiting and the existing envelope-receiving limit. Processes are time-limited, completed after a single production or delivery, and run by the supervisor on its schedule. No revision number and manual INSERT are required for each event.

<a id="подтверждение-и-отказ"></a>

## Confirmation and denial

- Relay reads the current unblocked revision after a confirmed COMMIT reading. The digest of the accepted publication must coincide with digest in the completed report. The wait is terminated on budget or in case of SQL error. Unconfirmed or expired publication gives an empty result of reading.
- Enqueue retains the original pin, including the 30 window. Parallel identical productions return one record. The conflicting pin is deflected. Loss of response to COMMIT terminates the current relay without result. The next run can verify the exact repeat within the original window.
- `run-next` waits for the final task, selects live `queued` and confirms a single claim. Consumer verifies valid signature, source root, digest and signed metadata before writing floor and local checkpoint. A claim, acceptance or report error completes the launch. Use `status` and the provided [read-only recovery](../conformance/deliveryjob/README.en.md) for reconciliation.
- Source reading and enqueue occur in different databases. The source can move between them. If feed already issues another revision, the consumer will reject it for the stated pin. The production and delivery report serve as administrative records. The current solution for CI gives a separate outcome verifier.

<a id="доставка-снимка-доверия-v2-через-i2p"></a>

## Delivering snapshot trust to v2 via I2P

For I2P outcome, register the regular v2 stream of `outcome_attestation`. In baseline and v2 authority, use `Scope.EndpointDigest` from the qualified Executor target and Witness. Publisher signs revocation in the same scope. The `relay` uses this `SnapshotID` and queues up an accurate revision, a digest signed by snapshot and the original window. For relay, there are two existing independent mTLS database connections.

To receive feed via SAM, specify the following fields in `Fetch.Feed` in the `run-next` configuration. The same set accepts a disposable v2 fetch.

| field | Meaning. |
| --- | --- |
| `Profile` | `i2p_destination_tls` |
| `I2P.SAMAddress` | A fixed numerical IP and a SAM port |
| `I2P.Destination` | Full public Destination feed in I2P Base64 |
| `I2P.RouteDigest` | [digest SAM/TLS route](../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md#транспорт-i2p_destination_tls) for Destination **feed** |
| `I2P.CADigest`, `I2P.CredentialDigest` | SHA-256 exact bytes of CA file and DER feed client certificate |
| `I2P.TLS` | `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` (calculated name feed `.b32.i2p`), `LeafSPKIDigest` |

Lower the straight fields `Address`, `Port` and `TLS` inside `Fetch.Feed`. The feed client certificate is issued separately from Executor and Witness. Use `AuthorityPort = 443` in the HTTPS-feed configuration. `Address` and `Port` define the actual tunnel listener, such as `127.0.0.1:8444`. `ServerName` is the same name as TLS feed. The `StreamID` and the mTLS-fixed reader correspond to the original consumer registration.

Before reading the queue, `run-next` checks the numerical address and direct profile port or the fixed route of the selected transport. For I2P, the check covers the SAM address, Destination, the name TLS and digest of the route. After the claim, the client downloads the keys and checks the time of the transferred reader certificate chain when opening the profile and before first connecting to SAM at each attempt. It then opens SAM STREAM to full Destination feed, checks TLS 1.3 and reads the exact path of snapshot. A SAM/TLS error or someone else’s path leads to a failure without switching to a direct connection. The digest feed route protects receipt. The V2 outcome captures the profile and digest of the **workload** route. The signed scope of trust secures the same digest workload. Consumer confirms signature, source stream and scope prior to writing independent floor and local checkpoint. A successful delivery report is related to snapshot trust. For CI, transfer the outcome envelope separately to the current verifier.

Offline tested SAM/TLS on loopback and chain publisher → relay → `run-next` with synthetic keys, database model and file checkpoint. A signed route change is rejected until the floor advances. The live run with PostgreSQL, KMS and `i2pd` has the status of `NOT RUN`.

<a id="доставка-снимка-доверия-v2-через-tor"></a>

## Delivering snapshot trust to v2 via Tor

Use [Docker Compose profile for Tor Lab](../scripts/docker-delivery/README.en.md#пара-для-tor-lab) for your schedule.

For `run-next` and a disposable v2 fetch, specify in `Fetch.Feed` `Profile: tor_exit_tls` and the nested object `Tor`.

| field | Meaning. |
| --- | --- |
| `Tor.Endpoint` | Exact HTTPS origin feed, such as `https://feed.example.test`. Use the DNS name and explicit port if you need a port other than 443. |
| `Tor.SOCKSAddress` | IP numerical port and dedicated SOCKS5 listener |
| `Tor.RouteDigest` | SHA-256 from UTF-8 string `"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress` |
| `Tor.CADigest`, `Tor.CredentialDigest` | SHA-256 exact bytes of CA file and DER sheet reader certificate |
| `Tor.TLS` | `CAFile`, `CertificateFile`, `KeyFile`, `ServerName` feed and `LeafSPKIDigest` |

digest is set in `sha256:<hex>` format. Use a separate mTLS - reader certificate feed with `clientAuth`. In `Fetch.Feed`, omit `Address`, `Port`, `TLS` and `I2P`. On HTTPS feed, specify the public name and `AuthorityPort` from origin, and the address and port of the listener are specified by the actual topology. `StreamID` is the same as consumer registration. The digest Tor feed route is fixed separately from the digest Kubernetes route in the signed outcome and snapshot trust.

Before taking the task from the queue, the handler checks the HTTPS feed address, the name of the TLS server, the numerical address of SOCKS and digest of this route. An error in the route leaves the task in the queue. After taking the task, the reader downloads the certificate and checks its validity. It repeats this test before each connection to SOCKS, including when it tries to deliver again. It then sends the exact feed name to SOCKS5 CONNECT and checks TLS 1.3 on the same thread. Failure of SOCKS or TLS completes the attempt without a direct connection. The independent consumer applies the signed snapshot pin task and fixes the new head floor and checkpoint.

~~~sh
GOPROXY=off GOSUMDB=off go test -mod=readonly -race \
  -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
~~~

The test uses synthetic SOCKS on loopback, regular mTLS feed, queue models and floor and file checkpoint. The live run through Tor has the status of `NOT RUN`.
