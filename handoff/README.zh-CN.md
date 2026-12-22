# 决策与历史验证记录目录

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../README.zh-CN.md) · [模块目录](../docs/wiki/modules.zh-CN.md)

目录按日期及问题关联决策、报告和 Git 快照，帮助区分设计要求和实测结果。

**如何解读结果**

引用时应注明修订号与测试条件。本分支现行命令汇总在流程参考页。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 决定主体 | 命令只获取其角色所具备的权限。架构图分别标出请求方、见证方及结果消费方。 |
| 版本与支持证据 | 架构决策描述要求。代码及指定版本的验证记录可确认实现状态。 |

实现 · [ARCHIVE.md](ARCHIVE.zh-CN.md)

检查或样例 · [INTEGRATION-all-work-2026-10-29.json](INTEGRATION-all-work-2026-10-29.json)

[术语定义](../docs/wiki/entities.zh-CN.md#identifiers) · [流程](../docs/wiki/workflows.zh-CN.md#layers)

<a id="record"></a>

<a id="uml-и-даталогическая-модель-pipeline-tool-a"></a>

## UML和管道工具 A′数据模型

在可用的Git历史中没有的文件名称无参考文献列出。

版本：2026-09-12<br>
任命：向教师演示，调整架构和代理商的条条框框。

快速条目：全图统一地图集(`ALL-DIAGRAMS.md`)，演示脚本(`PRESENTATION-NOTES.md`)，[上下文](../docs/wiki/records/handoff/AGENT-CONTEXT.zh-CN.md)，执行链接(`REFERENCES.md`)和PostgreSQL/crypto/Scheme No.03(`ARCHITECTURE-REVISION-2026-09-12.md`)合并修订。

科学矢量：

> 安全回收将已签署的OCI文物交付Kubernetes的方法
> 选择性干扰网络可用性。

建筑风格 - 六角形建筑 / 端口和适配器在MAPE-K周期之上。 主要GoF是目标科学核心的格局——状态；战略，指挥和适应器被额外使用。 如果在代码/过渡表中只留下`switch`而不包含状态对象，这应该诚实地称为明示的FSM，而不是GoF状态的执行。

<a id="1-статусы-модели"></a>

### 1. 模式状态

| 标记 | 谓曰。 |
|---|---|
| AS-IS | 已确认现状。 根据来源文件，M0.1，M0.3a和M0.5已经执行。 |
| PROPOSED-OLD | 先前提出的不被视为执行的解决办法 |
| TARGET-A′ | A′论文的强制性目标架构 |
| OPTIONAL | 只有当有时间和需要进行实验时。 |
| FUTURE/OUT | 保护不需要延期 |

除非另有说明，以下所有图表均描绘TARGET-A。

Canonical 22文件 `diagrams/*.mmd` 存档副本。 他们的源代码在[[ALL-DIAGRAMS]]中被缝合成码块，并由Obsidian直接从文本中提供；寄存器中没有含有光栅导出内容的目录。 必要时，SVG由`render-diagrams.sh`从`diagrams/*.mmd`中收集打印，不承诺寄存器。

<a id="2-что-считать-канонической-архитектурой"></a>

### 2. 什么样的是规范建筑？

主键入链：

    TargetSpec
      → KubeSession
      → TargetResolution
      → ActionPlan
      → GuardDecision
      → AuthorizedCommand
      → ExecutionReceipt
      → VerificationEvidence
      → BoundTarget

Guard——无国籍政策决定点。 财产属于 Operation /EffectAttempt FSM 和运营商店。 执行器是一个政策执行点，只接受AuthorizedCommand。

`OwnedTargetSnapshot`和`BoundTarget`是不同的类型。 第一个是预效新鲜读取结果，与之前信任的`ResourceBinding`同时出现；第二个是只从`VerificationEvidence(matches)`创造的后效投影。

创建和更新有不同的协议：

- AbsentTarget – Kubernetes 以所有者标记创建
- AlreadyExists → 重读和新计划，但不包括SSA-upsert
- OwnedTargetSnapshot – 有条件的SSA只允许在服务器强制请求内输入字段，专用的字段管理器，`force=false`，UID和resourceVersion；3。
- Foreign/Ambiguous/Unsupported 闭合到突变

重试只在权威的`NO_EFFECT` 之后在原Operation和Effect内部创建新的EffectAttempt。 目前的`NotFound`只证明了`CURRENTLY_ABSENT`，续作需要一个新的Plan/Effect和Guard周期。 Indeterminate结果总是先通过只读调节。

<a id="3-каталог-диаграмм"></a>

### 3. 图表目录

<a id="31-контекст-и-компоненты"></a>

#### 3.1 背景和组件

| № | 图表 | 解释 |
|---:|---|---|
| 01 | 系统背景 (`01-system-context.mmd`) | 演员、外部系统和三个信任边界 s |
| 02 | 六边形组件(`02-hexagonal-components.mmd` ) | 驱动适配器、使用例、清洁内核、PEP、端口和适配器 |
| 11 | Deployment (`11-deployment.mmd`) | 运行时节点，RBAC/capabilities，孤立的PostgreSQL 和可选的advisor/Tor |
| 20 | 演示文稿架构 (`20-architecture-presentation-view.mmd`)。 | 主幻灯片压缩图 |
| 21 | 威胁和过失模型(`21-threat-fault-model.mmd`) | 假设、范围否定、有竞争力的行为者和明确的范围外 |

见[[ALL-DIAGRAMS]]和源 `diagrams/01-system-context.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/02-hexagonal-components.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/20-architecture-presentation-view.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/21-threat-fault-model.mmd`中的图

<a id="32-доменная-модель"></a>

#### 3.2 域模型

| № | 图表 | 解释 |
|---:|---|---|
| 03 | 目标域类 (`03-target-domain-class.mmd`) | 意向、会话、身份、目标分辨率和所有权证明 |
| 04 | Operation域类(`04-operation-domain-class.mmd`)。 | 复原事件、政策、operation/effect/attempt、命令、回执和证据 |
| 19 | GoF国 (`19-gof-state-pattern.mmd` ) | 背景、国家接口、混凝土状态和TransitionResult |

见[[ALL-DIAGRAMS]]和源 `diagrams/03-target-domain-class.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/04-operation-domain-class.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/19-gof-state-pattern.mmd`中的图

<a id="33-поведение-и-отказоустойчивость"></a>

#### 3.3 行为和容错性

| № | 图表 | 解释 |
|---:|---|---|
| 05 | 主部署序列(`05-main-deploy-sequence.mmd`) | 完全成功/拒绝从意图到证据的部署 |
| 06 | 所有权 create/update (`06-ownership-create-update-sequence.mmd` ) | 预效所有权、创建竞争和可靠更新 |
| 07 | 未知结果调节 (`07-unknown-reconciliation-sequence.mmd`) | 启动、存储 UUID、 时代、 不确定和对齐 |
| 08 | 回收MAPE-K (`08-recovery-mape-k-sequence.mmd` ) | 监视器 - 分析 - Plan - 执行 - 知识和双检查护卫 |
| 09 | [EffectAttempt 状态机器](diagrams/09-effect-attempt-state.mmd) | 完全禁用FSM和盲目重试 |
| 10 | 部署活动(`10-deploy-activity.mmd`) | 一种办法的决策方法 |
| 14 | 笔头交易( `14-write-ahead-transaction-sequence.mmd` ) | 外部效果的交易边界 |
| 18 | 保护文物购置(`18-guarded-artifact-acquisition-sequence.mmd`) | Fetch /trust 从预算到网络联系的单独效果 |
| 24 | Witness证据协议(`24-witness-evidence-protocol.mmd` ) | 挑战性获取证据：Nonce和服务器期、Witness签名、验收 |

见[[ALL-DIAGRAMS]]和源 `diagrams/05-main-deploy-sequence.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/09-effect-attempt-state.mmd`中的图

<a id="34-данные-и-научная-трассируемость"></a>

#### 3.4 数据和科学可追溯性

| № | 图表 | 解释 |
|---:|---|---|
| 12 | 身份和规划ER(`12-core-data-er.mmd` ) | 存储身份、运行时间、cluster/session、意图和不可改变的计划 |
| 16 | ER(`16-execution-audit-er.mmd`) 执行和审计 | Operation /effect/attempt，Guard，回执 和 仅附加审计 |
| 17 | 回收和证据ER(`17-recovery-evidence-er.mmd`) | 集、预算、意见、证据和当前约束力 |
| 13 | 研究ER扩展(`13-research-data-er.mmd`) | 明确、完整的候选人组合、选择、Guard、具有约束力和观察的结果 |
| 15 | 研究可追溯性(`15-research-traceability.mmd`) | 将假设、建筑机制和evidence/tests联系起来 |

见[[ALL-DIAGRAMS]]和源 `diagrams/12-core-data-er.mmd`中的图

见[[ALL-DIAGRAMS]]和源 `diagrams/15-research-traceability.mmd`中的图

ER图中的12，16和17是1个物理核心图的3个表示，而不是三个不同的基点。 图13是单独的可选迁移。

<a id="4-инварианты-target-a"></a>

### 4. 变量 TARGET-A

| ID | 变化性 | 基本机制 |
|---|---|---|
| I01 | 该变异只影响确切名称的空间Deployment /container。 | TargetSpec，准确读取，MutationScope |
| I02 | 异物或模糊的物体不会改变。 | TargetResolution = Foreign/Ambiguous = 否认 |
| I03 | 在生效前检查所有权 | 先前信任的绑定 + 新鲜的预读 + 稳定所有者标记；单是标记是不够的 |
| I04 | 创建并发竞争不会改变别人的标的。 | 创建； AlreadyExists → re-read/re-plan |
| I05 | 更新在服务器上与 UID/resourceVersion 和 ID 的拥有者连接 | 有条件的 SSA 请求；通过符合性测试必须拒绝 stale UID/RV |
| I06 | 上下文名称不被视为集群身份。 | 服务端点 + CA/SPKI 摘要 + 化身信号 |
| I07 | 在每次突变阶段前检查组群身份 | KubeSession 重新验证 |
| I08 | 央视，MutateOwned和Bootstrap是不同的session/capability和RBAC | 单个手柄，具有一个集群身份的ports/adapters/credentials |
| I09 | 人工活性只被接受于被绑定的摘要和未过期的ArtifactAuthorization。 | 签字人身份、信任政策版本、透明度证据和目前的信任纪元 |
| I10 | Guard决定与准确的plan/policy/session/target 摘要和最后期限相关联 | GuardDecision + AuthorizedCommand |
| I11 | 执行者不接受未经测试的ActionPlan | AuthorizedCommand 组合键 |
| I12 | 每个外部效果都被保留并登录到I/O。 | PostgreSQL 交易 + 行 locks/CAS + 可能有 artifact/network 联系符 |
| I13 | ID行动与Idepowerency Key并非混杂在一起。 | 单个字段和UNIQUE `(idempotency_version, idempotency_key)` |
| I14 | 未知结果不会导致 盲目重试 | `CURRENTLY_ABSENT` 不等于`NO_EFFECT`；相同-Effect仅在权威证明后重试 |
| I15 | Budgets/cooldowns 接收恢复和原子储备d | 业务储存+预算账户 |
| I16 | 空/置换的商店不被认为是第一次发射。 | 期望存储 UUID + 明确输入 |
| I17 | 未声明为exactly-once/fencing K8s的单写器API | 公平限制 |
| I18 | 没有新的证据，Receipt不产生BoundTarget | 验证器 + 资源绑定投影 |
| I19 | 每个Kubernetes Effect与准确的不可变的Plan 相关联。 | 重试保存 Effect /Plan；重新规划创建新的 Effect |
| I20 | 目标解析和后效应约束并非混杂。 | OwnedTargetSnapshot生效； 匹配证据后的BoundTarget/ResourceBinding |
| I21 | 签名方密钥泄露时，立即撤销尚未发出的授权 | 解剖记录事件+信任纪元增量+PEP重检。 |
| I22 | 受影响的工作量不会自动删除 | 隔离，重新验证，且只独立授权 回滚 |
| I23 | 调用者不单独宣布依赖证据的终端结果 | **设计，DDL未执行。** 目标机制是`finalize_attempt(verification_id)`程序；在其发生之前，保修只基于CHECK `effect_attempts`限制连接终端状态与`observed_effect_status`。 |
| I24 | CoordinationScope的重新分配不允许新旧范围的同时变异权利 | **设计，DDL未执行。** 目前的`CoordinationScope`方案没有单一的全球`executor_fence`，因此范围重排是无法构建的。 移到瞄准键租约后，变异物变得有意义 |
| I28 | 执行外部效果的实体不创建权限和GuardDecision，也不证明其结果。 | Controller/执行者/Witness的单独进程和作用 `VerificationEvidence`由Witness键签名。 |
| I29 | 新的证据由挑战窗口确定，而不是无记名时钟。 | a。服务器时钟上的非ce和`expires_at`，数据库一侧的`received_at`； `witness_observed_at` 资料 |
| I30 | 安全性不取决于训练有素的顾问的行为 | 候选人伪装成挑战，选拔再由Guard队检查，`ABSTAIN` 滚回决定主义政治 |

> 数字为I25，I26和I27 **未使用**。 这些保留是因延长已签署条约而保留的。
> 未包含在模型中的用户意图。 数字不重复使用，也不重复使用。
> 重新编号，使变革史上提及的内容仍然明确无误。

<a id="5-gof-и-архитектурные-паттерны"></a>

### 5. GoF和建筑图案

| 规律。 | 地点。 | 限制 |
|---|---|---|
| 状态 | `EffectAttemptContext → AttemptState → ConcreteState` (19 (`19-gof-state-pattern.mmd`)) | 无国籍的Guard人员；持续执行的州法典仍为警棍式 |
| 战略 | RecoveryPolicy和运输 | 战略只提供； Guard允许 |
| 命令 | AuthorizedCommand | ActionPlan——不可变值对象； 执行器只接受授权的命令能力 |
| 适配器 | Kubernetes、PostgreSQL、运输、核查、钟表 | 消费者宣布的港口 |
| 装饰器 | 计量/跟踪/timeout一次运输尝试 | 重试和路由开关，不隐藏在装饰器中 |
| 外观 | TransportGateway / 应用程序 API | 不要把政治放在表面。 |

责任链在此不使用：工作流程阶段是强制性的，产生不同的打字结果。 全球注册法也没有使用。 TransportCatalog由依赖组装入口组装，通过DI执行。

<a id="6-даталогические-артефакты"></a>

### 6. 数据文物

- [数据词典](schema/DATA-DICTIONARY.zh-CN.md) - 实体、状态和交易的值
- [PostgreSQL 参考 DDL](schema/operation-store-target.postgresql.sql)是强制性的TARGET A′。
- [PostgreSQL 角色拖带](witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql)(历史测试环境的版本)，TLS/HBA(`pg_hba.conf.example`)和NetworkPolicy(`postgres-network-policy.example.yaml`)-最小绝缘。
- [研究伐木扩展](witness-signature-check-2026-09-28/research-logging-extension.postgresql.sql)(历史测试环境的版本)——只有在ML/off-policy仍然留在实验中。
- [PostgreSQL 安全简介](POSTGRES-SECURITY.zh-CN.md) — 信任边界，角色，backup/PITR和检查
- [密钥妥协协议](CRYPTOGRAPHY-KEY-COMPROMISE.zh-CN.md) – 撤销 签名器，信任纪元，隔离 和重新授权。

关键数据划分：

    运算 = 逻辑调试命令
    效果=与精确计划相关的规范构思外部操作的实际效果
    尝试 = 实际发送尝试
    回执 = 观察到的反应或调节结果
    证据 = 实际状态的证据

`dispatch_status=may_have_been_sent`是一个保守的写头事实：它固定在I/O之前，没有声称网络实际上收到了请求。

<a id="7-что-было-исправлено-относительно-старых-предложений"></a>

### 7. 关于旧提案的更正

来源文件的下列规定不转至TARGET-A：1。

1. D4在效果后具有应用输出，被效果前所有权协议所取代。
2. 单靶分为TargetSpec，KubeSession，TargetResolution和BoundTarget。
3. Kubeconfig上下文和kube-system UID不是单独的集群身份。
4. operation_id是一能键。
5. 可 Nullable 命名空间 是禁止的；论文范围只有命名空间。
6. 自动运输retry/fallback作为装饰器 — 被明确的RecoveryAction所取代。
7. 全球输入注册被 DI/composition root 取代。
8. PostgreSQL lease/epoch并非完全的即刻或Kubernetes API 栅栏。
9. 对所有策略的全create/update/delete被缩短，以创建 + 拥有的SSA Update for plain Kubernetes。 FUTURE/OUT.的其余部分
10. 论文B的Handoff建议被选定的论文A′所取代。
11. 所有者标记作为独立证明 - 替换为前置约束+新鲜
    UID/RV/marker对决。
12. 客户端在 SSA 之前重新读取 - 替换为服务器强制的有条件请求；支持应该是
    Kubernetes兼容性测试得到验证。
13. `NotFound ⇒ no effect` – 拒绝：输入一个单独的`reconciled_absent`状态。
14. Plan至Attempt /Operation – 移到Effect：重试使用相同的计划，重新计划创建
    新的Effect号。
15. 杂志前的人工采集 - 分配给一个单独的卫士收购工作流程。
16. 长寿命导出 私钥 - 替换为首选的无密钥签名或
    不可出口的KMS/HSM 密钥；折衷导致 信任纪元 ++ 而不是重新检查
    同样的签名。

<a id="8-порядок-демонстрации-преподавателю"></a>

### 8. 向教师示威的程序

建议的10 - 12分钟行程：

路线：20 → 21 → 03 → 04 → 06 → 14 → 24 → 09 → 18 → 13 → 15。

1. 20 — 契约目标架构 请离开02，以便提问和申请。
2. 21 - 系统边界，信任假设，失败和对手模型，范围外。
3. 03 – 04 – 为什么前效快照，后效绑定，操作，效果，尝试，回执和证据不能合并。
4. 06是主要的安全论据：其他人的工作量不会随着race/UID的替换而改变。
5. 14 – 交易边界：在对外通话之前，意向是固定的。
6. 24 - 为什么表演者不能确认其自身的效果和如何安排证据的新鲜性。
7. 09 — FSM；为什么目前的缺位不允许前Effect的盲目重试
8. 18是对一件文物的加密验证，作为具有预算的单独效果。
9. 13 – 学习政策决定杂志。
10. 15 — 架构和H1/H2；零观察到的违规行为 — 经验支持
    你有证据的

<a id="9-как-передавать-контекст-агентам"></a>

### 9. 如何向代理人转移上下文

代理人应：

1. [AGENT-CONTEXT.md](../docs/wiki/records/handoff/AGENT-CONTEXT.zh-CN.md);
2. a。一个配置文件UML - 图表；
3. I01 – I24 和 I28 – I30 范围的特定变体(I25 – I27 数字不使用)；2。
4. 允许的港口清单；
5. 预期的tests/evidence；
6. 明确标记TARGET-A ' 或FUTURE/OUT.

代理人不应将图表视为实施的证据。 AS-IS批准需要验证源代码和测试。

<a id="10-исходные-документы"></a>

### 10. 原始文件

该模型基于：

- SESSION-HANDOFF.md是原来的Hexagonal/MAPE-K帧；2。
- M0.2-target-scope.md - target/namespace/workload接受设想方案；
- ADR-0001操作商店及其更新版本；4。
- ADR-0004 clock/time;
- 在A′论文的对话中被选中，并接受了对建筑评论的更正。

原始文档具有"建议"的地位，包含后来完善的解决方案。 因此，这个工具箱是一个单独的目标规格，而不是对旧文件的机械重构。

<a id="11-что-ещё-должно-быть-подтверждено-реализацией"></a>

### 11. 还需要通过执行来确认哪些方面

1. 有条件更新：Kubernetes建议有兴趣寻找丢失更新的客户将HTTP PUT/PATCH 以`resourceVersion` 的条件作为条件。 SSA 在没有对象的情况下，具有创建语义。 因此，有效载荷更新必须包含UID/RV，对支持版本的API服务器的测试必须证明已失效的UID/RV和缺失对象被偏转，而不是创建/改变目标：[Kubernetes API 概念](https://kubernetes.io/docs/reference/using-api/api-concepts/)，[服务器系统应用](https://kubernetes.io/docs/reference/using-api/server-side-apply/)。
2. 所有权威胁模型：匹配所有者注释而无需事先信任的绑定，即使所有者ID字符串看起来很熟悉，也总是输出`AmbiguousTarget`。
3. 和解：一个常规GET证明了现状，但不是历史。 授权`NO_EFFECT`只允许用于特定效果的证据：本地取消发送，有文件证明的确定API拒绝或可信任的audit/operation证明。
4. 原子性：试验必须在从14图中分出每个commit/dispatch边界前后注入崩溃。
5. 只有在overlap/positivity核实后，才允许作出非政策性的任择结论；在决定0/1政策中，政策/立方比较仍然存在。
6. PostgreSQL：核心DDL，角色靴子，以及可选研究迁移必须在纯PostgreSQL 15 + 上进行；然后有效的赠款，DDL/DELETE/TRUNCATE禁止运行角色，PITR恢复，以及`store_uuid`匹配被检查。
7. 密钥泄露：fault/race测试应增加Guard允许和发送标记之间的`trust_epoch`，并确认外部请求尚未发送，相关主动装订被翻译为隔离。
