# Kubernetes 集成测试和可观测性实施背景

<details>
<summary>其他语言</summary>

[Русский](kubernetes-observability-integration-plan.ru.md) · [English](kubernetes-observability-integration-plan.md) · **简体中文**

</details>

<a id="kubernetes-integration-testing-and-observability-implementation-context"></a>

<a id="goal"></a>

## 目标

`pipeline-tool` 必须从 Jenkins 文件生成器演化为CI/CD 验证工具，可以：

- 产生Jenkins管道，用于Kubernetes部署在`minikube`，`k3s`上，或现有的外部集群；4。
- 对节点、吊舱、部署、服务、端点和事件进行Kubernetes集成现场检查；
- 在验证过程中提供实时状态跟踪；
- 为仪表板出口机器可读报告；
- 生成或支持 Prometheus，Grafana，Jenkins，基准，失败，和 DORA 度量视图。

执行工作应循序渐进。 默认单位测试不得需要活的Kubernetes集群。

<a id="current-state"></a>

## 当前状态

目前`internal/integration`中的Go集成流量可以：

- 在孤立的输出目录中生成 Jenkins 文件；
- 验证预期的Jenkins级和命令；
- 可选择检查本地工具是否存在；
- 可选择检查`minikube status`，启动微型Kube，并拨打`kubectl cluster-info`；
- 支持`k3s` / `external`运行时间通过当前`kubectl`上下文，而无需尝试启动集群服务；
- 收集Kubernetes节点、吊舱、部署、服务、服务端点、事件、日志、表和度量衡报告数据；
- 产生Prometheus、Grafana和Jenkins可观察启动器资产；
- 生成一个Jenkins `pipeline-report.json`，并存档的report/dashboard文物。

该寄存器还拥有 Bash 帮助器：

- `scripts/minikube-service-integration.sh`通过一个临时的卷曲吊舱进行集群内的HTTP烟雾检查。
- `scripts/realtime-service-watch.sh`打印 service/pod准备 快照和可选的NodePort HTTP检查。

这些脚本是有用的参考文献，但主要的CLI应该暴露一流的Go commands/options.

<a id="cli-shape"></a>

## CLI 形状

首先扩展 `test-pipeline`：

```bash
pipeline-tool test-pipeline ./project \
  --deploy \
  --run-kubernetes-checks \
  --kubernetes-runtime k3s \
  --namespace default \
  --selector app=myapp \
  --watch \
  --watch-interval 5s \
  --watch-duration 2m \
  --metrics \
  --events \
  --logs \
  --output-report integration-report.json
```

后期可能的命令：

```bash
pipeline-tool observe-k8s --namespace default --watch --metrics
pipeline-tool generate-observability ./project --prometheus --grafana --jenkins --dora
pipeline-tool report-dora --input ./pipeline-reports
```

<a id="domain-model-additions"></a>

## 域模型添加

添加结构化选项到`domain.IntegrationOptions`：

```go
Kubernetes struct {
    Runtime       string
    Namespace     string
    Selector      string
    Watch         bool
    WatchInterval string
    WatchDuration string
    Metrics       bool
    Events        bool
    Logs          bool
}

Observability struct {
    Enabled      bool
    Dashboards   bool
    Prometheus   bool
    Grafana      bool
    Jenkins      bool
    Benchmarks   bool
    DORA         bool
    FailureTests bool
}
```

如果 CLI 解析应当保持简单，则将持续时间作为 `domain` 中的字符串，或者如果验证属于 CLI，则使用 `time.Duration`。

添加报告字段：

```go
Kubernetes *KubernetesReport `json:"kubernetes,omitempty"`
Metrics    *MetricsReport    `json:"metrics,omitempty"`
```

<a id="kubernetes-checks"></a>

## Kubernetes 检查

对于`--run-kubernetes-checks`，通过`kubectl`进行检查。

运行时间行为：

- `minikube`：verify/start 配置的 minikube 配置，然后更新 kubectl 上下文；
- `k3s`：需要现有的kubectl上下文，通常来自`KUBECONFIG=/etc/rancher/k3s/k3s.yaml`；
- `external`：需要已有的kubectl上下文，而不尝试集群靴子陷阱。

对于IoT和单板部署，更喜欢使用集群可达到的图像注册的`--kubernetes-runtime k3s`。

使用 JSON 输出并用标准库解析：

```bash
kubectl get nodes -o json
kubectl get pods -n <namespace> -o json
kubectl get deploy -n <namespace> -o json
kubectl get svc -n <namespace> -o json
kubectl get endpoints -n <namespace> -o json
kubectl get events -n <namespace> --sort-by=.lastTimestamp -o json
```

核心pass/fail规则：

