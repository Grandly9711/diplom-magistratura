# 合同草案 `SecureWorkload` v1alpha1，外地所有权和scope/epoch

<details>
<summary>其他语言</summary>

[Русский](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.ru.md) · [English](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) · **简体中文**

</details>

<a id="черновик-контракта-secureworkload-v1alpha1-владения-полями-и-scopeepoch"></a>

日期：29.09.2026编辑 2 — 01.10.2026编辑 3 — 01.10.2026 (附有对《公约》 [`REVIEW-implementation-contract-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract-v3-2026-10-01.md)；编辑 4 — 01.10.2026，仅限 §7 C5 `ReconciledAbsent` 和行 §8 问题的审议[`REVIEW-RESPONSE-implementation-adr-draft-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-adr-draft-v2-2026-10-01.md))，理由 - [`REVIEW-reviewer-adr-draft-implementation-v3-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-adr-draft-implementation-v3-2026-10-01.md)编辑 5 — 01.10.2026只记录 K1 (§)1)，新K13，线条 `workload.replicas` §2.1线条 Create/managedFields/image/replicas/其它字段§3检查 P01，线条§9 и §10 现场观察 B08 ([`REVIEW-reviewer-b08-d1-d5-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-b08-d1-d5-2026-10-01.md)；编辑 5.1 — 01.10.2026仅限 V5-01 ([`REVIEW-implementation-contract-v5-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract-v5-2026-10-01.md)：有条件地撤销复制品所有权，选择记录 managedFields 和迁移成功与否1 п.2 和线条§3编辑 5.2 — 02.10.2026，只有“拒绝/冲突”单元格行 `spec.replicas` §3 姿态 KST-02 ([`REVIEW-implementation-b08-kind-2026-10-02.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-b08-kind-2026-10-02.md)：不承诺服务器冲突，禁止 `replicas` 发送前检查更新；编辑 5.3 — 02.10.2026，**候选人K14，未获接受**：仅在§中存在一个有效性比值6.2 п.3 和 K14 号线§9由 AV4-03 ([`REVIEW-reviewer-adr-v4-b3-gates-2026-10-02.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-adr-v4-b3-gates-2026-10-02.md)，[`REVIEW-implementation-b08-admission-and-av4-2026-10-02.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-b08-admission-and-av4-2026-10-02.md))； C5 不变；编辑 5.4 — 08.10.2026仅限 **K15型电力机车** §(记录协议的许可预设)1 和 K15 号线§9A-06 и H-MF ([`B08-ADMISSION-reviewer-2026-10-08.md`](../../../../handoff/ARCHIVE.zh-CN.md#b08-admission-reviewer-2026-10-08.md)；编辑 5.5 — 14.10.2026，**候选人K16，未接受**：§中只有K15和K16段的第二个基数1，K15线和 K16 §9A-07 и A-13 ([`B08-ADMISSION-4-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.zh-CN.md#b08-admission-4-reviewer-2026-10-14.md)，[`B08-ADMISSION-5-reviewer-2026-10-14.md`](../../../../handoff/ARCHIVE.zh-CN.md#b08-admission-5-reviewer-2026-10-14.md))；决定K15不变；修改 5.6 — 15.10.2026只有主人的决定：**通过的K16** (§1，第K16号线§9(a) 编辑 5.7 — 15.10.2026只有在相互审查之后，所有者才决定继续录取情况([AR-01。10](../../../../handoff/ARCHIVE.zh-CN.md#admission-continuity-reviewer-2026-10-15.md)，[协议](../../../../handoff/ARCHIVE.zh-CN.md#b3-admission-change-protocol-implementation-2026-10-15.md)检查规则K15，**K18型电力** и **K19型电力机车** в §1 和线条§9；K17候选人被推迟。5.8 — 15.10.2026只有主人的决定。**K20 号** §§(变更录取的程序)1 和行 §9。 5.9版为15.10.2026，只有K20参考[ADR](ADR-2026-10-15-ADMISSION-CHANGE-GATE.zh-CN.md)，具有相同的解析和暂停机制。 编辑5.10 – 15.10.2026，只表示`target.clusterIdentity`在§2.1中的含义和弦`Placement`在§7中的含义：**物理状态**集群而非一个服务端点的指纹的特性，由DGR-03([重试](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-store-boundary-2026-10-15.md)，[规格 gate/store](../../../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-store-boundary-implementation-2026-10-15.md) §2)；收到的K不改变； [重试](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract510-2026-10-15.md) 不屏蔽注释。 编辑 5.11 – 16.10.2026：只有表格的草图 § 7 – `placements` 是指一个物理集群(`physical_clusters`，UUID)的注册，而不是弦式的`cluster_identity`，C3 根据这个UUID，如在[SQL - 门芯](../../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md)和4.2 [SQL卡 - 接受](../../../../handoff/ARCHIVE.zh-CN.md#sql-gate-acceptance-reviewer-2026-10-15.md)中；字段 § 2.1和收到的K的意义不改变； [重试](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract511-2026-10-16.md) 不屏蔽注释。 5.12版为16.10.2026版，仅由**K21 - K23 车次**(实体集群注册)所有人在§1和线条§9中的决定，由[登记](../../../../handoff/ARCHIVE.zh-CN.md#cluster-registration-reviewer-2026-10-16.md) ed。 3；采用带有所有者规格的16.10.2026； [重试](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract512-registration-2026-10-16.md) 不屏蔽注释。 编辑 5.13 — 16.10.2026，[由协议作者在不阻碍评论的情况下审议](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract513-registration4-2026-10-16.md)：只显示条形 `target.clusterIdentity` в §2.1 (RG-02)，草图 `physical_clusters` и C3 в §7 (身份线，登记身份，居住地)。`roster_version`/`cluster_generation`)，边界 K21-K23 in §1 和段 次 页 次11 后继 [SQL - 门芯](../../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md) (`0e9b83d`)；业主的决定 16.10：**K24 车次** (暂停闸门部分) A′，SR-01) в §1 и §9，澄清关于次资源的K15 `deployments/scale` и `deployments/status`；由§编成.6 [登记](../../../../handoff/ARCHIVE.zh-CN.md#cluster-registration-reviewer-2026-10-16.md) 爱德 4；收到的K不改变。 K13由01.10.2026，K15 - 08.10.2026，K16 - 15.10.2026的主人接受，检验规则为K15，K18，K19和K20 - 15.10.2026，K21 - K24 - 16.10.2026；引入ADR - 由ADR的主人接受。 **瑟诺维奇； TARGET，未执行，未核实。**版2响应[`REVIEW-implementation-contract-and-matrix-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract-and-matrix-2026-10-01.md)审查(SW01 – SW04)，3版响应[`REVIEW-implementation-contract-v2-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-contract-v2-2026-10-01.md)(V2-01 – V2-04，Q9)；对各点的答案是[`REVIEW-RESPONSE-reviewer-contract-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#review-response-reviewer-contract-2026-10-01.md)。 依据：`ADR-2026-09-29-GITOPS-SCALE.md` (以下简称：ADR-G)，`ADR-2026-09-29-ATTESTATION-INTEROP.md` (ADR-A)，`ADR.md` (28.09)，`AGENT-CONTEXT.md`，不变量 `README.md` I01 – I24，I28 – I31门 P01 – P09 (`POTENTIAL-BUGS-AND-GATES.md`)。 文档在ADR中没有任何变化。 凡作出选择时，所选择的标记为**[可指定决定Kn]**，并需要拥有者/领导者接受。 已经接受的要求在标记上注明ADR/invatant。 9中的问题，案例表在8中。

ADR-G里程碑的目标是"Schema/contract审查"：一个版本的CRD，一个场所有者表，范围键+epoch/CAS，带有竞争性索赔测试，明确的prune-**在此之前**语义修补新的SQL基础。

<a id="1-граница-и-следствие-из-adr-g"></a>

## 1. 边界和ADR-G调查

ADR-G§1：Argo CD应用**仅限CR**。 Deployment没有获得Argo跟踪标记，也不是一个连带移除的CR(§3)的孩子。 其后果是Argo完全不创建Deployment，这意味着**A′是所有受保护的Deployment中唯一的作者。**，而Create的原始数据必须来自CR本身。

**[可指定决定K1]** CR搭载了有限的Deployment图案(§2.1 `spec.workload`)。 A′创建了整个Deployment(Create，I04)，然后更新了拥有条件的**仅限**图像SSA，I05。 新一代CR → `Rejected`中的任何其他模式变化，其原因为`TemplateChangeUnsupported`(v1alpha1)。 一个单独的Effect `UpdateTemplate`是FUTURE。

**[ed。] 5] 第一个配置文件写入协议(Variant D1(a)，为B08所选。**观测在1个测试环境上进行：kube-apiserver v1.37.0没有控制器。 其选者，非闭门也。

1. **创建** - 管理器`a-prime-executor`下的Kubernetes POST。 占用名称 `AlreadyExists` 不写(I04 )。 迟到的"B"之后的"A"也一样。 SSA 应用创建 **禁用内容**：在被占用的名称上，应用更改一个已有对象，而应用对象上的 `resourceVersion` 在缺失对象上，服务器忽略并创建对象。
2. **所有权迁移[C13候选人决** - 在Create之后立即，一个单独的Effect，拥有自己的Attempt和Guard。 a。目标变异； 结果未确定被分类(I17)而不是盲目重复。 体 - JSON 补丁：
   - `test`在`metadata.uid`上，`metadata.resourceVersion`和**整体**本身的记录是managedFields的**[ed。] 5.1]**。 一个记录被选为单曲，有`manager=a-prime-executor`，`operation=Update`，`apiVersion=apps/v1`，`fieldsType=FieldsV1`，没有`subresource`；不使用固定索引。 这些记录中没有一个或更多是Plan至I/O。
   - `replace` 此处 `operation` 打开 `Apply`；
   - `remove` 其`f:spec/f:replicas` - **只有在** 校验的条目 此字段包含 **[ed。] 5.1]**。 如果所有权已经传递给另一个管理器(如迁移前的尺度)，`remove`则不包含：缺失路径的无条件的`remove`给出422和块K13(live，V5-01 )。 复制所有权不归还A′，其他人的记录不更改。

   亦无别变。 没有迁移，POST会离开`a-prime-executor/Update`的拥有者，任何后续的同一位管理者应用都会与自己(D1 )获得FieldManagerConflict。 POST机体中的显式`managedFields`是重制回`Update`，因此这不是绕行。 `test`失败 422未记录 `Foreign` /re-plan.更新在成功迁移之前没有计划。 **[ed。] 5.1]**"成功"——由FSM 09，而非HTTP 200：Attempt迁移正在验证，而`Succeeded`需要独立的Witness证据。 这些是前UID，spec 和保护的元数据，自己用`operation=Apply`录制的没有`f:spec/f:replicas`的唱片，并存储了其他人的唱片。 结果未确定叶片持有C5；同-Effect仅在协议NO_EFFECT之后重试。
3. **更新** – SSA 应用CR(§2.1)的**正规**模板，采用替代的摘要，不使用`spec.replicas`；3。 车体的UID + RV，`force=false`(§3 )。

**[ed。] 5.4，K15 - 由08.10.2026所有者接受] 招生-推定协议。** 命名空间 目标中不存在突变的webhook或MutatingAdmissionPolicy，匹配`apps/v1 deployments` CREATE或UPDATE政策。 这是[招生计划](../../../../handoff/ARCHIVE.zh-CN.md#b08-admission-scope-reviewer-2026-10-02.md) § 5 的 profile P\ * 的1。 违反条件的剖面图不保留：其中没有说明确切的突变区域(I01/I02)。 **[ed。] 5.13，澄清16.10.2026的所有人]** 条件也适用于`deployments/scale`和`deployments/status`子资源：它们写HPA和部署控制器。 招生适用于所有用户请求，包括`system:`账户和控制器管理器(文件Kubernetes；活的样本没有进行)，因此发件人没有例外。

- **基地 - A - 06**(型号为v0.33.0 / Kubernetes v1.37.0，一个节点)。 从JSONPatch到侧车的MAP在POST Create(201)和SSA更新(200)两种方式都将保存的对象更改了。 与意图的区别恰恰是侧车的形象。 因此，HTTP 2xx无法证明意图被记录下来。
- **H-MF.** 已执行的录入值在managedFields中记录为查询管理器字段：POST后为`a-prime-executor/Update`，SSA更新后为`a-prime-executor/Apply`。 在managedFields中，没有检测到录取突变。 只有通过比较存储对象和不可变的预定模板，才能检测。
- **[ed。] 5.5] 2的基础为A-07(MutatingAdmissionPolicy)和A-13(模拟网钩)。**，同型的v1.37.0配置图。 一种变异，从`oldObject`中去除`metadata.resourceVersion`或取代`metadata.uid`的变异使更新p。3带有 stale RV，是异形的UID或UID/RV，是一个远程并重现的目标，在当前对象上方成为记录。 为了再现的目的，录音会与另一个UID一起转到一个对象上。 SSA尸体的前提条件在突变收监后检查。 因此，如果违反K15，UID/RV规定的栅栏更新不予批准(G-ADM p.3招生计划；约束于`boundTarget.uid`，I18)。 Webhook 的配置没有显示它会改变的路径，所以“无害”的变异的webhook不能成为K15的例外。 同一UID/RV的`test` JSON 补丁操作在入院前计算，两次突变均被拒绝；在A-13中，这样的请求没有到达webhook。 这是用于选择线协议的数据：K13 协议没有改变。
- **边疆。** K15是支持配置的前提，而不是执行：A′不执行或验证。 2 - 6 P\ *(强制验证，RBAC，用于后置，探测器的剖面稳定性，干燥)仍然是候选。 服务器突变后下一次更新的行为没有被测试。


