# Context of K3S testing (for report)

<details>
<summary>In other languages</summary>

[Русский](k3s-report-context.md) · **English** · [简体中文](k3s-report-context.zh-CN.md)

</details>

<a id="контекст-тестирования-на-k3s-для-отчёта"></a>

Date: 2026-06-09. Raw materials for the chapter of the tool testing report on k3s: what was tested on a real cluster and with what results. Write in your own words under the text of the diploma.

<a id="1-зачем"></a>

## 1. Why?
`pipeline-tool` supports Kubernetes-runtime `k3s` (for edge/IoT). The goal is to show that the tool works on real k3s, not just minikube: project analysis, generation of k3s-oriented Jenkinsfile, live cluster checks, security scans.

<a id="2-окружения"></a>

## 2. Entities
- **Working cluster (VPS):** Debian 12, 4 CPU / 6 GB, KVM virtualization; k3s, Kubernetes **v1.35.5+k3s1**, `Ready` node. The light project **example-voting-app** (5 services on ready-made public images: vote, result, worker, redis, db) has been deployed. It's all up.
- **Local k3s (laptop):** host `honor`, k3s installed **formal instructions** (`get.k3s.io`), Kubernetes v1.35.5 +k3s1. Used for the lightweight **podinfo** app (official Helm chart).

<a id="3-что-работает-с-результатами"></a>

## 3. What works (with results)
<a id="31-анализ-проекта"></a>

### 3.1 Project analysis
`analyze` on podinfo: **go** language, backend type, dockerized; disassembled **dependency** (74 packet), `testing=true`, build_tools `[docker, make]`, deployment `[helm, docker]`. On the voting-app, the analysis is also correct (java, etc.).

<a id="32-генерация-k3s-пайплайна"></a>

### 3.2 Generation of k3s-pipeline
`generate ... --kubernetes-runtime k3s --deploy --image registry.local/...`:
- stages **Build / Test / Ensure Kubernetes Cluster** (k3s, not minikube) **/ Deploy** (`docker build` + conditional `docker push` under `KUBERNETES_IMAGE_PUSH`, kube-hunter) **/ Security Scan / Publish Pipeline Report**;
- observability/DORA flags are additionally written with Prometheus/Grafana assets and DORA reporting stages.

<a id="33-живые-проверки-кластера--главный-результат-vps-voting-app"></a>

### 3.3 Live cluster checks – the main result (VPS, voting-app)
`test-pipeline --run-kubernetes --kubernetes-runtime k3s --namespace vote`:
```
nodes 1/1 | pods 5/5 | deployments 5/5 | endpoints 4/4 | metrics nodes=1 pods=5
Pipeline integration checks passed.
```
The tool used the current kubectl-context k3s, reached API, collected metrics. Node under load: cpu ~ 14%, memory ~ 16% (large stock).

<a id="34-сценарий-деградации--диагностика-локальный-k3s-podinfo"></a>

### 3.4 Degradation scenario + diagnostics (local k3s, podinfo)
Running Pods, but Service without ready-made endpoint's:
```
pods 4/4 | deployments 1/1 | endpoints 0/1
degraded: service/podinfo has no ready endpoints
```
The tool outputs root cause in warning events: flannel `subnet.env`, errors readiness/liveness exec samples (`context canceled`), HPA did not receive metrics. This directly demonstrates the value of live checks: the tool catches the failure and shows the cause.

<a id="4-находки-и-честные-ограничения"></a>

## 4. Findings and honest limitations
- **Local podinfo doesn't get to green because of the environment, not because of the tool.** exec podinfo samples are cancelled by the containerd on the laptop (`context canceled`), so the pods do not fall into EndpointSlice (it is empty when Running-pods - confirmed: both legacy Endpoints and EndpointSlice are empty). There is no such problem on VPS.
- **flannel `subnet.env`** is transiently lost after rebooting/sleeping machine → temporary `FailedCreatePodSandBox`; treated with `sudo systemctl restart k3s`.
- **k3s + assembly Docker** requires registry-qualified `--image` by design: on a non-minikube cluster, the image must be placed in a registry accessible to the cluster.
- For a guaranteed green **local** screenshot, an application without exec samples (for example, `nginx`) is sufficient.

<a id="5-цифры-для-отчёта-рабочий-k3s-vps"></a>

## 5. Figures for the report (working k3s, VPS)
- Node `Ready`, Kubernetes **v1.35.5+k3s1**.
- Healthy stack: **pods 5/5, deployments 5/5, endpoints 4/4 → passed**.
- Degradation (locally): **endpoints 0/1**, the instrument revealed by root cause.
- Node resources under load: cpu ~ 14%, memory ~ 16%.

<a id="6-воспроизводимость"></a>

## 6. Reproducibility
- `scripts/k3s-test-server-setup.sh` – lifting k3s + tool assembly + deploy voting-app + basic live check.
- `scripts/k3s-demo-tests.sh` – full run through the 1 – 8 sections (autotests, analyze, generate, static checks, cluster state, live, resilience+smoke, kubescape/kube-bench).
- Precise commands for displaying piplins - see the section below / in the report.
