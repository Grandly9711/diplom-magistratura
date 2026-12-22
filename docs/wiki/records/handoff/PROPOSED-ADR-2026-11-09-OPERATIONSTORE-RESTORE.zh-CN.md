# OperationStore回收围栏——拟议决定

<details>
<summary>其他语言</summary>

[Русский](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.ru.md) · [English](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.en.md) · **简体中文**

</details>

<a id="operationstore-recovery-fence--proposed-decision"></a>

现状：**OPEN DESIGN / NOT IMPLEMENTED / NOT ACCEPTED**。 做好业主安全任务切片6的准备。 当前支持的行为仍然：**在 OperationStore 回滚 或丢失的标记后没有恢复**。 此处没有更改已接受的FSM，I01 – I31/K15 – K24，当前胶囊或已有的source/evidence.

<a id="current-boundary-and-selected-proposal"></a>

## 当前边界和选定的提案

初级operation/gate商店持有marker/use/hold的事实。 普通重启维护了权威的持久秩序。 A备份可以在外部请求已经离开后恢复相同的UUID，OID，闸门，租约和未使用行。 目前的消费者checkpoint/floor保护公共信任状态的修订；执行者政策检查点保护政策的修订。 也没有保护身体发送一次的行为。 同一恢复的数据库中的UUID更改或恢复旗帜并不修补此功能。 这是一个没有支持的释放门，不是新展示的现场开发。

选择一个单独的**Dispatch管理局**，具有可线性，耐用的单用途记录和回收时段，加上一个单独的可控突变代用符，作为API突变证书的唯一持有者。 当局的储存、证书、管理和回收程序必须独立于OperationStore。 恢复两者并存，信任一个镜像的DB旗，或者在一个不合格的主机管理员下同时部署两者，并不能建立独立性。 收回该机关自办的单体店铺，直至另行鉴定为止，仍予关闭。

这故意改变未来的最后一跳合同：执行者不再有直接的Mutate credential/network路径。 代理是PEP，而不是重试工作进程或结果来源。 它的crash/ambiguous响应烧伤了请求的机会。 Kubernetes仍只提供观察； 409，存在或保留回执不能授权另一个POST。 实施这一选择需要业主的接受、新的ports/profiles和明确的正式模式改进。

<a id="proposed-external-records-and-protocol"></a>

## Proposed 外部记录和协议

`DispatchAuthority/v1` 拥有这些仅附加的事实：

| 记录 | 捆绑场和效果 |
|---|---|
| 注册 | AuthorityID，逻辑StoreLineageID，ScopeID，当前RecoveryEpoch，注册primary/proxy/issuer身份摘要和状态。 |
| Work | 稳定的外部WorkLineageID，独立授权的intent/release修订，准确的scope/target/action/plan/template/request 摘要；新的Attempt UUID不能薄荷另一个Work |
| 使用 | WorkLineageID + 发送正弦，划时代，单用途 PermitID，marker/command/request 摘要，代理身份和序列；终端 Authorized/Refused/Uncertain 事实，从未重置为未使用 |
| 恢复 | Prior/new时代，运营仪式 ID，旧credential/route围栏，和解承诺和最后开放决定 |

从独立保留接受的intent/release权限中登记工作血统，不能从恢复的PG行推断，也不能由执行人提供。 为同一血统而新建的UUID，新签的胶囊或更改的Attempt号码并不是新的工作。 新的合法工作需要单独的外部授权和当前的时代注册。 当局检查准确的target/action/digests，不披露任意的key/value写给运行时的演员。

在I/O之前，代理认证已注册的呼叫者，重新检查当前时代，政策和确切请求，然后在确认的持久交易中消耗其权限使用。 它的一次现场援引最多可能发出这一请求。 丢失的消耗回复，崩溃的before/after发送，超时和回收的历史回执不产生重试。 重新启动不能将旧的授权记录变成新的I/O权限。 没有cached/offline许可回落。 缺少权威，未知的世系，过时或不支持的配置文件在外部 I/O. 之前停止

没有与Kubernetes进行原子交易的主张。 消耗后失败，在消耗后牺牲。 发送后失败需要独立见证方调节。 事后蓄意行动是一项新的审查授权，与不确定的工作明确相关；它从来不是盲目重试。

<a id="recovery-lifecycle-and-old-primary-fencing"></a>

## 恢复生命周期和老式围栏

