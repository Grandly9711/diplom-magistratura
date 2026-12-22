# 管道工具A′ - 一致建筑报告

<details>
<summary>其他语言</summary>

[Русский](ARCHITECTURE-REPORT.md) · [English](ARCHITECTURE-REPORT.en.md) · **简体中文**

</details>

<a id="pipeline-tool-a--согласованный-архитектурный-отчёт"></a>

综合版：28 9月 2026(Witness签名检查加载)。<br>
格式：Obsidian 的一个 Markdown 文件，内置的Mermaid图 01 – 24<br>
状态：**同步**目标模式。 车主在12中的决定已经通过；在宣布运行时间保证之前，仍然需要检查其中列出的执行和操作问题。

**关于产品的第29.09.2026号补编：** `ADR-2026-09-29-GITOPS-SCALE.md`改变Argo CD /CRD的状态，水平缩放为**文凭之后的产品强制用途**。 这份历史报告及其24图表仍然是一个模型，而不是执行的证明。 单节的THESIS配置文件不应转换成单吨电路的变异体。§ 10下面包含一个过时的关于从13.09与v1合并的条款：它已经无可挽回地丢失了；目前的顺序以[`AGENT-KICKOFF.md`](ARCHIVE.zh-CN.md#agent-kickoff.md)给出。

**关于认证的补编29.09.2026：** `ADR-2026-09-29-ATTESTATION-INTEROP.md`将内到Statement/v1 + DSSE作为外部的`VerifiedOutcomeAttestation`格式和名称`ObservationWitness`。 在内置的历史Mermaid图中，`Witness`代表着我们独立的Kubernetes观察者，而不是同名的内置仪器；它们并没有被机械地重新命名。 该格式并不自动支持第三方产品中的任意上游。 所签承诺和Argo追踪标记不能取代释放授权的核查。

> [重要] 如何读状态
> `[П]` – 该语句通过读取所附文件来验证，而不是运行代码。 `[В]` - 文件产出，未单独核实； `[О]` - 估计值。 `TARGET`描述要求，`AS-IS`只是文物的确认状态，而`FUTURE/OUT`则在文凭简介之外。 图表、 SQL 文件及书面测试不能证明运行时间保证。

<a id="1-источники-и-пределы-синхронизации"></a>

## 1. 同步的来源和限制

`FINAL-ARCHITECTURE-REPORT-OBSIDIAN(1).md` (13.09)，则 `architecture-model-2026-09-22(1).zip` 存档( E)`README.md`，`AGENT-CONTEXT.md`，`ALL-DIAGRAMS.md`，Mermaid的源头)，`DELTA-BRIEF-FOR-SECOND-AGENT.md`，`AGENT-ONBOARDING-PROMPT.md` 页：1 `witness-signature-check-2026-09-28(2).zip` 存档为 SQL，将测试和短程日志进行比较。 未提供来自13.09和Go来源的v1。 本报告区分了对老式SQL-快照的执行要求和未经测试的Go-执行要求。

对于图01 – 21和24，则使用存档来源。 22和23计划取自13.09报告，因为档案中没有来源，所以它们具有**FUTURE/OUT**的地位；29.09解决方案将其内容翻译为PRODUCT TARGET。 组装期间制作的语义编辑和所有未解决的问题如下表列；嵌入式图是本报告的一个版本，而不是存档的字节副本。

<a id="2-резюме-и-границы-тезиса"></a>

## 2. 论文摘要和界限

A′的目的是在选择性网络故障，失去响应和组件重启时，安全地将标注在摘要上的OCI文物交给一个精确定义的名称空间Kubernetes Deployment /container。 一旦提出请求，超时将不会说Kubernetes是否应用了修改。 该系统必须保持不确定性，接受独立观察，然后决定是否确认结果，或者是否需要新的计划。 它不保证完全立即产生效果，不能证明更改的作者身份，也不能将Kubernetes API 围栏。

该架构遵循Ports和适配器的MAPE-K周期。 守护是纯PDP，执行者是PEP。 PostgreSQL存储权威操作状态，预算，时代和证据链接。 大型的音轨和模型可以被带入与摘要的内容地址连接的存储库，并与数据库连接。 目标行动协议：

```text
TargetSpec → KubeSession → TargetResolution → ActionPlan
  → GuardDecision → AuthorizedCommand → ExecutionReceipt
  → ObservationRequest → VerificationEvidence → Reconciler → BoundTarget

Operation → Effect(immutable ActionPlan) → EffectAttempt → Receipt / Evidence
```

<a id="гипотезы-и-заявка-на-новизну"></a>

### B。假象和新奇索赔

- **H1，安全性：**保留了所有权，精确目标授权，并在网络和处理失败时禁止盲目重试，即使Advisor提供任意行动。 `NoBlindRedispatch`目标属性的正式验证必须包括一个变种模型，TLC找到一个反例。
- **H2，学习的用处：**训练有素的时间选择政策和可允许的监视情况，与`TunedRulesPolicy`相比，在总的联系预算中提高了`verified_desired_state_by_H`。 如果实验正确，负结果也是可以接受的。
- 可能的科学应用涉及**组合**对病情的独立证据，对外部操作的实际效果的清晰的概论分类，可核查的禁止盲目重试，以及模型观测的有限时间。 它要求系统地寻找出版物和专利；单独机制的存在并不证明是新颖的。
- 在传送的登机卡普塞尔命名最接近的模拟：`UNKNOWN`，禁止盲目重试和签名的回执本身并不新鲜。 不要考虑单独的全新的GitOps，SSA，图像签名，Tor/I2P，PostgreSQL，角色分离或应用AI在Kubernetes中。 与Kapsel的比较是上下文文件的语句，而不是对其代码的独立审计。

训练的Advisor和实验的H2是强制性的**文凭**。 在工作系统中，Advisor并不是强制性的安全依赖：在`ABSTAIN`的情况下，错误或没有模型，决定性`RulesPolicy`的行为。

<a id="3-что-создано-и-что-ещё-не-доказано"></a>

## 3. 所创造的和尚未证实的

| 关。 | 可观测状态 |
|---|---|
| `[П]` 动画 | 在个人Mermaid源(01 – 21，24)的22档案中，核心DDL，角色靴子，研究扩展，Witness迁移和SQL-test。 13.09报告包含了22/23的图案和后来的5个文字改进。 |
| `[В]` 老SQL - 运行 | 13.09报告描述了DDL v1核心的成功运行，角色靴子和对PostgreSQL 18.6的研究扩展，并附有所有者身份序列固定。 所提供的文件中没有计算机可读日志；它是**报告**，而不是重新核实的事实。 |
| `[П]` Witness 迁移 | 28.09档案中包含该日志：PostgreSQL 16.13，适用于**快照 12.09**的迁移22.09和28.09，修订版2 迁移28.09运行严格的`run-all-strict.sh`(不抑制错误，完整日志)：11/11和22/22；3个变异体(没有绑定门，没有撤销键的隔离，没有终结性`invalid`)被预期的检查杀死。 来自13.09的v1没有经过测试。 Ed25519和执行器PEP没有在SQL中测试。 之前带有`\|\| true`的`run-all.sh`已经从套装中移除。 |
| `[П]` I23/I24 | `README.md`被标记为设计但未在DDL中执行。 v1中的调用者仍然可以传送终端状态；目标`finalize_attempt(attempt_id, proof_ref)`和瞄准键的租约指的是下一个迁移。 |
| `[П]` 未在所附文件中执行 | TLA+-型号及其变种，有条件的SSA的实验室确认，Go中Ed25519的加密验证，Witness/Advisor可执行的执行器PEP执行器的独立验证，材料轨迹和黄金插曲，原Go服务以及Tor的运行时间验证。 SQL测试检查记录和权限，但不在字节上签名。 |

PostgreSQL 18.6是v1运行的**说明**版本，而不是最小的平台要求。 旧的方案中“15 +”的表示意味着一种声称的兼容性，而测试所有版本并不能证实这一点。 下图表示，"PostgreSQL - v1报告运行：18.6"。

<a id="4-дипломный-профиль-возможности-и-доверие"></a>

## 4. 文凭简介、机会和信任

THESIS：一个ControlDomain，一个经核实的集群身份，一个LogicalWorkload/Placement，一个CoordinationScope和一个活跃的变异编程器；只有一个命名空间的Deployment，有一个预先定义的容器；由摘要绘制的针头图像； Kubernetes 为缺失对象创建，并拥有有条件的SSA更新。 删除，采纳，任意的Kubernetes资源和隐藏的路由回落不包含在配置文件中。 Kubelet以自己的网络方式接收图像：Controller通往注册的路径本身并不能证实拉动节点的成功。

| 进程 | 权力和禁止 | 证据边界 |
|---|---|---|
| Controller | 意向，守护，计划，挑战，调和和和终端；读取Kubernetes，分离的DB角色。 | 不签发证书，而不是 Witness；在作出最后决定之前检查签名。 |
| 执行者 | 只获取`AuthorizedCommand`，单独的MutateOwned证书和marker/receipt的角色 | 不创建 authorization/GuardDecision 分辨率，也不显示其结果 (I28 ) |
| Witness | 单独的过程，键，只读 Kubernetes证书，`pipeline_witness`具有`submit_evidence`权利的作用 | 标志 **观察** 状态；不证明更改的因果关系，不选择 `SUCCEEDED` |
| Advisor | 孤立程序，只清理特征和遮盖候选人；无DB/Kubernetes证书 | 他的任意行为不得侵犯安全(I30)。 |

OCI签名验证和`ArtifactAuthorization`释放在逻辑上属于发布命令前的控制授权路径，而不是执行者。 **授权器 — Controller 的逻辑组件**(ADR-2026-09-28-outcome-trust，溶液4)；去除到一个单独的过程是FUTURE，接口应该允许这样。 这种放置无法防止Controller的总捕获量。 如果进程被托管在一个单一节点上，不同的证书不会形成一个独立的边界来对抗整个节点的妥协。

独立的`ObserveSession`，`MutateOwnedSession`，和`Bootstrap`有不同的credentials/RBAC s，但绑在一个经过验证的集群身份上。 kubeconfig这个名字的上下文是一个诊断属性，而不是身份的证明。 现有对象不能被一个所有者注释所采纳。 最初的`ResourceBinding`以**创建你自己和后效应证据。**的形式出现；更新需要以前的绑定，新鲜的UID/RV/owner/container匹配，服务器强制的先决条件，专用的字段管理器，以及`force=false`。 `AlreadyExists`导致重读和新计划，而非SSA-upsert。

<a id="транспорт"></a>

### 运输

最后的介绍背景需要`direct_mtls`和`tor_exit_tls` / `tor_onion_mtls`之一的研究生简介。 `i2p_destination_tls`只是I2P-native 服务端点的移植扩展演示。 配置文件由用户在允许特定行动时设置； Advisor不选择它，适配器不改变路由，也不进行隐藏重试。 **用户意向签名 - FUTURE/OUT**(3 ADR溶液)：输入API认证并授权发送方和记录主，准确的修改和摘要意图，运输剖面和目标区域。 Tor 配置文件本身不会改变 kubelet 图像的来源或路径。

<a id="5-эффект-неопределённость-и-свидетельство"></a>

## 5. 效果、不确定性和证据

`Operation`是一个解析逻辑查询。 `Effect`是一种与不可改变的`ActionPlan`相关的有意外部行动。 `EffectAttempt`是实际发送尝试。 `operation_id`，`idempotency_key`和`attempt_id`不能互换。 同一Effect的重试只有在充分的协议`NO_EFFECT`之后才有可能进行；再规划在Operation范围内产生新的Effect。

第一次交易节省了计划，卫士解决方案，尝试和预算预留。 在单独交易的I/O之前，执行者重新检查lease/epoch，信任纪元，时间，能力，集群身份和先决条件，然后修正保守的`may_have_been_sent`。 只有在犯罪之后，才有一次外部尝试。 标记与实际发送之间的崩溃仍然不确定。 DB和Kubernetes不形成共同的交易。

`ExecutionReceipt`表示执行者收到的回复，但并不能证明最终状态。 Controller输出`ObservationRequest`与非ce和服务器`expires_at`，Witness与其只读证书进行精确的读取，并将签名的观测结果发送到数据库。 `received_at`交付OBD； `witness_observed_at`信息丰富。 接收程序检查对象的作用，密钥状态，非ce，窗口，连接到尝试/目标以及摘要。 **PostgreSQL没有检查所提供的Ed25519的迁移情况。** Controller 必须检查一个离DB固定信任捆绑上签名的规范字节，并呼叫`pipeline_api.record_evidence_signature_check`。 28.09的迁移没有`valid`的相应输入，不会使约束活性；目标`finalize_attempt(attempt_id, proof_ref)`必须同样对Witness基于证据的结果(`succeeded`，`reconciled_absent`观测到)；对`failed_no_effect`，`denied`，`cancelled`和`attention_required`，它检查一个没有Witness验证就可以存在的打字基(ADR，精细化5)。 一个单独的执行者PEP必须在约束突变点重新检查签名和密钥状态。 档案中没有Go审计；审计员进行独立的离线检查。

由于在对Controller进行加密核实之前收到证据时消耗了非ce，假反应可能需要新的挑战，并耗尽观察预算。 这是一种单独的可用性风险。 `valid`记录是Controller的语句，而不是密码数据库的验证；如果没有独立的使用现场检查，被窃的Controller账户与假证据相结合，可以产生虚假的terminal/binding状态。 执行者PEP必须拒绝**发送**，即使`valid`字符串是虚假的。 2对28.09迁移的修订：`pipeline_security.revoke_witness_key`在解剖上转移依赖的`active`绑定到隔离并写入事件；计划中的`rotate_witness_trust_bundle` 隔离不会引起——旧检查失去功率，绑定掉入`bindings_pending_signature_reverification`队列，然后重新检查执行者PEP的变异不会在它们上进行。 `unverifiable`已经不全了。 `invalid`永远完成。 [P]仅限快照 12.09上。

三轴`VerificationEvidence`：

| 轴 | 可能数值 | 问题 |
|---|---|---|
| `desired_state_status` | 已校验 / not_verified / 冲突/ 无 | 想要的上游已经实现了吗？ |
| `effect_history_status` | 已观测到 / no_effect_proven / 未知 | Effect的历史我们了解多少？。 |
| `resource_presence` | 存在/ 缺席/ 未知 / not_applicable | 现在有资源了吗？ |

目前的`NotFound`仅证明`CURRENTLY_ABSENT`：该对象可能已经创建，然后被移除。 它不允许您重复之前的Effect。 `NO_EFFECT_PROVEN`需要具体到效果的证据(例如当地取消**在此之前**发送或记录的最后错误API)；尚未商定详尽的证据来源表。 调和器将**已接受**证据分类。 目标`finalize_attempt(attempt_id, proof_ref)`本身就从一个不可改变的打字基中推断出终端状态。 对于Witness，`proof_ref`表示`verification_id`；发送前的最终协议证明或失败有不同的基型。 召者不传`succeeded`作为辩。 虽然DDL v2没有执行，但I23只是TARGET。

<a id="6-криптография-postgresql-и-восстановление"></a>

## 6. 密码学、PostgreSQL和回收

OCI文物由`repository@digest`赠送。 签字、签字人身份、政策版本、截止日期、信任纪元和政策要求的证明都经过核对。 如果一个签名人被怀疑被泄露，新的部署被屏蔽，相应的TrustDomain时代被提升，尚未发送的旧的时代解决方案被PEP拒绝，活动绑定被放置在隔离中。 回滚需要已知的摘要的单独解析。 私钥泄漏后的签名并不区分所有者与攻击者。

