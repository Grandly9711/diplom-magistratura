# 管道工具主版建筑审计。

<details>
<summary>其他语言</summary>

[Русский](master-architecture-audit.md) · [English](master-architecture-audit.en.md) · **简体中文**

</details>

<a id="архитектурный-аудит-магистерской-версии-pipeline-tool"></a>

日期：2026-09-05。 现况：分析和项目建议；新平台尚未实施。

出处文档：来自下载的`master_prompt_astra_fable_bachelor_to_master_self_healing.md`，70部分。 他的执行任务被视为作者的建议。 这项工作的范围是使用目前的源代码，信任模型，科学配方的调整和迁移计划来测试拟议的架构。

<a id="1-основной-вывод"></a>

## 1. 主要结论

即时提供了一个有益的方向，但迄今为止，这是一个由几个研究和基础设施项目组成的方案，而不是一个硕士工作的商定技术任务。 保持文物独立审核，政策限制回收，观察和行动分离，结果核实，从Jenkins进化过渡。

主要缺点不是缺乏其他技术，而是组件之间不完整的联系：

1. 预装`PipelinePlan`和与已知的摘要所签的`DeploymentIntent`有不同的生命周期。
2. 通过 Tor/I2P 获取图像并不能解释这个图像如何在 Kubernetes 节点上获得容器运行时间。
3. `Safety Guard`与具体的计划审计，政策，条件或执行权限无关。
4. Budget/cooldown s存在作为想法，但并没有被定义为在重启，竞争，和不确定的结果中被保留。
5. 在分别记录制品版本和部署授权修订号之前，自动 回滚 会与防 回滚 机制冲突。
6. 目前DORA/resilience数据不够可靠，无法比较回收方法。
7. 同时索赔Tor、I2P、出版、文物分发、身份恢复、节点封存、时间编码器和RL超范围研究。

建议的科学核心：**在未能交付可核查的回收物和稳定限制行动数量的情况下，对可接受的行动作出适应性选择**。 Kubernetes提供可执行的测试环境。 ML被比作一个强有力的决定主义政策。 节点及其自己的块状分布系统的全面安全封装是单独的扩展。

<a id="2-основание-и-пределы-проверки"></a>

## 2. 核查的理由和范围

源码提示，Go包，Jenkins/Kubernetes表单，Dockerfile，提供脚本，CI和现有文档被研究。 进行了独立的代码，运行时间，以及研究性能检查，随后对结果进行了比较。

`go test ./...`以7个测试包成功结束；一个根包和一个没有测试文件的域。 已安装的`go1.26.7-X:nodwarf5 linux/amd64`被使用。 这不能证实与最小的Go 1.22的兼容性。 第一次发射限制了标准Go缓存的录制不便；经许可的接入后重新发射通过。

在提供的工作目录中，`git status`报告没有Git寄存器：无法将结论链接到承诺SHA。 下面的`путь:строка`参考参考参考了目前的快照文件。 Go - 代码，清单和提供内容没有改变。 现场集束，Jenkins和外部运输适配器没有发射；开采和混沌实验没有进行。

下文“确认”是指代码/配置确认，而不是在特定环境中运行的证据。 外部技术规定与主要来源核对，在相应结论旁边提供参考。

<a id="3-что-действительно-есть-в-проекте"></a>

## 3. 计划里到底有什么

~~~text
main -> cli
cli -> analyzer, generator, integration, dora, k8sruntime, domain
integration -> analyzer, generator, k8sruntime, domain
generator -> projectfs, k8sruntime, domain
analyzer -> projectfs, domain
dora -> domain
k8sruntime -> domain
~~~

图表是循环的，`go.mod`中没有外部的Go模块。 没有外部的Go依赖性会减少供应链表面的一部分：工具链，容器，CLI安装的Jenkins插件以及分析项目的依赖性仍然存在。

`analyzer`和`projectfs`读取文件。 `GeneratePipeline`结合了验证，额外的文件系统探测，渲染和写入。 `integration.TestPipeline`本身称为分析和生成，检查文本，并附有适当的选项，处理集群并进行断层注入。 这不是一个持久的调节控制器。

定型主义是有限的：结果不仅取决于`ProjectInfo + Config`，而且取决于可重读的文件系统和`KUBERNETES_RUNTIME`。 `Dependencies`的顺序取决于对Go映射(`internal/analyzer/analyzer.go:219,280` )的规避。 这些依存关系目前没有插入詹金斯文件，因此无法证明其文本的不稳定性。 合同的签署需要快照、正常化和单独的序列化。

