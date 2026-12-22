# ADR – 套件界限和分阶段执行

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-10-22-PACKAGE-LAYOUT.ru.md) · [English](ADR-2026-10-22-PACKAGE-LAYOUT.en.md) · **简体中文**

</details>

<a id="adr--границы-пакетов-и-поэтапное-внедрение"></a>

日期：22.10.2026。 **根据所有人的指示通过分阶段实施**：“修正案需要在不久的将来通过。” 其基础是`45512a8`和[修正主义](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-reviewer-proposals-2026-10-22.md)上的两个建筑方案。 接受要求并不意味着执行要求或独立接受要求。 I01 – I31，K15 – K24 和之前的关于信托，运输和GitOps的ADR保留。

接受定向依赖性，由使用方定义的端口，清洁域，孤立的基础设施适配器和单个过程的依赖组装入口。 威胁模型在[订正](THREAT-MODEL-2026-10-22.zh-CN.md)中被接受。

**现行结构和可核查的规则。**

| 区域。 | 目的和允许的生产依赖性 |
|---|---|
| `internal/aprime/{attempt,effect,plan,target}` | 域名；没有直接I/O 和其他域包的 stdlib |
| `internal/aprime/application` | 脚本，读取预测，由使用方定义的 端口；域和 stdlib |
| `internal/aprime/application/uncertainty` | 应用情景 DispatchUncertain；从`internal/usecases/uncertainty` 被一个单独的行为保留片段 23.10 移动，等待独立审查。 |
| `internal/adapters/postgresql` | 现有的SQL适配器； application/domain、database/sql和基础设施 |
| `internal/architecture` | 仅进行边界检查；在冻结的库存之外 `internal/aprime` |
| `conformance` | 测试模型，测试夹具和集成电路；可以导入真实的A′适配器，包括嵌套模块 |
| 遗产`internal/{cli,analyzer,generator,integration,domain,dora,k8sruntime,projectfs}` | 现有的Jenkins CLI；无A′进口 |

未来`coordination`，`evidence`，`intake`，`operation`与真实规则和第一消费者一起创建。 `StoreIdentity` 和存储预测不会仅仅因为重新命名目录而成为域。 `AttemptKey`仍然是应用上下文。 转让不应以再造为幌子，加强验证。

新的设想方案位于`internal/aprime/application/<scenario>`；适配器位于`internal/aprime/adapters/<backend>`；组装位于`cmd/aprime-*`，必要时位于`internal/aprime/bootstrap`。 现有的一揽子计划仍然有效。 Kubernetes/Argo/driver-类型不跨越application/domain边界。 生产domain/application不进口database/sql，网，os，syscall，不安全，crypto/tls，crypto/ed25519和外部基础设施。 进口检查并不显示所有隐藏的副作用：手表是明确传送的，这额外检查了审查。

ARC-01：生产 domain/application使用明确的许可列表stdlib：`context`，`errors`，`fmt`，`math`，`regexp`，`slices`，`strings`，`time`。 任何其他依赖性都要求单独延长可核查的政策。 包的解析并不意味着它所有操作的许可：例如通过fmt和读取时间直接输出。现在手表仍然受到代码纯度检查。

适配器可以使用通用的解码器。 `uncertaintyport → uncertaintywriter`是允许的容量桥。 其他适配器 –适配器连接需要与实际消费者一道明确扩大政策范围。 允许按程序分组，但权威，LOGIN，以及单个集合是由能力决定的，而不是目录的名称。

测试文件和符合性测试夹具可以收集集成路径；它们与生产限制分开核查。 legacy/A混合禁令仍然有效。 卫视扫描这些地区所有Go文件的导入，包括构建标记和嵌入模块。 Go大楼仍在检查进口授权和周期。 扫描区的一个未知数据包需要明确分类。 这不是一个沙盒或运行时间 证书隔离证明。

加密执行位于核查端口/调整器后面。 从数据库中键入的SignatureCheck或`valid`不是永久分辨率：Controller和执行器PEP执行I31检查精确的字节，上下文，以及实际的固定捆绑。 替换算法需要分别检查协议，密钥和兼容性。

**接受执行程序。**

| 步骤。 | 结果和完成标准 |
|---|---|
| 现在。 | 守护当前图表，负导入控制，SHA-pinned动作，最小权限，race/govulncheck，CI 基准，最后两套PG；当前执行状态 单独文档 |
| 在下次转会之前 | 将历史证明检查除以修改和当前代码检查。 旧的包/日志不应重写；新测试不应要求更新旧的哈希值 |
| 最接近的小型重构 | 将不确定性转移至一个绿色切片中所需的imports/runners应用；受影响的PG cases/controls应保留具体结果和失败原因。 |
| 第一个进程 | 依赖组装入口，严格配置，关闭，最小容量池，ObservationWitness 与 challenge/read/sign/submit 作为完全垂直 |
| 第一个外部I/O | TLS/cluster登记，将Observe/MutateOwned证书，RBAC和确切目标分开；负面假想与威胁模式 |
| 以下功能片段 | 证据域、真实加密和使用站点验证、Executor/Controller、CRD/intake和Argo；新数据包与行为同时出现 |
| 迟到的导航清洁 | 遗留在默认情况下会留在同一个模块中；必要时会转移到`internal/legacy`和`cmd/pipeline-tool`。 不需要单独的模块/存储器。 |

adapters/legacy的质量转移不是实验的条件。 如果在最后确定数字之前进行了这种转移，则受影响的概况应重新获得资格。 2 – 所有事物的3日不被接受为确认的最后期限。

别名是类型兼容的，但不会在包换后保留未导出的方法。 imports/runners的转移和机械编辑包含在一次收集的承付中，或者伴有互操作性。 SQL、正式证据和封闭证据在重构承诺中不作编辑。 首先，包所有者的当前WIP关闭。 公共实体通过实体评论来描述；将结合各自的域实体来介绍术语表。

**成瘾和接受。**

根模块的0外差是AS-IS，而不是永久的限制。 pgx驱动程序已经附在了兼容模块上。 它与第一个真实的依赖组装入口一起被允许加入运行时间。 client-go/controller-runtime与Kubernetes适配器一起添加。 需要精确的版本，go.sum，govulncheck和最小的导入区域。 没有消费者，不需要framework/DI。 只安装工具的 govulncheck 被单独安装，root go.mod 不改变。

每一步都要经过相应的Go/PG测试和对第二条线索的只读审查。 SQL签名元数据不计算Go密码；网络COMMIT丢失的合成驱动断层；Kubernetes e2e的假API。 第一步和其余城门的具体执行地点在[22.10 状态](../../../../handoff/ARCHIVE.zh-CN.md#implementation-status-2026-10-22.md)。

[原始文档](../../../../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md)
