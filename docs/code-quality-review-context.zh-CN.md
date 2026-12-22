# 质量审查背景

<details>
<summary>其他语言</summary>

[Русский](code-quality-review-context.ru.md) · [English](code-quality-review-context.md) · **简体中文**

</details>

<a id="code-quality-review-context"></a>

此文件在添加Kubernetes集成检查，可观察性资产，DORA报告，复原力测试，烟雾检查，以及演示脚本后，获取了对当前实施情况的回顾。

未经用户明确批准，不得对本计划进行源代码修改。

<a id="review-goals"></a>

## 审查目标

- 寻找可能的bug和脆弱的行为。
- 识别重复的代码和过度扩展的功能。
- 标记代码，看起来太临时 或"写只是通过的时刻。"
- 提出紧凑，具体的建议。
- 保持工作行为完整，除非一个错误修复需要改变行为。

<a id="highest-priority-findings"></a>

## 最高优先调查结果

<a id="1-cli-parsing-is-too-broad-and-duplicated"></a>

### 1. CLI 解析范围太广且重复

文件数：

- `internal/cli/run.go`

目前症状：

- `Run` 定义了每个命令的所有旗帜，即使一个命令没有使用它们。
- 从旗帜映射到`domain.Config`和`domain.IntegrationOptions`是逐行重复的。
- `report-dora`和`serve-dora`在解析一个大共享旗集后是特殊案例。
- `flagTakesValue`是一个手动列表，每次加入字符串旗时都必须更新。

风险：

- 新旗帜在其中的一张地图中很容易被遗忘。
- 具体命令的验证不清楚。
- 文件会不断增长，并变得更难测试。

Proposed 变化：

- 将命令处理拆分为较小的函数：
  - `runAnalyzeCommand(args []string) int`
  - `runGenerateCommand(args []string) int`
  - `runTestPipelineCommand(args []string) int`
  - `runReportDORACommand(args []string) int`
  - `runServeDORACommand(args []string) int`
- 为解析旗帜引入小助手结构：
  - `pipelineFlags`
  - `kubernetesFlags`
  - `observabilityFlags`
- 添加转换帮助：
  - `toGeneratorConfig(flags pipelineFlags) domain.Config`
  - `toIntegrationOptions(flags pipelineFlags) domain.IntegrationOptions`
- 如果命令特定解析可以干净地接受当前CLI形状，则删除或减少`reorderArgs`。

建议的顺序：

1. 仅先提取映射助手。
2. 保持测试绿色。
3. 映射重复后分割命令解析器。

状态：

- 说定了
- `Run`现在发送到特定命令的处理器：`runAnalyzeCommand`，`runGenerateCommand`，`runTestPipelineCommand`，`runReportDORACommand`，和`runServeDORACommand`。
- 管道命令共享`registerPipelineFlags`，而DORA/exporter命令只注册自己的旗帜。
- `report-dora`和`serve-dora`不再剖析无关的pipeline/Kubernetes旗。
- 现有路径验证和Jenkins - 仅保留平台验证，用于项目管道指令。

<a id="2-scale-downup-recovery-check-can-pass-too-loosely"></a>

### 2. 缩放 down/up 回收检查可以太松散通过

文件数：

- `internal/integration/kubernetes_resilience.go`

目前症状：

- `waitForKubernetesScaleDown`或将`AvailableDeployments == 0`或`ReadyPods == 0`视为足够。
- 它没有核实所选部署是否具体达到零复制品。
- 它使用聚合快照计数器，因此命名空间中另一个退化的工作量可以影响结果。

风险：

- 规模故障测试可能通过，因为一些无关的pod/deployment已经下线。
- 在具有多重工作量的命名空间中，结果可能令人产生误解。

Proposed 变化：

- 在比例尺检查中添加选中的部署身份。
- 收集选定部署的具体部署状态。
- 恢复后优先使用`kubectl rollout status deployment/<name>`。
- 在有服务选择器可用时，可选择验证选定服务的服务端点。

建议的顺序：

1. 保持当前公共旗帜行为。
2. 添加帮助读取一个名称的部署。
3. 更新测试以包含不相关的退化对象，并证明选定的部署驱动结果。

<a id="3-generated-jenkins-json-reports-are-fragile-shell-strings"></a>

### 3. 生成的 Jenkins JSON 报告是脆弱的 shell 字符串

文件数：

- `internal/generator/generator.go`

目前症状：

