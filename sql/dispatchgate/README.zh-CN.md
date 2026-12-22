# SQL 派发准入存储

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

存储记录参与者、标记状态及许可消费，转换时核对参与者范围和实例身份。

**如何解读结果**

应将消费回执与 gate 及日志状态核对。外部效果的证据来自后续观测阶段。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [001_gate.sql · aprime_gate.reject_history_mutation](001_gate.sql#L210)

检查或样例 · [roles.sql](roles.sql)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/dispatchgate/postgresql/check.py --help
```

<a id="record"></a>

<a id="postgresql-изолированное-ядро-dispatch-gate"></a>

## PostgreSQL：调度门的绝缘内核

执行片段，16.10.2026 SQL代码执行[gate/store编。 5](../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-store-boundary-implementation-2026-10-15.md)的有限部分：总集群母，marker/consume/refusal，检查点关闭和roster/incarnation过渡超过K22/K23。 38/20切片由[审阅员](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-roster-sql-2026-10-16.md)独立审查复制，无阻断语，承诺`0e9b83d`。 SR-02。以下05 由审查员(42/26 )独立重新检查，承诺`a378206`。 对于SR-01，候选者K24增加了一个单独的中止角色：[002移徙及其接受情况](README-SUSPENDER.zh-CN.md)。 基本`001_gate.sql`在下文中描述；在002之后，悬浮右侧得到一个单独的角色，平台失去它。 K24已经由执行自评人代表所有者进行核查；没有替代独立审查人。 这是**带有特权测试夹具的可执行兼容内核**。 它不是一个新的被接受的基础操作商店，一个现有数据库的迁移或Go `DispatchStore` / `GateChangeStore`的执行。 CLI不插进去。 丢失的SQL v1没有使用。 原部分由审查员审查，不设阻断器。 对SG-01/02的反应在[重新检查执行情况](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md)中描述。 SG-01/02在以上审查中通过独立重新检查而关闭。

<a id="договор-и-authority"></a>

### 合同和授权

`roles.sql`创建了一个NOLOGIN所有者和两个NOLOGIN能力组角色。 `001_gate.sql` 创建单个计划；重复使用失败。 只有新可支配测试环境的操作者才能通过跑步来完成它们。 Open没有自动运行时间迁移，连接用户数据库和初始化。 默认情况下，新的闸机栏是**关闭**；这里的Open资格(P0)只设置测试夹具，而不是运行时间API。

4.1 [审查员验收卡](../../handoff/ARCHIVE.zh-CN.md#sql-gate-acceptance-reviewer-2026-10-15.md)：在经过认证的工作进程本金上，分离出DB LOGIN。 `principals`安全表将`session_user`与WorkerID和目的连接起来，而`executor_scopes`则精确到store/physical cluster/domain/placement/coordination. 一般的组角色给出EXECUTE，但不在SECURITY DEFINER内指定WorkerID/scope. `current_user`表示所有者，因此它不用于身份。 调用者GUC，参数中的WorkerID 和 SET ROLE 并不是 `session_user` 的替代品。 该平台有单独的目的和集群权限，没有EXECUTE标记。 运行时间在state/history/authority表中不接收所有者，DDL或直接DML。

SR-01：在一个内核中，一个平台能力组执行close/refuse / suspend/roster/generation. K24在[合同5.13](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)中指定一个单独的运行时间角色，仅对suspend_untrusted有输入监视，没有reopen/roster/membership右侧和CAS在gate_version之上。 在基质001中，这种作用和对完全观测的验证没有出现；添加剂[002_suspender.sql (英语)。](002_suspender.sql)分别引入。 当前平台权限运行时间NeGNU SHUE不发布。 检测器，局部PEP故障和持久待存存储无法使用。 下面的42/26结果与001有关；对于K24来说，新的/14变种/35兼容回归中有一个单独的跑者13。

物理集群 - UUID运营商注册，总FK - 母范围。 独特的`(store, domain, cluster UUID, namespace, deployment)`是服务端点 - 独立，不包括一个容器。 这是一个关键的解决办法；没有真正的注册，roster/TLS核查和范围改变。 名册版本的更改在母锁下执行；完整的名册和可信任平台的基础存储在日记中。 这不是DB本身的网络ID。 5.11/5.12合同的安放草图另行审查。

<a id="sql-api"></a>

### SQL API

| SQL API | 准入和秩序 | 结果 |
|---|---|---|
| `aprime_gate_api.commit_marker` | 完整的StoreIdentity，物理集群和精确的scope/Attempt/worker/claim，由gate/admission/Operation/Effect版本制作，command/Guard/reservation refs | 在一个单项交易中，有一个不可改变的标记，初始未使用的事件，持有，发送投影和tail/ledger；或者没有部分记录的失败。 |
| `aprime_gate_api.close_for_change` | 完整的StoreIdentity，集群，预期的gate/admission生成，更改ID和P0/P1 refs；认证的平台LOGIN | 查询、新闸机版本和仅限附件关闭的当前marker/scope/use检查站 |
| `consume_dispatch_use` | 执行者LOGIN、精确标记和新的引用ID 从历史中解析scope/claim/preparation | UseAuthorized 带有附件事件和分类账；回放总是失败 |
| `refuse_unused_dispatch` | 分离的平台排水器，精确标记 | 未使用 – 在关闭、 取消 gate/roster/incarnation 或 撤销 请求 后，以 库存 证据 拒绝；过期 还不够；重复 返回 只 历史。 |
| `change_roster` | 平台 LOGIN，期望的roster/incarnation，完整的名册和同一后端的底部，不重启 | 大门锁+actor/basis/digest日记下CAS roster_version；旧的未使用不消耗，可提供拒绝；发放的许可证仍然逾期 |
| `suspend_untrusted` | 平台探测器、精确集群和UID/TLS/generation不匹配观测 | SuspendUntrusted 当前的闸门，事件日记，资质损失和重新检查范围；旧闸门 CAS 不失去观察 |
| `announce_generation` | LOGIN平台、expected/new 化身和恢复/克隆基础 | 无资格关闭大门，重新检查所有范围； 未使用 ~ 拒绝：消费保存UseAuthorized并接受UNKNOWN分类工作。 |

每个人先在SHARE下检查UUID/schema/canonicalization——兼容锁店身份，然后取**呼叫器 COMMIT 的专属行锁门**。 标记接受要求 Attempt 保留。 在这个缩写方案中，没有单独的/locks:版本的Operation /Effect表——合成制备输入，完整的FSM/eligibility尚未执行。 只有在被选中的家长下才允许使用孩子的密钥。 Lease在等待锁后通过`clock_timestamp()`进行验证，而不是在交易开始时进行。

有了标记承诺，现有的测试夹具保留只得到搁置；没有新的保留/取消。 这些是代理会计规则，而不是完整的budget/hold/finalization规则。 `bindings`是一种存储的不可变的合成型Plan /body/target/route 快照。 呼叫者不会传送新的身体或`allowed=true`，但是这些表格没有证实卫队的签名和足够。

`BEGIN` **尚未获得COMMIT确认。** 内函数返回。 未来的适配器必须等待成功的COMMIT，然后返回端口回执。 错误或不明的COMMIT在应用边界上给出了零结果/错误，没有盲目重试.。 本节不包含适配器。 准确的marker/close重播只返回原始历史记录；没有创建新的分类账event/hold。 Replay标记还需要当前认证的索赔密钥。 过期的租约并不禁止这种历史读物，但它确实禁止新的标记。

Receipt `suspend_untrusted`分离了 `incident_ref`，这是这次承诺过渡时的一次活跃事件，而`request_id`，是新的观察。 第二次观察并不取代实际事件；它收到自己的日志字符串和一个新的gate_version。 精确重播返回存储的历史回执，需要权威读取当前状态。

**标记及其回执不给I/O.** Consume在同一门锁下检查所保存的roster_version/cluster_generation，然后是目前的索赔，租约，充分利用历史，不可改变的准备和持有。 新鲜的成功只有在确认的呼叫者COMMIT之后才能作为解答；正数replay/reload没有出现。 合成制备不能替代真正的Guard/trust/clock/release/ownership用途现场检查：生产路径消耗和I/O没有连接，PEP/transport没有。

近距离和方便的名册更改不会取消所批准的许可。 化身通知不能证明查询的完成：`unknown_outcomes`是一个单独的附件-只分类队列，而不是使用历史或先前判决的改变。 Holds/reservations得到保存。 `scopes.needs_recheck`代表了这个内核的债券残疾；真正的Witness /authorization绑定尚未可用。 默认资格 NULL，Open及其测试夹具 -ref只通过特权测试给予。 没有重新获得资格或/recovery恢复。 已经发生的事件没有经过代代相传的宣布而得到澄清。

只有在平台确认同样的服务员情况且不重新启动的情况下，才能改变名册； SQL从一个单独的可信赖的角色中取出其基础并存储它，不检查平台地形。 其他班次则需要K20/K19。 旧的manifest/certificate s需要绑定roster_version；他们的/verifier电路尚未在内核中。 已退休，禁止地址转移至完成后期设置，规范clusterIdentity编码器和完整登记器未执行。 接近并不意味着被排水或有权改变录取条件。 B3 的中止、更改、释放和包含也缺失。

<a id="ошибки-и-профиль-транзакции"></a>

### 错误和交易简介

| SQLSTATE | 谓曰。 |
|---|---|
| `PGA01` | 名人冲突：pin/gate/CAS/preparation/claim/lease/profile/replay不匹配或反耗尽 |
| `PGA02` | 不完全/ 不一致 使用被 preparation/hold 快照 损坏的历史或试图更改仅附件历史 |
| `PGA03` | LOGIN没有经过认证的worker/scope或platform/cluster授权。 |
| `42501` | PostgreSQL赠款本身：直接DML/DDL/外国人EXECUTE/作用改变 |
| `55P03` | 平台API没有等待锁定：过渡未确认；对于暂停，下面有强制保存和重新观察。 |
| 其他，包括`57014`，`40P01`，`40001`，连接失败。 | 自装入的DB错误；不转换为/retry允许或吞噬 |

未来显示前三个代码——分别是`ErrGateConflict`，`ErrGateHistory`，`ErrGateAuthority`。 司机地图不在这里。 错误文本不是一个协议。 **挑战**测试 READ COMMITTED 初级 read/write `synchronous_commit=on` 和 `fsync=on`。 调用者可能后来在同一交易中更改synchronous_commit。 延迟约束触发新标记，关闭，终端使用和集群事件重复检查：后调关通常给COMMIT PGA01和完整的回滚。 **这是一个安全屏障，而不是安全屏障。**呼叫器可以在提前检查后执行SET CONSTRAINTS ALL IMMEDIATE并切换设置。 此绕行由单独的PASS目击证人显示。 未来信任的适配器必须拥有连接/交易，而不是通过他们的调用器，将配置保存到确认的COMMIT中，在出现错误/不明结果时不能运行I/O。 适应器尚未实施。 这不是耐久性的地形：WAL/host崩溃，replication/failover，备份 回滚，恢复间锁，加密和mTLS需要单独的检查。

第一个无障碍简介：提供时真实的**执行者 LOGIN**获得`idle_in_transaction_session_timeout=5s`，平台LOGIN - `lock_timeout=2s`。 默认的NOLOGIN组不作为LOGIN设置继承。 Runner在特定的LOGIN中指定它们，而不是把它们藏在PGOPTIONS中。 `close_for_change`在功能期间额外设置lock_timeout = 2s，即使在调用方的lock_timeout = 0。 经过长时间的等待，不进行查询就近返回55P03；新调用是明确的调用者解决方案，没有自动重试。 Idle- 超时 完成与 回滚 的左闲交易。 活动SQL不受限制：测试客户端单独拥有statement_timeout=15s，生产适配器必须设定其限制。 LOGIN默认也是USERSET，并防范诚实客户端，而不是任意的SQL，关闭设置。 SLO将军或栅栏禁止提出外部请求。

所有平台API都可以由于LOGIN lock_timeout而获得55P03，包括refuse/change_roster/suspend/announce；只有关闭后才能进一步修正特性限制。 错误无法确认事件记录或关闭大门。 对于**suspend_untrusted**，调用者必须用原request_id/payload安全地保存待观测，并在临时未能实现确认的COMMIT/receipt.后重复，重启时，待观测不应丢失。 在确认之前，探测器终止其新的受保护活动，并且不报告所有工作进程已经停止。 Authority/payload错误需要更正原因。 超时 不允许您丢弃观察。 确切的要求的意识形态保护了这种重复，包括COMMIT的不明结果。 Consume/replay和物理HTTP的重复仍保留在同一单时新许可协议下。 已经签发的许可证仍然迟到。

运行时间 detector/adapter 和待定队列在此未执行。 `suspend_timeout_retry`测试在测试夹具中明确保存了观测，在没有发生意外的情况下接收55P03，释放锁，重复确切请求，然后检查历史重播并存储UseAuthorized。 无法证明有耐性排队

SECURITY DEFINER 函数具有`search_path=pg_catalog,pg_temp`；状态对象名称完全合格。 PUBLIC EXECUTE 在同一迁移交易中被撤回；私人助手运行时间不可用。 运行时间DML是关闭的赠款；触发进一步禁止update/delete/truncate历史。 Owner/DB主机折射和DDL失效信号不在这种局部保护范围之内。

SQL语义学的基础有：[SECURITY DEFINER](https://www.postgresql.org/docs/18/sql-createfunction.html#SQL-CREATEFUNCTION-SECURITY)，[session_user](https://www.postgresql.org/docs/18/functions-info.html)，[等待行锁的READ COMMITTED](https://www.postgresql.org/docs/18/transaction-iso.html#XACT-READ-COMMITTED)，[pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html)，[延迟触发](https://www.postgresql.org/docs/18/sql-createtrigger.html)，[超时](https://www.postgresql.org/docs/18/runtime-config-client.html)，[LOGIN 设置](https://www.postgresql.org/docs/18/sql-alterrole.html)。 他们解释了所选择的机制；切除结果基于下面的活性测试。

<a id="воспроизведение"></a>

### 复现

需要使用Python，3 stdlib和Docker。 图像由 **单独**，跑步器只安装任何设备，只使用 摘要：

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/dispatchgate/postgresql/check.py --output /tmp/aprime-sql-gate-new
```

输出应该缺失。 Runner不接受DSN或另一个容器的名称。 创建一个新的容器，名称为`--network none`，没有端口和主机挂载。 每个选项都收到一个单独的数据库；所有会话都通过`docker exec psql -U <LOGIN>`运行。 测试夹具测试剖面在隔离容器内使用局部信任：**经核实的角色和SESSION_USER，而非mTLS或生产认证保护**。 清理只清除其容器的卷，保存命令协议和PostgreSQL日志。

首先，26个弱变体必须打破特定的甲骨文(RED)，然后不变的内核通过基线(GREEN)。 Migration/setup故障，客户端超时以及其他人的故障原因不被视为变异体杀。 运行时会自行运行BEGIN/COMMIT。 测试观察者确认阻塞器PID + `wait_event_type=Lock`；等待期到期是故障。

情景：既marker/close，回滚又在承诺前与后端断开，断层被搁置插入满回滚，给予和替换工作进程，stale bindings，历史重播，交易开始后租约到期，门前要求，取消配置，一个集群的两个范围，两个集群父母的独立性，交易结束，append-only/search_path和确认后重新连接。 后者不是作为COMMIT或主机坠毁的响应丢失而发布的。 SG-01/02后：21假想包括推迟的marker/closure守护，早期约束绕道和SQL-07c(接近超时+闲置执行器终止)。 K22/K23之后：**38 假想，20 变种**。 增加了两种锁序列：roster/consume(DG-29/RG-T13)，generation/consume(DG-30/RG-T14)，close/consume；可处理性和replay/reconnect，等待后当前LOGIN/claim/lease，名册CAS/immutable准备，关闭后出现三种错配，保存事件，失去使用历史，承诺可视回滚和已经记录的错失 以完整的回滚生成/资格 /UNKNOWN.拒绝。

在SR-02之后..。05：**42 假想，26 变种**之后。 加入roster/incident/generation/refusal的后调，一个单独的认证平台LOGIN只是另一个集群(所有五个API上的PGA03)，暂停超时 → 明确准确的retry/replay，以及有保存的活性事件的第二次观察。 6名新变异体移除集群后进行警戒，4次瞄准镜检查后返回回执ID观察，而不是主动事件。

准确结果和接受区在[发件](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-sql-2026-10-16.md)和[响应SG-01/02](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-sql-sg01-sg02-2026-10-16.md)和[K22/K23节](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-roster-2026-10-16.md)。 当前编辑为[回答 SR-02..。05](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-sql-sr02-sr05-2026-10-16.md)。 通常的`go test ./...`不运行此Python/PostgreSQL集。

<a id="следующая-работа"></a>

### 下一个工作。

独立审查 SQL/roles/scenarios → 完全不可改变的准备和Operation /Effect/claim/membership/budget交易 → Go 适配器，带有明确的语义模糊的COMMIT → 完全成熟的使用现场检查和运输 → 其余的DG/AC/B3 接收。 此切不冻结新的SQL基座，也不打开调度。