PostgreSQL是一个独立的权威边界：`store_uuid`，程序API，有限的角色，mTLS /private 服务端点，锁和CAS。 目标模型不给租约作为Kubernetes的围栏。 运行时间角色不应获得DDL/DELETE/TRUNCATE.审计 2 SQL Witness 迁移提供 Witness - 连续；其它表格的权利以及与工作状态的 v1 兼容性 I 仍然需要检查和检查。 在该计划上宣布一个角色是不够的。

在PITR之后，Kubernetes不会回滚。 `continuity anchor`是外部历史的独立锚地，在重建时被验证；它是**不为Witness**观测Kubernetes。 提供了新的`ContinuityEpoch`，即重新检查目标前禁止突变和隔离有争议的约束。 独立WORM出口和工作PITR - TARGET，在所提供的材料中未以运行时间证实。

<a id="7-advisor-и-исследовательские-данные"></a>

## 7. Advisor和研究数据

Advisor只从成型和预调迷彩套装模型中选择`ObserveAfter(Δ, observationProfile)`；比如说，`ABSTAIN`有原因记录，在`RulesPolicy`上倒置。 `Wait`包含在QQ中。 `Reconcile`是证据的定型分类。 `ESCALATE`和`ABORT`是Controller决定政策解决方案。 重新规划、重试、突变和运输简介选择不是示范行动。QQ是由飞行员四重奏选择的，而不是任意的野蛮武力。 确切决定的授权在选择后重复。

主要标签为`y_goal`，与最终度量衡相关：

```text
Q_H(s, a; π_ref) =
  P(verified_desired_state_by_H = 1 |
    начальное состояние s, сначала выбран a,
    затем действует фиксированная политика π_ref)
```

`π_ref`，特征计划，地平线H，模拟器，痕量设定，审查规则和标记版本都固定在`DatasetManifest`中。 `y_informative`是观测的辅助特征。 该方法训练单步偏移，由`π_ref`继续；贪婪的重复应用不能保证全球优化，应在闭路实验中单独测试。

在数据积累之前，需要一个`record_planner_decision`，它存储一个完整的有序的一组候选者，一个面具和原因，一个完全概率分布，选定动作的标识符或ABSTAIN，一个摘要集，一个模型文物，一个世系，以及一个结果。 实现的弹跳路径允许将政策与州分支进行对等比较；一个常见的种子并不能保证在作出不同决定后随机事件的相同通量。 **黄金插曲**必须在收集数据集v0之前从日记中完全回收。

基线：`FixedRulesPolicy`，`RandomPolicy`，`TunedRulesPolicy`，`LearnedRecoveryPolicy`，`LearnedRecoveryPolicy + Abstain`。 主要预先录制的比较是"学习与TunedRules"关于一个预算和H。 从统计上看，无法区分的结果并不意味着“没有人工调整”；只有单独检查A-B转帐而不重新调整为B，才能得出这样的结论。 独立单元 - 插曲/曲目；样本和动力由飞行员指定。 对于模拟器，忠心门和允许偏离实验室测量的门是预先记录的；在常规阻力上完全反事实排名没有直接观察到。

<a id="8-инварианты-и-доказательства"></a>

## 8. 变化因素和证据

| ID | 变化性 |
|---|---|
| I01 | 该变异只影响确切名称的空间Deployment /container。 |
| I02 | 外国或含糊不清的目标没有改变。 |
| I03 | 所有权经过测试，具有约束效力，并有新鲜的快照 |
| I04 | 创建 race/AlreadyExists 不是一个更新。 |
| I05 | 与 UID/resourceVersion 和所有者的 ID 服务器先决条件链接的更新 |
| I06 | kubeconfig 名称上下文不被视为集群身份。 |
| I07 | 集群身份在每个突变阶段前都要重新测试。 |
| I08 | 观察，MutateOwned和Bootstrap按能力和资格分开 |
| I09 | 该文物仅根据摘要和目前的ArtifactAuthorization接受。 |
| I10 | GuardDecision与plan/policy/session/target 摘要 精度和术语链接 |
| I11 | 执行器只接受 AuthorizedCommand |
| I12 | 每个外部效果都被保留并登录到I/O。 |
| I13 | `operation_id`和`idempotency_key`没有混合。 |
| I14 | 未知结果不允许 盲目重试 |
| I15 | Budgets/cooldowns 已恢复运行，并保留了解剖功能 |
| I16 | 空的或替换的商店不被视为第一次发射。 |
| I17 | 单个写手没有宣布准确的一次或Kubernetes围栏 |
| I18 | 没有新的证据，Receipt不产生BoundTarget |
| I19 | 每个Kubernetes Effect与准确的不可变的Plan 相关联。 |
| I20 | 预效解析和后效约束并非混合。 |
| I21 | 签名人妥协 退约 未提交 旧 Epoch 的授权 |
| I22 | 受影响的工作量不会在妥协后自动删除 |
| I23 | 呼叫者不声明基于证据的终端结果 |
| I24 | 改派范围没有赋予改变新旧范围同等的权利 |
| I25–I27 | 数字被故意不指定 |
| I28 | 承包者不授权或作证其Effect |
| I29 | 新鲜度由挑战窗口和服务器`received_at`决定，而不是Witness时钟。 |
| I30 | 安全性不依赖于Advisor行为。 |

**I31(通过，ADR-2026-09-28-outcome-trust)：**创建主动约束并完成一次尝试作为`succeeded`，需要在同一尝试和目标的证据上有效签名Witness；随后的约束突变需要对照实际固定捆绑重新验证其证据。 使用撤销，绑定键被放置在隔离中，并计划有变，捆绑仍保留记录，但在重新检查前不适合突变。 其他终极结果需要证明它们的类型。 数据库确认存在签名验证 Witness及其连接的记录，但没有计算Ed25519。

所有这些变化剂都是TARGET要求，不是同时核实的保证书。 **I23**需要DDL v2(`finalize_attempt(attempt_id, proof_ref)`带有打字证明) **I24**需要瞄准键的租约和调试协议。 I25 – I27仍为空。 电话 I28/I29 和 SQL 移徙人数 I31 仅测试于 快照 SQL 从 12.09。 I30需要模型测试和对抗测试。 实验室有条件的SSA是I05的要求，单是SQL运行并不能证明端对端。

TLA+中的`NoBlindRedispatch`禁止在任意的Advisor行为下将相同的Effect重新发送到足够的协议`NO_EFFECT`。 TLC必须确认型号的无变异性，并在特别弱化的变异型号上找到反例。 模型、测试和对DDL/Go的可追溯性是不同类型的证据；在经验中观测到的零扰动并不是所有实施的正式证据。

<a id="9-расширение-без-расширения-дипломного-объёма"></a>

## 9. 扩大而未扩大文凭数量

对于一个单组**THESIS - 测试简介**，ControlDomain/Placement/CoordinationScope/工作进程红衣可以等值为1；电路和端口从一开始就允许独立的域和版本的EffectProtocol。 目标产品包括作为Argo CD输入版本的`SecureWorkload` CRD，为其拥有的Deployment配有的1个A′编目机，以及失败后与/CAS时代和UNKNOWN恢复的Controller /worker横向范围缩放。 CRD，Argo Virtual和HA – **PRODUCT TARGET 尚未执行**；文凭垂直和生产门从29.09中分离为ADR。 豪华，多集群运行时间，共享tenancy/RLS，赫尔姆，领养，工业WORM和I2P生产运输需要分别做出决定和检查。 下面的22/23计划反映了一种前瞻性的结构，而不是预先建造的运行时间。

<a id="10-порядок-работы-и-критерии-готовности"></a>

## 10. 工作安排和准备标准

1. 与守则平行的是，对文献和专利进行系统搜索，并附有查询和标准协议；检查Kapsel的邻近程度。
2. 在幸存的快照 12.09和合同的M0.2和新的Git基线**创建新的基本计划**之后；前工作从13.09来的v1不是。 在确定方案之前，考虑范围键，epoch/CAS和`SecureWorkload`边界从ADR从29.09 开始，然后调整Witness 22/28.09，赠款，`advance_dispatch` / `finalize_attempt(attempt_id, proof_ref)`迁移。 单独检查`statement_timestamp()`对ClockPort。
3. 在一次性PostgreSQL全日志上运行**严格**新的全包兼容性+Witness测试。 22.09存档测试已经增加了一个过期的挑战，但运行在旧的快照上。 `grep ... || true` 脚本不足以成为迁移的门户。
4. 实施/Ed25519光谱化过程，并使用黄金矢量的常见库。 Controller记录检查，执行器独立检查签名，密钥，时代和捆绑在突变前。 输入假字符串 `valid`，并在发送前证明失败。 SQL - 隔离的一部分在撤销，旋转时进行重新检查(2修订)，您需要与PEP一起转移到v1和e2e测试。
5. 写下完整的溶液日志，恢复黄金插曲，组装TLA+模型和变种。 对支持的Kubernetes版本进行有条件的SSA实验室测试。
6. 制作最小的直接和Tor配置图，并有明确的选择，衡量试点延误和预算；然后才修补H，QQ，数据集和检查H2。

保护像**目标模式**和信任的运行时间这样的架构是不同的里程碑。 在将文本转移给代码代理之前，不仅必须消除旧的矛盾，还要消除下面§12的问题。

<a id="11-что-изменено-относительно-отчёта-13-сентября"></a>

## 11. 关于9月1日的13报告有何变化？

| 地点。 | 对这一措辞的修正 |
|---|---|
| 证据边界 | 执行者不再要求自己进行核查； Witness 表示单独观察。 调和者分类。 在05计划中，证据转移到Witness。 |
| Advisor | 仅限ObserveAfter/ABSTAIN； ESCALATE/ABORT被赋予Controller规则；路线不是候选。 在08计划中，这个方案是单独表示的。 |
| 运行时间 | 四个进程和不同的全权证书； Witness在11图中的逻辑区中显示。 Advisor是必修文凭的结果，但可选的运行时间依赖。 |
| 数据和变量 | I28 – I30 和 24 计划加入。 I25 – I27为空，I23/I24标记为未在DDL中执行。 |
| 学习 | Learned/TunedRules的主要比较法，"Larned+Abstain"变体，Q_H的单步限制；"不调"的语句删除时没有A_B。 |
| 古老独特的精炼 | 保留为PG 18.6报告运行的v1带有日志条款，在自创后初始拥有，`y_goal`，公式Q_H，单步限制和15计划中的I23/I24。 |
| 术语 | `WORM witness`更名为`continuity anchor`。 PostgreSQL 18.6被列为所报测试的版本，而不是整个15+范围的测试。 |
| 签名验证 | 28.09迁移增加了一个`evidence_signature_checks`记录和一个绑定的门。 后期选择的配置文件还需要非DB密钥和对执行器PEP的独立重新检查；目前这是没有Go代码的TARGET。 |

<a id="12-решения-владельца-и-оставшиеся-расхождения"></a>

## 12. 所有人的决定和其余的不一致之处

通过28.09(`ADR-2026-09-28-outcome-trust.md`)：

1. **I31.**主动装订和`SUCCEEDED`需要经过核实的Witness签名。 之后的每次装订突变都需要针对当前捆绑进行重新测试。 通过再检查前绑定的预定旋转块突变，撤销密钥将其发送到隔离。
2. **`VerifiedOutcomeAttestation`.**外部信任结果：A KMS签名认证。 为了成功，Controller重新检查Witness的签名和证据的充分性。 `ExecutionReceipt`只是API的答案，数据库本身的`SUCCEEDED`字符串并不是一个可信任的结果。 CI将签名的`client_request_id`或预接收的`operation_id`与预期相比：一个主和摘要意图没有区分相同的查询。 对于其他终审判决，证明书注明了相关证据的类型。 `attention_required`只证实升级，无效果。 `evidence_signature_valid`要求适用于Witness - 依赖的结果，而不是无条件适用于所有失败。
3. 需要**用户意向签名 - FUTURE/OUT.**认证、授权和主要记录、审计和摘要。
4. **授权器是Controller的组件。**

保证边界：只盗窃一个DB Controller账户，阻止了可信认证的发放，没有通过执行者PEP。 全面捕获Controller和`kms:Sign`仍然处于威胁模型之外。

剩余未打开的：

- **规范文件的现状。** 档案 `README`，`ALL-DIAGRAMS` 和图表需要与本报告和ADR同步。
- **作业报告：**
  - 图像通向立方体的路径；
  - 安全`DeploymentSpec`政策；
  - 每个EffectProtocol的`NO_EFFECT`证明
  - `ATTENTION_REQUIRED`之后的人类活动；
  - 发送前后取消；
  - 在真实的API 服务器上设置条件 SSA
  - ClockPort的比例和数据库的时间；
  - 保留地和PITR。
- **费用挑战。** 伪造文件会烧掉非纸币 浪费您的联系预算。 这是一种无障碍，而不是安全的风险。
- **实施和测试：**
  - Go - 签名验证 和一般划线
  - 执行者PEP；
  - 出具证明和表`outcome_attestations`，并按判决类型核实证据；
  - 将SQL与工作v1合并。

<a id="13-маршрут-защиты-и-атлас"></a>

## 13. 保护路线和地图集

主要路线：**20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15**。 在防守上，区分TARGET，运行旧的SQL - 快照而不检查丢失的v1和缺失的运行时间/形式证书。 24图在下面嵌入；22/23图是29.09中根据ADR设定的产品目标，而不是执行的缩放。


<a id="диаграмма-01--контекст-и-границы-доверия"></a>

### 图 01 - 上下文和信任边界

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  subgraph actors["演员"]
    direction LR
    operator["操作员/研究员 <br/>意图 政策 状态"]:::actor
    ci["CI / Jenkins <br/> 相同的应用程序使用例"]:::actor
    reviewer["教育者/审查者 <br/> 读取证据导出"]:::actor
    gitops["Argo CD / Flux <br/> 驱动适配器：理想状态"]:::actor
    secop["SecurityOperator <br/> 宣告妥协，发射隔离"]:::actor
    auditor["IndependentAuditor <br/> 只读 测试证据捆绑"]:::actor
  end

  subgraph trusted["TRUST BOUNDARY A 控制器运行时间"]
    direction LR
    system["管道工具 A′ <br/> 安全交付和回收"]:::system
    credentials["证书提供者 <br/> 单独的观测/变异/靴柄"]:::external
    credentials --> system
  end
  subgraph advisorBoundary["UNTRUSTED是一个单独的Advisor过程。"]
    advisor["获得 Advisor <br/> 文凭结果，运行时间倒计时 <br/> 无证书"]:::research
  end
  system -. 消毒特征 .-> advisor
  advisor -. 仅计分 .-> system

  subgraph witnessBoundary["TRUST BOUNDARY B1 - 独立 Witness"]
    direction LR
    witness["WitnessService <br/> 拥有 私钥 只读 集群证书"]:::system
    wnote["确认一个状态在某一时间点上的观察。<br/>不能证明变化的因果关系。"]:::note
    witness --- wnote
  end

  subgraph storeBoundary["TRUST BOUNDARY B - 孤立操作存储器"]
    direction LR
    store[("PostgreSQL <br/> v1：报告运行 18.6 <br/> 私人 服务端点 → store_uuid → trust_epoch")]:::target
    evidence[("独立WORM证据输出<br/> 摘要 + 持久参考")]:::target
    store --> evidence
  end

  subgraph networkBoundary["TRUST BOUNDARY C – 不可靠且可观察的网络"]
    direction LR
    fault["故障 Harness <br/> 研究简介"]:::research
    network(("空降 * 延迟 · 断开<br/> 响应损失")):::untrusted
    registry["OCI 登记册 <br/> 摘要 处理的文物"]:::external
    trust["Artifact Trust Service <br/>签名/政策证据"]:::external
    fault -. 注入已声明的断层 .-> network
    network --> registry
    network --> trust
  end

  subgraph managed["TRUST BOUNDARY D——管理中的Kubernetes集群"]
    direction LR
    api["Kubernetes API <br/> 绑定身份+有条件变异"]:::external
    target["精确名称空格 Deployment /container <br/> 拥有或关闭"]:::external
    api --> target
  end

  operator -->|DeploymentIntent / PolicyProfile| system
  ci -->|命令| system
  system -->|状态/ 历史| operator
  system <-->|mTLS – 最低特权 DB 角色| store
  evidence -->|试验表+证据| reviewer
  system -->|守护的网络效果| network
  system -->|观测或有条件的MutateOwned| api
  gitops -->|SecureWorkload / 需要的光谱| system
  secop -->|宣布妥协 · 推进信任纪元| system
  system -->|挑战约束ObservationRequest| witness
  witness -->|只读 准确的GET| api
  witness -->|已签名的VerificationEvidence| store
  evidence -->|离线可验证捆绑| auditor

  classDef actor fill:#fff4cc,stroke:#8a6d1d,color:#222,stroke-width:1.5px;
  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef target fill:#e6f1fb,stroke:#3a6b8f,color:#14212b;
  classDef external fill:#f5f5f5,stroke:#666,color:#222;
  classDef untrusted fill:#ffe0e0,stroke:#9b2c2c,color:#3b1111,stroke-width:2px;
  classDef research fill:#e8ddff,stroke:#6844a3,color:#24143b;
  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style actors fill:#ffffff,stroke:#aaaaaa
  style trusted fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style networkBoundary fill:#fff3f3,stroke:#a33a3a
  style managed fill:#e6f7ef,stroke:#207a55
  style witnessBoundary fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorBoundary fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


