# Local security checks for NeGNU SHUE

<details>
<summary>In other languages</summary>

[Русский](security-local.md) · **English** · [简体中文](security-local.zh-CN.md)

</details>

<a id="локальные-проверки-безопасности-a"></a>

Use separate measurements to check channel privacy, report signatures and OCI clearance. The article presents six outcomes of TLS, 16 decisions of the public auditor and criteria for the admission of the image on the target cluster. [Cryptography and image acceptance](wiki/cryptography.en.md)

Select a check on the question you want to answer. The instructions below are executed from the root NeGNU SHUE. Python 3.9+ is enough for the kit scripts, Python 3.12+ is needed for the regular verification of the repository.

| Question | Verification | What to watch as a result |
|---|---|---|
| Does the HTTP client send a request to the server with a different key? | Local test environment SOCKS5, TLS 1.3, mTLS and SPKI | `client`, `server`, `http_bytes` and `gets` on the server side for each experience |
| What version of the catalog did my node see at that moment? | Comparison of two saved consensus Tor | Document type, `valid-after`, freshness at the time of observation and hash of signed bytes |
| Does the Go build contain code affected by a known vulnerability? | `govulncheck` from the catalogue of the corresponding Go module | Vulnerability Identifier, Call Chain, and Build Conditions in Original Report |
| What are the known vulnerabilities of Rust-test environment? | `cargo audit` on his `Cargo.lock` | Packet version, RustSec record and corrected version if published |
| What settings in the manifestos need to be analyzed? | Kubescape, profile `nsa`, catalogue `k8s/` | A rule, a specific resource and a list of rules for which there is not enough data in files |

<a id="очередь-и-маршрут-tor"></a>

## Tor delivery queue and route

`status` reads the selected revision from the registered store over mTLS. Both `run` and `run-next` validate the delivery profile. In the paired test, `status` and `run-next` use the same configuration file and queue row. `status_reads` counts database reads for an explicitly requested revision. `worker_reads` counts the worker’s queue reads. An empty SOCKS address yielded `status_reads=1`, `worker_reads=0`, `claims=0` and `queued → queued`.

~~~sh
go test -count=1 ./internal/aprime/bootstrap/truststatedelivery ./internal/aprime/bootstrap/truststatecycle ./internal/aprime/bootstrap/deliveryjob ./internal/aprime/application/deliveryjob
go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation
go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
go test -race -count=5 -v -run '^TestTorObserverDrainsQueuedConnections$' ./conformance/podobservation
~~~

R1 calls the standard `deliveryjob.Run("run-next")` entry point with a profile file, signed recipient state and a job for revision 7. Each configuration also undergoes a separate `ReadFollowConfig` check. In the main negative case, the route digest was computed with an empty `SOCKSAddress`. Two further cases paired an empty address with the previous digest and the enrolled address with the empty-route digest. All three yielded zero reads and zero Claim calls. The job stayed `queued`. With the enrolled address and its matching digest, `Open` passed and one read and one Claim changed the job to `claimed`. The recipient’s checkpoint bytes stayed identical in all four cases.

The test holds the queue in memory. The worker reads and claims jobs through the production pgx adapter and a local mTLS connection to a test server that speaks the PostgreSQL protocol. The server checks job-selection parameters and counts the read and Claim queries it actually executes. In the positive control it commits `claimed` and closes the connection before acknowledging the commit. This bounds the control at Claim. Before and after the run, the test reads the recipient’s checkpoint file and records its sequence and the SHA-256 of all its bytes. [Worker test](../conformance/podobservation/tor_worker_test.go)

The separate delivery test exercises a normal local exchange, gateway refusal, a different service key, a different reader key, a reader fingerprint mismatch and publication expiry. All six subtests passed on the tested working tree. [Delivery test](../conformance/podobservation/tor_delivery_test.go)

The Go observer finishes its measurement after `Open`/`Fetch` return and it drains every TCP connection waiting in the Linux accept queue. The control queues two connections in advance. Only one carries a complete SOCKS CONNECT. Each of the five race-enabled runs recorded two accepted TCP connections, one CONNECT and an empty queue at the start of the next measurement.

snapshot `d15004d3` and the file in the original ZIP matched byte. Author's `947e2c3b` commit transferred the incorrect digest route to the configuration reading test, and in general experience `RunNext` checks for a mismatched digest reader certificate. The `TestTorReaderCertificateWindow` separate control passes both term limits and the `Fetch` rerun after the expiration date.

<a id="r1-на-postgresql"></a>

### R1 on PostgreSQL

On the PostgreSQL 18.6, the same test is performed with two versions of the standard CLI. For each run, a separate database with floor 001 – 004 migrations has been created. The `status` team, under a registered mTLS login, read the well-known 4 revision task along with the digest signed envelope and expiration date. `run-next` then obtained a profile with an empty SOCKS address and a recalculated route digest for it. In the work tree, positive control received the same UUID task and a valid address for the same local proxy.

| CLI and condition | SQL Reading / Claim Report | Before and after status | TCP/CONNECT at the proxy |
|---|---|---|---|
| `d15004d3`, empty address | 1 / 1 / 1 | `queued → attention_required`, one fixed string of Claim | 0 / 0 |
| Work tree, empty address. | 0 / 0 / 0 | `queued → queued`, no Claim strings | 0 / 0 |
| Working tree, only route corrected | 1 / 1 / 1 | `queued → attention_required`, one line of Claim. Proxy returned the test environment-provided refusal. | 1 / 1 |
| New process after `attention_required` | 1 / 0 / 0 | `attention_required → attention_required`, just one line of Claim | 0 / 0 |

The PostgreSQL log contains the full interval of each run and its initial offset in bytes. The server recorded executable commands of the worker role with the parameter values disabled. The operator under a separate login read the fixed lines. In all cases, the receiver has preserved the 1 sequence, a single history record, and the original SHA-256 of the database file and head record. Experience processes used a single OS user inside the container.

