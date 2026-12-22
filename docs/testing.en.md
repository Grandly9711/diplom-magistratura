# Pipeline-tool testing

<details>
<summary>In other languages</summary>

[Русский](testing.md) · **English** · [简体中文](testing.zh-CN.md)

</details>

<a id="тестирование-pipeline-tool"></a>

A working note on how the program is tested and what defect was found during a live run. Write in your own words under the chapter of the diploma - here raw material and facts.

<a id="1-уровни-тестирования"></a>

## 1. Levels of testing

1. **Modular packet tests.** Covered by `analyzer`, `generator`, `projectfs`, `dora`, `k8sruntime`, `cli`, `integration`. Total 13 test files, 132 test functions, ~3200 lines of tests on ~4900 lines of code.

2. **Generator tests for determinism and compatibility.** The text of Jenkinsfile is compared as a string. It is checked that without new flags (security scans, etc.), the output does not change – backward compatibility.

3. **Integration tests of the `integration` package without a cluster.** The collection of snapshot of the cluster state is carried out as a collector function, static JSON - fixture are substituted in tests. So the logic of parsing kubectl-output is checked without real Kubernetes.

4. **Live run on the minikube.** Real Test: Build, Generation, `test-pipeline --run-kubernetes-checks` vs. Working Cluster. It was this level that found a defect that the modular tests did not see.

<a id="2-найденный-дефект-разбор-json-ломался-из-за-warning-в-stderr"></a>

## 2. Found defect: JSON parsing broke due to warning in stderr

<a id="симптом"></a>

### Symptom.
On a healthy cluster, the Kubernetes service endpoints check fell. In snapshot it was: `endpoints: unable to parse kubectl JSON`. So the program thought the cluster was broken, even though it was fine.

<a id="причина"></a>

### Reason
The `runOutput` function (in `internal/integration/kubernetes.go`) ran kubectl via `cmd.CombinedOutput()`, which glues the stdout and stderr. On Kubernetes 1.33+, the `kubectl get endpoints -o json` team writes a warning in **stderr**:

```
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
```

After gluing, this line was **first**, before `{`. JSON became invalid, `json.Unmarshal` fell, endpoint testing gave a false failure.

<a id="почему-модульные-тесты-не-поймали"></a>

### Why Modular Tests Have Not Been Caught
In tests, teams wet and fixture returns a pure JSON without stderr. The real kubectl on the new version of the cluster writes a warning in stderr - this was not in the mock data. The defect manifests itself only on the live cluster of the desired version.

<a id="исправление"></a>

### Correction
`runOutput` now splits threads: parsite stdout, and stderr uses only for error text.

```go
var stdout, stderr bytes.Buffer
cmd.Stdout = &stdout
cmd.Stderr = &stderr
if err := cmd.Run(); err != nil {
    message := strings.TrimSpace(stderr.String())
    if message == "" {
        message = strings.TrimSpace(stdout.String())
    }
    return nil, fmt.Errorf("%s %s failed: %w: %s", name, strings.Join(args, " "), err, message)
}
return stdout.Bytes(), nil
```

Neighboring `run` is intentionally left on `CombinedOutput`: its output does not parse, you only need success/error and error text, and the stderr there is just useful. That is, the function is corrected exactly where it is important.

<a id="проверка-исправления-живой-кластер-kubernetes-v1351"></a>

### Correction check (living cluster, Kubernetes v1.35.1)

The root of the problem is visible right on the cluster - the warning goes in the stderr and when glued, it stands before JSON:

```
# старый путь (CombinedOutput, stderr+stdout):
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
{
    "apiVersion": "v1",

# после фикса (только stdout):
{
    "apiVersion": "v1",
    "items": [
```

Run the program itself against a living cluster after the fix:

```
[OK] Kubernetes API - kubectl can reach the Kubernetes API
[OK] Kubernetes nodes ready - Ready nodes: 1/1
[OK] Kubernetes pods ready - Ready pods: 7/7, restarts: 9
[OK] Kubernetes deployments available - Available deployments: 1/1
[OK] Kubernetes service endpoints - Services with endpoints: 1/1
Pipeline integration checks passed.
```