<a id="диаграмма-02--компоненты-порты-и-адаптеры"></a>

### 图表 02 - 组件、端口和适配器

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph driving["驱动适配器"]
    cli[CLIAdapter]
    jenkins[JenkinsAdapter]
    loop[ControllerLoop]
  end

  subgraph app["应用程序服务"]
    intentUC[AcceptIntentUseCase]
    deployUC[DeployUseCase]
    artifactUC[GuardedArtifactAcquisitionUseCase]
    recoverUC[RecoveryUseCase]
    statusUC[StatusHistoryUseCase]
    compromiseUC[DeclareKeyCompromiseUseCase]
    bootstrapUC["BootstrapUseCase <br/> <b> 明确挑战 </b>"]
    coord[OperationCoordinator]
  end

  subgraph core["纯域核心 – 没有IO/env/系统时钟"]
    admission[IntentAdmission]
    resolver[TargetResolver]
    canonical[PlanCanonicalizer]
    detector[IncidentDetector]
    candidates[CandidateGenerator]
    planner{{"RecoveryPolicy <br/> &lt；&lt；战略&gt；&gt；"}}
    guard["GuardPDP <br/> 纯政策决定"]
    fsm[EffectAttemptFSM]
    matcher[EvidenceMatcher]
    budget[BudgetPolicy]
  end

  subgraph shell["应用程序 shell / 政策执行"]
    observer[Observer]
    sessions[KubeSessionFactory]
    executor["CommandExecutor <br/> &lt；&lt；PEP &gt；&gt；&gt；"]
    reconciler["调试器 <br/> 分类接受的证据"]
  end

  subgraph witnessProcess["单独的Witness进程——只读"]
    witnessSvc["WitnessService <br/> 自己的密钥，DB 角色 pipeline_witness"]
  end

  subgraph ports["由使用方定义的 端口"]
    storeP[[OperationStorePort]]
    trustStateP[[TrustStatePort]]
    observeP[[KubeObservePort]]
    mutateP[[KubeMutateOwnedPort]]
    bootP[[KubeBootstrapPort]]
    transportP[[TransportPort]]
    verifyP[[ArtifactVerifierPort]]
    clockP[[ClockPort]]
    advisorP[[AdvisorPort]]
    evidenceP[[EvidenceSinkPort]]
    identityP[[KubeIdentityPort]]
    credentialP[[CredentialProviderPort]]
    witnessP[[WitnessEvidencePort]]
    challengeP[[EvidenceChallengePort]]
  end

  subgraph adapters["驱动适配器"]
    postgres[(PostgreSQLOperationStore<br/>mTLS · scoped role)]
    kubeRead[KubernetesObserveAdapter]
    kubeWrite[KubernetesOwnedMutationAdapter]
    kubeBoot[KubernetesBootstrapAdapter]
    direct[DirectTransport]
    tor["TorTransport <br/> 强制第二文凭简介"]
    signature[SignatureVerifierAdapter]
    clock[SystemClock / FakeClock]
    ml["MLAdvisorIPC <br/> 强制结果，运行时间倒计时"]
    localEv[(LocalEvidenceSink)]
    kubeIdentity[KubeconfigSnapshot / ClusterIdentityAdapter]
    credentials[ScopedCredentialProvider]
    witnessAdapter["WitnessEvidenceAdapter<br/>DB：非ce，角色，服务器侧过期<br/>Controller：在最后确定之前签署"]
    witnessKube["WitnessObserveAdapter <br/> 拥有的只读 证书"]
  end

  cli & jenkins & loop --> intentUC
  cli & jenkins & loop --> deployUC
  deployUC --> artifactUC
  loop --> recoverUC
  cli --> statusUC
  cli --> compromiseUC
  cli --> bootstrapUC

  intentUC --> admission
  deployUC --> resolver --> canonical
  deployUC --> guard
  recoverUC --> detector --> candidates --> planner
  recoverUC --> guard
  artifactUC --> guard
  deployUC & recoverUC & artifactUC --> coord
  coord --> fsm
  coord --> executor
  coord --> reconciler
  statusUC --> storeP
  compromiseUC --> trustStateP
  bootstrapUC --> bootP
  deployUC & recoverUC --> observer
  deployUC & recoverUC --> sessions
  observer --> observeP
  coord --> challengeP
  coord --> witnessP
  reconciler --> matcher
  witnessSvc --> witnessKube
  executor --> mutateP
  executor --> transportP
  artifactUC --> verifyP
  coord --> storeP
  executor --> trustStateP
  coord --> clockP
  coord --> evidenceP
  sessions --> identityP
  sessions --> credentialP
  planner -. 计分，运行时间倒计时 .-> advisorP
  guard --> budget

  postgres -. 执行 .-> storeP
  postgres -. 执行 .-> trustStateP
  kubeRead -. 执行 .-> observeP
  kubeWrite -. 执行 .-> mutateP
  kubeBoot -. 执行 .-> bootP
  direct & tor -. 执行 .-> transportP
  signature -. 执行 .-> verifyP
  clock -. 执行 .-> clockP
  ml -. 执行 .-> advisorP
  localEv -. 执行 .-> evidenceP
  kubeIdentity -. 执行 .-> identityP
  credentials -. 执行 .-> credentialP
  witnessAdapter -. 执行 .-> witnessP
  postgres -. 执行 .-> challengeP

  forbidden1["<br/>规划员 – 执行员禁止"]:::forbidden
  forbidden2["<br/>禁用 观察 = 诱饵"]:::forbidden
  forbidden3["禁止：<br/>内陆retry/fallback运输。"]:::forbidden
  forbidden4["禁用：<br/> 执行者 → 生产VerificationEvidence"]:::forbidden
  forbidden5["禁止：<br/> Witness → mutate/bootstrap 端口"]:::forbidden
  planner -. 禁止的依赖关系 .-> forbidden1
  observer -. 禁止的依赖关系 .-> forbidden2
  transportP -. 禁止的行为 .-> forbidden3
  executor -. 禁止的依赖关系 .-> forbidden4
  witnessSvc -. 禁止的依赖关系 .-> forbidden5

  classDef forbidden fill:#ffe0e0,stroke:#a12626,color:#4d0c0c,stroke-dasharray: 4 3;
  style core fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style app fill:#e7efff,stroke:#3e63a8
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style shell fill:#f0e8ff,stroke:#6844a3
  style witnessProcess fill:#f0e8ff,stroke:#6844a3
```


<a id="диаграмма-03--доменная-модель-kubernetes-target"></a>

### 图03 - 域模型Kubernetes目标

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class DeploymentIntent {
    <<aggregate root>>
    +IntentID intentID
    +int64 revision
    +Digest payloadDigest
    +OwnerID ownerID
    +GuardPolicyRef policyRef
    +acceptedAt Time
  }
  class TargetSpec {
    <<value object>>
    +ContextRef contextRef
    +string namespace
    +GVK workloadGVK
    +string workloadName
    +string containerName
    +Digest expectedClusterFingerprint
  }
  class ArtifactRef {
    <<value object>>
    +string repository
    +Digest artifactDigest
    +ArtifactAuthorizationID authorizationID
    +TrustEpoch trustEpoch
  }
  class KubeconfigSnapshot {
    <<immutable value object>>
    +Digest snapshotDigest
    +Time capturedAt
    +string credentialRef
  }
  class ClusterIdentity {
    <<value object>>
    +Digest endpointDigest
    +Digest caOrSPKIDigest
    +string kubeSystemUID
    +fingerprint() Digest
  }
  class KubeSession {
    <<sealed runtime handle>>
    +SessionID sessionID
    +string contextLabel
    +Time openedAt
    +Time validUntil
    +assertIdentity(expected) bool
  }
  class ObserveSession
  class MutateOwnedSession
  class BootstrapSession

  class TargetResolution {
    <<sealed>>
  }
  class AbsentTarget {
    +ResourceRef exactRef
    +Freshness freshness
  }
  class OwnedTargetSnapshot {
    <<pre-effect resolution>>
    +Digest clusterFingerprint
    +GVK gvk
    +string namespace
    +string name
    +string uid
    +string resourceVersion
    +OwnerID actualOwnerID
    +string fieldManager
    +string containerName
    +Digest priorBindingDigest
    +Time observedAt
  }
  class BoundTarget {
    <<post-verification projection>>
    +BindingID bindingID
    +ResourceRef exactRef
    +Digest clusterFingerprint
    +string uid
    +string resourceVersion
    +OwnerID ownerID
    +string containerName
    +string fieldManager
    +Digest bindingDigest
    +ArtifactAuthorizationID authorizationID
    +VerificationID lastVerificationID
    +Time verifiedAt
  }
  class ForeignTarget {
    +OwnerID actualOwnerID
    +string reason
  }
  class AmbiguousTarget {
    +string reason
  }
  class UnsupportedTarget {
    +string reason
  }
  class ResourcePrecondition {
    <<sealed>>
  }
  class MustBeAbsent
  class MustBeOwned {
    +OwnerID ownerID
    +string uid
    +string resourceVersion
  }
  class MutationScope {
    <<value object>>
    +FieldPath[] allowedFields
  }
  class OwnershipProof {
    +OwnerID expectedOwnerID
    +OwnerID actualOwnerID
    +BindingID priorBindingID
    +Digest priorBindingDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class MatchingVerificationEvidenceRef {
    +VerificationID verificationID
    +Digest evidenceDigest
    +ArtifactAuthorizationID authorizationID
  }

  DeploymentIntent *-- TargetSpec
  DeploymentIntent *-- ArtifactRef
  KubeSession *-- KubeconfigSnapshot
  KubeSession *-- ClusterIdentity
  KubeSession <|-- ObserveSession
  KubeSession <|-- MutateOwnedSession
  KubeSession <|-- BootstrapSession
  TargetResolution <|-- AbsentTarget
  TargetResolution <|-- OwnedTargetSnapshot
  TargetResolution <|-- ForeignTarget
  TargetResolution <|-- AmbiguousTarget
  TargetResolution <|-- UnsupportedTarget
  ResourcePrecondition <|-- MustBeAbsent
  ResourcePrecondition <|-- MustBeOwned
  OwnedTargetSnapshot *-- OwnershipProof
  OwnedTargetSnapshot --> MutationScope
  AbsentTarget --> MustBeAbsent : 生产
  OwnedTargetSnapshot --> MustBeOwned : 生产
  MatchingVerificationEvidenceRef --> BoundTarget : 许可证预测

  note for TargetSpec "理想的目的，不是存在或所有权的证据。"
  note for ClusterIdentity "上下文名称只是诊断标签。 身份=服务端点+CA/SPKI+附加集群信号。"
  note for KubeSession "央视，MutateOwned和Bootstrap是不同类型的手柄；匹配ClusterIdentity是一种必须。"
  note for OwnedTargetSnapshot "所有者标记不足：需要先前活动的 ResourceBinding 加上新匹配的 cluster/resource/UID/owner/container."
  note for BoundTarget "它只有在新鲜的VerificationEvidence(匹配)后才会产生；它不是一个预效的TargetResolution变体。"
  note for MutationScope "A′：精密容器 Deployment。 SSA不是所有权证明。"
  note for OwnershipProof "该类型仅用于成功证明；没有相互冲突的布尔旗帜。"
```


<a id="диаграмма-04--operation-effect-attempt"></a>

### 图 04 - Operation，Effect，Attempt

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
classDiagram
  direction LR

  class RecoveryEpisode {
    <<aggregate root>>
    +EpisodeID episodeID
    +IntentID intentID
    +int64 intentRevision
    +EpisodeState state
    +Time startedAt
    +Time deadlineAt
  }
  class Observation {
    +ObservationID observationID
    +Freshness freshness
    +TargetSnapshot target
    +TransportSnapshot transport
    +BudgetSnapshot budgets
    +ClockStatus clockStatus
    +Time observedAt
  }
  class RecoveryCandidate {
    <<value object>>
    +ActionType action
    +TransportRequirement route
    +int64 expectedCost
    +BudgetDelta budgetDelta
  }
  class RecoveryPolicy {
    <<Strategy>>
    +propose(observation, candidates) ActionProposal
  }
  class FixedRetryPolicy
  class TunedRulesPolicy
  class AdvisorPolicy {
    <<optional>>
  }

  class Operation {
    <<aggregate root>>
    +OperationID operationID
    +string idempotencyVersion
    +string idempotencyKey
    +IntentID intentID
    +int64 intentRevision
    +Digest desiredEffectDigest
    +OperationState state
  }
  class Effect {
    +EffectID effectID
    +int effectNo
    +EffectType type
    +Digest effectFingerprint
    +EffectState state
  }
  class EffectAttempt {
    <<State context>>
    +AttemptID attemptID
    +int attemptNo
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +int64 executorEpoch
  }
  class ActionPlan {
    <<immutable value object>>
    +PlanID planID
    +Digest planDigest
    +ResourcePrecondition precondition
    +Digest clusterFingerprint
    +Digest artifactDigest
    +ArtifactAuthorizationID artifactAuthorizationID
    +int64 trustEpoch
    +MutationScope mutationScope
    +BudgetDelta budgetDelta
    +Time deadline
  }
  class GuardDecision {
    +DecisionID decisionID
    +Verdict verdict
    +ReasonCode[] reasons
    +Digest planDigest
    +Digest policyDigest
    +int64 executorEpoch
    +int64 trustEpoch
    +ArtifactAuthorizationID artifactAuthorizationID
    +Time validUntil
  }
  class AuthorizedCommand {
    <<Command / opaque capability>>
    -AuthorizedCommand()
    +ActionPlan plan
    +GuardDecision decision
  }
  class ExecutionReceipt {
    +ReceiptID receiptID
    +AttemptID attemptID
    +Outcome outcome
    +DispatchStatus requestStatus
    +ObservedEffectStatus effectStatus
    +string responseClass
    +string evidenceRef
  }
  class VerificationEvidence {
    +EvidenceID evidenceID
    +EvidenceVerdict verdict
    +Digest expectedDigest
    +Digest actualDigest
    +string uid
    +string resourceVersion
    +Time observedAt
  }
  class ReconciliationResult {
    +Conclusion effectObserved_currentlyAbsent_noEffectProven_unknown_conflict
    +NextAction nextAction
    +EvidenceID evidenceID
  }
  class OperationTransition {
    <<append-only>>
    +int seq
    +State from
    +State to
    +ReasonCode reason
    +int64 actorEpoch
    +Time at
  }

  RecoveryEpisode "1" *-- "0..*" Observation
  RecoveryEpisode "1" o-- "1..*" Operation
  RecoveryPolicy <|.. FixedRetryPolicy
  RecoveryPolicy <|.. TunedRulesPolicy
  RecoveryPolicy <|.. AdvisorPolicy
  RecoveryPolicy ..> RecoveryCandidate : 评价
  Observation --> RecoveryCandidate : 输入生成
  Operation "1" *-- "1..*" Effect
  Effect "1" *-- "1..*" EffectAttempt
  Effect "1" *-- "1" ActionPlan
  EffectAttempt "1" *-- "0..1" GuardDecision
  GuardDecision "1" --> "0..1" AuthorizedCommand : allow creates
  EffectAttempt "1" --> "0..*" ExecutionReceipt
  ExecutionReceipt "1" --> "0..*" VerificationEvidence
  EffectAttempt --> ReconciliationResult
  Operation "1" *-- "1..*" OperationTransition

  note for AuthorizedCommand "执行器只接受这种类型，而不是任意的ActionPlan。"
  note for GuardDecision "在发送前，PEP需要当前执行器lease/epoch和信任纪元；旧分辨率不发生突变而撤回。"
  note for EffectAttempt "Effect的重试只有在经过证明的NO_EFFECT之后才能允许。 目前的缺位需要一个新的plan/effect和Guard，而不是盲目重试。"
  note for ExecutionReceipt "Receipt捕捉到观测结果，但没有VerificationEvidence 无法证明理想状态。"
