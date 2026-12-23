# NeGNU SHUE — Kubernetes deployment verification

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

**Overview** · [Entities](docs/wiki/entities.en.md) · [Diagrams and algorithms](docs/wiki/workflows.en.md) · [Module directory](docs/wiki/modules.en.md) · [Cryptography and image admission](docs/wiki/cryptography.en.md)

<a id="intro"></a>

## What NeGNU SHUE verifies

**SHUE** stands for Service Hosting and Unified Execution.

**The primary profile uses Kubernetes and Argo CD.** Argo CD applies the Deployment and a `DeploymentVerification` request from Git. NeGNU SHUE independently checks the signed release approval, replica state and runtime image of the target container in every Pod. It writes only the request status.

[Operator guide in Russian](cmd/negnu/OPERATIONS.md) · [Argo CD manifests](k8s/argocd/negnu) · [Report checks](internal/aprime/application/argoverify/report.go)

**PostgreSQL audit log.** Investigate by username, incident and four severity levels. The [dashboard](scripts/negnu-panel/README.en.md) separates administrator, operator and auditor permissions. Signed checkpoints live outside the database. [Setup and trust boundaries](sql/argoverify-audit/README.en.md).

**In development** — Podman, FreeBSD Jails with BastilleBSD, and service availability checks over P2P networks.

**Standalone mode.** The `SecureWorkload`, Guard and Executor path handles its own deployment. Keep one owner per Deployment.

Earlier releases used the name A′. Existing `aprime-*` commands, signed format identifiers and client names in archived reports retain their original spelling.

**Contents**

