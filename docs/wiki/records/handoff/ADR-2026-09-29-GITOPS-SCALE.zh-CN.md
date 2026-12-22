# ADR — Argo CD，清洁建筑和 A′ 缩放

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-09-29-GITOPS-SCALE.ru.md) · [English](ADR-2026-09-29-GITOPS-SCALE.en.md) · **简体中文**

</details>

<a id="adr--argo-cd-clean-architecture-и-масштабирование-a"></a>

日期：29.09.2026。 现状：**被接受为目标产品架构；未执行或核实**。 从28.09和§9建筑报告来澄清以前的ADR。 不改变I01 – I31和初始M0.2的顺序。 如果旧文档不加保留地指定Argo CD，CRD或缩放到`FUTURE/OUT`，则应用此ADR：它们对于文凭之后的工业成果是强制性的。 允许单节点文凭运行作为测试剖面，而不是数据模型的限制。

<a id="решение-и-границы-владения"></a>

## 解决办法和所有权的界限

1. 工业型GitOps - 进货 - 版本为Kubernetes CRD `SecureWorkload`，精确为cluster/namespace/Deployment/container，摘要 OCI - 艺术型，`client_request_id`，经授权的修订标识符，运输概况和参考经核实的放行许可。 Argo CD应用**仅限CR**，A′Controller观察，操控护卫队，并委托执行员对目标Deployment进行一次精确有限的突变。 相同的Deployment字段不必同时被Argo CD和A′控制，否则自愈和SSA会竞争所有权。 当前的CLI/Jenkins适配器作为独立的输入存储，与相同的域合同；同步的CLI可以在采取同步指令后期望单独一个只读查询。
2. `SecureWorkload.status`通过状态子资源反映了`observedGeneration`与`operation_id` / `attempt_id`的连接，条件(`Accepted`，`Progressing`)，`Verified`，`AttentionRequired`，`Rejected`)和摘要/link与`VerifiedOutcomeAttestation`。 自定义 Lua 健康检查 CR 的 Argo CD 可以显示 `UNKNOWN → Progressing`，`ATTENTION_REQUIRED → Degraded`，`succeeded` 已经发布的 **当前observedGeneration** → `Healthy` 认证。 `Synced`是指CR的应用，而不是Deployment的确认。 Status/Argo健康是给操作员的提示，而不是成功的证明：外部CI和审计员只信任经核实的离线认证和匹配请求。 上一代的老年人地位并不健康。
3. 从Git中删除CR需要单独的策略。 默认情况下，`retain`停止控制并节省工作量。 Deployment不应是一个通过ownerReference从CR上连带移除的物体，并且不会收到Argo跟踪标记。 如果启用`decommission`，则只允许作为具有确认协议的特准的Effect删除。 终结器持有CR直到安全结果确定。 `ATTENTION_REQUIRED`需要操作员程序，不会自动删除终结器。 Prune不能自动被视为删除Deployment的权利的证据。
4. 生产GitOps的输入分辨率必须是可核查的，并与principal/release权威，准确的Git修订，摘要意图，精确目的，`client_request_id`和运输相连接。 在Argo CD中配置的签名验证承诺同步检查源，但跟踪标记反映了应用程序的归属，没有验证主因，也没有对CR进行加密绑定以进行修改。 CR/注释内部的修订信息是数据，直到A′将其与经核实的放行授权联系起来；Argo访问Git和KubernetesServiceAccount本身并不能证明发起者对目标的权威。 受信任的放行当局签署的记录是可以接受的，一个人的个人签名是不需要的；获取和密钥轮换的方法要遵守单独的协议。 对于CLI文凭，28.09保留了自己对经认证但不一定亲自签名的用户意图的决定。

<a id="внутренняя-архитектура"></a>

## 内部结构

Argo/Kubernetes手表(`adapters/driving/k8soperator`作为向导)是驱动适配器。 它将资源及其版本翻译为同步`SubmitIntent`，返回`operation_id`，结果单独读取。 CLI/Jenkins产生相同的应用边界。 该域名定义了TargetSpec，授权，Operation /Effect，过渡和Guard没有Argo或客户端-go类型。 PostgreSQL，Kubernetes，KMS，ObservationWitness和发布状态 – 由使用方定义的端口背后的驱动适配器。 依赖组装入口链接执行。 `spec`和`status`不是权威的PostgreSQL商店的替代品。 对于从手表重复，稳定的密钥是：经验证的集群身份+命名空间+CR UID+生成+摘要 spec+client_request_id；改变的光谱会形成新的一致的Operation /Effect，同一事件不会引起第二次发送。 状态适配器以同步的方式镜像结果，可以重复录制而无需重新模拟。