```


<a id="диаграмма-05--основной-deploy-и-независимое-свидетельство"></a>

### 图 05 - 基本部署和独立证书

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  actor O as 运算符 / CI
  participant U as DeployUseCase
  participant IA as IntentAdmission
  participant S as OperationStore
  participant AF as GuardedArtifactAcquisition
  participant KSF as KubeSessionFactory
  participant KO as ObserveSession / 端口
  participant TR as TargetResolver
  participant PB as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant E as ExecutorPEP
  participant KM as MutateOwnedSession / 端口
  participant W as IndependentWitness
  participant RC as 调试器

  O->>U: 提交 DeploymentIntent
  U->>IA: 验证语法、 论文范围、 绑定的 摘要
  IA-->>U: 承认的意向
  U->>S: acceptRevision(intentID，修订版，payloadDigest)。
  alt 与不同的摘要进行 stale 修订或同一修订
    S-->>U: 冲突/停滞
    U-->>O: 失败关闭，无外部操作的实际效果
  else 已接受或身份重播
    S-->>U: AcceptedIntent 加可选匹配的Operation
    alt 匹配的终端 Operation 存在
      U-->>O: 返回记录的结果和证据参考
    else 启动或恢复工作流程
      U->>AF: 为文物获取ArtifactAuthorization 摘要
      Note over U,AF: 任何外出获取都是在网络接触前保留自己的守护效果<br/>，参见图18
      AF-->>U: 不可更改的授权(身份、政策版本、信任纪元、证据)

      U->>KSF: 打开能力范围 观察会话
      KSF->>KSF: 快照 库贝配置并获得集群身份
      KSF-->>U: ObserveSession(标识，sessionDigest )。
      U->>KO: 准确 GET apps/v1 Deployment/ns/name
      KO-->>U: 新鲜的快照或NotFound
      U->>S: 装入先前活动的ResourceBinding 以获取精确资源
      S-->>U: 信任的装订或无装订
      U->>TR: 分类(规格，快照，priorBinding)
      alt 外国、含糊或不支持
        TR-->>U: 拒绝解决
        U->>S: 持续拒绝的理由
        U-->>O: 在突变前被拒绝
      else AbsentTarget 或 OwnedTargetSnapshot 键
        TR-->>U: 分辨率加服务器先决条件
        U->>KSF: 为相同的群集身份打开 MutateOwned 会话
        KSF-->>U: MutateOwnedSession(标识，sessionDigest )。
        U->>PB: canonicalPlan(意图，分辨率，artifactAuthorization，mutateSession )。
        PB-->>U: 不可变的ActionPlan + planDigest
        U->>G: 确定确切的计划、政策、预算、时钟和观察
        alt Guard否认或返回NoOp
          G-->>U: 拒绝或NoOp
          U->>C: persistTerminalDecision(计划、决定)
          C->>S: 原子 Operation + Effect + 终端 Attempt + 决定
          U-->>O: 无突变和预算预留
        else Guard允许
          G-->>U: 允许(planDigest，sessionDigest，trustEpoch，validUntil)。
          U->>C: 储备金(计划、决定)
          C->>S: 原子 Operation + Effect(planID) + Attempt + 预算
          S-->>C: RESERVED 尝试
          C->>E: 执行 AuthorizedCommand
          E->>E: 在自有的更新上，用外部固定的公钥重新验证具有约束力的证据签名
          E->>KM: 重新验证 lease/epoch、 信任纪元、 过期、 时钟、 能力和集群身份
          KM-->>E: 无效或不匹配
          alt 任何 PEP 重新检查失败
            E->>S: 发送前拒绝终端
            E-->>U: 拒绝/ 需要注意
          else 所有 PEP 检查通行证
            E->>S: 持续EXECUTING加可能已经给出的标记
            E->>KM: 一个有条件的创建或 SSA 请求
            Note over E,KM: 更新携带服务器强制UID和resourceVersion<br/>创建和更新是不同的操作
            alt API 明确响应
              KM-->>E: 成功、冲突或拒绝
              E->>S: 持续不可变的回执
              Note over E,S: Receipt捕捉器观察到了API响应。<br/>本身并不是效果的证明。
              E->>C: 移交独立核查
              C->>W: 挑战约束ObservationRequest，基于24的协议
              W->>S: submit_evidence(签字VerificationEvidence)
              Note over W,S: 数据库检查角色、密钥、非ce、名词和约束性，所附SQL迁移中的<br/>Ed25519不检查
              alt 驳回证据或证据不足
                S-->>C: 拒绝
                C->>S: INDETERMINATE 保留，在冲突结束时或最后期限时升级
                C-->>U: 需要注意的问题
              else 已接受的证据
                S-->>C: 存储的VerificationEvidence
                C->>C: 验证 Witness 签名于 cunatic 证据
                alt 无效或无法验证的签名
                  C->>S: 记录无效或无法核实的检查，安全事件
                  C-->>U: INDETERMINATE / ATTENTION_REQUIRED 无终结处理
                else 有效签名对齐绑定的捆绑
                  C->>S: record_evidence_signature_check(有效，捆绑的摘要)
                  C->>RC: 对照计划、所有人和上游对经签字核实的证据进行分类
                RC-->>C: 判决
                alt 裁决证明对自有对象的预期效果
                  C->>S: finalize_attempt(attempt_id，Witness，proof_ref)+ResourceBinding
                  C-->>U: 经核实的成功
                else 目前不存在、冲突或没有证据
                  C->>S: 永远不要推论仅凭GET的历史影响
                  C-->>U: 重新规划、调和或需要注意
                end
                end
              end
            else 超时 或发送标记后断开
              KM--xE: 未知的响应
              E->>S: INDETERMINATE，保持已消费的联系预算
              E-->>U: 没有再发送、Controller时间表观察或升级
            end
          end
          U-->>O: 状况、回执和证据参考
        end
      end
    end
  end
```


<a id="диаграмма-06--ownership-при-createupdate"></a>

### 图 06 - Create/Update的所有权

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant U as DeployUseCase
  participant R as TargetResolver
  participant G as GuardPDP
  participant E as ExecutorPEP
  participant K as Kubernetes API
  participant V as 验证器
  participant S as OperationStore

  Note over U,S: TARGET A′<br/>所有权在<br/>创建与更新的效果有不同的协议之前进行测试
  U->>K: 准确 GET apps/v1 Deployment/ns/name
  alt 目标缺失
    K-->>U: 404 NotFound
    U->>R: 分类为AbsentTarget
    R-->>U: MustBeAbsent
    U->>G: 核准CreatePlan(ownerID，MustBeAbsent)
    G-->>U: 允许
    U->>S: 准备金尝试+决定+预算
    U->>E: AuthorizedCreateCommand
    E->>K: 带有稳定所有者标记的 CREATE 对象
    alt 解剖时创建
      K-->>E: 201 创建的 + UID/resourceVersion
      E->>S: 持久性 API 回执
      E->>V: 核查预期资源、所有者和文物摘要
      V->>K: 新鲜的精确GET
      K-->>V: 权威性快照
      V-->>E: VerificationEvidence(队列)
      E->>S: 原子证据 + 活性 ResourceBinding 投影
    else 竞争：另一角色创建同名
      K-->>E: 409 AlreadyExists
      E->>S: 标记此尝试不会变异
      E->>K: 精确的 GET 当前对象
      K-->>E: 当前owner/UID/resourceVersion
      E->>S: 装入前置绑定和操作标记
      alt 精确的 UID/owner/operation 证据匹配可信任的存储
        E->>S: 持续的证据，需要新的plan/effect+Guard决定
      else 仅标，外国或模糊
        E->>S: DENIED / ATTENTION_REQUIRED
        Note over E,K: 没有可信绑定的<br/>CREATE 冲突所有者标记从不变成 SSA-upsert
      end
    end
  else 目标存在，属于系统
    K-->>U: 对象 + ownerID + UID + resourceVersion
    U->>S: 装入先前活动的 ResourceBinding
    S-->>U: 对相同的 cluster/resource/UID 绑定
    U->>R: 分类为OwnedTargetSnapshot
    R-->>U: MustBeOwned(ownerID, UID, resourceVersion)
    U->>G: 授权UpdatePlan(精确的变异范围)
    G-->>U: 允许
    U->>S: 准备金尝试+决定+预算
    U->>E: AuthorizedUpdateCommand
    E->>K: 条件 SSA 与 UID + resourceVersion 在请求中，仅允许字段，强制=假
    alt API 接受精确的有条件突变
      K-->>E: 成功对策
      E->>S: 持久性 API 回执
      E->>V: 验证预期效果
      V->>K: 新鲜的精确GET
      K-->>V: 权威性快照
      V-->>E: VerificationEvidence(matches/conflict)
      alt 证据匹配
        E->>S: 原子证据 + 刷新ResourceBinding
      else 不匹配
        E->>S: ATTENTION_REQUIRED，无绑定更新
      end
    else 服务器先决条件、 字段冲突、 缺少对象或错误的 UID
      K-->>E: 404 / 409 / 422
      E->>S: 回执，只有在API语义学证明的情况下，才可以更改索赔
    else 超时 或断开
      K--xE: 未知的响应
      E->>S: INDETERMINATE，在下次生效前进行调节
    end
  else 目标外国/模棱两可/集群范围
    K-->>U: 证明不支持的 快照 ownership/scope
    U->>S: 持续拒绝的理由
    Note over U,K: 0 突变请求
  end
```


<a id="диаграмма-07--неизвестный-исход-и-reconciliation"></a>

### 图 07 - 未知结果和对齐

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant ST as Controller 启动/ 选中
  participant P as PostgreSQL 私人 服务端点
  participant S as OperationStore / TrustState
  participant KS as KubeSessionFactory
  participant R as 调试器
  participant W as IndependentWitness
  participant M as EvidenceMatcher
  actor O as 运算符

  ST->>P: mTLS 连接、 验证- 完整、 证书映射的角色
  P-->>ST: 已认证的限定范围会议
  ST->>S: 检查仓库 UUID，schema/canonicalization 版本和信任状态
  alt 存储未初始化、 UUID 不匹配或紧急锁定
    S-->>ST: 关闭失败
    ST-->>O: 启动被屏蔽，需要明确的 init/runbook
  else 有效存储
    S-->>ST: 元数据 无效
    ST->>S: 锁定栅栏行，并用新的执行器 epoc 获取 租约
    S-->>ST: 当前时代，租约 过期和 当前信任 时代
    ST->>S: LoadOpenAttempts()
    S-->>ST: PROPOSED / RESERVED / EXECUTING / VERIFYING / INDETERMINATE / RECONCILING
    loop 每次开放尝试
      alt 未完成决定的PROPOSED
        ST->>S: CANCELLED，需要新的观察和Guard周期
      else RESERVED 和发送标记缺失
        ST->>S: CANCELLED / NOT_SENT
      else 发送可能已经发生
        ST->>S: 向 INDETERMINATE 过渡
        alt 权威协议证明排除效果
          ST->>S: 此 Attempt 的持续永久协议证明
          ST->>S: finalize_attempt(attempt_id，协议proof_ref)生成FAILED_NO_EFFECT
          Note over ST,S: 只有这个结果允许同一Effect中的新Attempt。
        else 需要观察
        ST->>KS: 从保存的绑定中重新打开的 ObserveSession
        KS->>KS: 生成和比较组群 指纹
        alt 组身份不匹配或无信任的时钟
          KS-->>ST: 不匹配/ 不确定
          ST->>S: ATTENTION_REQUIRED
          ST-->>O: 禁止突变和重试
        else 身份匹配( E)
          KS-->>W: 证人开庭时确认的集群身份
          ST->>S: 以非ce 和服务器侧过期 发行 ObservationRequest
          S-->>ST: 挑战(nonce，expires_at by DB clock)
          ST->>W: ObservationRequest(尝试、精确目标、非ce、上游版本)
          W->>W: 根据自己的全权证书确定为只读 GET
          W-->>S: 签名的VerificationEvidence(nonce，快照，证人密钥 id)
          alt DB 角色、 非ce、 过期或日期检查失败
            S-->>ST: 驳回的证据
            ST->>S: INDETERMINATE，如果预算或最后期限用完，则升级
            ST-->>O: 重播、陈旧或错误的证据从未完成尝试
          else 已接受的证据
          S-->>ST: 已接受的VerificationEvidence
          ST->>ST: 在终结处理 之前验证 Witness 签名
          ST->>S: record_evidence_signature_check(有效，捆绑)
          ST->>R: 签字核实的证据
          R->>M: 将接受的证据与先前装订、拥有、UID、操作标记、计划和文物摘要进行比较
          alt 已证实的预期效果
            M-->>R: APPLIED
            R->>S: 调节 回执 + finalize_attempt(attempt_id，Witness，proof_ref)
          else 当前精确读取为 NotFound
            M-->>R: CURRENTLY_ABSENT，历史结果未知
            R->>S: RECONCILED_ABSENT
            Note over R,S: 假设只有新plan/effect 后卫<br/>这不是旧Effect的重试
          else 外国所有者 / 新的UID / 矛盾的证据
            M-->>R: CONFLICT
            R->>S: ATTENTION_REQUIRED
          else 观察停滞或不足
            M-->>R: STILL_UNKNOWN
            R->>S: 保留 INDETERMINATE，允许 observation/wait，调试器对证据进行分类
          end
          end
          Note over R,S: 校对者将接受的证据，<br/>进行分类，但不自行制作。
        end
        end
      end
    end
    ST-->>O: 仅在公开尝试被分类后准备就绪
  end
```


