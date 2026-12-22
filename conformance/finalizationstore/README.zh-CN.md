# 终结读取契约

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

同一场景套件通过应用接口读取终结记录，不同工厂让内存模型与 PostgreSQL 接受相同预期的检查。

**如何解读结果**

检查覆盖证据绑定以及快照与回执的一致性。读取不会授予修改资源的权限。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [finalization_queries.go · NewWitnessFinalizationQueryService](../../internal/aprime/application/finalization_queries.go#L25)

检查或样例 · [suite.go · Run](suite.go#L20)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/finalizationstore
```

<a id="record"></a>

<a id="чтение-сохранённого-результата-witness-финализации"></a>

## 读取保存的结果 Witness - 终结处理

**AS-IS:**重用`Run(t, Factory)`为`application.WitnessFinalizationReader`。 在`model_test.go`中连接了mutex模型，并分离了[PostgreSQL工厂](../finalizationpg/README.zh-CN.md)：10组/57 PASS事件通过真实的pgx LOGIN与`-race`。 该包不添加写入器，运行时线程，密码学，集群注册或C5保留发布。

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/finalizationstore
```

包导入不运行检查或创建数据。 每个适配器测试必须明确引用`Run(t, realFactory)`。 工厂通过`testing.T`创建隔离条目和清理，接收准确的日志输入，与原来的proof/check.合成链接的链接不是经过验证的签名：一个真正的工厂必须安装所有必要的支持记录，并使用它的设置访问。

`OpenReader(ctx, workerID)`是测试夹具测试操作员为想要的账户打开客户端的权限；它不是WorkerID字符串上的运行时间认证。 检查一个真正的适配器时，你需要它的真实的资质。 包装器本身检查WorkerID而不是适配器，并不检查数据库的授权。 旧客户端不获得新工作进程的权限，无法交出其全部密钥。

`Inspect`独立返回所有测试夹具 - 拥有的字符串，包括出乎意料的创建，原始投影，订购的日记，完成记录和原始的租约过期。 这不叫读、重播或修复历史。 这个测试在租约中也能看到更新，它仍然活着。 所有8个钩子都是强制性的；不提供它们意味着设置错误，而不是SKIP。 `SetJournal` 只更改原始日记；投影被保存以检查差异。

| 组 | 核证行为 |
|---|---|
| ReopenOutcomes | 等待或完成种子，success/absence，Verifying/Reconciling；读错，新客户端，缺少 AttemptID 保留准确上下文 |
| CurrentClaim | 过期不关闭读取或续写；拒绝之前的时代，新的当前持有者与原角色一起读取之前的纪录。 |
| ClosedWork | Cancelled /Superseded和Closed/Quiescing/Suspended大门不隐藏故事；目前的Operation版本并不取代历史的CAS。 |
| ExactAuthority | 完整的 store/scope/work/current 密钥和注册父键；客户端主符与 WorkerID 参数不同 |
| ReadErrors | 端口错误，取消和DeadlineExceeded 给出零 raw/query 结果；查询一次端口 |
| 取消 | 已取消的上下文不打开读取；拒绝调用端口；下一新读作品 |
| AuthoritativeJournal | Truncation/order 错误失败；前后连贯的替换要么被拒绝，要么在重播后完全返回，而不进行 Stale 投影。 |
| DetachedSnapshots | 编辑返回的原始日记不会改变支持数据；record/context值字段也会被保存。 |
| ConcurrentReads | 12并行呼叫一个query/client获得准确结果和独立日记 |
| MultipleAttempts | 之前的Cancelled /FailedNoEffect和第二位pending/success/absence；ID和缺失的ID都保留了完整的前缀和原始的计数器。 |

所有成功的读物和拒绝物都被比作一个独立的国家。 需要对原始端口进行单独检查：应用程序服务能够隐藏适配器错误，例如，人口密集的快照连同一个错误或者其他人的缺失ID的记录。

**自评后TESTED：** 10组，57 PASS事件带有母子测试，17/17检测到模型的叠加变体。 这是一个10脚本组，而不是一个57独立的不变量。 [惩戒和不断核查](../../handoff/ARCHIVE.zh-CN.md#recheck-implementation-finalization-self-2026-10-17.md)包含命令，证据，和输出边界。 最初的9乐队没有注意到之前所有尝试的丢失：变种发生在50的PASS事件中。 这是经过验证和固定的FQR-02空间，而不是PostgreSQL适配器中的缺陷。

`NotRecorded` 语义不允许重试。 Pending/completed州在未知完成后建立了种子作为可能的观测。 没有终结处理写作机的呼叫，COMMIT断层注射或崩溃耐久性检查。 柜台看到应用程序 – 端口呼叫，而不是内部SQL/network呼叫。

合成主机和LeaseLive/LeaseExpiresAt模型验证脚本，非信用，服务器时钟或真实的租约政策。 Mutex 和并行读取不能证明交易隔离PostgreSQL。 持续伪造的有效日记需要外部的authenticity/integrity控制。 FZ-01..。20，一般生产图，lock/FK地图和真实一致的读数仍为TARGET。

在玩具电路PG 18.6上测试一个单独的[PostgreSQL 快照 样本](postgresql/README.zh-CN.md)：3 期望语义 RED 和 7 GREEN。 它调查常见的快照和新鲜度，没有将SQL工厂连接到这个Run，也没有执行一个读的适配器。

[SQL 范围授权](postgresql/AUTHORITY.zh-CN.md)被单独测试：生于元数据上的21 GREEN和26/26变种。 下文介绍该Go驱动程序的后续情况。

[Go 读作代码c](../../internal/adapters/postgresql/finalizationcodec/README.zh-CN.md)单独测试：16文档通过PostgreSQL JSONB和14/14变种。 它恢复了私有的Plan /Effect和精确的日记，但还没有与范围关系API或这个Run连接。 这是真正读取适配器的下一步。

[SQL 预测](../readprojection/README.zh-CN.md)现在从范围记录中单独组装了代码v1：run3 – 7 GREEN组，14/14变异体和真实的LOGIN。 Go codec/query检查收到的文件。 下一个[Go DB 阅读器](../../internal/adapters/postgresql/finalizationreader/README.zh-CN.md)已经通过单独的驱动模块将未变的Run与PostgreSQL连接起来；完整的FZ/C5不被接受。