Both CLI versions returned exit code 1 and empty stdout when the address was empty. The SQL log and the state of the same job distinguished the two versions. The positive control reached Claim and SOCKS CONNECT. For each of the four table rows, the 26 November 2026 log contains the route, process output, queue snapshots and matching PostgreSQL entries. [Worker run and baseline replay](../conformance/deliveryjob/README.en.md#checks) · [Original JSONL observations](tor-worker-postgres-2026-11-26.jsonl)

<a id="доставка-подписанного-отзыва-на-postgresql"></a>

### Delivery of a signed revocation using PostgreSQL

On 26 November 2026, two instances of the standard NeGNU SHUE CLI used the same SOCKS address to read one mTLS service. Each recipient had a separate PostgreSQL 18.6 instance and started from byte-identical checkpoints. Both queues contained a job for the same signed revocation at revision 4. At GET time, both the preceding revision 3 and the revocation were within their validity intervals. OpenSSL verified both signatures with the test publisher’s public key. The table describes the working tree based on `947e2c3b`. The three checks also passed with the worker built directly from that commit.

| Scenario | Code CLI | TCP / CONNECT at the proxy / GET at the server | Claim / advance_head / report in SQL | Task and checkpoint |
|---|---:|---|---|---|
| First recipient received signed `active`, 3 revision | 1 | 1 / 1 / 1 | 1 / 0 / 1 | `queued → attention_required`. The file and the database head record saved the original bytes, the 1 sequence. |
| The second recipient received a fixed `revoked`, 4 revision | 0 | 1 / 1 / 1 | 1 / 1 / 1 | `queued → completed`. The file and the head record of the database coincided, the sequence 2. They have an exact signed envelope, and receipt worker contains SHA-256 of that record. |
| New `run-next` after 4 revision on the same service | 1 for everyone | 0 / 0 / 0 | 0 / 0 / 0 | One reading of the queue. The first has `attention_required`, the second has `completed`. A separate `status` from both returned 0 and confirmed the preserved state. |

In the test run, the service continued to hand over the signed 3 revision in both cases. The positive test ended with the 1 code and indicated the resulting 3 revision and the expected 4. The source signed the publications and saved them in a file. The publisher’s journal was in test environment memory. The operator pre-placed the known task in each database via SQL. worker connected with the `reader` Role Certificate, the operator reads the state through a separate role and a Unix socket. The processes worked under a single OS user inside the container.

Observations cover access to a local proxy, reading the HTTPS service, and changes to the recipient. Public network delays, DNS calls and direct connection attempts were not measured in this experience. The `completed` result confirms the preservation of revocation. current trust to the result of the deployment is checked separately. [Primary observations, signed answers and bytes of the database and file](tor-postgres-signed-delivery-2026-11-26.jsonl) · [Source of experience](../conformance/podobservation/tor_transfer_postgres_test.go) · [Run](../conformance/deliveryjob/README.en.md#checks)

<a id="отзыв-после-перезапуска-postgresql-и-восстановления-файла"></a>

### revocation after restarting PostgreSQL and recovering the file

26 November 2026 two-year CLI NeGNU SHUE have gone the way of confirmation current trust recover revocation. Three separate PostgreSQL 18.6 s with different system identifiers and certificate authority s worked in the container. The first stored the recipient’s checkpoint queue, the second the reference point of the control recipient, and the third the current version of the policy. test environment issued a signed report and status regarding the DB watch. Each team is run by a separate process.

| Scenario | Code CLI | Observation |
|---|---:|---|
| Current `verify` prior to delivery | 0 | `CISuccess=true, CurrentTrust=true`. Three readings of politics. The database and file moved from the 1 sequence to 2. |
| `run-next` receives revocation 4 revision | 0 | The proxy has one TCP and one CONNECT, the service has one GET. The mission became `completed`. digest in receipt coincided with checkpoint 3 bytes. |
| PostgreSQL restart and new `verify` | 1 | The system identifier was retained, and the PID server was replaced from 34 to 138. The verifier read the 3 point and ended with a blank stdout. |
| Old local file with 1 sequencing, external minimum of 3 restored | 1 | One reading of a point from the database, zero appeals for policy and zero point promotion. The file saved the original bytes, revocation remained in the database. |
| `recover` from the recording role | 1 | PostgreSQL recorded `permission denied for function recover_head`. One rejected attempt, zero completed recovery readings. |
| `recover` with a separately registered certificate | 0 | Two readings of `recover_head`, zero DB advances. In the bytevo file, the 3 point with the status of `revoked` is restored. The next `verify` brought back 1. |
| The same report and the same source bytes at the agreed outer minimum 1 | 0 | Another recipient at the end of the experience confirmed `CurrentTrust=true`. Three readings of politics and one promotion of his own BD. |

The time of the last positive control is 09:41:45.435124278 UTC, the result is valid until 09:42:13.804300 UTC. All three failures of the current inspector occurred inside this window. The 0 code of the `recover` command was followed by receipt on file recovery. The current trust decision was made by the `verify` team. A standard controlled restart of one PostgreSQL was used on the same data directory. Disk failure, recovery of the database itself from an old copy, and delay of the public network require other experiments. [Primary Events, Signatures and SQL](tor-checkpoint-recovery-2026-11-26.jsonl) · [Source of experience](../conformance/podobservation/tor_checkpoint_recovery_test.go)

<a id="остановка-бд-политики-при-доступном-https"></a>

### Stop DB policy with available HTTPS

26 November 2026 Two independently-registered recipients checked one signed report. Each had its own queue, local file, and a separate PostgreSQL for checkpoint. Both addressed the same BD of current policy. Each `verify` and `run-next` call is run by a new process. Before the DB stop, both received `CISuccess=true` and `CurrentTrust=true`.

| Condition and waiting | Surveillance of the client, proxy, service and database | Result |
|---|---|---|
| The policy is not available, the assignment is still in line with each recipient. Both must refuse within the reporting deadline. | Both `verify` codes are 1, empty stdout and `executor policy capsule rejected or unavailable`. checkpoint readings, promotions, CONNECT and GET – 0. Both tasks remained `queued`, both points remained on the 2 sequence. | Passed. |
| Delivery to the first at stopped DB policy should keep revocation | `run-next` returned 0. The proxies took one TCP and disassembled one CONNECT. In 10:06:42.147210154 UTC HTTPS, the service gave one answer of 3682 byte size. In the database of the first recipient one Claim and report, task `completed`, point 2 → 3. revision of 4 and receipt signed audits | Passed. |
| Before the database is launched, a repeat of the first recipient must indicate an unavailable policy. | 1 code with the same source error and zero readings of the dot. revocation is already saved in the file and database | Passed. |
| After launching the database, the first must keep the failure, the second - confirm the still-fresh report. | The first code is 1 after reading the 3 point. The second `CurrentTrust=true`, code 0, three policy readings and promotion of its own point 2 → 3. His mission remained `queued`. Up to the general term limit in 10:07:10.539031 UTC remained 28, 056409029 | Passed. |

The operator twice recorded `pg_ctl status` with the code 3 and `connection refused` at the fixed address of the database policy, in 10:06:42.058564827 and 10:06:42.232270983 UTC. Between these observations, three `verify` failures and the entire delivery cycle passed. After the launch, the PostgreSQL system identifier was retained, and PID changed from 272 to 348. The time of the last successful decision is measured on the client. This time shows a store of freshness precisely at this point of experience. There are no measurements of the subsequent acceptance and delay window of the public network in the series.

The two checkpoint s at the end have the number 3. The first recipient has a condition with revocation, the second has the result of a retest with the previous active state. To interpret, a signed status and checkpoint bytes are required. [Primary Events, Signatures and SQL of both recipients](tor-policy-outage-2026-11-26.jsonl) · [Source of experience](../conformance/podobservation/tor_policy_outage_test.go)

<a id="доступность-https-при-задержке-отзыва"></a>

## Availability of HTTPS with revocation delay

~~~sh
go test -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
~~~

The publisher recorded a signed revocation in the fifth second. The NeGNU SHUE client read the same local HTTPS service through SOCKS before and after switching his replica. In the journal `client_socks_dials` counts ConnectStart events to proxies, `proxy_tcp_accepted` to accepted sockets, and `proxy_connect` to disassemble CONNECT. The staff server allows reading after parsing GET to the fixed path and checking mTLS. `server_get_reads` counts such readings, `response_bytes` is the length of the body received by the client. For each response, test environment checked the status signature and the digest-fixed envelope.

| Scenario | Expected result | Client, proxy and server events | Result |
|---|---|---|---|
| Late delivery, + 5 with and + 19, 999999999 with | Active revision is still fresh | At both points, the service gave an revision of 3, the current consumer confirmed confidence. | Passed. |
| + 20 c and + 20, 000000001 c | Expired the freshness limit 20 c | At each point, CONNECT and GET passed the previous 3 revision. The current consumer refused, checkpoint was retained. With the 30 window with the same evidence on + 20 still in effect | Passed. |
| Explicit GET in + 23 with | Get a signed revocation | The service gave an revision of 4 with the status of `revoked`. The direct call of the `AdoptDelivery` consumer kept it, with independent floor growing from 4 to 5. Total 5 attempts to SOCKS taken by TCP, CONNECT and server readings, DNSStart and direct 0 attempts | Passed. |
| Delivery to + 8 s, restart and restore the old file | revocation is in effect while the old state is still in time. | Prior to the adoption of revocation, the current audit passed. After acceptance, two new processes failed, including the old file and external floor 5. Control with the previously agreed floor 4 has passed. Total 3 attempts to SOCKS, TCP, CONNECT and GET | Passed. |

Trust Clock Managed, starting date is 9 November 2026, 21:00:00 UTC. The primary journal, current policy source and independent floor are available in test environment memory. The first rejection of freshness came through 15 after publication. Through 18 with test environment, he planned a control GET and took revocation. Historical verification of the same report with `AsOf` saved yielded `CISuccess=true, CurrentTrust=false`. [Full scale and regimes](trust-revocation.en.md) · [Recording of the run](../scripts/security/testdata/tor-resilience-2026-11-23.jsonl)

| `RunNext` schedule for the same revocation | Events of worker NeGNU SHUE and local HTTPS service | Result |
|---|---|---|
| First run in + 5 s, repeat in + 23 s | The first GET received a signed 3 revision with a fixed 4 revision. One acceptance attempt, `attention_required`. Repeat after the replica update made zero new GET. The task line, external floor 2 and bytes of local checkpoint were preserved. A separate control GET in + 23 c received and verified the 4 revision signature. | Both worker calls brought back `ErrJob`. Requires verification of the status of the operator. |
| First run in + 23 s | worker received an revision of 4, performed one GET and one adoption. The file contains a fixed envelope, its digest is confirmed by an external floor 3. | `completed`, external floor 2 → 3. |

The queue and the outer floor are in memory in these two experiences. The client, signature verification, mTLS service and local checkpoint record use the standard code. [Two-scheduling test](../conformance/podobservation/tor_worker_lag_test.go) · [Operations of the operator on the status of the task](../conformance/deliveryjob/README.en.md)

<a id="очередь-direct-и-i2p-и-срок-сертификата-читателя-i2p"></a>

## Direct and I2P queue and reader certificate I2P term

~~~sh
go test -count=1 -v -run '^Test(DirectAndI2PWorkerBeforeClaim|I2PReaderValidityBeforeSAM)$' ./conformance/podobservation
go test -count=1 -v -run '^TestI2PFeedFetchPinsSAMTLSAndStream$' ./conformance/observationmatch
~~~

The staff `run-next` checks the numerical address and direct service port, including when the profile name is empty. For I2P, it verifies the SAM address, full Destination, the name TLS and digest of the route with the fixed SPKI. If an error occurs, the test expects zero queue readings and zero `Claim` calls. The same string remains `queued`, the receiver's checkpoint bytes are saved. For the correct address, test storage in memory with PostgreSQL interface captures one `Claim`.

The term test verifies the same DER certificate and the same key before `NotBefore`, at `NotBefore` and at `NotAfter`. The allowed interval I2P is `[NotBefore, NotAfter)`. If the reader has managed to open a profile, and by the time `Fetch` expired, the client tracing considers attempts of SAM, direct connection and local DNS. The SAM test separately counts the received TCP compounds. In positive control, the current reader exchanges with a fixed mTLS service for a loopback.

Observations 20 November 2026 Years are obtained on a working tree overhead `947e2c3b`. The last column contains the names of the experiments in `go test -v`.

| Scenario | Client and server | Expected result | Observation | Result | Journal |
|---|---|---|---|---|---|
| Empty direct address, zero port or empty address with implicit profile | NeGNU SHUE / pgwire test storage | Withdrawal from the line | In each case, `queued → queued`, readings 0, Claim 0, checkpoint recipient byte matched | Passed. | `direct_empty_address`, `direct_zero_port`, `implicit_empty_address` |
| No SAM address, route digest changed or SPKI format incorrect | NeGNU SHUE / pgwire test storage | Withdrawal from the line | In all three readings 0, Claim 0, the task remained `queued`. | Passed. | `i2p_empty_sam`, `i2p_wrong_route_digest`, `i2p_malformed_spki` |
| Correct routes | NeGNU SHUE / pgwire test storage | One assignment. | In each of the three profiles `queued → claimed`, reading 1, Claim 1 | Passed. | `direct_control`, `implicit_control`, `i2p_control` |
| Reader's term I2P | NeGNU SHUE / local listener SAM | Before and at the end of the term, Open is rejected, at the beginning of the term, Open is successful. | At the subsequent Fetch at the expiration time - received TCP 0, attempts SAM 0, direct 0, DNS 0, bytes 0 | Passed. | `TestI2PReaderValidityBeforeSAM` |
| Current reader I2P | NeGNU SHUE / SAM simulator and mTLS regular service | Read the expected snapshot | One reading of the service, bytes of response matched control | Passed. | `TestI2PFeedFetchPinsSAMTLSAndStream/exact` |

<a id="локальные-соединения-mtls-и-spki"></a>

## Local connections, mTLS and SPKI

~~~sh
python3 -I -B scripts/security/test_security_tools.py
python3 -I -B scripts/security/testdata/spki-lab/run.py
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
~~~

To run NeGNU SHUE from Rust server to Linux/amd64, Docker is enough. Run the command from the root of the project. Sources are plugged in for reading. The assembly, lab keys, Cargo and OpenSSL headers are all in the disposable container file system. JSON with counters is displayed in stdout.

~~~sh
docker run --rm --init -i --platform linux/amd64 --security-opt no-new-privileges \
  --mount "type=bind,src=$PWD,dst=/src,readonly" --env GOTOOLCHAIN=local --env GOTELEMETRY=off \
  golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e sh -eu <<'LAB'
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends cargo pkg-config libssl-dev >&2
mkdir /tmp/client
cp /src/go.mod /src/go.sum /tmp/client/
cp -R /src/internal /tmp/client/
cd /tmp/client
python3 -I -B /src/scripts/security/testdata/spki-lab/run.py --server rust --aprime .
LAB
~~~

For a single launch, the lab allocates one TCP port to `127.0.0.1`. In all cases of this profile, the SOCKS address, the name of the HTTPS service and the path are stored. JSON records `socks_address`, `endpoint`, the configured `server_spki` server key and the expected `pinned_spki` key. The Rust server handles each received stream in a separate process. In the `other_key`/`other_key_control` pair, the server has the same certificate B, the client only changes the expected key.

The observer waits for the client to complete and processes connections from the kernel queue. The monotonous limit of 10 seconds limits exchange. When hovering, the observer completes the process, takes into account the remaining TCP connections and closes them. The CONNECT meter increases when the command is completely disassembled. When the start error is issued `launch_error`, when hovering - `timeout`, with excess connection - `unexpected_connection_count`. For successful failure to the network, the 2 code, the `Open` profile error, the certificate window and network counters are simultaneously checked. In a regression test, the client opened two TCP s, and the next process did not open any. When the process exited without connecting, the original test environment raised `TimeoutError` in `accept()`. [Observer self-examination](../scripts/security/test_security_tools.py) · [Record of initial failure](../scripts/security/testdata/spki-lab/reference-output.jsonl#L24)

| Fields | Where measured | Availability |
|---|---|---|
| `tcp_accepted`, `socks_connect` | Call accept and fully disassembled SOCKS5 CONNECT to the expected name and port | curl and NeGNU SHUE |
| `gets`, `http_bytes` | Completed header of expected GET and bytes read by the TLS server after decryption. If you lose the report of the running Rust server, the values are equal to `null`. | Python and Rust |
| `tls_reason` | The cause of the handshake error according to OpenSSL data on the server. `null` means that the reason for the handshake refusal is not recorded. | Python and Rust |
| `client_trace.server_pin_refusals` | The number of `TLSHandshakeDone` events with the SPKI check error already verified by server certificate. `other_key` requires one event. TLS early failure yields zero and `missing_server_pin_refusal` result | NeGNU SHUE with diagnosis of cause |
| `client_tls_min` | Minimum version of TLS in client configuration. This field is also available if you refuse to shake hands. | curl and NeGNU SHUE |
| `socks_dials`, `direct_dials`, `dns_start` | ConnectStart Events to Proxy Addresses and Other Addresses, DNSStart Events in the Context of a Staff Fetch | Only NeGNU SHUE. |
| `net_dial_calls`, `net_lookup_calls` | `net.(*Dialer).DialContext` and `net.(*Resolver).lookupIPAddr` input coating counters for the life of the process, including Open. Lookup is possible for a numerical address without a DNS packet | Only NeGNU SHUE. |
| `phase`, `checked_at`, `open_finished_at`, `delivery_error` | Open /Fetch, the time before and after Open in UTC and the error affiliation to `ErrDelivery` | Only NeGNU SHUE. |

For the curl profile, local proxy and TLS server readings are available. A direct connection or DNS requires client tracing. In case of TLS error, the proxy can register one TCP connection and one CONNECT, while the HTTP server can register zero bytes. [Tool and build requirements for Rust with Cargo.lock fixed](../scripts/security/testdata/spki-lab/README.en.md)

Both servers disassemble each complete GET to the logged path. The TLS reading boundary can run in the middle of the header or cover multiple queries. After the first response, the server collects the remaining requests before closing by the client or 250 ms without new data. An unfinished title makes the experience unsuccessful. In control, one request gave 1 GET and 94 bytes, two requests in the same connection gave 2 GET and 188 bytes. In the second case, a “exactly one GET” test returned `unexpected_http_result` to both servers.

| Scenario | Client and server | Expected result | Observation | Result |
|---|---|---|---|---|
| `no_reader`, TLS 1.3 | curl/Python and curl/Rust | The server requested missing reader certificate. | Both servers recorded `client_certificate_missing`. In each experience, the code is curl 56, TCP/CONNECT 1/1, GET /bytes 0/0. | Passed. |
| `tls_version_control`, valid certificate, TLS 1.2 client | curl/Python and curl/Rust, TLS 1.3 server | The server rejected the protocol version. | Both servers recorded `protocol_version`. Code curl 35, TCP/CONNECT 1/1, GET /bytes 0/0. When evaluating this record as `no_reader`, the result is `unexpected_tls_reason`. | Passed. |

In the same launches, `enrolled` and `other_key_control` each yielded one GET, `other_key` zero GET and zero bytes HTTP. The current commands perform five experiments with the Python server and seven with the Rust parameter and the `--aprime .` parameter. [Recording of re-checks](tor-stand-regressions-2026-11-24.jsonl)

<a id="повтор-на-одном-маршруте-23-ноября-2026-года"></a>

### Repeat on one route, 23 November 2026

In curl/Python, all four cases used SOCKS `127.0.0.1:49261`. In NeGNU SHUE/Rust, all six cases used `127.0.0.1:45053`. In both launches, `enrolled` and `other_key_control` gave one GET, `other_key` and `no_reader` each – one TCP and CONNECT, zero GET and zero bytes HTTP. In both cases, the `no_reader` client was a curl. Positive queries took 132 bytes from curl and 237 from NeGNU SHUE on the server side.

| reader certificate NeGNU SHUE / Rust | Validity, UTC | Starting Open 23 November, UTC | Attempts to SOCKS / Directly / DNSStart | Accepted TCP/CONNECT/GET/HTTP bytes | Result |
|---|---|---|---|---|---|
| Acting | 22 Nov 16:31:11 - 24 Nov 16:31:11 | 16:31:11.580712 | 1 / 0 / 0 | 1 / 1 / 1 / 237 | Response received, code 0 |
| Future. | 24 Nov 16:31:11 - 25 Nov 16:31:11 | 16:31:11.974328 | 0 / 0 / 0 | 0 / 0 / 0 / 0 | Refusal to Open, code 2 |
| Overdue | 21 Nov 16:31:11 - 22 Nov 16:31:11 | 16:31:12.074610 | 0 / 0 / 0 | 0 / 0 / 0 / 0 | Refusal to Open, code 2 |

Each certificate is issued to the same reader key with ClientAuth. digest in the profile is calculated from the DER certificate presented. The intervals, total digest and completion time of Open are recorded for each case. In two failures, the DialContext and lookupIPAddr entry counters are zero for the entire life of the process. In the queue experiment, the same 7 revision line remained `queued` at the empty address (reads 0, Claim 0) and moved to `claimed` when filled out (reads 1, Claim 1). In both cases, the receiver's checkpoint bytes matched. [queue, tracks and intervals of certificates](../scripts/security/testdata/tor-resilience-2026-11-23.jsonl)

<a id="архив-первоначальной-проверки-на-двух-ревизиях"></a>

### Archive of the initial revision at two audits

The `main` working tree is tested for `947e2c3bed07708831ad17369fe62114135812e1` (hereinafter “current”). Both product changes are included in this commission. For comparison, the export of Git `d15004d3c2e0077ca194351bf67e151c239f0911` (hereinafter referred to as “original”) is used. In the table "TCP/SOCKS" - received connections and disassembled CONNECT, "GET / bytes" - server counters. One GET involves checking the entire response control body by the client.

| Scenario | Client and server | Expected result | Observation | Result | Journal |
|---|---|---|---|---|---|
| R1, an empty address with the former digest | worker NeGNU SHUE / test storage | Refusal to read the route to Claim | Read 0, Claim 0, queued → queued, receiver 1 → 1 | Passed. | [Current](../scripts/security/testdata/spki-lab/reference-output.jsonl#L1) |
| R1, completed address | worker NeGNU SHUE / test storage | Get to Claim | Readings 1, Claim 1, queued → claimed, receiver 1 → 1 | Passed. | [Current](../scripts/security/testdata/spki-lab/reference-output.jsonl#L2) |
| R1, empty address, original | worker NeGNU SHUE / test storage | Same rejection. | Route accepted, readings 1, Claim 1, queued → claimed | Defect identified | [Reference](../scripts/security/testdata/spki-lab/reference-output.jsonl#L3) |
| R1, filled address, source address | worker NeGNU SHUE / test storage | Get to Claim | Readings 1, Claim 1, queued → claimed | Control's gone. | [Reference](../scripts/security/testdata/spki-lab/reference-output.jsonl#L4) |
| enrolled, key A | curl / Python, NeGNU SHUE / Rust | One GET. | TCP/SOCKS 1/1 in both, GET /bytes 1/132 and 1/237, code 0 | Passed. | [curl](../scripts/security/testdata/spki-lab/reference-output.jsonl#L5) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L9) |
| other_key, server B at pin A | curl / Python, NeGNU SHUE / Rust | Failure at key B, zero HTTP | TCP/SOCKS 1/1 in both, GET /bytes 0/0, codes 90 and 3 | Passed. | [curl](../scripts/security/testdata/spki-lab/reference-output.jsonl#L6) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L10) |
| other_key_control, server B at pin B | curl / Python, NeGNU SHUE / Rust | One GET. | TCP/SOCKS 1/1 in both, GET /bytes 1/132 and 1/237, code 0 | Passed. | [curl](../scripts/security/testdata/spki-lab/reference-output.jsonl#L7) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L11) |
| no_reader | **curl** / Python, **curl** / Rust | Server rejects mTLS | TCP/SOCKS 1/1 in both, GET /bytes 0/0, code 56 | Confirmed refusal to HTTP. The archive contains only the general TLS step. | [Python](../scripts/security/testdata/spki-lab/reference-output.jsonl#L8) · [Rust](../scripts/security/testdata/spki-lab/reference-output.jsonl#L12) |
| R2, the deadline hasn't started yet | NeGNU SHUE / Rust | Open denial to the net | Code 2, TCP/SOCKS 0/0, direct 0, GET /bytes 0/0 | Passed. | [Current](../scripts/security/testdata/spki-lab/reference-output.jsonl#L13) |
| R2, expiration date | NeGNU SHUE / Rust | Open denial to the net | Code 2, TCP/SOCKS 0/0, direct 0, GET /bytes 0/0 | Passed. | [Current](../scripts/security/testdata/spki-lab/reference-output.jsonl#L14) |
| R2, future and expired, initial | NeGNU SHUE / Rust | Rejecting Open in every experience | In each Open passed, Fetch failed TLS, code 3, TCP/SOCKS 1/1, GET /bytes 0/0 | Both defective outcomes identified | [Future.](../scripts/security/testdata/spki-lab/reference-output.jsonl#L19) · [Overdue](../scripts/security/testdata/spki-lab/reference-output.jsonl#L20) |
| consensus, in the freshness window | Local utility / two files | Both copies are fresh. | same_signed_content, fresh for both, code 0 | Passed. | [12:10:00 UTC](../scripts/security/testdata/spki-lab/reference-output.jsonl#L21) |
| Same copies after valid-until | Local utility / two files | Both copies expired. | same_signed_content, at_or_after_valid_until for both, code 0 | Passed. | [15:00:01 UTC](../scripts/security/testdata/spki-lab/reference-output.jsonl#L22) |
| Demos with different periods | Local utility / two files in memory | A copy of the client an hour older | different_periods, − 3600 c, code 0 | Passed. | [Demo](../scripts/security/testdata/spki-lab/reference-output.jsonl#L23) |

In R2, one CA test key and one reader key pair are used for three certificates with the purpose of ClientAuth. The windows are issued relative to the beginning of the experience, the chain of each certificate is checked inside its window. `CredentialDigest` is recalculated from the full DER of each certificate. General `ErrDelivery` in Open does not contain a separate expiration error code. The reason is based on a comparison with the valid certificate on the same key and with the correct fingerprint for each case.

| Certificate | Interval of UTC | Start and end of Open 20 November 2026 UTC | DialContext / lookupIPAddr | SOCKS / Direct / DNSStart | Result |
|---|---|---|---|---|---|
| Acting | 19 Nov 19:26:31 - 21 Nov 19:26:31 | 19:26:32.017983 — 19:26:32.018118 | 1 / 1 | 1 / 0 / 0 | One GET, 237 bytes. [DER and track](../scripts/security/testdata/spki-lab/reference-output.jsonl#L9) |
| Future. | 21 Nov 19:26:31 - 22 Nov 19:26:31 | 19:26:32.391009 — 19:26:32.391139 | 0 / 0 | 0 / 0 / 0 | Refusal to Open. [DER and track](../scripts/security/testdata/spki-lab/reference-output.jsonl#L13) |
| Overdue | 18 Nov 19:26:31 - 19 Nov 19:26:31 | 19:26:32.491223 — 19:26:32.491445 | 0 / 0 | 0 / 0 / 0 | Refusal to Open. [DER and track](../scripts/security/testdata/spki-lab/reference-output.jsonl#L14) |

Repeat changes temporary ports, keys, fingerprint, absolute time and, depending on the client’s version, the header size of GET. The number of requests, the stage of failure and the status of the task are checked automatically. To play back the original revision on Linux, run the following commands from the root. Both targeted launches on this revision return 1.

~~~sh
mkdir -p tmp
base=$(mktemp -d "$PWD/tmp/tor-baseline.XXXXXX")
git archive d15004d3c2e0077ca194351bf67e151c239f0911 | tar -x -C "$base"
cp conformance/podobservation/tor_worker_test.go conformance/podobservation/i2p_reader_validity_test.go "$base/conformance/podobservation/"
(cd "$base" && go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation)
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime "$base"
~~~

<a id="контрольный-повтор-26-ноября"></a>

### Control replay 26 November

In a container disconnected from the external Docker network, a regular worker with an empty SOCKS address left the 7 revision task in the `queued` state. Test storage in memory with pgwire protocol registered 0 calls Claim. The status and control amount of the recipient remained. positive control yielded one Claim and a state of `claimed`. Register of staff entry points (local run file `tmp/status-replay-k4xqtbp7/logs/tor-go-evidence.jsonl`)

In the NeGNU SHUE /Python profile, a valid certificate was given by one SOCKS CONNECT and one GET, the server read 237 HTTP-bytes. When the server key was replaced by another client, it reached SOCKS CONNECT, the server received 0 GET and 0 HTTP bytes. Future and expired reader certificate gave `open_refused`, zero SOCKS attempts and direct connection on the client and zero accepted TCP connections on the proxy. In the same profiles, the control of the missing certificate was performed by the curl. For each certificate, absolute verification times, deadlines and digest are saved. Client, proxy and server counters (local run file `tmp/status-replay-k4xqtbp7/logs/spki-aprime.jsonl`) · Control curl/Python (local run file `tmp/status-replay-k4xqtbp7/logs/spki-curl.jsonl`)

The same seven scenarios were repeated with the Rust server assembled from `cargo build --locked` in a separate container. In NeGNU SHUE with a valid certificate, the server read one GET and 237 bytes, with another’s key – 0 GET and 0 bytes with one CONNECT. With both invalid certificates, NeGNU SHUE ended up in `Open` with zero SOCKS attempts and direct connection. Primary NeGNU SHUE and curl observations with Rust server (local run file `tmp/status-replay-k4xqtbp7/logs/spki-aprime-rust.jsonl`) · Versions and SHA-256 Cargo.lock (local run file `tmp/status-replay-k4xqtbp7/logs/rust-versions.txt`)

With the delay of the already published revocation, the first failure in current trust again occurred after 15 seconds on the fixture clock, the actual receipt - after 18 seconds. After restarting and recovering the old file, a failure persisted at the outer lower bound of the 5 sequence. Observations at the border of freshness (local run file `tmp/status-replay-k4xqtbp7/logs/tor-go-evidence.jsonl`)

<a id="повтор-на-рабочей-версии-с-operationstore-037"></a>

### Repeat the working version with OperationStore 037

In a separate disposable PostgreSQL, 18.6 worker read a profile with an empty SOCKS address. The same 4 revision task retained `queued`, the SQL journal had 0 Claim calls. The receiver retains the sequence 1, digest and one line of history. With the registered address, worker executed 1 Claim and, after the local proxy failed, recorded `attention_required`. In the revocation delay experiment, the first refusal to confirm current trust occurred within 15 seconds of publication, and the first refusal to confirm 18 seconds after publication. Time is set to fixture.

For each mTLS case, participants, client code, proxy counters and servers are saved. The NeGNU SHUE profiles also record the verification time, the timing of the local certificate and the client’s connection counters. [Before and after queue, R2 timeline and observations](secureworkload-attempt-publication-2026-11-26.json)

<a id="сравнение-каталогов-tor"></a>

## Comparison of Tor catalogues

~~~sh
python3 -I -B scripts/security/tor_consensus_diff.py --demo
python3 -I -B scripts/security/tor_consensus_diff.py reference.consensus client.consensus --at 2025-01-01T12:15:00Z
~~~

In the second command, replace the names with two unpacked files that have been verified on your Tor clients, and the time at the actual moment of observation. The first copy serves as a control. A period divergence of `-3600` seconds means that the client’s copy has `valid-after` an hour earlier. The `0` code allows for different periods. The `1` code means that the documents have the same type and `valid-after`, but the signed content differs. The `2` code indicates incompatible types or login errors. For different types, the utility gives JSON, for reading error or parsing - a message in the stderr.

`same_signed_content` means the hashes match of the part of the document to be signed. `window_at_observation` is computed separately by time `--at` for each copy. Two bytes of identical copies have a value of `fresh` to `fresh-until` within their period, `valid_but_not_fresh` to `valid-until` after the end of freshness and `at_or_after_valid_until` from the expiration date. In both cases, the 0 code means that the comparison is made. The `authority_signatures_verified=false` field indicates that there is no cryptographic verification of the signatures of authoritative servers. The examples above are synthetic. [consensus Tor format](https://spec.torproject.org/dir-spec/consensus-formats.html)

<a id="достаточность-данных-для-оценки-sybil-и-eclipse"></a>

## Sufficient data to evaluate Sybil and Eclipse

timeout describes the expectation of a specific response. Zero GET indicates that the server did not see the request. The matching of the saved consensus characterizes the contents of two files. None of these observations by themselves establishes the isolation of the P2P client or the common identity of its peers.

In this profile, NeGNU SHUE reads one fixed HTTPS service. The available project materials include measurements of this route and test environment transport instructions. To compare the normal operation of the P2P client, general network failure, partial loss of connections and loss of all independent connections with the working **dataset** client. There is no time-combined journal of incoming and outgoing application compounds, affiliation of training peers, received actual messages and indications of an independent control node. In all four scenarios, the outcome remains uncertain. The time of the first actual report from an independent group after recovery cannot be determined. [Materials of transport test environment](wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.en.md)

When parsing discv5 logs, parts of one NODES response are grouped into a pair of “feast, query identifier.” Established records a detection session. The error of an active request can be transmitted to the requests of this peer waiting in line. For the calculation of actual sent requests, sending events are required, and for the evaluation of independent communication, observation of application data exchange is required. [Sheet discv5](https://github.com/ethereum/devp2p/blob/master/discv5/discv5-wire.md) · [discv5 query processor](https://github.com/sigp/discv5/blob/master/src/handler/mod.rs)

<a id="сканирование-исходников-зависимостей-и-манифестов"></a>

## Scanning Sources, Dependencies and Manifestations

The new local test environment GitOps and Retain are anchored with Linux/amd64 kube-apiserver and kubectl 1.37.3, etcd 3.7.4 and, for health checks, CLI Argo CD 3.6.4. The assembly container is verified by SHA-256 before installation. The original protocols of the November experiments indicate actual versions of those launches. [Preparation of tools](../conformance/gitopshealth/prepare-tool.sh) · [Cash and test environment teams](../conformance/gitopshealth/README.en.md)

When comparing the official `govulncheck -mode=binary` binaries to snapshot Go DB from 24 November 2026, etcd’s entries decreased from 40 to 4, kube-apiserver’s from 29 to 20, and kubectl’s from 19 to 10. The CLI Argo CD had the same 3 recordings in both versions. The combination of these four instruments decreased from 44 to 23 of different Go ID. `GO-2026-6114` has disappeared from etcd. kube-apiserver 1.37.3 has preserved `GO-2026-6107` for the `go.etcd.io/etcd/client/pkg/v3@v3.7.0` library. Applicability in a working cluster requires binding to the actual image and configuration of its listeners. [GO-2026-6114](https://pkg.go.dev/vuln/GO-2026-6114) · [GO-2026-6107](https://pkg.go.dev/vuln/GO-2026-6107)

~~~sh
python3 -I -B scripts/security/scan_local.py all --plan
python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01
~~~

Instead of `all`, you can choose `go`, `rust` or `k8s`. For each launch, enter a new directory under `tmp/` or outside checkout. `--plan` prints commands and missing premises. The wrapper uses already installed tools. Updating the Go and RustSec databases and obtaining the Kubescape policies may require the network. For isolated test environment, prepare dependencies and bases in advance and write down their date.

| Profile | What's running | Files. |
|---|---|---|
| `go` | `govulncheck ./...` at the root and `govulncheck -test ./...` in modules under `cmd`, `internal` and `conformance`. `vendor` and `testdata` directories are excluded. Local and periodic reports use a common list of modules. `GOWORK=off` is given for each launch. | `go-root.txt` and Module Report, including both SecureWorkload teams |
| `rust` | `cargo audit --file <путь-к-Cargo.lock> --json` for `scripts/security/testdata/spki-lab/` | `rust.json` |
| `k8s` | `kubectl kustomize` collects Argo CD settings with parent `argocd-cm`, two status rehearsal kits and a pair of Retain. Kubescape verifies them and self-manifestations from `k8s/` with a local `nsa` profile. | `manifest-inputs.json`, exact inputs to `manifests/`, build logs and source `kubescape.json` |

For Go, use the version from `go.mod` and `govulncheck@v1.9.0`, fixed to [CI](../.github/workflows/ci.yml). The Rust requires Cargo, a cargo-audit subcommand and [lock-file test environment](../scripts/security/testdata/spki-lab/Cargo.lock). Kubescape gets a clear path to manifestos, an empty kubeconfig and its own cache catalog in the report. [govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck) · [cargo-audit](https://github.com/rustsec/rustsec/tree/main/cargo-audit) · [Kubescape CLI](https://github.com/kubescape/kubescape/blob/master/docs/cli-reference.md)

For an offline run, specify three prepared catalogs. `--go-db` receives the unpacked Go base with `index/db.json`. `--rust-db` receives checkout RustSec and transmits `--no-fetch`. `--kubescape-artifacts` accepts a policy catalog prepared by the `kubescape download artifacts` team. The same paths can be set through `APRIME_GO_VULN_DB`, `APRIME_RUSTSEC_DB`, and `APRIME_KUBESCAPE_ARTIFACTS` and run the usual `all` command. When prepared dependency caches, specify `GOPROXY=off` and `CARGO_NET_OFFLINE=true` as well. Save the Go database update time, Git RustSec revision time and the checksum of the Kubescape profile used.

`summary.json` saves the command, work directory, scanner code and log names. `complete=true` means that the wrapper has handled all targets. The wrapper returns `0` when all targets have `REPORTED` status. The `1` code corresponds to `FINDINGS` for violations in the Kubescape or `NONZERO` report with a non-zero Go/Rust result with a suitable report. The `2` code takes precedence in `NOT_RUN` or `ERROR`. If the assembly of Kubescape manifestos is missed. Errors are also considered to be resource gap, discrepancy of counters and absence in the original JSON results for the combined `argocd-cm`, two Deployment Retain or their base NetworkPolicy. [Verification of local manifestos](https://kubescape.io/docs/scanning/)

The Retain package sets the limits of CPU and memory, and the basic policy selects both cues in `test-ns`. To run with access to API and database, add two name policies from replica profiles. Offline verification confirms selectors, addresses and ports in the collected objects. Network availability and adequacy of resource limits are checked on the target cluster. [Policies and parameters of Retain](../k8s/argocd/retain-pair/README.en.md#входы-целевого-стенда)

<a id="удаление-secureworkload-при-разрешённой-работе"></a>

## Removal of SecureWorkload during authorized work

test environment maps the status publisher’s responses to worker over one UID while the local Kubernetes API holds the object after DELETE. The publisher has stopped recording the status. worker managed to create the first attempt before the apparent closure of the PostgreSQL 037. After closing, the replay and request with the new ID were denied. Observation of the effect in the database remained `not_checked`. [Team, roles and criteria](../conformance/releaseadmission/README.en.md#удаление-cr-при-открытом-допуске) · [Measurements](secureworkload-retain-2026-11-26.json)

Two order of events are available for Retain tests. When the tolerance to the marker was closed, PostgreSQL rejected its fixation. When closed after the marker, the operation retained `indeterminate` and one `unused`. In both experiments, the server audit registered three GET target Deployment with 404 status and zero requests to change Deployments. [Journal teams and states](../conformance/releaseadmission/README.en.md#закрытие-допуска-до-и-после-маркера) · [Reference measurements](secureworkload-dispatch-2026-11-26.json)

In a separate experience, the reader received five 200 responses to GET of the pre-created Deployment, including after the disappearance of CR and after the appearance of CR with the new UID. All five answers contain one UID Deployment and one specification. After POST, the server audit only had readings. These measurements refer to a private kube-apiserver with etcd and zero replicas. [Methodology and limitations](../conformance/gitopshealth/README.en.md#сохранение-существующего-deployment-при-удалении-cr) · [Reference measurements](secureworkload-existing-deployment-2026-11-26.json)

<a id="если-разрешение-исполнителю-уже-выдано"></a>

### If the authorisation has already been granted

In the `--stage authorized` experiment, a marker with the `unused` event first appeared in the database. After COMMIT of the public function `consume_dispatch_use`, a separate reading showed a second `use_authorized` entry with a specific `invocation_id`. Repeat under the same certificate received `PGA01`. When `deletionTimestamp` appeared, the Go adapter was still reading the same ID. After the explicit closure of the tolerance, the second process received an error in step `Recheck`. SQL – The client waiting for the closing transaction to be completed received `23514`. [Protocol of experience](../conformance/releaseadmission/README.en.md#удаление-после-выдачи-разрешения-в-postgresql) · [Journals and identifiers](secureworkload-authorized-2026-11-26.json)

In API, four GET Deployments were recorded in the namespace test. One call to another name received 403, three calls to the target name received 404. At this point, the network contacts budget already took into account one unit, and the result field remained `not_checked`. This profile measures the status of stopping after a permit is issued. [Component checks of the customer and transport](../conformance/executor/runtime_test.go)

<a id="отмена-между-tls-и-записью-http"></a>

### Cancellation between TLS and HTTP recording

The contractor installed a mTLS connection to the private kube-apiserver. PostgreSQL has already confirmed the use of the permit. While the transport waited before the clearance check, test environment performed an explicit cancellation in one operation and kept the clearance in the control room. A reader admitted to GET of a particular name checked the condition before and after both operations. [Teams and files of each observer](../conformance/releaseadmission/README.en.md#отмена-после-установки-tls-исполнителем)

| Script and waiting | Performer's PostgreSQL session | Client and API | Result |
|---|---|---|---|
| Admission closed until HTTP recording. Creation must stop. | After the confirmed cancellation, the last read request received `23514`. Use events have survived. | The client ended with the code 1. API 0 POST and GET 404 before and after. | Refusal confirmed |
| Clearance open. Exactly one creation is expected. | The latest reading brought back `use_authorized` and ID to that challenge. | The customer received a 201. The audit saw one POST. Name reader got 200 with UID created by Deployment. | Creation confirmed |
| Repeat from the same receipt. Expected rejection | There is no new use event. | The customer returned `command already used or absent`. The additional POST is 0. | Repeat denied |

Here, Deployment has zero lines. Confirmed the creation of a facility in private API. Other observations will be required to infer starting Pod, working controller response to DELETE, or canceling after the last reading. [Time, Identifiers and hashes Journals](secureworkload-inflight-2026-11-26.json)

<a id="закрывает-ли-контроллер-статуса-допуск-после-delete"></a>

### Whether the status controller closes the admission after DELETE

In the local database, there was already an approved operation, a sealed plan and an attempt in the `proposed` state. test environment handed over this operation to publisher snapshot. The `secureworkload.Register` staff launched in a separate process with named CR access. The first GET and the successful PUT in the `/status` confirmed that the controller was working and saw the desired operation. In this profile, the publisher has Kubernetes credentials and a source of status. The right to cancel in PostgreSQL has a separate role. [Repeat commands](../conformance/releaseadmission/README.en.md#реакция-контроллера-на-удаление-cr)

| Scenario | Criterion | Observation |
|---|---|---|
| Acceptance | The publisher publishes the operation. | API has retained `Accepted` with ID operations and attempts. The UID and the 1 generation coincided with the DB binding. |
| DELETE with the operating controller | Operation closed in the measured window | The API took the DELETE with preconditions, then returned the same UID with the `deletionTimestamp` to the controller. In consecutive PostgreSQL readings over the next two seconds, the operation remained `active`, with no closing record. |
| Restart with finalizer held | The newly launched process checks the current state | The second process opened its own WATCH and read the same retractable revision. Outside the second window, the operation remained open. |
| Explicit cancellation after measurement | Independent request to DB must see closure | mTLS-session `fixture_legacy` triggered a cancellation feature for the same plan. The next reading saw `cancelled` and the name of the role. |

In the first run, seven readings per 2, 061 with after GET running process and seven for 2, 062 with after GET restarted process showed open admission. In the second run, there were six readings per 2, 069 and 2, 015 with. Strict readiness check returned 1 in both runs.

With DELETE, the local API 1.37.0 brought back the 2 generation with UID saved and specs. `observedGeneration=1` has been retained in status. Reconciliation also uses the preconditions DELETE and the exact `resourceVersion` of the two subsequent GET. The data characterizes the status controller in this profile and limited observation time. Subsequent experiences with a separate life cycle handler are described below. [Time intervals, UID and the outcome of each run](secureworkload-watched-retain-2026-11-26.json)

<a id="закрытие-допуска-при-удалении-secureworkload"></a>

## Closing the tolerance upon removal of SecureWorkload

26 November 2026 two runs with independent PostgreSQL 18.6, kube-apiserver 1.37.0 and etcd 3.7.0 tested the local path from DELETE to close tolerance. test environment ran a status publisher, a standalone `aprime-secureworkload-retain` command, and a deletion with preconditions UID and resourceVersion. Each process addressed the same held CR. The Kubernetes reader had `get/list/watch` rights to one name. Its separate SQL LOGIN was tied to a single plan. The working container used the `none` network. [Configuration and teams](../conformance/releaseadmission/README.en.md#автоматическое-закрытие-допуска-retain)

| Scenario | Expected result | What's registered | Result |
|---|---|---|---|
| Active CR | Up to DELETE clearance open | The publisher recorded `Accepted`. The reader received an active UID. PostgreSQL reveals `active`, 0 version, empty shutdown | Both runs passed. |
| Removal | The operation of the adopted UID is closed | API brought back the UID reader with `deletionTimestamp` and the 2 generation. In the database appeared receipt `fixture_retain` with the same resourceVersion. From GET response to closing time, 9, 920 and 9, 326 ms passed | Strictly check 0 in both runs |
| Restart and parallel replays | Preserve the first record and its authorship | The second process read the UID held again. His stdout and four parallel SQL responses in each run contained `already_closed`. One receipt in DB, version of operation 1 | Both runs passed. |
| Other plan, storage or facility | BD rejects request | Alien plan and storage gave SQLSTATE 42501. Another UID, the API group, a smaller generation and missing removal mark gave 23514. A subsequent reading before DELETE showed open tolerance | All six checks passed. |
| Publisher status only, then manual cancellation | The original closure retains the author. | There were seven `active` readings in both windows. After cancellation from `fixture_legacy`, the typed SQL call returned `closed_elsewhere`, the original author and time. receipt handler in the table 038 - 0 | 0 Observations Collection, 1 Strict Expectation Readiness |

In the two final launches, the interval from DELETE registration by the API server to the time of the first closing record on the primary database was 13, 140 and 13, 091 ms. Both hours worked on the same Linux host. These are measurements of two specific launches. For the starting point for the numbers 9, 920 and 9, 326 ms, the end of the GET process Retain is taken. Each of the eleven corrupted record control copies is rejected with a 2 code in each run. [UID, times, roles, codes and SHA-256 primary files](secureworkload-lifecycle-retain-2026-11-26.json)

The finalizer test kept the CR available for replay GET. If CR has disappeared, the handler completes the reading in 404. In the following experience, the owner of the finalizer product and its withdrawal conditions are verified for a separately registered UID. In these experiments, Attempt retained `proposed/not_committed`. HTTP dispatch, Pod operation, prune Argo CD and Kubernetes garbage collection are beyond the measurement. [Experience with sending HTTP](#отмена-между-tls-и-записью-http)

<a id="воспроизводимость"></a>

## Reproducibility

~~~sh
python3 -I -B scripts/security/test_security_tools.py
~~~

The tests run the observer with local processes and compare synthetic consensus at two fixed times. Fake executable files are used to check scanner wrappers. They confirm the selection of targets, processing exit codes and recording reports. The source of the findings on the project is the own reports of installed scanners.

[w1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L1
[w2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L2
[w3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L3
[w4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L4
[c1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L5
[c2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L6
[c3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L7
[c4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L8
[a1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L9
[a2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L10
[a3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L11
[a4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L12
[a5]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L13
[a6]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L14
[b5]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L19
[b6]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L20
[fresh]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L21
[expired]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L22
[demo]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L23
[oldlab]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L24

<a id="финализатор-secureworkload"></a>

## finalizer SecureWorkload

27 November 2026 Moscow time profile checked `aprime-secureworkload-retain/v2` on Linux. Each line is obtained on a separate Kubernetes API 1.37.0, etcd 3.7.0 and PostgreSQL 18.6. The client has two mTLS connections with local services and different credentials. The assembly used Go 1.26.11. The PATCH counter below refers to the Retain process. Two separate dry-runs from validation users in each experience received 422 from the field ownership policy. [UID, UTC and SHA-256 timelines](secureworkload-finalizer-2026-11-27.json)

| Scenario | Expected result | Event on Kubernetes API | Observation on primary OBD | Outcome |
|---|---|---|---|---|
| v1, removal prior to retention | Reproduce the removal pass | Named GET 200, DELETE, GET 404. PATCH records from the 0 process | Before and after deleting `active`, receipt closing operation is missing | Original defect reproduced |
| v2, the only finalizer | Securely complete Retain, then confirm the disappearance of CR | 3 GET 200, 1 GET 404 and 2 successful PATCH. First installed, then removed your own key. | `pinned → releasing → released`, Operation `cancelled`. From the beginning of DELETE to confirmation in database 32, 806 ms | Passed. |
| v2, three process stops | Recover at the boundaries of PATCH and database records | 4 different PID, 21 GET 200, 1 successful addition, 5 responses 403 with revoked right PATCH, 1 successful revocation. The independent finalizer has survived. | After adding `pinning` was saved, after deleting the key - `releasing`. The fourth process was confirmed by `released`. The time and author of the first closing are the same in three consecutive snapshot | Passed. |
| v2, UID Disappeared Before Launch | Close the initial plan for actual absence | 2 GET 404, 0 PATCH | Cause of `not_found`, then `released` | Passed. |
| v2, one name, another UID | Preserve the new facility | 2 GET 200 brought back the new UID, 0 PATCH | For the original plan `other_uid`, then `released` | Passed. |
| v2, a shipment marker | Refuse to reserve prior to key installation and hold CR at uncertain outcome | 3 GET 200, 1 PATCH additions, 0 withdrawals. GET after DELETE returns its key | The signature covered the exact bytes of `deploymentTemplate`. Prior to `pinned`, the reserve received `23514`, after installing the key, the reserve and marker passed. `executing/may_have_been_sent`, `indeterminate`, and `blocked` remain. | Passed. |
| v2, linking the previous operation | Hold CR even if you try zero new plans | 3 GET 200, 1 PATCH add-ons, 0 pulls | The same resource’s binding remains `active` with the previous UUID. Current plan closed, phase `blocked` | Passed. |

In each experience, the Deployment independent reader received 404 twice, and API magazine recorded 0 entries in Deployment. For the case of the binding, a history of the previous operation in PostgreSQL has been prepared in advance. Its fixture receipt about signature verification serves as an input for the existing database constraints. This experience measures Retain's response to such a record. In each of the six v2 mTLS launches, a call with another storage, plan or API group was given a SQLSTATE 42501, and a replacement of a registered UID was given a 23514. The auditor also found a 31 change in the control copies of the logs. [Scripts and playback commands](../conformance/releaseadmission/README.en.md#финализатор-retain-v2)

The database decides to withdraw in a separate transaction up to PATCH. The controller applies PATCH to the UID and resourceVersion conditions from its fresh GET. After the server responds, it reads the object again. When the last finalizer is removed, Kubernetes can return the previous resourceVersion in PATCH's response. In this case, the confirmation of deletion is the following GET 404. In the experiment with holding someone else's key, the confirmation was GET of the same UID with another component’s finalizer stored. [Algorithm and authority](../sql/operationstore/README.en.md#039-финализатор-для-зарегистрированного-uid)

In this series, each run covered one registered UID and one plan. The behavior of the two replicas, independent post-sending observation, and response to end-of-binding are tested in the next local series.

<a id="две-реплики-retain"></a>

## Two Retain replicas

The two Retain v2 processes worked with one UID and one plan on the local Kubernetes API 1.37.0, etcd 3.7.0 and PostgreSQL 18.6. API audit distinguishes processes by client certificates. For DB, both replicas have one registered login. The state of the operation was measured on the primary database. another component’s finalizer `fixture.example.test/independent` was installed when the facility was created.

| Property | Scenario and criterion | Observation |
|---|---|---|
| Availability of processing | After the regular stop of the first replica, the remaining one must complete the processing of the plan. | During the second replica, the primary database recorded a closure. By the time the first replica returned, the phase was already `released`. |
| Integrity of state | No more than one closure is expected in DB. another component’s finalizer must be maintained. | In each of the `pair` and `failover` experiments, one closing line and one receipt Retain were found for the plan. Kubernetes returned the previous UID with another component’s finalizer. |
| Recovery | The restarted process must confirm the saved solution. | In both scenarios, the new process read the same object and reported to `released`. The version of the operation before and after the restart is `1`. |

The results relate to verified launches. They confirm the availability of processing the plan at the observed normal stop replica. Application availability and the upper limit of recovery time require separate measurements. [Identifiers, UTC time and journal checksums](secureworkload-retain-recovery-2026-11-27.json)

<a id="время-закрытия-плана-и-возврата-реплики"></a>

### Time to close the plan and return the line

27 In November, five saved runs were re-disassembled with different UID and plans. Two are in the published series above, three more survived during its preparation. In each run, the primary database contained one closing record and one receipt, and the returned replica read an object with the same UID and another component’s finalizer. All participants in the run used a clock from one local Linux host.

| Condition at removal | Runs. | Reception DELETE → recording the closure in DB, MS | Reception DELETE → mark `released` in the database, MS | Replica Launch → First completed GET final object, MS | Replica launch → `recovered` control measurement, MS |
|---|---:|---:|---:|---:|---:|
| Both lines work. | 3 | 12,6–19,1 | 28,2–43,5 | 213,9–220,4 | 340,9–434,0 |
| One line is stopped properly. | 2 | 12,9–15,3 | 29,0–34,1 | 213,7–217,3 | 363,5–379,5 |

The table shows the minimum and maximum observations rounded to 0, 1 ms. Before subtracting, time is reduced to whole microseconds by discarding a smaller fraction. The `requestReceivedTimestamp` DELETE query mark in the Kubernetes audit was taken for the start of processing. In PostgreSQL, the `requested_at` fields and `released_at` state strings of Retain are filled inside transactions. In two runs with a stop from the registered completion of the first process to `requested_at` passed 18, 2 and 21, 3 ms. This interval includes the time before DELETE is received.

test environment marks the launch immediately before the process starts. The end of GET is the `ResponseComplete` event in the API audit for the final UID and the object version. In these five runs, the `released` process record contained the solution and identifiers. The subsequent control measurement of `recovered` on the primary database gives an upper limit to the time of its production. The time before this measurement includes waiting for test environment. To assess application downtime, node loss and guaranteed data recovery time is not enough. [UTC reference marks and intervals of each run](secureworkload-retain-times-2026-11-27.json) · [Recalculation journals](../conformance/releaseadmission/testdata/retain-times-2026-11-27.zip)

<a id="когда-вернувшаяся-реплика-сообщила-released"></a>

### When the returned line reported `released`

In four new local runs, test environment received the first full line of `released` via 220, 773 through 223, and 329 ms after launching the returned replica. Prior to the subsequent test reading of the primary database, 104, 091 – 187, 140 ms. Each run featured a new UID SecureWorkload and a new plan. In two `pair` runs, both replicas worked during the removal, in two `failover` the processing was completed by the remaining replica.

| Scenario | From launch to completion of GET, MS | From launch to `released`, MS | From obtaining `released` to measuring OBD, ms | Closing line / receipt Retain |
|---|---:|---:|---:|---:|
| `pair-1` | 214,011 | 223,062 | 187,140 | 1 / 1 |
| `failover-1` | 213,413 | 222,591 | 137,753 | 1 / 1 |
| `pair-2` | 212,100 | 220,773 | 104,091 | 1 / 1 |
| `failover-2` | 214,646 | 223,329 | 109,230 | 1 / 1 |

The Kubernetes audit records the completion of the GET name. The observer stdout notes the time of receipt of the first line along with the translation of the line, compares PID, plan, operation and SHA-256 lines. On the primary database, one closing line and one stored receipt per plan are measured. After the replica was returned, the version of the operation remained equal to `1`. API brought back the same UID with finalizer `fixture.example.test/independent`. All tags are from the same system clock, and microseconds are stored in the report. To assess the availability of the application and the recovery time limit in the cluster, data is not enough. [UTC, UID and Plan IDs](secureworkload-retain-stdout-2026-11-27.json) · [Source journals](../conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip)

SHA-256 Magazine Archives – `0e3608cfd645e2763fd83ce61aa053e26287e3b6672a27c3428189869fc264cc`.

<a id="соединения-retain-с-postgresql"></a>

### Retain connections to PostgreSQL

27 November 2026 four consecutive local runs with PostgreSQL 18.6 и kube-apiserver 1.37.0. Each involved two standard `watch` teams, one facility and one plan. In `failover`, the first replica stopped until the object was removed. After the plan was closed, it was relaunched. Both processes used a single DB login. Kubernetes’s independent audit count used the certificate and lifetime of each process. [Conditions and teams](../conformance/releaseadmission/README.en.md#соединения-retain-с-postgresql)

| A run. | Sessions mTLS | SQL Execute/Increase of the counter function | Solutions in stdout | Sessions/s in the OBD window | Preparation for the p50/p95 session, MS | Performing SQL p50/p95, ms |
|---|---:|---:|---:|---:|---:|---:|
| `pair-a` | 8 | 8 / 8 | 7 | 2,623 | 5,916 / 7,154 | 7,864 / 19,862 |
| `pair-b` | 8 | 8 / 8 | 7 | 2,784 | 3,674 / 4,505 | 4,111 / 10,014 |
| `failover-a` | 6 | 6 / 6 | 6 | 2,161 | 3,806 / 4,441 | 4,052 / 8,703 |
| `failover-b` | 6 | 6 / 6 | 6 | 2,121 | 3,693 / 4,136 | 3,738 / 8,980 |

In all 28 sessions recorded, the server executed one finalizer call each. In each run, PostgreSQL recorded one close and one receipt Retain, while Kubernetes returned the original UID with the finalizer of the other component. After the restart, the first full line of `released` came via 221, 571 – 223, 138 ms. When a full session was removed from the copy of the journal, a comparison with `pg_stat_user_functions` revealed an omission even if there were enough decisions in the stdout.

The server metric of preparation covers the interval from accepting the connection to the backend readiness for the first request. The frequency is calculated from the window between the database labels and includes test environment expectations. Because of the sample size, the p95 and p99 of each run is equal to its maximum. Full time reconcile, queue depth, PostgreSQL saturation and application availability under load remain unchanged. The SHA-256 archive is `f6e0baf50c8eb7e4d5bee760f78b35b7b87035f596ea295b7d2164c8d05419e1`. [Archive of initial observations](../conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip) · [Definitions of PostgreSQL metrics](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-CONNECTIONS)

<a id="очередь-retain-и-общая-база"></a>

### Retain queue and common base

27 November 2026 conducted four consecutive Docker experiences on Linux/amd64 with Go 1.26.11, controller-runtime 0.25.3, kube-apiserver 1.37.0, etcd 3.7.0 and PostgreSQL 18.6. Each run received its own API and DB. Within the run, all the replicas addressed the same API and DB. For every UID and plan, there were two Retain processes. Each process observed one name and processed a queue for that object. The test assembly calls the `watch` standard input of the v2 profile and, after stopping, stores the sums and numbers of observations from the process metric register. [Measurement point in the client](../cmd/aprime-secureworkload-retain/queue_envtest_test.go)

| A run. | Objects/processes | Adopted revisions to annotations | Quest selections / SQL Execute | Average in the ready line, MS. | Average on Reconciliation, MS | Average in function PostgreSQL, ms | Closes / receipt / saved another component’s finalizer |
|---|---:|---:|---:|---:|---:|---:|---:|
| `one-a` | 1 / 2 | 8 | 12 / 12 | 36,584 | 12,484 | 4,860 | 1 / 1 / 1 |
| `one-b` | 1 / 2 | 8 | 12 / 12 | 37,213 | 14,748 | 5,579 | 1 / 1 / 1 |
| `two-a` | 2 / 4 | 16 | 40 / 40 | 22,252 | 12,295 | 4,836 | 2 / 2 / 2 |
| `two-b` | 2 / 4 | 16 | 40 / 40 | 22,218 | 12,010 | 4,677 | 2 / 2 / 2 |

**Client.** The queue time is counted from the moment the key is ready for processing until it is removed. The reconcile time covers the call of the handler. For each of the two averages, the sum of the durations of all replicas is divided by the corresponding number of observations. The window includes start-up, annotation changes, deletion and processing to stop. Changes to a single key can be combined. In a series with two objects, the annotations were alternated between them. Comparison of these averages does not establish the dependence of waiting time on the number of objects.

**PostgreSQL.** For each plan, the initial state was `active` with zero closures and receipt, the final state was `cancelled` with a phase of `released`, one close and one receipt. The server recorded 104 completed Execute functions finalizer. In each window, the number of Execute rows coincided with the independent increment of `pg_stat_user_functions.calls`. The function time is calculated from the increase of `total_time`. Connection, TLS and SQL preparation are outside this range. The stdout clients registered 92 solutions. [Verification of reference meters](../conformance/releaseadmission/retain_queue_evidence.py)

**Kubernetes API.** For each UID named GET immediately before DELETE returned both finalizer, the last value of the annotation and `generation=1`. After `released` solved both replicas, the final GET returned the original UID and specification, `deletionTimestamp`, `generation=2` and the only finalizer `fixture.example.test/independent`. In the first trial run, test environment erroneously required `generation=1` after DELETE. The table includes four new runs with observation on both sides of DELETE. [Scenario and reading points API](../internal/aprime/adapters/secureworkload/retain_queue_envtest_test.go)

The data is insufficient to estimate the bandwidth limit, peak queue depth, size of the connection pool or availability of the application on the target cluster. For recalculation published events, identifiers and histogram amounts for each replica. The SHA-256 archive is `3d83fcb944f78af5b2e33fb0890f62526e3e5d7a7132ff509cc2a58c8a8242c7`. [Reference measurements](../conformance/releaseadmission/testdata/retain-queues-2026-11-27.zip) · [Local test environment commands](../conformance/releaseadmission/README.en.md#нагрузка-на-несколько-объектов-retain)

<a id="прикладные-get-во-время-восстановления-retain"></a>

### Application GET during Retain recovery

In the local experience 4 In December, a client sent three GET single-handedly HTTP-service prior to receipt DELETE registered UID between DELETE first receipt `released` the return of the remark, and then after receiving this receipt. The client required HTTP 200, a pre-known body and completion in one second. The service processor independently recorded the query identifier and the result. Time stamps are obtained on a single Linux kernel.

| Monitoring | Successful GET before/during/after | Observation of the second GET during recovery |
|---|---|---|
| `healthy` | 3/3 · 3/3 · 3/3 | The client received the expected body. |
| `one-503` | 3/3 · 2/3 · 3/3 | Both sides recorded HTTP 503. |
| `one-wrong-body` | 3/3 · 2/3 · 3/3 | Both sides recorded HTTP 200. The fingerprint of the resulting body was different from the given one. |
| `one-timeout` | 3/3 · 2/3 · 3/3 | The handler took GET and saw the cancellation. The customer has registered timeout. |

The next GET went to the same address. Removing one line from a client log copy left the success rate of the respective window uncertain. These results test the counting method in a one-time test environment. The availability of a deployed application under load requires its own traffic and logs. [Measurement commands and format](../conformance/releaseadmission/README.en.md#запросы-приложения-во-время-восстановления) · [Four run logs](../conformance/releaseadmission/testdata/retain-application-2026-12-04.zip)

<a id="восстановление-с-привязкой-и-наблюдение-witness"></a>

### Retirement and observation of Witness

| Scenario | Source of surveillance | Measured result |
|---|---|---|
| Existing binding of another operation | Primary database, Retain and GET audit | At `active`, Retain held the object. After changing this binding to `retired`, he moved to `released` and kept another component’s finalizer. The change served as the owner of the `pipeline_owner` table in the test environment `postgres` session. |
| API accepted the recording | Executor, separately registered Witness and vetting process | One POST received a `201`. Witness performed one GET with a `200` response. The UID and Deployment version matched the response to POST. signature verification passed, field assessment – `fields_match`, instance status – `unbound`. |
| API denied recording | Same participants and named route | The only POST received the `403`. Witness performed one GET with a `404` response. signature verification passed, evaluation - `currently_absent`. |

In Witness experiments, the original Deployment had zero requested replicas in the template. Saved bytes of API response, Witness key, query identifier, observation area and binding to the original plan were checked. In both experiments, the assessment of the history of the effect remained `unknown`, the operation - `indeterminate`, finalizer Retain and the second owner survived. From the results, it is possible to establish the presence and contents of the object at the time of GET. Authorization of the external binding owner, final decision on the history of attempts and execution of Pod remain outside these dimensions. [Reproduction commands](../conformance/releaseadmission/README.en.md#проверки-восстановления-retain)
