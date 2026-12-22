# Restoration of NeGNU SHUE publication after restart

<details>
<summary>In other languages</summary>

[Русский](publication-recovery.md) · **English** · [简体中文](publication-recovery.zh-CN.md)

</details>

<a id="восстановление-публикации-a-после-перезапуска"></a>

25 November 2026. Branch `main`, base HEAD `947e2c3bed07708831ad17369fe62114135812e1`. Before the experience in the working tree, there were already edits by the publisher and test environment. Diff covers changes in this experience with respect to the original working tree. Diff (local run file `tmp/gitops-registration-562v78n8/registration.patch`) · Status before work (local run file `tmp/gitops-registration-562v78n8/status-before.txt`) · Checksums of source and final files (local run file `tmp/gitops-registration-562v78n8/logs/patch-check.json`)

<a id="исследовательский-вопрос"></a>

## Research question

After a process memory loss, can the same signed result be published for the same `SecureWorkload` generation and find a receipt write time substitution? The DSSE signature confirms the contents of the envelope. The `StoredAt` time comes separately, from the public export of receipt. It sets `lastTransitionTime` in the status of Kubernetes. In this experiment, time was changed within the allowed interval, saving each byte of the envelope.

<a id="что-изменилось"></a>

## What changed?

The `aprime-pod-outcome-verify` team has added one registration preparation and reading. In preparation, the operator specifies the cluster, namespace, name, UID, generation and expected digest envelope. The client verifies signatures and expected work for the duration of `AsOf`, then issues a manifest with SHA-256 exact bytes of configuration, expected work, and receipt. The reader receives SHA-256 of the manifesto itself through an independent configuration. It checks this amount and all three files before parsing their contents, then repeats the cryptographic verification. The Publisher uses the same verification code each time it reads the registered result. [Implementation of registration](../internal/aprime/bootstrap/podoutcomeverify/registration.go) · [Verification of the signed publication](../internal/aprime/application/podoutcomeverify/publication.go) · [Publisher](../internal/aprime/adapters/secureworkload/pod_outcome.go)

positive control is derived from the initial data A. In local history, Git is the `696d5ad5f30539437c14255937643cf5e77e45bb` tree, catalogue `live-01`. A separate copy of the envelope lies with the historical consumer, receipt is taken from the `signed[].result` report. SHA-256 envelope - `499291f72297d8df4c9a9a2e0d862397d8cb9bb1a28d81ccdf6c118aa46c5e29`. An archive with its own signature and its own roots is also used for an alien cluster B. CLI worked in separate processes. On test environment API, new copies of the publisher were created in one test process. After each restoration, they reopened the registration. [Preparation of public files A and B](../conformance/podoutcomeverify/check-cluster-reports.py) · [Test CLI](../conformance/podoutcomeverify/test-registration.py) · [Test API](../internal/aprime/adapters/secureworkload/issued_envtest_test.go)

<a id="измерения"></a>

## Measurements

All times lower - UTC. Both receipt time variants lie ahead of `AsOf = 2026-11-10T13:32:08.320576Z`.