<a id="4-перепроверка-замечаний-раздела-5-промпта"></a>

## 4. 重新检查提示 5 节的评论

| 项目 | 核查结果 | 理由和澄清 |
|---|---|---|
| 5.1 Jenkins RBAC | 经保留确认 | `k8s/jenkins/rbac.yaml:14–21`：密语，pods/exec，宽动词。 这是在命名空间 Jenkins中的角色，而不是集群-admin。 建立身份应与部署身份相分离。 |
| 5.2 NodePort | 确认，端口号需要更正 | `k8s/jenkins/service.yaml:7–17`：UI有nodePort 32000；在port/targetPort代理50000中，其nodePort显然没有指定。 外部可达性取决于/firewall.网络。 |
| 5.3 Pod 硬化 | 部分确认 | `k8s/jenkins/deployment.yaml:18–63`：有fsGroup，requests/limits，探测器；在securityContext提示中没有列出限制。 不能说Pod已经在运行根， |
| 5.4 hostPath | 确认了 | `k8s/jenkins/pv-pvc.yaml:13–14`：当地hostPath。 这不是便携式生产储存设计。 |
| 5.5 可变图像 | 确认了 | Jenkins lts-tag，`generator.go:683,692–696,764`，`security.go:48`，`k8s/deployment.yaml:18` (中文(简体) )。 摘要抓取内容，但需要签名可信度和更新政策。 |
| 5.6 晚扫描 | 确认了 | `internal/generator/generator.go:212–228`：在安全扫描前部署；在部署流量内添加kube-猎手。 需要分别进行部署前和运行时间检查。 |
| 5.7 预设安全 | 迅速的泛化太强 | kube-bench/Kubescape选入(`cli/run.go:251,254`)，但安全性一般默认启用(`392`)，为一系列部署策略(`generator.go:738–747`)添加kube-hunter。 没有强制部署前大门。 |
| 5.8 卷曲安装器 | 确认了 | `scripts/k3s-test-server-setup.sh:148,168,181`：远程脚本执行时没有本地固定的校验内容。 Go/kompose也可以在不检查校验和(`117,173` )的情况下下载。 |
| 5.9 库贝配置 644 | 确认了 | `scripts/k3s-test-server-setup.sh:148`. 其他用户的实际可用性取决于母目录的权利。 |
| 5.10 壳体组成 | 确认了 | `generator.go:683,692–709,784,839–842`，`security.go:35–72`：数值以 shell 文本合并。 Groovy 逃离不能保留 shell 参数边界。 |
| 5.11 Jenkins - 中心生成器 | 确认了 | `generator.go:25–77`连接了API，平台和记录。 需要规划者、制作者和出版者；不需要完全重写。 |
| 5.12 kubectl API 接合器 | 被确认为一种特征 | 对于本地的诊断，允许。 控制器运行时间的需求与reconcile/watch/status有关，而不是由于子进程本身的存在。 |
| 5.13 DORA 通配符 | 确认了 | `cli/run.go:225`, `dora/dora.go:261`: `:9091`. 有ReadHeaderTimeout(`266`)，因此“HTTP服务器完全没有超时”是错误的。 |
| 5.14 Go 版本： | 政策差异得到确认，不兼容性未得到证实 | `go.mod:3` – 1.22 – `Dockerfile:1` – 1.25 剧本 `23` 需要小Q25，CI takes go.mod。 我们需要一个公布的minimum/build/test政策。 |