**[ed。] 5.5; K16 - 被15.10.2026的拥有者接受，编。 5.6] 获得收容设施的权利。** 创建，修改和删除`mutatingwebhookconfigurations`，`mutatingadmissionpolicies`，`mutatingadmissionpolicybindings`，以及验证2 P\ *的对象，只能是外部运行时间A′的主要对象。 没有A′身份(Controller，执行者，授权者)有这种权利。 这是3 P\ *录取计划§5。

- **基础。** K15是集群状态上的一个条件，即A′不控制，存货只在快照时刻(ADM-04，A-08)看到它。 A-07/A-13认为，违反K15会移除"栅栏更新"，因此这类物体的权利被以与写Deployment的权利相等的方式列入信任的数据库。
- **边疆。** K16缩小了编剧圈，但不排除A-08路线作为平台编剧。 剖面稳定性(4 P\ * )仍然开放，没有它，B3就不会打开。 A′ K16不测试或执行。


一个**[ed。] 5.7，由15.10.2026的所有人采纳] 核查规则 K15(AR-02 )。**的变异对象，其规则涵盖Deployment CREATE/UPDATE(受所有规则和约束，`*`和API在`matchPolicy: Equivalent`下等同)，被认为是匹配目标命名空间，直到一致排除：`kubernetes.io/metadata.name`标签上的`namespaceSelector`或者没有`apps` / `deployments`的规则。 配有`deployments/scale`，`deployments/status`或`deployments/*`的**[ed。] 5.13]**规则也是匹配的。 可修改的标签命名空间，`objectSelector`和通过身份，授权或对象领域和命名空间表达的标签不视为例外。 没有这一规则，该配置不合格(Protocol，BC-08.)。

