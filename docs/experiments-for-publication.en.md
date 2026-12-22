# NeGNU SHUE. Experiments to verify the deployment and delivery of revocation trust

<details>
<summary>In other languages</summary>

[Русский](experiments-for-publication.md) · **English** · [简体中文](experiments-for-publication.zh-CN.md)

</details>

<a id="a-эксперименты-по-проверке-развёртывания-и-доставке-отзыва-доверия"></a>

Material for the article, presentation and oral report. Experiments were carried out on the 26 November 2026 year inclusive, branch `main`, HEAD `947e2c3bed07708831ad17369fe62114135812e1`. Two Tor client edits are included in this commit. test environment, the status publisher and part of the regression checks are in the work tree on top of it. snapshot `d15004d3c2e0077ca194351bf67e151c239f0911` was used for customer comparison. All times of experimentation in this document are given in UTC.

**The main result.** Available HTTPS service continued to give away the old signed state after the publication of revocation. At a predetermined 20 second freshness limit, the client stopped confirming current trust via **15 seconds after publication**. The revocation itself received the **18 seconds**. After accepting revocation, a restart with the recovered old copy of the file also gave up while the independent checkmark was maintained. These numbers are obtained with a manageable clock and a predetermined delivery schedule. Client and source log (local run file `tmp/gitops-issued-7se8_t73/logs/worker-and-revocation.txt`)

**Second result.** In the original version, the publisher allowed to assign `SecureWorkload` the status of `Verified` for transaction identifiers and string digest. After the change, the publisher checks the signed envelope, receipt records and pre-registered resource binding. This archived result led to one successful PUT in `/status`. Eight rejections ended before the first PUT. CLI Argo CD showed for the accepted result `Healthy` with the exact time of historical verification. Initial regression failure (local run file `tmp/gitops-issued-7se8_t73/logs/baseline-red.log`) · Journal API (local run file `tmp/gitops-check-asQJIn/gate/secureworkload-envtest.stdout.txt`) · Conclusion Argo CD (local run file `tmp/gitops-check-asQJIn/gate/argocd-issued-health.stdout.txt`)

<a id="1-какую-задачу-решает-a"></a>

## 1. What problem does NeGNU SHUE solve?

Once a Kubernetes resource request is submitted, the response may be lost. Repeating the command at this point requires a separate decision. Even if the Pod exists, questions remain about its image, observation time, signer credentials, and the relevance of revocation information. NeGNU SHUE links the release request, the specific attempt and the signed surveillance. The recipient retains its own expected release parameters and trust keys. [Architecture and entry points](../README.en.md) · [Contract of Independent Consumer](../conformance/podoutcomeverify/README.en.md)

| Member | What kind of testimony does it give? |
|---|---|
| Admission, Guard and Executor | Accept the permitted intention, fix the plan, effect and attempt. Before possible sending, the corresponding state is recorded in the journal. |
| ObservationWitness | With separate credentials, reads the state of Kubernetes and signs the observation. For the Pod profile, the image, physical purpose and observation period are taken into account. |
| Signed the result and OperationStore | After checking the fixed bytes, a signed DSSE envelope is formed. The receipt record contains AttemptID, digest payload and envelope, write time and envelope itself. |
| Historical consumer | Verifies independent expectations, Outcome ECDSA P-256 signature, Witness signature and Ed25519 platform qualifications, as well as deadlines for the explicitly predetermined `AsOf` moment. |
| Consumer current trust | In addition, it checks the freshness of information, the current record of the policy and the independent control mark - `floor`. This allows you to recover an older local file. |
| Publisher of Status and Argo CD | The publisher maps the result to the cluster, namespace, name, UID and generation CR and records `/status`. Argo CD calculates the displayed state from already recorded fields. |

For a historical profile, `CISuccess=true` means successfully validating a specific request for a given time. `CurrentTrust=false` is included in this result. `Ownership=unbound` and `EffectHistory=unknown` maintain their observational boundaries. According to the Pod, it is impossible to attribute its creation to a specific performer. If you fail, the current CLI will terminate the work with the error and leave the stdout empty. In the test logs, a `CurrentTrust=false, refused=true` entry indicates this failure. [Verification regimes](../conformance/podoutcomeverify/README.en.md)

