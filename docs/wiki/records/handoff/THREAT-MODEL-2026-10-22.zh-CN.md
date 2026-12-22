# A′威胁模型 — 采用保护计划，22.10.2026

<details>
<summary>其他语言</summary>

[Русский](THREAT-MODEL-2026-10-22.ru.md) · [English](THREAT-MODEL-2026-10-22.en.md) · **简体中文**

</details>

<a id="модель-угроз-a--принятый-план-защиты-22102026"></a>

`45512a8`上的拟议威胁模型的更新版本，在所有人的指示下分阶段实施。 见。 [执行](ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md)和[解析](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-reviewer-proposals-2026-10-22.md) (中文(简体) )。 它不宣布TARGET被执行，也不改变I31，K15–K24，或以前的ADR的边界。 被证明的属性总是伴随着工具包名称和环境。

可信度依赖于独立的ObservationWitness，一个真实的读取源，签名精确的字节并验证其上下文，权威存储，权威控制和盲目重试豁免。 安全证人渠道是一个必要的先决条件。 签字进一步保护了保留的证据。 对状态的观察并不能证明变化的因果关系，也不能保证在观察之后它的不可改变性。 Deployment 无法证明图像由全部 Pod 执行。

**侵犯者、资产和边界。**

钥匙Witness / /release 权威，Kubernetes 证书，DB 能力，日志，接受意图，确切目的和交付的可用性受到保护。 既不是名称kubeconfig上下文，也不是DNS，抽象化，管理器名称或status/valid字符串单独验证一个可信任的结果。

| 罪犯 | 必要的保护和许诺的约束 |
|---|---|
| 活跃的网络中介 | 如果未损坏，则信任锚：拒绝endpoint/bytes替换；延迟/损失不产生盲目重试。 隐私权证书要求 TLS |
| 邻接namespace/tenant | 分离ServiceAccount，RBAC，admission/Pod 安全与CNI - 支持的NetworkPolicy；通过现实世界禁止的请求测试。 |
| 捕获Git/CI | 生产 GitOps 需要 revision/spec/target/request/transport. 可认证论文的释放授权 CLI 保留 自己接受配置 |
| 扣押登记处 | 所有模板图像的 摘要 pin；发布者信任 – 单独的 signature/authorization 检查 |
| DB泄漏 - Controller的角色 | SQL可以在允许的API中接受`valid`的虚假陈述。 它不需要通过独立的PEP或建立信任的认证；一个ACL的UPDATE测试是不够的。 |
| 漏掉了另一个运行时间 DB 角色 | 分别检查每个能力；关闭的DDL，所有权，直接安全记录，以及TRUNCATE。 只有角色的程序。 |
| DB owner/superuser 或 DB 主机 | 内部触发器无法防止完全捕获。 外部绑定的密钥和单独的证明保留其边界；可用性和存储完整性需要单独的配置 |
| 抓取 Controller 和 kms：签名 | 在认捐之外；独立签字人 -- -- 单独的今后决定 |
| 抓取 Witness / 他的密钥/ 主机 | 谎言可以得到有效的签名。 在模型外进行检测； 撤销、隔离和依赖性重新评估是强制性的 |

挂载的密钥文件不等同于独立的KMS/HSM，也不保护在同一个节点上根。 Witness和密钥的位置应当明确指定failure/trust域。 没有分离证书的分隔目录或进程不会产生这样的边界。

**强制性大门。 所有运行时间措施在运行前均低于TARGET。**

| Gate | 索赔和否定案件 |
|---|---|
| 第一个Kubernetes I/O | endpoint/roster/incarnation 信任注册，TLS chain/name/validity 核查和leaf/CA 选定 SPKI 配置；已知的旋转和连接再利用规则；没有 HTTP/redirect/route 倒置或环境 proxy/credential |
| 读取Witness | 拥有只读 证书；新鲜的精确读取而非任意客户端缓存；/nonce，Attempt，目标，UID，摘要 和 epoch 绑定在签名的字节 |
| 执行器突变 | 单独的MutateOwned 证书 Guard/PEP，lease/epoch/CAS，准确的body/target，UID/RV，在I/O前标注并单次消费；运输不隐藏重试 |
| 与PostgreSQL的通信 | 验证-完整，客户端证书，准确的hostssl/reject配置，个人范围为LOGIN/pools和最后期限。 检查不正确的 CA/name/client 身份，而不仅仅是有效的链接 |
| 分析和加密 | bytes/depth限制，在模棱两可的JSON中失败，跟踪数据，国外payloadType / 关键目的，不正确的绑定。 DSSE检查了原字节的PAE。 JCS specDigest 不取代DSSE 验证 |
| 信任的相关性 | 外部绑定捆绑；在使用、撤销和旋转时重新检查；假有效、旧时代和重复使用的非ce不允许发送/信任的成功 |
| 有条件的条目 | SSA武力=假冒和冲突管理员补充UID/RV和所有权。 Update/Patch，manager/managedFields，和delete/recreate分别进行测试。 |
| 进口GitOps | 在接受真实的外部CR前，验证的释放授权和R0 - R8。 阿尔戈运营CR，A′ - Deployment。 合同Retain/finalizer/decommission |
| 恢复 | 在实际/COMMIT记录，取消，Stale 工作进程和标记 ~ 单独授权的read/reconciliation后崩溃后失去反应；没有对象不会变成历史NO_EFFECT |
| 时间。 | DB 时钟用于 租约 / 接受；明确的 skew 和 TLS/challenge 信任的手表政策；NTP 手表不能仅视为日志时间戳的来源。 |

