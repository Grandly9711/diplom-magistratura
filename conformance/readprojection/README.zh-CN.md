# 从 SQL 构建读取投影

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

一次查询从一致的 PostgreSQL 快照获取文档，Go 解码器从中重建目标、计划及尝试。

**如何解读结果**

读取权限由登录身份和授权范围决定。读取成功不会延长任务租约。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [projection.sql · read_api.load_finalization_document](../finalizationstore/postgresql/projection.sql#L78)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --help
```

<a id="record"></a>

<a id="sql-projection--существующий-go-codecquery"></a>

## SQL预测：现有Go codec/query

**TESTED原型车**基数 7b43290，PostgreSQL 18.6。 目前运行3：**7 GREEN组，1 期望 RED，14/14 变种**，232 SQL 调用，57 Go 检查器调用。 这是一个单独的符合切片，没有生产迁移和Go DB驱动程序。

```sh
python3 -I -B conformance/finalizationstore/postgresql/projection.py --output /tmp/aprime-projection-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SQL-PROJECTION
```

您需要 Python 3，Go，Docker 和 已经安装的 测试环境 图像。 新产出是强制性的。 Runner不接受服务端点，不下载图像，在没有/ports/host挂载网络的情况下创建其容器，并从卷中移除。 首先，它下载的authority.sql不变，然后分离出projection.sql。 历史生产schemas/runners没有加载或更改。

<a id="данные-и-read-path"></a>

### 数据与读取路径

`read_api.load_finalization_document`功能称原当局API：原`SESSION_USER` → LOGIN OID → 工作进程 → 范围赠款 → 全部key/current索赔。 简介-初等，只读型，READ型，COMMITTED。 Nested STABLE功能使用常见的快照直接调用器SELECT。 Expiry/closed的作品不关闭历史读物；读物本身不是renew/claim，也不发放许可。

SQL 然后收集收到的数据 `aprime.witness-finalization-read/v1` 从个人记录。 Effect /Attempt版本，状态，数量，发送，原始完成 actor/CAS/time – scalar 列。 Accepted 意向性，不可改变的Plan内容，原日记 输入和基础 元数据 保留为单独的JSONB 子文档。 所有尝试的完整订购日记和单独的投影由Go Replay验证。 SQL不将其中之一从另一部分移除，也不修复损坏。

Proof/check 元数据在两个附加的表格中直播，其中包含复合FK。 读取返回他们的 **独立** 校验 refs/digests；差异不隐藏。 指令gate/scope/identity可以通过复合工作链解决。 一个真正的写入器应当提供不可变的membership/content；没有这样的writer/append-only协议。 `projection_*`表不是Witness 签名验证。

`fixture/`是测试环境的本地Go工具。 它通过域提案，出口种子和用现有的codec + QueryService检查SQL输出来构建预期的快照。 UUID立即在测试夹具中诞生；不透明的应用程序ID不是重新映射。 RG-02 哈希值是测试夹具注册，而不是注册。 UID和resourceVersion仍然是不透明的字符串，意向修订，而CAS到达MaxInt64。 Commit时间 - PostgreSQL - 兼容微秒；纳米不承诺。

SQL 证书仅供 psql 届会使用。 Go工具在读取SQL后接收文件，不连接数据库，也不认证包装中的LOGIN。 快照被比作独立构建的域提案。 所有15表的原始盘点，分别确定行的不可用性和生的租约过期。

<a id="принятые-сценарии"></a>

### 接受设想方案

| 组 | 已验出。 |
|---|---|
| 文档 | 待定，成功，在 FailedNoEffect，closed/superseded/retired + 缺席后更新，空的 Effect，其他域；按当前和缺失的 ID - 12 视图 |
| 权力 | LOGIN/domain/scope，异教徒store/canonicalization/parent/epoch； RW/RR；直接的SELECT和SET ROLE 所有者 |
| intent_damage | 被采纳的意向是拒绝查询；读不修正它。 |
| digest_damage | 已检查的摘要不能替代证明 摘要。 |
| proof_damage | 单独核查不能取代命令核查 |
| claim_replaced | 拒绝使用旧的 key/forged 新持有者；新真实持有者在当前的 8 上读取原演员 epoch 7 |
| completion_race | 上下文后的服务器屏障，原子 测试夹具 在前完成，后完成 |

这两个领域与本地工作身份证和WorkerID相吻合，赠款是不同的。 所有租约在2000中过期；结案同时取代了Operation，暂停大门和退休注册。 这是对组合的测试，并不是所有可能的组合的生命周期状态。 缺失ID保留了整个Effect日记。

变异体移除authority/full ordering/scoped日记，替换类型，演员，旗帜，规范化和原版CAS，或修复不匹配的Intent/check 元数据。 确认赛中VOLATILE的变体与日记长度5一起返回Effect v4，成功投射和完成。 Go失败，原STABLE读回之前的约定；下一个读回之后。

Run3读作pg_proc：精确的prosrc散列，波动性，所有者，SECURITY DEFINER，search_path和EXECUTE ACL在跑者修正中符合期望的API/variant. SP-01：检查器crash/IO故障不被认为是语义变异者杀。 SQL/setup/timeout错误也中断了接收。 审查者在没有Docker的情况下检查保存的运行；新输出需要自己的transcript/source检查。

<a id="граница"></a>

### 边界

没有Go的database/sql适配器或工厂可配属`conformance/finalizationstore.Run`。 没有运行时间 注册，K22/K23 写入协议 C5/release，仅附件写入器 加密 实际 nonce/key/trust 验证 Controller /Executor/Witness/Argo. 私人写入记录在这里创建特权 测试夹具，而不是NeGNU SHUE模块。 SQL defaults/nullability不是最终生产计划。 未测试的TLS和认证运输：集装箱运输 - 本地信托。 UUID-native SQL配置文件尚未与旧套房的所有不透明校对兼容。 JSONB 不保存原始签名字节或丢失以读取重复密钥。

续集在单独的[读取适配器 / PostgreSQL 厂](../finalizationpg/README.zh-CN.md)中执行：新鲜的只读 READ COMMITTED交易，pgx，修改后的可重复使用的Run – 10组 / 57 PASS事件与`-race`。 这是一个单独的读取过程，没有写作员。 这7个组的FZ/RSM/C5 s完全没有被遵循。

[报告和自我审查](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-sql-projection-2026-10-17.md).
