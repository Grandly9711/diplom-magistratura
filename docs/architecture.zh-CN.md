# 管道工具的结构

<details>
<summary>其他语言</summary>

[Русский](architecture.md) · [English](architecture.en.md) · **简体中文**

</details>

<a id="архитектура-pipeline-tool"></a>

用于理解和保护代码的文档。 描述方案的组成、数据如何进行以及作出关键决定的原因。 这是一个工作说明——在文凭的文本下用自己的文字重写。

<a id="1-что-делает-программа"></a>

## 1. 程序会做什么

Go上的CLI：分析工程，生成Jenkins - 管道(声明式，Groovy)，可以存入Kubernetes(minikube，k3s，外部)，通过kubectl检查集群状态，加入可观察性-资产，计数DORA - 度量，并运行可选的安全扫描。

切入点很简单：

```
main.go -> cli.Run(os.Args) -> os.Exit(код)
```

所有逻辑都在`internal/`包中。 没有外部依赖：没有`require`块的`go.mod`，只有标准库。 音量：~4900行代码，~3200行测试，132测试功能。

<a id="2-пакеты-и-зона-ответственности"></a>

## 2. 一揽子措施和责任

| 软件包 | 何者为主。 |
|-------|-----------------|
| `domain` | 仅限数据类型。 无有行为或上瘾。 |
| `analyzer` | 定义项目的语言，框架，结构，复杂性。 刚刚看文件。 |
| `projectfs` | 一般文件系统样本函数 (只读) |
| `generator` | 构建 Jenkins 文件文本和相关文件。 |
| `integration` | 生成管道并检查其+集群状态。 |
| `k8sruntime` | 运行时间的选择和验证：midkube / k3s / 外部。 |
| `dora` | DORA聚合-测量和出口到普罗米修斯。 |
| `cli` | 旗帜分析，命令调度，结果输出。 |

<a id="domain"></a>

### 域名
纯数据模型：`ProjectInfo`，`Config`，`PipelineResult`，`IntegrationOptions`/`IntegrationReport`，`KubernetesOptions`/`KubernetesSnapshot`，`DORAEvent`/`DORAMetricsReport`，可观察性和扫描仪选项，运行时常数。 没有逻辑 – 所以软件包不会创建导入周期，并且充当结构的单一真理源。

<a id="analyzer"></a>

### 分析器
`Detect(path) ProjectInfo`读取了令牌文件(`package.json`，`requirements.txt`，`pom.xml`，`go.mod`，`composer.json`，`*.csproj`)，并确定了语言，框架，类型，依赖性，结构(monorepo，微服务，嵌合)，测试的可用性，构建工具和耗竭策略。 `GetRecommendations`提供文字建议。 包裹不写任何内容给碟片。

<a id="projectfs"></a>

### 项目f
小型只读功能：`PathExists`，`HasHelmChart`，`HasKustomize`，`HasPackageScript`，`DetectAutomationTool`等。 之所以单独这样做，是因为`analyzer`和`generator`都需要同样的检查——重复被移除为一个包。

<a id="generator"></a>

### 发电机
`GeneratePipeline(info, config) PipelineResult` 收集 Jenkins 文件为字符串。 阶段：构建、测试(有测试时)、部署、安全扫描 部署战略：斯卡弗尔德、掌舵、Kustomize、Kubernetes、Docker-compose(通过kompose)、Docker。 kube-hunter与仓库相连；可选的kube-bench和kubescape(`security.go` )。 这里考虑的是可观察性和DORA步骤，一份文物和所需工具的清单。 输出是决定性的 – 相同的输入给出了相同的文本。

<a id="integration"></a>

### 融合
`TestPipeline(path, options) IntegrationReport`:
1. `analyzer.Detect` - > `generator.GeneratePipeline` - > 读取完成的 Jenkins 文件
2. 静态文本检查(有`pipeline {`，构建舞台，部署舞台，`kubectl`呼叫等)。
3. 检查工具的可用性(`exec.LookPath`)；
4. 实测集群：快照状态通过`kubectl ... -o json`(`kubernetes.go`)，度量衡(`kubernetes_metrics.go`)，事件和日志(`kubernetes_diagnostics.go`)，韧性测试(`kubernetes_resilience.go`)，HTTP烟雾(`kubernetes_smoke.go`)。