- `getPipelineReportCommands`和`getDORAReportCommands`使用外壳`printf`建造JSON。
- 来自Jenkins环境变量的值被插入到JSON中，而不让JSON逃脱。
- `jsonValue` 修饰引用一个集合值，很容易被误用到带有背鞭或引用的值。

风险：

- 包含引文，背鞭，或新线的分支名称可以产生无效的JSON。
- 代码看起来很紧凑，但很脆弱。

Proposed 变化：

- 使用小的外壳安全帮助块生成报告。
- 偏好`cat > file <<'JSON'`只用于静态字段，然后在可用时使用工具。
- 由于Jenkins代理可能并不总是拥有`jq`，因此实际更安全的选择是：
  - 以隐藏的 shell 变量写入 key/value 线条；
  - 或生成来自 `pipeline-tool` 本身在后期命令中的报告。

短期固定：

- 添加包含引文的branch/build env值的测试。
- 如果`jsonValue`仍有需要，则用更清晰的`jsonStringLiteral`行为替换。

更好的长期固定：

- 添加一个`pipeline-tool write-report`样式命令并从Jenkinsfile调用。

状态：

- 处理完眼前的易碎壳问题
- `pipeline-report.json`和`dora-report.json`现在由Jenkins Groovy `script`区块与`groovy.json.JsonOutput.toJson(report)`一起写成。
- `benchmark-results.json`也是在基准 shell 命令运行后从一个Jenkins Groovy `script`块写成的。
- 生成的管道不再用壳体`printf`来构建这些JSON文件。
- 现在测试检查`JsonOutput` / `writeFile`，并防守旧壳`printf` JSON模式。

<a id="4-scriptscheck-pipeline-on-projectsh-is-now-too-large"></a>

### 4. `scripts/check-pipeline-on-project.sh` 现在太大了

文件数：

- `scripts/check-pipeline-on-project.sh`

目前症状：

- 许多全球变量。
- 许多布尔旗帜驱使着漫长的必经之路。
- `generate`，`test-pipeline`，和DORA聚合的指令组装是分散的。
- 剧本正在进行本地语言烟雾测试，迷你库贝部署，Kubernetes服务集成，管道工具集成，以及DORA导出一个文件。

风险：

- 很难解释旗帜之间的相互作用。
- 容易引入意外副作用，尤其是围绕破坏性检查。
- 很难测试超过`bash -n`。

Proposed 变化：

- 保留脚本作为切入点，但提取命令构建者：
  - `build_generate_command`
  - `build_test_pipeline_command`
  - `build_dora_command`
- 添加 `print_command` 帮助 用于一致的命令回声。
- 将全局组成明确命名的区段。
- 添加护栏：
  - a。如果使用`--scale-failure-test`而不使用`--selector`，则提前失效；
  - `--failure-tests` 是否使用时未使用`--run-kubernetes` 警告；
  - 避免在目录中运行不包含任何`dora-report.json`的DORA聚合。

除非文件继续增长，请不要分割成多个脚本。

<a id="medium-priority-findings"></a>

## 中度优先调查结果

<a id="41-kubernetes-runtime-was-minikube-only"></a>

### 4.1 Kubernetes 运行时间仅为微型库贝

文件数：

- `internal/cli/run.go`
- `internal/generator/generator.go`
- `internal/integration/integration.go`
- `scripts/check-pipeline-on-project.sh`

目前症状：

- 生成的Jenkinsfiles假设`minikube`用于Kubernetes靴子和本地图像加载。
- Live Kubernetes集成检查即使目标集群可以是`k3s`或任何现有的kubectl上下文，也需要`minikube`。

状态：

- 为`k3s`和通用外部集群完成。
- CLI和脚本现在接受`--kubernetes-runtime minikube|k3s|external`。
- `minikube`保持现有的start/update-context行为。 (替换为29.09.2026：M0.2使用--keep-context和明文的--context；更新文本已删除)。
- `k3s`和`external`使用目前的`kubectl`上下文，不尝试启动集群服务。
- 为`k3s`生成的Jenkinsfile避免了`minikube docker-env`，并通过`KUBERNETES_IMAGE_PUSH`使用`docker build`+opt-in/controlled `docker push`行为。

执行细节：

- `domain.KubernetesOptions`现在有`Runtime`，`domain.KubernetesReport`在JSON报告中包括了`runtime`。
- `domain.Config.Deployment`现在拥有`KubernetesRuntime`，因此生成器可以决定如何拖曳和构建图像。
- 运行时常数生活在`internal/domain/kubernetes.go` 中：
  - `minikube`
  - `k3s`
  - `external`