| Scenario | Expected result | Event and observer | Outcome and primary source |
|---|---|---|---|
| Original Publisher Without Saved Registration | Rebooting should reveal `StoredAt` shift by 1 μs | At the status source level, the original constructor adopted `13:32:07.537937Z` instead of `13:32:07.537936Z`. The Digest envelope matched. There is no Kubernetes API call in this dimension. | The original regression is reproduced, the test is completed with the code 1. Journal (local run file `tmp/gitops-registration-562v78n8/logs/baseline.log`) · Control test (local run file `tmp/gitops-registration-562v78n8/receipt_baseline_test.go.txt`) |
| Two CLI processes with one registration | Maintaining purpose and result | Both ended with the code 0. All 2216 bytes of stdout matched, including the original `StoredAt` and `CurrentTrust=false`. | Passed without a net. Journal CLI (local run file `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| In receipt, only the last microsecond is changed. | Reject restoration prior to publication | CLI ended with the code 1, stdout - 0 bytes. The usual historical CLI on the same envelope bytes ended with the code 0. The publisher received a download error, registered with 0 PUT. Administrator reads CR without status | Passed. CLI (local run file `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) · API (local run file `tmp/gitops-check-u9I9gZ/gate/secureworkload-envtest.stdout.txt`) |
| Replaced receipt along with manifesto, UID, estimation time or bytes of expected work | Reject each change with respect to the independent pin | Each individual process is completed with 1 code and an empty stdout. | Passed. Journal (local run file `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| Pin and all hashes recalculated for a spoiled signature envelope | Reject even hashes-compliant files | Recovery and New Preparation Returned Cryptographic Verification Error with 1 Code and Empty Stdout | Passed. Journal (local run file `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| Incomplete or ambiguous registration, too large file, FIFO instead of receipt | End with a refusal, do not hang or make a verdict | Empty pin, missing manifesto, unknown, repeated or renamed field, extra JSON, missing digest, over-limit and FIFO gave the code 1. After recovering the original files, the previous result was obtained. | Passed. Journal (local run file `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| API Remains Status, but Customer Loses Response | After re-uploading the registration do not duplicate the record | The test returned the `unexpected EOF` client after the server responded successfully. The new publisher read the same `resourceVersion`. Just one PUT with a HTTP 200 | Passed. Publisher's journal (local run file `tmp/gitops-check-u9I9gZ/gate/secureworkload-envtest.stdout.txt`) |
| A generation changed, then the object was recreated with its former name. | Maintain the boundaries of registration | The 2 generation still has `observedGeneration=1`. The new UID generation 1 has no status. The client’s name is still a HTTP 200. | Passed. Four snapshot s and CLI Argo CD scores (local run file `tmp/gitops-check-u9I9gZ/gate/argocd-issued-health.stdout.txt`) |

<a id="повторение-и-журналы"></a>

## Repeat and journals

From the root of the project on Linux with Docker. The first command includes assembly, Go race, local kube-apiserver and etcd, historical data checks, and CLI Argo CD. The second repeats CLI scripts in a container with the network disabled and the `noexec` public file volume. For the second run, you need a previously filled cache of downloaded Go modules in the project directory, connected to read-only.

```sh
sh conformance/gitopshealth/run-docker.sh
sh tmp/gitops-registration-562v78n8/repeat-offline.sh
```

To repeat the original regression in the same Go image, connect the read-only project to `/project` and execute the following commands inside the disposable container. It is expected that the approval of `altered receipt accepted after restart` will fail.

```sh
saved=/project/tmp/gitops-registration-562v78n8
mkdir -p /tmp/original /tmp/profiles
cp -R "$saved/baseline-code/." /tmp/original
cp "$saved/receipt_baseline_test.go.txt" /tmp/original/internal/aprime/adapters/secureworkload/receipt_baseline_test.go
python3 -I -B /project/conformance/podoutcomeverify/check-cluster-reports.py --export-public /tmp/profiles
cd /tmp/original/internal/aprime/adapters/secureworkload
PROFILE_A=/tmp/profiles/A go test -buildvcs=false -mod=readonly -count=1 -v -run '^TestStoredReceiptAfterRestart$' .
```

- The initial general run passed 18 from the 19 stages. In CLI, the OS returned `EACCES` before the program was launched. test environment placed a new binary on the fixture volume with `noexec`. Once corrected, the binary is created in `GOTMPDIR` inside the container. Primary error (local run file `tmp/gitops-check-r1s1Wa/gate/pod-publication-registration.stderr.txt`) · First general run (local run file `tmp/gitops-check-r1s1Wa/gate/checks.json`)
- To check known vulnerabilities launched `govulncheck v1.9.0` base-on 24 November 2026 years, 15:56 UTC. Checked graph CLI, publisher module and publisher with `-test -tags=envtest`. Each process has a 0 code and output `No vulnerabilities found.` Base version and exit codes (local run file `tmp/gitops-registration-562v78n8/logs/scans.log`) · CLI (local run file `tmp/gitops-registration-562v78n8/logs/scan-public-cli.txt`) · Publisher (local run file `tmp/gitops-registration-562v78n8/logs/scan-publisher.txt`) · Publisher with envtest (local run file `tmp/gitops-registration-562v78n8/logs/scan-publisher-envtest.txt`).

The final general run ended with the code 0. 19 passed from the 19 stages, the checksums of the 825 input files matched before and after the run. Checking the registration inside the general run and a separate check with the network disconnected gave the same 19 line log. It has 17 expected failures with the code 1 and zero byte stdout. For a syntax control error, CLI returned the code to 2. The root Go run also underwent existing regressions of the Tor route to `Claim`, reader certificate term, delivery and delay revocation. The outcome of all stages and teams (local run file `tmp/gitops-check-u9I9gZ/gate/checks.json`) · CLI checks (local run file `tmp/gitops-check-u9I9gZ/gate/pod-publication-registration.stdout.txt`) · Go race (local run file `tmp/gitops-check-u9I9gZ/gate/race.stdout.txt`)

In the final experience, API assigned the signed status of `resourceVersion=228`. After the loss of response and restart, the object retained this version. In four consecutive snapshot s, Argo CD showed `Progressing → Healthy → Progressing → Progressing`. These values correspond to the pre-publication state, accepted result, generation change and creation of CR with the new UID. snapshot accepted status (local run file `tmp/gitops-check-u9I9gZ/gate/gitops-snapshots/signed_verified.json`) · Conclusion Argo CD (local run file `tmp/gitops-check-u9I9gZ/gate/argocd-issued-health.stdout.txt`)

The run is performed on Linux/amd64 with Go 1.26.11, Python 3.13.5, Kubernetes API 1.37.0, etcd 3.7.0 and CLI Argo CD 3.6.2. For govulncheck, `govulncheck ./cmd/aprime-pod-outcome-verify` is sequentially executed at the root, `govulncheck ./...` and `govulncheck -test -tags=envtest ./...` in the publisher module. All tool downloads and assemblies of this run were carried out inside disposable Docker containers. Tool versions (local run file `tmp/gitops-check-u9I9gZ/versions.txt`) · [Launch team test environment](../conformance/gitopshealth/run-docker.sh)

After the containers are completed, both test environment tags are checked. There are zero containers left for each. The downloaded image of Go is removed from the exact digest. Transport tests in this run used local fixture SOCKS and SAM. Clean-up check (local run file `tmp/gitops-registration-562v78n8/logs/cleanup.json`) · Journal of image removal (local run file `tmp/gitops-registration-562v78n8/logs/image-removal.txt`)

<a id="интерпретация-для-статьи-и-защиты"></a>

## Interpretation for article and defense

On source code, shifting the receipt tag by one microsecond changed the transition time offered by the publisher with the same signed operation. After recording the exact bytes, this substitution is detected before the status is recorded. Loss of response was checked separately. For genuine publication, a new copy of the publisher saved one successful PUT after losing its response. On a slide, these two dimensions can be shown next to the time stamp and the PUT counter.

The conclusion refers to one pre-recorded result while maintaining an independent pin. At the first registration, the operator is responsible for the origin of exports and the UID and generation relationship to work. The envelope itself does not sign the `StoredAt` external field. The historical value of `CISuccess=true` for `CurrentTrust=false` refers to the specified `AsOf`. The full OperationStore registration cycle, two replicas and end-to-end output in an expanded cluster require separate measurements. [Conditions of application](../conformance/gitopshealth/README.en.md#границы-результата)