Pod安全限制，存储，RBAC和网络限制的应用必须分别检查。 Jenkins需要真实的可写home/tmp路径；关闭自动挂载而不提供单独的部署身份断开API访问。 限制不能取代网络限制。 见。 [Pod 安全标准](https://kubernetes.io/docs/concepts/security/pod-security-standards/).

<a id="5-существенные-проблемы-сверх-промпта"></a>

## 5. 重大的问题，超越了迅速

优先权P1是指"在特权CI或回收研究中使用之前"。 P2 — — “ 最多提供新服务/ 无信任登录 ”。 这是工程优先，不是CVSS

| ID | 优先权 | 意 见 | 实际后果 |
|---|---|---|---|
| F01 | P1 | `--image` → `cli/run.go:247,389` → TrimSpace → `generator.go:683,692–696`；扫描器选项 → `security.go:35–72`。 图表目录_`generator.go:779–784`。 | 运行 Jenkins 文件时，未信任的值成为 shell 语法。 analyze/generate不执行它们。 你需要一个语法，贝壳引用 和一个单独的格鲁维编码器。 |
| F02 | P1 | `generator.go:709`: `kubectl set image deployment,statefulset,daemonset '*=…' --all`. `domain.Config`没有目标命名空间。 | Opt-in模式取代当前命名空间工作量列出的所有容器的图像，包括侧车和其他应用。 我们需要特定的target/container/ownership. s |
| F03 | P1 | `generator.go:434`：pytest故障由成功的回声完成。 `419`与C建筑类似。 `483`在tee中使用一个管道。 | 管道成功可能不意味着成功的build/tests.除了下沉之外不处理任何测试；保持核心团队的退出状态。 |
| F04 | P1 | `security.go:47–50`：运行Pod → 日志 → 删除，无需等待完成和检查容器退出代码。 | 扫描仪级的存在并不能保证完成的scan/gate.扫描仪错误，覆盖不完整，任何发现都不应有差异。 |
| F05 | P1 | `generator.go:224,235–245,340–357`：分支门，正常报告阶段，从配置状态，恢复=0。 | 错误成功，跳过部署，没有失败的事件。 MTTR/CFR基线不适合研究。 |
| F06 | P1 | `kubernetes_resilience.go:64–87,178–188`：第一个健康的快照被称为康复。 | 在行动尚未得到反映之前，可以观察到老的健康状况。 目标UID/revision、行动确认和稳定的核查窗口是必需的。 |
| F07 | P1 | `kubernetes_resilience.go:164–170,219–250`：0复制品被1取代；恢复使用原ctx。 | 最初的理想状态被错误地改变；取消的ctx可能会阻止复制品在规模到零后被恢复。 你需要一个清理期限 和保存的恢复操作。 |
| F08 | P2 | `generator.go:64–74`，`observability.go:45–52`：直接输入，Jenkinsfile在资产前，共鸣政策缺失。 | 在不信任的树中，如果出错，可以通过符号链接和部分捆绑来覆盖可用的外部文件。 你需要一个安全出版商 有明确的覆盖政策。 |
| F09 | P2 | 重复探测器，无限制的子弹/排除大型依赖目录； `analyzer.go:359–375`. | 在切换到服务时，成本过高和测试标志不实是可能的。 高压检测不能作为安全授权。 |
| F10 | P1 | `integration.go:184–205`：minikube状态失败可以运行bootstrap/update-context；Kubernetes命令使用环境上下文。 | 您需要单独的 Observe/Bootstrap/Mutate 能力和清晰的集群身份。 无法在全球可转换的背景下建立无人参与的复苏。 |
| F11 | P1 | `kubernetes.go:108–134`、`kubernetes_resilience.go:203–216`：保健范围大于工作量 `integration.go:408–414`：警告不会使报告失败。 | 外置的service/node可以扭曲恢复；漏掉的检查可能落在一般通过。 分别确定目标健康，事件历史和unknown/not-run结果。 |
| F12 | P2 | `kubernetes_diagnostics.go:74–89`：所有未编辑的容器的日志 `integration.go:122`：报告模式0644。 | Telemetry/audit能够揭示证书和敏感的元数据。 在集中收集之前，必须进行政策调整、获取和保留。 |

F01即使是在打字指令中也是一个独立的风险：Jenkins仍然将参数变成shell程序。 `npm run build`调用故意执行设计代码，需要构建工作进程隔离；引用不会使一个不信任的构建安全。

F05有另一个不正确准备时间的原因：`build_started_at`被填充了`env.BUILD_ID`(`generator.go:352`)，解析器等待一个日期(`dora.go:158–169`)。 在现代的Jenkins BUILD_ID中对应组装编号。 见。 [Jenkins 环境变量](https://www.jenkins.io/doc/book/pipeline/jenkinsfile/#using-environment-variables).

F10在常规分析中并不意味着隐藏的靴子：它位于一个明确启用的活集成路径中。 Go适配器本身使用带有argv的`exec.CommandContext`；这与Jenkinsfile产生的壳体组成问题不同。

<a id="6-исправленная-целевая-архитектура"></a>

## 6. 固定目标建筑

~~~mermaid
flowchart TD
    Project["项目快照"] --> Planner["构建计划器"]
    Planner --> Pipeline["PipelinePlan"]
    Pipeline --> Jenkins["Jenkins 配置生成和隔离构建"]
    Jenkins --> Artifact["制品描述及证明"]
    Artifact --> Authorize["发布授权"]
    Authorize --> Intent["签名的 DeploymentIntent"]
    Intent --> Admission["请求身份验证与策略准入"]
    Admission --> Delivery["交付编排器"]
    Delivery --> Transport["直连 TLS、Tor 和 I2P 适配器"]
    Transport --> Quarantine["容量受限的隔离存储"]
    Quarantine --> Verify["制品验证"]
    Verify --> Registry["获准的内部 OCI 仓库"]
    Registry --> Runtime["Kubelet 和容器运行时"]
    Verify --> Gate["执行策略检查"]
    Gate --> Executor["限定权限的 Kubernetes 执行器"]
    Executor --> API["Kubernetes API"]
    API --> Runtime
    Runtime --> Observe["观察器与遥测"]
    Observe --> Recovery["基于规则或模型的恢复规划器"]
    Recovery --> Guard["Guard 与持久化预算预留"]
    Guard --> Actions["类型化操作执行器"]
    Actions --> PostVerify["操作后验证器"]
    PostVerify --> Observe
    Guard <--> Journal["持久化操作日志"]
    Actions --> Journal
    PostVerify --> Journal
~~~

方案是拟议解决办法。 政策执行同样适用于初步部署、确定性恢复行动和ML提案。 内部登记处是交货和运行时间之间的桥梁，而不是另一个专有登记处协议。

<a id="61-разделить-build-plan-и-deployment-authorization"></a>

### 6.1 单独的建造计划和部署授权

`PipelinePlan`在结果出现前描述了组装和检查。 建成后，已知摘要和出处，出现`ArtifactDescriptor`。 一个授权的释放角色允许向特定环境部署一个特定的结果。 只有那时才创建最终的签名`DeploymentIntent`。

Build 工作进程不自动获得签署生产部署意图的权利。 如果它同时也是本地测试环境的发布演员，这显然被贴上信任便利的标签。

意向合同将文物摘要，manifest/config捆绑摘要，集群身份，命名空间，工作量身份，政策摘要，修订，到期日期和发行人联系起来。 在预先许可的范围内改变replicas/transport是一个行动计划；超出范围需要新的解决。

<a id="62-закрыть-путь-oci-bytes--runtime"></a>

### 6.2 关闭 OCI 字节 = 运行时间

Kubernetes接收图像参考，kubelet委托容器运行时间下载。 控制器中`io.ReadCloser`的存在不会将图像放置在节点上。 见。 [Kubernetes 图像](https://kubernetes.io/docs/concepts/containers/images/).

拟议MVP：在有限的隔离存储中获取OCI内容图 – 检查index/manifest/config/layers和证明 – 在现有的内部登记册中公布批准的摘要 – 部署`registry/repository@sha256:…`。 转会后检查摘要；使用多平台图像，明确固定平台和索引~明显比例。 不得将归档的 摘要 视为等同于 摘要 OCI 清单。

显示、配置、层和摘要的区分来自[OCI 分配规格](https://github.com/opencontainers/distribution-spec/blob/main/spec.md)。 拥有块需要经过认证的边框地图和哈希值；Range/resume的存在不会产生这样的地图。

信托证据与摘要相关联，不论登记地点如何，均予以存储。 进口集装箱和侧车厢也经过该门。 与外部blobs、重定向和认证端点的链接被纳入运输政策。

测试环境 校验标准：工作负荷运行在一个新的节点上，空的图像缓存，没有可用的外部注册，使用允许的内部路径。 分别测量上游交货，进口和节点牵引。

kubelet/host流和测试环境本身的靴子必须成为网络模型的一部分。 一个Pod NetworkPolicy不能证明没有主机Egress绕行；策略的可操作性取决于网络插件。 见。 [网络政策](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

<a id="63-разделить-transport-content-protocol-и-publication"></a>

### 6.3 单独的运输、内容协议和出版物

HTTPS/OCI，Tor和I2P处于不同的级别。 比较有用的是模式`content protocol = OCI Distribution`，`delivery route = direct | tor | i2p`，`publication = private | https | onion | i2p`。 TLS可以用于顶部的覆页；仅切换到TLS并不意味着去公开。

`require_anonymity: true`太无礼了。 定义受保护的属性：隐藏来源或收件人的地址，无论exit/outproxy是允许的，在允许DNS的地方，哪些服务端点身份是信任的，是否可以在来源之间转移证书。 Tor → I2P 过渡只允许具有兼容属性，同一摘要的可用来源以及政策解析。 自动不安。

SOCKS主机名处理对于防止本地的DNS外观很重要。 SAM为API提供了访问I2P的通道，但并没有完成的OCI源模型。 见。 [Tor SOCKS 扩展](https://spec.torproject.org/socks-extensions), [I2P SAM v3](https://www.i2p.net/en/docs/api/samv3/).

人工运输和服务出版商有不同的合同：第一个完成字节的传输，第二个支持地址的可用性和身份生命周期。 共同执行这些措施将掩盖不同的安全和可用性义务。

<a id="64-trust-model-должен-предшествовать-ai"></a>

### 在AI 之前的 6.4 信任模式

对于第一个测试环境，可信赖的来源是释放信任根，政策存储，操作存储，控制器，执行器身份，Kubernetes控制平面，执行节点和内部核准注册。 文物来源和网络都不信任；遥测可能是错误的或伪造的。 签字证实了信托政策的起源，但并非不存在脆弱性。

完全受损的host/kernel能够影响工作量和遥测。 他的"自我康复"真实性并不从Pod的动作中遵循。 硬件验证，再版和外部节点返回确认是一个独立的项目；在MVP安全事件中，节点被模拟，没有自动信任返回。

| 边界 | 威胁。 | 必要的保护/核查 |
|---|---|---|
| 仓库 − 建造 | 项目脚本，path/symlink 滥用 | 孤立的工作进程，定界分析，个人建立证书 |
| Release 演员_录用。 | 替换目标、重播、使用已撤回的发行人 | 签署意图、目标约束力、期满、持续修订和信任政策 |
| 来源 ~ 获取器 | 损坏、内容过大，redirects/SSRF | 摘要 图解 byte/time 限制 服务端点 允许列表 隔离 |
| 艺术品 – 执行者 | 经核查后替换清单 | Evidence 链接精确的 manifest/config 摘要 和图像 摘要；最终政策重检查 |
| Telemetry/model 规划员 | Stale/spoofed 信号和危险提案 | Source/sequence/time，缺失，来源，关联性；模型不接收执行者证书 |
| 规划员 – 执行员 | TOCTOU、重复或其他目标 | 核准链接计划散列、政策 摘要、目标 UID/revision和最后期限；执行者重新检查 |
| Controller — 国家商店 | 预算损失、竞争、行动后坠毁 | 持久预留，操作ID，多个工作进程的CAS/fencing，实际结果的调节。 |

Digest/signature/provenance是不同的检查。 证明门检查对象摘要并允许builder/source/build参数，而不仅仅是JSON的存在。 见。 [SLSA文物核查](https://slsa.dev/spec/v1.2/verifying-artifacts).

定型原型buf不是各版本/执行之间规范化的串行化。 对于签名，您需要选择字节和验证规则的规范格式，例如，一个带有测试矢量的严格限定的JCS方案，或者签名和存储原始信封。 确定性的旗帜是不够的。 见。 [协议缓冲：序列化不是空洞](https://protobuf.dev/programming-guides/serialization-not-canonical/).

Anti-replay/anti-rollback需要存储的可信版本状态，时间模型，以及根旋转处理；签名本身不提供这个。 使用现有的可信任的 元数据 模型，请不要从算法名称中收集您的更新协议。 见。 [TUF 规格](https://theupdateframework.github.io/specification/latest/index.html).

允许对已经接受的意图进行反复调和，而且必须具有独断专行的能力。 重播保护禁止重复未经授权的操作或旧的授权，但并不阻止控制器在重启后继续维持同样希望的状态。

<a id="65-разрешённый-rollback-и-защита-от-отката"></a>

### 6.5 允许的回滚和回滚 保护

分离单调`intentRevision`和工作量文物。 例如，意图修订12可能允许返回以前的摘要；接受12后，修订10被拒绝。 同一有效载荷的同一修订允许在有效信封内产生必要的纠正效果；与另一有效载荷的同一修订被拒绝。 cluster/namespace/workload. 回滚目标的修订范围参照现行revocation/security政策重新检查。 它必须事先得到一个现有追回信封或另一个新的意图的批准。 回滚数据计划能力单独考虑；恢复无国籍图像并不能保证数据库恢复。

<a id="66-recovery--протокол-а-не-набор-интерфейсов"></a>

### 6.6 回收是一个协议，不是一组接口

最低交易记录：`operationID, incidentID, intentRevision, targetUID, observedVersion, action, planDigest, policyDigest, budgetReservation, deadline, state, result, verificationEvidence`。

运营条件：`proposed → reserved → executing → verifying → succeeded | failed | indeterminate`。 超时 API不能证明副作用没有发生。 重启后，先检查目标与操作证据；不自动重复非无能动作。

预算考虑到已经开始/保留的尝试和不确定的结果，与日志一起存储，在重新启动进程或改变incidentID时不重设。 对workload/action的限制、环境和平行行动总数适用。 几个工作进程s需要原子冗余和栅栏；单靠领袖选举并不能证明没有重复的副作用。

冷却、最低住房、歇斯底里、紧张和期限的后退都具有不同的作用。 遥测表示未知，不健康。 一个决定性的规划者通过依赖获得clock/random源；重播使用存储的外部事件。

Kubernetes负责复制调节和定期重启。 回收控制器只拥有描述的操作和字段；它不与HPA/GitOps竞争replicas/spec.。 Pod和规模化到零的清除不一定是安全的，全面的恢复。

分离服务状态健康，安全信任和控制模式。 例如：服务=降级，信任=未知，控制器=safe_mode。 安全模式阻碍特定地区出现新的变化，保留监视和允许的国家保护行动；不必停止所有健康的工作量。 它有自己的政策先决条件和审计。

将一个节点排除在合格的人才库之外，并不能孤立已经在运行的工作量或取消证书。 封禁需要单独的承包商/当局。 信誉旋转并不能证明撤销是旧的：身份提供者合同必须描述真实的revocation/expiry语义和对结果的验证。

<a id="67-размещение-transport-plane"></a>

### 6.7 运输机的住宿

| 选项 | 胜进。 | 价格/限制 | 建议 |
|---|---|---|---|
| 每一工作量的副车 | 单独的生命周期和身份 | 重复的靴子陷阱，资源消耗，状态随Pod丢失 | 只有在孤立比会议稳定更重要的情况下 |
| DaemonSet /host 服务 | 每个节点的温暖会话 | 一般爆炸半径、节点权限、主机进场 | 延迟至得到证实 |
| 命名空间 中单独的运输网关 | 简单的上游获取控制，独立的生命周期 | 一般故障和可能的流量关联 | 第一实验室MVP；按安全域划分的单独身份 |
| 专用nodes/external网关 | 加强业务分离 | 成本，更困难的过失承受能力 | 其后的扩大 |

长寿会议不一定意味着所有租户都有一个共同的身份。 Stateful 发布密钥和回收控制器状态不与麻黄应用工作量一同销毁。 对于运输网关，测量cold/warm靴子和它本身故障的成本。

<a id="68-security-audit-и-package-boundaries"></a>

### 6.8 安全审计和软件包界限

`[]Finding`是不够的：没有发现可以表示扫描失败。 结果包括状态(`passed/failed/error/unsupported/incomplete`)，范围，scanner/version/ruleset 摘要，artifact/manifest 摘要，时间戳和发现。 政策大门决定覆盖面是否足够。 专用节点扫描仪运行时的特性与常规部署不同。

将 DTO 保存到当前 `internal/domain` 的兼容性。 新的电线合同在/API存储边界上进行版本；您不需要立即将所有内部类型转移至原生的buf。 狭义界面由消费者定义。 拟议的未来边界有：`planning`，Jenkins渲染器，文物delivery/verification，`policy`，`recovery`，Kubernetes适配器，遥测和操作商店。 仅用第一个消费者和可测试的行为创建一个包。

<a id="7-исследовательская-постановка"></a>

## 7. 研究阶段

拟议主题：**“在安全政策限制下迅速回收软件文物交付和部署”**。

HTTPS/Tor/I2P集成是一种工程贡献。 科学假设：对退化历史的观察使得您可以选择允许的恢复行动，更好地配置与同一守护，资源和预算相同的静态政策。 需要加以改进；负面结果也是有意义的。

<a id="71-последовательность-вопросов"></a>

### 7.1 问题顺序

| 问题 | 实验 | 主要结果 |
|---|---|---|
| RQ-A | 通过无障碍路线的同样签名的OCI文物 cold/warm 单独设置 | 已验证的完成时间、 良好输出、 字节、 失败 |
| RQ-B | 在一个政策包中静态和适应性恢复 | 经核实的completion/recovery到地平线、停机时间、动作成本的可能性 |
| RQ-C | 新失败组合和stale/spoofed遥测 | 概论、警卫拒绝、执行的违法行为、振荡 |
| RQ-D | 时间特征与learner/action 设定的点对点 | 故事的其他用途，同时考虑到时间和数据量 |

对于第一项研究，动作空间仅限于`wait, retry_fetch, switch_allowed_source_or_route, abort`。 常用的Pod恢复方式是用Kubernetes留下。 Recreate/rollback为无国籍工作量另加一个步骤；节点隔离和证书旋转不与第一个运输基准混合。

<a id="72-baselines-и-ablations"></a>

### 7.2 基线和模拟

A0：Kubernetes是一种平台-内在恢复，并明确表明它不选择上游叠加路线。 A1：绑定静态 retry/failover. A2：配置了带有EWMA/hysteresis. A3的遥测感知规则政策：简单的learned/scoring政策；只有适当的反馈才能实现背景强盗。 在这些基准之后添加Temporal/RL变体。

在主要比较组中，相同的动作集，可用的遥测，policy/guard，预算，最后期限，验证和计算信封。 安全Guard不会禁用生产能力选项。 关闭它只是模拟破坏；没有违反守门员对执行系统的描述，而不是证明该模型的安全。

PPO/DQN——算法 MLP/GRU/TCN——表示法 静态规则 政策家族。 不应将它们列为独立的替代办法。 检查时间编码器的用途，固定optimizer/action空间，并分别控制模型的大小/成本。 从一个时空候选人开始，不是所有建筑同时进行。

奖励规定时间、带宽和行动的花费；强制性的安全变化因素仍然是无法奖励的硬性限制。 不将流产授予成功恢复者。 如果行动改变未来的动态，而简单的predictor/scoring政策不足，RL是有道理的。

<a id="73-протокол-воспроизводимости"></a>

### 7.3 可复制协议

在最终运行前，固定主服务端点，截止时间，稳定性窗口，最小影响和分析。 根据飞行员差异和准确度选择重复次数，而不是宣布任何固定的N足够。

将train/validation/test与整个剧集，剧本，主机，以及时间块分开。 覆盖的遥测窗口不应形成不同的分裂。 缩放器，推算器，自控预训，以及重播缓冲器仅以训练数据为基础；验证服务设置，固定后测试开启。

比较关于外部缺陷的商定种子的政策，但不会失去与全面环境一样的、依赖行动的痕迹。 公共覆盖的网络错误并非完全由种子控制：保存真实的痕迹，版本，时间戳和靴子状态。 做多个训练种子；通过独立的插曲/标语而不是遥测字符串计算不确定性间隔。

为公平起见，记录文物图，端点和源资源，load/concurrency，warm/cold缓存，超时并验证政策。 在上游转移完成之前，服务可以在旧版本上保留：交付完成和服务恢复是不同的端点。

<a id="74-измерение-recovery-и-связь-с-dora"></a>

### 7.4 与DORA的恢复和通信测量

分别二类集。 对于`DeliveryEpisode`，成功获得并核实了想要的内容图，如果将服务端点导入包含在内，则确认其摘要在经批准的登记册中的可用性。 工作量可能还不存在。 如果最初交货从未失败，则成功交货，但不是恢复交货。

对`ServiceRecoveryEpisode`来说，成功被恢复到预设的service/trust后置条件，并用服务级探测器保持连续的健康窗口。 当应用推出更改动作时，检查相应的工作量 revision/UID. 如果您等待或 Kubernetes - 本地恢复，您自己的控制器的动作可能缺失：这是有效的结果。

保存 `t_fault, t_detect, t_action_start, t_action_end, t_verified`；缺少动作的时间戳 – unknown/not-applicable. Evidence必须确认所执行的动作(如果有的话)，以及所选插曲类型的最终条件。 正常工作不能因正确的推出而中断。 如果停工时没有被观测到，则在停工期间不能给展出时间。

用于一集：时间到检测=检测-故障；检测后恢复=已核实-检测；完整恢复时间=已核实-故障。 MTTD是预定人群的平均检测时间，对未发现的事件有单独的说明。 在真实环境下，未知的故障发生时间以unknown/interval标记，而不是被警戒时间所取代。

主要终点：经核实的回收到固定范围的可能性、总故障时间、违反规定的integrity/policy份额和行动费用。 MTTR是二级条件统计中唯一成功的一集。 不要删除未修复的插曲。 行政截止日期给予右翼审查；终端abort/SafeMode被视为单独的结果，而不是独立的审查。 关于服务恢复和初步交付，应事先确定不同的成功标准。

目前的`DORAEvent`可以读作遗留近似，但研究要求`DeploymentEvent`和`RecoveryEpisode`具有独特的ID，delivery/service类型，对应artifact/workload主题和事件原因。 按应用程序和环境分开汇总，消除重复。 缺失的维度没有编码为零。

DORA现在定义了失败的部署恢复时间，指的是失败的部署；运输中断和安全控制不应自动包含在同一度量衡中。 与本科工作的联系是重用/observability事件和精细测量，而不是将任何网络MTTR重命名为DORA。 见。 [DORA 度量衡](https://dora.dev/guides/dora-metrics/).

<a id="8-ответы-на-15-вопросов-из-раздела-70"></a>

## 8. 对15问题的答复 70

| № | 问题 | 项目决定 |
|---|---|---|
| 1 | 哪些失败是可以弥补的？ | 在MVP中，临时无法获取允许的源，超时，下载损坏；通常的Pod重启执行Kubernetes。 诚信失败不允许发射。 |
| 2 | 什么决定性的行动？ | 重试，退赛，资格，预算，向安全模式过渡，通过政策核查和选择退出。 |
| 3 | 你想用AI吗？ | 只有在不确定性下对已经允许的行动作出比较更好的选择；这种必要性通过实验得到证实。 |
| 4 | 人类的认可呢？ | 根据拟议的生产政策：扩大目标/特权、节点封存、信任根基改变和退出安全安全模式。 在实验室中，允许有限度的许可。 这是未来系统的设计，而不是要求允许审计。 |
| 5 | 如何停止循环虐待 | 核实信号的来源/新鲜度、相关性、环境限制、持久的预算、货币上限。 |
| 6 | 预算如何运作？ | 对副作用的原子保留，在整个重启、核算不确定期间持续，由scope/window.给出 |
| 7 | 你怎么不拍手吗？ | 节食、最低住房、冷却、限制在backoff/jitter范围内；例外也仅限于政策。 |
| 8 | 没有安全恢复？ | 具有监控和审计的"范围安全Mode/abort"；健康服务不会自动关闭。 |
| 9 | 如何测量MTTR？ | 单独插曲，定义时间戳，核实稳定性窗口，核算未恢复的结果。 |
| 10 | 静态对AI？ | 常见的guard/action set/resources和匹配的断层情景；强定制规则基线。 |
| 11 | HA对网络反弹？。 | Restart/replicas提供可用性；integrity/trust/policy保留用于扭曲信号和有限封装是额外的属性，可以单独检查。 |
| 12 | 怎样避免降低安全配置的要求？ | 选择前的资格，对policy/plan/target进行绑定批准，执行前重新检查和独立网络的/identity限制。 |
| 13 | policy/model版本吗？ | Immultable内容 摘要，schema 版本，特征 schema，训练 dataset/simulator 修订版；事件存储 使用版本。 |
| 14 | Audit/replay? | 持久的operation/event标识、决定理由、观察修订、execution/verification结果；敏感元数据的编辑和保留。 |
| 15 | DORA 继承？ | 保存exporter/legacy读取器，固定生命周期事件，在不混合语义的情况下添加单独的回收集合。 |

<a id="9-вердикт-миграции"></a>

## 9. 迁移判决

| 组件 | 决定 | 谓曰。 |
|---|---|---|
| 主体 | KEEP | 保持一个细小的入口 |
| 分析器 | KEEP + HARDEN | Evidence，界限，规范化的快照；热度仍然是热度 |
| 项目f | KEEP + HARDEN | 具有明确path/symlink规则的常见探测器 |
| 域名 | REFACTOR 逐渐 | 遗留DTO 遗存；新的persisted/API 合同版本单独版本 |
| 发电机 | REFACTOR + HARDEN | 纯规划器 → Jenkins 渲染器 → 出版机；修整 F01 – F05。 |
| 融合 | REFACTOR | 变量验证、 只读 观测和 Opt- in 断层注入 |
| k8sruntime | 现为KEEP。 | 解析器模式是有用的；能力模式将出现与真正的API 消费者 |
| 朵拉 玛拉 | KEEP + HARDEN | 首先，确定事件的源头，然后扩大汇总。 |
| CLI | KEEP + 小的REFACTOR | 配置的清晰正常化；第二前端的应用程序服务 |
| Jenkins 清单 | HARDEN 按配置图 | 工作演示和可核查的硬化版本 |
| 供给 | HARDEN，当地REWRITE | 固定的文物，核查，鉴定，鉴定错误。 |
| Jenkins 作为唯一的模型 | REWRITE概念 | Jenkins 仍然是适配器；建造计划与部署授权分开 |
| 考证。 | KEEP + 目标EXPAND | 检查语义、 失败、 重新启动和竞争性操作 |
| 不必要的技术 | DEFER | CRD/HA，原生群，RaptorQ，HSM/TPM，数个神经架构 — 最多为特定假设。 |

下一步的工作顺序、接受标准和缩短的任务见[发展计划](master-architecture-plan.zh-CN.md)。 与全套出版物相比，这一审计并不证实科学新颖性：在确定一个狭隘的研究问题之后，需要单独审查文献。