在K13查询上起作用的**[ed。] 5.7，K18 – 由15.10.2026的拥有者采用) 第一个没有难以保留的依赖性的剖面。**录入政策和网络hooks不使用CEL `authorizer`，`namespaceObject`和设置(`paramKind` / `paramRef`)([AR-04 单位为](../../../../handoff/ARCHIVE.zh-CN.md#admission-continuity-reviewer-2026-10-15.md))在第一个配置中。 没有保持这种政策的概况。

- **基础。**的结果从RoleBinding，命名空间字段或param资源内容到之前的录入清单(ARV-02，CT-06/07，NOT，RUN)不等。 在间隔后置第一个配置文件时，保持这些依赖关系不变。
- **边疆。** K18缩小了剖面，但不能保证其他依赖的连续性。 候选人**K17型电力机车**(影响依附关系的权利 -- -- 主要K16)推迟。

**[ed。] 5.7，K19 – 由所有者 15.10.2026] 未经计划改变配置 – 事件。** 有效录入配置的改变，没有`change_id`和A′看到的有效的排水证书(指纹不匹配，读取错误，未知后端或依赖性，对认证失去信心) 将该地区翻译为SuspendedUntrusted([AR-05, AR-08](../../../../handoff/ARCHIVE.zh-CN.md#admission-continuity-reviewer-2026-10-15.md)；协议)：

- 发送和B3 停止；持久事件；以往受影响时代的证书不被接受
- 扣留，不允许重试；终审判决和标语不得重写；受影响间隔的确切范围和栅栏不予批准；
- 没有自动续约：新配置文件的可用性本身不会返回Open。 需要单独的回收程序(C5/Q6)，但目前尚未使用；该地区在此之前仍然关闭。

边界：K19是A′反应，而非平台禁用。 匹配指纹不能保证转向检测(A-08)，因此连续性仍然是信任的先决条件(AR-04 )。


**[ed。] 5.8，K20 – 被15.10.2026的拥有者接受] 招生概况的变更 - 仅待完成后期设置。** 在第一个剖面图中，有效的录用剖面图仅以[程序](../../../../handoff/ARCHIVE.zh-CN.md#b3-admission-change-protocol-implementation-2026-10-15.md)变化。 3):

- 闸门关闭新调度，B3在A′已核实集群的所有地区释放。
- 对于每一次可能逾期的请求，都有一份B09-proof完成清单。
- P0 从早期后期设置到排水的连续性说明
- P1的可用性通过经认证的名册加以确认，并针对每个实例；P1下的旧命令不重复使用。

接受价格：虽然至少有一个逾期的UNKNOWN请求，但无法按期改变集群的接纳情况。 应急平台变更 - K19事件。

**[ed。] 5.9]** 协议的作者在[ADR-2026-10-15-ADMISSION-CHANGE-GATE](ADR-2026-10-15-ADMISSION-CHANGE-GATE.zh-CN.md)中记录了所有者的决定("用你的方式"在自己的频道中)与暂停机制：向权威的PostgreSQL商店发送的门在标记交易中检查，并在I/O. Ed之前重新检查。 4 – 5协议只同步所有者决定([重试](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-adr-admission-change-gate-2026-10-15.md))。 根据机制和命令，来源是ADR，根据合同----K20。

- **边疆。** K20是设计解决方案，而不是执行。 存储，核查排水证书，间锁平台和回收(C5/Q6)不创建。 AC-01..。15和CT-01..。07 - NOT RUN  ⁇。 B3的稳定基础只有在实施和接受后才能被接受；在此之前，B3被关闭。

**[ed。] 5.12，K21–K23 – 所有人接受 16.10.2026] 实体集群的注册。** `target.clusterIdentity`(§2.1)通过认证注册被允许；细节，RG-01要求。08和RG-T1检查。T14在[登记要求](../../../../handoff/ARCHIVE.zh-CN.md#cluster-registration-reviewer-2026-10-16.md)中被允许。

- **K21 (英语)。** 在第一个剖面图中，名册通过单独平台角色下的商店条目通过`SECURITY DEFINER`认证，没有签名，在闸门锁下加一个仅日志的添加(谁，基地，摘要名册，版本)。 平台角色与任何A′的工作角色并不吻合，甚至连程序调用(K16)也没有被赋予。 主人公角色和平台角色是信任的；签名的名册是下一个简介的候选人。
- **K22 (英语)。** UID `kube-system`，TLS 或世代与注册是事件(`SuspendUntrusted`，K19)。 平台宣布的新一代(etcd修复，克隆) - 闸门关闭，需要新的资格，不恢复；所有主动集群绑定物去重新检查，未使用的旧世代标记被拒绝，消耗——分类结果未知。 在第一个剖面图中未检测到未宣布的etcd恢复。
- **K23 (英语)。** 更改的名册，其副本与平台认证的Apiserver相同，且不重新启动 -- -- CAS在闸门锁下，增加`roster_version`；与上一个版本的标记不消耗，也不作为禁用代发； `ConsumeDispatchUse`在同一锁下检查`roster_version`。 当重启，更改一组事件或未经证实的身份时，程序K20，当重启时没有经过证明的连续性时，K19。
- **边疆。** K21-K23 - 设计解决方案。 **[ed。] 5.13]**隔离的[SQL - 核心门](../../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md)(`0e9b83d`，[重试](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md))储存`roster_version`和`cluster_generation`进行准备和标记，在闸门锁下消耗时检查，并在PostgreSQL18.6上通过RG-T13/RG-T14——在合成场所，没有运行时间。 登记、UUID和字符串的发放、证书roster/TLS、不匹配检测器、退休地址和间锁地址(RG-05)不是； RG-T1…T12 — NOT RUN. K24为所有者所接受；仅暂停角色和打字观察在单独的符合部分`cc170b2`([自标](../../../../handoff/ARCHIVE.zh-CN.md#self-review-implementation-dispatch-gate-suspender-2026-10-16.md))中执行。 在基数`0e9b83d`中，权利合并；在添加剂002后，平台不会导致暂停。 未实施Detector/PEP和全面登记。

**[ed。] 5.13，K24 - 所有人接受 16.10.2026] 悬浮门组件 A′(SR-01 )。** 组件 A′，它看到集群不匹配( K22)，可以将门转移到 `SuspendedUntrusted`，但不会打开。 错误的停站只是值得的，而不是安全。 基部为[SQL revue - 核心](../../../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md) SR-01：一个不匹配首先看到打开会话到集群的组件。

- **角色(英语：Locus)。** A 单独的角色(如`pipeline_gate_suspender`)，具有单一的`SECURITY DEFINER` `suspend_untrusted`程序。 没有直接的DML。 没有名册、会员资格、`AbortChange`、`Resume`、`admission_epoch`和`roster_version`的权利。 该程序只提高了`gate_version`，并增加了`Incident`记录(仅用于添加)。
- **入口是输入的观察：** PhysicalClusterID，服务端点，预计并观测到UID `kube-system`，SPKI，以及化身，时间，会话参考。 赤裸的"悬浮"旗被偏移而无观察。
- **没有CAS超过`gate_version`。**过时的快照探测器不丢弃证书；在不确定的情况下，闸门仍然关闭。 多次打到关上大门只会增加一个事件。
- 重新获得资格后**只打开平台作用**(K19，K21)。 关闭权和开放权在这两种作用中都没有趋同。
- **本地拒绝的 PEP 执行器**在出现不匹配时，无需等待成功中止。 悬浮是整个集群的信号，而不是失败的条件。
- **接受风险。** 抓取的运行时间可以让闸门关闭(DoS)；它可以通过简单地停止发送请求来达到同样的目的。 后果受到事件日记，人工分析的限制。
- **强制性负SQL测试：**角色不改变名册，也不打开大门；不观察的呼叫被拒绝；使用过时的`gate_version`暂停仍然关闭大门。
- **边疆。** 在SQL核心`0e9b83d` `suspend_untrusted`中，目前只有`platform`角色可以随名册和生成变化而使用，观察只通过`mismatch`字段来验证。 Additive SQL - Slice `cc170b2` 执行单独的暂停-仅限作用和输入的观察，代表所有者进行自我审查；这不是独立的审查。 探测器和PEP没有。

K1的替代品：Deployment从Git中创建Argo，A′只拥有`image`。 拒绝：Argo自愈和A′写同一对象，没有`image`就无法创建，Deployment上的跟踪标记被ADR-G§3明文禁止。

<a id="2-спецификация-crd"></a>

## 2. 工作表 CRD

组`aprime.pipeline-tool.dev`(位置持有人，选择所有者，§9 - Q8)，类型`SecureWorkload`，范围`Namespaced`，一个served/storage版本的`v1alpha1`(ADR-G"未关闭"：在不兼容迁移前不需要转换webhook)。 现状——次资源。

**[第K2号决定]** CR与目标Deployment位于同一个命名空间；没有`target.namespace`球场。 这使得RBAC比命名空间强，并消除了CR(I01/I02)中外星命名空间的表示。 跨命名空间目标 - FUTURE。

<a id="21-spec"></a>

### 2.1 `spec`

| 字段 | 类型 | 义务。 | 变异性 | 意义和核查 |
|---|---|---|---|---|
| `target.clusterIdentity` | 字符串( `sha256:<hex>` ) | 对 | 不可改变 | **[ed。] 5.10, DGR-03]**稳定指纹是一个注册的**物理状态**身份集群(`PhysicalClusterID`来自认证注册平台，I06)，而不是一个单一的服务端点。 登记将它与有效endpoint/backend/route及其TLS身份(CA/SPKI)，AR-06(a)的正式认证名册联系起来。 Controller将其与其Observe/MutateOwned会话所绑定的特征相比较：服务端点会话必须包含在这个注册的名册中，并有确切的TLS绑定。 服务端点在名册外，装订模棱两可或不匹配_`Rejected/ClusterMismatch`。 一个集群的两个地址给出一个单一的值；一个地址不会产生第二个集群。 库贝config上下文，URL和UID，从未经验证的服务端点读取，此处不包含。 Ed。5.9：" 服务端点 + CA/SPKI 摘要 " ----据它称，一个集群的别名会给出不同的值，不同的门和位置。 **[ed。] 5.12]**发行，卡农线和名册变更 – K21–K23和[登记](../../../../handoff/ARCHIVE.zh-CN.md#cluster-registration-reviewer-2026-10-16.md) RG-01。08。 **[ed。] 5.13]**卡形 - RG-02：`sha256:` + 64 六键符号在下型从SHA-256(`"a-prime/physical-cluster/v1\n" + store_uuid + "\n" + physical_cluster_id`)，UUID在下型与连字符。 字符串在注册时计算一次，并存储在UUID(§7)旁边。 Controller允许CR在UUID中通过精确的搜索注册，而不是通过计算网络上可见的内容来定义；不允许其他拼写(如大写中的hex)。 更改名册、证书或地址不会改变行。 |
| `target.deploymentName` | DNS-1123 名称 | 对 | 不可改变 | 确切名称为apps/v1 Deployment 在命名空间 CR中。 |
| `target.container` | DNS-1123 标签 | 对 | 不可改变 | 精确容器；必须在`workload.template`中存在。 |
| `artifact.image` | 没有标签的字符串 | 对 | 可变 | OCI 存储器。 |
| `artifact.digest` | `sha256:<64 hex>` | 对 | 可变 | Pin by 摘要 (I09 )。)。 电路禁止标记。 |
| `workload.replicas` | int32 ≥1 | 无 | 在v1alpha1中不可改变 | 只创建( body POST )。 如果命名空间在此Deployment上拥有HPA，则创建时会忽略字段。 **[ed。] 5]** 迁移 K13 删除 A′ 所有权 `spec.replicas`，如果它仍然存在。 5.1)，更新不包含该词(参见§3)。 |
| `workload.selector` | labelSelector(仅限matchLabels) | 对 | 不可改变 | Deployment选择器(Kubernetes已经使其不可改变)。 |
| `workload.template` | 受PodTemplate限制 | 对 | 在v1alpha1中不可改变 | 根据允许列表§9 - Q3允许的子集。 `image` 目标容器替代品 A′ 从 `artifact`；其他容器的图像必须用 摘要 (其他情况) I09 绕过侧车)。 |
| `request.clientRequestID` | 字符串，1 – 128，`[A-Za-z0-9._:-]` | 对 | 随其他字段的每个变化而变化。 | CI/ 启动者指定一个独特的 ID (ADR 28.09 完善 1)。 包括在`specDigest`中。 **[K8]**在ControlDomain内部是独一无二的，由单张Operation(§4.1)使用。 |
| `release.sourceRevision` | 字符串 (Git SHA-1/SHA-256 ) | 对 | 可变 | 审计编组`artifact.digest`的应用程序的源代码。 授权核查的数据，而不是证据(ADR-G§4)。 CR不能指定对包含CR本身的配置承诺的审计(§5.1，§9 - Q9)。 |
| `release.authorizationLocator` | 字符串，稳定ID(`[A-Za-z0-9._:/-]`，256) | 对 | 可变 | **[K12]** 一个稳定的释放授权标识符在承诺建立之前就已知道，并且独立于摘要信封。 信封位于其上(§5.4)，其准确的摘要在接受时固定在商店。 **没有。**是`specDigest`的一部分。 仅改变定位器 - § 4.3。 |
| `transport.profile` | enum `direct_mtls`  ⁇  `tor_exit_tls`  ⁇  `tor_onion_mtls`  ⁇ | 对 | 可变 | 用户选择； Advisor不改变，禁止倒置(AGENT-CONTEXT )。 |
| `deletionPolicy` | enum `Retain` `Decommission` 键 | 不，默认`Retain`。 | 仅可变换的`Decommission→Retain` | 见§6。 现有CR → `Rejected/PolicyEscalation`中的过渡`Retain→Decommission`(需要新的CR和授权)。 |

CRD验证(OpenAPI + CEL + `x-kubernetes-validations`)：不可改变的字段 `self == oldSelf`；摘要格式；4。 `target.container`？`workload.template.spec.containers[*].name`；模板中目标容器中缺少`image`。 **CRD计划是方便和早期失败，而不是信任边界。** Controller重复所有对已读字节的检查(CR可以来自一个已禁用验证的客户端，也可以来自一个较旧的版本的CRD)。

**Canonical 摘要 光谱** (`specDigest`)：来自`spec`的JCS(RFC 8785)没有`release.authorizationLocator`。 它被用于减值键(§4)，放行授权(§5)，以及证明的上游(ADR-A)。 `specDigest`包括`request.clientRequestID`，因此更改ID请求总是改变摘要。

<a id="22-status-status-subresource-пишет-только-a-status-adapter"></a>

### 2.2 `status`( 状态子资源；只写 A′ 状态适配器)

| 字段 | 谓曰。 |
|---|---|
| `observedGeneration` | 余田所补之生成。 健康不是为过时的一代人发布的(ADR-G§2，P09)。 |
| `operationID`, `effectID`, `attemptID` | 权威商店的标识符；关联性，而不是证明。 |
| `conditions[]` | `Accepted`，`Progressing`，`Verified`，`AttentionRequired`，`Rejected`(ADR-G § 2)配音为`observedGeneration`，`reason`，`message`。 |
| `attestation.digest`, `attestation.ref` | 摘要和参考当代的DSSE信封`VerifiedOutcomeAttestation`。 |
| `boundTarget.uid` | UID Deployment 从 BoundTarget (在 I18 之后)；丢失，直至第一个验证的 Create。 |