<a id="k8sruntime"></a>

### k8sruntime
`Resolve`/`ResolveStrict`/`IsSupported`. 默认情况下，迷你库可以设置一个旗帜或变量`KUBERNETES_RUNTIME`。 在严格模式中未知的运行时间会出错。

<a id="dora"></a>

### 朵拉 玛拉
`Aggregate(dir)`绕过`dora-report.json`文件，计数部署频率，准备时间，更改故障率，MTTR。 `PrometheusText`给出的文本为Prometheus格式，`Serve`提升HTTP - endpoint `/metrics`。 衡量标准被标为近似值(`approximation: true`)，这在报告的说明中得到了真实的反映。

<a id="cli"></a>

### 语句
旗下分析，5支队伍：`analyze`，`generate`，`test-pipeline`，`report-dora`，`serve-dora`。 收集`Config`和`IntegrationOptions`，打印结果。

<a id="3-направление-зависимостей"></a>

## 3. 依赖性的方向

```
cli ──> analyzer, generator, integration, dora, k8sruntime
integration ──> analyzer, generator, k8sruntime
generator ──> projectfs
analyzer ──> projectfs
все ──> domain
domain ──> (ничего)
```

图表为环形，底部为`domain`。 这给出了一个明确的规则：数据向上流，行为向外流出`domain`不会穿透。

<a id="4-ключевые-решения-и-почему-так"></a>

## 4. 关键解决方案和原因

1. **只是标准的图书馆** 在`go.mod`中没有外部依赖性。 Pros：小装配，没有供应链，没有更新和审计内容。 减：有些事情(kubectl汇报)是用手完成的。

2. **`domain`只属于类型。** 无导入，无循环，生成器仍具有定型性，数据结构在一个位置描述。

3. **Kubernetes通过`kubectl`+解析JSON，而非客户端-go。**不拖动巨大的依赖，与任何当前上下文和版本的kubectl合作，逻辑简单。 收费：您需要安装的 kubectl，而我们依赖于其输出格式( 见下文错误)。

4. **Jenkinsfile是按定律组装的** 没有模板作为依赖；输出通过行比较在测试中复制和验证。 反向兼容性：没有新旗帜，詹金斯文件的文本没有变化。

5. **`projectfs`因重复而删除。** `analyzer`和`generator`进行了同样的FS检查 - 组装在一个包中以避免分离。

6. **试针缝。** 集合 快照 集群取函数集 - 静态 JSON - 测试夹具 在测试中被替换，不需要集合。

7. **`run`和`runOutput`是分离的。** `run`使用`CombinedOutput`(只需要成功/错误文本)。 `runOutput` 将 stdout 隔离，因为它的输出被解析为 JSON。 详情见`docs/testing.md`。

<a id="5-возможные-вопросы-на-защите"></a>

## 5. 可能的辩护问题

- **为什么不去客户端？** 参见3解决方案：依赖性较少，与任何kubectl上下文合作，更容易解释；负 - 依赖kubectl和输出格式。
- 没有外部模板库(4溶液)的**为什么字符串生成而不是模板？**定型和可测试性。
- **如何在没有集群的情况下测试Kubernetes逻辑？**通过收集函数和JSON - 测试夹具(6溶液)；加上在迷你库贝上真实运行。
- **为什么DORA的衡量标准“近似”？** 的准备时间从`build_started_at`计算，而不是提交时间(尚未写成)；这一点在报告说明中作了明确说明。 诚实的限制，而不是错误。
- **副作用(文件记录)在哪里？** 集中在`generator`(管道记录)和`integration`(报告记录) `analyzer`和`projectfs`只是读取。
- 来自`pom.xml`的**已知的Java分析器的局限性。**依赖尚未被理解，因此Spring项目的复杂性可以定义为低。 子目录(`docker/`)内的多克文件并不总是可见的。 诚然，这被称为一种限制和改进方向。