The review took into account the distribution of responsibility in the Go code. `application` packages describe the script rules and interfaces it needs. `adapters` works with PostgreSQL, network and Kubernetes, while `bootstrap` loads the explicit configuration. The status publisher uses an existing verifier. The new feature did not require a copy of the cryptographic protocol or SQL signing authority. Import destinations are checked by an architecture test in a general run. [Accepted package boundaries](wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · [Import verification](../internal/architecture/architecture_test.go)

<a id="2-какие-эксперименты-составляют-работу"></a>

## 2. What experiments make up the work

| Series | Environment and origin of data | What can be measured |
|---|---|---|
| Observation of Resources, 29 October | Archival run with kind and disposable PostgreSQL, 23 started requests | Time from challenge to signature verification, the outcome of each request |
| Safeguarding the solution after a failure, 11 November | Archival test environment with kind, separate PostgreSQL and independent magazine anchor | Number of Actual Creates in API Audit When Recovering the Journal |
| Delivery, queue and TLS, 20 – 25 November | Go client, PostgreSQL wire protocol test storage, local SOCKS5 and HTTPS. Python and Rust servers, the curl control client | Claim, task and recipient states, dial and DNS attempts, TCP, SOCKS CONNECT, GET and HTTP bytes |
| revocation and report ownership | Managed delivery clock. Two independent sets of public documents from previously operating training clusters for signature verification | Moments of publication, first refusal and receipt. Acceptance and Refusal at Your Own and Other Roots |
| Publication of status, 25 November | New local kube-apiserver and etcd in Docker, test CRD, staff CLI Argo CD. The source of the positive result is archival DSSE | Answers to PUT, resource versions, generation change and UID, status and text derived by CLI |
| Model and scanning | The final model of DispatchGate in TLC. Separate reports Go, RustSec and Kubescape | Properties of given model configurations and finding specific versions of scanners |

In delivery experiments, the `tor_exit_tls` profile accessed a single fixed HTTPS service via local SOCKS. The SAM test inputs were used for I2P experiments. In these runs, the public Tor and I2P nodes did not start. The public overlay, the workload cluster and the Argo CD controller as part of the operational deployment require their own measurements. [Local test environment](security-local.en.md) · [Real overlay acceptance status](wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.en.md)

<a id="модель-угроз-использованная-в-опытах"></a>

### Threat model used in experiments

| What could happen? | Conditions of experience | Sign of violation |
|---|---|---|
| revocation delivery is delayed | The replica is available and can give the previous correctly signed bytes. Signature keys are retained by the owner | Consumers still give out current trust beyond the established freshness limit |
| The recipient is presented with a report of another cluster | The other registration has the right to sign its own report. The auditor is given the keys and purpose in advance. | The auditor accepts this report for his registration |
| Local state rolls back. | The previous file is restored, an independent check mark is saved. | The previously adopted revocation ceases to operate |
| The publisher was given an unconfirmed or outdated record. | An unsigned projection, an unconsistent receipt or a previous generation result is submitted to the entrance. | This entry reaches the status subresource as `Verified`. |

Failures were caused by the replacement of one testable condition in its own test environment, and the state before and after was recorded separately. Compromising a root key, independent floor or Kubernetes administrator requires a different model. [Project model of threats](wiki/records/handoff/THREAT-MODEL-2026-10-22.en.md)

<a id="3-независимость-наблюдения-и-восстановление"></a>

## 3. Independence of monitoring and recovery

Archival experience 29 October: 23 request. For the existing object, 10 of valid signed observations from 10 was obtained, for the missing one, also 10 from 10. Three more controls each changed the key, payload type and signature. Each was granted `invalid` status. The valid signature under the result "absent" confirms the verified observation of absence in this profile. Summary of experience (local run file `tmp/observation-metrics-live-20261029-run1/analysis/summary.json`)

| Observation | n | Minimum, ms. | Mediana, ms. | p95, ms | Maximum, Ms. |
|---|---:|---:|---:|---:|---:|
| Subject present. | 10 | 324,250 | 355,546 | 413,139 | 413,139 |
| Object missing | 10 | 314,044 | 351,078 | 454,292 | 454,292 |

Time is measured from the labels of one PostgreSQL from `issued_at` to `checked_at`. The interval includes material collection, running one-time processes and orchestrating test environment. All 20 points of two positive groups with a dedicated median are suitable for the graph. With ten observations in each group, the p95 of this report coincided with a maximum. The end-to-end deployment delay and frequency of erroneous resending were not measured by this profile. Primary lines of CSV (local run file `tmp/observation-metrics-live-20261029-run1/analysis/samples.csv`)

Another archival experience tested the effects of recovering a shipping log. Four independent PostgreSQL s served OperationStore, the current policy record, the shipping log and its anchor. Prior to recovery, two permitted requests were given one HTTP 201 each with different UID. The rollback journal was detected at an independent mark. After three further attempts, API still contained two Creates. The condition for transferring the output to another system is the safety of an independent anchor. This experience provides a separate example of the practical meaning of an external checkpoint. [Conditions and results of the archival test](wiki/records/handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.en.md)

<a id="4-отказ-до-сети-и-проверка-транспорта"></a>

## 4. Refusal to the network and inspection of transport

<a id="r1-сохраняется-ли-задание-при-ошибке-маршрута"></a>

### R1. Whether the task persists in case of route error

The well-known 7 revision task, snapshot `ab000000-1111-1111-1111-111111111111`, was placed in the queue. Called a regular `run-next` through the work profile download. A separate `status` request checked the availability of the queue itself. The worker path passed through pgx and a test implementation of pgwire in memory. [Journal before and after client corrections](../scripts/security/testdata/spki-lab/reference-output.jsonl) · Repeat. 25 November (local run file `tmp/gitops-issued-7se8_t73/logs/worker-and-revocation.txt`)

| Conditionalities | Readings worker/Claim | Status of the same line | Status of the recipient |
|---|---:|---|---|
| Original client, empty SOCKS address | 1 / 1 | queued → claimed | Requirement to keep the queue violated |
| Fixed client, empty SOCKS address | 0 / 0 | queued → queued | Position 1 → 1, digest checkpoint coincided |
| Corrected customer, completed registered address | 1 / 1 | queued → claimed | The position of 1 → 1 at the test stage |

The same negative result was obtained with the old digest route and with a filled address with someone else's digest. positive control establishes the attainability of the Claim stage. Successful completion of delivery was tested by individual experience. For neighboring profiles, the direct/SAM early validation and I2P certificate term have also been fixed. In the archived offline I2P set, 69 performed the required named tests and subtests. Neighboring profile corrections (local run file `tmp/security-fix.HDcdUc/report.md`)

Control of PostgreSQL 18.6 clarified the consequences of the original error. On the `d15004d3` revision with an empty SOCKS address, the database confirmed one Claim and one report. The task moved from `queued` to `attention_required` before the first TCP proxy connection. On the working version with the same set of experience, the database registered zero SQL-commands worker, and the task remained in the queue. In both cases, the process returned the 1 code. For a slide, it's worth showing these two identical codes next to two different queue states. [Table of observations and positive control](security-local.en.md#r1-на-postgresql)

On successful connection, both recipients made one GET to the same service. The first received the still-current signed 3 revision when asked for revocation revision 4. The queue moved to `attention_required`, and checkpoint remained on the 1 sequence. The second received the exact revocation, the queue went to `completed`, PostgreSQL and the local file saved identical bytes on the 2 sequence. For a slide, you can put two identical network metrics next to each other and two different save results. [Observations on the three processes of each recipient](security-local.en.md#доставка-подписанного-отзыва-на-postgresql)

In a separate experience, the in-house auditor first confirmed the same report in current mode. Then worker for one GET received revocation. After restarting PostgreSQL, recovering the old file saved the failure. The recovery role read the signed state from the database twice and returned the exact revocation bytes to the file. Another recipient at the end of the experience still received the same report with the same old file and a consistent mark in his database. And you can show these last two solutions next to each other. [Team results and withdrawal boundaries](security-local.en.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла)

In a pairing experience 26 In November, the two recipients simultaneously lost a common policy database. Both have stopped confirming the same fresh report. While the database was stopped, only the first received a signed revocation on HTTPS. After restoring the policy, the first again refused, and the second confirmed the report for 28, 056 with the end of the term. For the slide, two lines are suitable with the decisions of both recipients before, during and after the stop. [Time, receipt and PostgreSQL observations](security-local.en.md#остановка-бд-политики-при-доступном-https)

<a id="r2-на-каком-этапе-отвергается-сертификат-читателя"></a>

### R2. At what point is reader certificate rejected?

For current, future and expired certificates, a single reader key was used, agreed upon by CA and the assignment of ClientAuth. For each certificate, `CredentialDigest` was calculated from its own DER. This procedure allows you to check the validity period. The original client had both invalid certificates passed `Open`, then `Fetch` reached the proxy. In each case, there was one TCP connection, one CONNECT and zero GET. [Reference measurements](../scripts/security/testdata/spki-lab/reference-output.jsonl)

| Server and reader certificate NeGNU SHUE, 25 November | Verification of UTC | NotBefore → NotAfter UTC | Attempts SOCKS / Directly / DNSStart | Proxy TCP/CONNECT | The GET server / bytes |
|---|---|---|---|---|---|
| Python in force | 13:26:41.367512 | 24 Nov 13:26:41 → 26 Nov 13:26:41 | 1 / 0 / 0 | 1 / 1 | 1 / 237 |
| Python, future | 13:26:42.007252 | 26 Nov 13:26:41 → 27 Nov 13:26:41 | 0 / 0 / 0 | 0 / 0 | 0 / 0 |
| Python, expired | 13:26:42.111369 | 23 Nov 13:26:41 → 24 Nov 13:26:41 | 0 / 0 / 0 | 0 / 0 | 0 / 0 |
| Rust in force | 13:32:43.963519 | 24 Nov 13:32:43 → 26 Nov 13:32:43 | 1 / 0 / 0 | 1 / 1 | 1 / 237 |
| Rust, future | 13:32:44.683286 | 26 Nov 13:32:43 → 27 Nov 13:32:43 | 0 / 0 / 0 | 0 / 0 | 0 / 0 |
| Rust, expired | 13:32:44.787695 | 23 Nov 13:32:43 → 24 Nov 13:32:43 | 0 / 0 / 0 | 0 / 0 | 0 / 0 |

In both negative cases, the client returned the `Open` error and the 2 code. The tool further logged zero `net.Dial` calls and IP search functions during the process. The DNSStart and connection attempt counters are given only for the instrumented NeGNU SHUE. The curl has a completion and observation code on the proxy and server. Primary routes NeGNU SHUE / Python (local run file `tmp/gitops-issued-7se8_t73/logs/tls-aprime-python-final.txt`) · Control NeGNU SHUE/Rust (local run file `tmp/gitops-issued-7se8_t73/logs/tls-aprime-rust-final.txt`)

<a id="как-установлена-причина-нулевого-http"></a>

### How to determine the cause of Zero HTTP

Within one launch, the address SOCKS and HTTPS were stored. For a pair with the B key, the server used one certificate, changing the expected key. The table shows the HTTP query bytes received after TLS. The volume of TLS traffic and the volume of response to GET have a different meaning.

| Chance. | Participants | TCP / CONNECT | GET / bytes | Observable outcome |
|---|---|---:|---:|---|
| enrolled, server A and pin A | NeGNU SHUE/Python or Rust | 1 / 1 | 1 / 237 | Staff response accepted |
| other_key, server B and pin A | NeGNU SHUE/Python or Rust | 1 / 1 | 0 / 0 | The customer registered one SPKI verification failure, code 3 |
| other_key_control, same server B and pin B | NeGNU SHUE/Python or Rust | 1 / 1 | 1 / 237 | Exchange with the same service has been successful |
| no_reader | curl/Python or Rust | 1 / 1 | 0 / 0 | The server requires a client certificate, the curl ended with 56 code. |
| tls_version_control | curl/Python or Rust | 1 / 1 | 0 / 0 | Refusal to approve version, code 35 |
| enrolled and other_key_control in the control profile | curl / Python | 1/1 in each case | 1/132 in each case | With another pin in `other_key` – 0 GET, 0 bytes and 90 code |

The old test environment certainly waited for `accept()` and recorded the constant `socks_connect=1`. Therefore, the correct access of the client to the network led to `TimeoutError`. Now the observer waits for the completion of the process and reads out the queue of the compounds received by the nucleus. Separately, the expected profile failure, start error, freeze and excess connection are checked. In a control experiment, one and two GET s on the same connection yielded 94 and 188 bytes, respectively. In another control, an incompatible version of TLS yielded zero GET and zero pin failure events. test environment rejected this experience as a confirmation of SPKI denial. Self-testing, 23 test (local run file `tmp/gitops-issued-7se8_t73/logs/security-tools.stderr.txt`) · Control of GET (local run file `tmp/predeploy-69_nbrd7/logs/double-final.log`) · Controlling the cause of TLS (local run file `tmp/predeploy-69_nbrd7/logs/tls-cause-final.log`) · Results curl (local run file `tmp/gitops-issued-7se8_t73/logs/tls-curl-python.txt`)

<a id="5-отзыв-при-доступном-https-и-защита-от-отката"></a>

## 5. revocation with available HTTPS and protection against rollback

The beginning of model time is 9 November 2026, 21:00:00. The consumer has signed the active states Outcome and Witness. The window of validity of each signed document is 30 seconds. The local freshness limit of `MaxSnapshotAgeMilliseconds` is 20 000. Prior to the update, the replica gives a signed revision of 3 (`active`), then an revision of 4 (`revoked`). On the edge of freshness, the customer is still successfully getting an old HTTPS revision. In a separate control, at 30 seconds, the same evidence passes at +20 seconds. [Methodology and controls](trust-revocation.en.md)

| Event concerning 21:00:00 | Late delivery | Early delivery |
|---|---:|---:|
| revocation event at source | + 4 with | + 4 with |
| Signed revocation published | + 5 with | + 5 with |
| Latest test with current trust | + 19, 999999999 with | + 8 s prior to adoption |
| First refusal to confirm current trust | + 20 with | + 8 s after adoption |
| Receiving and Accepting revocation | + 23 with | + 8 with |
| From publication to first refusal | **15 with** | **3 with** |
| From publication to receipt | **18 with** | **3 with** |

After the adoption of revocation, the outer floor advanced from 4 to 5. A separate process rejected the report after the restart. The restoration of the former `head.json` with the active state and the 4 mark also gave up. The early case is especially important for the article – in + 8 with the old file still fresh. A control process with an agreed active file and floor 4 confirmed trust at the same time. The boundary of protection here is the preservation of an independent floor. Simultaneous rollback file and this external source is not covered by this experience. Primary journal of both schedules (local run file `tmp/gitops-issued-7se8_t73/logs/worker-and-revocation.txt`)

In the queue experience, the task is assigned to the 4 revision and its exact digest. At the first GET in + 5 replica gave an revision of 3. The task moved to `attention_required`, the outer floor remained 2. Repeating `RunNext` to + 23 c did not produce a new GET. The availability of revocation is set by a separate GET control. When the first worker call was postponed to +23 s, it received a 4 revision, completed the task in one acceptance attempt, and moved the floor from 2 to 3. Therefore, 18 seconds from previous experience refer to the client’s planned acquisition. There was no automatic `attention_required` task recovery. Observations of the queue (local run file `tmp/gitops-issued-7se8_t73/logs/worker-and-revocation.txt`)

<a id="6-может-ли-другой-экземпляр-a-выдать-отчёт-от-имени-зарегистрированного-кластера"></a>

## 6. Can another instance of NeGNU SHUE issue a report on behalf of the registered cluster?

Two archival sets of previously released results are taken. A is the `696d5ad5f30539437c14255937643cf5e77e45bb` tree, catalogue `live-01`. B is the `b4c531179a8c83cb4f537a1cecea9f1cdc1d2861` tree, catalogue `live-03`. Each registration has its own root, Outcome signature key, cluster identifier, and expected operation. The auditor receives them regardless of the report presented.

| Presentation | Observation |
|---|---|
| A under registration A, B under registration B | Two 0 codes. In both cases, `CISuccess=true`, `CurrentTrust=false`, and `ObservedState=fields_match`. |
| B under registration A, A under registration B | Two 1 codes, stdout in both are empty. |
| Own report changed only expected `clusterIdentity` | Withdrawal of the 1 code in each registration. |
| Same DSSE payload and same signature, only the OpenSSL key changes | Both of their signatures are verified. Both cross combinations rejected. |

Key control separates the reason for the refusal of the signature from the differences in the timing and purpose of the two releases. The educational copy of the program is able to issue certificates for its registration. The use of such certificate on behalf of another verified registration is refused, provided that the keys are kept safe and delivered independently and for the intended purpose. Complete inference of two profiles (local run file `tmp/gitops-issued-7se8_t73/logs/historical-clusters-final.txt`)

<a id="7-что-получает-argo-cd-от-подписанного-результата"></a>

## 7. What does Argo CD get from a signed result?

In the new experience, the existing historical verifier is used. The publisher, at each match of UID and generation, checks the original DSSE bytes expected by OperationID, EffectID, AttemptID, digest payload and envelope relative to receipt. The registered digest envelope is obtained from a stored copy from the consumer. The recording time is taken from the receipt database and must fall between the testimonial time and `AsOf`. The signature of the result and export of receipt have different sources of trust. In test environment, UID and generation issues a local API, and the registration is once set by fixture before publication. [Implementation](../internal/aprime/adapters/secureworkload/pod_outcome.go) · [Contract test environment](../conformance/gitopshealth/README.en.md)

Profile A's got a certificate. 10 November 13:32:05.908782, receipt recorded 13:32:07.537936 estimation given by 13:32:08.320576. Successful status has retained registered identifiers and digest `sha256:499291f72297d8df4c9a9a2e0d862397d8cb9bb1a28d81ccdf6c118aa46c5e29`. The `boundTarget.uid` field was missing. Reconciling the same receipt saved one entry in API.

The original regression fed unconfirmed write directly to the publisher's input. For this input, the result is reproduced. The ability to call it on behalf of an external user through a working cluster in the experience materials has not been established.

| snapshot one experience | Generation CR / Status | ResourceVersion | CLI Argo CD |
|---|---:|---:|---|
| Prior to admissible publication | 1 / missing | 227 | Progressing |
| Accepted its own signed result | 1 / 1 | 228 | Healthy, in text `2026-11-10T13:32:08.320576Z (historical assessment)` |
| Changed spec. | 2 / 1 | 229 | Progressing |
| Same name after deletion, new UID | 1 / missing | 231 | Progressing |

The eight rejections included a foreign report, changing one byte of signature to count external digest, replacing AttemptID receipt, digest payload, digest envelope, writing time after evaluation, lack of time and someone else's digest independent registration. In each client, the expected error was returned, the HTTP observer registered zero PUT, a separate Administrator reading confirmed the status no. In role control, five prohibited operations gave HTTP 403. In a parallel generation change experiment, an outdated record yielded HTTP 409. After losing a response to an already accepted PUT restart, the PUT was retained in the journal. API magazine and rejections (local run file `tmp/gitops-check-asQJIn/gate/secureworkload-envtest.stdout.txt`) · Four snapshot s with signature (local run file `tmp/gitops-check-asQJIn/gate/argocd-issued-health.stdout.txt`) · Five snapshot checks of transport records (local run file `tmp/gitops-check-asQJIn/gate/argocd-envtest-health.stdout.txt`)

Application deployment still requires a trusted source of long-term CR communication with the operation and the issued envelope. In a 028 migration, reading receipt requires the role of a signer. Here the publisher received a public export. The status retains the last published observation. There is a separate review for current trust. [Consumer regimes](../conformance/podoutcomeverify/README.en.md) · [Reading rights receipt](../sql/operationstore/028_pod_outcome_signing.sql)

In preparation for the first cluster trial, Kustomize 5.8.1 assembled one CR for Git and four facilities for the administrator. In the collected `argocd-cm`, the `timeout.reconciliation` parameter was preserved. With this file, CLI Argo CD 3.6.2 obtained the expected state on 17 model objects and nine saved snapshot previous experience. For example, the signed result for generations 1/1 obtained `Healthy`, after the generation change to 2/1 – `Progressing`. When removing the name restriction from the role, adding `status` to Git, or replacing existing settings instead of merging, regression detected each change. In the absence of the original ConfigMap, the assembly ended in error. In this experiment, Kustomize and CLI output were observed when the container network was disconnected. [Methods.](../conformance/gitopshealth/README.en.md#подготовка-манифестов-без-кластера) · Refusal controls (local run file `tmp/status-rehearsal-0g6ub32u/logs/sensitivity.jsonl`) · Status of the signed result (local run file `tmp/status-rehearsal-0g6ub32u/logs/issued-snapshots.jsonl`)

<a id="первая-публикация-и-повтор-на-одном-объекте"></a>

### First publication and repetition on one site

26 In November, a separate set was assembled on the local Kubernetes API 1.37.0 в Docker With the external network disconnected. Before the start of the publisher, test environment registered the `test-ns/release` resource of the 1 generation and the historical envelope A. Two separate processes worked with UID `493df842-f2c0-438b-bc66-f255cffec2a0`. The first received receipt `updated`, the API audit recorded GET 200 and PUT /status 200. The PUT event specifies the version before the `221` recording. An independent reading has brought back the `224` version. Repeat received `unchanged`, audit recorded one GET 200, version remained `224`. The contents of `spec` are preserved, the read status corresponds to the verified envelope on `2026-11-10T13:32:08.320576Z`. Both processes ended with the 0 code. Journal of the first launch (local run file `tmp/status-replay-k4xqtbp7/targeted/status-replay/capture/first.audit.jsonl`) · Repeat log (local run file `tmp/status-replay-k4xqtbp7/targeted/status-replay/capture/replay.audit.jsonl`) · [Methodology and boundaries of the result](../conformance/gitopshealth/README.en.md#сверка-первой-записи-и-повтора)

For a slide, you can show three states next to each other -- before publication, after publication, and after repetition. Under them, specify the number of publisher entries in the two audit windows – **1 and 0**. UID binds snapshot to a single object. The time in `Verified` refers to the archival evaluation of the signed result. This experience checks the repetitiveness of posting status on temporary API. The end-to-end operation of components on the target cluster remains a separate experiment.

In the second run, the overall set of 23 tests was successful. For the new UID `d88dc511-1514-4f07-ab95-694fc8b280a1`, the same observations were repeated. Substituting the archive snapshot of another UID gave the code 1, removing the repeat audit window - the code 2. To transfer links to primary data, unpack the kit in `tmp/status-replay-k4xqtbp7/` from the project root. General run (local run file `tmp/status-replay-k4xqtbp7/logs/gate-summary.json`) · Pack with patch, snapshot and audit (local run file `tmp/status-replay-k4xqtbp7/status-replay-results.zip`)

<a id="из-каких-данных-издатель-восстановил-результат"></a>

### What data did the publisher restore the result?

For the two archival launches, the `aprime-pod-attestation-read` process stdout has been preserved, which read the accepted certification from OperationStore. Each file takes up 263 246 bytes. Prior to the change, the registrar received a flat receipt signature and ended with a 1 code when transmitting a stdout historical reading. When retested for each cluster, the two new verifier processes yielded the same result as their original receipt. With the second cluster report, both cross-registrations returned the 1 code and the empty stdout.

| Archival profile | DB time, UTC | Time of Historical Assessment, UTC | What the verifier confirmed. |
|---|---|---|---|
| A | 10.11.2026 13:32:07.537936 | 10.11.2026 13:32:08.320576 | Signature, expected work and identity of attempt A |
| B | 10.11.2026 14:31:33.726819 | 10.11.2026 14:31:34.575798 | Signature, expected work and identity of attempt B |

In the local API report A published for UID `90e2a278-2d9d-409b-9b79-900cea1161ad`, generation 1. The first process was performed by GET and PUT in `/status`, the resource version changed from `221` to `224`. The second process was performed by one GET, the version is preserved. All three requests received HTTP 200.

In both cases, `CISuccess=true` and `CurrentTrust=false` were obtained. To verify the rights, a separate empty PostgreSQL 18.6 database was raised. The publisher's learning user received `42501` on the read function call. The registered signatory went as far as searching for the missing attempt and received `23514`. The publisher of local Kubernetes API receives the file through a trusted registration. In this experience, UID and the generation of the operation are assigned by the organizer test environment. To conclude about automatic binding in the cluster, you need a record of the first reception of CR. [Stage-by-stage observations](status-store-read-2026-11-26.json) · [Order of repetition](../conformance/gitopshealth/README.en.md#права-на-чтение-квитанции)

<a id="где-впервые-фиксируется-принадлежность-операции-ресурсу"></a>

### Where for the first time fixed the ownership of the operation resource

In the 035 scheme, the reception knew the target of Deployment. On a separate PostgreSQL with accurate migrations from the original revision, the call to read the connection to CR ended with the code `42883`. In the 036 scheme, a trusted acceptance receives UID, the generation and specification from the API observation. Independent release authorization specifies the cluster, namespace, name, query and expected digest specification. In the normal path, the signature reverts Go, and PostgreSQL captures the intent and origin of CR in a single transaction. Operation ID appears at the subsequent fixation of the plan.

| Experience segment | Where data are from | Observation |
|---|---|---|
| Two servings for the 1 generation | Two mTLS acceptance processes, then PostgreSQL string counting | Both challenges are successful. One CR entry, one intention, one acceptance event, 0 operations. |
| Plan for the 1 generation and a new release for the 2 generation | GET one name in Kubernetes API and reading PostgreSQL plans | UID is the same. The 1 generation has `430ec5eb-01b7-43c8-9f81-f414e4374787` operation, and the 2 generation has `6c8dc5bf-f977-4bb7-966a-d2250f1b1009`. Both are read in their own audits. |
| Remove and re-create with the same name and specification | Third GET API, repeating the first authorization and database reconciliation | New UID. Failure `23514`. The number of CR operations and records has been preserved. |
| Regular acceptance wins competitive record | Two separate LOGIN, `pg_blocking_pids`, state before and after COMMIT | BD saw a pending transaction. The usual reception added one intention. The number of connections to CR remained equal to two. |

On the slide, you can arrange three events in order of observation. The GET resource is known as UID. In an acceptance transaction, the database assigns UID to the intent. When creating a plan, Operation ID appears. The experiment used local API and a training specification with two fields. In order to infer the result of a new operation, a signed observation of its own attempt is required. [Primary measurements and versions](secureworkload-first-intake-2026-11-26.json) · [Teams and conditions of experience](../conformance/releaseadmission/README.en.md#первая-приёмка-secureworkload)

<a id="как-проверить-что-опубликован-результат-именно-этой-попытки"></a>

### How to check that the result of this attempt has been published

Let’s present two releases for the `test-ns/release` resource. Kubernetes gives one UID generation 1 and 2. The name of the resource is the same, but each accepted release has its own operation. In the PostgreSQL 18.6 experience, for each generation, worker did offer a try. The reception separately read her ID from the 037 scheme. The party publishing the status received only public materials.

| What should be shown on the slide | Where the event was observed | Result |
|---|---|---|
| Changing the accepted generation | Repeat one SQL call with the same Attempt ID and session | Before the change of generation, DB returned the previous ID. After the shift, the previous operation received `superseded`, a repeat was rejected with `23514`. The shipment remained `not_committed`. |
| For the new issue presented previously issued receipt | Table receipt, separate LOGIN signatory and staff registrar | In the database at the new attempt 0 receipt. When fed a saved alien receipt, CLI returned the 1 and 0 stdout bytes code, although the cluster, namespace, name, UID and generation for display matched. |
| Agreed archival result | Save scheduler and worker responses, independent expected fields, signatures, and separate receipt | Registration was completed for both archive sets A and B. When only receipt was replaced with a second-set document, both tests failed. This is a historical estimate with `CurrentTrust=false`. |
| Record the result A in local API | Dedicated Publisher and GET Administrator Audit | The first call gave one PUT status, the second only GET. When you change the file, you try to request the publisher 0. After re-creating the resource with the same name, one GET and 0 PUT were recorded. |

Text for the report. “The first attempt has a record in the database, but no signed result yet. We presented the registrar with an old authentic report for the same name and saw a rejection. They then took a consistent archive set and traced one record back to the Kubernetes audit. Old kits precede the UID resource accounting, so to show the historical result of UID and the generation assigned local API. To measure the entire path of a new release in time, you will need to run Pod, an independent witness and signatory, for its attempt. [Initial observations, versions and boundaries of experience](secureworkload-attempt-publication-2026-11-26.json) · [Repeat technique](../conformance/releaseadmission/README.en.md#попытка-принятой-операции)

<a id="что-происходит-с-работником-при-удалении-объекта"></a>

### What Happens to worker When Removing an Object

For one UID, test environment synchronized local Kubernetes API and PostgreSQL 037. Prior to DELETE, worker received a session for the adopted plan. He proposed the first attempt when `deletionTimestamp` had already appeared, and the publisher had already refused to write the status. The finalizer test held the object until the measurement was completed.

| Event. | Who watched? | Result |
|---|---|---|
| The publisher has read the deleted CR | Audit Kubernetes API | One GET 200 and zero status records. The actual generation registration test yielded the same result. |
| worker tried to make an attempt. | PostgreSQL while CR was available for GET | The number of attempts increased from 0 to 1. Operation remained `active`. |
| Authorized role closes admission | PostgreSQL, the same UID and operation | Operation became `cancelled`. Old and new worker requests have been rejected. The attempt remained `proposed`, the observation of the effect - `not_checked`. |
| Checked display of the same CR | CLI Argo CD 3.6.2 | Prior to DELETE, `Healthy` was displayed with the historical verification time. It was followed by `Progressing` with the name finalizer. |

This result can be explained on defense as follows. We first matched two journals with one UID. The publisher stopped writing the status immediately after reading the object being removed. At the same time, worker was able to make a try. Only a separate security clearance team stopped his new requests. The fate of the target Deployment was not observed in this experiment.” [Events, Versions and Limitations](secureworkload-retain-2026-11-26.json) · [Repeat command](../conformance/releaseadmission/README.en.md#удаление-cr-при-открытом-допуске)

<a id="как-момент-отмены-меняет-результат"></a>

### How the moment of cancellation changes the result

The two launches used the same profile and different disposable instances of API and PostgreSQL. In each of them, Guard checked the signed release of the new CR. worker reserved a try. In one launch, before the removal of CR managed to fix the send marker. The order of transactions is set in the database itself by PID of the waiting performer and PID of the cancellation role.

| Observation | Cancellation to marker | Cancellation after marker |
|---|---|---|
| Two magazines and budgets | One ID reserve, marker 0. One unit is reserved for attempt and contact, written off 0. | One ID marker in both journals, one `unused`. Each budget counted one unit. |
| Reply to the performer after COMMIT cancellation | Marker creation denied. Operation `cancelled`, attempt `reserved`. | Performer's reading denied. The operation saved `indeterminate`, the attempt - `may_have_been_sent`. |
| Deployment requests | Three GET target names were given 404. Changes to the 0 audit. | The same result with the already written off contact budget. |

Two snapshot magazines with one signature are suitable for the slide. “If the cancellation was the first, the perpetrator did not receive the marker. If the marker is already fixed, the cancellation stops further work, but the outcome of the attempt remains uncertain. Even the budgeted contact in this experience was accompanied by zero Deployment change requests. Existing Deployment and the permit already issued are discussed in separate experiments below. [Procedure and criteria](../conformance/releaseadmission/README.en.md#закрытие-допуска-до-и-после-маркера) · [Figure data](secureworkload-dispatch-2026-11-26.json)

<a id="видит-ли-исполнитель-выданное-разрешение-во-время-удаления"></a>

### Does the Contractor See the Permit Issued at the Time of Deletion

In PostgreSQL, test environment received a one-time resolution for the famous attempt. A reader on Go has confirmed his ID in the new process. After the deletion mark of the original CR appeared, another process saw the same ID. When the authorized role explicitly closed the clearance, the pending SQL request received `23514`, and the new reading through Go ended in denial. Both records of the issue journal are preserved. [Measurements, codes and identifiers](secureworkload-authorized-2026-11-26.json)

And you can show three lines on the general time axis on this slide. In the CR line, go “active → removed → disappeared”. In the database line go "issued → the same ID → reading rejected". In the string of the target Deployment, three GET s with the answer 404. In the speech, it is important to name the source of the cancellation - a separate request for a role in PostgreSQL. The fourth GET in the audit checked the boundary of the reader's rights on another name and received 403. positive control of the auditor himself in another run recorded the creation of Deployment with the code 201. [Methods.](../conformance/releaseadmission/README.en.md#удаление-после-выдачи-разрешения-в-postgresql) · [Record control in API](secureworkload-existing-deployment-2026-11-26.json)

<a id="успевает-ли-отмена-остановить-исполнителя-после-tls"></a>

### Cancellation stop performer after TLS

For the slide, two lines will fit with a common starting point “TLS is set, resolution is used”. In the first line, PostgreSQL confirmed the explicit cancellation, the next reading of the same process received `23514`, the API audit recorded a zero POST. In the control bar, the resolution remained open, API registered one POST 201, an independent reader received the same UID. The same receipt was rejected. [Timeline and identifiers](secureworkload-inflight-2026-11-26.json)

This experience can be described in the report as follows. We stopped the same transport before we recorded HTTP. When the base had already seen the cancellation, the client was terminated and Deployment was missing. With open admission, the same client certificate allowed one object to be created. The cancellation was initiated by a separate request for an authorised role. We measured the controller's response to deletion in the following experiment.” [Protocol and boundaries of experience](security-local.en.md#отмена-между-tls-и-записью-http)

<a id="что-делает-контроллер-когда-у-cr-появляется-отметка-удаления"></a>

### What does the controller do when CR has a delete mark?

For a slide, place three participants on one event scale. Kubernetes received DELETE and returned the resource to the controller. PostgreSQL was still showing open surgery. The second controller process read the same UID and the same version after the restart, and the database showed `active` again. Only in a separate positive control did the cancellation role close the operation. Before DELETE, the same publisher successfully recorded `Accepted` status with its ID. [Measured intervals and process numbers](secureworkload-watched-retain-2026-11-26.json)

The report will fit the phrase “We checked to see if the deletion reached the app.” The API audit saved the GET response of each process with an delete mark. The tolerance remained open in both measured windows. When a separate role closed it, the same request to the database immediately showed the change.” For this formulation, the boundaries of experience are significant - a staff status publisher, a local API, held by finalizer and two seconds of observation on the process. [Methodology and positive control](security-local.en.md#закрывает-ли-контроллер-статуса-допуск-после-delete)

<a id="как-проверили-исправление-retain"></a>

### How the Retain fix was checked

For the slide “From CR removal to clearance closure,” place the facts about one UID in three columns. In the Kubernetes column, you will find a response to GET with the deletion mark and a generation transition from 1 to 2. In the PostgreSQL column, one receipt `fixture_retain` for the previously adopted plan and the transition of the operation version from 0 to 1. In the repeat column is another PID, a new GET and a `already_closed` response with the original time. For two separate launches, sign the time from GET response to the closing record – 9, 920 and 9, 326 ms. In a single status publisher control experience, the clearance remained open until the `fixture_legacy` call. [Primary measurement and control](secureworkload-lifecycle-retain-2026-11-26.json)

Text for the statement. “We have presented the system with one object to be removed, which is pre-connected to the adopted plan. The Kubernetes audit shows when an individual reader received this UID. The database log shows when and with whose authority the security clearance was closed. After the restart, the handler read the same object and returned receipt to the first close. Even four parallel replays saved one record. finalizer test environment held the object throughout the experience. For the article, specify the number of launches and phase `proposed/not_committed`. Estimating the delivery time of an event in a working cluster will require self-measurement. [Conditions and results table](security-local.en.md#закрытие-допуска-при-удалении-secureworkload)

<a id="сохранился-ли-уже-существующий-deployment"></a>

### Does the existing Deployment still exist?

On the same type of local API, a separate role pre-created Deployment with zero replicas. After removing the old CR, its GET was given by 404 and GET by Deployment by 200. After the appearance of CR with the same name and the new UID, the reader saw the old Deployment again. All five readings matched UID, version and full specification. The audit contains one POST in preparation, five successful GET by name and one GET 403 by another name.

For the slide, you can put UID of old and new CR and one UID Deployment below them. It is worth clarifying that finalizer filmed test environment. In private API, kube-apiserver and etcd worked, and a separate reader account was used. Behavior under the current garbage collector and prune of deployed Argo CD remains beyond experience. [Time stamps and identifiers](secureworkload-existing-deployment-2026-11-26.json) · [Methods.](../conformance/gitopshealth/README.en.md#сохранение-существующего-deployment-при-удалении-cr)

<a id="8-дополнительные-проверки-и-объём-выводов"></a>

## 8. Additional checks and scope of conclusions

| Verification | Observed result | What is permissible to say |
|---|---|---|
| Two identical saved consensus Tor | In 12:10, both `fresh` and in 15:00:01, both `at_or_after_valid_until`. In both experiments, `same_signed_content` and the code 0. A separate demo found a period difference of 3600 s. | Content and timing are compared. `authority_signatures_verified=false`. The 0 code means the comparison made. [Control records](../scripts/security/testdata/spki-lab/reference-output.jsonl) · Demo (local run file `tmp/gitops-issued-7se8_t73/logs/consensus-demo.txt`) |
| Model DispatchGate, TLC 2.19 | 8/8 basic configurations, 23/23 intentionally weakened variants with expected counterexamples, 10/10 reachability witnesses, 4/4 order control | Predetermined finite sets of states and model invariants are tested. The complete TLC protocol (local run file `tmp/predeploy-69_nbrd7/model/run.json`) |
| Total Docker run from README | 18/18 stages with the code 0, at the boundaries of the stages, the reference sums of sources coincided. Included are build, vet, race, historical verification, local API and three Argo CD display checks | This is the number of stages, within which a different number of tests and subtests. Five PostgreSQL modules have passed vet, the live base launch parameter is off. Commands and codes (local run file `tmp/gitops-check-asQJIn/gate/checks.json`) · Versions (local run file `tmp/gitops-check-asQJIn/versions.txt`) |
| Known vulnerabilities in Go | In the old root module, GO-2026-6629 and GO-2026-5970 were identified in `x/text v0.29.0`. The root has been updated to v0.41.0. In the nested module of the publisher, v0.62.0 was selected after the findings in `x/net v0.57.0`. The latest govulncheck v1.9.0, a base from 24 November 15:56 UTC, reported to `No vulnerabilities found` in root and in two publisher profiles, including envtest. | Coverage is limited by base, platform and selected build graph. Source report x/text (local run file `tmp/security-rereview.jcjmx2/scans/go-root.txt`) · Source report x/net (local run file `tmp/gitops-envtest-4_9d_icm/logs/docker-govulncheck.log`) · Version and codes of three launches (local run file `tmp/gitops-issued-7se8_t73/logs/scan-profiles.log`) · Root (local run file `tmp/gitops-issued-7se8_t73/logs/scan-root.txt`) · Publisher (local run file `tmp/gitops-issued-7se8_t73/logs/scan-status.txt`) · With an envtest tag (local run file `tmp/gitops-issued-7se8_t73/logs/scan-envtest.txt`) |
| Rust и Kubernetes, reports 20 November | cargo-audit 0.23.0 checked 18 dependencies Cargo.lock, 0 finds, 0 alerts. Kubescape 4.0.21 with NSA profile registered 20 past resources, 0 failed and 0 missed resources | The Rust audit covers the specified lock file. Kubescape read local manifestos. Tests with service stubs check the work of the wrappers. Cargo Report (local run file `tmp/security-fix.HDcdUc/scans/rust.json`) · Report Kubescape (local run file `tmp/security-fix.HDcdUc/scans/kubescape.json`) |

The manual review checked process start points, routes, TLS checks and signatures. The shortcomings of seccomp verification, Jenkins configuration, dump handling during transfer and memory consumption of the consensus reading utility were recorded. The positive results of the scanners in themselves do not close these findings. In the viewed paths, signs of intentional hidden functionality were not registered. To conclude that there is no backdoor coverage is not enough. Report with volume of review and status of finds (local run file `tmp/security-code-review-20261120/report.md`)

**Sybil and eclipse.** Data is not enough. Upon request to a single HTTPS service, it is not possible to classify normal P2P client mode, total network failure, partial loss of neighbors, or loss of all independent connections. This requires actual incoming and outgoing application sessions, known training peers, and synchronous observation of an independent node. The first relevant report of the independent panel could serve as a recovery time. There is no such label in the available material. In discv5, parts of `NODES` are grouped by feast and query identifier. `Established` refers to the discovery session. One refusal of an active request may affect several pending requests. [Analysis of the adequacy of observations](security-local.en.md)

**Other open questions.** Industrial assessment requires a consistent CRD and target registration, a full cycle of one release in an extended loop, experience of failure of two replicas and measurement under load. Recovery Advisor requires proprietary data, comparison with baseline policy, and evaluation on a deferred sample. There are no trained model results or accuracy estimates in this set. [Boundaries of current implementation](../README.en.md)

<a id="9-как-построить-статьи-и-иллюстрации"></a>

## 9. How to build articles and illustrations

**Article on delivery revocation.** Possible title: Confirmation of Trust Border for Delayed Delivery of Signed State to Kubernetes. In the introduction, ask how long the verifier continues to confirm the result after the publication of revocation. The methodology describes the managed hours of experience, the 20 policy, the old 3 revision and the published 4 revision. In the results, put two scales from the 5 partition side by side, control in the last nanosecond and restore the old file at the external mark of 5. The discovery of the loss of freshness occurred three seconds before the revocation information was received. Transferring numbers to a public network will require measurements of the actual delivery delay.

**Article on the origin of status.** Possible title is “Basing signed Pod observation to SecureWorkload generation for display in Argo CD.” As an initial defect, show the record pass with one digest. Describe two independently registered sets, modified signature control, receipt and UID/generation. anchorage The main figure is four snapshot from the 7 section. In the discussion, disclose which component has the right to write status and who should ensure long-term registration. The result relates to a historical observation on `AsOf`.

**Annotation for the shipping article.**: How a subscribed state consumer responds to revocation latency when a network source is available. Local HTTPS service through SOCKS issued a previously signed revision before the specified switching moment. At 20's freshness limit, the first refusal to confirm current trust came through 15 with the publication of revocation, and the receipt of revocation through 18 with. On early delivery, both intervals were 3 s. After accepting revocation, restoring the old local file with an external checkmark saved the failure. The experiment allows you to separately assess the effluence of freshness, the delay in obtaining and resistance to local rollback.

**Abstract for the status article.** The transfer of the result of independent observation of Pod to the GitOps interface is considered. The publisher double-checks the signatures and the expected operation, correlates receipt records, and links the envelope to registered UID and resource generation. On local Kubernetes API, a valid archival result caused one entry to the status subresource. Eight variants with alien or conflicting data ended without a record. After changing the generation and re-creating the object, Argo CD displayed the expectation, and for the accepted result showed the time of its historical evaluation. The test uses a separate registration in test environment and specifies what communication needs to be maintained in the operational system.

| Illustration. | Data for construction | Signature and units |
|---|---|---|
| Timeline for two schedules | Lines of the 5 section table | Horizontal seconds from the beginning of the experience. Mark the publication, last success, first rejection and acceptance. Separately sign the intervals 15 c and 18 c from publication. |
| Where did the request stop? | Section matrix 4, one line per condition | Separate columns of “attempt” SOCKS on the client,TCP on the proxy,CONNECT on the proxy,GET on the server.” For curl, in the first column, put “no tools”. |
| Transition from certificate to status | Four lines of the 7 section | Specify generation, observedGeneration and state of CLI. In Healthy's signature, cite `AsOf`. |
| Distribution of observation time | 20 lines of two positive groups from CSV section 3 | The Y-axis is the millisecond between challenge and signature verification. Show individual points and sample size. |

<a id="10-презентация-на-6-минут"></a>

## 10. Presentation at 6 minutes

| Time. | slide | What to show | What the listener needs to understand |
|---|---|---|---|
| 0:00–0:40 | Question | One Pod report, three times to observe, verify and receive revocation | Continued success needs a time-bound fix |
| 0:40–1:20 | Mechanism | ObservationWitness → DSSE → Consumer → Status | Signatures, independent expectations and displays have different roles |
| 1:20–2:05 | test environment | One line R1 and two lines R2, three measurement points | Customers can opt out before the first TCP |
| 2:05–3:15 | Main experience | Two time scales from 5 | Available HTTPS is able to give old, properly signed information |
| 3:15–3:55 | Recovery | Old 4 file, external floor 5 and positive control 4/4 | After accepting revocation, the old local file failed to restore trust. |
| 3:55–4:40 | Accessories | Matrix of own and cross-reports A and B | The result is tied to the pre-registration of the purpose and key |
| 4:40–5:35 | GitOps | One successful PUT, eight failures, four snapshot Argo CD | Healthy shows results at a given time and for a specific generation |
| 5:35–6:00 | Boundary of applicability | One HTTPS - service, managed time, archive signatures, local API | Next Separate Experience – Full Release on Consensus Deployment |

<a id="текст-выступления"></a>

### Text of the statement

“After the deployment team, we may have two observations left. Kubernetes shows the desired Pod, and the magazine has preserved a successful release. To make a decision, it is useful to ask three more questions. For what attempt the result was obtained, who observed the condition and until what point can this observation be trusted? In my work, I've been checking these questions individually so that one green status doesn't replace all three.

NeGNU SHUE associates release permission with plan, effect and attempt. independent witness receives state data for Kubernetes. The signed result is stored so that the recipient can re-check it with their keys and the expected purpose. The result of the historical verification contains the observation time and the evaluation time. To confirm current trust, there is another condition - the inspector needs sufficiently recent information.

First, we had to test the test environment measurement itself. Its previous version expected the client to connect to the proxy. A client with an expired certificate could terminate correctly, and test environment showed timeout. We started recording connection attempt separately from the client, received TCP and command CONNECT from the proxy, as well as GET on the server. With the correct certificate, NeGNU SHUE sent one GET. With a future or expired certificate, the client stopped at Open before the first network attempt. With someone else's server key, the picture was different. The proxy has already accepted the connection, but the server has zero HTTP bytes.

Now the main experience. At the initial moment, the client has an active signed state. At the fifth second, the source publishes revocation. The replica is still available on HTTPS and continues to give back the old revision. Within one nanosecond to the twentieth second, the test was done. At the very edge of the established freshness period, the customer refused to confirm current trust for the first time. The Signed revocation he actually got only twenty-third second. Fifteen seconds passed from publication to failure, eighteen seconds from publication to receipt. For three seconds, the client had already refused, although he did not know about revocation. In Early Delivery Control, both events occurred three seconds after publication.

Then we checked the recovery. After the adoption of revocation, the independent mark moved from four to five. The new process with the old local file was rejected. The check was completed at the eighth second, when the old document was still fresh. A control process with consistent active data at the same time successfully confirmed trust. Thus, it was possible to highlight the influence of the external mark.

A separate experience answers the question of whether someone else’s copy of the program can issue a report on behalf of a registered cluster. Two of their own reports have been successfully verified. Both cross-substitutes were rejected. When only the key is replaced, the same signed material also ceases to be checked.

Finally, we traced the path to Argo CD. The former publisher had enough digest string for Verified status. After the change, one PUT gave its signed result, and eight rejections yielded zero records. CLI revealed Healthy over time of historical evaluation. After a generation change and after the resource was recreated, he showed Progressing. The resulting chain allows you to show which bytes are checked, for which resource and for how long. Measurements refer to local service and predefined conditions. The actual delivery time on the public network and the results under the operational load remain a matter of separate experience.”

<a id="короткие-ответы-на-вопросы-аудитории"></a>

### Brief Answers to Audience Questions

- **Why 15 seconds at the 20 limit?** Age is calculated from the initial state at 0. revocation is published in + 5 s, so up to the boundary + 20 with left 15 s.
- **How do you know the network was available?** At the border, the client performed GET and received the previous signed bytes. Availability was observed along with a refusal to check freshness.
- **Why does zero GET occur in a single connection?** Server key check takes place inside TLS after SOCKS CONNECT, before HTTP. For the certificate of the reader himself, another stage is fixed - a refusal in `Open`.
- **What protects you from copying a program or database?** In the experiment with someone else's report, the decisive inputs were the independently received key and the expected target. In the rollback experience, a safe, independent check mark is required.
- **What does Healthy mean after revocation?** The historical record has `AsOf`. The current trust rating is performed by the current consumer with current inputs. The green historical record itself does not give us that decision.
- **Was the Eclipse attack shown?** Data is not enough. There are observations of the delivery infrastructure to one service. To infer isolation, data on independent P2P connections is needed.

<a id="11-воспроизводимость-и-передача-материалов"></a>

## 11. Reproducibility and transfer of materials

The full pre-GitOps run is repeated from the root of the project by one team. It creates a disposable Linux/amd64 Docker container and saves text reports under `tmp/gitops-check-*`. For the main run used Go 1.26.11, Python 3.13.5, Kubernetes v1.37.0, etcd 3.7.0 and CLI Argo CD v3.6.2. The project is mounted for reading. Both of the above Git archive trees are required to extract two public profiles. [Command and parameters of test environment](../conformance/gitopshealth/run-docker.sh) · Actual versions (local run file `tmp/gitops-check-asQJIn/versions.txt`)

```sh
sh conformance/gitopshealth/run-docker.sh
```

For selective repetition inside the disposable container, the following commands from the root of the project are used. The `--aprime .` driver creates a temporary build catalog inside the transmitted Go module. For checkout connected to read-only, a working copy of `go.mod`, `go.sum` and `internal/` is prepared in the container. Compilers, auxiliary binary files and dependencies remain in the container. Rust requires a `Cargo.lock`-compatible Cargo, pkg-config and OpenSSL headers. [Docker Recipe for NeGNU SHUE/Rust](security-local.en.md)

```sh
go test -count=1 ./internal/aprime/bootstrap/truststatedelivery ./internal/aprime/bootstrap/truststatecycle ./internal/aprime/bootstrap/deliveryjob ./internal/aprime/application/deliveryjob
go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
go test -count=1 -v -run '^(TestTorWorkerBeforeClaim|TestTorWorkerDuringReplicaLag|TestPodRevocationTimeline)$' ./conformance/podobservation
python3 -I -B scripts/security/test_security_tools.py
python3 -I -B scripts/security/testdata/spki-lab/run.py
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
python3 -I -B scripts/security/tor_consensus_diff.py --demo
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

| Command or profile | Outcome of verified launch |
|---|---|
| Publisher Regression on the Original Copy → on the Corrected Code | The 1 code on the statement of unconfirmed `Verified`. After the correction, the same scenario passed. Original (local run file `tmp/gitops-issued-7se8_t73/logs/baseline-red.log`) · Corrected (local run file `tmp/gitops-issued-7se8_t73/logs/issued-envtest.log`) |
| Four Go packages from the mission | Code 0. Three bootstrap packages are assembled with the mark `[no test files]`, tests of application deliveryjob were performed. Bootstrap inputs are checked in conformance. Conclusion Go (local run file `tmp/gitops-issued-7se8_t73/logs/bootstrap-packages.txt`) |
| Transportation, worker and revocation time | Both teams have 0 code. The transport test passed six named cases. A separate run observed a real worker path with test storage and time-driven. Transportation (local run file `tmp/gitops-issued-7se8_t73/logs/tor-transport.txt`) · Line and time (local run file `tmp/gitops-issued-7se8_t73/logs/worker-and-revocation.txt`) |
| Python, mTLS and comparison of consensus | 23 instrument tests passed. The curl/Python had the same expectations in 5/5 cases. In mixed profiles, NeGNU SHUE matched 7/7 on Python and 7/7 on Rust. The demo consensus gave the code 0. Rust was assembled with `--locked`, Cargo/rustc 1.85.1, and OpenSSL 3.5.9. Counters Rust (local run file `tmp/gitops-issued-7se8_t73/logs/tls-aprime-rust-final.txt`) · Rust and OpenSSL versions (local run file `tmp/gitops-issued-7se8_t73/logs/tls-aprime-rust-final.stderr.txt`) |
| Review of two archival reports and GitOps | The final code of 0 for both teams. The root module with race detector recorded 2638 events PASS tests and subtests in 50 test packages. CLI has completed 17 prepared examples and 9 snapshot from API. Archival records (local run file `tmp/gitops-issued-7se8_t73/logs/historical-clusters-final.txt`) · General launch. (local run file `tmp/gitops-issued-7se8_t73/logs/source-gate.log`) |

In the first additional offline run, two profiles stopped while preparing the environment. The historic CLI could not be executed from the `noexec` catalogue, and the NeGNU SHUE client assembler attempted to create a temporary subdirectory in a work tree connected to the read-only. In the repeat, the temporary file system was given execution rights inside Docker and handed the driver a separate copy of the module in the container. Both teams completed with the code 0. The scanner was also re-started in its own disposable container after completing the original container. First codes (local run file `tmp/gitops-issued-7se8_t73/logs/offline-checks.log`) · Repeat. (local run file `tmp/gitops-issued-7se8_t73/logs/offline-repeat.log`) · Scanning codes (local run file `tmp/gitops-issued-7se8_t73/logs/scan-profiles.log`)

Archival measurements should be cited with date and environment from the relevant report. For articles, this Markdown and primary files on direct links are enough. In the transmitted kit, their relative paths are preserved. Replaying the software test itself requires an initial checkout with a corresponding Git history. [Controls of initial transport](../scripts/security/testdata/spki-lab/reference-output.jsonl) · [Regression series 24 November](tor-stand-regressions-2026-11-24.jsonl) · Results of current transport (local run file `tmp/gitops-issued-7se8_t73/logs/tor-transport.txt`)

<a id="12-когда-контроллер-вправе-отпустить-удаляемый-secureworkload"></a>

## 12. When the controller is entitled to release the SecureWorkload

**Research question.** What will remain after the failure between the two systems if the change to metadata Kubernetes has already been applied, and the record of this in PostgreSQL has not yet been recorded? The observation unit is one physical UID SecureWorkload and one registered plan. For the article, specify three independent data sources: API server audit, snapshot primary database and receipt Retain processes. [Conditions, table of seven experiences and limitations](security-local.en.md#финализатор-secureworkload)

**Slide material.** Place the Kubernetes event at the top, and the PostgreSQL phase at the bottom. Mark the three stops of the process. After adding the key, the database still showed `pinning`. After the DELETE request, BD had already allowed the withdrawal, but API 5 had once denied the rights. After the successful removal of the database still showed `releasing`. A fresh GET of the fourth trial confirmed the result. For the chart, use `restart` script entries, the `database_timeline` field, and API timestamps from the saved audit. The local service clock was a single Linux host. [Primary identifiers and time](secureworkload-finalizer-2026-11-27.json)

**Fragment of the speech.** In the original profile, the server reported that the object had already disappeared. However, the base still allowed him to work on his plan. In the new profile, the process anchors the object prior to redundancy. We stopped the process three times during the processing of one deletion. After the restarts, the operation closed once and another owner's finalizer remained in the facility. Then we left a marker in the database for possible shipment. In this case, the process retained its own finalizer. Therefore, the cancellation record cannot state that external effect has already been dismantled.” [Reproduction commands](../conformance/releaseadmission/README.en.md#финализатор-retain-v2)


<a id="две-реплики-retain-на-одном-объекте"></a>

### Two Retain replicas on the same object

**Text for article.** In each run, two copies of the Retain received one registered object and one plan. The number of closures was determined from the record and receipt on the primary database. another component’s finalizer was tested for Kubernetes responses for UID. When both lines worked and when one was completed, the plan closed once. After the return of the first replica, the version of the operation remained equal to `1`, and another component’s finalizer remained at the facility. [Primary results](secureworkload-retain-recovery-2026-11-27.json)

**For the slide.** is enough for three values from one run. The database has one closing record, the object has one another component’s finalizer stored. The change in the version of the operation when restarting is zero. **For a speech.** "We returned the stopped replica and checked what decision she had read." The database already had one closure, the version of the operation survived, and Kubernetes returned the same object from another owner's finalizer. These measurements characterize the recovery of the handler. [Conditions and boundaries of experience](security-local.en.md#две-реплики-retain)

**Data for a slide on recovery time.** In five local runs from the launch of the returned replica to the first completed reading of the final object, 213, 7 - 220, 4 ms. In two runs, where one replica normally ended, the time from the receipt of the deletion request to the plan closure mark on the primary database was 12, 9 and 15, 3 ms. To sign a schedule or an oral message, specify the number of runs and both events between which the interval is measured. The availability of a working application in this series was not measured. [Results table and timing](security-local.en.md#время-закрытия-плана-и-возврата-реплики)

**For a speech.** “We measured when the return processor reported the decision. In all four experiments, from launch to production of `released` string, it took about 0, 22 seconds. For each plan, one closure remained in the database, and another owner’s finalizer was retained on the same facility.” [Measurements for each run](security-local.en.md#когда-вернувшаяся-реплика-сообщила-released)