阿尔戈·卢阿健康(ADR-G§2)：`Rejected`−退化； `AttentionRequired` − 已降解； UNKNOWN/Progressing —— 进展； `Verified=True` **和** `attestation.digest`不是空的 **和** `observedGeneration == metadata.generation` → 健康；否则进步。 状态 - 给操作员的提示； CI只信任离线验证验证(ADR-A )。

认证描述了Operation /Attempt，以及Attempt中记录的`authorizationDigest`在发送时(§6.2)而不是生成CR。

<a id="3-таблица-владельцев-полей-p01"></a>

## 3. 外地所有者表(P01)

字段管理器 A′ 执行器：`a-prime-executor`(单)。 Argo CD只控制`SecureWorkload`(spec)，在Deployment上没有跟踪标记。

| 对象/字段 | 作家 | 何时 | 机制 | 拒绝/冲突 |
|---|---|---|---|---|
| `SecureWorkload.spec` | Argo CD(来自Git)。 | 同步 | 应用CR | — |
| `SecureWorkload.status` | A′ 状态适配器 | 存储后同步 | 状态子资源，可重复记录 | 重复录制不创建Effect。 |
| `SecureWorkload.metadata.finalizers[aprime…/lifecycle]` | A′ Controller | 将Operation记录在库存中后，在发送许可之前(§6.1) | JSON 在`metadata.uid`和`resourceVersion`上带有`test`的补丁 | 见§6.1 |
| Deployment – 创建中的全部对象 | A′ 执行器 | `AbsentTarget` | Kubernetes **创建**(POST，而非SSA)，I04 | `AlreadyExists` → re-read/re-plan; 禁止创建的SSA (§1，ed.)。 5) |
| Deployment `metadata.managedFields[manager=a-prime-executor]` **[ed。] 5，K13] (中文(简体) )。** | A′ 执行器 | 创建后，将另设一个 Effect | JSON 补丁：`test` UID/RV / 所有专有记录(由manager/operation/apiVersion/fieldsType / 无子资源选择)，`replace` → `Apply`，只有具备时才有`remove` `f:spec/f:replicas` (编)。 5.1) | `test`没有通过 422 没有录音 `Foreign` /re-plan 没有重复 |
| Deployment `metadata.labels[aprime…/owner]`(稳定所有者标记) | A′ 执行器 | 创建 | 已创建 | 标记 1 不证明所有权( I03 ) |
| Deployment `metadata.annotations[aprime…/operation]` | A′ 执行器 | Create/Update | 请求正文 | 伪造的关联性(ADR-A) |
| `spec.template.spec.containers[name=target].image` | A′ 执行器 | K13 之后的`OwnedTargetSnapshot` | **[ed。] 5]** SSA 应用 **正规** 模板 CR 不使用 `spec.replicas`，并配有新的 摘要； `force=false`，场经理`a-prime-executor`，机体中UID+resourceVersion(I05)。 禁止最小的图像唯主体：SSA移除对省略字段的拥有(活性：422或字段去除)。 模板的剩余字段由**一样**重新批准；全体不赋予修改它们的权利(K1)。 | `Foreign` / `AttentionRequired`，无武力 |
| `spec.replicas` | 只创建 A′；然后是 HPA 或者没有其他人 | 创建 | 在 POST 的正文中创建；如果 K13 仍然在 A′( Ed.) 中，拥有会删除它。 5.1) | A′从未在SSA更新中包含一个字段。 Guard/PEP和序列器拒绝更新机构从`spec.replicas`到发送。 **[ed。] 5.2]**服务器冲突不为此禁令所取代：规模记录只传输**已存在的**所有权。 Live：缩放为K13，而字段为A′，将其转移至规模管理器，与字段同步更新则会得到FieldManagerConflict与`hpa-controller`(裸体测试环境)。 K13 离开字段后，没有所有者，并带错字段的更新( HTTP 200)，将数字覆盖到下一次同步的 HPA( kind v1.37.0，real HPA，`TestHPAKeepsReplicasAcrossK13Update`)。 不包含字段的更新保留了当前值。 当没有K13的字段被降低时，SSA将复制品重置到默认值(2 → 1，HTTP 200 )。 |
| `metadata.ownerReferences` | **没人**(禁止所有者放置CR) | — | — | 在CR → `Foreign`上存在ownerReference(否则，GC在去除CR时会消除工作量，ADR-G § 3)。 |
| 其他字段 Deployment | A′ 创建；在此之后无人 | — | CR 模板字段的**[ed。] 5]** A′ 在每次更新中重现相同的值 | 在A′被外部管理器更改后，在下一个更新上给出FieldManagerConflict而不写入(live)_`AttentionRequired`的字段；与绑定(P09)相比，模板外的字段被检测到，不自动视为`Foreign`。 |

P01检查：Argo自愈启用，A′更新的图像 → Argo不翻转(不管理Deployment)；外部管理者写`image` → A′ SSA 与`force=false`冲突，前往`AttentionRequired`，不覆盖。 **[ed。] 5]** 附加：外部更新更改模板字段( 如侧车图像) ~ 更新 A′ 得到 FieldManagerConflict，不翻转；创建 ~ `AlreadyExists` 不写时忙碌名称； K13 保存 `spec.replicas` 通过规模曝光后更新。

<a id="4-поток-watch--operation-и-дедупликация-p03-p07-p08"></a>

## 4. 观察溪流~Operation与分化(P03，P07，P08)。

每个事件的监视适配器(驾驶)CR构建`IntentKey = (clusterIdentity, namespace, cr.uid, cr.generation, specDigest, clientRequestID)`(ADR-G"内置架构"，接受)，并引起同步`SubmitIntent`。 授权(§5)由公认意向记录的**在此之前**核实。

<a id="41-идентичность-operation--решение-кандидат-к8"></a>

### 4.1 身份 Operation - [可根据第K8号决定]

ADR-G需要1个`IntentKey`来生产1个Operation。 合同增加了更严格的存储规则：**`clientRequestID`在ControlDomain内部和可支配性上是独一无二的。**。 第一次成功的接收会用`UNIQUE (control_domain_id, client_request_id)`和`UNIQUE (control_domain_id, authorization_digest)`创建了串式`accepted_intents`，并附着在它的`cr_uid`，`first_generation`，`spec_digest`，`principal`上。 之后所有带有相同请求的ID事件都与本行(§4.2)作比较。 因此，在另一个CR，另一个命名空间上或重现后重放同一对“光谱+授权”被存储拒绝，而不仅仅是通过实地比较。

<a id="42-правила-сопоставления"></a>

### 4.2 比较规则

`last_accepted`是最后为这个`cr.uid` Operation通过的。 " 未发出 " 是指：Attempt 此处 Operation 拥有 `may_have_been_sent`。

| # | 事件CR | 决定 | Operation / Attempt | 接受发送 |
|---|---|---|---|---|
| R0 | `metadata.deletionTimestamp` 或 `metadata.finalizers` 已经改变( 生成可能相同) | **相对于R1 – R8的优先权**: §6 | §6 | 禁止不发货 |
| R1 | 重复相同的 `IntentKey`( 重排、 重播、 重启监视) | 相同的`operation_id`号 | 无变化 | 无更改；无第二个Effect |
| R2 | 只更改了 `metadata.labels` / `metadata.annotations`，前生成，不适用 R0 | 忽略 | 无变化 | 保持不变 |
| R3 | 新一代，新`clientRequestID`(意为新`specDigest`)，验证 | 新设 Operation /Effect (重新规划，I19) | 上一个 Operation：未发出 __________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________________ `Cancelled` (上级)；派遣 —— 分类/核查，无新的 Attempt 已收到 | 新 - 使用寿命周期后(§6.1) **和** 当放置没有活动`placement_hold`(§7，C5)时 |
| R4 | 新一代，相同的`clientRequestID`，另一个`specDigest` | 新一代的`Rejected/RequestIDReuse` | 前Operation：未发出 `Cancelled`(目前希望的状态不再授权意图)；仅发出 分类 | 禁用内容 |
| R5 | 新一代，同为`clientRequestID`，同为`specDigest`(仅更改为`authorizationLocator`)。 | `Rejected/AuthorizationLocatorChanged`(§4.3，K7')： | 原：未发送 `Cancelled`；仅发送 分类 | 禁用内容 |
| R6 | 返回先前使用的配对(A_B_A：请求前Operation的ID和摘要，但`last_accepted`不同)。 | `Rejected/RequestIDConsumed` | 旧Operation不会复活。 `last_accepted` 至 R4 | 禁用内容 |
| R7 | 相同的`clientRequestID`或者在另一个`cr.uid`上相同的授权(重制，另一个命名空间中的CR副本)。 | `Rejected/AuthorizationReplay` | 没有创建新的Operation。 | 禁用内容 |
| R8 | 以新的 ID 请求和新授权重现 CR | 新建Operation | 之前的BoundTarget不是自动继承的。 K3(§5.3) (中文(简体) )。 | K3 车次 |

状态适配器写`operation_id`结果单调；状态更新的丢失不会改变权威存储。

<a id="43-смена-только-authorizationlocator--решение-кандидат-к7-первый-профиль"></a>

### 4.3 只更改`authorizationLocator` - [可指定决定K7，第一简介]

第一个剖面图采用了协议中提议的严格变体：**新的授权是新的ID请求。**世代，其中只有定位器已经改变，得到`Rejected/AuthorizationLocatorChanged`(R5 )。 之前的Operation，如果不发出，则取消(`Cancelled`)：当前想要的状态CR不再表示接受的授权。 调度的Operation仅可供分类使用。 `notAfter`在Operation排队进行重新检查(§6.2)，将Attempt `Cancelled`给予标记，Operation `AuthorizationExpired`失败；需要一个新的请求。

后果：一个Operation就是一个授权。 不需要`operation_authorizations`，`authorization_digest`字段和`accepted_intents`中的信封字节就足够了。 ADR-G规则“一个`IntentKey`-一个Operation”的例外是不需要的。

变体K7(无新Effect，2版的防伪更新)被推迟。 需要确定新信封B如何接收自己的GuardDecision/AuthorizedCommand而不是A发布的解决方案，并证明`Attempt.authorization_digest`不会在标记后改变。 返回是另外一项合同变更。

<a id="5-release-authorization-p02-p08"></a>

## 5. Release授权(P02，P08)。

ADR-G§4(通过)要求与principal/release权威，精确修订，摘要意图，精确目的，`client_request_id`和运输相联的可核查记录；承诺签名和Argo跟踪不构成这一证据。 P08额外需要CR UID/generation检查到发送。

<a id="51-формат--решение-кандидат-к4"></a>

### 5.1 格式 - [设计决定 K4]

内置 Statement/v1 输入 DSSE (截至2007年6月30日) ADR-A，但是一个单独的 `predicateType` `…/release-authorization/v1` 和单独的 TrustDomain `release_authority` 与自己的时代/轮调/撤销)。 主题 - `artifact.digest`。 强制性上游领域是：`principal`，`releaseAuthorityKeyID`，`authorizationLocator`，`sourceRevision`，`intentRevision` 和 `configRepository` (§ 5.1a)，`specDigest`，`clusterIdentity`，`namespace`，**`resourceName`** (名称) CR)，`deploymentName`，`container`，`clientRequestID`，`transportProfile`，`notAfter`，`action` (`deploy` | `decommission`)。 可选的`expectedDeploymentUID`字段仅用于接受现有的Deployment(§5.3 )。