Endpoint checks, which used to fall with JSON parsing error, are now underway. Modular tests (132 functions) are green, `go build` and `go vet` are clean.

<a id="вывод-для-методики"></a>

### Conclusion for methodology
Mocks with perfect I/O can hide environment-dependent behavior (stderr, API warnings). Live integration testing caught what modular tests by their very nature couldn't catch. This is a good argument for multi-level testing.

<a id="3-как-воспроизвести"></a>

## 3. How to reproduce

```bash
go build ./...
go vet ./...
go test ./... -count=1

# живой прогон против текущего kubectl-контекста
./pipeline-tool test-pipeline . --run-kubernetes-checks --namespace kube-system
```

<a id="4-живой-тест-на-реальном-проекте-spring-petclinic-microservices"></a>

## 4. Live test on a real project (spring-petclinic-microservices)

The tool was run on a third-party project `spring-petclinic-microservices` (Spring Cloud, Maven, monorepo from 8 services; in `docker-compose.yml` 11 services together with zipkin/grafana/prometheus). The cluster is minikube, Kubernetes v1.35.1.

<a id="41-проверка-функций-инструмента"></a>

### 4.1. Verification of tool functions

| Function | Result |
|---------|-----------|
| `analyze` | Java, spring-boot framework, backend type, microservices+dockerized structure, testing=true |
| `generate` baseline | stages Build/Test with `mvn package` and `mvn test` |
| `generate` deploy+observability+DORA | Ensure Cluster / Deploy (`kompose convert` -> `kubectl apply` -> kube-hunter) / Benchmark / Publish reports; JSON - Grafana dashboards valid |
| `generate` +security | Security Scan: kube-bench (`--benchmark cis-1.9`) and kubescape (`framework nsa,cis --compliance-threshold 75`) |
| `test-pipeline` static | base 5/5, deploy 8/8 OK checks |
| `test-pipeline --check-tools` | found the absence of kompose in the system and correctly gave failed |

Analyzer limitations on Java/Maven (fixed honestly): dependencies from `pom.xml` are not understood (`dependencies: null`), because of this, the complexity of 8 services is defined as `low`, and Maven does not fall into `build_tools`.

<a id="42-два-живых-сценария"></a>

### 4.2. Two live scenarios.

Deploy went the same way that generates the Pipeline: `kompose convert` -> `kubectl apply`. The namespace had `ResourceQuota` hanging from memory as a node insurance.

**Scenario A is degradation.** All 11 services under the 2 GB quota are applied. The quota allowed 4 (config, discovery, admin, api-gateway), the remaining 7 rejected (`exceeded quota`). The instrument showed:

```
nodes 1/1 | pods 4/4 ready | deployments 4/11 | endpoints 4/11
events: 75 warning (первопричина — exceeded quota: mem-cap)
итог: checks failed
```

That is, he distinguished healthy pods (4/4) from inaccessible deployments and services without endpoints, and through events he output root cause.

**Scenario B is a healthy stack.** minikube recreated on 4 CPU / 6 GB with metrics-server, raised working core of 7 services (config, discovery, api-gateway, customers, vets, visits, admin). All `Running 1/1`, 0 restarts; services registered with each other in Eureka (`API-GATEWAY`, `CUSTOMERS-SERVICE`, `VETS-SERVICE`, `VISITS-SERVICE`, `ADMIN-SERVER`). The instrument showed:

```
nodes 1/1 | pods 7/7 | deployments 7/7 | endpoints 7/7
metrics: nodes=1 pods=7
итог: checks passed
```

All 11 services could not be raised at the same time due to environmental reasons, not tools: grafana/prometheus in compose is `build:`-images (not in the registry, you need an assembly), genai-service requires `OPENAI_API_KEY`, and the host memory on 11 JVM is not enough.

<a id="43-выводы"></a>

### 4.3. Conclusions

- The tool correctly distinguishes between the degradation and health of the same project.
- The fix from the 2 section (stdout/stderr division) is kept under real load: in both runs on the v1.35 cluster, there are zero errors of parsing JSON endpoints.
- Found analyzer limitations on Java/Maven honestly recorded as the direction of revision, and not issued as a feature.
