# 锚点恢复登记库

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

登记库保存锚点实例标识，并在恢复期间暂停新的 Create。恢复运行前操作者核对日志、锚点和登记库状态。

**如何解读结果**

登记库需要独立备份周期。验证整机丢失后的恢复需使用独立存储的基础设施。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [001_dispatch_continuity.sql · dispatch_continuity_core.immutable](001_dispatch_continuity.sql#L67)

检查或样例 · [002_registry_recovery.sql · dispatch_continuity_core.registry_instance](002_registry_recovery.sql#L6)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B scripts/docker-delivery/dispatch-continuity-backup.py --help
```

<a id="record"></a>

<a id="восстановление-независимого-якоря"></a>

## 恢复独立锚地

在`aprime-dispatch-proxy/v3`配置中，一个单独的PostgreSQL连续性存储当前锚化的化身和恢复时间的Create运营商禁令。 登记册与Dispatch管理局和锚地分开保存和恢复。 在操作交付环路中，地板和消费者检查点服务于之前的协议。

<a id="первичная-регистрация"></a>

### 初等登记

- 编制单独的PGDATA，操作员，CA和范围为mTLS的LOGIN登记册。 应用`001_dispatch_continuity.sql`。
- 当任务停止时，在锚地应用[002_可回收_化身。sql](../dispatchanchor/002_recoverable_incarnation.sql)，在Dispatch管理局应用[004_可回收_proxy.sql](../dispatchfence/004_recoverable_proxy.sql)。 迁移撤回先前的代理电话。
- 对于有效的锚，请获取`dispatch_anchor_core.instance()`。 它是一组PostgreSQL系统标识符和OID数据库。 操作者在`dispatch_anchor_core.incarnations`和`incarnation_heads`中登记一次当前化身。 独立操作符在`dispatch_continuity_core.incarnations`和`heads`中修正了相同的值。 在`principals`中，实际的LOGIN/OID和准确的权威，世系和范围都记录下来。
- 在v3配置中，`Anchor`场包括`ID`，`Incarnation`，`Instance`，`Database`和`Continuity`。 后两个字段定义了单独范围化的PostgreSQL与它们的TLS针的连接。 签名发行、政策和结果的图表保留了以前的版本。

<a id="операторское-восстановление"></a>

### 运算器回收

1. 停止新的任务。 在单独的登记册中，拨打`dispatch_continuity_core.freeze(anchor, previous, recovery)`。 请确认COMMIT 完成或关闭之前的运行时间通道，并检查没有活动请求。 已经发送的POST需要Witness检查。
2. 闭帐不开。 检查所有范围以及保存的Dispatch管理局上最新的与`dispatch_fence_core.anchor_journal(anchor)`的确认锚记录。 使用单独存储的当前 `dispatch_anchor_core.checkpoint(anchor)` 标记。 它包括历史，锚，停和以前的恢复。 在准备计划中的备份时，在冻结和完成之前的通道后删除这个标记。 在两个备份之外录制。
3. 通过`pg_restore --exit-on-error`将`pg_dump -Fc`存档恢复到单独的数据库。 准备新化身，分离TLS披针和每个活动范围分别新鲜的LOGIN/OID。 在`dispatch_continuity_core.permits`中，保留准确的`anchor_id`，`recovery_id`，`next_incarnation`，`next_instance`，`checkpoint_digest`，`journal_digest`和`fence_digest`。 "摘要"杂志修复了完整有序的瞄准镜列表及其标记，摘要围栏修复了已核实的关于断开之前频道的信息。
4. 在一个孤立的翻新基地，呼叫`dispatch_anchor_core.prepare_restore(anchor, recovery, previous, candidate, instance, checkpoint, writers)`。 `writers`为每个操作范围指定一个带有`authority_id`，`lineage_id`，`scope_id`和`login`字段的JSON阵列。 SQL用外部标记验证完整恢复状态。 旧行保留。 `dispatch_anchor_core.restores`和`restore_writers`捕捉应用的计划和新的锚地。 书记官处继续封锁Creative。
5. 独立运营商读取实际`restores`记录和回收基地目前的化身。 重复完整的日志和栅栏调节。 它与这些观测值一起引起`dispatch_continuity_core.confirm(anchor, recovery, previous, candidate, instance, checkpoint, journal, fence)`。 已确认的COMMIT激活了新针。 如果结果模棱两可，则首先计算`heads`状态和`confirmations`的确切字符串。 仅通过固定的v3运行新的，独立授权的Work s。

运行时间在锚和Dispatch管理局交易期间，并在HTTP呼叫完成之前，持有注册字符串的共享锁。 冻结在等待 拒绝准入。 失去连接时，已经开始的呼叫的不确定性依然存在，因此在确认之前，操作员会保护之前的频道。 逻辑备份的复制件接收到另一个OID或系统标识符。 具有相同身份的实物复制品，在确认前需要操作员另设围栏。 保护的基础是登记处的安全以及准确的、独立保留的标记。 对于不完全的历史或未经核实的联动回滚，则保留一个锁。

[Docker - 回收情景](../../conformance/dispatchanchorrestore/check.py)

<a id="бэкап-и-восстановление-самого-реестра"></a>

### 书记官处的备份和恢复

[002_registry_ recovery.sql (中文(简体) )。](002_registry_recovery.sql)迁移使登记册本身成为PostgreSQL系统标识符和OID基础。 工作人员 v3 在获得安全许可时检查这个约束性。 普通的重启保留绑定。 逻辑恢复的数据库接收不同的标识符和块 创建即使档案包含活动锚标记。

工作Docker循环的操作者命令从同一个只读PostgreSQL快照拍摄`pg_dump -Fc`，其中摘要是计算出完整的国家注册。 参照所有登记范围检查锚和Dispatch管理局的状况。 回执档案在文件发布后被存储在[Dispatch 权威杂志](../dispatchfence/005_registry_backups.sql)中。 回执捕捉SHA-256档案，完整的摘要注册，源底和容器的身份，所有日记头的锚标记和摘要。

~~~sh
mkdir -p tmp/dispatch-continuity-backups
python3 -I -B scripts/docker-delivery/dispatch-continuity-backup.py \
  --install --output tmp/dispatch-continuity-backups/initial
~~~

您的下一个备份请使用 `tmp` 下的新目录。 移徙是一次确定。 存档和清单存储在操作员的私人目录中。 登记图和数据都包含在逻辑档案中。 PostgreSQL和TLS在登记新数据库时分别设定了各自的作用。 一个档案，一个未经证实的外部回执，没有资格被录用。

恢复时，保持发送关闭，在单独的空数据库中运行`pg_restore --exit-on-error --single-transaction`。 在恢复前，请检查 SHA-256 以独立方式归档 回执。 在新的PostgreSQL中，从001中预生成所有者角色，并用单独的证书新鲜范围为LOGIN。 在恢复基座的`pg_catalog.pg_control_system()`上给一个`EXECUTE`的拥有者。

操作员保护前Docker 服务端点。 虽然PostgreSQL通过本地的DockerExec提供，但`seal_source`用最新的回执检查当前状态，并与Dispatch管理局记录最终标记。 较晚的更改后，首先将新备份从封闭源中移除。 回执和最终标记与存档分开保存。 原站停靠后，确认使用保存的标记。

`confirm_restore`验证最新的回执，存档散列，候选人的完整状况，栅栏和活锚以及日志标记。 新鲜的LOGIN只允许用于源允许并在锚上保持有效的瞄准镜。 `dispatch_continuity_core.confirm_registry_restore`将水泥称为注册簿的实际化身，新的LOGIN/OID. SQL列表保留了以前的记录并等待锚冻结。 下一个创建需要一个新的独立授权的Work和v3配置，并有一个恢复的基数TLS - pin。

如果锚或日志状态相对于回执有所变化，则准入仍然关闭。 如果原物丢失到最终标记，则由单独的操作程序确认其相关性。 所描述的路径有资格在新数据库中进行逻辑归档。

[Docker中的实际登记回收情况](../../conformance/dispatchregistryrestore/check.py)
