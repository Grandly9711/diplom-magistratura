# 派发许可的形式模型

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

模型状态包含参与者、标记及许可消费情况。TLC 在指定配置边界内遍历状态转换。

**如何解读结果**

引用结果时须记录配置、不变量和模型边界。模型检查无法单独证明实际数据库或集群行为。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [DispatchGate.tla · Init](DispatchGate.tla#L47)

检查或样例 · [check.py · main](check.py#L156)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

<a id="record"></a>

<a id="ограниченная-tla-модель-dispatch-gate"></a>

## 有限TLA+型号的调度门

执行切片，16.10.2026：K20并采用K22/K23[规格 gate/store](../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-store-boundary-implementation-2026-10-15.md)。 原K20型由审查员独立审查：GR-01/02由[检查](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md)关闭，TR-01由[交叉核对](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-tr01-2026-10-15.md)关闭。 **注册扩展名由审查者独立审查，而不封杀备注**([审查](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md))，承诺`555c056`；TL-01的灵敏度限制说明如下。 运行时间没有连接。

`DispatchGate.tla`描述了原子商店的交叉口，过程-局部许可和物理航运。 `CHECK_DEADLOCK FALSE`被明确选择：关闭门，UNKNOWN和疲惫的终点边界允许停站。 公平性和临时生活性房产是不存在的。 这是对有限配置的安全模型的检查，不是进步的证明，也不是无限的系统。

<a id="воспроизведение"></a>

### 复现

你需要Java和一个单独的官方[tla2tools.jar v1.7.4 变速器](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4) Runner不下载任何东西，并检查SHA-256。

```text
936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88
```

```sh
python3 -I -B formal/dispatchgate/check.py \
  --jar /absolute/path/to/tla2tools.jar \
  --output /tmp/aprime-dispatch-gate-tlc-new
```

输出应该缺失。 OpenJDK `25.0.4.1`，TLC `2.19`，一个 工作进程，BFS，指纹 多边 0种子 1，堆积 768 MB。 在这个沙盒中，内置的RMI TLC需要本地的套接字权限。 该工具存储在寄存器之外；散列锁定工具，而不是供应商的独立认证。 官方[TLC文档](https://github.com/tlaplus/tlaplus/blob/master/general/docs/current-tools.md) (中文(简体) )。

首先，23弱化的拷贝必须突破其命名的无变体(RED)，然后8基线将队列排尽而不违反(GREEN )。 随后是10个人可接触性证人和4命令辨识检查。 反例只接受出口12，即所希望的无变体和微量物的名称。 parse/setup/Java错误，其他原因，超时和悬停均不被接受。 Baseline/control-holds需要退出0和一个空队列。 检查 哈希值 前后，并在 wall/monotonic 上睡眠主机，每个案件和全包。

每个案例都会保存有效的`.tla` / `.cfg`，命令，哈希值，日志和跟踪。 元数据 TLC在自己的临时目录中创建并删除。 TLC使用指纹，日志有碰撞风险评估。 Go/SQL/TLA + 的等效性尚未得到证明。 `go test ./...`不运行此型号。

<a id="конечные-конфигурации"></a>

### 最终配置

全部8个测试**27 变量**，没有state/action限制，模拟或深度限制。 边界由有限的常数界定。

| 配置 | 区域。 |
|---|---|
| `DispatchGate` | 原K20：1集群，2物理查询，claim/trust 1。2，1更改。 |
| `Isolation` | 上一个 K20：2 集群，1 请求，1 更改为集群 |
| `UnknownContinuity` | 上一个 K20：1 请求，连续性未知，碱基未发布 |
| `TwoChanges` | 前一个 K20：1 查询，2 顺序更改 |
| `CorruptProjection` | 上一个 K20：特权回归 改变 ~ 被保留历史所淹没 |
| `Roster` | 1组/组，名册 1..。2，化身 1，claim/trust 1，1 招生变更。 |
| `Registration` | 1集群 /2请求 roster/incarnation 1。2，claim/trust 1，1 招生变更。 |
| `RegistrationIsolation` | 2集群，1请求，roster/incarnation 1...2，录取变更禁用(`MaxChanges=0`)。 |

在前5个版本中，新版本限制为1：注册过渡禁用，之前的K20重新检查。 新注册的隔离并不能取代之前对两个组的录取暂停的核查。 确切的states/depth/timing位于[最终运行](../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-registration-tla-implementation-2026-10-16-evidence)中。 被接受的旧跑道用其有效来源保存。

<a id="переходы-и-границы"></a>

### 过渡和边界

| 行动 | 意义和可核查条件 |
|---|---|
| `Prepare`, `CommitMarker` | 不可移动的command/marker 将gate/admission/claim和roster/incarnation. Guard/target/route/reservation绑定在外部核查中 |
| `Consume` | 未使用 ~ UseAuthorized 在当前版本中一次；丢失的回复不给本地许可 |
| `Send`, `Restart` | 一个信任的呼叫会消耗许可；重启时只失去本地许可，使用不重设 |
| `Refuse` | gate/roster/incarnation关闭/残疾或流离失所索赔后未使用；期满不足；没有拨打人CAS的共享分类账 |
| `ChangeRoster` | 共同原子边界下的简单路径 K23：不重启的同一apiserver - 平台的前提。 旧的/proofs stale 命令，不允许撤消 |
| `AnnounceGeneration` | K22：关闭大门，合格=虚假，装订重检； 未使用 ~ 拒绝，UseAuthorized 被保存为单独的未知的真数。 |
| `Incident` | 经核证的基地损失检测，包括UID/TLS/incarnation不匹配 SuspendUntrusted，不自动重开 |
| `Complete` | 足够准确的B09物理完成的证明是一个外部前提。 UNKNOWN分类法在新化身中不删除。 |
| `Close`, `StartDrain` | 全面封闭截断和排水；舞台与不可改变的屏障不同 |
| `IssueBasis`, `Certify` | 外部连续性和完成性； basis/certificate 链接 roster/incarnation，信任和分类账 |
| `BeginChanging`, `Abort` | 当前证书或注销在以足够不可变的P0更改前；新的中止代号，保留hold/late-set/history |
| `ReplaceClaim`, `Expire`, `InvalidateTrust` | Claim /lease/proof 无效；不是 撤销 已发放许可 |
| `ProjectionRegression` | 只有腐败配置；回归不会擦除 changingEver |

新的化身没有requalification/resume的动作：在事件发生时关闭或悬浮的遗体。 真正的约束用每个集群一个重新检查的旗帜来表示。 完全注册、认证角色、endpoint/TLS/UID、平台临时核查和未事先通知的恢复等都不采用模型。

<a id="safety-чувствительность-и-свидетели"></a>

### 安全、敏感性和见证人

先前的变异者19有8种补充：当前在commit/use的登记，是否有一份拒绝残疾的名册，变更时的登记证书，宣布后关闭/丢失/recheck的资格，拒绝旧的未使用者，旧UseAuthorized的UNKNOWN，以及另一个组别中没有UNKNOWN。 检查。commit/use查询**发布时**不需要与以后的注册相同：已经发放的许可仍然逾期。

23变种包括前作的13和新作的10：在marker/consume/refusal/certificate失去名册警卫，自动开启，保留资格，recheck/refusal/UNKNOWN跳伞和改变另一个集群的标记。

**灵敏度边界TL-01。**型号在AnnounceGeneration/Incident型后没有重新开放：在Prepare型/CommitMarker/Consume型中合格，在CommitMarker/Consume型中化身和拒绝型则被Open型测试吸收。 没有这些警卫的3份 登记局也一样 519 192 (b) 国家没有违反《公约》的情况(第6条)[审查员](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-registration-tla-2026-10-16.md))。 因此，他们对个人变异体的需求没有得到确认；名册上的警卫是可区分的，因为容易的名册变化离开Open。 在增加重新资格时，需要单个incarnation/qualified守卫变异体。

10可达性证人与PASS安全性分别测试：前5名(迟发、超会后发送、失耗回复、与UNKNOWN断绝关系、故障时拒绝)和5名新证人：

- `NoSendAfterRoster`：Prepare → 标语 → 包语 → ChangeRoster → 发送。
- `NoSendAfterGeneration`：Prepare → 标语 → 包语 → AnnounceGeneration → 发送。
- `NoOpenRosterRefusal`：上一个版本的标记在Open收到拒绝。
- `NoMixedGenerationStates`：广告拒绝一个未使用，将另一个UseAuthorized留作UNKNOWN；拒绝时的化身被考虑进去。
- `NoStaleRosterCertificate`：排水证书在名册变更后仍为历史，不给出"变换"新决议。

`rosterAtSend` / `incarnationAtSend` / `refusalRoster` / `refusalIncarnation`是历史观测，不是卫士。 拒绝版本排除了误报 on Rejectione → ChangeRoster。 控制副本对此进行了单独核实：其中禁止拒绝列入旧名册。 老检验员给假证人 改正后排队排气无违纪。

另外两张控制副本禁止ChangeRoster/AnnounceGeneration，如果您有许可证的话。 在每次迟交的货运中，都无法到达0出口，而且仍然可以改变登记(12出境)。 它们是4个顺序区分检查，**没有**拟议协议变更或撤销许可。

`NoBlindRedispatch` 指单个物理 /marker. 同样的...Effect 重试，Operation 寿命周期，Advisor，Witness 协议，Argo CD常规 P1 恢复资格、重新获得资格、 SQL locks/WAL/restore 且运输重试未经核实。 存储动作的原子性和证据的充分性是由环境给出的。

[SQL K22/K23型电力机车](../../sql/dispatchgate/README.zh-CN.md)由审查者独立核查；正式型号不会自动延长SQL/Go接受区。 完全DG/AC/CT/B3 - NOT RUN，B3关闭。 新截断的最终交接方式是[这儿](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-registration-tla-2026-10-16.md)。
