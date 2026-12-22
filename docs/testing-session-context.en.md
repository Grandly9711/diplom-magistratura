# Context and history: complete pipeline-tool testing on petclinic

<details>
<summary>In other languages</summary>

[Русский](testing-session-context.md) · **English** · [简体中文](testing-session-context.zh-CN.md)

</details>

<a id="контекст-и-история-полное-тестирование-pipeline-tool-на-petclinic"></a>

Date: 2026-06-03. The document records everything that was done in the session on testing the diploma instrument on a real project, with the results and the current state of the environment. Draft (untracked) - if you wish, rewrite under the text of the diploma.

<a id="1-контекст"></a>

## 1. contextuality

- **pipeline-tool** – Go CLI (diploma): analyzes the project, generates a Jenkins-pipeline, deploys to Kubernetes, checks the cluster, believes DORA, adds observability and security scans. Catalogue: `/home/artem/Documents/diplom-main`.
- **Test project**: `spring-petclinic-microservices` (Spring Cloud, Maven, monorepo, 8 services; in docker-compose 11 services). Path: `/home/artem/Documents/diplom-test/...`.
- **Purpose of the session**: Test the tool for all functions on a live cluster and collect material/screenshots for the report (tests, metrics, dashboards, performance, security).

<a id="2-история-работы-хронология"></a>

## 2. History of work (chronology)

1. **Fixed bug** in `internal/integration/kubernetes.go`: The `runOutput` function used `cmd.CombinedOutput()` (stdout+stderr glue). On Kubernetes ≥ 1.33, `kubectl get endpoints -o json` writes in the stderr warning `Warning: v1 Endpoints is deprecated...`, it hit JSON → `json.Unmarshal` fell → endpoint check falsely failed. Fix: Separate capture of stdout/stderr. Commit `1248d92`. Neighboring `run` is intentionally left on `CombinedOutput` (only success/error is required).
2. **Documents created**: `docs/architecture.md` (architecture + protection), `docs/testing.md` (testing method + bug parsing).
3. **cluster**: minikube recreated to **4 CPU/6 GIB** (kvm2, k8s v1.35.1), included `metrics-server`. (The old 4 GB did not hold the stack.)
4. **Deploy petclinic**: kompose is downloaded to `/tmp/kompose` (without installation in the system), `docker-compose.yml` is converted to `/tmp/petclinic-k8s` (as does the Pipeline).
   - Degradation scenario: all 11 under 2 GB quota → admitted 4, the rest blocked
     (diagnosis test).
   - Healthy stack: the core of 7 services (config, discovery, api-gateway, customers, vets, etc.)
     visits, admin), images preloaded to VM, quota raised to 5 GB.
5. **Monitoring** (namespace `monitoring`): Deployed Prometheus + Grafana + kube-state-metrics (`/tmp/monitoring.yaml`). Exporter DORA – `serve-dora` on the host (: 9091), Prometheus scrambles it via `host.minikube.internal`. In Grafana - 3 dashboard.
6. **The load.**: Under `loadgen` (busybox) in namespace, `default` hits petclinic services (~440 req/s). Application metrics (`/actuator/prometheus`) are set in Prometheus.
7. **Security**: kube-bench (Job with hostPath, `/tmp/kube-bench-job.yaml`), kubescape (`/tmp/kubescape`, v4.0.9) according to petclinic manifestos.

<a id="3-результаты-тестирования"></a>

## 3. Test results

| Test | Result |
|------|-----------|
| Unit tests (`go test ./...`) | 132 test, all `ok`; build/vet is clean. |
| `analyze` petclinic | java / spring-boot / microservices / testing=true |
| Generation (basic/deploy/security) | correct Jenkinsfile, observability files, Security Scan stage |
| Static checks | base 5/5, deploy 8/8 `[OK]` |
| `--check-tools` | I have found the lack of kompose failed. |
| Live: healthy stack | pods 7/7, deployments 7/7, endpoints 7/7, metrics — `passed` |
| Living: degradation | deployments 4/11, endpoints 4/11, 75 warning events (quota) - `failed` |
| Fix endpoints on v1.35 | 0 parsing errors JSON in both runs |
| Eureka | registered API-GATEWAY, CUSTOMERS/VETS/VISITS-SERVICE, ADMIN – the application is functional |
| App opens (smoke) | `passed 200` (~15 ms); UI on `http://localhost:18080/` |
| Productivity | ~ 440 req/s; mean latency 0.7 is 1.8 ms. JVM heap 48–60 MiB |
| Resilience (`--failure-tests`) | rollout restart ~ 5.5 c, pod deletion ~ 5.4 c recovery |
| kube-bench (CIS) | 56 PASS / 14 FAIL / 56 WARN |
| kubescape | NSA 70.00, cis-v1.10.0 78.79; 39 passed / 8 failed controls |
| DORA (`report-dora`) | frequency 1.96 /day, CFR 0.40, lead time 330 c, MTTR 1200 c |