**为什么UID和生成CR不包含在这个签名中** 选取的单步格式，在CR 应用前发布。 UID 在您第一次创建时指定一个API服务器，在您更改光谱时指定生成，所以它们还没有在这个签名中。 双步格式(Creative over the known UID 之后的第二个签名)是可能的，但在第一个配置文件中没有选择。 对UID/generation的绑定在接受时由可信赖的寄存器(§4.1)制作，在发送前进行重新检查(§6.2)。

**校长**取自密钥注册号`release_authority`：`releaseAuthorityKeyID`显示在注册主机上，上游字段`principal`必须与其相等。 校长并非来自ServiceAccount Argo，承诺书作者或CR的说明。

<a id="51a-ревизии-и-порядок-выпуска--решение-кандидат-к12"></a>

### 5.1a 审计和发放程序——[可根据第K12号决定]

hash Git - committee 取决于树，因此也取决于CR的内容。 因此有两个自引用：R 承诺中的CR 无法包含 R，而 CR 无法预装一个 摘要 的 信封，该信封会标志 R ( 摘要 记录更改 R)。 如果摘要被写回CR，将信封转移到OCI不会移除第二个自链接。

因此：

1. `sourceRevision` - 修改应用程序的源代码；在承诺之前就已知道，用CR和上游写成。
2. `intentRevision`是包含CR的`configRepository`配置寄存器的一个承诺R。 CR不拼写。 Release权威标志他的**后继**创作R。
3. CR只包含`authorizationLocator`，是承诺前选择的稳定的ID。 摘要信封不是用CR写成的。
4. 命令：作者创建R 配有CR → 释放权限获得R，独立检查CR沿途`crPath`至R，计算`specDigest`并签注R + `specDigest` + 主机+ 确切目的+请求ID + 运输 → 信封在`authorizationLocator` → 阿尔戈从R 中应用CR。
5. 授权者(§ 5.2)验证从API读取的`specDigest` CR等于签名。 这证明授权的**内容**被使用，但不能证明Argo同步R：相同的字节不能证明因果源。 Argo的同步审计信息仍然是数据(ADR-G § 4)。 某个同步的起源的证据在第一个剖面之外。

拒绝由所有者确认：ADR-G§1在CR中列出了“授权审计识别符”和“可核查授权的参考”。 这里的第一个角色是`sourceRevision`，第二个角色是`authorizationLocator`，R配置的修改只在已签名的上游。

<a id="52-проверка-authorizer"></a>

### 5.2 验证器

授权者(逻辑组件Controller，ADR 28.09溶液4)到GuardDecision：

1. 仅通过守护联系人Effect§5.4接收信封字节；禁止直接网络访问授权器。 信封，其上游的`authorizationLocator`与定位器CR不相吻合，_`Rejected/Unauthorized`。
2. 以固定捆绑的`release_authority`，时代和撤销键来检查DSSE，由ClockPort来检查`notAfter`。
3. 按类别而不是与CR的普世平等来检查上游域：
   - **CR - 可比较** 读数的精确等值 CR 和计算值：`specDigest`，`namespace` (= `metadata.namespace`)，`resourceName` (= `metadata.name`)，`clusterIdentity`，`deploymentName`，`container`，`clientRequestID`，`transportProfile`，`sourceRevision`，`authorizationLocator`，主题= `artifact.digest`。 普通CR的`action=deploy`；
   - **信任和时间** – `principal` 和 `releaseAuthorityKeyID` 关键登记册上 `release_authority` (P。2，§ 5.1)，`notAfter` 打开 ClockPort；
   - **仅签名** – `intentRevision`和`configRepository`使用发布协议§5 1a(格式，`configRepository`来自允许列表ControlDomain)进行检查。 用CR字段或/status Argo注释，它们就是**不作比较**，没有签名的注释不能取代它们。
   - `expectedDeploymentUID`根据§5.3。
4. 在一次交易中，商店记录`accepted_intents`(§4.1)与`authorization_digest`和信封字节。 违反UNIQUE + R6/R7.

`Rejected/<причина>`和调度的任何区别。 保存的信封字节，而不是通过链接重新下载，用于在发送前重新检查，并掉入上游`VerifiedOutcomeAttestation`作为摘要。

<a id="53-recreate-и-перенос-binding--решение-кандидат-к3-уточнено"></a>

### 5.3 重构和链接传输——[可设计决定K3，精细]

新`cr.uid`总是给你新的Operation，并且需要新的授权(R7/R8 )。 继续控制绑定在远程CR上的Deployment，只允许同时：

1. 前CR从`Retain`中移除，存储记录的`retained`，BoundTarget已失效
2. 新授权包含的`expectedDeploymentUID`相当于解除约束的UID(释放权限明确允许接受这个特定对象)。
3. 新鲜的OwnedTargetSnapshot与失效的集群身份绑定，UID，所有者标记和容器(I03 )同时存在。

目标被归类为`Foreign` → `Rejected/TargetNotAdoptable`。 `expectedDeploymentUID`在没有Deployment → `Rejected`(预期接受和无目的；隐含的创建被禁止)的情况下。

<a id="54-получение-envelope--отдельный-guarded-contact-effect--решение-кандидат-к11"></a>

### 5.4 获得一个信封 - 单独的卫士联系人 Effect - [可指定决定 K11]

AGENT-CONTEXT(Protocol，4)：任何外出获取或信任的查询都是单独的守护Effect，其写-ahead Attempt和联系预算预留为I/O网络(I12，I15)。 部署Guard正在等待授权检查，因此，取回通行证是**属于自己**最低Guard周期，而不是部署Guard：

1. 监视适配器用存储 Operation 的 `(control_domain_id, authorization_locator)` 密钥对 `FetchReleaseAuthorization` 进行注册；重复事件不创建秒。
2. Fetch Guard只允许在许可列表ControlDomain上显示`authorization_locator`到确切位置(注册/存储/路径)和路由时请求。 来自CR的任意URL不被接受。 对联系预算ControlDomain和安置情况进行检查。
3. Attempt 储备预算，并将`may_have_been_sent` 写入I/O.
4. 适配器只提出一个请求 禁止超出允许列表的重定向，路由更改和隐藏重复；其中任何一种都是Attempt豁免。 超时或标记后的悬崖为结果未确定(请求可以去掉)：对于I14和FSM 09，同一获取Effect的新Attempt只有在协议NO_EFFECT之后才能被允许；新鲜的Guard和免费的预算不会替换。 单独的一个新的联系人Effect是基于一个明确的规划规则，它有自己的预算支出，而没有宣布NO_EFFECT的先前结果。
5. 由此产生的字节与sha256一起存储；在§5.2中的进一步验证则下线。 信任捆绑`release_authority`是局部固定的；它的更新是一个单独的SecurityOperator程序，而不是这个线程中的网络查询。

边界：从未经核实的CR中获取的，可以花掉联系预算 — — 这是可用性风险(如B12)，而不是安全风险；预算防止一个CR耗尽别人的安置。 已核实信封的本地缓存不能证明原始的获取是有限的；因此，获取的Attempt日志被保留。 获取路径(分离控制平面路径或`transport.profile` CR)为§9 - Q11。

<a id="55-негативные-тесты-кандидаты"></a>

### 5.5 负面测试(候选人)

异形本主；同一修订，其他目标；同一摘要，另一`clientRequestID`；其他运输；其他名称CR；过期的`notAfter`；撤销放行权限密钥；签字的Git未经放行许可而承诺；假修订注释。 单独使用SW01：授权CR U1/G1，为U2/G1 → R7 提供相同的有效载荷；为U1/G2与另一个规格的R4；重复事件U1/G1 → R1，为相同的Operation。 § 5.4：在许可列表外定位 ~ 没有网络请求；已用尽的接触预算 ~ 获取 Attempt 不保留；重定向到另一个主机 ~ 拒绝没有第二次请求。

<a id="6-удаление-prune-и-finalizer-p04"></a>

## 6. 清除、排泄和终结器(P04)

终结器 `aprime.pipeline-tool.dev/lifecycle`.

<a id="61-закрепление-lifecycle-до-dispatch--решение-кандидат-к9"></a>

### 6.1 确定发送的生命周期 -- [可设计决定K9]

接受意向和接受发送是分开的。 Operation经过`Accepted` → `LifecyclePinned` → (Effect /Attempt 超过FSM 09 )的状态。

1. 商店交易记录Operation在`Accepted`中。 这样的Operation**没有**可以在`Reserved`中得到Attempt。
2. Controller将终结器 JSON 补丁与操作的`test /metadata/uid` = `cr_uid` 和 `test /metadata/resourceVersion` = 读取版本。
3. 补丁结果：
   - 成功 – 交易商店：`LifecyclePinned`，写`pinned_resource_version`；
   - `409 Conflict` → 重读 CR；如果UID 和 `specDigest` 是以前的，而 `deletionTimestamp` 是空的，请重复补丁( 限定为后退)；否则应用 R0 (优先级)，然后是 R3/R4。
   - `404 NotFound`或另一个UID(`test`未通过) → Operation `Cancelled`(校正：发送前取消记录，不保留Attempt)；4。
   - `deletionTimestamp`已经安装(API服务器禁止将新的终结器添加到可移动对象) → `Cancelled`。
