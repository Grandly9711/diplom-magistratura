# 执行者政策来源 v1——执行概况。

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.ru.md) · [English](ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.en.md) · **简体中文**

</details>

<a id="executor-policy-source-v1--implementation-profile"></a>

作者在主人的指示下单独进行自我审查； general/independent接收工作仍被推迟。 此执行现有的外部当前政策端口，而不是在 PostgreSQL 或 完整 TUF 中新建信任根。

- Bootstrap 明确标注了单独的 Ed25519 `executor_policy` 根，域，政策 ID 和 PostgreSQL 外部和外部请求数据的有效性窗口。
- DSSE有效载荷类型`application/vnd.aprime.executor-policy.v1+json`认证了封闭版文件：修订，issued/expiry，active/revoked状态，精确指令+机体SHA-256，权威keys/permissions，剖面资格，并俘获session/CA绑定。 信封密钥ID从不选择权限。
- 一个太空舱负责一个精确的指令和一个直接捕获的mTLS会话。 Release，文物和政策根键是不同的。 通常的release/artifact签名，SQL Guard/marker/consume和精确的身体检查仍然是强制性的。
- 有效性在注入的主时钟下最多为120秒，每次使用时重复。 Missing/malformed/expired 数据拒绝，没有缓存允许倒置。 保留一个不见踪影的更新版本以签名过期为限；即时在线撤销、时钟健康以及经认证的发行仍然开放。
- 预设的唯所有者 Linux 检查点 目录位于PostgreSQL 之外。 经认证的revision/digest在许可前提前推进，包括撤销；同一版本的叉子和较低的修改拒绝跨processes/restarts.咨询锁定，文件+指令fsync和原子替换序列化诚实的readers/writers. 缺失状态从未默默初始化。 由它信任的拥有者组成的完整文件系统rollback/deletion不由此机制设置栅栏。
- TLS文件一次被捕获到密封的手柄中。 Certificate/key/CA，服务端点，名称，SPKI和客户端寿命将源头和运输绑定在同一装载的材料上；请求数据不能取代证书，路线或新的会话。
- 严格bootstrap/request解码先于能力。 来源飞行前先于标记；来源reload/reverification也在内部消耗和TLS之后运行。 胶囊从不构建AuthorizedCommand，也不会最终确定一个结果。

发布这些投入的政策权威和coordinator/enrollment程序仍然是明确可信的上游组成部分。 此配置文件验证了他们签名的断言和实际加载的证书；它不证明集群资格，取代Witness匹配，执行JCS/OCI出处，或接受自有的更新。

[原始文档](../../../../handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md)
