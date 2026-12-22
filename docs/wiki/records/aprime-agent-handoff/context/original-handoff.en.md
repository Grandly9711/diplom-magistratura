# A′. Sources, Threat Modeling and Review Task

<details>
<summary>In other languages</summary>

[Русский](original-handoff.ru.md) · **English** · [简体中文](original-handoff.zh-CN.md)

</details>

<a id="a-исходники-моделирование-угроз-и-задание-на-ревью"></a>



snapshot by 19 November 2026. Programme revision — `d15004d3c2e0077ca194351bf67e151c239f0911`. The task of the recipient is to check how the supervisor’s comments on the network intermediary, signed data and journaling are taken into account, and to prepare a letter in Russian. Each output requires a version, verification conditions and an observable result.



<a id="как-передать-и-открыть-проект"></a>

## How to Transfer and Open a Project



It is enough to attach one file `aprime-d15004d3.zip`. Once unpacked, the agent’s working directory should be `aprime-d15004d3/`. It contains this document, all 1 108 files from the Git tree of the specified revision, review materials, test excerpts and six Go modules for assembly without a network. The checksum of the archive lies next to it in `SHA256SUMS`. If both files are transferred, the recipient can execute `sha256sum -c SHA256SUMS` in the archived directory.



About the 10 GB of the original working directory falls on `tmp/`. Specific reports and recorded dependencies are selected from it. `.git` history, backup-complete workbases, collected programs and container images are not included. The reference `origin/main` in the original local copy pointed to `a0083166`, five commits before the transmitted version.



The owner allowed the work only inside the project catalog. When this boundary is transmitted, the unpacked root becomes. Historical paths in old reports indicate the location of previous launches. For the current job, use the relative links below and create work files inside the root.



This message can be transmitted along with the archive.



> Work only inside the unpacked project. Read `handoff/HANDOFF-AGENT-2026-11-19.md`, check the three findings of the review with the code and prepare a letter to the supervisor. For each comment, indicate what has changed, by what trial it has been confirmed and what remains to be verified. For each result, indicate the revision and the type of test environment.



<a id="что-проверяет-a"></a>

## What's testing A′



A′ is a prototype for DSTU’s master’s work on the verification of deployments in Kubernetes. For the authorized operation, a cluster, namespace, Deployment, container and digest image are fixed. API `201 Created` responds to the request. To confirm the observed state, a separate component reads Kubernetes with its authority and signs the result. When a response is lost, the system retains uncertainty and requires reconciliation before deciding to repeat. [Review](../../../../../README.en.md) · [Architectural solutions](../../../../../handoff/ADR.en.md) · [Context and definitions](../../handoff/AGENT-CONTEXT.en.md)



| Plot. | What the program does and where to check it out |

|---|---|

| Admission | `aprime-release-check` verifies the signed release permit. Admission links it to the query and purpose. The Guard decides on a precise plan and a limited timeframe. [Verification of release](../../../../../conformance/releaseauth) · [Admission](../../../../../conformance/releaseadmission/README.en.md) |

| Sending. | `Operation` stands for logical query, `Effect` stands for planned change, and `Attempt` stands for individual attempt. Executor v2 fixes the marker and consumes the resolution before accessing Kubernetes. For protected, Create `aprime-dispatch-proxy` also registers the resolution in an independent journal, which is stored when restoring the main database. [Executor](../../../../../cmd/aprime-executor-v2/main.go) · [Permits journal](../../../../../sql/dispatchfence/README.en.md) |

| Independent monitoring | `aprime-pod-witness` uses its own credentials to read. The witness associates the result with the request and attempt and signs it Ed25519. The authenticity of the reading depends on the authenticity of the source and the preservation of the witness key. [Witness](../../../../../cmd/aprime-pod-witness/main.go) · [Monitoring protocol](../../../../../conformance/podobservation/README.en.md) |

| Signature of the result | After checking the certificate, the program records the exact bytes of the final message. A separate signatory via KMS creates a signature ECDSA P-256. The consumer compares the signed data with independently set expectations. For the Running Pod profile studied, the result means that the fields matched at the time of observation. The history of the change remains `unknown`, the object's affiliation is `unbound`. [Outcome for Pod](../../../../../conformance/podoutcome/README.en.md) · [Contract of signatures](../../handoff/ADR-2026-09-29-ATTESTATION-INTEROP.en.md) |