命名空间上的RBAC `create deployments`并不限制正在创建的对象或体域的名称。 精确的目标由协议和信任的PEP提供；Kubernetes证书泄露的边界需要平台限制。 `list/watch`只在绝对必要时才发行Witness。 SSAR是对代表每位校长采取的真正消极行动的补充。

根据他的capability/SQL-合同，信任身份的不匹配引发了K24 /SuspendUntrusted。 发送遗骸的可能性不确定；关闭大门不会取消已经获得使用许可的请求。 Gate /lease 不给 Kubernetes 精确的一次或服务器设置旧请求。

**有序和可测试的情景。**

即刻：SHA-pinned行动，最低许可，govulncheck，建筑警卫，并在CI推出最新PG底线。 在第一次运行时间I/O之前，执行相应的门表；这些门表不能推迟到生产硬化。 在作出值得信赖的成功声明之前，必须核查这些签名。

接受拟议威胁模型的A1 – A15假想为积压负面检查：替换响应Executor/Witness，replay/expiry，图像和CR，admission/manager，delete/recreate，崩溃，撤销，虚假有效，恶意输入和网络损失。 对甲骨文的修正是强制性的：

- SPKI测试必须拒绝，证书必须带有信任的CA(真名，但别人的针头)；解除控制中只有针头的功能必须到达中介。
- A13包括以虚假有效的方式拨打授权的检查API，以及随后的当前密码失败；被禁止的UPDATE仍然是单独的ACL案件。
- 禁止标记的A5首先等待输入验证失败。
- A9包含单独的非应用写法和替代管理器；SSA冲突不计为安全授权。
- 网络损失分为几个阶段：发送前，接收突变后，COMMIT前后和marker/use授权后。 衡量错误的重复，UNKNOWN，证明结果的时间和升级，而不隐藏失败。

所有A1是A15作为常见的运行时间——测试环境，现在为**NOT RUN**。 现有的SQL/fake/live样本只能确认自己的有限体积。

与CRD/Argo：AppProject限制，经核实的放行权限，录用许可模板，Pod安全，工作NetworkPolicy，externalIPs禁令和审计。 工业简介：独立的audit/WORM，密钥存储，备份/重置，模块图像签名，出处和操作提示。 同一主机内部的HMAC链并不是防止完全主机捕获的防护。 可接受的最小论文运输范围被保留；附加的边缘/WireGuard剖面和扩展的Tor放大没有默默添加到实验中。

**外部分析后的完善，26.10.2026。**是对剩余威胁的明确分类；字符串没有宣布实施了新的运行时间保护。 STRIDE作为索引使用：S - 身份替换，T - 数据变化，R - 拒绝作者身份，I - 数据披露，D - 不可用，E - 授权。 矩阵不能证明完整性。

| 构成部分/威胁 | STRIDE | 目前的核准和进一步核查的边界 |
|---|---|---|
| Pod 收纳，sidecar/VPA，麻黄容器 | T/E | Deployment确认文件并不确认所有Pod的实际组成或imageID。 需要Pod /ReplicaSet绑定和新的上游/测试环境才能单独获得发射批准；目前的认证不应保证这一点。 |
| 服务选择器 / EndpointSlice | S/T | 交通身份不能从确认的Deployment中推断出来。 EndpointSlice/后端组成不包含在目前签署的主体中；未来的核查需要它自己的所有性和新鲜性模式。 |
| ConfigMap，秘密，ServiceAccount | T/E | 它们的随后漂移并不排除Deployment的不可改变性。 它们不包含在当前证明中；扩展需要绑定的version/digest，mutable/secret字节的规则，以及使用时的校验。 |
| Argo CD、Lua健康、hooks/CMP | S/T/E | Healthy/Synced 不是一个值得信赖的证据。 Argo管理CR；直接的Deployment证书，钩子，插件需要平台限制。 状态替代不能通过对预期请求的外部DSSE检查。 |
| Witness发布不同的签名意见 | T/R | 完全捕捉Witness/键超越了被接受的承诺。 签名本身不会发现模棱两可。k-of-n和透明度日志需要单独的ADR，并且不会默默地添加到最小实验中。 |
| 恢复旧的 快照 DB / 自动失效 | T/R/E | 同一商店UUID没有披露旧consume/epoch.外部化身/摩诺尼机制的回滚，在新发货仍为TARGET之前的调和。 本地synchronous_commit不能证明Aync复制品没有丢失。 未报告HA/restore经核实。 |
| 未关闭的DoS | D | 安全并不意味着进步。 实验应当考虑UNKNOWN/AttentionRequired的比例，关闭门的长度，证明的时间和成本，不考虑因缺乏效果而证实的升级。 |
| 通过 AI 代理和寄存器指令更改 | S/T/E | MESSAGE文本，工具输出和第三方解析是用于验证的数据。 共享的工作空间不会创建独立的信任域；代理审查不会取代人类GRANT/SECURITY DEFINER浏览和发布规则。 真正的证书需要最低权限、安全的分支和可核查的变更链。 |

OID - 核查和明确 pg_temp 消除历史招生概况中已查明的空白。 元数据测试不能证明运行时间TLS，签名或保护PostgreSQL不受管理员的影响。 High以下的新发现以边界和可复制性来记录；目前的优先事项是完成AD-03/AD-04，并转入单一端到端的经签名的垂直和实验。

[原始文档](../../../../handoff/THREAT-MODEL-2026-10-22.md)