<a id="диаграмма-08--ограниченное-действие-advisor-в-mape-k"></a>

### 图08 - Advisor在MAPE-K中的有限行动

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
sequenceDiagram
  autonumber
  participant L as ControllerLoop
  participant S as OperationStore
  participant O as 观察员
  participant C as CandidateGenerator
  participant G as GuardPDP
  participant P as RulesPolicy
  participant A as LearnedAdvisor
  participant W as Witness
  participant R as 调试器

  L->>S: 负载集、预算、核准运输
  L->>O: 请求当前意见
  O-->>L: 状态/ 新鲜度
  L->>C: 生成 ObserveAfter (delta，allowedProfile) 变体
  C-->>L: 经批准固定的运输机型候选机组
  L->>G: Advisor 呼叫前的口罩候选人
  G-->>L: 可受理的一组
  alt 空集或确定性升级条件
    L->>S: ESCALATE 或 ABORT 由 Controller 策略
  else 可接纳候选人
    alt 1名可受理候选人
      L->>L: 选择不使用模式调用
    else 几位候选人
      L->>A: 消毒状态，蒙面套装
      alt 有效候选人
        A-->>L: ObserveAfter id，分数，完全分布
      else ABSTAIN / 无/ 无效响应
        A-->>L: ABSTAIN或拒绝答复
        L->>P: 选择决定性倒计时候选人
        P-->>L: 可允许的ObserveAfter 代号
      end
    end
    L->>S: 记录设定、面具、分数、选择和倒置原因
    L->>G: 批准准确选定的观察计划
    alt 拒绝或更改状态
      G-->>L: 拒绝/ RequireReobserve
      L->>S: 无外部操作的实际效果
    else 允许
      G-->>L: AuthorizedCommand
      L->>S: 储备金联系预算和观察请求
      L->>W: 挑战约束ObservationRequest
      W->>W: 1 只读 精确观测
      W-->>S: 签署独立意见
      L->>R: 接受的、经签字核对的证据分类
      R-->>L: 状态/ 下一个确定周期
    end
  end
```


<a id="диаграмма-09--автомат-состояний-effectattempt"></a>

### 图表 09 - 国家自动 EffectAttempt

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"}}}%%
stateDiagram-v2
  direction LR
  [*] --> Proposed

  Proposed --> Denied: GuardDeny / 持续原因，无效果
  Proposed --> NoOp: GuardNoOp / 持久性决定
  Proposed --> Reserved: GuardAllow [所有变数]/原子储备尝试+预算

  Reserved --> Cancelled: CancelBeforeDispatch [发送=not_committed]
  Reserved --> Executing: Dispatch [决定有效 I/O 前的当前 QQQ时钟信任 QQ群匹配 / 持续 可能存在 - 已发送标记

  Executing --> Verifying: DefinitiveResponse
  Executing --> FailedNoEffect: DefinitiveRejection [protocol 证明无效]
  Executing --> Indeterminate: 超时 QQ 断开CrashAfterDispatch

  Verifying --> Succeeded: EvidenceMatches [观察到效
  Verifying --> FailedNoEffect: ProtocolNoEffectProof
  Verifying --> ReconciledAbsent: CurrentAbsenceObserved[历史结果未知]
  Verifying --> Indeterminate: EvidenceStale | EvidenceUnavailable

  Indeterminate --> Reconciling: FreshReadPossible
  Indeterminate --> Indeterminate: 观察或等待[无发送]
  Reconciling --> Succeeded: EffectProven
  Reconciling --> FailedNoEffect: AuthoritativeNoEffectProof
  Reconciling --> ReconciledAbsent: CurrentAbsenceObserved[历史结果未知]
  Reconciling --> Indeterminate: StillUnknown [在最后期限之前]
  Reconciling --> AttentionRequired: IdentityMismatch | ForeignOwner | UIDConflict | ClockUncertain | DeadlineExceeded

  Denied --> [*]
  NoOp --> [*]
  Cancelled --> [*]
  Succeeded --> [*]
  FailedNoEffect --> [*]
  ReconciledAbsent --> [*]
  AttentionRequired --> [*]

  note right of FailedNoEffect
    Только authoritative NO_EFFECT
    разрешает новый Attempt того же Effect.
  end note
  note right of ReconciledAbsent
    Текущая цель отсутствует, но исторический effect неизвестен.
    Разрешён только новый Plan и Effect после Guard.
  end note
  note right of Indeterminate
    Blind retry запрещён.
    Допустимы только Observe / Wait / Reconcile.
  end note
  note left of Proposed
    Guard — stateless PDP.
    Это FSM EffectAttempt,
    управляемый решениями Guard.
  end note
```


<a id="диаграмма-10--последовательность-действий-deploy"></a>

### 图10 - 部署的行动顺序

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TD
  start([Start]) --> validate[Validate and accept exact intent revision]
  validate --> store{Store UUID, schema<br/>and clock trusted?}
  store -- no --> blocked[Fail closed / operator attention] --> finish([End])
  store -- yes --> session[Capture kubeconfig snapshot, derive cluster identity<br/>and open Observe capability session]
  session --> identity{Expected identity matches?}
  identity -- no --> blocked
  identity -- yes --> artifact[Obtain VerifiedArtifactEvidence<br/>through guarded acquisition subflow]
  artifact --> preread[Exact pre-read target]
  preread --> target{Target classification}
  target -- Foreign / Ambiguous / Unsupported --> scopedeny[Persist target rejection, zero mutation] --> finish
  target -- Absent --> createplan[CreatePlan + MustBeAbsent]
  target -- OwnedTargetSnapshot --> updateplan[UpdatePlan + prior binding + MustBeOwned UID/RV/owner]
  createplan & updateplan --> mutatesession[Open separate MutateOwned session for same cluster identity]
  mutatesession --> plan[Canonical ActionPlan + plan/session digest]
  plan --> guard{Guard allows exact plan?}
  guard -- no --> guarddeny[Atomic terminal Attempt + GuardDecision<br/>without budget reservation] --> finish
  guard -- reconcile --> reconcile[Read-only reconciliation] --> verifyclass{Evidence conclusion}
  guard -- yes --> reserve[Atomic: operation/effect/attempt/decision/budgets]
  reserve --> pep{PEP rechecks epoch, expiry,<br/>clock, capability and cluster identity}
  pep -- fail --> noeffect[Terminal without effect] --> finish
  pep -- pass --> marker[Persist EXECUTING + may-have-been-sent marker]
  marker --> execute[Execute one conditional Create or SSA effect<br/>with server-enforced UID/resourceVersion for update]
  execute --> response{Response class}
  response -- rejection that proves no effect --> noeffect
  response -- timeout / disconnect --> indeterminate[Persist INDETERMINATE] --> reconcile
  response -- definitive response --> verify[Fresh exact verification read]
  verify --> verifyclass
  verifyclass -- desired effect proven --> success[Atomic receipt + evidence + ResourceBinding + SUCCEEDED] --> finish
  verifyclass -- authoritative no-effect proof --> failed[FAILED_NO_EFFECT<br/>same-Effect retry may be proposed] --> finish
  verifyclass -- currently absent only --> absent[RECONCILED_ABSENT<br/>historical outcome unknown, new plan/effect required] --> finish
  verifyclass -- conflict --> blocked
  verifyclass -- unavailable / stale --> indeterminate

  classDef safe fill:#dff3e7,stroke:#29734a,color:#163b28;
  classDef decision fill:#fff2c7,stroke:#8f7118,color:#3c300b;
  classDef danger fill:#ffe0e0,stroke:#9b2c2c,color:#471414;
  classDef target fill:#dceeff,stroke:#245b85,color:#14212b;
  class validate,session,artifact,preread,mutatesession,plan,reserve,marker,execute,verify,reconcile target;
  class store,identity,target,guard,pep,response,verifyclass decision;
  class blocked,scopedeny,guarddeny,indeterminate danger;
  class success,failed,noeffect,absent safe;
```


<a id="диаграмма-11--физическое-развёртывание-и-отдельные-credentials"></a>

### 图11 - 实际部署和个人全权证书

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  subgraph workstation["节点：操作工作站"]
    cli["文物：CLI"]
  end

  subgraph ci["节点：CI 服务器"]
    jenkins["工艺品：Jenkins工作/产生的管道"]
  end

  subgraph management["安全区：Controller运行时间"]
    subgraph pod["过程：管道控制器——DB作用 pipeline_controller"]
      controller["ControllerLoop + UseCases"]
      core["GuardPDP + 规划器 + FSM"]
      reconciler["校对者 - 分类接受的证据"]
      controller --> core
      controller --> reconciler
    end

    subgraph execpod["工艺：管道-执行器——DB作用 pipeline_executor"]
      executor["ExecutorPEP + 适配器 <br/> MutateOwned 认证 <br/> 在基于约束的突变前重新验证 Witness 签名"]
    end

    subgraph bootbox["任务：靴子——只明确"]
      bootstrap["单独的RBAC/能力"]
    end

    tor["执行环境：Tor网关 <br/> 需要最小的第二个传输配置"]:::thesis
  end

  subgraph witnesszone["单独的 Witness 运行时间 / 证书"]
    subgraph witnesspod["过程：管道证人- DB 角色 pipeline_witness"]
      witness["WitnessService <br/> 拥有的私钥 <br/> 只读 集群证书 <br/> 仅享有submit_evidence的权利。"]
    end
  end

  subgraph advisorzone["未信任的 Advisor 运行时间—— 无证书"]
    subgraph mlbox["进程：学到的Advisor——论文产出"]
      ml["没有ServiceAccount <br/> 没有 kubeconfig <br/> 没有 DB 角色 <br/> 消毒特性和只设置了面具的候选人"]:::thesis
    end
  end

  subgraph dbzone["安全区：PostgreSQL业务商店——隔离"]
    db[("PostgreSQL <br/> v1：已报告运行 18.6 <br/> store_uuid · lease/epoch · trust_epoch")]
    volume[("加密数据量")]
    wal[("加密 WAL 归档 + PITR 备份")]
    db --- volume
    db --> wal
  end

  worm[("仅独立的附件 / WORM 证据槽")]

  subgraph target["节点：管理中的Kubernetes集群——身份被固定"]
    api["Kubernetes API 服务器"]
    ns["命名空间：目标"]
    deploy["文物：确切拥有的Deployment /container"]
    api --> ns --> deploy
  end

  witnessBundle["在PostgreSQL 外加签了 Witness 信任捆绑 <br/> 绑定"]
  registry["节点：OCI 登记 <br/> 文物@ 摘要"]
  trust["节点：人工信任服务"]

  cli -->|意图/状态| controller
  jenkins -->|同一应用程序 API| controller
  controller <-->|私有 服务端点 → mTLS 验证- 完整 <br/> 独立证书映射的角色| db
  db -->|散列审计导出| worm
  core -. 已消毒的请求 .-> ml
  core -->|AuthorizedCommand| executor
  controller -->|挑战约束ObservationRequest| witness
  witness -->|只读证书| api
  witness -->|通过submit_evidence签名的证据| db
  executor -->|观察全权证书| api
  executor -->|MutateOwned证书| api
  executor -->|回执 和仅发送标记| db
  bootstrap -->|脚印证书| api
  executor -->|直接或明确选择的Tor| registry
  controller -->|授权 / 签名验证| trust
  witnessBundle -->|核查和记录| controller
  witnessBundle -->|独立使用现场检查| executor
  witnessBundle -. 摘要 绑定 .-> db
  executor -. 明确选择的 SOCKS .-> tor -.-> registry

  note["Deployment 约束<br/>DB 没有公开 IP/Ingress • 默认Denis admin/backup 路径<br/>控制器复制1 在论文简介中 DB lease/epoch 行锁<br/><b>THESIS 配置文件：</b> 过程可以在一个单一的节点上工作.<br/>在这种情况下，角色的划分可以防止错误。SQL 一个账户被泄露了<br/>不过 <b>它并不构成独立的信任领域。</b><br/><b>保证：</b> a。根据说明的假设，一名现任协调员到现有储存库；<br/><b>而不是：仅此而已</b> Kubernetes API 栅栏或一模一样 外部操作的实际效果"]:::note
  management --- note

  classDef future fill:#eeeeee,stroke:#888,color:#333,stroke-dasharray: 5 5;
  classDef optional fill:#eee7ff,stroke:#6c4aa0,color:#2a1640,stroke-dasharray: 5 4;
  classDef note fill:#fff8dc,stroke:#9a7a1f,color:#382e0d;
  style management fill:#e8f2ff,stroke:#245b85,stroke-width:2px
  style dbzone fill:#fff8dc,stroke:#9a7a1f,stroke-width:2px
  style target fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  classDef thesis fill:#dff3e7,stroke:#29734a,color:#163b28;
  style witnesszone fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
  style advisorzone fill:#eeeeee,stroke:#888,stroke-dasharray: 5 5
```


<a id="диаграмма-12--ядро-данных"></a>

