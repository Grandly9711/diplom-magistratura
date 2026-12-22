# NeGNU SHUE – Local test environment commands and protocols

<details>
<summary>In other languages</summary>

[Русский](RUNBOOK.ru.md) · **English** · [简体中文](RUNBOOK.zh-CN.md)

</details>

<a id="a--команды-и-протоколы-локальных-стендов"></a>

[Review of the system](README.en.md) · [Handbook of Essences](docs/wiki/entities.en.md) · [Diagrams and algorithms](docs/wiki/workflows.en.md)

Here are detailed commands and descriptions of experiments from the former README. To reproduce, check the profile, revision and inputs with the corresponding test environment report. You can start getting acquainted with the current modules with [mapping](README.en.md#modules).

**SHUE** stands for Service Hosting and Unified Execution.

**The primary profile uses Kubernetes and Argo CD.** Argo CD applies the Deployment and a `DeploymentVerification` request from Git. NeGNU SHUE independently checks the signed release approval, replica state and runtime image of the target container in every Pod. It writes only the request status.

[Operator guide in Russian](cmd/negnu/OPERATIONS.md) · [Argo CD manifests](k8s/argocd/negnu) · [Report checks](internal/aprime/application/argoverify/report.go)

**In development** — Podman, FreeBSD Jails with BastilleBSD, and service availability checks over P2P networks.

The project is a master’s work of DSTU on verification of the results of application deployment in Kubernetes on the basis of an independent witness of states.

**Standalone mode.** The `SecureWorkload`, Guard and Executor path handles its own deployment. Keep one owner per Deployment. The [SecureWorkload intake guide in Russian](cmd/aprime-secureworkload-intake/OPERATIONS.md) covers rendering a request for Git, watching it in Kubernetes, preparing a draft with `plan` through gateway 041, an Argo CD example, a Podman test and the FreeBSD build.

To prepare two copies of SecureWorkload Retain, run a local image, profile and manifest check in Docker.

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

[Two Replicas Package and Target test environment Inputs](k8s/argocd/retain-pair/README.en.md) · [Proven source and four runs of Retain](handoff/retain-2026-11-27/README.en.md)

When your profiles for test environment are ready, check them with independent registration. Specify the registration file and three directories with public files for API two replicas and a common database. You can check before you create a secret. [Composition of catalogs and the meaning of the result](k8s/argocd/retain-pair/README.en.md#сверка-профилей-с-регистрацией)

```sh
python3 -I -B k8s/argocd/retain-pair/check-profiles.py "$ENROLLMENT" "$PUBLIC_API_A" "$PUBLIC_API_B" "$PUBLIC_DB"
```

<a id="терминальный-журнал-a"></a>

## Terminal magazine NeGNU SHUE

Open the demo from the project root. Python 3.12+ with a standard library is enough to run.

```sh
python3 -I -B scripts/negnu.py
```

To read the saved curl/Python journal in plain text, read

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
```

Once the NeGNU SHUE commands are assembled, you can pass the historical check stdout to the journal. Here, `config`, `expected` and `envelope` are the paths to the auditor's three input files. In Bash, `pipefail` saves the error of the verification team in the conveyor status.

```bash
set -o pipefail
tmp/bin/aprime-pod-outcome-verify "$config" "$expected" "$envelope" | python3 -I -B scripts/negnu.py --input -
```

You can read JSONL solutions Retain through the same input. The trust card shows the mode and time of the initial check. The viewer completion code refers to the reading of the report. [Report formats, management and topics](aprime-tui-cicada/README.en.md)

<a id="текущая-реализация"></a>

## Ongoing implementation

| Component | Point of entry and border |
|---|---|
| Release Authorization and Guard | `aprime-release-check` checks the release envelope. Admission and Guard are implemented through separate scoped calls in [releaseadmission](conformance/releaseadmission/README.en.md) |
| Executor v2 | `aprime-executor-v2`, a single tolerance before changing Kubernetes |
| Protecting recovery | `aprime-dispatch-proxy` and an independent permissions log for protected Create. [Deployment and recovery](sql/dispatchfence/README.en.md) |
| ObservationWitness | `aprime-pod-witness`, independent reading and signed observation by Running Pod |
| Outcome | `aprime-pod-outcome-freeze` and `aprime-pod-outcome-sign`, exact byte fixation and signature via KMS |
| Consumer | `aprime-pod-outcome-verify` for offline testing and `aprime-pod-outcome-current` with independent floor |
| Trust state | `aprime-pod-trust-state-job`, `aprime-trust-state-serve`, `aprime-pod-trust-state-delivery-relay` and `aprime-pod-trust-state-delivery-job run-next`. [Automatic delivery of v2](handoff/APRIME-V2-DELIVERY-DISPATCH.en.md) and [schedule Docker Compose](scripts/docker-delivery/README.en.md) |

In standalone mode, OperationStore 036 binds the intent to the `SecureWorkload` UID and generation. Migration 037 exposes attempt information and gateway 041 prepares a draft plan. The primary profile uses `DeploymentVerification`. A full trial with live Argo CD and Kubernetes controllers remains open. [Migrations](sql/operationstore/README.en.md) · [SQL and CR acceptance rights](sql/operationstore/036_secureworkload_intake.sql) · [Consolidation](docs/wiki/records/handoff/PROJECT-STATUS-2026-11-11.en.md)

Publication of `SecureWorkload` status and its display in Argo CD can be verified prior to deployment. In a disposable Docker container, NeGNU SHUE checks archival DSSE, receipt records and resource generation binding. test environment verifies the separate rights to `spec` and `/status` and transfers nine snapshot from Kubernetes API to CLI Argo CD.

```sh
sh conformance/gitopshealth/run-docker.sh
```

The catalogue with the results is displayed at launch. The `Healthy` message for the signed result indicates the time of historical verification. current trust evaluates the `aprime-pod-outcome-current` team. [Scripts, journals and verification boundaries](conformance/gitopshealth/README.en.md)

test environment also checks for post recovery after restart. The publisher compares the saved registration with the separately obtained checksum SHA-256, checks the signature of the report, UID and the resource generation. In the experiment, the publisher found a change in receipt time by one microsecond before recording status. [Measurements before and after correction](docs/publication-recovery.en.md) · [CLI registration and command format](conformance/podoutcomeverify/README.en.md#сохранение-и-восстановление-публикации)

The `aprime-secureworkload-status run-once API_PROFILE PUBLICATION_DIR` team publishes a verified historical result in `/status` of one pre-registered resource. test environment runs it in separate processes with rights to a single name and saves the Kubernetes API query log. The team assembles in its own Go module. [API Profile, Build and Re-Start](conformance/gitopshealth/README.en.md#разовая-публикация-из-командной-строки) · [Results of experience](docs/secureworkload-status-command.en.md)

The first recording and repetition can be checked offline. In the `replay` variable, specify the `gate/status-replay` directory from the full test environment report.

```sh
python3 -I -B conformance/gitopshealth/check-status-replay.py "$replay/capture" --verified "$replay/verified.json" --api-group aprime.example.test --writer aprime-publish-one
```

The result shows for each receipt run, the object version and the number of confirmed entries in the API audit. [Observations and exit codes](conformance/gitopshealth/README.en.md#сверка-первой-записи-и-повтора)

The Registrar accepts the stdout of the `aprime-pod-attestation-read` staff team as a whole in `receipt.json`. The operator transfers the binding of UID and the resource generation separately. Reader rights in the OperationStore scheme can be checked on a one-time PostgreSQL from the root of the project.

```sh
sh conformance/gitopshealth/check-store-access.sh
```

[Export format and registration procedure](conformance/podoutcomeverify/README.en.md#экспорт-квитанции-из-operationstore) · [Observations on the roles of PostgreSQL](conformance/gitopshealth/README.en.md#права-на-чтение-квитанции)

The first measurement of CR can be repeated on the same set of observations of Kubernetes API. In the `gate` variable, specify the `gate` subdirectory from the above-deduced `Reports` path. The team launches a one-time PostgreSQL, simultaneously submits two copies of a single application and traces the relationship of each received generation to the scheduler's operation.

```sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

[Conditions and observed failures](conformance/releaseadmission/README.en.md#первая-приёмка-secureworkload)

To verify the identity of the operation attempt, specify a new results catalog in the same test environment. The test runs from two generations of CR to two attempts in PostgreSQL and checks for failure when receipt is presented with another operation. The `$gate/store-publication/capture` catalog contains a separate experience of publishing a previously signed result in the local Kubernetes API.

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

[Binding Attempts in PostgreSQL](conformance/releaseadmission/README.en.md#попытка-принятой-операции) · [Registration team by two sources](conformance/podoutcomeverify/README.en.md#регистрация-по-попытке-operationstore)

To check for the removal of `SecureWorkload` with an already open tolerance, run two disposable test environment s from the root with one command. A new catalogue is required for each launch.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

test environment holds CR in the local Kubernetes API and at the same time refers to PostgreSQL 037. The Publisher terminates the recording of status upon deletion. In the experience, worker was able to create a first attempt until a separate request for an authorised role explicitly closed the operation. Results are available in `store.jsonl`, `api/store-publication/capture/` and `api/health.jsonl`. [Procedure for Retain verification](conformance/releaseadmission/README.en.md#удаление-cr-при-открытом-допуске) · [Measurements and output limits](docs/secureworkload-retain-2026-11-26.json)

Separately, you can close the tolerance after a reserve or after writing down the send marker. Each launch creates a new private API and a new database.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

In the first case, cancellation blocks the creation of a marker. In the second, the marker is stored, and the operation that has already begun remains `indeterminate`. The status of trying and using the token can be checked against a separate Deployment audit. [Scripts, roles and journals](conformance/releaseadmission/README.en.md#закрытие-допуска-до-и-после-маркера) · [Results of three launches](docs/secureworkload-dispatch-2026-11-26.json)

For the case where PostgreSQL has already issued a one-time permit, run test environment and check its log against an audit of a private Kubernetes API.

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
```

While the CR had a `deletionTimestamp`, the Go adapter was still reading the permission. After the apparent closure of the PostgreSQL admission, the reading ended with a rejection. [Conditions and boundaries of experience](conformance/releaseadmission/README.en.md#удаление-после-выдачи-разрешения-в-postgresql)

To check for cancellations in the sending process, run a standard Go performer with PostgreSQL and a private Kubernetes API in Docker. Select a new directory for each run.

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

After installation of TLS, the explicit cancellation resulted in failure to re-read the tolerance and zero POST. With open tolerance, the same API took one Deployment with zero replicas. [Scripts and magazines](docs/security-local.en.md#отмена-между-tls-и-записью-http)

Closing the tolerance when removing SecureWorkload is checked on local Kubernetes API and PostgreSQL. A separate Retain handler reads one registered UID. PostgreSQL connects it to a previously adopted plan. For each run, specify a new catalog.

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
```

On test environment, the first deletion treatment closed the tolerance. After the restart, the second process received receipt initial shutdown. In a single-publisher control profile, the admission remained open until manually revoked. For both profiles, finalizer test environment held the object in API. [Conditions and results](docs/security-local.en.md#закрытие-допуска-при-удалении-secureworkload) · [Compliance teams](conformance/releaseadmission/README.en.md#автоматическое-закрытие-допуска-retain)

In the Retain v2 profile, the process itself sets the finalizer to the try reserve. On Linux with Docker, the following experience checks for deleting the last finalizer, closing the tolerance on the primary database, and the subsequent API `404` response. Use a new report directory at each launch.

```sh
run=$(mktemp -d "$PWD/tmp/secureworkload-XXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case sole --output "$run/sole"
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/sole"
```

[Results and boundaries of experience](docs/security-local.en.md#финализатор-secureworkload) · [Repeat all scenarios and registration conditions](conformance/releaseadmission/README.en.md#финализатор-retain-v2)

Two Retain replicas can be checked on one UID and a plan. test environment checks the closing record in PostgreSQL and the finalizer list in Kubernetes's response after the restart. For each launch, specify a new directory.

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --output tmp/retain-pair
```

[Results for two replicas](docs/security-local.en.md#две-реплики-retain) · [Recovery verification teams](conformance/releaseadmission/README.en.md#проверки-восстановления-retain)

To check for application requests, run local HTTP control. In the example, a client receives timeout on one of nine GET. The first command checks the test environment itself, the second returns the 1 code for a measured failure.

```sh
mkdir -p "$PWD/tmp"
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case failover --application-control one-timeout --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
```

[Observation windows, return codes and log format for cluster test](conformance/releaseadmission/README.en.md#запросы-приложения-во-время-восстановления)

Python 3.11 or later is sufficient to check the recovery time of Retain. The first archive contains five runs with API and DB tags. The second one also measures when test environment received the first line of `released` from a returned replica.

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
```

[API and DB intervals](docs/security-local.en.md#время-закрытия-плана-и-возврата-реплики) · [Receiving a response from the returned line](docs/security-local.en.md#когда-вернувшаяся-реплика-сообщила-released)

To count the number of Retain connections to PostgreSQL and the preparation time for each session using four local runs, run the following command. [Conditions of experience and results](docs/security-local.en.md#соединения-retain-с-postgresql)

```sh
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
```

Comparisons of one and two Retain objects in total PostgreSQL can be recalculated from the stored observations.

```sh
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py conformance/releaseadmission/testdata/retain-queues-2026-11-27.zip
```

[SQL queue and time measurements](docs/security-local.en.md#очередь-retain-и-общая-база) · [Repeating local experiences](conformance/releaseadmission/README.en.md#нагрузка-на-несколько-объектов-retain)

The full GitOps-test environment also checks the fate of the pre-created Deployment when removing and remaking CR. In the `gate` variable, specify the `gate` subdirectory from the printed report directory. The team compares UID, the specification and five responses to the reader with the Kubernetes API audit.

```sh
python3 -I -B conformance/gitopshealth/check-retained-deployment.py "$gate/existing-deployment/capture"
```

[Retain conditions and criteria for existing Deployment](conformance/gitopshealth/README.en.md#сохранение-существующего-deployment-при-удалении-cr)

To prepare the first cluster experience, there is a separate check of manifestos. In a disposable Docker container, Kustomize collects publisher rights and the `test-ns/release` resource, while CLI Argo CD reads the resulting configuration. The team operates without a cluster.

```sh
sh conformance/gitopshealth/run-docker.sh --manifests-only
```

[Composition of manifestos and inputs for cluster experience](conformance/gitopshealth/README.en.md#подготовка-манифестов-без-кластера) · [Build OCI - Publisher Images and Proven SHA-256](docs/secureworkload-status-command.en.md#воспроизводимая-сборка-для-испытания-издателя)

For the article and defense, the methodology of experiments, initial measurements, presentation plan and the text of the report are collected. [Experimental results of NeGNU SHUE](docs/experiments-for-publication.en.md)

<a id="сборка-и-проверки"></a>

## Assembly and inspection

Daily dependency checks and declared network points form Markdown and JSON, match findings with CISA KEV, and show changes to Kubernetes manifests and delivery profiles. [Launch, coverage boundaries and completion codes](docs/security-monitoring.en.md)

In the build environment, use the Go version from the root manifesto. The second call is assembled by a separate publisher module. [go.mod](go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
tmp/bin/aprime-verify --help
```

`aprime-verify` checks the Ed25519 signature of DSSE and the expected digest payload. To verify the full deployment result, use a v2 consumer with its own public roots and expected settings. [Consumer modes](conformance/podoutcomeverify/README.en.md)

To read the Pod result, compare `EvidenceReceivedAt` (certificate registration time), `ImageID`, `AsOf` and `CurrentTrust`. Historical CLI can be successfully completed with `CISuccess=true, CurrentTrust=false`. The current mode returns `Outcome.CurrentTrust=true` only when confirmed freshness and control condition is maintained. When CLI fails, it ends up with an error and an empty stdout.

```sh
go test -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

In the 20 second freshness window experiment, the current test failed for the first time after 15 seconds after the publication of revocation. After 18 seconds, the apparent control GET received a signed 4 revision. worker, who took the task before the replica update, received an revision of 3 and recorded `attention_required`. Repeated `RunNext` after the update did not make a new GET. worker, first launched after the update, completed the task in one GET. [Timeline, recovery and verification of two clusters](docs/trust-revocation.en.md)

Gate verifies the build, formatting, Go tests with race detector, evidence verification policy and historical protocol on the fixed `45512a8` revision. Specify the new report catalogue. For live PostgreSQL checks, there is a separate `--live-postgres` parameter and one-time Docker - test environment is used. Five new PostgreSQL protocols are tested in this mode. The Go completion code, named tests, the final packet event and the mandatory observations of each module are checked. The team retains the name of the one-time marker variable. For a separate check of the already received directory, run `python3 -I -B conformance/operationstore/postgresql/check-receipts.py <каталог>`.

```sh
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/check-aprime.py --live-postgres --output tmp/aprime-pg-01
```

A separate runner publication v2 launches its own PostgreSQL, kind, KMS and consumer with independent floor. It needs prepared cached images and tools. [Launch and expected results](conformance/truststatejob/README.en.md)

<a id="локальные-проверки-безопасности"></a>

## Local security checks

| Verification | Command | Result |
|---|---|---|
| Delivery of signed status via SOCKS | `go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation` | Client events (DNS and connection attempt), proxy events (TCP and CONNECT) and server events (read on GET). |
| Route Tor before taking the assignment | `go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation` | `status` reads the selected revision if the route is wrong. Readings `run-next`, Claim number, queue status and checkpoint of the recipient are checked. |
| Tor queue, delivery and recovery after revocation | `bash conformance/deliveryjob/run-tor-postgres.sh` | Staff `run-next`, `verify` and `recover`, observations SOCKS and HTTPS, PostgreSQL logs and file bytes. [Empty route to Claim](docs/security-local.en.md#r1-на-postgresql) · [Delivery of revision](docs/security-local.en.md#доставка-подписанного-отзыва-на-postgresql) · [Customer decision after recovery](docs/security-local.en.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла) · [Stopping BD policy](docs/security-local.en.md#остановка-бд-политики-при-доступном-https) |
| Direct and I2P routes, reader certificate I2P | `go test -count=1 -v -run Before ./conformance/podobservation` | The status of the queue before and after `run-next`, the boundary of the certificate term and the number of connection attempt to SAM. |
| mTLS and the server key | `python3 -I -B scripts/security/testdata/spki-lab/run.py` | Five experiments with the Python server and curl. The TCP, SOCKS CONNECT and HTTP counters complement the reason for TLS failure when there is no certificate or incompatible version of the protocol. |
| Term reader certificate NeGNU SHUE | `python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .` | The current certificate allows for GET. For future and expired certificates, Open is expected to be abandoned before the first connection. |
| Observer and consensus | `python3 -I -B scripts/security/test_security_tools.py` | Zero connections, hovering, queuing after a client leaves, one route for SPKI controls, and the freshness of two identical files for a given time. |
| Comparison of consensus Tor | `python3 -I -B scripts/security/tor_consensus_diff.py --demo` | An example of the difference in periods per hour. For your data, transfer two saved files and the moment of observation via `--at`. |
| Finding known vulnerabilities and checking manifestos | `python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01` | Checks Go modules, including both SecureWorkload commands, Rust lock file and collected manifests. The 1 code indicates the findings or non-zero result of the scanner with the report, the 2 code indicates incomplete verification. |

`same_signed_content` and 0 are also possible after `valid-until`. Freshness is specified for each copy separately, the `authority_signatures_verified=false` field indicates no verification of signatures of authoritative Tor servers. The `python3 -I -B scripts/security/scan_local.py all --plan` command shows the scanning targets. [Startup conditions, results table and logs](docs/security-local.en.md)

<a id="структура-и-документация"></a>

## Structure and documentation

| Pathway | Contents |
|---|---|
| `cmd/` | Executable NeGNU SHUE commands with an explicitly selected profile |
| `internal/aprime/` | Domain, Application Scripts, Adapters and Dependency Assembly |
| `internal/adapters/postgresql/` | Adapters of narrow contracts OperationStore |
| `internal/architecture/` | Checks of package and import boundaries |
| `sql/` | OperationStore, dispatch gate, independent floor and policy head |
| `conformance/` | Contract tests and isolated runs |
| `k8s/jenkins/`, `k8s/ci/` | Isolated assembly and separate observer with limited powers |
| `formal/` | Models and specifications |
| `handoff/` | ADR, reports and saved audit logs |

[Packet boundaries](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · [Model of threats](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.en.md) · [GitOps and Argo CD](docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.en.md) · [Contract of attestation](docs/wiki/records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.en.md)

The history of the original `main` and revision of the transferred evidence packets are available in Git. The instructions of the old reports refer to the audits recorded in them.
