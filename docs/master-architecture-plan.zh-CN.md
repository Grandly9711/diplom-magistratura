# 自行托管的管弦乐团的管道工具发展计划

<details>
<summary>其他语言</summary>

[Русский](master-architecture-plan.md) · [English](master-architecture-plan.en.md) · **简体中文**

</details>

<a id="план-развития-pipeline-tool-в-рабочий-self-hosted-orchestrator"></a>

创建时间：2026-09-05。 更新时间：2026-09-09。 该 ASTRA WORKING TOOL DELTA V3 并且已发表的讨论得到考虑。 状态：M0被执行；个别子步的状态如下所示，M0没有完全完成。

理由：[建筑审计](master-architecture-audit.zh-CN.md)和[ASTRA_WORKING_TOOL_DELTA_V3.md](astra_working_tool_update_v3/ASTRA_WORKING_TOOL_DELTA_V3.zh-CN.md)，应用户要求加以考虑。 F01 - F12编号是指审计结论。 他关于正确性和信任的结论得到维持；以下业务目标完善了原先的MVP量限制。 在现有的测试环境和每个阶段的音量固定之前，时间不作估计。

附加上下文有文本[讨论架构和三角洲V3](https://chatgpt.com/share/6a9d9b23-b5d8-83ed-b1eb-7abf6074a3af)。 它包含了早期的缩写编号M0 – M5；这里协调的顺序M0 – M6：M4 – overlays/publication，M5 – 实验，M6 – ML 运行。 谈话中提及的附件不被视为仅按其姓名阅读。

目标产品为**自主安全基础设施操作仪**：一个工作自备工具，配有CLI-first UX，意向驱动部署，验证交付OCI，Kubernetes执行，可观察性，确定性恢复，Tor/I2P交付和单独服务出版物。 临时环境支持TTL和可核查的自动删除。

研究核心仍然狭窄：如何选择可接受的回收行动的比较。 它使用工作仪器及其遥测。 到M4结束，该工具必须运行一个完全支持的生命周期，而不使用ML。 M5 – M6增加了实验测试和可选的ML顾问。 这并不能消除对生产状况的个别检查以及一名在职演员的限制。

<a id="1-решения-которые-следует-зафиксировать"></a>

## 1. 待记录的决定

| 决定 | 拟议版本 | 为何/何时修订 |
|---|---|---|
| 产品形式 | 工作自办工具CLI-first；与真实消费者可重复使用的模块 | 每一步都完成一个用户可访问的情景；一次性研究根不能取代执行。 |
| 研究核心 | 在政策限制下选择核实交付的回收行动 | 可计量的行动空间；不要求立即执行所有安全安排 |
| 第一个工作量 | 1个无国籍Deployment，专用命名空间 | 删除持久数据的未定义语义回滚 |
| 信任边界 | 信任控制 plane/controller/store/execution 节点；未信任的上游和遥测输入 | 允许您检查所主张的属性，而无需不合理地承诺恢复一个受损主机 |
| CI 兼容性 | 当前的命令和 Jenkins 适配器已保存 | 工作方案的演变 |
| 合同 | BuildPlan在PipelinePlan内部，然后是ArtifactDescriptor和单独签署的DeploymentIntent | 装配前食谱，装配后摘要，意向前放行许可；不需要两个相互竞争的建材配方 |
| OCI 桥 | 现有私人登记处，出版经核实的内容图 | 集装箱运行时间获得摘要参考；无需自行实施CRI/registry |
| 第一次运输 | OCI 直接的TLS，然后一个覆盖，然后第二个 | 每个加载适配器都经过同一个符合套件。 |
| 运输生命周期 | 单独的实验室网关；身份被安全域分隔 | 温暖会话没有所有工作量的共同特性；不需要主机守护进程 |
| 第一个持久性模型 | 一个关于持续存储的活跃的controller/executor和交易的 SQLite 日记 | 首个没有HA的操作配置；在执行过程中测试驱动程序/版本和升级程序 |
| 几个replicas/HA s | 与一般商店、 CAS/fencing 和外部效果控制分离的舞台 | SQLite 文件不是作为分布式存储发布 |
| 寿命周期 | 持续或TTL；人工销毁和耐久自动拆解 | 部分清理后的清除、核查和恢复包括在M3中；出版物清理与M4连接。 |
| 出版物 | 将ServicePublisher分离为Onion/I2P，工作完成M4 | 不要与文物交付混合；检查key/destination的持久性、可达到性和未打印 |
| 运算符 UX | CLI、正常输出和稳定JSON的状态和运行历史 | 您不需要手动读取 SQLite 来诊断。 |
| 遥测 | 现状、恢复、审计、数据集和ML标准化观察模型 | 研究出口不会创造第二个财富来源 |
| ML | 任顾问；首先调整规则，然后学习政策，并安排一名临时候选人 | 没有型号，超时或不兼容仍为规则+守备 |
| API/CRD | MVP的流程中合同； CRD，如果需要的话 Kubernetes - 本地 API/lifecycle | 不输入 SQLite 和 CRD 作为权威状态的竞相来源 |

这些是设计工作的价值，而不是现有执行工作的细节。 在M2 – M3 之前，它们会发布短的ADR，并附有替代品，信任假设和修订术语。 如果主人公工作的必修科目需要深入学习，则时间模型成为强制性的可比选择，但其优越性仍然是假设。

执行节点是原始信任数据库的一部分，但信任不是无限期的财产。 该模型允许`TRUSTED → SUSPECT → EXCLUDED`用于政策和可核查的信号；单一的警报并不能证明是妥协的。 服务健康与节点信任分开存储。 Pod重启，重新安排和重启不会将可疑的节点转移回TRUSTED；重新接纳需要外部通过信任政策确认。

在M3中，Guard被测试合成suspect/excluded的状态：它禁止需要信任这样的目标的新行动，或者将相应的操作转移到Safe Mode。 这并没有在第一个定制动作集中增加自动执行quarantine/reimage/节点迁移；从合格集合中排除本身并不是限制。 允许的清理工作继续实行单独的清理政策。

SQLite支持交易；特定日记的合适性也取决于驱动程序，耐久性和存储设置。 这不是与远程 Kubernetes API 一起的交易：在效果和记录结果之间发生失败后，需要调节。 见。 [SQLite 交易](https://www.sqlite.org/transactional.html).

为此，MVP选择一个具有正确locking/fsync的本地持久文件系统；有了WAL，所有数据库进程都在同一主机上，任意共享的网络文件系统被排除在外。 节点损失不包含在控制器可用性的承诺中。 见。 [SQLite WAL 限制](https://www.sqlite.org/wal.html).

唯一活跃的执行者是通过在不与表演者重叠的情况下阻断进程和续展程序的所有权提供；新程序在旧程序终止之前不会开始。 单靠`replicas: 1`不足以在RollingUpdate中得出这一推断。 见。 [Kubernetes 部署](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).

剖面由6个独立的轴组成：`environment`，`delivery_routes`，`service_publication`，`execution_restrictions`，`recovery_authority`，和`lifecycle`。 得到支持的环境包括演示，制作，研究，蓝团队，制裁红团队和网络范围。 `onion`和`redteam-lab`不是相互排斥的酶级。 合并情况由政策加以检查； `autonomous`只允许预先授权的行动，而不是任意授权。

~~~yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
execution_restrictions:
  profile: isolated-stateless
recovery_authority: autonomous
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
~~~

这是一个目标计划，而不是已经支持的配置文件。 受制裁的red-team/cyber-range需要可复制地创建孤立的环境，短寿命的证书，扩展遥测，TTL，撕裂和娱乐。 核准的C2/adversary-emulation部分被视为工作量。 感染，植入注册，隐形持久性，证书盗窃，防法术和隐性任意任务不包含在核心平台中。

仍有两条工作道路：

~~~text
existing CLI -> Discover -> PipelinePlan(BuildPlan) -> JenkinsRenderer -> Builder/CI
Builder/CI -> ArtifactDescriptor(digest) -> Release Authorization -> Signed DeploymentIntent
Signed DeploymentIntent -> Verified Artifact -> approved OCI registry -> KubernetesExecutor
~~~

寿命周期UX概念：`inspect → plan → release → deploy → status → recover → destroy`。 精准命令与稳定合同同时出现：M1 – 通过现有的analyze/generate 的inspect/plan。 M2 — release/deploy 和基数状态 M3 — recover/destroy，历史和TTL M4作为单独的能力意图发布。 保留现有的Jenkins CLI命令；新名称不需要过早的别名或空处理器。

<a id="2-этапы-и-критерии-завершения"></a>

## 2. 阶段和完成标准

维持顺序：**M0 correctness/security/measurement → M1 planning/rendering → M2 已核实的部署情况 M3 持久 recovery/lifecycle → M4 overlays/publication → M5 实验 − M6 ML**。 计划更新不会自动切换目前的里程碑。

每个子步骤必须显示 `command/config → observable effect → status/result → testable failure → recover/abort → audit evidence`。 对于M0 - M1，效果可以被证明是输出捆绑和可诊断失败；运行时合同前不需要守护进程。 对于M2 – M4，需要真实的集成情景，重新启动指令和用户诊断。 没有第一个用户的界面不是一个完整的里程碑。

不支持的capability/profile组合被明确拒绝。 例如，TTL在实施M3前不能被接受为有效生命周期，而Onion/I2P出版在M4出版者实施前也不能被接受为有效生命周期。 阶段报告区分了计划，支持和核实的行为。

<a id="m0-исправить-опасную-семантику-и-измерения"></a>

### M0. 正确的危险语义和测量

与小变化一起工作，而不是将所有东西合并为一个PR。

目前的执行情况(2026-09-09)：

- **M0.1 已完成程序**：image/command验证，分离的shell/Groovy编码和字形的Helm发现被回归覆盖。 真正的Groovy/Jenkins运行时间尚未启动。
- **M0.3a 已完成程序**：build/test/benchmark保留了退出代码；扫描器生命周期区分了过程，发现，覆盖，超时和清理。 **M0.3b号机车仍留驻。** 用于安全分离 Kubescape 策略拒绝和运行时间故障 CLI 固定版本
- **M0.5 处理后完成的软件**：机器`unknown/not_run`，强制成功组装的度量衡在飞行前，所有者链Deployment → ReplicaSet → Pod，动作关联重启证据，UID-conditioned删除，原子UID + 复制补丁和定界清理均涂有假集群回归。 Live minikube/k3s和真故障注射尚未开始。
- **M0.2，M0.4，M0.6和M0.7未完成。**. 下一个顺序部分是M0.2目标范围。

细节和核查命令：[Astra的报告](coordination/ASTRA_STATUS.zh-CN.md)，[M0.5 组合键](coordination/FABLE_STATUS.zh-CN.md)，[当前报价](coordination/README.zh-CN.md)。

| 子阶段 | 变化区 | 结果 | 验证 |
|---|---|---|---|
| M0.1 团队论据 | 生成器、安全、配置验证 | 正确的图像引用，单独的 argv_ shell 和 shell_ Groovy 编码器；安全图表路径 | 引文，背鞭，白空，新线，元字符和类似选项的值不会改变球队的结构；可接受的值保留意义。 |
| M0.2目标范围 | 生成器，集成，域配置，CLI | 明确cluster/context，命名空间，工作量和容器；删除命名空间 - 宽图像重写；分割Observe/Bootstrap | 工作量和副车厢不变。 ambiguous/unowned目标被拒绝；监视不会触发供给。 命名空间也适用于部署。 |
| M0.3 结果 build/test/scan | 安保发电机 | 真正的失败不会掩盖；completion/exit/coverage 扫描仪不同 | 失败 pytest/build，没有测试，扫描仪 timeout/error/incomplete 和政策拒绝给出不同的预期结果 |
| M0.4 生命周期事件 | 生成器、 dora、 域 | 真实的 started/skipped/failed/succeeded 事件和未知恢复，错误的终端报告 | 分支跳过没有成功；部署失败没有丢失 BUILD_ID 不作为日期；重复事件不重复度量 |
| M0.5 复原力正确性 | 融合 | UID/generation-aware核查，目标健康，unknown/not-run，复制品，自行限期清理。 | 旧健康的快照不完全恢复；服务不扭曲结果；取消不隐藏清理失败；保留原有的0复制品。 |
| M0.6 输出文件 | 生成器出版商 | 明确output/overwrite政策，共联封装，可核查捆绑出版 | Symlink Out Out 输出不覆盖；发布错误不会返回一个虚假的成功捆绑 |
| M0.7 演示硬化 | k8s，脚本，多克文件，CI | 分离硬化配置文件，最小特权，pinned/verifiable 安装和工具链政策 | Render/schema/config检查；通过单独允许的实验室运行进行现场RBAC/network/storage验证 |

在M0.5中，首先固定现有的测试工具；断层注射器仍然是选入的实验工具，没有在独立回收控制器内携带。 缺少selector/metrics或未执行的脚本不被认为是成功的实验。

M0标准：软件测试通过，已知F01 – F07和F10 – F11通过回归关闭，报告反映实际结果。 K8s 硬化不通过一次YAML审查在运行时间被宣布验证。 F08 – F09 在处理服务中的无信任树前关闭，F12 – 直到集中收集敏感原木；这些风险可能存在于本地的CLI 中。

<a id="m1-отделить-планирование-рендеринг-и-запись"></a>

### M1. 单独的规划、制作和记录

另存`GeneratePipeline`作为兼容性包装器。 提取已规范的快照：项目标记，build/test目标，显示路径和证据。 允许在 CLI 边界上一次环境衍生运行时间。 朗德尔不读FS，时钟或env。

第一个`PipelinePlan`只描述了实际支持的阶段，它们的依赖性，执行身份，条件，键入参数和所需的工具。 `BuildPlan`是它的配方和预期的构建输出单元，它被builder/CI适配器消耗。 `DeploymentIntent`并不是一种构建的食谱，也不使用最新作为身份。 不使用通用工作流程 DSL。 现有的复合 shell 脚本作为可信任的适配器碎片分离；用户值总是作为数据传输。

建议的签名是设计草图，没有由API完成：

~~~text
Discover(projectFS, options) -> ProjectSnapshot, Diagnostics
Plan(snapshot, normalizedOptions) -> PipelinePlan
RenderJenkins(plan) -> OutputBundle
Publish(bundle, outputPolicy) -> PublishedFiles
~~~

M1：相同的snapshot/options给出相同的plan/bundle；渲染器在没有项目树的情况下工作；旧的CLI命令和支持的战略被保留，但单独记录的安全修正除外。 用户通过现有的CLI接收可读的plan/result和可解释的退出。 公共API版本仅供存储/转让合同使用。

<a id="m2-получить-замкнутый-verified-deployment-path"></a>

### M2. 接收一个已验证的闭路部署路径

装配后输入文物描述符，放行许可后签署意向书。 输入已签名的envelope/schema，信任根，预期的signer/builder，反重播和政策更新规则。 cluster/namespace/workload的修订范围：较小的接受者被拒绝；与另一有效载荷相同的接受者被拒绝；与同一有效载荷相同的接受者允许在现有的信封内进行同位调和并产生必要的纠正效果。

实施直接的TLS/OCI适配器，定界的隔离存储器，验证器，私人注册桥和范围化的Kubernetes执行器。 Kubeconfig/context/cluster 身份：显性依赖。 信任的测试环境和初始的keys/images组件的启动程序是由描述的单独进程执行的；控制器不得通过一个尚未测试的路径下载其信任根。

M2已经要求持续接受的意向修改，操作ID，以及创建资源目录：反重播和清理不能延迟到M3。 以单一的本地存放处和表演者的明确所有权为基础； M3将其扩展至完整的回收日记，预算和冷却。

核准书记官处：一座现有可信任的桥梁。 实施import/push核实内容，摘要转移后确认，范围化的pull/push证书和import/confirmation.选择退出处理，直到收到确认，不允许部署。 指定隔离和进口的cleanup/retention；在销毁一个介质时，不删除另一个介质所用的摘要总量。

Bootstrap程序涵盖控制器，政策存储，操作存储，释放信任根，批准注册，执行者身份，目标cluster/context和初始系统图像。 描述安装，pinning/verification，参数，准备状态，重新启动，更新并恢复信任状态。 在scripts/Ansible/Terraform/OpenTofu/cloud-init中允许自动化，但运行时恢复Controller则不允许。

基本状态 M2 显示接受的意向修改，文物 摘要，目标 和 phase/outcome 带有新鲜度。 观测是CLI、回收、审计和未来数据集的观测。 机密不包含在用户输出和事件之中。

标准M2：

- 在摘要上启动了预先签名的无国籍工作量。
- 错误的摘要，错误的签名符，错误的目标，过期的意向，取消发布，不适当的出处和未知的强制计划版本不能通过。
- 应用前检测到核查后的Manifest/config突变；所有容器图像都包含在检查中。
- 外部注册被封存后，带有空缓存的新工作进程会从批准注册的注册中获取一个图像。
- 重复一个被接受的意向不会产生重复；改变理想状态需要新的修改，这是允许的。
- CLI部署路径和Jenkins路径导致一个可比较的允许结果；这并不意味着所有CI步骤自动都是等位字节。
- 登记import/confirmation错误排除部署；范围化的证书和清理进口都经过核查，而不删除共享内容。
- 有一种可复制的自寄装拖曳程序，以及一个真实的CLI/config脚本release/deploy/status；重启不会丢失可接受的修订和库存。

<a id="m3-deterministic-recovery-с-устойчивым-состоянием"></a>

### M3. 与可持续国家一起决定复苏

使用`RecoveryPlanner`，`Guard`，窄动作执行器和`PostActionVerifier`。 初始动作集：等待，重试获取，更改允许的source/route，abort/scoped冻结。 不重复 Kubernetes 已经执行的重新启动。

该日记是MVP的必修部分。 交易节省了业务记录，并保留了预算。 在模棱两可的超时之后，操作变得不确定；重启后，目标和之前的结果得到调节。 无法通过API保证一丝不苟的副作用。 丢失/损坏时，budget/trust历史控制器不会自动从零开始。

回收政策包括workload/environment范围、最大attempts/window、一般货币限额、最后期限、backoff/jitter界限、dwell/hysteresis、核查窗口和允许的安全模式过渡。 来自CP源的3 /10m或60s值，是需要调谐的不以科学为基础的常数的例子。

在M3之后，运行一个连续的`Intent → Deploy → Observe → Detect → Plan → Guard → Execute → Verify → Continue / SafeMode`循环。 所支持的直接路线的运行独立于模拟器，Python或ML型号。 对于常规诊断，CLI status/history显示恢复状态，最后核实状态，timestamps/freshness，操作，终端原因和部分清理。 状态读作权威状态和观察；不将供给或恢复作为隐藏的副作用。

TTL和手动销毁是M3的强制部分，与retry/failover政策分离。

1. 生命周期政策与环境实例和授权意图有关。 对于TTL，倒计时从一审通过开始；`acceptedAt`和绝对`expiresAt`保留。 对于此配置文件，`destroy_after: true` 是强制的；冲突设置被拒绝。 持久性模式不会收到暗含的TTL。
2. 重复的意向，恢复和重启并不延长这一术语。 扩展需要明确授权在销毁前进行新的修订；重建完成的环境使用新的实例ID。 招生期限和生命周期的到期期限不同。
3. `active → destroy_requested → destroying → destroyed`和未完成的清理被保存下来。 在destroy_requested之后，禁止产生/恢复工作量和出版的新效果；未出版和其他允许的清理行动仍在继续。 取消或核实飞行中作业，其延迟结果列入清理清单。 墓碑不允许旧意图恢复一个偏僻的环境。
4. 拆迁删除了出版物，如果有的话，只删除自有的工作量资源，取消环境的临时资格证书，并核实每项义务。 业务顺序考虑到清洁工作仍然需要哪些证书。 共享的网关，注册，控制器，审计和借用资源不会作为环境的一部分被破坏。
5. 清理，目标范围和所有权证据是预先确定的，不会在新部署许可下自动消失。 Safe Mode 允许在确认对目标的信任的情况下进行这样的撕裂；如果历史丢失或UID被更改，系统会报告锁而不是猜测删除对象。
6. /timeout 删除错误生成`partial/UNKNOWN`，不成功。 杂志允许您在重启后继续工作。 销毁只有在所有in-flight/UNKNOWN效应得到解决并核查了适用的清理义务之后才能确认。 对于证书提供者，检查真正的撤销；如果只有过期，则该条件有待确认无效。 保留audit/evidence独立于TTL工作量。
7. 清理期限，有限重试和延迟原因保留；耗尽的清理预算可以显示pending/blocked结果。 如果无法使用controller/API，则无法保证在TTL的确切时间删除：状态显示逾期，恢复后继续调节。 时钟skew规则不应默认更新expiresAt。

对于M3来说，这是在一个私人无国籍环境中核实的，并被支持的证书提供者。 在M4中，真实的Onion/I2P出版资源被添加到同一个协议中。 对于出版=非公开，没有出版是不适用的，而不是模仿成功的未出版。

标准M3：

- 成功的重试、耗尽的预算、冷却、禁止退缩和核查失败已证明是过渡。
- 控制器重启时不会重设budget/cooldown或盲目重复非无能效应。
- 两种竞争性解决办法没有两次使用同样的保留。
- 已过期的Deploy/recovery批准，呆滞观察，或policy/target UID被拒绝。 拆解根据生命周期政策，分别检查当前清理授权和所有权。
- 准备推出的旧版不被视为新版的测试。
- 安全模式保留了对原因的观察和证据；退出需要说明的先决条件。
- 重启后健康不会恢复节点信任：在需要信任的表演者的地方，合成的suspect/excluded目标被Guard拒绝。
- 行动后证据关联episode/operation，目标UID，意向修正，文物摘要，观测生成和观测时间；与旧推出的新鲜时间戳并不能证实成功。
- 单曲恢复片段也有端到端事件，包括timeout/abort和未知结果。
- CLI recover/destroy/status/history工作时没有用户直接访问SQLite；显示revision/digest/target，路由，新鲜度和最后核实的状态。
- TTL在不扩展的情况下幸存了重启；手动摧毁了偶能；僵化的调和和以及操作的晚期结果不会使环境复活。
- 部分清理，API停用，国外/reused UID，无撤销的证书和被封断的拆解状态明显；成功需要对所有适用的责任进行核查。
- 第一种工作情景：签署无国籍文物 · 直接取回 · quarantine/verify · 登记册 · 摘要确认 · Kubernetes · 由摘要观察。 单装有新允许的文物和无法进入的源头的投递插片，然后检查捆绑的retry/permitted源开关和新核查；现有健康的工作量不需要为这次测试而突破。
- 脚本之后，环境被移除手动破坏，并单独运行TTL，结果得到核实，历史保存。

<a id="m4-рабочие-overlay-adapters-и-отдельная-service-publication"></a>

### M4. 重叠适配器和单独的服务出版物

连续执行 M4.1 Tor 交货，M4.2 I2P 交货，M4.3 洋葱 ServicePublisher，M4.4 I2P ServicePublisher，M4.5 一般业务接受。 这些是个人的能力和小的改变；M0-M6顺序得到维持。 首选的地形学是一个单独的实验室gateway/transport服务，在安全域之上拥有温暖的会话和身份。

Tor交付使用所选的服务端点类型和远程主机名处理。 I2P是商定的SAM能力。 描述认证，期限，重联，反压，响应大小，方向，源身份，测量窗口和未知健康。

对于所有交付适配器，一个单一的兼容套件是相同内容的摘要，cancellation/deadline，尺寸限制，部分读取，错误来源，过期证据，没有可用的路线，禁止直接倒置，健康不明，冷靴子和网关出入口。 如果您确实需要自己的块，认证的块图应该将 offsets/lengths/hashes 与 文物描述符链接；首先使用 OCI blobs 和标准恢复能力。

ServicePublisher通过生命周期控制器中与真实消费者的单独模块包含在M4的结果中。 对每个Onion/I2P出版社，检查范围标识，key/destination持久性，象素publish/unpublish，从相关客户端网络可达，重启gateway/controller并避免意外公开曝光。 TTL过期删除发布绑定；保存/删除身份密钥由其scope/retention. Shifting明确定义本身不会改变公共地址或服务身份。

Deardown M3扩展出版库存与核实：失去网关访问不等于成功未出版。 保留部分清理和核查责任，在恢复后可能重复；共享通道和其他环境的特征不受影响。

M4标准：网络证据确认的正确路线；切换不会改变文物身份和强制政策属性。 两种出版能力都起作用，通过重启和拆解的情景。 下方的所有操作门都不用ML执行。

<a id="operational-gate-после-m4"></a>

#### M4之后的操作门

1. CLI/config收到意向并显示其接受的修订。
2. 检查授权、目标和政策。
3. 文物通过许可的direct/Tor/I2P路线获得。
4. 对人工内容、信任证据和适用政策要求进行核对。
5. 经核实的内容经摘要确认后输入经批准的登记册。
6. Kubernetes在摘要上运行相应的图像。
7. 用新observations/evidence.检查条件
8. 《日刊》保留业务、成果和原因。
9. 重启恢复所有权，接受状态，UNKNOWN操作，预算和冷却。
10. Retry/failover受到政策和预算的限制。
11. 无法接受的回收结果是一种可观察到的范围安全模式。
12. 工作负荷根据配置通过单独的Onion/I2P ServicePublisher发布。
13. Ephemer环境被TTL移除，并附有资源验证，出版和临时证书；部分清理不被认为是成功。
14. 运营商通过CLI接收status/history和生命周期结果。

Release证据包括command/config实例，restart/failure/teardown结果，以及已知的部署配置限制。 这是第一个工作定型版本的标准，在M5 – M6 之前。

<a id="m5-экспериментальный-протокол-и-сильные-baselines"></a>

### M5. 实验协议和强基线

首先，在direct/overlay路径的小型测量上校准模拟器；最后的测试台评价留到最后。 M2 – M3 上已经需要遥测图和断层控制装置，而不是像原生产的29 § 那样在所有运输之后。

数据集导出使用与状态，恢复和审计相同的Observation/event模式；仅培训的标签会分别添加评价员。 不创建 ML-only 遥测采集器。 Teardown/TTL和出版假想与主要交付动作选择假说分开测试产品生命周期。

主要指标为：经核实completion/recovery到地平线H的概率，总故障时间，policy/integrity违规频率以及回收行动的成本。 对不同的几组事故计算完成初步交付和从观察到的故障中恢复。 只有在成功恢复中，有条件的MTTR是二级统计；未成功的事件不从样本中去除。

在最后运行之前，选择H，稳定性窗口，最小影响，比较顺序和不确定性分析；评价人员独立于政策实施。 观测的行政结束和终端abort/SafeMode根据审计规程分别核算。 比较本土参考，固定重试和遥测-知觉规则。 分别提供初期服务、推出时间和服务停工。 不要将源故障、文物损坏和节点混为一谈，形成一个未经解释的平均值。

M5：完整集的剧集结果，不发生渗漏分裂，manifests/seeds/versions/resources，可复制成功-视距分析与不确定性。 重播不需要手动编辑数据。 真实世界的公众覆盖的特点是存储观测，而不是完全确定性的网络的希望。

<a id="m6-проверить-полезность-ml"></a>

### M6. 检查 ML 的用途

以相同的观测和动作开始一个简单的模型；然后添加一个时间编码器。 将RL列入经证明对具有延迟效应的顺序解决方案是必要的。 模型推论 — 无特权顾问 超时；缺失，无法访问或与 feature/policy 模式的返回控制 rules/guard. 核心生命周期工程不安装 ML 运行时间；倒计时和选择理由在 status/audit. 中可见。

M6：冷冻测试套装，多独立训练种子，政策信封相同，分别违反建议书及执行违规，latency/resource成本，编码器萎缩。 型号missing/timeout/incompatible作为规则+警卫操作情景进行测试。 在没有优势的情况下，保持较简单的政策，并描述负面结果的局限性。

<a id="3-контракты-и-их-первые-потребители"></a>

## 3. 合同及其第一批消费者

下面是目标合同的语义。 它们是作为消费者执行的：build/planning in M1，admission/registry/status in M2，recovery/lifecycle in M3，发布于M4。 这不是在提前创建所有接口时的单独步骤。

| 合同 | 强制性语义 |
|---|---|
| ProjectSnapshot | Digest/revision 输入有证据、诊断能力；绝对本地路径不能为文物身份服务 |
| BuildPlan / PipelinePlan | BuildPlan在装配前指定了配方和预期产出。 PipelinePlan将其链接到检查，依赖，执行身份和释放步骤。 第一个消费者 - Jenkins renderer/builder |
| ArtifactDescriptor | 媒体类型，大小，摘要，OCI graph/platform，provenance/signature参考文献 |
| DeploymentIntent | ID/revision，环境实例 ID，发行商，发布摘要，目标cluster/namespace/workload，显示摘要，政策参考，收录有效性；授权lifecycle/publication规格。 |
| DeploymentProfile | 六轴：环境，delivery_routes，service_publication，execution_restrictions，recovery_authority，生命周期；验证兼容性和可用能力。 |
| VerificationEvidence | Subjects/digests，trust/policy版本，验证人身份，经核实的术语，过期日期和约束于 episode/operation 和目标推出 |
| 意 见 | 资源 UID/version，来源和接收时间，顺序，单位，新鲜度，missing/unknown，有效窗口；常见输入 status/recovery/audit/dataset/ML |
| RecoveryPlan | Operation /incident ID，目标 UID/revision，输入 action/parameters，先决条件，期限和后置条件 |
| GuardDecision | Permit/deny/reason，计划+政策 摘要，目标约束，到期，预算预留参考文献。 |
| OperationRecord | EpisodeID/operationID，意向修订，目标UID，action/state，attempt/timestamps，证据参考，outcome/indeterminate；重启后持久过渡与和解。 |
| LifecyclePolicy/状态 | Persistent/TTL模式，授权ttl/destroy_after，acceptedAt/expiresAt，例ID，销毁所希望的state/tombstone，单独清理授权，overdue/partial/blocked结果 |
| OwnedResourceInventory | 目标cluster/UID/instance、resource/credential/publication参考、所有权和shared/borrowed范围；使用、恢复和拆解 |
| TeardownPlan / 结果 | 范围和依赖性 清理步骤，一元操作ID，pre/postconditions，每资源result/evidence，未清债务和retry/deadline |
| PublicationSpec 状态 | Onion/I2P提供商、目标约束、身份 scope/key 参考和保留、希望出版、观察 reachability/freshness、publish/unpublish 结果 |
| OperatorStatus | Accepted修订，摘要，目标，delivery/publication路线，lifecycle/recovery状态，最后核实状态，新鲜度，运行历史，终端原因和部分清理；人可读和JSON输出。 |
| ScanResult | Scanner/ruleset版本，subject/scope版本，覆盖范围，完成状况和结论。 |
| RecoveryEpisode | delivery/service型，artifact/workload型主题 故障类 可用时因果部署 时间戳 终端原因 测量质量；适用时服务稳定性窗口 |

输出的Go struct的`ValidatedArtifact`不是一个安全边界：它可以通过手来构建。 证据/识别器在程序之间传递；特权执行人检查其约束力和相关性。 内部不透明类型有助于避免错误，但不会取代授权。

对于推出的证据，则记录`episodeID, operationID, workloadID/UID, intentRevision, artifactDigest, observedGeneration, observedAt`和与/desired状态预期行动可核查的关系。 资源版本标识符和生成版本分别计算。 对于只交付的核查，workload/generation不适用；对于wait/native回收，可能没有自己的操作。 不适用的字段不包含虚构的值。

共同地位明确区分了理想状态、观察状态和最后核实的证据。 缺少能力或过时的观测显示为unsupported/unknown/stale，而不是成功。 历史通过CLI提供；秘密值不存储在status/journal中，而是指证书提供者。

<a id="4-проверки-дающие-доказательства-архитектуры"></a>

## 4. 提供建筑证据的测试

| 属性 | 验证 | 她没有证明 |
|---|---|---|
| 纯plan/render | Golden/semantic对固定快照的比较 | 随后的项目构建脚本的安全性 |
| 贝壳安全 | 边界测试和安全的 argv 回声 测试夹具；单独的 Groovy/Jenkins 解析 | CI 工作进程 与任意工程代码隔离 |
| 人工信托 | 负测试夹具：digest/signature/issuer/provenance/expiry/replay | 所签署的申请没有弱点 |
| 回收安全 | 假钟，坠机点，duplicate/stale事件，同时保留 | 节点完全失效时控制平面的可用性 |
| 行动后的成功 | UID/generation证据加连续服务探测器 | 恢复对受损内核的信任 |
| 书记官处桥梁 | 导入 failure/digest 错配，新建带有空缓存的 工作进程，范围化的证书和共享内容清理 | 保护在被破坏的节点上执行死刑 |
| 生命周期/拆解 | TTL/restart，重复破坏，steal conference，晚期API成功，部分清理，证书 revocation/expiry | 以不可用的controller/API 及时删除 |
| 出版物 | Key/destination 持久性，publish/unpublish 客户可达性，网关断路，TTL 清理和曝光检查 | 完全匿名和提供公共覆盖网络 |
| 现况/审计 | 一个观测模型的CLI human/JSON输出 stale/UNKNOWN/partial 和编辑 测试夹具 | 仅在审计记录方面成功运作 |
| ML 独立性 | 无ML运行时间的寿命周期 missing/timeout/incompatible 型号开关到规则+守卫 | 选定知识政策方面的优异表现 |
| 网络路线 | 受控Egress锁和packet/connection证据 | 对任何观察员的绝对匿名 |
| 研究效果 | 相匹配的情景、阻力、不确定性、cost/latency | ML 在所有环境中的普遍优越性 |

对于Go更改，执行`go test ./...`，`go vet ./...`和gofmt检查。 build/minimum-toolchain检查要固定在CI中。 Live Jenkins/Kubernetes和断层实验是分立的，具有明确的目标，基线检查，清理和孤立的测试资源。 文本集成检查不得改名为经审定的Jenkins输油管执行。

<a id="5-уточнённое-задание-агенту-с-учётом-delta-v3"></a>

## 5. 用 Delta V3 改进的代理任务

以下案文是继续执行的任务的模板。 实际起点由上述子步骤的状况决定。

> 项目：现有Go型CLI型输油管工具。 目标是一个工作自办的自主安全基础设施Orchestrator，拥有CLI-first生命周期和兼容的Jenkins路径。 恢复行动选择研究使用此工具。 至M4结束，它运行时没有ML，支持经核实的OCI送货，Kubernetes，持久恢复，状态，Tor/I2P发布，并经过核实的TTL拆解。
>
> 在每一步之前，读取适用的AGENTS.md和当前架构audit/plan. Delta V3的要求都被纳入计划；新文档没有理由重提旧的即时或重启工作。 请检查access-date=中的日期值 (帮助) 源代码：发现和文件行可能过时。 分别确定的行为，威胁模型假设和新的设计解决方案。
>
> 继续当前确认的里程碑，保存 M0 ~ M6；执行一个选定的未完成的子步骤。 不要重复已经接受的M0.1，M0.3a或者M0.5的软件部分，没有新的缺陷。 也不要同时开始所有三角洲要求。
>
> 对于每个更改，请指定之前的缺陷/缺失脚本，新行为，兼容性影响，文件和校验标准。 显示command/config → 可见效果 → status/result → 失败 → recover/abort → 审计。 模块必须有一个第一个用户；不要用接口或研究根来覆盖里程碑。
>
> BuildPlan/PipelinePlan先于ArtifactDescriptor，并获得放行授权；已签名的意向不包含构建recipe/latest身份。 运行时间收到经确认的登记号摘要。 靴子和运行时间恢复是分开的。 影响须经过范围范围许可。 journal/budgets/cooldowns 正在经历重新启动。 UNKNOWN对照实际状态进行核对。 不要重复原生的Kubernetes疗程。
>
> Profile有6个独立的轴，包括生命周期。 ArtifactTransport和ServicePublisher的能力不同；两种出版物的执行都以M4结尾。 TTL存储绝对截止日期，拆解确认删除自有的resources/publication，临时证书无效；部分清理可见，Stale恢复不会使环境复活。 状态和历史可以不读 SQLite。
>
> * 支助核准的lab/cyber-range工作量，作为政策限制的定期部署。 隔离，短寿命的证明和可复制的娱乐都是平台特异性的；恶意软件特异性的行为不包含在核心中。
>
> 保存当前命令和测试，但明确记录的安全修正除外。 确定层在ML之前建成。 在没有第一个工作设想和理由的情况下，不要添加dependency/protocol。 Go依赖性对所选版本，兼容性检查和可复制构建有效。
>
> 一个观测模型支持status/recovery/audit/dataset/ML.选任顾问模型。 missing/timeout/incompatible保留规则+守备。 科学成果并没有放弃：静态遥测-感知政策获得与ML相同的动作，遥测，警卫和预算。 牢记timeouts/abort，消除数据泄露，保存版本和实验性清单。
>
> 选定子步骤结束时，报告已改变哪些措施，已确认哪些措施以及仍然存在哪些限制。 不要声称在一个适配器或通过单元测试中实施了整个主平台。

<a id="6-что-требует-отдельного-решения-до-соответствующего-этапа"></a>

## 6. 需要在适当阶段之前作出单独决定

在M2之前：放行权限，受保护的运输属性，目标cluster/namespace，现有的registry/trust/scoped证书，持续存储，单活动执行器机制和bootstrap/upgrade程序。 在第一次运行时间效应之前，将确定库存和部分apply/import.处理。

在M3前：crash/ownership恢复，journal/trust历史恢复，选取具有可核查的revocation/expiry的证书提供商，清理权威，保留，时钟-悬浮政策以及耐久行为 TTL。 在这方面，TTL的目标点是第一个acceptedAt实例；另一个选项要求明确ADR并更新标准。

在M4：网关部署前，Tor/I2P - 选定端点，发布身份scope/key存储，客户端reachability/unpublish验证方法和清理规则。 在M5之前：视野H和一组记录指标的片段，核实成功的标准，统计比较的顺序，可控叠加终点的可用性和结果的可移植性的限制。

这些解决办法并不妨碍纠正已确认的缺陷和突出清洁规划。 它们恰恰成为影响正确性的这些阶段的强制性投入。

<a id="7-где-учтены-требования-astra-working-tool-delta-v3"></a>

## 7. 考虑ASTRA WORKING TOOL DELTA V3要求的地方。

| 三角洲各区 | 修改一般计划 |
|---|---|
| 1–4 | 自寄产品目标，工作Jenkins兼容路径，生命周期UX；订单M0–M6得到维护。 |
| 5 | BuildPlan in PipelinePlan → ArtifactDescriptor → Release 授权 → 签署 DeploymentIntent，M1 → M2 |
| 6–8 | 真正的注册桥，摘要确认，范围为credentials/cleanup和单独的靴子，M2 |
| 9–10, 23 | 6个剖面轴，被认可的red-team/cyber-range作为工作环境，核心边界 |
| 11–12 | 持久业务恢复和有限的定制行动，M3 |
| 13–15 | Tor/I2P 兼容套件和网关；工作进程个人 Onion/I2P 出版商 M4 |
| 16 | 持续TTL，经核实的拆解，部分清理以及防止复活，M3+出版物清理 M4 |
| 17–20 | CLI status/history 显式操作场 ownership/fencing 和统一观测 M2 – M3 |
| 21 | 完成不带ML到M6的工程 检查 missing/timeout/incompatible 后退 |
| 22 | 直接TLS/OCI 垂直切片，新投递插曲和源失败，M2 – M3 |
| 24–25 | 工作里程碑和14共同标准 - M4之后的点点操作门 |
| 26 | 更新代理提示：继续当前阶段，不启动大规模重写 |
