# A′ 操作存储的逻辑数据模型（目标设计）

<details>
<summary>其他语言</summary>

[Русский](DATA-DICTIONARY.md) · [English](DATA-DICTIONARY.en.md) · **简体中文**

</details>

<a id="даталогическая-модель-operation-store--target-a"></a>

当前 Git 历史中不可用的文件仅列出文件名。

模型版本为 2026-09-12。此 PostgreSQL 模式描述 M2 至 M3 的设计目标。实际实现状态应以迁移文件为准。

相关文件

- [操作存储目标。postgresql.sql](operation-store-target.postgresql.sql) — 强制量的PostgreSQL DDL；
- [postgres-role-bootstrap.sql](../witness-signature-check-2026-09-28/postgres-role-bootstrap.patched-12-09-snapshot.sql)(历史版测试环境)是一个特权组角色模板。
- [../POSTGRES-SECURITY.md](../POSTGRES-SECURITY.zh-CN.md) - 放置，mTLS，加密，角色和备份
- [../CRYPTOGRAPHY-KEY-COMPROMISE.md](../CRYPTOGRAPHY-KEY-COMPROMISE.zh-CN.md)-信任纪元和折衷回收
- `../diagrams/12-core-data-er.mmd`：身份、运行时与规划。
- `../diagrams/16-execution-audit-er.mmd`：操作、执行效果、尝试与审计。
- `../diagrams/17-recovery-evidence-er.mmd`：恢复、预算与证据。
- `../diagrams/13-research-data-er.mmd`：可选的研究扩展。

PostgreSQL DDL 使用 `UUID`、`BIGINT` 和 `TIMESTAMPTZ`。实体关系图使用相同的物理类型。复合 `UNIQUE` 约束、部分索引、函数和触发器的定义以 PostgreSQL DDL 为准。

<a id="1-единицы-идентичности"></a>

## 1. 身份单位

| 字段 | 谓曰。 | 禁止的操作 |
|---|---|---|
| 'owner_instance_id' | 一个控制器安装的稳定身份 | 每次发射时再生成一次 |
| 'store_uuid' | 特定操作商店的身份 | 将丢失的或空的商店视为自动新建的。 |
| `intent_id + 修订' | 准确的、被接受的意图 | 仅指修改后编号，无意 |
| 'operation_id' | 逻辑操作和审计的技术标识 | 用作一能的关键 |
| 'idempotency_version + idempotency_key' | 逻辑上相同的请求的稳定键 | 包含时间、 运行 ID、 日期或尝试编号 |
| 'effect_id' | 行动内1个Canon 外部操作的实际效果 | 为正则重试创建新效果 |
| 'attempt_id' | 一次实际发送尝试 | 最终结果后重新使用 |
| 'plan_digest' | 摘要 运河计划 | 从不稳定的序列化 /map 顺序计算 |
| 'cluster_identity_id' | 实际API 服务端点 + CA/SPKI的标识 | 使用 kubeconfig 上下文作为身份 |
| 'resource_id' | 逻辑Kubernetes - GVR/ns/name的目标 | 把它当作所有权的证明。 |
| 'binding_digest' | * 已证实的合规资源 * UID 拥有者 * 容器 | 在没有新核查证据的情况下保存 |

<a id="2-группы-таблиц"></a>

## 2. 表格组

<a id="21-store-и-active-mutation-coordinator"></a>

### 2.1 存储和主动变异协调员

| 图表 | 用途 | 变异性 |
|---|---|---|
| 'owner_instances' | 稳定所有者 ID，放置在资源标记中 | 极少数变量 |
| 'store_metadata' | Singleton：UUID，计划版，条形化版 | 仅公开迁移 |
| 'executor_epochs' | lease/epoch表演者的历史 | 附加 + Epoch 结束 |
| 'executor_fence' | 当前时代的Singleton投影 | 可变的CAS |
| 'controller_runs' | 进程启动和成果 | 附加 + 终端状态 |

保证：PostgreSQL行锁，租约和epoc将活动协调器限制在可用商店。 它们不能提供Kubernetes的精确效果，也不是由远程Kubernetes API 验证的栅栏标志。

<a id="22-clustersession"></a>

### 2.2 Cluster/session

| 图表 | 用途 |
|---|---|
| 'cluster_identities' | 条形文字 摘要 API 服务端点 + CA/SPKI 和额外的化身信号 |
| 'kube_sessions' | 无法移动的 快照 Kubeconfig，特定运行时间会话的容量和特性 |

`context_label ' 仅用于诊断。 在每个变异阶段之前，表演者会重新计算身份，并将其与"cluster_identity_id"进行比较。

每场会议都具有一个完全的能力：

- “观察”；
- 'mutate_owned';
- "布特斯特尔"