4. 针的序列化，调度和清洁由弦式`cr_lifecycle(control_domain_id, cr_uid, state)`设置，与状态`pinning` `pinned` `releasing` `released`。 平，发件交易(§6.2)和清盘取其`FOR UPDATE`。 Dispatch需要`pinned`；从`releasing` / `released` 中不可能得到针头。
5. 在1和3步骤之间的Controller失败后恢复(patch可能已经通过，`LifecyclePinned`记录丢失)。 首先，身份商店(I16)被检查：如果一个不可用，空的或者别人的商店没有与终结器发生任何动作，终结器仍然存在。 然后说：
   - `Accepted`中的Operation表示`cr_uid`，终结器是，`deletionTimestamp`是空的  ⁇ 写`LifecyclePinned`(重现)；
   - `Accepted`中的Operation，CR被删除 – 一个交易：Operation `Cancelled`，`cr_lifecycle` – `releasing`；只有在承诺撤回终结器后，再撤回`released`；
   - Operation (单位：千美元) `cr_uid` 在已核实的商店里，交易真的没有 ~ 创建 `cr_lifecycle` 输入 `releasing` (禁止以后的 pin/accept 因为..。`cr_uid`)，则 终结器 被删除。 在未经测试的商店中，清理从来不是空样本输出的。

或者，在写入Operation前设定终结器。 拒绝：终结器可能随后出现在CR中，授权者拒绝，另一个清洁分支出现。

<a id="62-транзакция-dispatch-и-отмена"></a>

### 6.2 交易和注销

在交易前，发送Controller通过央视会话读作CR：UID = `cr_uid`，`deletionTimestamp`为空，其自己的终结器存在，`specDigest`当前一代=摘要 Operation。 Attempt `Reserved → Cancelled` 不启动调度。 此读取是附加的检查，而不是串行化：在可能后删除CR。 取消和发送之间的序列化仅通过封堵Operation线来设定。

Attempt `Reserved → Executing` 过渡(记录`may_have_been_sent`，I12)在一次交易中执行：

1. 取`SELECT … FOR UPDATE`字符串`cr_lifecycle`和Operation，并检查：`cr_lifecycle.state = pinned`，`LifecyclePinned`，`cancel_requested = false`，Operation没有被替换。
2. 检查scope/epoch/lease(§7，第4段)和没有活动`placement_hold`(§7，第C5段)；4。
3. 重新检查当前保存的信封 信任纪元 `release_authority` 和 `notAfter` 打开 ClockPort；已过期 __ Attempt `Reserved → Cancelled/AuthorizationExpiredBeforeDispatch`，回顾 `Reserved → Cancelled/AuthorizationRevokedBeforeDispatch` (FSM 09 不允许 `Reserved → Denied`标记没有写入，Operation 接受单独的 `AuthorizationExpired` / `AuthorizationRevoked` 拒绝，重复 - 只有新请求 ID； **[ed。] 5.3，候选人K14，未接受]** 有效储备。 本测试过期时考虑并封装，封装有`notAfter − t < validity_margin`，封装有GuardDecision，过期日减`t`小于`validity_margin`。 `t`是本次交易中ClockPort的时间。 结果相同：`Reserved → Cancelled/AuthorizationExpiredBeforeDispatch`(或根据其协议GuardDecision失败)，标记不写。 `validity_margin` > 从标记写入到使用站点门的预期时间 PEP(§6.2)，由配置设置，而非执行器。 目的只有**可负担性**：较少有分支"标记录制，PEP拒绝准时"，之后按C5到B3来删除任何内容。 **没有**股票排除了标记和PEP之间过期(暂停，GC，崩溃，时钟解除同步)，**没有**是C5的证明，不允许用"执行器"一词去掉持有；4。 PEP保持自己的截止日期检查，没有股票。 `t`的来源和与数据库时钟的匹配是打开的B13；在其决定之前，候选人不被接受。
4. 然后用`dispatch_epoch`，`authorization_digest`和摘要 AuthorizedCommand来写`may_have_been_sent`，并创建`placement_hold`(§7)。 这些Attempt字段一经写出，就保持不变。

在写入执行器标记后，PEP执行公认协议的**完全使用场地大门**(AGENT-CONTEXT，协议10，"密钥泄露"，签名验证 Witness at PEP)；3。 I07，I09 – I11，I21，I31)，而不仅仅是时代检查：

- AuthorizedCommand与这个Attempt的准确的摘要计划，会话，先决条件和`authorization_digest`相关。
- GuardDecision没有在ClockPort上过期，表是信任的。
- 会话的MutateOwned能力和集群身份与计划相匹配。
- scope/holder/lease/epoch是当前(§7§4不写)；
- ArtifactAuthorization 和 信任纪元 域 `artifact`，`release_authority`，`witness` 时空，密钥未撤回；
- 对于更新，现有装订的签名Witness证据由PEP对照固定捆绑独立核实；数据库中`valid`的记录不足。

如果在标记后PEP失败，则Attempt不通过"执行者"本身来宣布`FailedNoEffect`：它通过通常的分类(Verifying/Indeterminate/Reconciling)，作为任何Attempt与`may_have_been_sent`的分类。

取消(CR，R3/R4/R5)是使用同一锁并放入`cancel_requested = true`的交易：

- 否则 Attempt 已经 `may_have_been_sent` → Operation 和 Attempt 输入 `Reserved` → `Cancelled`
- 如果有 + 取消只禁止 **新设** Attempt；当前通过 Verifying/Indeterminate/Reconciling 超过 FSM 09。 Kubernetes 请求不溯及既往被撤销。 Kubernetes围栏不承诺(I17 )。

<a id="63-удаление-cr"></a>

### 6.3 删除CR

| `deletionPolicy` | CR的去除(包括： (阿戈普鲁纳语) | 终结器的退出 |
|---|---|---|
| `Retain`( 默认) | §6.2中的取消。 将所有Attempt分类后：存储Operation → `retained`，BoundTarget被关闭(Deployment遗存，所有者标记遗存)。 | 在将`retained`和最终结果或`AttentionRequired`记录后，每个Attempt与`may_have_been_sent`。 `AttentionRequired`不自动删除终结器 (§9 - Q6 )。 |
| `Decommission` | 单独的守备Effect `Delete`(删除 – THESIS中的FUTURE/OUT，AGENT-CONTEXT)需要**单独**与`action=decommission`的放行授权；没有它 → `AttentionRequired`，Deployment不删除。 | 经核实缺勤(ObservationWitness)或操作员程序后。 |

普鲁纳语本身并不授予权力(ADR-G§3)。 对于THESIS，只允许使用`Retain`。 v1alpha1计划中的`Decommission`接受，但Controller总是回答`AttentionRequired/DecommissionUnsupported` – **[第K5号决定]**，这样CR格式不会在以后更改。

修补前的倾角 终结器 (API 服务器已删除 CR – 看着删除或下一步得到 NotFound → Operation `Cancelled` 以§为单位 6.1 p。3。 CR的缺失目前不是已经发送的Attempt的NO_EFFECT的证据：由于发送需要`LifecyclePinned`，因此在这种情况下没有这样的Attempt。

<a id="7-scope-lease-epoch-cas-p03-i12-i16-i17-i24--решение-кандидат-к6-уточнено"></a>

## 7. 范围，租约，划时代，CAS(P03，I12，I16，I17，I24)——[可批复第K6号决定，提

密钥(ADR-G“缩放”，接受)； ARCHITECTURE-REPORT §4/§9):

- `ControlDomain`是一个行政区域：一个安装了A′，它的信托捆绑和存储UUID(I16)。 THESIS: 1. 工作进程从配置中接收`control_domain_id`，并在发射时与商店核对。
- `Placement` – `(clusterIdentity, namespace, deploymentName)`；一个精确的目标。 在ControlDomain中独一无二。 **[ed。] 5.10]** `clusterIdentity`是一个物理集群(§ 2.1)，所以两个地址上可以使用的一个目标就是一个放置。
- `CoordinationScope`是工作进程。v1alpha1竞相竞争的单位：每个范围(K6)完全一个放置，整个范围被重新分配。

表格的缩写( TARGET，不迁移；语法 PostgreSQL 16 )：

```sql
control_domains(
  control_domain_id uuid primary key,
  store_uuid uuid not null unique);

coordination_scopes(
  control_domain_id uuid not null references control_domains,
  scope_id uuid not null,
  epoch bigint not null default 0,          -- растёт при каждом claim
  holder_worker_id text,                    -- NULL = свободен
  lease_expires_at timestamptz,             -- время БД (clock_timestamp), не worker
  version bigint not null default 0,        -- CAS
  primary key (control_domain_id, scope_id),
  check ((holder_worker_id is null) = (lease_expires_at is null)));

physical_clusters(                          -- [ред. 5.11] удостоверенная регистрация, родитель gate (§2.1)
  control_domain_id uuid not null references control_domains,
  physical_cluster_id uuid not null,        -- выдаёт регистрация; не hash endpoint/roster
  cluster_identity text not null unique,    -- [ред. 5.13] RG-02, вычисляется один раз, неизменна
  state text not null default 'active'
    check (state in ('active', 'retired')), -- [ред. 5.13] RG-08; строка не удаляется
  primary key (control_domain_id, physical_cluster_id));

placements(
  control_domain_id uuid not null,
  placement_id uuid not null,
  scope_id uuid not null,
  physical_cluster_id uuid not null,        -- [ред. 5.11] вместо cluster_identity text
  namespace text not null, deployment_name text not null,
  primary key (control_domain_id, placement_id),
  foreign key (control_domain_id, scope_id)
    references coordination_scopes (control_domain_id, scope_id),   -- C2
  foreign key (control_domain_id, physical_cluster_id)
    references physical_clusters,           -- [ред. 5.11]
  unique (control_domain_id, physical_cluster_id, namespace, deployment_name),  -- C3
  unique (control_domain_id, scope_id));    -- C4: К6, один Placement на scope
```

新办法的必要限制：