<a id="4-ключевые-находки"></a>

## 4. Key findings

- **The main bug** (JSON parsing due to stderr-warning) - found by a live integration test, unit tests with mocks did not catch it. Corrected and confirmed live. Strong material in the chapter on testing methodology.
- **Analyzer limitations on Java/Maven**: Dependencies from `pom.xml` are not sorted out (`dependencies: null`), because of this, the complexity of 8 services = `low`, Maven does not fall into `build_tools`. Honestly fix it as a direction of improvement.
- **kubescape v4**: The short name `cis` does not work, you need a full `cis-v1.10.0` (transmitted via `--kubescape-framework`).
- **The Kubescape Threshold** `--compliance-threshold 75`: NSA 70% (< 75 → assembly would fall), CIS 78.79% (passed) - gate really works.

<a id="5-созданные-файлы-и-артефакты"></a>

## 5. Files and artifacts created

In the repository (untracked drafts, except for the commit fix):
- `docs/architecture.md`, `docs/testing.md`, `docs/testing-session-context.md` (this file)
- `demo-tests.sh` - demos by section (`bash demo-tests.sh 1..7`)
- `TESTING-GUIDE.md` - full run scenario for all tests

In `/tmp` (ephemeral, prior to reboot):
- `kompose` and `kubescape` – Tool Binaries
- `petclinic-k8s/` – manifestos from kompose `monitoring.yaml`; `kube-bench-job.yaml`
- `dora-reports/` - Examples of assemblies reports for DORA
- Reports: `kube-bench-report.txt`, `kubescape-out.txt`, `*-report.json`, dashboard `pt-gen-deploy/observability/grafana/dashboards/petclinic-performance.json`

Git: The only session commit is `1248d92` (fix `runOutput`). Documents and scripts are not commicated.

<a id="6-текущее-состояние-окружения-живое"></a>

## 6. Current state of the environment (live)

- minikube 6 GB/4 CPU, k8s v1.35.1, metrics-server.
- namespace `petclinic`: 7 Running services, `mem-cap` 5 GB quota.
- namespace `monitoring`: grafana, prometheus, kube-state-metrics.
- namespace `default`: Under `loadgen` (load), Job `kube-bench` (completed).
- On host: `serve-dora`: 9091; port forwards: 3000 (Grafana),: 9090 (Prometheus),: 18080 (api-gateway).
- Grafana dashboards: `petclinic-perf`, `dfnzhchyxab5sc` (DORA/CI-CD), `ffnzhchv6fshsf` (K8s).

<a id="7-запуск-восстановление-очистка"></a>

## 7. Start, restore, clean up

The full scenario of all tests is in `TESTING-GUIDE.md`. Restoring the forward port/load:

```bash
pkill -f '[k]ubectl port-forward'
kubectl port-forward -n monitoring svc/grafana 3000:3000 --address 127.0.0.1 &
kubectl port-forward -n monitoring svc/prometheus 9090:9090 --address 127.0.0.1 &
kubectl port-forward -n petclinic svc/api-gateway 18080:8080 --address 127.0.0.1 &
/home/artem/Documents/diplom-main/pipeline-tool serve-dora --input /tmp/dora-reports --listen :9091 &
```

Cleanup after report:

```bash
kubectl delete namespace petclinic monitoring
kubectl delete job kube-bench -n default
kubectl delete pod loadgen -n default
pkill -f '[k]ubectl port-forward'; pkill -f 'serve-dora'
```
