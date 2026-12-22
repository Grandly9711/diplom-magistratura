# Kubernetes 安全扫描仪背景( Kube- bench + kubescape)

<details>
<summary>其他语言</summary>

[Русский](security-scanners-context.ru.md) · [English](security-scanners-context.md) · **简体中文**

</details>

<a id="kubernetes-security-scanners-context-kube-bench--kubescape"></a>

此文件捕捉到在生成的Jenkins管道中添加**可选择、可扩展的政策** Kubernetes安全扫描的计划：`kube-bench`(CIS基准配置审计)和`kubescape`(framework/posture扫描)，同时进行现有的`kube-hunter`集成。

未经特定阶段的用户明确批准，不得从本计划中更改源代码。 这个文件只是计划

<a id="goal"></a>

## 目标

- 允许用户除当前`kube-hunter`步骤外，还可以选择从生成的管道中运行`kube-bench` and/or `kubescape`。
- 使每个用户需要的**政策设置可扩展**：选择CIS基准目标，kubescape框架(nsa/mitre/cis/custom)，以及供应定制政策files/directories.
- 默认情况下保留所有新行为选择和行为保留。

<a id="current-status-checkpoint"></a>

## 目前状况(检查点)

- 阶段 1 (Kube- bench)：**完成已校验( V)。**
- 阶段2(Kubescape)：**完成已校验( V)。**
- 阶段3(运行时间意识+harness/docs；范围精细)：**完成已校验( V)。**

每个阶段后进行标准验证(与工程f重构相同的工作流程)：`go build ./...`，`go vet ./...`，`go test -count=1 ./...`，`gofmt -l .`，外加一个实证情景矩阵，对照已建成的二进制(默认关闭/启用/kube-bench+kubescape组合/`--no-security`门/向后兼容，没有旗帜)和Kubernetes世代回归扫描(helm/kustomize/kubernetes/docker仍然产生预期命令)。 具体内容见以下每个阶段的状况区块。

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## (来自AGENTS.md——不违反)

- `internal/domain/AGENTS.md`：域名保留**无行为和无依赖**。 只在此添加选项 structs/fields；没有逻辑。
- `internal/generator/AGENTS.md`："保留生成的输出定型；测试时常坚持字符串碎片" 新的stages/commands必须具有定型并命令。 "在嵌入Jenkins Groovy字符串之前，要跳出 shell 命令"。
- `internal/AGENTS.md`：保留助手名称混凝土；集中文件系统的副作用； `cli`验证用户输入。
- 后向兼容性：没有新的旗帜，生成的Jenkinsfile必须和今天的字节相同(现存的`kube-hunter`行为不变)。

<a id="current-state-verified"></a>

## 目前状态( 已核实)

- `kube-hunter`已经生成：`shouldRunKubeHunter(config, strategy)`(安全启用+策略在skaffold/helm/kustomize/kubernetes/docker / docker-compose)和`getKubeHunterCommands()`(运行`aquasec/kube-hunter --pod`通过`kubectl run`，捕获日志，清理)。 兹附上**在部署阶段**在`getDeployCommands`中的内容。
- `getArchiveArtifacts(config)`列出了`pipeline-report.json`，`integration-report.json`，`benchmark-results.json`，可选`dora-report.json`，然后是`observability/**/*`。
- `domain.Config.Security`目前为`struct { Enabled bool }`(内含)。
- CLI安全线：`--no-security` → `cliOptions.noSecurity` → `config.Security.Enabled = !options.noSecurity`(run.go)。
- 注：上游`kube-hunter`存档于Aqua (~2024 )。 我们保留它，以进行反向兼容； `kubescape`(CNCF)是防未来姿态扫描仪，是推荐的默认前进。

<a id="design-decisions"></a>

## 设计决定

1. **他们跑到哪里去了？** A专用`Security Scan`级(与部署分离)，`KubeBench.Enabled || Kubescape.Enabled`时加。 放置了**部署后**(因此库贝-bench有集群)和**在发布管道报告前**。 `kube-hunter`留在原处(部署中)，以避免改变现有产出。
2. **央视网。** 所有扫描仪默认关闭。 它们还需要`Security.Enabled`(即不是`--no-security`)，匹配kube-hunter的大门。
3. **kubescape 可以运行，没有集群**(扫描仪manifests/charts)，所以即使没有`--deploy`也能工作。 **Kube- bench 审计 node/cluster 配置**，因此它只有可达到的集群才有意义；doc/help会声明这一点，舞台会对照目前的kubectl上下文运行。
4. **报告，不是硬的失败，默认。** 每个扫描仪会写一个JSON的文物；只有当一个阈值配置(kubescape `--compliance-threshold`，或一个kube-bench-bench 以后的非零政策)时，建筑才会失败。 此镜像项目现有的警告- vs- 失败风格。
5. **运行时意识默认值。** 对于`k3s`，默认kube- bench 基准为 k3s 合适的目标或标记结果咨询( 标准 CIS 在 k3s 上是响亮的)；kubescape 通常运行在任何运行时间。