<a id="масштабирование-и-отказоустойчивость"></a>

## 缩放和过失容忍

- 在执行第一个工作进程之前，先在**新设**基本计划中放下ControlDomain/Placement/CoordinationScope键和协议版本。 所有州的过渡，预算，证据，和权利都由确切的域处理；不使用全局单子线作为隐藏的不变量。 第一个工作概况可以有一个组、一个范围和一个实例。
- 几个Controller的/worker复制品以单调时代和CAS的PostgreSQL中的交易式claim/lease来解析区域；效果前的每一个过渡都检查实际的时代和范围。 Kubernetes Lease 可能改善领队可用性，但单靠它并不能遮挡已经发售的外部操作的实际效果。 `may_have_been_sent`被固定为I/O；在失去响应后，新领头人首先通过Witness /reconciliation对不确定性进行分类，而不是盲目重复。 `exactly-once`的外部操作的实际效果不是承诺。
- 最低工业接受：两台Controller复制机，两台独立工作量范围及竞争性工作进程；`may_have_been_sent`后老主人坠毁，沉淀期和重复的表态活动不会给出第二次盲目发送或者别人的突变。 然后，可记录复制品的横向增加。 多集群由密钥/端口结构支持，但仅宣布在两个集群上单独e2e后工作，并检查隔离。
- 此外：可逆更新的CRD/DB计划，延迟/重复状态更新，反压和队列限制，UNKNOWN延迟和积累度量衡，backup/restore PostgreSQL，密钥轮换，事件程序和回滚验证。 SLO和负载配置设定在"销售量的尺度"报表之前。

<a id="вехи-и-критерии"></a>

## 里程碑和标准

| 里程碑 | 强制性证书 |
|---|---|
| M0.2和基准 | 重播红色测试，缺失两个`update-context`可执行文件，全绿Go运行和新承诺。 |
| Schema/contract审查 | 版本的CRD和实地所有权表；带有范围键的迁移，epoch/CAS和竞争性索赔测试；明确的prune语义。 在修复新的SQL - 基座之前先做。 |
| 文凭 GitOps - 垂直 | 配有`envtest`的`controller-runtime`适配器，然后在`kind`中的e2e，配有真实的Argo CD：CR → Guard/Executor/ObservationWitness → DSSE 验证 → 现代状态。 `UNKNOWN`仍在取得进展； 阿尔戈健康不是证据。 单一节点配置可以接受，限制有文件记载。 |
| 生产大门 | 两部Controller型/worker型复制机，赛车/失事，多重工作量，revoke/rotation检查，upgrade/restore和负载剖面。 Deployment 没有双写器。 |

评估[O]在完成核心后有一个经验丰富的Go/Kubernetes/PostgreSQL开发者：CRD + Argo垂直3 – 6周，协调replicas/fencing 5 – 9周，生命周期/运行测试4 – 8周；工作部分重叠，基准**3 — 超过核心的6个月**。 更广泛的1，5 - 3人月整合估计只有在涉及合同，测试和操作人员培训，而不是整个HA生产的情况下才合理。 10 – 15%的量子份额在没有测量任务基数的情况下不被接受。 从目前遗留的M0.2到完整的工业A′，连同ObservationWitness，SQL，正式部分和ML部分，以负担得起的基础设施和稳定数量为**至少6 - 12个月**基准。 它在计划，而不是对最后期限的承诺；更确切地说，是在绿色基线和团队评估之后。

<a id="незакрытое"></a>

## 未闭者。

具体的CRD/status格式，放行授权方案，`decommission`右模式，硬化方法和SLO要求设计和测试。 第一个CRD可以有一个served/storage版本的`v1alpha1`；转换webhook是不能兼容的多版本迁移需要的，而不是从第一次承诺中自动实现的。 ApplicationSet可以创建多个集群的应用程序，但这并不能证明A′的多集群安全性，也不能证明每个集群中的共同数据库和操作员；地形学可以解决单个的ADR和e2e。 PreSync/PostSync钩不执行受保护的Deployment的变种，而执行器。 以往的22/23计划表明方向；它们没有说明执行情况。 Flux支持在验证了总体Argo CD合同后是一个独立的适配器。 `cilium/ebpf`和`go-libp2p`不是融合的关键路径的一部分。 认证格式和进程的新名称为`ADR-2026-09-29-ATTESTATION-INTEROP.md`。

[原始文档](../../../../handoff/ADR-2026-09-29-GITOPS-SCALE.md)