- **C1** 所有Operation /Effect/Attempt/binding/budget表都携带`control_domain_id`，并参照复合型FK `(control_domain_id, placement_id)`；禁止单式FK到`placement_id`或`scope_id`。
- **C2** 复合FK `placements → coordination_scopes`不允许放置指另一个ControlDomain的范围。
- **C3** 一个精确的目标就是在ControlDomain中放置一个位置。 **[ed。] 5.11]** 目标由已注册物理集群的UUID设定，而非CR的`target.clusterIdentity`字符串：CR - 该值首先通过经认证的注册(§2.1)允许，只有结果进入密钥。 否则，单一组的两条线表示将给予两个位置，目的之一。 **[ed。] 5.13]**卡通字符串 – RG-02(`physical_clusters.cluster_identity`)，发行量 UUID – RG-01。 新的作品只在`active`状态下注册被接受；转移到`retired` - 在封闭的大门上，并证明完成后置，在锁门(RG-08)下。 `roster_version`和`cluster_generation`(K22/K23)不保存于此，而是存储于此集群的门字符串中：它们消耗时的增量与调节会在本线的一个独锁下，如SQL - 核心门中。 完整的名册，基地和演员——在期刊中只加(K21)。 以下是不可改变的身份和登记状况。
- **C4**(K6) 瞄准镜上一个位置；与组合进行硬化时拍摄。
- **C5** **[K10]** `placement_holds(control_domain_id, placement_id, attempt_id, created_at, released_at, release_proof_ref)`具有部分独特的`(control_domain_id, placement_id) WHERE released_at IS NULL`指数。 hold在`may_have_been_sent`(§6.2第4段)的同一交易中创建，不作为Attempt撤回，而只使用打字底片：
  - `Succeeded` 带有有效的Witness证据 → 持有被删除；装订更新
  - 带有协议NO_EFFECT → 持有的`FailedNoEffect`被移除；新的Attempt **一样** Effect通过新的护卫队被允许。
  - `ReconciledAbsent` → 仅允许通过Guard的**新设** Plan /Effect，同-Effect 重试禁止(FSM 09 )。 **[ed。] 4]** 目前没有搁置的证据之一 **没有** 移除：它不排除以后适用这一请求或更早的Attempt(I17 )。 持有量以与`AttentionRequired`之后相同的方式撤回，除非另有一个**补全证明**。 补全证明是在没有其他可能晚期的Attempt s的情况下，与这个物理Attempt(B09)相关的经核实的最终服务器响应。 `Verifying`或存储的Receipt是不够的。 完成性证明的持有量在对新挑战提出新的Witness证据后被移除，不进行操作员交换。 有条件的规则B3([`DRAFT-ADR-implementation-SecureWorkload-2026-10-01.md`](../../../../handoff/ARCHIVE.zh-CN.md#draft-adr-implementation-secureworkload-2026-10-01.md))只有在通过包括B08在内的大门后才能取代这一要求。
  - `AttentionRequired` = 持有**遗 物**。 仅由SecurityOperator运营商登机(§9 – Q6)录制，包含在登机请求后从新挑战中获得的新的Witness目标状态证据。 **[ed。] 4]** 此外，该交换需要提及 completion/stop 证明所有可能迟到者 Attempt此位置的 s。 操作员原则和理由不是这种证据。 只要不定义证明协议，也不包括条件规则B3，就不要删除 hold。 这种可提供性的限制是自觉接受的(Q6.)。 登封不会改变Attempt判决，也不会将UNKNOWN变为NO_EFFECT；只有新的Plan/Effect允许通过Guard读取新鲜。 期限届满不解除。 序列化R3的，不是国家名单。
- **C6** `effect_attempts.dispatch_epoch` NOT NULL 位于`may_have_been_sent`；写完以后，时代不变。
- **C7**型电力机车 `accepted_intents`型电力机车 UNIQUE型电力机车 `(control_domain_id, client_request_id)`型电力机车和`(control_domain_id, authorization_digest)`型电力机车(K8型电力机车)以上电力机车。

协议(单个字段名称)：

1. **Claim**: `UPDATE coordination_scopes SET holder_worker_id=$w, epoch=epoch+1, lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND version=$v AND (holder_worker_id IS NULL OR lease_expires_at <= clock_timestamp()) RETURNING epoch, version`. 无弦无主。 同一工作进程在自己的租约到期后重复的主张也给人新的时代。
2. **更新**: `… SET lease_expires_at=clock_timestamp()+$ttl, version=version+1 WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp()`. 埃波奇不会变的 租约丢失：工作进程停止在范围上工作，只能再次通过索赔。 延长每个`$ttl/3`。
3. **Release**：`holder_worker_id=NULL, lease_expires_at=NULL, version=version+1`提供续约条件。 埃波奇不会变的
4. 范围中的**每一个过渡** Operation /Effect/Attempt在与`SELECT … FROM coordination_scopes WHERE control_domain_id=$d AND scope_id=$s AND holder_worker_id=$w AND epoch=$e AND lease_expires_at > clock_timestamp() FOR SHARE`的交易中执行；没有字符串 回滚。 对于过渡性`Reserved → Executing`，附加`lease_expires_at - clock_timestamp() >= $dispatch_margin`，其中比值大于I/O请求执行器的最大时间(否则请求将在租约到期后离开)。
5. 在发送前，**执行者PEP** 执行第 6.2 节规定的全部现场检查，包括第 4 项的只读检查。
6. **主张。**(包括同一工作进程的重复索赔) 新所有者首先发现Attempt带有`may_have_been_sent`，`dispatch_epoch < epoch`，没有终端结果，并通过ObservationWitness/reconciliation进行分类；仅在协议NO_EFFECT(I14)之后重复同样的Effect。 盲目重试是被禁止的。
7. 公平边界(I17)：租约不屏蔽已经发送的Kubernetes请求；老主人可以在失去租约之前发送请求。 后序保护是UID/resourceVersion先决条件(I05)，C5和调节，而不是租约。
8. I24：调用范围=有增长时代的主张；旧时代没有通过4 → 两个所有者的同时突变权利在商店一侧是不可能的。

租约时间取自`clock_timestamp()`，而非`now()` / `statement_timestamp()`，这样一长交易在开始时不会验证租约。 与ClockPort和`expires_at`边界的区别是开放的B13。

否定测试(新SQL基数、可支配PostgreSQL的候选数)：两个工作进程同时提出索赔 `version` 被拒绝；在工作进程直播中过期的租约 过渡并再次被拒绝；同一工作进程 重复的索赔被归为新时代，原Attempt； 放置范围为另一ControlDomain → 违反FK；第二次发送Attempt → 违反C5；`may_have_been_sent`后坠毁 → 新主人在分类前不发出；重复监视事件 → 没有第二次Operation。

<a id="8-сводная-таблица-случаев-sw01sw04"></a>

## 8. 案件总表(SW01 - SW04)

Attempt的状态根据FSM的`diagrams/09-effect-attempt-state.mmd`表示。 "Not Now"(`CurrentAbsenceObserved`)从不读作NO_EFFECT(I14)。

| 机会。 | 预期成果 | Operation / Attempt | 发送条件 |
|---|---|---|---|
| 重复事件 U1/G1 | 相同的Operation(R1 ) | 无变化 | 前一个 |
| U2上的相同有效载荷(再制造/复制) | `Rejected/AuthorizationReplay` (R7) | 没有新的Operation | 禁用内容 |
| U1/G2，其他规格，相同的请求 ID | `Rejected/RequestIDReuse` (R4) | 原：未发送 `Cancelled`；其他分类 | 禁用内容 |
| U1/G2、新的ID申请和授权 | 新Operation (R3 ) Name | 上一个 `Cancelled` 上一个未修改的 | `LifecyclePinned` + C5 + scope/epoch |
| U1/G2，只有定位器已经改变 | `Rejected/AuthorizationLocatorChanged` (K7') | 原：未发送 `Cancelled`；其他分类 | 禁用内容 |
| 从上一代人中除名 | R0优先于R2§6 | 不对称 | 禁止不发货 |
| 终结器 补丁到 `LifecyclePinned` 后崩溃 | §下的续约 6.1 第2段(a)分段。5 | Operation `Accepted`：`LifecyclePinned` 或 `Cancelled` 键。 | 仅在 `pinned` 之后 |
| 两次回收工作进程：一次pin/dispatch，另一次清理 | `cr_lifecycle FOR UPDATE` 序列化 | 在Operation 能够发送之前，终结器 将不会被移除 | `cr_lifecycle.state = pinned` |
| 标记后，数据库中的GuardDecision 键/过期/假的`valid`会被撤回 | PEP拒绝(§6.2) | Attempt是分类的，而不是执行者给出的`FailedNoEffect`。 | 拒绝后零变异；未撤销的请求 |
| A：`AttentionRequired`，然后为同一位置提出新的请求 B | B接受，但发送等待 | 持有活动 | 仅在操作员与新鲜的Witness证据(C5)脱钩之后 |
| A：超时 → 调和 → `ReconciledAbsent`，然后查询 B | B接受，但发送等待 | 保持活动：当前缺勤不预留后期创建 A | 完成证明(B09)或操作员脱产后，再更新Witness关于新挑战的证据(C5，编)。 4) |
| 在许可列表/预算外的定位器已用尽 | 获取未遵守 (§5.4) | 获取 Attempt 不保留 | 部署 Operation 未创建。 |
| 终结器安装前的倾角 | `Cancelled` (§6.1) | 未保留的Attempt | 从不来。 |
| 终结器 之后的倾角，`Reserved` 中的 Attempt | `Cancelled` (§6.2) | Operation `Cancelled`，然后是`retained`，终结器拍摄的。 | 禁用内容 |
| `may_have_been_sent` 之后的倾角 | 分类，然后是`retained` | Attempt：Verifying/Indeterminate/Reconciling → 终端或`AttentionRequired` | 无新的Attempt s； 终结器 被扣留离开 |
| 租约 出自工作进程 | 拒绝过渡(§7第4段) | Attempt不变；在索赔后，按照6分类 | 只有在新时代之后 才有分类 |
| 其他ControlDomain的Placement/Operation | FK C1/C2 违反，交易失败 | 未创建 | 禁用内容 |
| `release_authority`密钥被撤回或`notAfter`在`Reserved` 之后过期。 | 在重新检查时拒绝 § 6.2 第2段(a)分段。3 (I21) | Attempt `Reserved → Cancelled` 有打出的原因，没有标记 Operation – `AuthorizationRevoked` / `AuthorizationExpired` 失败，没有出现；重复 – 新的ID 请求 (K7 ') | 禁用内容 |
| Fetch：标记后的超时 | 获取结果不确定(§5.4) | 同一抓取的Effect中的新Attempt没有创建。 | 仅在NO_EFFECT协议之后。 |

<a id="9-рекомендации-по-решениям-и-открытые-вопросы"></a>

## 9. 决定建议和待决问题

接受要求(此处未解决)：Argo只应用CR，解调键ADR-G，发布授权ADR-G§4，默认`Retain`，PostgreSQL中的lease/epoch/CAS，FSM09，I01–I31。

| 决定 | 建议 | 备选案文 |
|---|---|---|
| K1/ Q1 数据 | 接受：A′ 完全创建 Deployment，V1alpha1 只更新图像 | K1 ' – 被拒绝(§1) |
| K2/Q2 数据 | 通过：命名空间目标中的CR | 横跨命名空间目标 - FUTURE，单独的ADR |
| K3/ Q5 数据 | 通过经修正的§5.3(`expectedDeploymentUID`) | 禁止传输：仅重建手动操作程序后 |
| K4/ Q4 数据 | DSSE `release-authorization/v1`在位于`authorizationLocator`(OCI - 寄存器或单独授权寄存器)的单独寄存器中；发布一个单独的CLI发布权限，并有自己的密钥(在测试环境中——所有者的文件密钥，在生产中——KMS)。 OCI 裁判员 — 只有运输和搜索，而不是证明 | 与CR相同的承诺是不可能的(§5 1.a) |
| K5型车 | 接受( E) | — |
| K6/ Q7号 | 接受：1个放入范围；生产门"两件工作量，两件复制品"——2个放入范围，表演。 | 与明显索赔费用的目的数目进行分类；然后删除C4 |
| K7'/ Q10 | 通过第一个简介(议定书建议)：新授权-新请求ID(§4.3) | K7 - 以后另行更改合同 |
| K10 车次 | 放置控件，仅由打入的基座删除(§7，C5)。 | 2 编辑国定指数 — 被拒绝：在`AttentionRequired`自由安置 |
| K11型电力机车 | Fetch 授权 — 单独的守护联系人 Effect(§ 5.4) | 授权传递到 CR 内线 - 受对象大小的限制，并重新进入自链接 |
| K12型电力机车 | `sourceRevision`在CR中，`intentRevision`只以签名表示，稳定的`authorizationLocator`(§5.1a) | 创建后的双步签名 |
| K8型电力 | 在ControlDomain中请求ID一次 | `(cr_uid, client_request_id)` 独有性较弱，仅在另一个 CR 上重播，仅通过比较字段来剪切 |
| K9 车次 | Operation `Accepted` → 终结器 → `LifecyclePinned` → 发件。 | 终结器 在写入Operation – 拒绝(§ 6.1) 之前 |
| K14 (编)。 5.3，候选人 | 写标记时的有效比值信封和GuardDecision(§6.2，第3段)；只有可用性衡量标准，没有证据 | 无存货 – 在标记离开后，每一个PEP 拒绝都按 completion/stop 证明的操作程序进行 |
| K13 (编)。 5) | POST 创建 ~ 有条件的迁移 managedFields `Update→Apply` 与 `remove f:spec/f:replicas` 仅在可用的情况下。 5.1) → 完整的SSA更新(§1)。 | SSA 创建 - 违反 I04 POST + 战略- Commerce PATCH – 服务器不会检测到字段的所有者。 POST + 最小应用 -- -- 自行冲突(D1) |
| K15 (编)。 5.4，由08.10.2026通过)。 | 在目标命名空间中，没有变异的收录`apps/v1 deployments` CREATE/UPDATE，**[ed。] 5.13]**包括分资源`scale`和`status`(§1)；剖面核查 - 候选人2 - 6 P\ *； **[ed。] 5.5]**二垒：侵犯事件拆除，并设栅栏 UID/RV上方更新(A-07，A-13 )。 | 允许突变录入 - 您需要在服务器突变后，在未批准I01/I02 之前，单独进行电线测试更新。 |
| K16 (编)。 5.5，由15.10.2026通过)。 | 更改和验证录用对象权利——仅针对运行时间A′以外的主机(§1，条款3 P\*)。 | 不受限制：任何集束扫描的收录对象写作器 隐蔽地为A′捕获突变区域精度和栅栏更新 |
| K15，核查规则 (编)。 5.7，通过15.10.2026)。 | Deployment CREATE/UPDATE上的变异对象只通过`kubernetes.io/metadata.name`或没有部署的规则(§1，AR-02)从目标命名空间中排除。 | 没有规则，配置文件没有资格 |
| K17( 日期，推迟的15.10.2026 ) | 影响特征依赖性的权利(立方格命名空间，参数，授权) - 主要K16 | 在作出决定之前，第一份概况排除了这种依赖性(K18) |
| K18 (编)。 5.7，由15.10.2026通过)。 | 第一次简介：K13上的政策和网页浏览，没有CEL `authorizer`，`namespaceObject`和params(§1)。 | 通过 K17 持有这些依赖关系，且证明更难检查、 延迟 |
| K19 (编)。 5.7，由15.10.2026通过)。 | 不明日期的配置变化 - 事件SuspendedUntrusted 不自动更新(§1) | 没有接受的反应，B3的稳定基础不被接受。 |
| K20 (编)。 5.8，由15.10.2026通过)。 | 只有在证明完成后，并附有连续性说明后，才改变录取办法。 3§1)；加上UNKNOWN，计划更改是不可能的。 | P1 与旧的后置或独立的 stop/fencing 兼容性 — 未来选项 |
| K21 (编)。 5.12，由16.10.2026通过)。 | 名册 - 在单独的平台角色下输入，没有签名，只登录在闸门锁下添加；角色不发布运行时间A′ | 已签名的名册 - 下列配置文件的候选人(无密钥电路，B13，I32) |
| K22 (编)。 5.12，由16.10.2026通过)。 | UID/TLS不匹配/生成 - 事件；宣布新一代 - 新资格，重新检查绑定，未使用失败和消费标识分类 | 没有从平台生成的UID和TLS无法捕捉etcd恢复和克隆；未检测到未申报的恢复 |
| K23 (编)。 5.12，由16.10.2026通过)。 | 在不更改和重启的情况下更改名册 - 与`roster_version` 的门锁下的CAS，上一个版本的失败标记，以`ConsumeDispatchUse` 调和版本；否则 K20/K19 | 使用旧路线的标记时，不进行校对。 |
| K24 (编)。 5.13，由16.10.2026通过)。 | 组件 A′ 在发生集群错配的情况下只能暂停闸门：单独的角色，一个 `suspend_untrusted` 程序，键入观察，没有 CAS；资格后只打开平台角色 (§ 1) | 由于没有暂停运行时间的权利，如果出现差异，必须让平台发挥作用，并有权更改名册(违反K21) |