- `internal/cli/run.go`对`generate`和`test-pipeline`的`--kubernetes-runtime`进行验证。
- `internal/integration/integration.go`先解决选项的运行时间，再解决`KUBERNETES_RUNTIME`，再解决默认运行时间到`minikube`。
- 对于`minikube`，整合检查仍需要`minikube`和`kubectl`，然后运行`minikube status/start/update-context`。 (替换为29.09.2026：M0.2使用--keep-context和明文的--context；更新文本已删除)。
- 对于`k3s`和`external`，整合检查只需要`kubectl`，然后验证`kubectl config current-context`和`kubectl cluster-info`。
- `internal/generator/generator.go`为迷你库保持`Ensure Minikube Cluster`，为`k3s`/`external`生成`Ensure Kubernetes Cluster`。
- 对于`k3s` / `external`，生成的Docker部署命令使用：
  - `docker build -t <image>:latest .`
  - `docker push <image>:latest` 何时 `KUBERNETES_IMAGE_PUSH` 未设定为 `false`
  - `kubectl create deployment ... --dry-run=client -o yaml | kubectl apply -f -`
- `scripts/check-pipeline-on-project.sh`验证后将`--kubernetes-runtime`同时转发至`generate`和`test-pipeline`。
- 测试涵盖CLI解析，不支持运行时拒绝，报告运行时序列化，k3s工具要求，以及k3s Jenkinsfile生成。

已知限制：

- 程序不安装或启动`k3s`；这对IoT/edge设备来说是故意的，因为启动系统服务需要主机权限。
- `k3s`路径假设当前的`kubectl`上下文可以到达集群，通常通过`KUBECONFIG=/etc/rancher/k3s/k3s.yaml`或复制的kubeconfig。
- `k3s`图像传送目前假定一个登记册可以被集群所达到。 未来的改进可以增加明确的战略，如`registry`、`ctr-import`或`skip-build`。

<a id="5-integration-live-check-has-hard-coded-minikube-resources"></a>

### 5. 整合现场检查有硬码的迷你库be资源

文件数：

- `internal/integration/integration.go`

目前症状：

- `minikube start`使用硬码驱动程序，CPU，内存，和磁盘大小。
- 这些值与脚本级环境的覆盖不同。

风险：

- CLI行为和脚本行为漂移。
- 使用受限机器的用户即使其脚本配置成功，也可能失败现场检查。

Proposed 变化：

- 添加可选的Kubernetes/minikube字段：
  - 驱动程序
  - 针头
  - 内存
  - 磁盘大小
  - 配置文件
- 或者读取脚本已经使用过的相同的环境变量：
  - `MINIKUBE_DRIVER`
  - `MINIKUBE_CPUS`
  - `MINIKUBE_MEMORY`
  - `MINIKUBE_DISK_SIZE`
  - `MINIKUBE_PROFILE`

状态：

- 使用环境变量完成。
- `internal/integration/integration.go`现在读作`MINIKUBE_PROFILE`，`MINIKUBE_DRIVER`，`MINIKUBE_CPUS`，`MINIKUBE_MEMORY`，和`MINIKUBE_DISK_SIZE`。
- 默认仍为`minikube`，`docker`，`2`，`4096`，和`10g`。
- 现场检查现在使用`minikube status`，`minikube start`，和`minikube update-context`的选定配置文件。 (替换为29.09.2026：M0.2使用--keep-context和明文的--context；更新文本已删除)。
- 后续漂移也被固定：生成的Jenkinsfiles和root `minikube.sh`现在使用`MINIKUBE_PROFILE`而不是假设`minikube`配置。

<a id="6-tool-availability-detection-is-substring-based"></a>

### 6. 工具可用性检测基于子字符串

文件数：

- `internal/integration/integration.go`

目前症状：

- 通过检查Jenkins文件是否包含像`tool + " "`或`command -v tool`这样的字符串来推断所需的工具。

风险：

- 误报和假底片是可能的。
- 添加生成的命令会隐含修改工具检查行为。

Proposed 变化：

- 拥有生成器返回或曝光所需的工具元数据。
- 短期：将工具检测模式集中到一个有测试的帮助器中。

状态：

