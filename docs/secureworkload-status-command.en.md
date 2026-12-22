# Publication of signed NeGNU SHUE result by separate process

<details>
<summary>In other languages</summary>

[Русский](secureworkload-status-command.md) · **English** · [简体中文](secureworkload-status-command.zh-CN.md)

</details>

<a id="публикация-подписанного-результата-a-отдельным-процессом"></a>

25 November 2026. Branch `main`, the original HEAD `947e2c3bed07708831ad17369fe62114135812e1`. The working tree already contained the publisher `SecureWorkload`, the DSSE check and the saved registration. In this experiment, a new executable file `aprime-secureworkload-status` was tested. It publishes a historic result for one UID and a generation. The registration checksum and Kubernetes API profile come from the operator. [Previous experience with retention of registration](publication-recovery.en.md) · [Team, profile and rights](../conformance/gitopshealth/README.en.md#разовая-публикация-из-командной-строки)

<a id="вопрос-и-метод"></a>

## Question and method

How does a publisher behave if two processes publish the same result, or if a process loses its response after a successful record? For verification, separate instances of the team were launched and three data sources were compared. CLI reported the exit code and receipt. Kubernetes API recorded the action, path, role and HTTP code in a `Metadata` level audit. The independent administrator client then read the UID, Generation, Status and `resourceVersion` facility. In the loss of response experiment, a local mTLS intermediary closed the connection after API confirmed the HTTP 200 record. [Process Testing and Audit Verification](../internal/aprime/adapters/secureworkload/command_envtest_test.go) · [Application and monitoring of refusal](../internal/aprime/adapters/secureworkload/command_reply_envtest_test.go)

The data source is the previously signed result of cluster A from the Git `696d5ad5f30539437c14255937643cf5e77e45bb` tree, catalogue `live-01`. Time of historical verification is `2026-11-10T13:32:08.320576Z`. Local API gave its own UID to `test-ns/release`. In preparing the test environment, the operator linked this UID and the 1 generation to the expected envelope. Certificates for accessing the API test and its address were assigned separately. [Obtaining a public archive](../conformance/podoutcomeverify/check-cluster-reports.py) · [Local API configuration and audit](../internal/aprime/adapters/secureworkload/envtest_fixture_test.go)

<a id="что-наблюдалось"></a>

## What was observed

The table shows the target run on Kubernetes API 1.37.0 and etcd 3.7.0. Resource version numbers refer to this instance of etcd. For a new launch, the criteria are to compare equality or variation.

| Scenario | Expected result | Observation | Outcome |
|---|---|---|---|
| Changed one of the five profile parameters | Not a single authenticated operation | For the checksum of registration, cluster identity, CA checksums and client certificate and SPKI server received the code 1, empty stdout and 0 records in the audit. CR has no status. | Passed. When SPKI is verified, the client enters into a TLS exchange. The number of audit records applies only to HTTP requests. |
| Reading-rights role tries to publish authentic result | API allows reading and prohibits writing | Audit `get 200 → update 403`. CLI returned 1, stdout empty. Administrator reads CR without status | Passed. |
| Two processes simultaneously publish the original registration | One saved crossing. | Both read CR. The API received one PUT with a HTTP 200, the second received a HTTP 409. One process outputs `updated` and the other fails. Adopted status `resourceVersion=229`, expected attempt and digest, original `spec` | Passed. If you read the updated object in sequence, you can return `unchanged` to the second process. |
| New process repeats publication | Read the condition already saved | CLI brought back the `unchanged` with the same version of 229. One additional GET audit | Passed. |
| A new generation was changed, then CR was recreated with the same name. | The old registration is rejected in both cases. | After each launch, API recorded GET. The 2 generation still has `observedGeneration=1`. The new UID has no status. | Passed. |
| Response terminated after preservation | The first process reports an uncertain outcome for it, the next checks the state. | The mediator received HTTP 200 from API and cut off the response. The first CLI received EOF, returned 1, stdout – 0 bytes. The administrator read the 233 version. The next CLI brought back the `unchanged` and the 233 version. Consistency in the audit - `get 200 → update 200 → get 200` | Passed, one successful entry on this UID |

Over the entire target run, API recorded 12 events for two test roles. The publisher has seven readings, two successful entries for different UID s and one conflict. The reading role has one successful GET and one failure to write. All events refer to the paths of one CR and its `/status`. Journal of processes (local run file `tmp/gitops-publish-4vnul4nm/logs/targeted.log`) · API Initial Audit (local run file `tmp/gitops-publish-4vnul4nm/logs/targeted-audit.jsonl`)

<a id="чувствительность-регрессии"></a>

## Regression sensitivity

In a separate experiment, the operator left the original key and test role certificate, but indicated a different expected value of `CredentialDigest`. Staff CLI refused until an authenticated request was made. Then, in the temporary assembly, only the digest certificate comparison was turned off. API took GET and PUT with the codes 200, and the test fell on the zero-review claim. The source code replay went through again with zero audit records. The codes for the three launches of Go are 0, 1 and 0. The original file in the working tree was retained throughout the experience. Reproduction scenario (local run file `tmp/gitops-publish-4vnul4nm/logs/check-credential-control.py`) · Team, checksums and results (local run file `tmp/gitops-publish-4vnul4nm/logs/sensitivity.json`) · Temporary assembly audit (local run file `tmp/gitops-publish-4vnul4nm/logs/mutation-api-audit.jsonl`)

<a id="как-повторить"></a>

## How to repeat

From the root of the Linux project with Docker, run the following command. test environment will create a separate `tmp/gitops-check-*` directory, assemble modules and save `gate/checks.json`, `gate/secureworkload-envtest.stdout.txt` and `gate/secureworkload-command-audit.jsonl`. For a historical profile, you need archival trees from the local history of Git.

```sh
sh conformance/gitopshealth/run-docker.sh
```

For direct repetition in the prepared container, set `APRIME_ENVTEST_ASSETS` with the path to disposable kube-apiserver, etcd and kubectl. If necessary, set `APRIME_STATUS_AUDIT` with a new path for the journal. The test collects the running command from the current source.

```sh
go -C internal/aprime/adapters/secureworkload test -buildvcs=false -mod=readonly -race -tags=envtest -count=1 -timeout=180s -v -run '^TestRegisteredStatusCommandEnvtest$' .
```

<a id="дополнительные-проверки"></a>

## Additional checks

The official command from README ended with the code 0. 20 passed from the 20 steps, the checksums of the 835 input files matched in the checks. The Linux/amd64 used Go 1.26.11, Python 3.13.5, Kubernetes API 1.37.0, etcd 3.7.0 and Argo CD CLI 3.6.2. API recorded 12 events again. In competition, HTTP 200 and 409 were obtained, in case of loss of response and recovery, one successful PUT and the subsequent GET were obtained. All 17 fixed examples and 9 snapshot standard test environment have been verified display in Argo CD. Outcome of all phases (local run file `tmp/gitops-check-bF7WVT/gate/checks.json`) · Versions (local run file `tmp/gitops-check-bF7WVT/versions.txt`) · Observations of CLI (local run file `tmp/gitops-check-bF7WVT/gate/secureworkload-envtest.stdout.txt`) · Repeated experience audit (local run file `tmp/gitops-check-bF7WVT/gate/secureworkload-command-audit.jsonl`)

The assembly and commands from README were tested in a disposable Linux container. The first attempt at autonomous assembly lacked `pgx v5.11.0` in its cache. After filling in the cache from the project’s already available catalogue, the root build, the publisher’s separate build, and the `aprime-verify --help` call ended with the 0 code. For the new CLI, `go mod tidy -diff`, `go vet` and `go test -race` were passed. Tests check the FIFO substitution failure and the client certificate term immediately before and at each of the two boundaries. The wrong command has a 2 code and an empty stdout. First assembly run (local run file `tmp/gitops-publish-4vnul4nm/logs/readme-build.log`) · Reassembly (local run file `tmp/gitops-publish-4vnul4nm/logs/readme-build-final.log`) · CLI checks (local run file `tmp/gitops-publish-4vnul4nm/logs/validation.log`)

For the new CLI and the publisher module with `-test -tags=envtest`, govulncheck 1.9.0 is executed on Go 1.26.11. Base updated. 24 November 2026 yearly 15:56 UTC. Both profiles ended with the 0 code and the `No vulnerabilities found.` message These reports refer to selected Go graphs and the database version. Version and exit codes (local run file `tmp/gitops-publish-4vnul4nm/logs/scans.log`) · Final CLI (local run file `tmp/gitops-publish-4vnul4nm/logs/scan-command-final.txt`) · Publisher module (local run file `tmp/gitops-publish-4vnul4nm/logs/scan-publisher.txt`)

Assembling, loading tools and performing tests took place inside disposable containers. For Kubernetes, local kube-apiserver and etcd, temporary roles and certificates were used. After completion, there are zero containers left on both test environment tags. The downloaded image of Go is removed from the exact digest. Clean-up check (local run file `tmp/gitops-publish-4vnul4nm/logs/cleanup.json`) · Journal of image removal (local run file `tmp/gitops-publish-4vnul4nm/logs/image-removal.txt`)

<a id="формулировка-для-статьи-и-защиты"></a>

## Formulation for article and defence

Two processes with one registered certification resulted in one change in resource status. After losing the response, the client was able to determine the result through re-reading. The number of successful records was confirmed by an independent Kubernetes API audit. For a slide with a failure, three values are enough – HTTP 200 for API, EOF for the first process and the same version of 233 for the second.

Experience covers the publication of one previously signed result at the time of `AsOf`. `Action` and `ResourceVersion` in receipt describe the answer to Kubernetes. The historical result allows for `CurrentTrust=false`. current trust evaluates a separate `aprime-pod-outcome-current` command. Primary binding of the physical cluster, UID and generation to an operation refers to trusted inputs. The end-to-end output of this binding from the working OperationStore and the fault tolerance of the entire circuit from Guard to Witness require separate measurements. [Contract of status](wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · [Current and Historical Consumers](../conformance/podoutcomeverify/README.en.md)

<a id="воспроизводимая-сборка-для-испытания-издателя"></a>

## Reproduced assembly for publisher testing

26 November 2026 for Linux/amd64 assembled a team of working wood and repeated the build in another directory with a separate compilation cache. The second build used only the source files from `go list -deps` graph and the manifests of three local modules. The archive includes 85 files Go, three `go.mod` and three `go.sum`. The archive size is 148 659 bytes. External dependencies were prepared in a disposable container before disconnecting the network. Team originators (local run file `tmp/status-rehearsal-0g6ub32u/publisher-sources.tar.gz`) · List of files, packages and checksums (local run file `tmp/status-rehearsal-0g6ub32u/logs/build-inputs.json`)

| What they compared | SHA-256 |
|---|---|
| Input source archive | `9234eef3fd4c653031cd410adc3bf1bb253dd49586a0f2d076abf01104e3f640` |
| Executable file from each assembly | `fb1d4bcc88dcccab5a26dc4c58d9c76e0b4fb7b109c0fc67a2528b5f10e7394f` |
| OCI - Manifesto of each image | `be652e22df07923dd258d77f0899dd45fded6830f8d83ed0a2533a00a2dd2a7b` |

To play inside a disposable container, you need Go 1.26.11, umoci 0.5.1, GNU tar and modules secured with Go files. `source_root` indicates the unpacked archive or root of this version of the project. When packing, the time, owner and mode of the file are recorded.

```sh
export CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOENV=off GOWORK=off GOTOOLCHAIN=local GOPROXY=off
bin=aprime-secureworkload-status
work=$(mktemp -d)
layout="$work/oci"
go -C "$source_root/cmd/$bin" build -trimpath -buildvcs=false -mod=readonly -o "$work/$bin" .
chmod 0555 "$work/$bin"
tar --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -cf "$work/layer.tar" "$bin"
umoci init --layout "$layout"
umoci new --image "$layout:status"
umoci raw add-layer --image "$layout:status" --no-history --compress gzip "$work/layer.tar"
umoci config --image "$layout:status" --created 1970-01-01T00:00:00Z --architecture amd64 --os linux \
  --config.user 65532:65532 --config.entrypoint "/$bin" --no-history
umoci gc --layout "$layout"
python3 -I -B -c 'import json, sys; print(json.load(open(sys.argv[1]))["manifests"][0]["digest"])' "$layout/index.json"
```

In both OCI manifestos, references to the configuration and single layer coincided. Layer inspection detected one executable file with the expected SHA-256. Docker then ran this entry point with the `65532:65532` user disconnected by the network and the read-only root file system. The no-argument call returned the 2 code and hint. When the missing profile was transmitted, the team returned the code 1 and `SecureWorkload status API profile rejected`. Both times the stdout was empty. Verifying the publication in the target cluster will require its API profile and linking the signed result to the UID resource. Manifestoes of two assemblies (local run file `tmp/status-rehearsal-0g6ub32u/logs/oci-builds.json`) · Process parameters and output codes (local run file `tmp/status-rehearsal-0g6ub32u/logs/runtime.json`)