- 所有节点必须准备就绪；
- 选中的显示器必须运行或成功；
- 所选的舱必须具备准备状态的真实性，除非成功；
- 集装箱等待原因，如`CrashLoopBackOff`、`ImagePullBackOff`、`ErrImagePull`和`CreateContainerConfigError`应失效；
- 集装箱重启计数应记录下来，以后可低于可配置阈值；
- 部署必须具备所希望的复制品；
- 除非明确豁免，否则服务应有终点；
- 最近发生的警告事件应该在报告中出现。

<a id="real-time-watch"></a>

## 实时监视

`--watch`设定后，民意调查Kubernetes状态直至`--watch-duration`到期。

每一快照应包括：

- 时间戳；
- 准备节点/总节点；
- 备用舱/总舱；
- 集装箱全部重新启动；
- 现有部署/总部署；
- 具有终点/总服务的服务；
- 备选CPU/memory 度量衡；
- 退化的物体名称和原因。

示例控制台输出：

```text
[12:30:05] nodes 1/1 | pods 4/4 | deployments 2/2 | endpoints 2/2 | restarts 0
[12:30:10] nodes 1/1 | pods 3/4 | deployments 1/2 | endpoints 1/2 | restarts 1 | degraded api-7f9c
```

退出代码：

- `0`，如果最终状态健康，没有观察到致命降解；
- 如果节点，吊舱，部署，或端点退化，则`1`。

<a id="metrics"></a>

## 计量

当 `--metrics` 设定时，请尝试：

```bash
kubectl top nodes
kubectl top pods -n <namespace>
```

如果无法使用度量器-服务器，请记录一个警告检查，而不是默认失败整个集成测试。

要捕获的量度：

- 节点CPU和内存；3。
- cock CPU和内存；
- c。恢复舱位；
- 部署可用性；
- 推出期限；
- 服务 服务端点 可用性。

<a id="dashboard-assets"></a>

## 盘式资产

稍后添加一个 `observability/` 生成器：

```text
observability/
  prometheus/
    prometheus.yml
    alert-rules.yml
  grafana/
    dashboards/
      kubernetes-overview.json
      jenkins-pipeline.json
      dora-metrics.json
      benchmark-results.json
  jenkins/
    pipeline-metrics.md
```

Prometheus/Grafana应可视化以下数据：

- Kubernetes 度数器/Kube-状态度数；
- Jenkins Prometheus 插件(如果有的话)；
- 生成了编审中的报告；
- 基准报告；
- DORA报告。

<a id="jenkins-metrics"></a>

## Jenkins 度量衡

生成的Jenkins输油管最终应归档：

```text
pipeline-report.json
integration-report.json
benchmark-results.json
```

有用的Jenkins/pipeline 度量：

- 建设持续时间；
- 试验时间；
- 部署期限；
- 队列时间( 如果有的话)；
- success/failure状态；
- 分支和承诺；
- 部署目标；
- 生成的图像名称；
- rollback/failure资讯。

<a id="benchmarks"></a>

## 基准

添加选入基准支持：

```bash
--benchmarks
```

可能的默认：

- Go: `go test -bench=. ./...`
- Node：如果脚本存在，`npm run benchmark`
- Python：如果配置的话，`pytest --benchmark-only`
- HTTP：后期仅在明确配置时支持 `k6`，`hey` 或 `wrk`。

基准结果应作为文物储存，并选用Grafana显示。

<a id="failure-and-resilience-tests"></a>

## 失败和复原能力测试

失败测试必须选入：

```bash
--failure-tests
```

可能的检查：

- 删除一个选定的吊舱，并测量恢复时间；
- 启动重新部署并衡量可用性恢复情况；
- down/up和测量服务端点的恢复。

绝对不要默认地进行破坏性测试。

目前实施的范围：

- `--failure-tests`是明显的突变选择输入，并允许Kubernetes检查；成功采集的`--metrics`在注入断层前需要；
- 要求`--selector`；没有它，则记录机器状态`not_run`，使报告不成功，不发生变异；
- 启动重新启动选定的部署，并需要与行动相关的生成或新的自有-Pod证据；
- 以UID为先决条件，删除一个通过原DeleteOptions拥有的Pod，并确认其拥有的替换；
- 与`--scale-failure-test`，解剖测试 Deployment UID同时缩放为零，并恢复准确的原复制数；
- 在故障测试之前和之后用`--smoke-url`进行真正的HTTP烟雾检查；
- 在`kubernetes.resilience`下将恢复性结果写入JSON报告。

以后可以开展的额外复原力工作：

- 改进规模down/up检查，并进行服务特定服务端点核查；
- 自动检测服务URL或管理`kubectl port-forward`以检查烟雾；
- 支持可配置的回收超时与观察时间分开；
- 在恢复能力测试失败后立即收集警告事件和退化的吊舱记录；
- 添加基准比较before/after失败行动；
- 通过诸如Chaos Mesh 或 LitmusChaos 等专用工具添加可选的混沌情景。