这些是不同的由使用方定义的端口和不同的RBAC证书。

<a id="23-intent-и-plan"></a>

### 2.3 意图和计划

| 图表 | 用途 |
|---|---|
| 'accepted_intents' | 不可改变的修订：目标、文物摘要、ArtifactAuthorization和Guard政策摘要 |
| 'resource_identities' | GVR/ns/name 中的 Deployment 常态化命名空间 |
| 'deployment_plans' | 带库存的警械计划摘要 |
| 'plan_resources' | 每项资源的确切预期效果和先决条件 |

仅限A′：

- 'apps/deployments';
- 非空质命名空间；
- 工作量的确切名称；
- 集装箱的确切名称；
- “战略=kubernetes_ssa”；
- 通过原子 Kubernetes 创建“创建”；
- 'ssa_update ' 仅在`OwnedTargetSnapshot`之后：新鲜的精确读取必须匹配先前活动的`resource_bindings`到cluster/resource/UID/owner/container.，一个所有者标记是不够的。

" AlreadyExists " 之后的表示读取和重新规划。 它永远不会变成自动SSA-upsert。

<a id="24-logical-operation-effect-и-attempt"></a>

### 2.4 逻辑操作、效果和尝试

| 图表 | 红衣主教 | 用途 |
|---|---:|---|
| "行动" | 1 有关一元音密钥 | 逻辑小组 |
| 'operation_transitions' | N在运行中 | 仅附加聚合状态历史 |
| 影响 | 1.N开机。 | 条形外部操作的实际效果 |
| 'effect_attempts' | 1.N生效。 | 物理调度尝试 |
| 'attempt_transitions' | 尝试时的 N | 仅附加 FSM |
| 'guard_decisions' | 对决定的尝试 完全就是1 | 将权限连接到精确 摘要 中 |
| 'effect_receipts' | 0。N 尝试中。 | API反应、核查或核对观察 |
| 'verification_evidence' | 0.N开机。 | 想要的state/absence/conflict证据 |
| 'resource_bindings' | 0 活跃于逻辑资源的 1 | 目前对已证实所有权的预测 |