- 说定了
- `internal/integration/integration.go`现在集中了在`requiredToolsFromContent`和`commandReferenced`中的检测。
- 工具检测现在使用命令边界匹配，而不是直接的子字符串检查。
- 测试涵盖真实的命令引用和仅次串的误报，如`helmfile`和`dockerized`。
- `domain.PipelineResult`现在包括`required_tools`。
- `internal/generator/generator.go`为生成的Jenkins管道填充`required_tools`。
- `internal/integration/integration.go`现在更喜欢生成器元数据，并且只保留内容检测作为倒置。

<a id="7-observability-assets-are-raw-jsonyaml-strings"></a>

### 7. 可观察性资产是原始的JSON/YAML字符串

文件数：

- `internal/generator/observability.go`

目前症状：

- 格拉法纳仪表板和普罗米修斯规则是手写字符串。
- 测试只验证一些面板的仪表板和字符串碎片的有效JSON。

风险：

- 方便通过编辑打破JSON/YAML。
- 难于再利用常见的仪表板面板构造。

Proposed 变化：

- 对于Grafana仪表板，使用Go structs和`json.MarshalIndent`。
- 对于Prometheus YAML，要么保留静态字符串，要么使用小模板。
- 通过重点测试保持生成输出稳定。

状态：

- 给格拉法纳仪表板做的
- `kubernetes-overview.json`和`pipeline-observability.json`现在由带有`json.MarshalIndent`的Go结构生成。
- Prometheus YAML和Markdown音符目前仍为静态字符串，因为它们很短，而且大多是prose/config片段。

<a id="8-dora-aggregation-has-simple-but-debatable-semantics"></a>

### 8. DORA 聚合词有简单但有争议的语义

文件数：

- `internal/dora/dora.go`

目前症状：

- 状态为`failed`或回滚时的`failed_deployments`递增是真实的。
- 准备时间使用构建开始，而不是承诺时间戳。
- Deployment频率在存在不到2倍的印章时返回`successful`。

风险：

- 启动演示可以接受量度，但应当作为近似值记录。
- 用户可能将其解释为严格的DORA定义。

Proposed 变化：

- 在报告output/docs.中添加明确的`Approximation`或注释
- 考虑添加源字段：
  - `lead_time_source: build_started_at`
  - `frequency_window_days`
- 稍后，支持会在有时间戳的情况下进行。

状态：

- 用于明确的启动语义学。
- `DORAMetricsReport`现在包括`approximation`，`lead_time_source`，`frequency_window_days`，和`notes`。
- 普罗米修斯的输出现在包括带有描述近似语义的标签的`pipeline_tool_dora_info`。
- CLI摘要印刷版approximation/source/window 元数据。
- 生成的DORA现在表示，当前聚合是一个近似。

<a id="low-priority--cleanup-findings"></a>

## 低优先级/清理结果

<a id="9-repeated-stage-append-pattern-in-jenkins-generator"></a>

### 9. 在 Jenkins 生成器中重复的“ 阶段附件” 模式

文件数：

- `internal/generator/generator.go`

目前症状：

- 每个Jenkins级都是按行逐行手工附加的。

Proposed 变化：

- 添加帮助者：
  - `appendStage(lines []string, name string, commands []string) []string`
  - 选项`appendStageWithWhen`

福利：

- 少观音声。
- 方便添加不复制- 粘贴的新阶段。

<a id="10-domain-types-are-becoming-a-catch-all"></a>

### 10. 域型正成为包罗万象

文件数：

- `internal/domain/project.go`
- `internal/domain/config.go`
- `internal/domain/integration.go`
- `internal/domain/kubernetes.go`
- `internal/domain/dora.go`

目前症状：

- 项目分析 DTO，生成器配置，集成配置，Kubernetes 报告结构，弹性结构，和 DORA 结构都生活在一个文件中。

Proposed 变化：

- 拆分到同一包内的文件：
  - `project.go`
  - `config.go`
  - `integration.go`
  - `kubernetes.go`
  - `dora.go`

行为没有改变。

状态：

- 说定了
- 之前的call-all `internal/domain/types.go`被拆分为同一`domain`包内的焦点文件。
- 类型名称，JSON标签，以及包级API被故意保留不变。

<a id="11-script-and-cli-use-different-names-for-similar-concepts"></a>

### 11. 脚本和CLI 对类似概念使用不同名称

实例：

- 脚本：`--run-kubernetes`
- CLI: `--run-kubernetes-checks`
- 脚本：`--dora-prometheus`
- CLI: `--prometheus-output`

Proposed 变化：

