# PostgreSQL 读取一致性

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../../README.zh-CN.md) · [模块目录](../../../docs/wiki/modules.zh-CN.md)

这个简化实验分离读写事务，检查在所选隔离级别下可见的版本组合。

**如何解读结果**

记录弱化对照中的预期差异及一致读取的成功结果。实际 Go 适配器另有专门实验。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [authority.sql · read_api.inspect_effect](authority.sql#L160)

检查或样例 · [authority.py · main](authority.py#L463)

[术语定义](../../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --help
```

<a id="record"></a>

<a id="проба-snapshot-postgresql-перед-реализацией-read-адаптера"></a>

## 快照 PostgreSQL 预读适配器

**TESTED:** PostgreSQL 18.6，3 期望语义 RED 削弱剖面和 7 GREEN。 这是玩具MVCC实验，不是GoRun的SQL工厂，也不是新的生产计划。 整个RSM/FZ矩阵没有发射。

```sh
python3 -I -B conformance/finalizationstore/postgresql/snapshot.py --output /tmp/aprime-read-snapshot-new
python3 -I -B scripts/check-historical-evidence.py --original-audit READ-SNAPSHOT
```

您需要 Python 3，Docker 和已经下载的 `conformance/operationstore/postgresql/check.py` 绑定图像。 Runner需要一个新的输出，不接受DB/container 服务端点，不下载图像。 在没有网络、 已公布的端口和主机挂载的情况下创建自己的容器；只删除其和卷。 Stand/psql运输经过再利用而无需编辑，历史图不加载。

测试夹具编剧将`projection revision | history count | completion revision`从`1|1|0`改为`2|2|2`的三倍。 这些是玩具排，不是真正的Effect计数器。 两个运行时间的LOGIN s拥有SELECT或测试夹具写作补助金。 容器内的连接使用信任：TLS/password 和范围认证没有被验证。

| 简介 | 观察者。 | 判决 |
|---|---|---|
| 两份声明 READ COMMITTED | 在读数之间执行后 `1\|2\|2` | RED：杂交 |
| 1个VOLATILE呼叫READ COMMITTED | 服务器屏障后的 `1\|2\|2` | RED：杂交 |
| 索赔后的旧REPEATABLE READ 快照 | `old-worker\|7`，初级已 `new-worker\|8` | RED：搁置索赔 |
| 新建 REPEATABLE READ，两个语句 | `1\|1\|0`；新读作 `2\|2\|2` | GREEN |
| 新建 REPEATABLE READ，VOLATILE 帮助器 | `1\|1\|0`；新读作 `2\|2\|2` | GREEN |
| READ COMMITTED，STABLE 帮助器 | `1\|1\|0`；新读作 `2\|2\|2` | GREEN |
| READ COMMITTED，1 平面报表 | `1\|1\|0`；新读作 `2\|2\|2` | GREEN |
| REPEATABLE READ 索赔后重新开放 | `new-worker\|8` | GREEN |
| READ COMMITTED 索赔后的声明 | `new-worker\|8` | GREEN |
| 正在尝试UPDATE | 42501; 测试夹具 不变 | GREEN |

咨询锁是操作员在读完第一部分之后的屏障。 pg_blocking_pids 在写入器承诺前确认服务器上的等待。 Poll睡眠等待这个确认，没有设定订单。 STABLE助推器减速是有意测试的；它不是一个样品生产功能或门锁。 读取可以线性化为同时进行，并变得过时；它不允许write/dispatch。

RED以成功的SQL 命名为OracleFailure，而非setup/timeout/SQL 错误。 所有7个阳性对照 s均需通过。 审计师检查固定的运行1：125 SQL呼叫，唯一预期的42501，4个屏障，3个输入SHA和快照，Docker lifecycle/cleanup. 它不运行Docker；另一个输出则需要对其记录单调，而不覆盖运行1。

[报曰。](../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-read-snapshot-2026-10-17.md)描述了边界。 Go driver/adapter，范围为FK/locks，proof/check，lease/clock和C5仍然是TARGET。 整个NeGNU SHUE电路从玩具快照中产生的行为并不遵循。

[范围读取权限](AUTHORITY.zh-CN.md)是一个单独的可执行原始SQL原型，具有真实的LOGIN/OID赠款和复合FK。 run3：21 GREEN，26/26变种；这里还不是SQL工厂到Go Run，也不是一个完整的权威商店。

接下来独立的[Go 编码实验](../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-materialization-2026-10-17.md)：16 Typed文件被通过JSONB域实现，14/14变种。 `materialization.py`脚本在同一个可支配图像上运行。 文档全部作为特权测试夹具存储；从范围列和Go DB读取器加入以重新使用Run尚未可用。

[SQL预测](../../readprojection/README.zh-CN.md)：projection.sql和projection.py从单独的记录中收集相同的v1。 运行3：7 GREEN组，1 期望RED，14/14变种；实际LOGIN，22服务器API 回执，Go codec/query. 实验本身尚不是Go database/sql 适配器或工厂可重用Run。 后来又单独实施了[Go 阅读器/PostgreSQL工厂](../../finalizationpg/README.zh-CN.md)：10组/57 PASS事件通过pgx，真实的LOGIN与`-race`。