<a id="policy-extensibility-the-core-requirement"></a>

## 政策广泛性(核心要求)

- **库贝弹簧**：`--benchmark <name>`选择CIS目标；'--config-dir
  <dir>` / custom control YAMLs let users add or override checks. Exposed via `--kube-bench-benchmark` and `--kube-bench-config`.
- **库贝scape**：多个框架(`scan framework nsa,mitre,cis,...`)，自定义frameworks/controls通过`--use-from <file>`，故障阈值通过`--compliance-threshold <n>`。 通过`--kubescape-framework`，`--kubescape-policy`，`--kubescape-threshold`等途径曝光。
- **一般政策包**：管道向两个扫描仪(mounted/copied)提供的一种共享的`--security-policy-dir <path>`，因此团队可以运送一个Org特定政策目录。 (Stage 3。) (中文(简体) )。

<a id="planned-changes-what-and-where"></a>

## 计划变化(在什么和在哪里)

<a id="domain--internaldomainconfiggo"></a>

### 域 - `internal/domain/config.go`

扩展内置的 `Config.Security` 结构( 没有逻辑，只有 DTO )：

```go
Security struct {
    Enabled   bool
    KubeBench KubeBenchOptions
    Kubescape KubescapeOptions
}

type KubeBenchOptions struct {
    Enabled   bool
    Benchmark string   // "", "cis-1.x", "k3s-..."
    ConfigDir string   // custom control directory
}