- 保持向后兼容性，但对齐文档并考虑别名。

状态：

- 使用后向兼容的别名完成。
- CLI现在接受`--run-kubernetes`作为`--run-kubernetes-checks`的别名.。
- CLI现在接受`--dora-prometheus`作为`--prometheus-output`的别名.。
- `scripts/check-pipeline-on-project.sh`现在接受`--run-kubernetes-checks`作为`--run-kubernetes`的别名.。
- `scripts/check-pipeline-on-project.sh`现在接受`--prometheus-output`作为`--dora-prometheus`的别名.。

<a id="suggested-refactor-plan"></a>

## 建议的修改 Plan

<a id="step-1-safety-fixes-only"></a>

### 步骤 1：仅安全修复

在广泛清理之前，纠正那些可能误导或出其不意的行为：

1. 将down/up 的校验范围严格到选中的部署。
2. 在`check-pipeline-on-project.sh`中添加防護鐵，用于破坏性旗帜。
3. 添加Jenkins JSON报告逃逸的测试。

<a id="step-2-reduce-duplication"></a>

### 步骤2：减少重复

1. 提取 CLI 旗对配置映射助手。
2. 提取 Jenkins 阶段建设助手。
3. 提取脚本命令构建器。

状态：

- CLI旗对配置绘图帮助完成。
- `internal/cli/run.go` 现在收集解析的旗帜为`cliOptions`。
- 发电机和集成选项是通过`buildGeneratorConfig`，`buildIntegrationOptions`和`buildObservabilityOptions`建造的。
- 指挥行为和旗帜名称被故意保留不变。
- Jenkins阶段建设助力完成。
- `internal/generator/generator.go`现在使用`appendJenkinsStage`而不是重复的手动舞台块附加。
- 生成的詹金斯文件行为被故意保留不变。
- 脚本命令构建器完成。
- `scripts/check-pipeline-on-project.sh`现在通过`build_generate_command`，`build_test_pipeline_command`和`build_dora_command`来构建`generate`，`test-pipeline`，以及DORA聚合指令。
- 命令打印现在通过一个`print_command`帮助器。
- 脚本行为和旗帜名称被故意保留不变。

<a id="step-3-improve-generated-assets"></a>

### 步骤3：改进生成的资产

1. 将 Grafana 仪表板的生成从原始字符串移动到结构。
2. 添加更清晰的DORA近似值fields/docs.
3. 可选性：为`serve-dora`添加一个生成的Prometheus 刮切配置。

状态：

- 说定了
- Grafana仪表板生成器现在使用structs和`json.MarshalIndent`。
- DORA近似fields/docs包含在JSON，CLI，Prometheus 元数据中，并生成音符。
- `observability/prometheus/dora-exporter-scrape.yml`是在启用Prometheus和DORA可观察性时生成的，包括`pipeline-tool serve-dora`刮切目标示例。

<a id="proposed-first-change-batch"></a>

## Proposed 首个更改批次

如果批准，第一个代码更改应当是小而低的风险：

1. 在 `scripts/check-pipeline-on-project.sh` 中添加护栏：
   - 如果使用`--scale-failure-test`而不使用`--selector`，则失败；
   - 如果使用`--failure-tests`而不使用`--run-kubernetes`，则失败；
   - 警告`--dora`聚合输入是否没有`dora-report.json`。
2. 实际情况下添加测试或外壳验证：
   - `bash -n scripts/check-pipeline-on-project.sh`;
   - 保持`go test ./...`状态。

原因：

- 它减少了破坏行动的风险。
- 它不会改变核心Go行为。
- 在作出更大的修改之前，审查比较容易。

状态：

- 说定了
- `--failure-tests`现在需要明确的`--run-kubernetes`。
- `--scale-failure-test`现在需要明确的`--failure-tests`。
- `--scale-failure-test`现在需要`--selector <selector>`。
- 当输入目录没有`dora-report.json`时，DORA聚合会发出警告。
- Go执行和Kubernetes逻辑在本批中被故意保留不变。
- 缩放 down/up 校验 现在读取所选的 `deployment/<name>` 状态，而不是依赖于 聚合 命名空间 快照 计数器。

验证：

- Run `bash -n scripts/check-pipeline-on-project.sh`.
- Run `go test ./...`.
- 在任何构建或集群动作开始前，请检查危险旗标组合的错误路径。

<a id="approval-rule"></a>

## 核准规则

在用户批准特定批次之前，不得从上下文中修改代码。
