# 独立的派发日志锚点

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

独立主库保存许可日志已确认的最新位置。下一次派发时，代理将该锚点与当前状态核对。

**如何解读结果**

日志被恢复为更早前缀时需执行恢复程序。锚点的独立性取决于分别存储与管理。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [001_dispatch_anchor.sql · dispatch_anchor_core.immutable](001_dispatch_anchor.sql#L54)

检查或样例 · [002_recoverable_incarnation.sql · dispatch_anchor_core.instance](002_recoverable_incarnation.sql#L50)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B scripts/docker-delivery/dispatch-anchor-local.py --help
```

<a id="record"></a>

<a id="независимый-якорь-журнала-dispatch-authority"></a>

## Dispatch管理局杂志的独立主播

`aprime-dispatch-proxy/v2`简介检查了Dispatch管理局杂志的尾部，与另外一个PostgreSQL中确认的标记相对应。 回滚到日记前缀的更改标记，甚至在之前的UUID，LOGIN，TLS和时代编号时也有所改变。

<a id="подготовка"></a>

### 筹备

1. 停止创建任务，在切换配置文件前守护旧的 Kubernetes 证书。 单独准备主锚和PGDATA，配有独立的操作员，冗余，CA和范围为mTLS的LOGIN。 应用`001_dispatch_anchor.sql`。 LOGIN代理只在注册范围内拥有`dispatch_anchor_api.advance`。
2. 在Dispatch管理局，在001和002之后申请[003_journal_ continual.sql (中文(简体) )。](../dispatchfence/003_journal_continuity.sql)。 迁移取消运行时间`burn`通话。 `burn_anchored`呼叫中锁定了瞄准镜到COMMIT
3. 请检查access-date=中的日期值 (帮助) 货运历史和停运任务的结果。 日志操作员拨打`dispatch_fence_core.bind_anchor`时，有精确的权限，线条，范围以及ID独立锚。 命令返回原来的控制标记。 一个交易的锚定操作员从`pg_roles`中注册字符串`scopes`，首行`history`带有此标记，`principals`则使用允许的LOGIN及其OID。 参考标记应在独立核对后记录一次。
4. 用`aprime-dispatch-proxy/v2`配置运行任务。 `Anchor`球场包含来自注册的`ID`，以及具有范围为PostgreSQL的服务端点，LOGIN，TLS和叶子的SPKI披针的`Database`。 四座PostgreSQL型服务端点型各使用各自的证书。 已签名的发布、执行者和结果简介保留其版本。

<a id="порядок-подтверждения"></a>

### 予以确认的程序

在一个交易中，Dispatch管理局计算了前一个标记，增加了一个预使用，并计算了下一个标记。 代理确认CAS和COMMIT独立主播，然后确认COMMIT日记。 只有在确认和核实了目前的全权证书之后，POST才有可能。 在SQL中，前标记与范围，时代，状态，上次修复仪式以及最后使用与其PermitID相关。

当标记出现分歧时，锚固定`journal_mismatch`，并保持一个确认的历史。 代理完成当前尝试POST，预录Dispatch管理局回滚。 当地消费的OperationStore可以保留。 锚和未经证实的COMMIT也禁止运输。 如果锚已确认过渡，且日志丢失交易，则下一个有效请求将检测差异。

装订后，瞄准镜停站由独立的锚点固定。 对于操作员停播，完成任务，拨打`dispatch_anchor_core.halt`并保障之前的Kubernetes频道的安全。 本地`open_scope`和`close_scope`拒绝约束范围的时代或地位。 当您返回杂志的实际备份时，该站被保存下来。 在停业后进行注册，需要另行商定的核对程序和新的全权证书登记。

这种保护的边界意味着保持一个独立的锚。 两个储存库的合作回滚需要外部确认连续性。 已经发送的POST通过Witness验证。

[在单独的Docker线路中进行验证](../../conformance/dispatchanchor/check.py) · [v3 配置图中锚的恢复](../dispatchcontinuity/README.zh-CN.md)
