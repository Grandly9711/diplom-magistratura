# How Argo CD reads release health

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

SecureWorkload carries the request generation, observed generation and attestation reference. The health rule compares the object and condition generations before displaying a status.

Start with the object UID and `metadata.generation`. Compare them with the observed generation and conditions, then resolve `status.attestation.digest` against independent attestation bytes. Replaying older JSON can reproduce a historical display. Assess the running application using a separate request to it.

**How to interpret the result**

A new generation cannot inherit the earlier successful verdict. A separate consumer authenticates the referenced bytes and signature.

**Objects and fields**

| Element | How to read it |
|---|---|
| Object generation | UID distinguishes a recreated object with the same name. Generation identifies the request revision that the published status must describe. |
| Attestation reference | The digest locates an exact report. The consumer checks its signatures, expected target and assessment time independently of the Argo CD display. |

Implementation · [check-status-replay.py · main](check-status-replay.py#L173)

Check or fixture · [check.py · main](check.py#L73)

[Definitions](../../docs/wiki/entities.en.md#gitops) · [Algorithm](../../docs/wiki/workflows.en.md#publication)

**Reproducing from the repository root**

This command lists the fixture parameters. For a run, use a fresh result directory and the dependencies listed in the protocol.

```sh
python3 -I -B conformance/gitopshealth/check.py --help
```

<a id="record"></a>

<a id="состояние-secureworkload-перед-испытаниями-на-кластере"></a>

## SecureWorkload state before cluster testing

The Argo CD reads the snapshot of one `SecureWorkload` and displays the state of the current generation. The rule handles `metadata.generation`, `status.observedGeneration`, the generation of conditions and the reference to the result via `status.attestation.digest`. signature verification DSSE and the exact purpose is performed by the NeGNU SHUE consumer with its registered roots. [Contract of Status, § 2.2](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · [Verification of the signed result](../podoutcomeverify/README.en.md)

| Observation in snapshot | Display |
|---|---|
| Generations match, one active `Verified=True`, filled line digest | `Healthy` |
| Current `AttentionRequired=True` or `Rejected=True`, including simultaneous `Verified=True` | `Degraded` |
| No status, generation obsolete, outcome unknown, operation ongoing or digest missing | `Progressing` |
| Duplicate `Verified` or delete a previously confirmed resource | `Progressing` |

Verification triggers a regular `argocd admin settings resource-overrides health` for each snapshot. CLI gets local `argocd-cm`, empty `argocd-secret` and kubeconfig without clusters. The exit code and the printed state are checked. The `aprime.example.test` domain is owned by fixture. Commands are executed from the root of the project with CLI in `PATH`. [Help Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_admin_settings_resource-overrides_health/)

```sh
argocd version --client --short
python3 -I -B conformance/gitopshealth/check.py --argocd argocd
python3 -I -B scripts/check-aprime.py --argocd argocd --output tmp/predeploy-source-01
```

For installation, the Lua fragment is designed for the `data["resource.customizations.health.<группа>_SecureWorkload"]` key in the existing `argocd-cm`. The group is defined by the agreed CRD. The `useOpenLibs` field is not required for the rule. [The Lua rule](../../k8s/argocd/secureworkload-health.lua) · [Setting up health in Argo CD](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)

<a id="подготовка-манифестов-без-кластера"></a>

### Preparation of manifestos without a cluster

From the root of the project, you can collect the materials of the first test and verify their contents. The profile uses `kubectl kustomize` and `argocd admin settings resource-overrides health` client commands. The Go attachments and dependencies are loaded inside a disposable Docker container. In the printed catalogue of the report remain `versions.txt`, `manifests.log` and `manifests/` catalog with the final YAML and checksums SHA-256.

```sh
sh conformance/gitopshealth/run-docker.sh --manifests-only
```

To run with local files, set absolute paths within the project. `APRIME_GITOPS_ARGOCD_FILE` receives CLI Argo CD 3.6.4, `APRIME_GITOPS_KUBECTL_FILE` receives kubectl 1.37.3. For profiles with API, set `APRIME_GITOPS_APISERVER_FILE` for kube-apiserver 1.37.3 and `APRIME_GITOPS_ETCD_ARCHIVE` for official `etcd-v3.7.4-linux-amd64.tar.gz`. Instead of separate Kubernetes files, you can transfer `APRIME_GITOPS_ENVTEST_ARCHIVE` with `controller-tools/envtest/kube-apiserver` and `controller-tools/envtest/kubectl` elements. When matched with the well-known version of 1.37.0, the container receives a fixed 1.37.3. The Linux/amd64. container checks the SHA-256 of each shipment before use. [Fixed versions and hashes](prepare-tool.sh)

| Entrance | Who's using it? | What is checked locally |
|---|---|---|
| [platform](../../k8s/argocd/status-rehearsal/platform) | Administrator of the dedicated test cluster | Four objects. CRD from the envtest announces the `/status` subresource in the `v1alpha1` version. In namespace, `test-ns` Role and RoleBinding give the mTLS user `aprime-publish-one` the right to read `release` and update it with `/status`. |
| [workload](../../k8s/argocd/status-rehearsal/workload) | The path to Git for the Argo CD application | Exactly one `SecureWorkload` with the name `test-ns/release` and the field `spec.revision: one`. UID and the generation would later assign API. |
| [Configuration component Argo CD](../../k8s/argocd/Kustomization) | Administrator Argo CD | Included via `components` in the existing Kustomize overlay with `argocd/argocd-cm`. One Lua rule is added under the key of the test environment group. The name ConfigMap, tags and other settings are saved. [Example of connection](testdata/argocd-settings/kustomization.yaml) |
| [Audit policy](../../k8s/argocd/status-rehearsal/publisher-audit.yaml) | Administrator kube-apiserver | For publisher queries, the `Metadata` level is set, including the final response stage. This is a local API configuration file for an individual test environment. |

With the `kubectl` prepared, the final YAML can be output in a build environment in three commands.

```sh
kubectl kustomize k8s/argocd/status-rehearsal/platform
kubectl kustomize k8s/argocd/status-rehearsal/workload
kubectl kustomize conformance/gitopshealth/testdata/argocd-settings
```

`manifests/argocd-cm.yaml` shows the result with a test ConfigMap. For its settings, the administrator connects the component to the original ConfigMap of its installation. The `aprime.example.test` group and one `spec.revision` field serve as a status publication test. The cluster run will require activating the API audit, issuing a certificate with the specified username to the publisher, registering a physical cluster and linking the signed result to the API UID and generation issued. Rights can then be measured by API responses, and re-posting can be measured by the number of successful audit entries. [Registration of the signed result](../podoutcomeverify/README.en.md#сохранение-и-восстановление-публикации)

<a id="проверка-через-kubernetes-api"></a>

### Verification via Kubernetes API

From the root of the Linux project with Docker, run one command. It creates a separate catalogue of `tmp/gitops-check-*`. Downloads, cache and assembly are inside a disposable container. The project directory is connected for reading. A new catalog with the right to record is allocated for the report. Docker removes the container after exit.

```sh
sh conformance/gitopshealth/run-docker.sh
```

test environment uses `controller-runtime` v0.25.3, API Kubernetes v1.37.3, etcd 3.7.4, kubectl 1.37.3 and CLI Argo CD v3.6.4. The two clients receive different certifications and roles in the namespace test. The controller reads the object through API, checks the binding of the storage record to the cluster, namespace, name, UID and generation. When written in `/status`, it transmits the read `resourceVersion`. A periodic survey allows you to see the completion of the operation without changing CR. The transition time is taken from the transaction record. [Publication code](../../internal/aprime/adapters/secureworkload/status.go) · [Envtest documentation](https://pkg.go.dev/sigs.k8s.io/controller-runtime@v0.25.3/pkg/envtest)

| Scenario | What test environment is watching |
|---|---|
| GitOps client writes in `/status`, status client changes `spec` or writes in another namespace | API returns three HTTP 403 s. Both customers’ requests for Deployment with `dryRun` yield two more HTTP 403 s. In permitted requests, Kubernetes stores only the fields of the corresponding subresource. |
| Two challenges for one result | The client has one successful record. The object read has the same `resourceVersion` after it is repeated. |
| `spec` changes between reading and writing | API responds to HTTP 409. The object has a generation 2, the former status of 1. After reading the entry for the 2 generation, `AttentionRequired` is published. |
| Resource removed and created under the same name | The API gives off the new UID and the 1 generation. An attempt to reschedule a record for the former UID ends in an error before contacting `/status`. |
| After a successful recording, the client lost a response. | fixture returns to the `unexpected EOF` client. The new copy reads the recorded status. The customer has registered one PUT. |
| Kubernetes source and event survey | Only the test record changes. The following survey publishes the result in the same generation. Then, through watch comes UID object created after the first list. Processing metadata of a former object saves one record in `/status`. |
| CLI Argo CD reads five objects from API | Before the publication, `Progressing`, after `Verified`, after `Healthy`, after the generation change, `Progressing`, after `AttentionRequired`, after `Degraded`, after the re-creation, `Progressing`. |
| Signed result and receipt A | The consumer rechecks Outcome, Witness and qualifications expected by Operation /Effect/Attempt and both digest receipt. The initial entry in `/status` gives HTTP 200. When repeated, the version of the object is saved. |
| Alien result, damaged signature, discrepancy with registration or receipt | positive control A and B have their own roots. For failures in profile A, the client returns an error, the proxing observer HTTP in the client registers zero PUT, and the administrator reads the object without status. |
| CLI Reads Four Objects of Experience with Signature | Before publication, during generation change and after re-creation – `Progressing`. For the accepted result - `Healthy` with the moment of historical assessment from the condition. |

Versions are recorded in `versions.txt`. The `gate/` catalogue contains the `checks.json` summary, `secureworkload-envtest.stdout.txt` journal, nine `gitops-snapshots/*.json` objects, and CLI `argocd-envtest-health.stdout.txt` and `argocd-issued-health.stdout.txt` results. A set of 17 fixed examples is stored in `argocd-health.stdout.txt`. With the environment already prepared inside the container, the same steps are selected by `scripts/check-aprime.py --envtest-assets DIR --argocd CLI --output NEW_DIR` parameters. [Envtest binary files](https://github.com/kubernetes-sigs/controller-tools/releases/tag/envtest-v1.37.0) · [Release of Argo CD](https://github.com/argoproj/argo-cd/releases/tag/v3.6.2)

<a id="источник-подписанного-результата"></a>

### Source of the signed result

`NewPodOutcomeSource` receives UID registration and CR generation with digest issued envelope, expected transaction context, public verifier and export of signature result. At each binding match, it checks DSSE bytes in `AsOf` mode. Identifiers for status come from a verified signature. Digest must be the same as receipt and a separate registration. The entry time in receipt must fall between the receipt of the certificate and the time of historical verification. It's a database tag. The `boundTarget.uid` field does not have a result with `Ownership=unbound`. [Publication](../../internal/aprime/adapters/secureworkload/pod_outcome.go) · [The public consumer](../podoutcomeverify/README.en.md)

Two pairs of archival documents are used for the experience. Pair A is taken from the `696d5ad5f30539437c14255937643cf5e77e45bb:live-01` tree, pair B from `b4c531179a8c83cb4f537a1cecea9f1cdc1d2861:live-03`. The expected digest envelope is calculated from the stored copy from the consumer. receipt and its copy of the envelope are taken from the `signed[].result` record of a separate report. UID and generation produce a disposable API. test environment once associates them with an expected transaction before the publisher’s first call. Both trees are needed in the local history of Git. [Extracting public files](../podoutcomeverify/check-cluster-reports.py)

<a id="перезапуск-издателя-с-сохранённой-регистрацией"></a>

### Restart the Publisher with Saved Registration

After registration, the publisher downloads the exact bytes of configuration, expected work and receipt over independently transmitted SHA-256. This allows you to reconnect with the previous UID and the generation after the memory loss process. test environment records an already released archival result. The entry time in status is derived from receipt export. The authenticity of the signed envelope is checked again at each publication. [CLI mode and file format](../podoutcomeverify/README.en.md#сохранение-и-восстановление-публикации)

| Condition of experience | Where to look. | Criterion |
|---|---|---|
| Two independent launches on the original profile A | stdout CLI | Same results with `StoredAt`, `AsOf` and `CurrentTrust=false` |
| Changed only `StoredAt` to 1 μs inside the valid window | CLI, source download by publisher, current API object | Failure of registered profile, zero entries in `/status`, no status field. The same envelope passes through a regular signature verification. |
| API has retained its signed status, and the client has received `unexpected EOF`. | HTTP Publisher Codes, Independent Reading of API | The new copy re-uploads the registration. In the answer list, one HTTP 200, `resourceVersion` is saved. |
| After the restart, they changed the generation or recreated CR with the same name. | UID, generations, `status` in API | The 2 generation still has the same `observedGeneration=1`. The new UID has no status. There are no additional `PUT` s |

Process codes and stdout sizes are written in `gate/pod-publication-registration.stdout.txt`, the publisher's observations in `gate/secureworkload-envtest.stdout.txt`. For this experience, public export and disposable kube-apiserver and etcd are enough. [API regression check](../../internal/aprime/adapters/secureworkload/issued_envtest_test.go)

<a id="разовая-публикация-из-командной-строки"></a>

### One-time publication from the command line

The `aprime-secureworkload-status` command accepts the saved Pod v2 registration and a separate API profile specified by the operator. She verifies the signed publication for the historical time `AsOf`, then reads one `SecureWorkload` by its exact name. When UID and the generation coincide, it compares the expected status with the resulting one. If you need a record, sends to `/status` UID, just read `resourceVersion` and new status. For post-record success, the client checks the returned API object, status and new version. [Team code](../../cmd/aprime-secureworkload-status/main.go) · [Reading and writing in API](../../internal/aprime/adapters/secureworkload/publish.go)

To repeat the experience from the root of the project, launch `sh conformance/gitopshealth/run-docker.sh`. The command and kube-apiserver run inside a disposable container. When prepared operator profiles for separate assembly and call inside the container, execute the following commands.

```sh
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o /tmp/aprime-secureworkload-status .
/tmp/aprime-secureworkload-status run-once "$api_profile" "$publication_dir"
```

The publication catalogue includes `registration.json`, `config.json`, `expected.json` and `receipt.json`. Public files mentioned in `config.json` must be accessed via registered paths. The API profile stores the checksum of the manifest obtained during trusted registration and the binding of the physical cluster to the numerical address TLS. Below is a diagram of values for test environment. Each digest field requires the prefix `sha256:` and 64 lowercase hexadecimal digits. [Preparation of registration](../podoutcomeverify/README.en.md#сохранение-и-восстановление-публикации)

```json
{
  "Version": "aprime-secureworkload-status/v1",
  "ClusterIdentity": "sha256:<зарегистрированный кластер>",
  "APIGroup": "aprime.example.test",
  "APIAddress": "127.0.0.1:6443",
  "RegistrationDigest": "sha256:<точные байты registration.json>",
  "CADigest": "sha256:<точные байты файла CA>",
  "CredentialDigest": "sha256:<DER клиентского сертификата издателя>",
  "TLS": {
    "CAFile": "/profile/api-ca.pem",
    "CertificateFile": "/profile/status.pem",
    "KeyFile": "/profile/status.key",
    "ServerName": "api.fixture.test",
    "LeafSPKIDigest": "sha256:<SPKI сертификата сервера>"
  }
}
```

| Conditionalities | Conduct |
|---|---|
| Registered object, status differs | `GET`, then `PUT /status`. After confirming API, the stdout appears receipt with `Action=updated`. |
| Status already matches. | One `GET`, receipt with `Action=unchanged` and read `ResourceVersion` |
| Not matching pins, UID or generation, API denied access or returned conflict | Code 1 and empty stdout. After eliminating the cause, a new launch reads the object again. |
| Communication broke down during the recording. | Code 1 and empty stdout. The recording could have survived. New Launch Verifies Status and Version via `GET` |

For the named role, `get` for `secureworkloads` and `update` for `secureworkloads/status` in the selected group and namespace are sufficient, both rules are given `resourceNames: ["release"]`. The name in the work role is determined by the operator. In test environment, API writes a separate `Metadata` level audit for the publisher and a review role with read rights. In `gate/secureworkload-command-audit.jsonl`, you can see the path, role, action and response code. TLS failure can leave this log empty even after the TCP connection. [Checking the team and two processes](../../internal/aprime/adapters/secureworkload/command_envtest_test.go) · [Verification of loss of response](../../internal/aprime/adapters/secureworkload/command_reply_envtest_test.go)

<a id="сверка-первой-записи-и-повтора"></a>

### Reconciliation of first recording and repetition

Full launch of `sh conformance/gitopshealth/run-docker.sh` saves two consecutive calls to the staff team in `gate/status-replay/` on the same local API envtest facility. Before the publisher launches, test environment registers UID and resource generation along with digest of the archive envelope A. The verifier verifies signed bytes from registered public materials and stores the historical result in `verified.json`. private key of the API client is used only in the process temporal directory.

| Source | Files. | Observation |
|---|---|---|
| Publisher | `capture/{first,replay}.exit`, `*.stdout.json`, `*.stderr.txt` | Both processes ended with the 0 code. The first receipt contains `updated`, the second `unchanged`. |
| API Independent Client with Reading Rights | `capture/before.json`, `after-first.json`, and `after-replay.json` in the same directory | One UID, Generation and Content `spec`. The first record changed `resourceVersion`. After the replay, the version and status were preserved. |
| Audit API | `capture/first.audit.jsonl`, `capture/replay.audit.jsonl` | In the first window, GET and PUT are visible in `/status`, in the second one is GET. All answers are coded 200. In PUT, `objectRef.uid` and `objectRef.resourceVersion` match the object before the recording. |
| Registered verifier | `verified.json`, `public/A/`, `registration.sha256` | The status matches the identifiers of the operation, effect and attempt, digest envelope, the evaluation time and the transition time of the condition. `CurrentTrust=false` stands for historical regime. |

The reconciliation code accepts `resourceVersion` as an opaque string. The output code **0** (`consistent`) means that all of the observations listed are consistent. **1** (`mismatch`) indicates the first discrepancy or format error. **2** (`insufficient_evidence`) means that there is no mandatory surveillance, such as the object version in the PUT audit. The `reason` field indicates where the test stopped.

To play back, set `replay` as an equal path to the saved directory. The capture check works with Python 3 and the standard library.

```sh
python3 -I -B conformance/gitopshealth/check-status-replay.py "$replay/capture" \
  --verified "$replay/verified.json" --api-group aprime.example.test --writer aprime-publish-one
python3 -I -B conformance/gitopshealth/test-status-replay.py -v
```

The evidential strength of a reconciliation depends on the origin of its inputs. For a standalone signature verification, run `aprime-pod-outcome-verify --registered "$replay/public/A" --pin "$registration_digest"` with a pre-received trusted pin and pass the successful stdout through `--verified`. Ways to `config.json` are included in the registration. When transferring the kit, mount public materials along the initial absolute paths. The pin saved next to reproduces the registration of educational experience. For the working resource registration and PIN is provided by the operator.

In this experience, a separate API is available over `127.0.0.1`, the publication of the address to the endpoints of the Kubernetes service is disabled. This is enough to run with a single loopback interface. API writes a `Metadata` level blocking audit with `ResponseComplete` events for a dedicated publisher. Two consecutive segments of the source log between the launch boundaries are saved. When collecting on another API, you need full coverage for this role, agreed boundaries and a complete rotating log. If a string is removed from the copy before transfer, one file reconciliation to detect the omission may not be enough. The result relates to a recorded historical observation and two publisher calls. [Checking the capture](check-status-replay.py) · [Collection of primary observations](../../internal/aprime/adapters/secureworkload/command_evidence_envtest_test.go)

<a id="права-на-чтение-квитанции"></a>

### Reading rights receipt

The `sh conformance/gitopshealth/check-store-access.sh` team creates a disposable PostgreSQL with a local Unix socket in Docker. It uses the historical base, OperationStore migrations and dispatchgate dependencies, then opens separate connections between two learning users. JSON in stdout contains actual rights, field names, and server responses. In stderr, you can see the applied files and the expected SQL failures. The 0 code requires the same state and cause of both failures.

| The border | Observable property |
|---|---|
| SQL API signatory | `pipeline_pod_outcome_signer` gets the right to read receipt, start a signing round and accept an envelope. On an empty area, the registered signer goes to search for a try and gets `23514`. |
| Publisher's Educational LOGIN | If there is a `USAGE` for the API circuit, the read call gets `42501`. In the standard scheme, the publisher uses public file export. |
| Communication to CR | The signature table stores the attempt, command, digest, envelope and reception time. The 035 circuit stores the identity of the target Deployment. In the 036 scheme, a separate entry links UID and generation CR to the accepted intent, then to the plan and operation. |

For positive control, the stdout bytes of two previous successful readings from PostgreSQL are used. The `pod-publication-registration` phase tests them against independent expected operations. In `secureworkload-envtest`, the publisher uses a read-A stdout for the first write and repeat. The test environment receives the UID and generation from local API, and performs the binding for this experience itself. [Exports and teams](../podoutcomeverify/README.en.md#экспорт-квитанции-из-operationstore) · [Target acceptance protocol, § 4.1](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · [SQL inspection](testdata/store-access.sql)

<a id="границы-результата"></a>

### Boundaries of results

CRD describes `spec.revision` and optional `spec.clientRequestID`. Synthetic recording is used to check for conflicts, repetitions and loss of response. For the DSSE experience, the export of the previously accepted result is used. The status shows the last published sighting at the specified time, in historical `CurrentTrust=false` mode. The error of reading the next record leaves the previous status. The SQL reading function of receipt in the 028 migration is a signature function. [Migration 028](../../sql/operationstore/028_pod_outcome_signing.sql)

The `TestIntakeObservationsEnvtest` test reads one CR through the Kubernetes API after creation, specification modification and re-creation. In full launch, three answers lie in `gate/intake-observations`. A separate experience with the PostgreSQL 036 uses them for the first reception. To publish the result of a new operation, it is still necessary to release a signed Pod outcome for its attempt and transfer the verified export to the publisher. [Terms of experience and credentials](../releaseadmission/README.en.md#первая-приёмка-secureworkload)

For deployment testing, agreements remain on the API domain, Pod template fields, release rights and removal of CR. The end-to-end test should link CR to OperationStore, Guard, Executor, ObservationWitness and the valid issued certification. The HA with two replicas and the Recovery Advisor experiment have separate criteria. [Open Contract Matters, § 9](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · [Criteria GitOps and HA](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.en.md)

<a id="публикация-с-регистрацией-по-попытке"></a>

### Publication with Registration on Attempt

The full launch of `sh conformance/gitopshealth/run-docker.sh` saves the public entrances and the result of a historical verification in `gate/store-publication`. `capture/` contains stdout, stderr, return code, snapshot object and Kubernetes audit records for each launch. The verifier reads the archived receipt of Signator A and the work expected. For positive control, test environment recovers scheduling data from archival SQL and obtains UID and target generation in the current local API.

| Scenario | Staff Publisher and Local API Audit |
|---|---|
| First process, agreed data | `updated`, GET 200 and one PUT subresource of 200 status. |
| New process, same registration | `unchanged`, one GET 200. The object's version has survived. |
| After registration, Operation ID has been changed in the attempt file. | Code 1, an empty stdout, publisher events in the 0 audit. The administrator confirmed the identity of the object before and after the call. |
| Resource recreated with the same name, generation again 1 | Code 1, one GET 200, records in status 0. The new UID still has its original version and empty status. |

A positive result of `CurrentTrust=false` at the specified time `AsOf`. A separate experience creates new attempts in PostgreSQL and checks which receipt is needed to register them. A full cycle for a new attempt requires her own observation of Pod and signature. [Testing in PostgreSQL](../releaseadmission/README.en.md#попытка-принятой-операции) · [Experience code on Kubernetes API](../../internal/aprime/adapters/secureworkload/command_evidence_envtest_test.go)

<a id="издатель-и-argo-cd-во-время-удаления"></a>

### Publisher and Argo CD at the time of removal

The administrator sends DELETE with UID and `resourceVersion` read CR. The local API exhibits `deletionTimestamp` and holds the object on the test finalizer. The individual client who sent the previously read `/status` receives HTTP 409. The independent GET confirms that the facility will be maintained after this failure.

The staff publisher at the initial registration v2 ended with the code 1. His account audit has one GET 200 and zero status records. When removed, the generation increased from 1 to 2. Therefore, test environment separately checks for v1 registration failure on the same UID and the actual 2 generation. The archive signature is checked in this control, and the publisher stops again after one GET. After removing the finalizer test, the publisher receives a GET 404. If you create a CR with the same name, the old publisher sees the new UID and leaves the status blank.

CLI Argo CD 3.6.2 for active CR returns `Healthy` with historical validation time. After DELETE, it returns `Progressing` and `Pending deletion` with the name finalizer. The Lua rule, which returns `Healthy`, gives the same result when removed. In a separate fixture, the CR removed with the condition `AttentionRequired` also receives `Progressing`. For diagnosis, the CR itself and the state of operation in PostgreSQL are read. [Synchronous acceptance check](../releaseadmission/README.en.md#удаление-cr-при-открытом-допуске) · [Observations API, CLI and OBD](../../docs/secureworkload-retain-2026-11-26.json)

<a id="сохранение-существующего-deployment-при-удалении-cr"></a>

### Preserve existing Deployment when removing CR

The complete Docker run includes `TestRetainExistingDeploymentEnvtest`. In the `gate` variable, write down the path to the `gate` subdirectory from the output report directory. To repeat the reconciliation is enough saved JSON files and Python.

```sh
python3 -I -B conformance/gitopshealth/check-retained-deployment.py "$gate/existing-deployment/capture"
```

In the private Kubernetes API, the preparatory role creates a `Deployment test-ns/application` with zero replicas. At this point, GET `SecureWorkload test-ns/release` returns 404. CR is then created and the publisher publishes its historical status. During removal, CR retains the test finalizer. test environment filmes it, waits for 404 to respond to GET CR and creates a CR with the same name. The newly created CR has another UID.

| What's happening? | Criterion |
|---|---|
| Object before removal, during deletion, before removal of finalizer, after disappearance and after re-creation of CR | Five 200 responses from one Deployment. Coinciding with UID, Generation, `resourceVersion` and all of `spec`, which API returned when creating with default values. |
| Rights and Amendments to API | The preparatory role has one POST 201. GET gives a different name to an individual reader, 403. In a full audit of Deployments and their sub-resources, only six GET s are present in `test-ns` after preparation. Each of the five successful responses is matched to the API event over `Audit-ID` and the query interval. |
| Possession | Deployment lacks `ownerReferences`, the `argocd.argoproj.io/tracking-id` abstract and the `app.kubernetes.io/instance` label. The owner's annotation from fixture is preserved. |

The `capture` catalog contains the original answers, the complete `deployments.audit.jsonl` and the result of `retained-deployment.json`. A `test-retained-deployment.py` full run check changes individual copies of the records and expects failure, including with another UID, image change and an excess rejected PATCH. Envtest runs kube-apiserver and etcd here. The actions of the Kubernetes garbage collector, the prune of the real Argo CD and the automatic decision to remove finalizer require separate testing. [Results of experience](../../docs/secureworkload-existing-deployment-2026-11-26.json)