type KubescapeOptions struct {
    Enabled    bool
    Frameworks []string // nsa, mitre, cis, or custom names
    PolicyPath string   // custom framework/controls file (--use-from)
    Threshold  int      // 0 = report only; >0 = fail threshold
}
```

<a id="cli--internalclirungo"></a>

### CLI — `internal/cli/run.go`

- `cliOptions` + `pipelineFlagValues`：增加`kubeBench bool`，`kubeBenchBenchmark string`，`kubeBenchConfig string`，`kubescape bool`，`kubescapeFramework string`(混合分离)，`kubescapePolicy string`，`kubescapeThreshold int`。
- `registerPipelineFlags`：注册号为`--kube-bench`，`--kube-bench-benchmark`，`--kube-bench-config`，`--kubescape`，`--kubescape-framework`，`--kubescape-policy`，`--kubescape-threshold`(均为默认的off/empty/0)。
- `(flags) options()`：将其复制到`cliOptions`中。
- `buildGeneratorConfig`：设置`config.Security.KubeBench.*`和`config.Security.Kubescape.*`；在逗号上将`kubescapeFramework`分割为`[]string`(trim，drop empties)。
- `flagTakesValue`：添加取值旗(`--kube-bench-benchmark`，`--kube-bench-config`，`--kubescape-framework`，`--kubescape-policy`，`--kubescape-threshold`)，所以`reorderArgs`保持它们的值。
- `printHelp`：将新旗记录在安全科下。
- 验证：保持光线；允许自定义的benchmark/framework名称(扩展)，但拒绝负的`--kubescape-threshold`。

<a id="generator--new-internalgeneratorsecuritygo"></a>

### 发电机——新`internal/generator/security.go`

- 将已有的`shouldRunKubeHunter` / `getKubeHunterCommands` 移动到此处，以便凝聚( 纯粹的迁移，不改变行为)，或者把它们放在一起添加。
- 加入`shouldRunKubeBench(config)`，`getKubeBenchCommands(config)`，`shouldRunKubescape(config)`，`getKubescapeCommands(info, config)`，以及`securityScanSteps(info, config)`搭建舞台机体。
- `buildJenkinsfile`：在部署阶段之后，在发布管道报告之前，在 `shouldRunKubeBench || shouldRunKubescape` 时附加一个 `Security Scan` 阶段。
- `getArchiveArtifacts`：启用kube-bench时附加`kube-bench-report.json`，启用kubescape时附加`kubescape-report.json`。
- `requiredToolsForPipeline`：当 kubescape 启用时添加 `kubescape` (运行为本地二进制)；kube- bench 运行通过 `kubectl run`，因此它只需要 K8s 策略已经要求的 `kubectl` —— 如果 kube- bench 启用时没有 K8s 部署策略，则添加 `kubectl`。

<a id="generated-pipeline-shape-illustrative"></a>

### 生成的管道形状(插件)

kubescape( 明显扫描，不需要集群)：

```
kubescape scan framework nsa,cis ./k8s --format json --output kubescape-report.json --compliance-threshold 0
```

kube- bench(通过kubectl的容器，需要集群)：

```
kubectl delete pod kube-bench --ignore-not-found=true
kubectl run kube-bench --restart=Never --image=aquasec/kube-bench:latest -- --benchmark <b> --json | tee kube-bench-report.json
kubectl logs pod/kube-bench
kubectl delete pod kube-bench --ignore-not-found=true
```

已知的文档限制：一个赤裸的kube-bench pock 无法读取主机节点文件；完整的CIS节点检查需要一个带有hostPath挂载的作业。 阶段3可以生成一个适当的工作表(可选择从ConfigMap中获取用于定制政策的功能)。 v1保留了库贝猎人风格的轻量级引用，并记录了这一点。

<a id="staged-plan"></a>

## 分阶段Plan

<a id="stage-1-kube-bench-opt-in-benchmark-selectable"></a>

### 阶段 1：kube- bench( 选择输入，可选择基准)

- a。域名`KubeBenchOptions`； CLI `--kube-bench` `--kube-bench-benchmark` `--kube-bench-config`；发电机 `Security Scan` 级带有kube-bench命令；文物 + 需要的工具；帮助文本。
- 测试：旗帜传播；舞台仅在启用时才出现； benchmark/config 串行到命令中；禁用时默认输出不变。

现况：完成。

- 域名：`domain.KubeBenchOptions` + `Config.Security.KubeBench`和`IntegrationOptions.Security.KubeBench`(DTO-only，JSON-tagged)。
- CLI：`--kube-bench`，`--kube-bench-benchmark`，`--kube-bench-config`已注册，通过`cliOptions`/`buildGeneratorConfig`/`buildIntegrationOptions`绘制地图，加入`flagTakesValue`(reorderArgs)和`printHelp`。
- 生成器：新`internal/generator/security.go`配属`shouldRunSecurityScan`型，`getSecurityScanSteps`型，`shouldRunKubeBench`型，`getKubeBenchCommands`型。 启用Kube-bench后，部署后发射`Security Scan`级； `kube-bench-report.json`存档； `kubectl`加入了所需的工具(即使没有部署)。 `Security.Enabled`后面的Gated(因此`--no-security`禁用)。
- 集成：`TestPipeline`线程`config.Security.KubeBench`。
- 试验：`generator/security_test.go`(4病例)+`run_test.go` CLI传播。
- 验证绿色：`go build`/`vet`/`test ./...`/`gofmt -l`。 经验(已建二进制)：默认输出没有安全Scan/kube-bench(后向兼容)；启用输出会用`--benchmark` / `--config-dir` 线程和报告文物来释放舞台； `--no-security`压制了它。
- 已知限制(已记录)：一个赤裸的kube-bench sock不能读取主机节点文件；完整的CIS节点检查需要有一个带有hostPath挂载的作业——被推迟到阶段3。

<a id="stage-2-kubescape-frameworks-threshold-custom-policy"></a>

### 阶段 2：kubescape( 框架、 门槛、 定制政策)

- a。域名`KubescapeOptions`； CLI `--kubescape`，`--kubescape-framework`，`--kubescape-policy`，`--kubescape-threshold`；发电机库贝scape命令在同一阶段；文物+ `kubescape` 需要的工具。
- 测试：框架清单分析； threshold/policy 线程；显示目标分辨率( k8s/ vs chart vs `.`)；禁用时默认输出不变。

现况：完成。

- 域：`domain.KubescapeOptions` + `Config.Security.Kubescape`和`IntegrationOptions.Security.Kubescape`(框架为`[]string`，政策路径，内限)。
- CLI：`--kubescape`，`--kubescape-framework`(通过新`parseCommaList`的comma列表)，`--kubescape-policy`，`--kubescape-threshold`(int)；通过`buildGeneratorConfig`和`buildIntegrationOptions`两种方式映射；加入`flagTakesValue`和`printHelp`。
- 发电机(`security.go`)：`shouldRunKubescape`，`getKubescapeCommands`，`kubescapeScanTarget`(k8s/~kubernetes/~`.`，重用`projectfs.PathExists`)。 两种扫描仪共用一个`Security Scan`级； `getSecurityScanSteps`现在取`info`。 `kubescape-report.json`存档； `kubescape`加入了所需的工具。 未给出时默认为 `nsa` 框架。
- 集成：`TestPipeline`线程`config.Security.Kubescape`。
- 测试：4生成箱+CLI传播(comma列表+阈值通过reorderArgs)。
- 验证绿色：`go build`/`vet`/`test ./...`/`gofmt -l`。 经验(二进制)：默认nsa + `.`目标； frameworks/policy/threshold 全部被线化；k8s/ 目标被检测到；kube- bench + kubescape 在一个阶段共存；向后- compat( 没有旗的阶段) 和 `--no-security` 门被确认。

<a id="stage-3-policy-extensibility--runtime-awareness--docs"></a>

### 3阶段：政策延伸性+运行时间意识+文件

- 共享 `--security-policy-dir`；kube- bench ConfigMap /Job 生成用于自定义控制；k3s- aware 基准默认/ 咨询标记。
- 更新`README.md`，`K3S_IOT_SETUP.md`，`Jenkinsfile.*.example`，以及`scripts/check-pipeline-on-project.sh`(前方新旗)。
- 测试+情景矩阵。

状况：完成(改进范围，以利诚实/低风险)。

已执行：

- k3s-aware kube-bench：当运行时间为`k3s`时，`getKubeBenchCommands`发出一个咨询`echo`，没有设置明确的`--kube-bench-benchmark`(标准CIS在k3s上发出噪音)。 由`TestGenerateJenkinsKubeBenchK3sAddsAdvisory`掩护。
- Harness：`scripts/check-pipeline-on-project.sh`通过一个新的`append_security_scanner_flags`命名ref帮助器，接受所有七个扫描仪旗并转发到`generate`和`test-pipeline`。
- 文件：`README.md`重写(是一个空的占位符)，带有安全部分； `K3S_IOT_SETUP.md`获得了"安全扫描"一节。

故意推迟/放弃(理由陈述)：

- `--security-policy-dir`(单人共享旗)：**掉下来了。** 两台扫描仪使用不同的政策格式——kube-bench取一个目录(`--config-dir`)，kubescape取一个文件(`--use-from`)，所以一个共享旗没有干净的跨工具映射。 每只工具旗(`--kube-bench-config`，`--kubescape-policy`，`--kubescape-framework`)已经提供了扩展，所以共享旗会增加没有值的混乱。
- kube-bench Job + ConfigMap 生成用于自定义控制/主机节点文件：**推迟作为文件记录的今后工作。** 嵌入带有hostPath/ConfigMap卷的特权任务表作为格鲁维内部的YAML-heredoc是脆弱的，与"保持生成的输出确定性/逃生 shell"生成器规则冲突。 赤波限制则用README和K3S_IOT_SETUP来证明。
- `Jenkinsfile.*.example`：未变；用法由README和K3S_IOT_SETUP安全科负责。

鉴定：`go build`/`vet`/`test -count=1 ./...`/`gofmt -l`清洁；4。 脚本上的`bash -n`；经验性k3s-咨询present/absent和端到端的牵引运行，与`--kube-bench` / `--kubescape`一起生产安全扫描级。

<a id="validation-every-stage"></a>

## 验证( 每个阶段)

- `go build ./...`，`go vet ./...`，`go test ./...`，`gofmt -l .`都干净。
- 生成器碎片测试：坚持`Security Scan`阶段，命令仅在启用时出现，无旗的詹金斯文件不变。
- 通过已建二进制的情景矩阵( 类似工程fs 校验)：方向/ kustomize/k8s × 运行时间 × 扫描器 on/off.

<a id="backward-compatibility-guarantee"></a>

## 后向兼容性保证

由于新旗没有设置，`GeneratePipeline`输出和所需的工具必须与当前行为完全相同。 一个回归测试将断言一个生成的Jenkins文件没有安全扫描旗，其中没有`kube-bench` / `kubescape` 引用，也没有`Security Scan` 阶段。

<a id="approval-rule"></a>

## 核准规则

在用户批准特定阶段之前，不得从上下文中修改代码。 只从阶段1开始。