开放问题( 在 CRD 代码前解决)：

- **Q3**：许可列表`workload.template`。 演示人的建议：允许标记/注释显示器(前缀除外) A′)，集装箱装有 `name`，`command`，`args`，`ports`，`resources`探测器，`env` 带有数值或 `configMapKeyRef` / `secretKeyRef` 成员名单 命名空间，音量 `configMap` / `secret` / `emptyDir`禁用；禁止 `hostPath`，`hostNetwork` / `hostPID` / `hostIPC`，`privileged`，`allowPrivilegeEscalation: true`，增加了能力，`serviceAccountName` 图像不包含 摘要。 这是变异的边界：由所有者/领导决定，而不是由副驾驶决定。
- **Q6**：`AttentionRequired`的操作程序。 sketch：单独的主 SecurityOperator，命令有原因记录存储中的决定； 终结器只在此录音后拍摄Controller，从不拍摄`kubectl edit`。 我需要一份单独的文件。
- **Q8**：API 组名和标签/注释前缀 – 您需要项目所有者拥有的域名。
- **Q9**：确认K12 - 将`sourceRevision`(在CR中)和`intentRevision`(仅签字)分开，偏离字面列表中的ADR-G § 1(§ 5 1a)。
- **Q10**：K7 ' 用于首个剖面(由协议作者和审查者推荐)。
- **Q11(新)**：获取授权路由 – 单独的控制平面 ControlDomain路由或选择的`transport.profile` CR；两种情况下均禁止倒置。

<a id="10-трассировка-к-воротам"></a>

## 10. 追踪到大门

| 网关。 | 合同终止时 | 如何检查 |
|---|---|---|
| P01 | § 3，K1，K13 | 类型 + 真实的 Argo，自愈； B08 现场直播(`conformance/kubernetes`，测试环境，`scripts/b08-disposable-stand.sh`) 隔离病例为K13 |
| P02 | §5 | 单位 (认证) + envtest |
| P03 | §4，§6.2，§7 (C5，K10) 维基共享资源中相关的原始文献：维基语录链接：名人名言 - 文学作品 - 谚语 - 谚语 - 谚语 - 谚语 - 谚语 - 谚语 - 谚语 - 谚语 | SQL 与两个管理器的货币测试+ 输入 |
| P04 | §6 | envtest：用Retain/Decommission删除，在终结器之前/之后删除 |
| P05 | §7(钥匙)，外包业务 | 装入配置文件，在核心之后 |
| P08 | §4.1, §5, §5.1a | + SQL测试 UNIQUE K8 |
| P09 | §2.2, §3 | Envtest：stale observedGeneration；第三方管理器 |
| I01–I05, I18–I20 | §2.1, §3, §4, §5.3 | 与AGENT-CONTEXT一样 |

<a id="11-что-этот-документ-не-утверждает"></a>

## 11. 这份**没有**文件指出：

它没有描述一项执行；没有从它中创建或核实任何代码，即CRD或SQL。 **[ed。] 5.13]**隔离的SQL - 核心门(`0e9b83d`)按照合成场所的gate/store规格执行K20-K23的部分内容；它不执行这一合同(CRD，Controller，Operation，/Effect，安放§7)。 负面情况是没有经过测试的候选人。 行为§6(终结器，NotFound，`deletionTimestamp`，JSON Patch `test`)是一个预测试执行的假说。 不证明集群的身份(注册是I06所要求的)。 它不承诺在Kubernetes API(I17 ) 上方精确的一触即发并竖起围栏。 不取代ADR：候选人的决定必须提交ADR或由所有者单独提交ADR。

[原始文档](../../../../handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md)