| Trust Check and revocation | The offline consumer evaluates the proof at a clearly predetermined point in `AsOf`. To evaluate current trust, an individual consumer checks the current state of the keys and the independently stored lower bound of the version. Publisher publishes revocation, relay queues delivery, `run-next` handler updates the recipient's checkpoint. [Verification regimes](../../../../../conformance/podoutcomeverify/README.en.md) · [Delivery revocation](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md) |



The entry points are in `cmd/`, the application logic and adapters are in `internal/aprime/`, the SQL is in `sql/`, the tests are in `conformance/`. `k8s/` describes an isolated assembly of Jenkins and a separate observer. Full integration with Argo CD via `SecureWorkload`, two failover replicas trials and a Recovery-trained Advisor comparative experiment remain separate stages of the diploma. [Packet boundaries](../../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · [GitOps and scaling](../../handoff/ADR-2026-09-29-GITOPS-SCALE.en.md) · [Status of implementation](../../handoff/PROJECT-STATUS-2026-11-11.en.md)



<a id="как-моделировали-атаки-и-отказы"></a>

## How to Model Attacks and Denials



The model from 22 October describes the intruder through his access. For example, a network intermediary may replace a node, and a compromised database role may attempt to record the result for someone else’s operation. STRIDE was used to classify threats in the subsequent analysis. The mediation technique was compared with MITRE ATT & CK T1557 during the preparation of the report. The materials do not reproduce the campaign of a specific APT-group. The A1-A15 program is accepted as a list of scenarios, a single through run throughout the list has the status of `NOT RUN`. [Model of threats](../../handoff/THREAT-MODEL-2026-10-22.en.md) · Test history and methodologies (local run file `tmp/agent-handoff-2026-11-19/context/supervisor-report-2026-11-11.md`)



The test set a valid query and changed one condition separately. We checked the response of the program, and the consequence beyond the checked boundary - whether the HTTP query reached, whether the database strings changed, whether a second Create appeared. For a portion of the sets in a separate copy, one security check was relaxed and checked that the test detected exactly this change. Below are the results of individual launches. Log numbers refer to the `logs/` directory inside applications with primary results (local run file `tmp/review-supervisor-2026-11-19/aprime-evidence-2026-11-11.zip`).



| Scenario | How they checked and what they observed |

|---|---|

| Substitution of the server, including with trusted certificate authority | The Go test raised a local HTTPS server with test certificates. Separately, the incorrect certificate authority, server name and fingerprint of its public key (SPKI) were given. In all three cases, the client returned an error, the counter. HTTP The requests on the server remain zero. With a separate rotation of certificates in Docker, four database clients connected with new data on TLS 1.3, HTTPS service responded with the code 200, all five previous customers were refused. Logs 01 - 02. [Failure test to HTTP](../../../../../conformance/observation/runtime_test.go#L127) |

| Substitution of signed bytes, message type or purpose | Python independently formed bytes for the signature of DSSE, OpenSSL created the reference Ed25519 signature, assembled Go CLI verified the signature and expected digest. Four positive examples and eight expected failures passed. Five intentional loosenings of protection were found. For the parser, a 15-second Go fuzz run is saved separately. In the tests of release permission, a cryptographically correct document with someone else’s purpose or request was also checked. Logs 03, 03a, 04. [The DSSE method](../../../../../conformance/dsse/README.en.md) · [Permit verification](../../../../../conformance/releaseauth/check.py) |

| Emerging the BD role for authority | In a one-time PostgreSQL, two separate logins worked with different areas. Before correction, recording of the result of the check in another area was allowed. After the migration of 023, 6 allowed actions and 35 expected failures were recorded. For a selected call to another area, the server returned SQLSTATE `42501`. Logs 05 and 05a. [Migration of rights](../../../../../sql/operationstore/023_scoped_signature_checks.sql) |

| False certificate and re-sending | On the local Kubernetes - test environment kind with Cilium, the signature was checked by someone else's key, the repeat of a one-time request and the revocation key. In the kube-apiserver audit, 2’s successful Create and 40’s GET/List from a separate Witness subject are visible over the entire observation scenario. In the independent experience of Executor replay, the re-call did not add a request to API and did not spend the budget again. Logs 06 - 07. [Observer tests](../../../../../conformance/podobservation/README.en.md) · [Executor tests](../../../../../conformance/executorkind/README.en.md) |

| Loss of confirmation, log failure and recovery | Python scripts managed one-time PostgreSQL and independent SQL sessions. When the log entry error, the attempt remained in `proposed`, a version of 0, with one original line remaining in the journal. In another experiment, the proxy recorded two COMMIT servers with lost answers, and the result was set by independent reading. In a separate Docker experience after `pg_restore`, an independent journal blocked the replay, the Create counter for this query retained the value of 1. Logs 08 - 10. [Journal Attempt](../../../../../sql/operationstore/README.en.md) · [Recovery experience](../../handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.en.md) |

| Gateway failure and key swapping on route Tor or I2P | The Go tests used local simulators SOCKS5 and I2P SAM, `net.Pipe` or loopback connections, and test certificates. In the Tor delivery test, when a gateway fails or SPKI mismatches, there was no direct connection or local DNS request bypassing the gateway. `systemd-socket-proxyd` was used for some TCP redirect tests. For public routes, both through-reception records have `NOT RUN` status. Measurements of anonymity and leaks on the real network can not be obtained from this data. [Delivery test Tor](../../../../../conformance/podobservation/tor_delivery_test.go) · [I2P adapter test](../../../../../internal/aprime/adapters/i2proute/route_test.go) · [Status Tor](../../handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.en.md) · [Status I2P](../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.en.md) |



Separately, the authors used TLA+ and the TLC model tester. In eight final configurations, 27 invariants of tolerance for sending were tested. For 23, the weakened variants were looking for a counterexample to a pre-named invariant. The field of output is limited by the states of the model. The compliance of the entire implementation of Go and SQL with the formal model remains unproven. [Model, Tools and Boundaries of Verification](../../../../../formal/dispatchgate/README.en.md)



<a id="что-изменилось-по-замечаниям-руководителя"></a>

## What has changed in response to the supervisor’s comments



For comparison, a report from the 11 November, revision `cc1d549a67e7dbf949b877d28f76555caeb90d15`. Prior to the current snapshot, 88 commits have been deposited. Included are the requirements of 10 November and a copy of the report from 11 In November, with references to the set. A verbatim letter from the head among the available materials is absent. Analysis of claims (local run file `tmp/agent-handoff-2026-11-19/context/requirements-2026-11-10.md`) · Report from 11 November (local run file `tmp/agent-handoff-2026-11-19/context/supervisor-report-2026-11-11.md`) · 88 Commites (local run file `tmp/agent-handoff-2026-11-19/context/commits-since-report.txt`) · Changes to the last five commissions (local run file `tmp/agent-handoff-2026-11-19/context/recent.diff`)



| Observation | What's already worked for 11 November | What came later and what remains to be checked |

|---|---|---|

| Network mediator and Witness independence | The direct profile checked the chain, name and key of the TLS server. Executor and Witness used separate identities. | The Tor paths for Create, reading Witness and delivering revocation information are added, as well as the I2P demo adapter. The 032-035 migrations complement the registration of these pathways. Real end-to-end acceptance, TLS failure link to sustained suspension of subsequent K24 operations and SCRAM-SHA-256-PLUS requirement for PostgreSQL are open. The current DB profile uses certificates. [Transportation implementation](../../handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md) · [Suspension authority](../../../../../sql/dispatchgate/README-SUSPENDER.en.md) |

| Payload substitution and the role of HMAC | Witness signed DSSE type, lengths and exact bytes with Ed25519. The verifier processed the same bytes and checked the context of the attempt. A general secret is not required for verification. | The local route delivery test checks the same signed result before and after receiving the revocation key. After revocation, the result is rejected. Universal JSON canonization over RFC 8785 and full fuzzing parser coverage remain open. [Delivery Check and revocation](../../../../../conformance/podobservation/tor_delivery_test.go) · [General verification scenario](../../../../../conformance/podobservation/i2p_delivery_test.go) |

| Completeness of the journal | The Attempt transition and record were made in a single PostgreSQL transaction. This was tested with rollback and with an artificial recording error. | For protected Create, an independent permission log has been added, which is taken into account when restoring. For the overall audit, the end-to-end correlation of application events, PostgreSQL and Kubernetes, external checkpoint history and administrative actions accounting remain. [Protecting recovery](../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md) · [Boundaries of general audit](../../handoff/THREAT-MODEL-2026-10-22.en.md) |



<a id="что-поручить-следующему-агенту"></a>

## What to Assign to the Next Agent



1\. Check the three findings of the review on the submitted revision. For each, give space in the code, influence on the user, the result of the check and the correction criterion. For the review itself, reading and local tests are enough. Detailed report (local run file `tmp/review-supervisor-2026-11-19/review.md`) · Withdrawal of additional tests (local run file `tmp/review-supervisor-2026-11-19/review-tests.log`)

2\. For each of the three comments, indicate separately the previous defense, subsequent revision, confirming experience and an open paragraph. In the test table, sign where the live component was launched, where the simulation was used, and where only the specification is available.

3\. Prepare a short letter in the first person. Transmit the changes, two or three observed results and the remaining stages to the manager. Include a link to the application with logs. Original draft of the letter (local run file `tmp/review-supervisor-2026-11-19/letter.txt`)



| Finding at `d15004d3` | Criteria for verification |

|---|---|

| R1, priority P2. Empty address SOCKS is accepted when you upload the Tor profile. The handler manages to pick up the task, after which it requires manual attention. | An incorrect route must be rejected before taking the task. The task remains in the queue, the receiver's version is saved. [Configuration check](../../../../../internal/aprime/bootstrap/truststatedelivery/pod.go#L50) · [Procedures of operations](../../../../../internal/aprime/application/deliveryjob/service.go#L107) |

| R2, P3. Downloader creates Tor client with expired or not yet valid reader certificate | With a valid certificate, the creation of the client must pass. Both deadline errors must be detected before connecting to the gateway. The mTLS server check is already in place. The practical consequence is a late diagnosis in the client. [Downloading the certificate](../../../../../internal/aprime/bootstrap/truststatedelivery/tor.go#L41) |

| R3, P3. Main README indicates the last migration of 031 | The tree contains 001 – 035. The instructions should indicate the current range. The use of the chain in a working database requires separate confirmation on the claimed version. [Main README](../../../../../README.en.md#L24) · [Migrations](../../../../../sql/operationstore) |



<a id="локальная-проверка-из-архива"></a>

## Local background check from the archives



From the root of the unpacked project on Linux with Go installed version no lower than 1.26 and Python 3, you can collect commands and check the signature package. The settings below direct dependencies, temporary files, and results inside the project. `.agent-offline/proxy/` contains the originals of six modules required for assembly, and seven additional `go.mod` files that Go needs to verify the dependency graph. The contents are verified with `go.sum`.



```sh

root=$(pwd -P)

mkdir -p "$root/.agent-work/tmp" "$root/.agent-work/bin"

export TMPDIR="$root/.agent-work/tmp" GOTMPDIR="$root/.agent-work/tmp"

export GOPATH="$root/.agent-work/gopath" GOMODCACHE="$root/.agent-work/mod"

export GOCACHE="$root/.agent-work/build" XDG_CONFIG_HOME="$root/.agent-work/config"

export XDG_CACHE_HOME="$root/.agent-work/cache" GOTELEMETRY=off

export GOENV=off GOTOOLCHAIN=local GOWORK=off GOFLAGS=

export GOSUMDB=off GONOPROXY=none GOPRIVATE= GOAUTH=off GOVCS='\*:off'

GOPROXY=$(python3 -I -B -c 'from pathlib import Path; print((Path.cwd() / ".agent-offline/proxy").as_uri())')

export GOPROXY

go build -buildvcs=false -mod=readonly -o "$root/.agent-work/bin/" ./cmd/...

go mod verify

go test -buildvcs=false -mod=readonly -count=1 ./internal/aprime/adapters/dsse

```



A previous review on `d15004d3` recorded the success of 13's phases of regular validation and 2's 597 PASS events for tests and subtests in 50's Go packages. Two additional revision tests on the original version ended with 1 and confirmed R1 and R2. The R2 test used temporary certificates and tested the design of a client without a connection. The Kubernetes and SQL audits in the table above refer to historical launches on revisions from the `ORIGINS.json` app. Status check report (local run file `tmp/review-supervisor-2026-11-19/checks.json`) · Audit checks and their conditions (local run file `tmp/review-supervisor-2026-11-19/review.md`)



Full `scripts/check-aprime.py` refers to the historical revision of `45512a8` and specifies absolute cache catalogs in the `/tmp` system. Within the transferred archive and owner limitations, the commands above are suitable for checking the current source. The history of the initial tests can be studied by the included excerpts, audits and catalog reports. [Status check code](../../../../../scripts/check-aprime.py#L69) · [Catalogue of Historical Evidence](../../../../../handoff/ARCHIVE.en.md)

[Source document](../../../../../aprime-agent-handoff/context/original-handoff.md)