权威状态为`Closed → Fencing → Reconciling → Enrolled → Open`，在重新——注册之前有不可逆转的时代进步。 运行时间无法打开。 当前 注册 中普通的重新启动不会创建一个时代或擦除使用。

1. 外部当局的近乎受影响的范围。 记录单调恢复事件，并在恢复不完整时拒绝所有old/new使用请求。
2. 隔离旧主线和每条旧的Executor/proxy路线。 相关的Revoke/replace旧的DB，政策发行商，代理和Kubernetes变异证书。 请检查access-date=中的日期值 (帮助) **每张** API/proxy 服务端点和现有频道。 新叶或chmod不取消旧证书； CA/RBAC/network/session护栏必须实际防止旧的要求。 一条幸存的路线使瞄准镜关闭。
3. 排空或终止飞行中的旧通道，并清点每一个旧的经批准的请求。 仅凭当局的划时代检查无法回顾已经发出的请求或关闭check/send竞赛。 不明的飞行中工作仍然不确定；开机无法重新授权其飞行的血统。 坚固的栅栏证据是独立的
4. 恢复PG的offline/read-only进行分类。 将它的markers/uses与独立的当局进行比较，并保留外部请求的事实。 缺失的本地事实作为uncertainty/history导入，从未修复过Unused/open.旧胶囊，旧的identity/OID标签在新纪元中仍然无法使用。
5. 独立观察每个受影响的目标，包括deletion/recreation和UID的差异。 Witness事实不授予放行权。 解决或隔离 每一个旧的家族；不完全的覆盖使得无法打开这个范围。
6. 在新纪元中输入新的 primary/issuer/proxy 身份和针头。 测试旧的credentials/capsules对抗所有路线，然后只允许新授权的工作。 开业仪式是单独授权的，录制的仪式，绝不恢复开业。

代理网络边界和请求时间 PEP 必须强制执行这个地形。 一个老直属Kubernetes客户端在代理机外幸存的证书会挫败设计；其撤销和路由拒绝是强制性的接受条件。

<a id="contract-impact-and-required-acceptance"></a>

## B。合同影响和所需接受

未来的capsule/dispatch剖面必须明确绑定AuthorityID，StoreLineageID，WorkLineageID，RecoveryEpoch，PermitID，权威序列和request/plan/target 摘要。 v1配置文件保留了它们的语义，无法进入恢复启用模式。 更改属于新的应用程序ports/adapters，外部权威计划，proxy/session 注册和新的协议版本；没有自动升级或遗留回退。 现行的不重复和保守收费规则依然存在。

该模型必须代表独立使用事件，在发送前燃烧，old/new主时代，代理路由栅栏，恢复和未知的飞行中请求。 模型检查和实验室断层注射是分开的门；一个图表不是证据。

下列试验均为**NOT RUN / 未来实施接受**：

| 追踪 | 所需意见 |
|---|---|
| 正常发送，普通process/DB 重新启动 | 同样的授权工作没有发出第二次请求；不同的新授权工作仍在工作 |
| 快照 本地消费前，确认外部发送，恢复 快照 | 旧的家族不能再次使用consume/send，包括相同的旧的capsule/UUID/OID/lease，但仍然具有时间验证性 |
| 删除先创建的对象，然后恢复 | 无第二个POST/new UID； 现有对象的409 无法取代无端甲骨文 |
| 从回滚状态下薄荷新 capsule/Attempt UUID | 外部 lineage/epoch 在 I/O 之前拒绝它 |
| 同步old/new 初级，旧有效证书和保留保存的通道 | 旧路线实际上拒绝；完全是一个外部当局的命令；没有在围栏完成之后的旧时代的排放 |
| 当局消费前或之后的Crash/lost答复 | 最多一次请求；含糊不清会消耗机会，需要和解 |
| 无法使用、恢复或模糊的连续性 | 范围关闭，零发送，没有同一数据库倒置 |
| 以完整的fencing/reconciliation方式获得授权的回收 | 旧家族的遗骨被烧；新的注册身份和独立批准的新工作运作 |
| 分别删除 epoch/lineage/route 栅栏 | 命名为无端预告失败；恢复规则并重播全绿色的跟踪 |

Evidence必须包括真实的请求计数和字节，authority/PG历史，credential/channel拒绝，源针，普通重起正数和强制清理。 Timeouts/setup故障不合格为栅栏。 在这些大门和所有者接受之前，现有的**无复发 - 回滚**限制仍然存在。

[原始文档](../../../../handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md)