<a id="dora-metrics"></a>

## DORA 度量衡

持久性管道活动：

```json
{
  "commit": "abc123",
  "branch": "main",
  "build_started_at": "2026-05-31T10:00:00Z",
  "deployed_at": "2026-05-31T10:05:00Z",
  "deployment_status": "success",
  "rollback": false,
  "recovery_time_seconds": 0
}
```

使用这些事件来计算：

- 部署频率；
- 更改的准备时间；
- 变化故障率；
- MTTR.

目前实施的范围：

- `--dora` 添加一个写 `dora-report.json` 的 Jenkins 阶段；
- `dora-report.json`作为Jenkins文物存档；2。
- 报告内容包括承诺、分支、建设URL、建筑编号、build/deploy乘数戳、部署状态、部署战略、回滚旗以及恢复时间占位符；
- 生成的可观察性注释包括`observability/jenkins/dora-metrics.md`；
- 整合 JSON 报告记录，启用 DORA 上下文；
- `report-dora --input <dir>` 递归聚合 存档 `dora-report.json` 文件；4。
- 集合的JSON可以用`--output-report`写成；2。
- 总的衡量标准包括部署频率、平均准备时间、变化失败率、MTTR、回滚计数和事件总数；
- 组合的DORA 度量衡可以以 `--prometheus-output` 的普罗米修斯文本格式导出；
- `serve-dora --input <dir> --listen :9091`通过`GET /metrics`暴露总的DORA度量；
- 生成的 Grafana 仪表板包括DORA 部署频率、准备时间、改变故障率和MTTR 的面板。

以后可以执行的额外DORA工作：

- 根据成功的部署事件计算部署频率；
- 计算从承诺时间戳到部署时间戳而不是建立时间戳的准备时间；
- 根据失败的部署或回滚事件计算变化失败率；
- 从失败和回收事件计算MTTR；
- 将DORA HTTP出口国作为Kubernetes Deployment /Service 进行包装和运行；
- 在主Prometheus数据源之外使用时，添加 Grafana 提供DORA 出口商数据源。

<a id="advanced-observability-and-resilience-extensions"></a>

## 高级可观察性和复原力扩展

下一个执行层：

- 包装`serve-dora --input <dir> --listen :9091`作为Kubernetes的工作量；2。
- 可选择为分开刮去DORA出口商的仪表板添加数据源提供；
- 改进具有服务端点特性的down/up适应性测试；
- 延长HTTP烟雾检查，同时自动发现Kubernetes服务，并可选用端口前置。

安全说明：

- HTTP出口商和仪表板的更改是无损的，可先启用；
- 烟雾检查不改变Kubernetes状态，但可能需要network/port-forward配置；
- 缩放 down/up 测试具有破坏性，仍停留在 `--scale-failure-test` 之后，进行选择范围，并在失败后恢复复制品。

<a id="suggested-implementation-order"></a>

## 建议的执行令

1. 为Kubernetes可观察性选项添加域和CLI旗。 说定了
2. 加入Kubernetes JSON解析辅助器和单位测试，并使用静态测试夹具。 说定了
3. 添加现场节点检查。 说定了
4. 增加现场舱位检查。 说定了
5. 增加deployment/service/endpoint/event检查。 说定了
6. 添加表 快照。 说定了
7. 添加可选的度量衡集合。 说定了
8. 添加 JSON 报告输出。 说定了
9. 为 Prometheus/Grafana. Done 添加可观察资产生成。
10. 新增Jenkins报告文物。 说定了
11. 添加基准支持。 说定了
12. 添加选入failure/resilience测试。 完成启动重新启动和删除吊舱；规模和混乱情况仍然是未来可选的工作。
13. 添加DORA 报告生成。 为 Jenkins 工艺品生成、本地报告汇总和 Prometheus textfile 导出完成； HTTP出口商的一体化仍然是未来可选的工作。
14. 添加高级observability/resilience扩展：DORA HTTP出口商，DORA Grafana面板，用户提供的HTTP烟雾检查，以及选入比例失败测试；接下来是自动烟雾URL发现。

<a id="testing-strategy"></a>

## 测试战略

单位测试：

- 解析Kubernetes JSON 测试夹具；
- 评估healthy/degraded节点；
- (a) 评估healthy/degraded舱；
- 评估部署情况；
- 评估服务端点可用性；
- 验证 CLI 旗的传播。

综合测试：

- 继续现场进行微型库巴检查；
- (a) 不需要小库贝或kubectl在`go test ./...`中；
- 尽可能使用命令运行器接口，所以`kubectl`行为可以被嘲笑。