重试是相同的“ 效果” 的新的 effect_attempts。 只有在前一次尝试用`observed_effect_status=absence_proven ' 完成 " failed_no_effect " 后，才允许使用。

每个Kubernetes - 效应是指一个准确的`deployment_plans.plan_id`。 重新规划生成一个相同的逻辑Operation的新Effect；它不会取代之前尝试的计划。 物理DDL允许在交易中临时使用`0..N` transitions/effects/attempts，而成功保留后的域集合必须包含相应的子项。

<a id="25-recovery-knowledge-и-budgets"></a>

### 2.5 回收知识和预算

| 图表 | 用途 |
|---|---|
| 'recovery_episodes' | 一段有限的复苏插曲 |
| "观察" | Fresh/stale/unknown 快照 目标、时钟和运输结果 |
| 'budget_accounts' | 对尝试、成本、接触和渗漏的限制 |
| 'budget_reservations' | /consume/release 特定尝试储备 |
| "冷却" | 持续禁止活动直至一时钟 |

在`dispatch_status=may_have_been_sent`中，contact/leakage预算被认为是即使是在超时中花费。 符号写给外部的I/O，并故意表示可以发送，而不是确认的网络发送。 在 " 不确定 " 的情况下，储备金不会自动退款。

<a id="26-evidence"></a>

### 2.6 Evidence

'evidence_objects'只存储schema版本，摘要和对耐久对象的引用。 机密，kubeconfig 和证书不记录在 evidence/journal 中。 保留证据不应取决于TTL的工作量。

<a id="27-artifact-trust-и-компрометация-ключей"></a>

### 2.7 人工信托和密钥泄露

| 图表 | 用途 |
|---|---|
| `trust_epochs` | 仅附加信任更改的历史 |
| `trust_state` | 当前信任纪元的单吨和紧急锁定 |
| `trust_policy_versions` | issuer/identity/threshold 规则的不可更改版本 |
| `signer_identities` | 公用identity/key 元数据 和当前状态 |
| `key_compromise_events` | 仅附加 suspected/confirmed 折中 |
| `artifact_signature_evidence` | 摘要 签名捆绑、签名人和透明度证据 |
| `artifact_authorizations` | 准确文物的最后判决 摘要 时间 信任纪元 |
| `artifact_authorization_signatures` | 签字人设定和阈值来源 |

这些表格中没有私钥。 失密时，会创建新的信任纪元，签名符变为`suspected/revoked`，旧分辨率不再相关，相关活跃的ResourceBinding被翻译成`quarantined`。

<a id="3-состояния-effectattempt"></a>

## 3. 条件 EffectAttempt

| 状态 | Dispatch | Effect观察 | 终端 |
|---|---|---|---|
| “拟议” | 'not_committed' | 'not_checked' | 无 |
| "保留" | 'not_committed' | 'not_checked' | 无 |
| '生效' | 'may_have_been_sent' | 'unknown/not_checked' | 无 |
| "核实" | 'response_received' | 'not_checked/unknown' | 无 |
| "不确定" | 'may_have_been_sent/response_received' | 不知名的"(未知的)"(未知的)" | 无 |
| "调和" | 没有新的发送 | 不知名的"(未知的)"(未知的)" | 无 |
| "成功" 成功 成功 成功 成功 成功 | 确认 | 'effect_observed' | 对 |
| 'failed_no_effect' | 任何 | 'absence_proven' | 对 |
| 'reconciled_absent' | 可能发送后 | 'currently_absent' | 对 |
| "拒绝" | 'not_committed' | 'not_checked' | 对 |
| "没有" | 'not_committed' | 'not_checked' | 对 |
| "取消"(取消) | 'not_committed' | 'not_checked' | 对 |
| 'attention_required' | 没有 | 不知名的"(未知的)"(未知的)" | 对 |

超时不是`failed_no_effect`，是" ⁇ 2"的缩写。 新鲜的GET加上NotFound只证明了当前缺失的目标(`reconciled_absent`)，但并不能证明历史上缺乏效果。 只允许新plan/effect和新卫视循环。 重复同一Effect的尝试，只允许在发送标记之前使用权威的`absence_proven`或局部取消。

<a id="4-транзакционные-протоколы"></a>

## 4. 交易协议

<a id="accept-revision"></a>

### 接受修订

在锁定行意图流下的一次PostgreSQL交易中：

1. 阅读溪流的最大修订；
2. 拒绝较小的修订；
3. 相同的修订+相同的摘要 返回单位；
4. 拒绝相同的修订+其他摘要作为冲突
5. 插入一个大版本。

<a id="reserve-before-effect"></a>

### 生效前的准备金

在与`SELECT ... FOR UPDATE`的一次PostgreSQL交易中，/version CAS：

1. 请检查access-date=中的日期值 (帮助) Executor epoch and 租约。
2. 请检查access-date=中的日期值 (帮助) 目前信任纪元和ArtifactAuthorization。
3. 以一元音键查找操作；
4. 重复时比较 " request_digest "；
5. 根据新请求创建 operation/effect。
6. 确保没有未解决的尝试；
7. 创建“拟议”尝试；
8. 写不可变的GuardDecision；
9. 原子储备所有预算；
10. 将 " 保留 " 和 " 活动 " 的尝试转换为 " 活动 "；
11. 承诺。

犯前，禁止对外调用。

<a id="mark-dispatch"></a>

### 标记发送

在外部的I/O之前，单独的交易会还原时代并翻译：

    reserved/not_committed → executing/may_have_been_sent

如果过程在承诺后发生，结果被保守地认为是"不确定的"。

<a id="completereconcile"></a>

### Complete/reconcile

Receipt和过渡都记录在一个单项交易中。 `resource_bindings`仅与`verification_evidence(verdict=matches)`进行更新，它与operation/resource/UID/RV.相匹配，在owner/UID/cluster身份冲突中，`attention_required`被创建；禁止自动重试。

<a id="5-fail-closed-startup"></a>

## 5. 未关闭的启动

1. 在运行时间角色下安装mTLS与`sslmode=verify-full`的连接。
2. 将`store_uuid`与外部配置的预期值进行比较。
3. 请检查schema/canonicalization版本的兼容性。
4. 屏蔽单顿围栏行并获得新的lease/epoch.
5. 请检查access-date=中的日期值 (帮助) 当前信任 切勿紧急封锁。
6. 下载所有未解决的尝试。
7. 在可能发送到`indeterminate`后，旧Epoch号的尝试。
8. 进行只读对齐。
9. 只有在对允许准备的开放式尝试进行分类之后。

数据库由单独的/capability'init-store'命令创建。

<a id="6-уровни-обеспечения-инвариантов"></a>

## 6. 提供无变种物质的级别

该计划有意区分三个层次：

1. **PostgreSQL DDL** - FK/CHECK/UNIQUE 部分索引 不可改变的审计行 安全复写 信任纪元 ArtifactAuthorization 以及遵守 Guard 上下文 plan/session/episode 和主动装订证明。
2. **存储适配器交易** - 当前状态 + 过渡，CAS 版本，保留所有预算维度，承诺向 I/O. 发送标记。
3. **Domain/Kubernetes 兼容套件包**是FSM交叉容积，犬字节编码，新鲜度和服务器强制的UID/resourceVersion先决条件，精确的突变范围。

<a id="61-инварианты-которые-проверяет-не-только-sql"></a>

### 6.1 不仅通过下列方法测试的变量：SQL

下列属性需要域验证和一般兼容套件：1。

- 具体过渡的可接受性FSM；
- 当前状态 + 仅限附件的过渡
- (a) 未露面候选人的`behavior_probability_ppm`总和等于1 000 000；
- 卫视决定符合字节制的规范计划。
- 实际的集群指纹在每次突变之前都同时出现。
- Kubernetes UID/resourceVersion 先决条件得到满足
- 支持的API服务器确实拒绝条件的SSA，因为UID/RV是不正确的。
- 变异只影响目标容器允许的字段。
- 新的尝试直到前一次不确定时才出现。
- 证据是新鲜的，在效果之后获得的。
- payload/result/evidence参考文献中没有任何秘密。

<a id="7-m2m3-и-optional"></a>

## 7. M2/M3 和可选

强制量A′：

- store/owner/epoch 元数据;
- 准确接受的意向修订；
- Kube会话+集群标识；
- 计划和确切的资源先决条件；
- operation/effect/attempt;
- Guard决定；
- 过渡、回执、核查证据；
- 当前的资源约束；
- attempts/contacts/leakage预算；
- 未知结果对齐。

可选迁移M5 — M6：

- `experiment_manifests`;
- 'planner_decisions';
- a。完成订购的 " planner_candidates "；
- 最终确定`planner_choices`和摘要的总候选人数
- 每位候选人在任务后的行为政策概率；
- `guard_planner_bindings`只发给选定的候选人；
- `planner_outcomes`带有观测到的success/latency/cost/contact/leakage，地平线和检查。

对于IPS/DR，概率日记是不够的。 我们需要一个真正的探索政策，overlap/positivity诊断，以及目标政策，以限制支持行为政策。 与0/1概率的决定因素政策对于政策/邮政比较是可以接受的，但并不支持对替代品进行反事实评价。

保护范围以外：multi-node/region HA PostgreSQL 共享所有制 集群范围资源 Helm/Skaffold/Kompose 回执 远程状态 API 和多集群。 Backup/PITR和恢复核查作为行动保护是强制性的，但并不是独立的科学论文。

<a id="witness-и-свежесть-evidence-миграция-2026-09-22"></a>

## Witness和新鲜度证据(2026-09-22迁移)

资料来源：`schema/migration-2026-09-22-witness-freshness.postgresql.sql`。 变异剂I28，I29。

<a id="pipeline_securitywitness_keys"></a>

### `pipeline_security.witness_keys`

独立证人的钥匙 私人材料没有储存。

| 字段 | 用途 |
|---|---|
| `witness_key_id` | 密钥标识 |
| `public_material_digest` | 摘要 公钥, UNIQUE |
| `key_ref` | 离线签名验证 链接到 公钥 |
| `status` | `active`，`suspected`，`revoked`，`retired`；仅接受`active`。 |
| `trust_epoch` | 信任纪元；过去时代的密钥未被接受 |
| `not_before`, `not_after` | 用服务器时间检查密钥窗口 |

<a id="pipeline_auditobservation_requests"></a>

### `pipeline_audit.observation_requests`

获取证据的挑战。 Nonce和最后期限由服务器指定。

| 字段 | 用途 |
|---|---|
| `observation_request_id` | 请求编号 |
| `attempt_id`, `resource_id` | 发出请求的企图和目的；对他人的证据被驳回 |
| `nonce` | 32 随机字节来自 `gen_random_bytes`，UNIQUE |
| `predicate_version` | 可核查上游版本 |
| `issued_at`, `expires_at` | 服务器时钟的挑战窗口 |
| `state` | `issued` → `answered` 或 `expired`；答案是准确的一次得到的。 |

<a id="расширение-pipeline_auditverification_evidence"></a>

### 扩大`pipeline_audit.verification_evidence`

| 字段 | 用途 |
|---|---|
| `observation_request_id` | 一对一查询连接；强制绑定激活 |
| `witness_key_id`, `witness_signature_digest`, `signature_ref` | 密钥和签名 Witness |
| `signed_content_digest` | 必须匹配`evidence_objects.content_digest`。 |
| `desired_state_status`, `effect_history_status`, `resource_presence` | 三条独立的成果轴 |
| `witness_observed_at` | Witness时钟时间； **资料**不参与检查。 |
| `received_at` | 按服务器时钟排列的接收时间；以触发方式覆盖，无法传输 |

仅通过`pipeline_api.submit_evidence`录制。 仅附表。

**检查线路。**数据库保证发送者角色，有效密钥，未使用的非ce，挑战窗口，并与尝试和目标绑定。 密码签名 Ed25519 PostgreSQL 不验证：它由Controller在`finalize_attempt`前检查，并由`signature_ref`进行离线审计。