### 图 12 - 数据核心

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    INTEGER marker_version
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retired_at
  }
  STORE_METADATA {
    BOOLEAN singleton_id PK
    UUID store_uuid UK
    UUID owner_instance_id FK
    INTEGER schema_version
    TEXT canonicalization_version
    TIMESTAMPTZ initialized_at
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
    TEXT holder_id
    TIMESTAMPTZ acquired_at
    TIMESTAMPTZ lease_expires_at
    TIMESTAMPTZ released_at
    TEXT state
  }
  EXECUTOR_FENCE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    TIMESTAMPTZ updated_at
  }
  CONTROLLER_RUNS {
    UUID run_id PK
    UUID owner_instance_id FK
    BIGINT executor_epoch FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ ended_at
    TEXT state
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_scheme
    TEXT identity_digest
    TEXT endpoint_digest
    TEXT ca_or_spki_digest
    TEXT kube_system_uid
    TIMESTAMPTZ first_seen_at
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
    UUID run_id FK
    UUID cluster_identity_id FK
    TEXT kubeconfig_digest
    TEXT context_label
    TEXT capability
    TEXT credential_ref
    TEXT session_digest UK
    TIMESTAMPTZ captured_at
    TIMESTAMPTZ valid_until
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
    BIGINT previous_epoch FK
    TEXT policy_digest
    TEXT cause
    TIMESTAMPTZ created_at
  }
  TRUST_STATE {
    BOOLEAN singleton_id PK
    BIGINT current_epoch FK
    BOOLEAN emergency_lockdown
    TIMESTAMPTZ updated_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    TEXT artifact_digest
    UUID trust_policy_id
    BIGINT trust_policy_version
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
    TEXT authorization_digest UK
  }
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
    TEXT intent_stream_key
    UUID owner_instance_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT workload_api_group
    TEXT workload_resource
    TEXT workload_name
    TEXT container_name
    TEXT payload_digest
    TEXT artifact_digest
    UUID artifact_authorization_id FK
    TEXT guard_policy_digest
    TIMESTAMPTZ accepted_at
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID cluster_identity_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TEXT strategy
    TEXT canonicalization_version
    TEXT plan_digest
    TEXT inventory_digest
    TIMESTAMPTZ created_at
  }
  PLAN_RESOURCES {
    UUID plan_id PK,FK
    INTEGER ordinal PK
    UUID resource_id FK
    TEXT intended_effect
    TEXT manifest_digest
    UUID requested_owner_id FK
    TEXT field_manager
    TEXT preflight_status
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT mutation_scope_digest
  }

  OWNER_INSTANCES ||--o| STORE_METADATA : "识别"
  OWNER_INSTANCES ||--o{ CONTROLLER_RUNS : "开始"
  EXECUTOR_EPOCHS ||--o{ CONTROLLER_RUNS : "围栏"
  EXECUTOR_EPOCHS ||--o| EXECUTOR_FENCE : "当前"
  CONTROLLER_RUNS ||--o{ KUBE_SESSIONS : "抓获"
  CLUSTER_IDENTITIES ||--o{ KUBE_SESSIONS : "核实"
  TRUST_EPOCHS ||--o| TRUST_STATE : "当前"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "authorizes_at"
  OWNER_INSTANCES ||--o{ ACCEPTED_INTENTS : "接受"
  CLUSTER_IDENTITIES ||--o{ ACCEPTED_INTENTS : "目标"
  ARTIFACT_AUTHORIZATIONS ||--o{ ACCEPTED_INTENTS : "authorizes_artifact"
  CLUSTER_IDENTITIES ||--o{ RESOURCE_IDENTITIES : "包含"
  ACCEPTED_INTENTS ||--o{ DEPLOYMENT_PLANS : "exact_revision"
  KUBE_SESSIONS ||--o{ DEPLOYMENT_PLANS : "binds_session"
  DEPLOYMENT_PLANS ||--o{ PLAN_RESOURCES : "库存"
  RESOURCE_IDENTITIES ||--o{ PLAN_RESOURCES : "地址"
  OWNER_INSTANCES ||--o{ PLAN_RESOURCES : "requested_owner"
```


<a id="диаграмма-13--данные-эксперимента"></a>

### 图表13 - 实验数据

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    TEXT observation_digest UK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    TEXT action_digest
    TEXT decision_digest UK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  EXPERIMENT_MANIFESTS {
    UUID experiment_manifest_id PK
    UUID episode_id FK,UK
    TEXT controller_build_digest
    TEXT policy_assignment_digest
    TEXT fault_scenario_digest
    TEXT environment_digest
    TEXT kubernetes_version
    TEXT cohort_id
    UUID evidence_id FK
    TIMESTAMPTZ created_at
  }
  PLANNER_DECISIONS {
    UUID planner_decision_id PK
    UUID episode_id FK
    UUID observation_id FK
    BIGINT decision_no
    TEXT requested_planner_kind
    TEXT effective_planner_kind
    TEXT fallback_reason
    TEXT planner_digest
    TEXT feature_extractor_digest
    TEXT feature_vector_digest
    TEXT candidate_generator_digest
    TEXT behavior_policy_digest
    BIGINT random_seed
    TEXT rng_algorithm
    BIGINT rng_counter
    TIMESTAMPTZ decided_at
  }
  PLANNER_CANDIDATES {
    UUID planner_decision_id PK,FK
    UUID candidate_id PK
    INTEGER ordinal
    TEXT action
    TEXT action_digest
    TEXT route
    BOOLEAN is_masked
    TEXT mask_policy_digest
    TEXT mask_reason
    UUID mask_evidence_id FK
    INTEGER behavior_probability_ppm
    INTEGER expected_success_ppm
    BIGINT expected_cost_microunits
    BIGINT score_microunits
  }
  PLANNER_CHOICES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    TEXT candidate_set_digest
    INTEGER candidate_count
    TEXT probability_semantics
    TEXT choice_reason
    TIMESTAMPTZ chosen_at
  }
  GUARD_PLANNER_BINDINGS {
    UUID guard_decision_id PK,FK
    UUID planner_decision_id FK,UK
    UUID candidate_id FK
    TIMESTAMPTZ bound_at
  }
  PLANNER_OUTCOMES {
    UUID planner_decision_id PK,FK
    UUID candidate_id FK
    UUID operation_id FK,UK
    TEXT terminal_outcome
    BOOLEAN success
    BIGINT latency_ms
    BIGINT observed_cost_microunits
    BIGINT contacts_count
    BIGINT leakage_units
    TEXT reward_schema_version
    BIGINT reward_microunits
    BIGINT horizon_ms
    BOOLEAN is_censored
    UUID evidence_id FK
    TIMESTAMPTZ recorded_at
  }

  RECOVERY_EPISODES ||--o| EXPERIMENT_MANIFESTS : "fixes_experiment"
  EVIDENCE_OBJECTS ||--o{ EXPERIMENT_MANIFESTS : "manifest_payload"
  RECOVERY_EPISODES ||--o{ OBSERVATIONS : "知识"
  RECOVERY_EPISODES ||--o{ PLANNER_DECISIONS : "decision_points"
  OBSERVATIONS ||--o{ PLANNER_DECISIONS : "exact_input"
  PLANNER_DECISIONS ||--o{ PLANNER_CANDIDATES : "full_distribution"
  EVIDENCE_OBJECTS o|--o{ PLANNER_CANDIDATES : "mask_evidence"
  PLANNER_DECISIONS ||--o| PLANNER_CHOICES : "finalizes_once"
  PLANNER_CANDIDATES ||--o| PLANNER_CHOICES : "chosen_candidate"
  GUARD_DECISIONS ||--o| GUARD_PLANNER_BINDINGS : "final_check"
  PLANNER_CHOICES ||--o| GUARD_PLANNER_BINDINGS : "binds_exact_choice"
  PLANNER_CHOICES ||--o| PLANNER_OUTCOMES : "observed_result"
  OPERATIONS ||--o| PLANNER_OUTCOMES : "执行"
  EVIDENCE_OBJECTS ||--o{ PLANNER_OUTCOMES : "outcome_evidence"
```


<a id="диаграмма-14--write-ahead-граница"></a>

### 图表 14 - 写- 头边框

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as OperationCoordinator
  participant W as PostgreSQL 交易
  participant F as 执行栅栏
  participant O as operations/effects
  participant A as effect_attempts
  participant G as guard_decisions
  participant B as 预算
  participant E as ExecutorPEP
  participant R as 时钟/ 会话/ 先决条件端口
  participant X as 外部 API

  C->>W: 开始交易并锁定 aggregate/fence 行 FOR UPDATE
  W->>F: 维护当前执行器 lease/epoch 和 信任纪元
  F-->>W: 当前/冲突
  W->>O: 由(idempotency_version，idempotency_key)检索。
  alt 现有操作 + 相同的request_digest
    O-->>W: 返回已有操作，无新效果
    W-->>C: COMMIT 专有结果
  else 已存在的密钥 + 不同的request_digest
    O-->>W: IdempotencyConflict
    W-->>C: ROLLBACK，关闭失败
  else 新逻辑请求
    W->>O: 插入操作+与精确计划相联系的规范效应
    W->>A: 主张未解决的尝试，插入 PROPOSED 尝试
    W->>G: 插入不可变的GuardDecision，以精确的摘要
    W->>B: 有条件地保留所有预算层面
    alt 任何预算或时代检查失败
      B-->>W: constraint/conflict
      W-->>C: ROLLBACK，无外部操作的实际效果
    else 所有支票通行证
      W->>A: PROPOSED + RESERVED 过渡
      W->>O: PROPOSED → ACTIVE 过渡操作
      W-->>C: COMMIT
      C->>E: 准备AuthorizedCommand
      E->>R: 重新验证时钟、 裁定过期、 容量、<br/>群集身份和精确的服务器先决条件
      alt PEP 输入已更改
        R-->>E: 不匹配/ 过期/ 不确定
        E->>W: 发送前拒绝终端
      else 所有 PEP 检查通行证
        R-->>E: 无效
        E->>W: 开始交易并锁定 attempt/fence 行 FOR UPDATE
        W->>F: 重新检查 lease/epoch + 当前信任 时代
        W->>A: RESERVED → EXECUTING,<br/>dispatch_status=may_have_been_sent
        W-->>E: COMMIT 保守调度标记
        E->>X: 外部请求仅在双方都承诺之后
        alt 外部请求前的崩溃
          Note over E,X: Store说可能已经发送<br/>结果保守的INDETERMINATE
        else 收到的答复
          X-->>E: 回应
          E->>W: 回执 + VERIFYING/terminal 过渡
        else timeout/disconnect
          E->>W: INDETERMINATE，预算仍为consumed/reserved
        end
      end
    end
  end
```


<a id="диаграмма-15--трассируемость-h1h2"></a>

### 图15 - 可追踪性H1/H2

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart LR
  h1["H1：在有选择的失败中，守备政策保护<br/>安全性变化者"]:::hyp
  h2["H2：学习的观察政策改进了在H<br/>(小学)，time/cost/contacts是中学的成功"]:::hyp

  subgraph mechanisms["结构机制"]
    owner["先前信任的绑定 + 新鲜预读 <br/> 有条件的 create/update 拆分"]
    cluster["Pinned 集群身份 <br/> 在突变前重新验证"]
    guard["GuardPDP + 型号为<br/> AuthorizedCommand"]
    fsm["EffectAttempt FSM <br/> 当前缺位 QX 历史无影响"]
    store["写头日记 <br/> store_uuid + 时代"]
    budget["持续attempt/cost/contact预算"]
    planner["固定/随机/调制规则/学习顾问<br/> 相同的Guard和蒙面候选人套装"]
    witness["独立见证方<br/>ExecutorCannotAttestOwnEffect"]
    challenge["挑战性证据 <br/> 非ce + 服务器端过期"]
  end

  subgraph evidence["Evidence和测试"]
    tOwn["Ownership/race测试 <br/> 外国工作量不变"]
    tID["集群替代测试"]
    tCrash["崩溃窗口+调节测试"]
    tBudget["同时期预算预留测试"]
    model["TLA + NoBlindRedispatch <br/> 在Advisor的任意行为中"]
    mutant["变异型体，变异变弱：<br/> TLC必须找到反例"]
    tWitness["SQL 元数据测试 11/11 + 22/22在12.09 快照上；<br/> Go Ed25519载体 + 伪造检查 PEP测试待验。"]
    tPEP["I31：在使用现场验证 撤销 隔离 <br/> 旋转块突变 + 验证离线检查(Go待查)。"]
    experiment["Paired 情景 预注册地平线H，<br/>集 = 独立单位，种子+烧伤"]
    metrics["PRIMARY：H级成功 <br/> SECONDARY：故障时间 成本 联系人 空闲时间"]
  end

  h1 --> owner & cluster & guard & fsm & store & budget & witness & challenge
  h2 --> planner & budget & store
  owner --> tOwn
  cluster --> tID
  fsm & store --> tCrash
  budget --> tBudget
  guard & fsm --> model --> mutant
  witness & challenge --> tWitness --> tPEP
  planner & store --> experiment --> metrics

  inv["变量：I01-I22 · I23 调用者无法声明终端结果<br/>I24 独家管理 I28 执行者不能授权或证明它本身的效果<br/>I29 由挑战窗口而不是由介绍时钟显示新鲜度<br/>I30 安全性不受影响 Advisor 行为<br/>I31 在使用地点签署的证据<br/>NoBlindRedispatch · EvidenceRequiredForSuccess"]:::inv
  h1 --> inv
  inv --> owner & guard & fsm & witness & challenge & planner
  h1 --> claim1["Claim来自陈述的假设 + 不一致的论证和模型检查 <br/> 零观察到的违反是经验支持，而不是证明；<br/>在TLA +，DDL和Go之间的改进是通过可追溯性断言的，没有证明"]:::result
  h2 --> claim2["Claim 从测量效果大小 + CI；<br/> 负结果仍然有效"]:::result
  metrics --> claim2
  tOwn & tID & tCrash & tBudget & model & mutant & tWitness --> claim1

  classDef hyp fill:#e8ddff,stroke:#6844a3,color:#24143b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  classDef inv fill:#fff8dc,stroke:#9a7a1f,color:#382e0d,stroke-width:2px;
```


<a id="диаграмма-16--execution-и-audit-er"></a>

### 图16 - 执行和审计ER

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  DEPLOYMENT_PLANS {
    UUID plan_id PK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
  }
  EXECUTOR_EPOCHS {
    BIGINT epoch PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OBSERVATIONS {
    UUID observation_id PK
  }
  GUARD_POLICY_ARTIFACTS {
    UUID policy_id PK
    TEXT policy_digest UK
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT schema_version
    TEXT content_digest
  }
  TRUST_EPOCHS {
    BIGINT trust_epoch PK
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
    TIMESTAMPTZ valid_until
  }
  OPERATIONS {
    UUID operation_id PK
    TEXT idempotency_version
    TEXT idempotency_key
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    UUID episode_id FK
    TEXT action
    TEXT request_digest
    TEXT desired_effect_digest
    TEXT state
    BIGINT created_epoch FK
  }
  OPERATION_TRANSITIONS {
    UUID operation_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
    UUID evidence_id FK
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    UUID plan_id FK
    INTEGER effect_no
    TEXT effect_type
    UUID resource_id FK
    TEXT fingerprint_version
    TEXT effect_fingerprint
    TEXT expected_binding_digest
    TEXT expected_uid
    TEXT expected_resource_version
    TEXT state
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    INTEGER attempt_no
    BIGINT executor_epoch FK
    TEXT state
    TEXT dispatch_status
    TEXT observed_effect_status
  }
  ATTEMPT_TRANSITIONS {
    UUID attempt_id PK,FK
    BIGINT seq PK
    TEXT from_state
    TEXT to_state
    TEXT event_code
    TEXT reason_code
    BIGINT actor_epoch FK
  }
  GUARD_DECISIONS {
    UUID guard_decision_id PK
    UUID attempt_id FK,UK
    UUID observation_id FK
    UUID policy_id FK
    BIGINT trust_epoch FK
    UUID artifact_authorization_id FK
    TEXT decision
    TEXT plan_digest
    TEXT action_digest
    TEXT session_digest
    TEXT target_precondition_digest
    TEXT decision_digest UK
    BIGINT executor_epoch FK
    TIMESTAMPTZ valid_until
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    INTEGER ordinal
    TEXT receipt_kind
    TEXT outcome
    TEXT observed_effect_status
    TEXT target_uid
    TEXT target_resource_version
    TEXT schema_version
    TEXT envelope_digest
    UUID evidence_id FK
  }

  ACCEPTED_INTENTS ||--o{ OPERATIONS : "exact_revision"
  KUBE_SESSIONS ||--o{ OPERATIONS : "范围"
  RECOVERY_EPISODES ||--o{ OPERATIONS : "组"
  EXECUTOR_EPOCHS ||--o{ OPERATIONS : "创建"
  OPERATIONS ||--o{ OPERATION_TRANSITIONS : "历史"
  EXECUTOR_EPOCHS ||--o{ OPERATION_TRANSITIONS : "记录"
  EVIDENCE_OBJECTS o|--o{ OPERATION_TRANSITIONS : "支持"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  DEPLOYMENT_PLANS ||--o{ EFFECTS : "exact_plan"
  RESOURCE_IDENTITIES ||--o{ EFFECTS : "目标"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "retries_as_attempts"
  EXECUTOR_EPOCHS ||--o{ EFFECT_ATTEMPTS : "发送数"
  EFFECT_ATTEMPTS ||--o{ ATTEMPT_TRANSITIONS : "历史"
  EXECUTOR_EPOCHS ||--o{ ATTEMPT_TRANSITIONS : "记录"
  EFFECT_ATTEMPTS ||--o| GUARD_DECISIONS : "requires_before_reserve"
  OBSERVATIONS ||--o{ GUARD_DECISIONS : "exact_input"
  GUARD_POLICY_ARTIFACTS ||--o{ GUARD_DECISIONS : "evaluates_with"
  TRUST_EPOCHS ||--o{ ARTIFACT_AUTHORIZATIONS : "范围"
  TRUST_EPOCHS ||--o{ GUARD_DECISIONS : "rechecked_before_dispatch"
  ARTIFACT_AUTHORIZATIONS o|--o{ GUARD_DECISIONS : "authorizes_artifact"
  EXECUTOR_EPOCHS ||--o{ GUARD_DECISIONS : "围栏"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "意见"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "有效载荷"
```


<a id="диаграмма-17--recovery-и-evidence-er"></a>

### 图 17 - 回收和证据 ER

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  ACCEPTED_INTENTS {
    UUID intent_id PK
    BIGINT revision PK
  }
  KUBE_SESSIONS {
    UUID kube_session_id PK
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
  }
  OPERATIONS {
    UUID operation_id PK
    UUID episode_id FK
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
  }
  EFFECT_RECEIPTS {
    UUID receipt_id PK
    UUID attempt_id FK
    UUID evidence_id FK
  }
  RECOVERY_EPISODES {
    UUID episode_id PK
    UUID intent_id FK
    BIGINT intent_revision FK
    UUID kube_session_id FK
    TIMESTAMPTZ started_at
    TIMESTAMPTZ deadline_at
    TIMESTAMPTZ ended_at
    TEXT state
    BIGINT random_seed
  }
  EVIDENCE_OBJECTS {
    UUID evidence_id PK
    TEXT evidence_kind
    TEXT schema_version
    TEXT content_digest
    TEXT storage_ref
    TIMESTAMPTZ created_at
    TIMESTAMPTZ retain_until
  }
  OBSERVATIONS {
    UUID observation_id PK
    UUID episode_id FK
    UUID kube_session_id FK
    UUID resource_id FK
    BIGINT sequence_no
    TEXT observation_digest UK
    TEXT freshness
    TEXT target_health
    TEXT clock_status
    UUID evidence_id FK
    TIMESTAMPTZ observed_at
    TIMESTAMPTZ stale_after
  }
  BUDGET_ACCOUNTS {
    UUID budget_id PK
    UUID episode_id FK
    TEXT budget_kind
    BIGINT limit_value
    BIGINT reserved_value
    BIGINT consumed_value
    BIGINT version
  }
  BUDGET_RESERVATIONS {
    UUID budget_reservation_id PK
    UUID budget_id FK
    UUID attempt_id FK
    BIGINT amount
    TEXT state
    TIMESTAMPTZ reserved_at
    TIMESTAMPTZ finalized_at
  }
  COOLDOWNS {
    UUID episode_id PK,FK
    TEXT action_key PK
    TIMESTAMPTZ until_at
    UUID set_by_attempt_id FK
    TEXT policy_digest
  }
  WITNESS_KEYS {
    UUID witness_key_id PK
    TEXT public_material_digest UK
    TEXT status
    BIGINT trust_epoch FK
    TIMESTAMPTZ not_before
    TIMESTAMPTZ not_after
  }
  OBSERVATION_REQUESTS {
    UUID observation_request_id PK
    UUID attempt_id FK
    UUID resource_id FK
    TEXT nonce UK
    TEXT observation_profile
    TEXT predicate_version
    BIGINT trust_epoch FK
    BIGINT continuity_epoch
    TIMESTAMPTZ issued_at
    TIMESTAMPTZ expires_at
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID operation_id FK
    UUID receipt_id FK
    UUID resource_id FK
    UUID artifact_authorization_id FK
    UUID observation_request_id FK
    UUID witness_key_id FK
    TEXT nonce
    TEXT witness_signature_digest UK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT verdict
    TEXT predicate_version
    TEXT expected_digest
    TEXT actual_digest
    TEXT target_uid
    TEXT target_resource_version
    UUID evidence_id FK
    TIMESTAMPTZ witness_observed_at
    TIMESTAMPTZ received_at
  }
  EVIDENCE_SIGNATURE_CHECKS {
    UUID verification_id PK
    UUID witness_key_id FK
    TEXT checked_content_digest
    TEXT checked_key_material_digest
    TEXT result
    TEXT canonicalization_version
    TEXT trust_bundle_digest
    BIGINT trust_epoch FK
    TIMESTAMPTZ checked_at
  }
  ARTIFACT_AUTHORIZATIONS {
    UUID artifact_authorization_id PK
    BIGINT trust_epoch FK
    TEXT verdict
  }
  RESOURCE_BINDINGS {
    UUID binding_id PK
    UUID resource_id FK
    UUID owner_instance_id FK
    UUID artifact_authorization_id FK
    TEXT uid
    TEXT resource_version
    BIGINT generation
    TEXT container_name
    TEXT owner_marker
    TEXT field_manager
    TEXT binding_digest UK
    UUID established_by_operation FK
    UUID last_verification_id FK
    TEXT state
  }

  ACCEPTED_INTENTS ||--o{ RECOVERY_EPISODES : "exact_revision"
  KUBE_SESSIONS ||--o{ RECOVERY_EPISODES : "范围"
  RECOVERY_EPISODES o|--o{ OPERATIONS : "组"
  RECOVERY_EPISODES o|--o{ OBSERVATIONS : "知识"
  KUBE_SESSIONS ||--o{ OBSERVATIONS : "抓获"
  RESOURCE_IDENTITIES o|--o{ OBSERVATIONS : "描述"
  EVIDENCE_OBJECTS o|--o{ OBSERVATIONS : "有效载荷"
  RECOVERY_EPISODES ||--o{ BUDGET_ACCOUNTS : "限制"
  BUDGET_ACCOUNTS ||--o{ BUDGET_RESERVATIONS : "分类账"
  EFFECT_ATTEMPTS ||--o{ BUDGET_RESERVATIONS : "消耗量"
  RECOVERY_EPISODES ||--o{ COOLDOWNS : "持续"
  EFFECT_ATTEMPTS ||--o{ COOLDOWNS : "套装"
  EFFECT_ATTEMPTS ||--o{ EFFECT_RECEIPTS : "产量"
  EVIDENCE_OBJECTS o|--o{ EFFECT_RECEIPTS : "有效载荷"
  OPERATIONS ||--o{ VERIFICATION_EVIDENCE : "证明"
  EFFECT_RECEIPTS o|--o{ VERIFICATION_EVIDENCE : "来源"
  RESOURCE_IDENTITIES o|--o{ VERIFICATION_EVIDENCE : "核实"
  EVIDENCE_OBJECTS ||--o{ VERIFICATION_EVIDENCE : "durable_proof"
  ARTIFACT_AUTHORIZATIONS ||--o{ VERIFICATION_EVIDENCE : "授权"
  EFFECT_ATTEMPTS ||--o{ OBSERVATION_REQUESTS : "挑战"
  RESOURCE_IDENTITIES ||--o{ OBSERVATION_REQUESTS : "目标"
  OBSERVATION_REQUESTS ||--|| VERIFICATION_EVIDENCE : "answered_once"
  WITNESS_KEYS ||--o{ VERIFICATION_EVIDENCE : "标志"
  VERIFICATION_EVIDENCE ||--o| EVIDENCE_SIGNATURE_CHECKS : "checked_once"
  WITNESS_KEYS ||--o{ EVIDENCE_SIGNATURE_CHECKS : "checked_key"
  RESOURCE_IDENTITIES ||--o{ RESOURCE_BINDINGS : "current_projection"
  OWNER_INSTANCES ||--o{ RESOURCE_BINDINGS : "拥有"
  ARTIFACT_AUTHORIZATIONS ||--o{ RESOURCE_BINDINGS : "authorizes_artifact"
  OPERATIONS ||--o{ RESOURCE_BINDINGS : "设立"
  VERIFICATION_EVIDENCE ||--o{ RESOURCE_BINDINGS : "last_proof"
```


<a id="диаграмма-18--guarded-artifact-acquisition"></a>

### 图 18 - 受保护的文物购置

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant D as DeployUseCase
  participant A as ArtifactAcquisitionUseCase
  participant O as 观察员
  participant P as PlanBuilder
  participant G as GuardPDP
  participant C as OperationCoordinator
  participant S as OperationStore
  participant E as ExecutorPEP
  participant T as TransportPort
  participant R as OCI 书记官处/信托处
  participant V as ArtifactVerifier

  D->>A: 为仓库获取证据@ 摘要
  A->>O: 观察路径、时钟、预算和缓存证据
  O-->>A: 新鲜观察
  A->>P: 一个 endpoint/route 构建 ArtifactFetchPlan
  P-->>A: Canonical Plan，actionDigest和联系预算三角洲
  A->>G: 决定精确的获取计划
  alt 拒绝或NoOp
    G-->>A: 终审决定
    A->>C: recordTerminalDecision
    C->>S: 原子 Operation + Effect + 终端 Attempt + 决定
    A-->>D: 拒绝或仅保存的证据
  else 允许
    G-->>A: 允许使用 session/route/expiry 摘要
    A->>C: 保留确切效果
    C->>S: 原子 Operation + artifact_fetch Effect + Attempt +预算+决定
    S-->>C: RESERVED
    C->>E: AuthorizedCommand
    E->>E: 重新检查 lease/epoch、 信任纪元、 过期、 时钟和允许的路由
    alt 重新检查失败
      E->>S: 联系前拒绝终端
      E-->>A: 无网络效果
    else 无效
      E->>S: 持续使用可能已经同意的标记并消耗接触预算
      E->>T: GET 正好一个摘要
      T->>R: 一次网络尝试
      alt 用bytes/proof 回复
        R-->>T: 回应
        T-->>E: 回复信封
        E->>S: 不可变的回执
        E->>V: 校验摘要、签名人身份、发行人、政策版本和透明度证明
        V-->>E: ArtifactAuthorization(allow/deny，trustEpoch，validUntil，证据)。
        E->>S: 终端过渡加不可变的authorization/evidence
        E-->>A: 当前ArtifactAuthorization或拒绝
      else 超时 或断开
        R--xT: 未知的响应
        T--xE: 不详
        E->>S: INDETERMINATE，联系预算仍在使用
        E-->>A: 只观察、等待或Reconcile
      end
    end
    A-->>D: 不可改变的ArtifactAuthorization或非成功状态
  end

  Note over E,T: 运输只进行一次尝试<br/>路由更改、信任服务查询或重试是新的守护 Effect
```


<a id="диаграмма-19--gof-state"></a>

### 图 19 - GoF状态

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"}}}%%
classDiagram
  direction LR

  class EffectAttemptContext {
    <<Context>>
    +AttemptID id
    +AttemptState state
    +DispatchStatus dispatchStatus
    +ObservedEffectStatus effectStatus
    +handle(Event, Facts) TransitionResult
  }
  class AttemptState {
    <<interface State>>
    +code() AttemptStateCode
    +handle(Event, Facts) TransitionResult
  }
  class ProposedState
  class ReservedState
  class ExecutingState
  class VerifyingState
  class IndeterminateState
  class ReconcilingState
  class TerminalState
  class TransitionResult {
    <<value object>>
    +AttemptStateCode next
    +StoreMutation[] mutations
    +bool externalEffectAllowed
    +ReasonCode reason
  }
  class Event {
    <<sealed value>>
    GuardAllow
    GuardDeny
    DispatchCommitted
    ResponseReceived
    Timeout
    EvidenceMatched
    CurrentAbsenceObserved
    NoEffectProven
  }
  class TransitionTable {
    <<domain invariant>>
    +validate(from, event, facts, to) bool
  }

  EffectAttemptContext *-- AttemptState : current
  EffectAttemptContext --> Event : 接收
  AttemptState --> TransitionResult : 返回时
  EffectAttemptContext --> TransitionTable : 在解剖学上验证和坚持
  AttemptState <|.. ProposedState
  AttemptState <|.. ReservedState
  AttemptState <|.. ExecutingState
  AttemptState <|.. VerifyingState
  AttemptState <|.. IndeterminateState
  AttemptState <|.. ReconcilingState
  AttemptState <|.. TerminalState

  note for EffectAttemptContext "GoF状态只负责有效的过渡和记录命令。 Guard仍然无国籍PDP。"
  note for AttemptState "在Go中，混凝土状态可以是不可改变的单顿值；持续状态代码仍然是 canonical。"
  note for TransitionResult "externalEffectAllowed = truth 只有在允许，原子储备和PEP重新检查后才有可能。"
```


<a id="диаграмма-20--компактная-архитектура"></a>

### 图 20 - 压缩架构

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"15px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart TB
  input["CLI/Jenkins/Argo CD/Flux/ControllerLoop/<br/>驱动适配器。"]

  subgraph application["应用层——管弦乐"]
    usecases["· 回收 · 购置防守的艺术品"]
    coordinator["OperationCoordinator <br/> 笔头交易"]
  end

  subgraph domain["纯域核心"]
    target["TargetResolver <br/> 缺席 OwnedSnapshot 拒绝"]
    plan["ActionPlan + RecoveryPolicy <br/> &lt；&lt；战略&gt；&gt；"]
    guard["GuardPDP <br/> 确切决定，无国籍"]
    fsm["EffectAttemptContext <br/> &lt；&lt；状态 &gt；&gt；等"]
  end

  subgraph enforcement["政策执行"]
    command["AuthorizedCommand <br/> &lt；&lt；Command&gt；&gt；存档副本。"]
    pep["ExecutorPEP <br/> lease/epoch + 信任纪元 过期 + 身份 <br/> 不提供证据"]
  end

  subgraph attestation["独立证明"]
    witness["WitnessService <br/> 自己的密钥 ^ 只读 证书"]
    reconciler["调试器 <br/> 分类接受的证据"]
    witness --> reconciler
  end

  subgraph ports["由使用方定义的 端口"]
    store[[OperationStore]]
    trustState[[TrustState]]
    observe[[Observe capability]]
    mutate[[MutateOwned capability]]
    transport[[Single-attempt Transport]]
    evidence[[ArtifactVerifier]]
    witnessP[[WitnessEvidence]]
  end

  subgraph adapters["驱动适配器"]
    postgres[("孤立的PostgreSQL 的 <br/> 的私人 服务端点 的 mTLS 的 范围 角色")]
    kube["Kubernetes API 适配器 <br/> 分离的 RBAC 手柄"]
    networkAdapter["用户选择的 direct/Tor 适配器 <br/> 没有隐藏的倒置"]
  end

  input --> usecases
  usecases --> target --> plan --> guard
  usecases --> coordinator --> fsm
  guard --> command --> pep
  coordinator --> store
  pep --> observe & mutate & transport & trustState
  usecases --> evidence
  coordinator --> witnessP --> witness
  reconciler --> coordinator
  kube -. 只读 .-> witness
  postgres -. 执行 .-> store & trustState
  kube -. 执行 .-> observe & mutate
  networkAdapter -. 执行 .-> transport

  deny["无直接规划者 <br/> 执行者 无观察者 <br/> 隐藏的 retry/fallback <br/> 无执行者生产的证据"]:::deny
  domain -. 禁用快捷键 .-> deny

  classDef deny fill:#ffe0e0,stroke:#9b2c2c,color:#471414,stroke-dasharray: 5 4;
  style application fill:#e7efff,stroke:#3e63a8
  style domain fill:#e6f7ef,stroke:#207a55,stroke-width:2px
  style enforcement fill:#f0e8ff,stroke:#6844a3
  style ports fill:#fff8dc,stroke:#9a7a1f
  style adapters fill:#f3f3f3,stroke:#777
  style attestation fill:#f0e8ff,stroke:#6844a3,stroke-width:2px
```


<a id="диаграмма-21--модель-угроз-и-отказов"></a>

### 图 21 - 威胁和故障模型

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"linear","htmlLabels":true}}}%%
flowchart LR
  subgraph assumptions["可信假设"]
    host["Controller 运行时间和预期的 <br/> store_uuid 可信"]
    database["孤立的 PostgreSQL 主机，mTLS 身份 <br/> 和最小优先级角色行为符合指定条件"]
    crypto["初步信任根基和核查 <br/> 执行可信"]
    api["Kubernetes 认证，RBAC <br/> 和 API-server 先决条件工作按规定进行"]
  end

  system["管道工具 A′ <br/> 安全边界"]:::system

  subgraph faults["在范围上——必须安全地失败"]
    net["网络投放 ^ 延迟 ^ 断开<br/> 并失去响应"]
    crash["每个 <br/> 写入/ 发送窗口中的进程崩溃"]
    target["同时更改、删除或用新的 UID 重现 <br/> 同名"]
    config["Kubeconfig 上下文将 <br/> 重映射到另一个 endpoint/CA"]
    stale["Stale/unknown 观测 <br/> 或不确定的时钟"]
    artifact["错误的摘要，无效的签名 <br/> 或错误的文物"]
    key["检测到的签名器 - 密钥泄露 <br/>或签名器身份 撤销"]
    advisor["Advisor提供任意、<br/>错误或敌对行动"]
    evstale["Evidence 已过时，由 <br/> 重播或绑在另一个尝试/ 目标上"]
    nonceburn["假冒申报可能花费非汇兑<br/>和再监测预算"]
    wcred["DB 证书 Witness <br/> 不经过有效核对的虚假证据不允许装订"]
    cdb["通过 DB 认证有效的假字符串 Controller <br/> PEP 必须拒绝突变，假状态仍然是一种风险"]
  end

  subgraph adversary["竞争的演员模式"]
    writer["May change/delete/recreate 工作量 <br/> 可复制可见所有者标记"]
    protection["单凭标记就永远不能证明所有权 <br/> 先前信任的约束 + UID/RV + 需要的新证据"]
    writer --> protection
  end

  subgraph shielded["边界内未信任的组件"]
    adv2["学习 Advisor <br/>：威胁模型允许的任意行为"]
    shield["候选人在呼叫前伪装，决定再检查后Guard，<br/>终端过渡需要接受的证据。"]
    exec2["执行者 <br/> 无法显示它自己的效果"]
    adv2 --> shield
    exec2 --> shield
  end

  subgraph out["明确超出范围"]
    compromise["压缩控制器主机，DB host/superuser <br/> 或活动式Kubernetes证书"]
    controlplane["压缩Kubernetes控制平面<br/>或损坏的RBAC/admission保证"]
    breakcrypto["加密原始断裂 <br/> 或每个独立信任根的折中"]
    ha["多写器 HA，节点-损失回收 <br/>，准确的一次外部操作的实际效果"]
  end

  assumptions --> system
  faults --> system
  protection --> system
  shield --> system
  system --> safety["要求的结果 <br/> foreign/replaced 工作量从不变异 <br/> 未知的结果从不盲目重试 <br/> 安全控件 任何 Advisor 行为"]:::result
  out -. B。限制索赔 .-> safety

  classDef system fill:#dceeff,stroke:#245b85,color:#14212b,stroke-width:2px;
  classDef result fill:#dff3e7,stroke:#29734a,color:#163b28,stroke-width:2px;
  style assumptions fill:#e6f7ef,stroke:#207a55
  style faults fill:#fff2c7,stroke:#8f7118
  style adversary fill:#ffe0e0,stroke:#9b2c2c
  style out fill:#eeeeee,stroke:#777,stroke-dasharray: 5 4
  style shielded fill:#f0e8ff,stroke:#6844a3
```


<a id="диаграмма-22--масштабируемый-control-plane--product-target"></a>

### 图22 - 可缩放控制平面 - PRODUCT TARGET

资料来源：报告。13.09；状态已更改 ADR 从 29.09 打开 PRODUCT TARGET。 这项计划不是经过核实的执行。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"14px"},"flowchart":{"curve":"basis","htmlLabels":true}}}%%
flowchart TB
  clients["CLI · CI · UI"]

  subgraph edge["版本应用程序边界"]
    api["命令API <br/> ControlDomainID + WorkloadID → API版本"]
    auth["身份/域名上下文"]
  end

  subgraph control["无国籍控制飞机"]
    controller["Controller / 调试器 <br/> 推出 – 放置操作"]
    planner["CandidateGenerator + Guard+ 回收代理 <br/> 输入候选人 → ABSTAIN"]
    dispatcher["范围 <br/> LeasePort (scopeID )"]
  end

  subgraph data["授权元数据平面"]
    postgres[("PostgreSQL <br/> 域范围状态 ^ 范围租赁 <br/> 版本效果 → 分界线")]
    replica[("导出/读取复制品<br/>研究和报告")]
  end

  subgraph payload["内容处理证据平面"]
    objects[("对象存储 <br/> 回执 —— 痕迹 · 特性 · 模型")]
    worm[("独立WORM <br/>审计主播 · 连续性证人")]
  end

  subgraph workers["水平可缩放执行平面"]
    w1["执行者 工作进程 A <br/> 已公布的协议版本"]
    w2["执行者 工作进程 B <br/> 已公布的协议版本"]
    wn["执行者 工作进程 N <br/> 已公布的协议版本"]
  end

  subgraph targets["职位安排"]
    c1["Kubernetes集群 A <br/> 范围证书"]
    c2["Kubernetes集群 B <br/> 范围化证书"]
    cn["Kubernetes集群 N <br/> 范围证书"]
  end

  clients --> api
  auth --> api --> controller
  controller --> planner --> dispatcher
  controller <-->|小交易行| postgres
  dispatcher <-->|获取范围 租约 + 写入- 标题| postgres
  postgres --> replica
  postgres -->|摘要 + 参考数| objects
  postgres -->|散列链检查点| worm
  dispatcher -->|AuthorizedCommand <br/> 1个位置+1个范围| w1 & w2 & wn
  w1 --> c1
  w2 --> c2
  wn --> cn
  w1 & w2 & wn -->|receipt/evidence有效载荷| objects
  w1 & w2 & wn -->|仅限回执 元数据| postgres
  w1 & w2 & wn -->|结果 + 证据参考| controller
  controller -->|VerificationEvidence + finalize_attempt| postgres

  thesis["THESIS profile <br/> 1域 ^ 1 放置 → 1 范围 → 1 工作进程。"]:::thesis
  product["PRODUCT剖面图 <br/> N域 · N放置 · N瞄准镜 · N工作进程"]:::product
  thesis -. 合同相同 .-> control
  product -. 合同相同 .-> control

  limit["没有跨越<br/>集群的全球交易 没有模式对执行者快捷键 <br/> 没有完全的一次性索赔"]:::limit
  control --- limit

  classDef thesis fill:#e8f2ff,stroke:#245b85,color:#14212b;
  classDef product fill:#e6f7ef,stroke:#207a55,color:#143b29;
  classDef limit fill:#fff2c7,stroke:#8f7118,color:#382e0d;
  style control fill:#e7efff,stroke:#3e63a8,stroke-width:2px
  style data fill:#fff8dc,stroke:#9a7a1f
  style payload fill:#f3f3f3,stroke:#777
  style workers fill:#f0e8ff,stroke:#6844a3
  style targets fill:#e6f7ef,stroke:#207a55
```


<a id="диаграмма-23--er-основа-масштабирования--product-target"></a>

### 图表23 - ER - 缩放基础 - PRODUCT TARGET

资料来源：报告。13.09；状态已更改 ADR 从 29.09 打开 PRODUCT TARGET。 这项计划不是现成的移徙。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"12px"}}}%%
erDiagram
  CONTROL_DOMAINS {
    UUID control_domain_id PK
    TEXT domain_key UK
    TEXT isolation_profile
    TEXT state
  }
  TRUST_DOMAINS {
    UUID trust_domain_id PK
    UUID control_domain_id FK
    TEXT purpose
    TEXT policy_digest
  }
  TRUST_EPOCHS {
    UUID trust_domain_id PK,FK
    BIGINT epoch PK
    TEXT cause
    UUID evidence_id FK
  }
  OWNER_INSTANCES {
    UUID owner_instance_id PK
    UUID control_domain_id FK
    INTEGER marker_version
  }
  LOGICAL_WORKLOADS {
    UUID logical_workload_id PK
    UUID control_domain_id FK
    TEXT workload_key
    BIGINT desired_revision
  }
  CLUSTER_IDENTITIES {
    UUID cluster_identity_id PK
    TEXT identity_digest UK
  }
  PLACEMENTS {
    UUID placement_id PK
    UUID logical_workload_id FK
    UUID cluster_identity_id FK
    TEXT namespace
    TEXT placement_key
    TEXT desired_state_digest
  }
  RESOURCE_IDENTITIES {
    UUID resource_id PK
    UUID placement_id FK
    TEXT api_group
    TEXT api_resource
    TEXT namespace
    TEXT name
  }
  COORDINATION_SCOPES {
    UUID coordination_scope_id PK
    UUID control_domain_id FK
    UUID cluster_identity_id FK
    TEXT shard_key
    TEXT state
  }
  EXECUTOR_LEASES {
    UUID coordination_scope_id PK,FK
    BIGINT epoch
    TEXT holder_id
    TIMESTAMPTZ lease_expires_at
    TEXT state
  }
  CONTINUITY_EPOCHS {
    UUID control_domain_id PK,FK
    BIGINT continuity_epoch PK
    TEXT checkpoint_digest
    UUID witness_evidence_id FK
  }
  ROLLOUTS {
    UUID rollout_id PK
    UUID logical_workload_id FK
    BIGINT desired_revision
    TEXT state
  }
  OPERATIONS {
    UUID operation_id PK
    UUID rollout_id FK
    UUID placement_id FK
    UUID coordination_scope_id FK
    BIGINT continuity_epoch
    TEXT state
  }
  EFFECT_PROTOCOLS {
    TEXT effect_kind PK
    TEXT protocol_version PK
    TEXT desired_state_schema
    TEXT evidence_schema
    TEXT capability
    TEXT state
  }
  EFFECTS {
    UUID effect_id PK
    UUID operation_id FK
    TEXT effect_kind FK
    TEXT protocol_version FK
    TEXT desired_predicate_digest
    TEXT request_digest
  }
  EFFECT_ATTEMPTS {
    UUID attempt_id PK
    UUID effect_id FK
    UUID coordination_scope_id FK
    BIGINT executor_epoch
    TEXT state
  }
  VERIFICATION_EVIDENCE {
    UUID verification_id PK
    UUID attempt_id FK
    TEXT desired_state_status
    TEXT effect_history_status
    TEXT resource_presence
    TEXT evidence_schema
    UUID payload_evidence_id FK
  }
  RETENTION_RECORDS {
    UUID record_id PK
    UUID control_domain_id FK
    TIMESTAMPTZ recorded_at PK
    TEXT retention_class
    TEXT content_digest
    TEXT archive_ref
  }

  CONTROL_DOMAINS ||--o{ TRUST_DOMAINS : "separates_trust_purpose"
  TRUST_DOMAINS ||--o{ TRUST_EPOCHS : "versions_trust"
  CONTROL_DOMAINS ||--o{ OWNER_INSTANCES : "owns_identity"
  CONTROL_DOMAINS ||--o{ LOGICAL_WORKLOADS : "包含"
  LOGICAL_WORKLOADS ||--o{ PLACEMENTS : "desired_locations"
  CLUSTER_IDENTITIES ||--o{ PLACEMENTS : "目标"
  PLACEMENTS ||--o{ RESOURCE_IDENTITIES : "exact_resources"
  CONTROL_DOMAINS ||--o{ COORDINATION_SCOPES : "shards_writes"
  CLUSTER_IDENTITIES ||--o{ COORDINATION_SCOPES : "scopes_cluster"
  COORDINATION_SCOPES ||--o| EXECUTOR_LEASES : "one_current_lease"
  CONTROL_DOMAINS ||--o{ CONTINUITY_EPOCHS : "restore_generations"
  LOGICAL_WORKLOADS ||--o{ ROLLOUTS : "订正数"
  ROLLOUTS ||--o{ OPERATIONS : "placement_saga"
  PLACEMENTS ||--o{ OPERATIONS : "one_target"
  COORDINATION_SCOPES ||--o{ OPERATIONS : "serialized_within"
  EFFECT_PROTOCOLS ||--o{ EFFECTS : "解释"
  OPERATIONS ||--o{ EFFECTS : "consists_of"
  EFFECTS ||--o{ EFFECT_ATTEMPTS : "发送数"
  COORDINATION_SCOPES ||--o{ EFFECT_ATTEMPTS : "fenced_by_scope"
  EFFECT_ATTEMPTS ||--o{ VERIFICATION_EVIDENCE : "terminalizes_from"
  CONTROL_DOMAINS ||--o{ RETENTION_RECORDS : "partitions_and_archives"
```


<a id="диаграмма-24--challenge-bound-witness-protocol"></a>

### 图表 24 - 挑战的 Witness 协议

资料来源：22.09档案，28.09版。 状态：TARGET，除非FUTURE/OUT.指定。

```mermaid
%%{init: {"theme":"neutral","themeVariables":{"fontFamily":"DejaVu Sans, Arial","fontSize":"13px"},"sequence":{"showSequenceNumbers":true,"mirrorActors":false,"wrap":false}}}%%
sequenceDiagram
  autonumber
  participant C as Controller
  participant S as OperationStore / pipeline_api
  participant W as WitnessService
  participant K as Kubernetes API
  participant RC as 调试器

  Note over C,RC: 新鲜度通过挑战问题与接收响应之间的窗口，<br/>而非Witness时钟得到确认。 witness_observed_at字段仍为信息化。

  C->>S: issue_observation_request(尝试、精确目标、剖面、上游版本)
  S->>S: Nonce，expires_at，和 trust/continuity 时代服务器时钟
  S-->>C: ObservationRequest(非、expires_at) )
  C->>W: ObservationRequest

  W->>W: 检查收件人并本地拒绝明显过期的请求，<br/>服务器时间仍然至关重要
  W->>K: 准确的只读 GET 持有自己的许可证
  alt 读取成功
    K-->>W: 快照(uid，resourceVersion，生成，容器图像)
  else NotFound 或无法使用
    K--xW: NotFound / 无
  end
  W->>W: 与非光谱和上游版本一起签署划线观察
  W->>S: submit_evidence(签字VerificationEvidence)

  S->>S: 按服务器时钟排列的received_at
  alt 检查失败
    Note over S: DB：错键/作用，非ce，received_at expires_at，<br/>绑定或划时代，Ed25519 检查 Controller
    S-->>W: 拒绝
    S-->>C: 驳回的证据
    C->>S: INDETERMINATE 保留，在冲突结束时或最后期限时升级
  else 所有支票，请检查一下
    S->>S: 将 ObservationRequest 标记为已使用，保存证据
    S-->>C: 已接受的VerificationEvidence
    C->>C: 用密码验证 Witness 签名与规范证据
    alt 签名无效或无法验证
      C->>S: 记录invalid/unverifiable检查和安全事件
      C->>S: 无效不能成功、记录事件并应用升级政策
    else 有效签名
      C->>S: record_evidence_signature_check(有效，捆绑的摘要)
      S-->>C: 与 verification_id 链接的已记录检查
      C->>RC: 分类(desired_state_status、effect_history_status、resource_presence)
      RC-->>C: EffectProtocol判决
      alt 判决足以满足终端状态。
        C->>S: finalize_attempt(attempt_id, Witness proof_ref)
        Note over C,S: 调用者不会传送终端状态，DB 输出它来自证明
      else 判决不充分
        C->>S: 在INDETERMINATE、观察/预测/升级中停留
      end
    end
  end

  Note over W,K: Witness确认，单个主体在特定时刻观察到<br/>的一定状态为Kubernetes API。<br/>它不能证明变化的因果关系。
```