[What NeGNU SHUE verifies](#intro) · [Terms used on this page](#terms) · [Follow one release](#walkthrough) · [Modules and data ownership](#modules) · [First commands](#quickstart) · [Build and verification](#build) · [Interpreting experiments](#evidence) · [See also](#resources)

| Reader's question | Where to start |
|---|---|
| Why keep checking after Kubernetes replies? | [From admission to an outcome](docs/wiki/workflows.en.md#admission) |
| Which components can write to the cluster, the database or the signer? | [Module map](#modules) and [component diagram](docs/wiki/workflows.en.md#layers) |
| What does an identifier in the log refer to? | [Entity and field reference](docs/wiki/entities.en.md#identifiers) |
| Can I rely on a saved report today? | [The two verification modes](docs/wiki/workflows.en.md#trust) |
| How do I run a check and interpret its output? | [First commands](#quickstart) and [experiments](#evidence) |
| How do transport protection, publisher signatures and outcome signatures differ? | [TLS, OCI and the two-signature checks](docs/wiki/cryptography.en.md) |
| How can I find a module without knowing a function name? | [Task directory with links to code](docs/wiki/modules.en.md) |

<a id="terms"></a>

## Terms used on this page

| Term | Meaning in NeGNU SHUE |
|---|---|
| CI, GitOps, CR | CI builds and checks the application. Argo CD synchronizes manifests from Git. The `DeploymentVerification` resource requests verification and its `/status` carries the result. [Publication](docs/wiki/workflows.en.md#publication) |
| Deployment, ReplicaSet, Pod | A Deployment declares an application template. Its ReplicaSet maintains the required number of Pods from that template. A Pod contains the container. The witness checks all three identities and their relationships. [Observation](docs/wiki/entities.en.md#witness) |
| DSSE, KMS | DSSE (Dead Simple Signing Envelope) binds the payload type and exact bytes under a signature. A KMS is a key management service used by an authorized signer. [Outcome signing](docs/wiki/entities.en.md#envelope) |
| mTLS, SPKI | In mutual TLS the server and client each present credentials. SPKI (Subject Public Key Info) encodes the public key in a certificate. Its enrolled digest lets the client check the server key. [Reader profile](docs/wiki/entities.en.md#feed) |

<a id="walkthrough"></a>

## Follow one release

```mermaid
flowchart LR
  Git --> Argo[Argo CD]
  Argo --> D[Deployment]
  Argo --> Q[DeploymentVerification]
  D --> RS[ReplicaSet] --> P[Pods]
  Q --> W[NeGNU SHUE]
  D --> W
  RS --> W
  P --> W
  W --> S[DeploymentVerification.status]
  S --> Argo
  S --> V[negnu verify]
```

The observer publishes a signed snapshot valid for up to 90 seconds. In CI, use `negnu verify` with the request UID and generation obtained independently. Argo CD shows synchronization as `Synced` and the last health evaluation as `Healthy` on success.

**Standalone execution path**

1. **Before the change.** Admission receives a signed request and a target supplied independently. The operation identifies the request being served. The plan specifies the work, and the attempt gets its own ID. Guard authorizes that particular plan and attempt. [Request and plan](docs/wiki/entities.en.md#intent) · [Service.Allow](internal/aprime/application/releaseadmission/service.go#L197)
2. **During the write.** The executor records that dispatch may occur before issuing the mutation. If the response is lost, an operator can locate the attempt and check subsequent observations. A timeout leaves the outcome uncertain. [Attempt transitions](docs/wiki/workflows.en.md#states) · [executor.Service.Execute](internal/aprime/application/executor/service.go#L283)
3. **After observation.** A witness with a separate identity reads the resource chain and signs its observation. Verified evidence for the selected attempt reaches finalization. A separate signer signs the frozen outcome bytes. [Evidence sequence](docs/wiki/workflows.en.md#proof) · [podobservation.Service.Collect](internal/aprime/application/podobservation/service.go#L270) · [outcomesign.PodService.Sign](internal/aprime/application/outcomesign/pod.go#L73)
4. **At the reader.** Read `ImageID`, `EvidenceReceivedAt` and `AsOf` together. They identify the image reported by the runtime, when the evidence was received and the time being assessed. A historical result can have `CISuccess=true` and `CurrentTrust=false`. A decision requiring current trust uses the current verifier and its checkpoint receipt. [Result fields](docs/wiki/entities.en.md#verdict) · [podoutcomeverify.Result](internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="текущая-реализация"></a>
<a id="modules"></a>

## Modules and data ownership

In the primary profile the [observer](cmd/negnu/observe.go) reads Kubernetes and the [verifier](cmd/negnu/main.go) runs offline. The following diagram describes standalone execution with the operation journal.

```mermaid
flowchart TD
  Req["Signed request"] --> Gate["Plan admission"]
  Gate --> Api["Attempted Kubernetes change"]
  Api --> Wit["Independent resource reads"]
  Wit --> Doc["Signed outcome"]
  Doc --> Past["Assessment at a specified time"]
  Doc --> Now["Current verification with checkpoint"]
```

The arrows trace a successful outcome. After an uncertain dispatch the next step depends on the evidence available. [Failure and recovery paths](docs/wiki/workflows.en.md#states)

| Responsibility | Who decides and what crosses the boundary |
|---|---|
| Domain model | Target, plan, effect and the attempt state machine check values and transitions in memory. [Target](internal/aprime/target) · [Plan](internal/aprime/plan) · [Effect](internal/aprime/effect) · [Attempt](internal/aprime/attempt) |
| CI and release | Jenkins builds using scoped roles. Admission checks the release signature against the expected context. Platform qualification binds the environment to signed constraints. [Jenkins](k8s/jenkins) · [CI observer role](k8s/ci/observer.yaml) · [releaseauth.Service.Verify](internal/aprime/application/releaseauth/service.go#L193) · [platformqualification.Service.Verify](internal/aprime/application/platformqualification/service.go#L226) |
| Execution and journal | Guard checks permission. The executor checks the command and authority before its adapter sends the request. OperationStore holds committed decisions and versions. Independent services constrain repeat dispatch after recovery. [Executor](cmd/aprime-executor-v2) · [Proxy](cmd/aprime-dispatch-proxy) · [Migrations](sql/operationstore/README.en.md) · [Dispatch fence](sql/dispatchfence/README.en.md) |
| Observation and evidence | The v1 path describes observed absence. The Pod v2 path checks for the intended Pod, selects a proof and finalizes the attempt under that verdict's rules. [Absence](internal/aprime/application/absencefinalization) · [Pod](internal/aprime/application/podobservation) · [Selection](internal/aprime/application/podselection) · [Finalization](internal/aprime/application/podfinalization) |
| Signing and reading | Preparation fixes the content, the KMS adapter accesses the key and the consumer verifies the DSSE envelope, expectations and witness proof. [KMS](internal/aprime/adapters/outcomekms) · [Historical CLI](cmd/aprime-pod-outcome-verify) · [Current CLI](cmd/aprime-pod-outcome-current) |
| Delivery and recovery | The publisher makes signed state available. The relay queues a reference to its revision. The worker delivers it to the consumer, which maintains an independent record of accepted progress. [Schedule](cmd/aprime-v2-delivery-schedule) · [Delivery](docs/wiki/workflows.en.md#delivery) · [Recovery](cmd/aprime-floor-recovery) |
| GitOps and interfaces | The publisher projects the result into `SecureWorkload/status`. Retain manages its lifecycle finalizer. Argo CD displays resource health and the terminal viewer reads saved results. [Publisher](cmd/aprime-secureworkload-status) · [Retain](cmd/aprime-secureworkload-retain) · [Argo CD](k8s/argocd/secureworkload-health.lua) · [TUI](aprime-tui-cicada/README.en.md) |

Command entry points live in `cmd/`. An application service defines the interfaces it needs. Adapters implement them using PostgreSQL, Kubernetes, TLS or KMS. At startup `bootstrap` wires those implementations to explicit profiles, credentials and clocks. [Commands](cmd) · [Services](internal/aprime/application) · [Adapters](internal/aprime/adapters) · [Composition](internal/aprime/bootstrap) · [Import boundary checks](internal/architecture)

<a id="терминальный-журнал-a"></a>
<a id="quickstart"></a>

## First commands

```sh
mkdir -p tmp/bin
go -C cmd/negnu build -buildvcs=false -mod=readonly -o ../../tmp/bin/negnu .
tmp/bin/negnu --help
```

From the repository root, read a saved experiment as plain text using Python 3.12 or later. Compare the named clients and the request counts seen by the server. In the saved log `enrolled` has one GET and 132 HTTP bytes, while `other_key` has zero GETs and zero HTTP bytes. Running the viewer without arguments opens the interactive demo. [Input formats and keys](aprime-tui-cicada/README.en.md)

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

The second command needs Go, OpenSSL and the project's Git history. It builds the verifier and checks reports saved from two test clusters. To verify your own historical result, pass the trust configuration, independent expectations file and DSSE envelope to `aprime-pod-outcome-verify`, in that order. In Bash, `set -o pipefail` preserves verifier failures when piping stdout into the viewer. [Input formats and exit codes](conformance/podoutcomeverify/README.en.md)

<a id="сборка-и-проверки"></a>
<a id="build"></a>

## Build and verification

Use the Go version specified by the manifest in a Linux build environment. The first build covers commands in the root module. The status publisher and Retain each have a separate module. [Root module](go.mod) · [Publisher module](cmd/aprime-secureworkload-status/go.mod) · [Retain module](cmd/aprime-secureworkload-retain/go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
go -C cmd/aprime-secureworkload-retain build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-retain .
```

Use a new report directory for the source gate. Add `--live-postgres` for the five disposable PostgreSQL checks. The `--demo` command below uses local Tor documents. [Full check prerequisites](docs/testing.en.md) · [Local security checks](docs/security-local.en.md)

```sh
python3 -I -B scripts/check-wiki.py
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/security/tor_consensus_diff.py --demo
```

<a id="локальные-проверки-безопасности"></a>
<a id="evidence"></a>

## Interpreting experiments

| Source | What it can establish |
|---|---|
| [Revocation timeline](docs/trust-revocation.en.md) | With a 20 s window in the recorded experiment, current verification first refused 15 s after publication. A separate control GET obtained the revocation after 18 s. These events measure the loss of current trust and the later receipt of the revocation. |
| [Two Retain replicas](k8s/argocd/retain-pair/README.en.md) | Check the first plan closure and preservation of a foreign finalizer. Availability requires separate requests to the application. A target cluster needs its own UID, plan and identity enrollment. |
| [Tor, mTLS and scanners](docs/security-local.en.md) | This profile reads one pinned HTTPS service. Client traces count connection attempts, proxy observations count TCP and SOCKS CONNECT, and the server counts HTTP requests. Matching saved consensuses describes their content. P2P isolation requires observations of independent application connections. |
| [Dispatch model](formal/dispatchgate/README.en.md) · [Research scope](docs/AS-IS-TARGET-MATRIX-2026-09-29.en.md) | TLA+ checks invariants in specified finite configurations. Recovery Advisor is a research objective. Availability and recovery of a particular deployment require measurements there. |

<a id="структура-и-документация"></a>
<a id="resources"></a>

## See also

- [Entity reference](docs/wiki/entities.en.md) · [UML and algorithms](docs/wiki/workflows.en.md) · [Operational runbook](RUNBOOK.en.md)
- [Package layout decision](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · [Threat model](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.en.md) · [Historical catalogue](handoff/ARCHIVE.en.md)
- [Experiments for publication](docs/experiments-for-publication.en.md) · [Local monitoring and reports](docs/security-monitoring.en.md) · [Preparing the two-replica package](conformance/retainpackage)

[Architecture decisions and test records](docs/wiki/records.en.md)
