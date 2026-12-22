# 尝试存储契约

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

测试套件取得独立存储的工厂，通过同一接口提议新尝试、读取状态，并检查响应不确定后的恢复。

**如何解读结果**

重新读取时核对版本和历史。下一步动作需要独立的 Guard 许可。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [ports.go · StoreIdentity](../../internal/aprime/application/ports.go#L15)

检查或样例 · [suite.go · Run](suite.go#L66)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/attemptstore
```

<a id="record"></a>

<a id="контракт-attemptstore-proposal-без-dispatch"></a>

## AttemptStore合同：未发货的投标书

`Run(t, factory)`是[`application.AttemptStore`](../../internal/aprime/application/ports.go)端口适配器的可重复使用的套件。 适配器测试向工厂传输单独的可支配存储；包导入不创建数据库，不应用迁移，也不运行网络操作。 该工厂目前仅供`suite_test.go`型突变试验型号使用。 PostgreSQL适配器，新电路和真实的租约时钟都不见了。

套件直接调用`CommitAttempt`：一个成功的`AttemptService`预测试无法将缺失的门藏在适配器中。 成功承诺后，将测试一个独立的`Inspect`和一个新的运行时间`LoadAttempt`。 完整的快照被检查：Operation，Plan，安放，Effect和Attempt历史。 可容忍的改变完全是一个新的`Proposed / NotCommitted` Attempt；预定，Guard，标记和外部的I/O分辨率没有出现。

| 脚本 | 核证行为 |
|---|---|
| 第一项提案，与UID/opaque RV更新 | 维护不可改变的背景和先决条件 |
| 两本等效的杂志 Effect 快照 | 在没有依据、顺序和版本的情况下保留确切事件，而不恢复快照日志 |
| 已撤销的日记检查 | 更改返回的视图不会改变录音或运行时间负载结果。 |
| 可重试投影背后的短日志 | 以 0 快照 装入失败；直接承诺不信任投影；日志返回还原 load/commit |
| 可重试投影后相同长度/版本的有效日志 | 装入返回日志事实或零失败；承诺不允许重试过时的投影 |
| 发送或 `NO_EFFECT` 取消后重试 | 保存整个历史，包括以前的标记和打字基础 |
| 关闭，未知Operation； cancel/supersede 旗帜 | 拒绝，即使本地可重试的孩子 |
| 修改当前 CAS 的已接受上下文 | 对目标(cluster/namespace/Deployment/container)和其余8个意向字段进行选择 |
| 重新定向的放置，Operation /Effect 版本不变 | cluster/namespace/Deployment失败，但不改变相邻范围 |
| Stale Operation /Effect 版本 | `ErrConflict` 拒绝，无记录 |
| 外国商店元数据，范围，身份，worker/epoch | 装入并执行失败，不更改原始记录 |
| 更改worker/epoch，租约 到期 | 拒绝老主人犯罪 |
| 过期的当前索赔：装入、查询、然后承付 | 允许阅读完整的故事； 租约 不更新；承诺拒绝；新的活的主张读写，旧密钥失败 |
| 过期索赔，外国人工作进程和划时代-1 /epoch+1 | 直接负载以 0 快照 失败；准确的当前密钥仍然读取历史，过期未移除 |
| Open /UNKNOWN/current 缺勤/其他不容许的结果 | 没有盲目重试。 |
| 虚假/重复的AttemptID | 拒绝；唯一性也在一个商店的Effect /scopes 之间检查 |
| 两个同版本的竞争性团队 | 1个CAS赢家和1个新Attempt赢家 |
| 1个AttemptID，2个竞争性Effect s | ID的一位所有人，未变 |
| 取消上下文，缺少 Effect | 已知拒绝；缺失条目未初始化 |
| 两个综合范围 | 另一种范畴被否定；一种范畴的工作不会改变另一种范畴。 |

`Fixture`将运行时端口与setup/inspection钩子分离。 工厂必须隔离每个子测试，为合成的参考器准备辅助记录，并通过`t.Cleanup`登记清理。 `Inspect`即使在失去工作进程索赔后也读到权威条目，而不返回缓存的建议书。 `InspectJournal`是强制性的：独立地按承诺顺序读取准确的保存记录，包括非基准事件。 返回的切片必须从记录中分离；空切片和零切片与没有事件相同。 `SetJournal`对腐败是强制性的 测试夹具 RP-01：只替换日记，保留全投影，承诺版本和主张。 这是一个特权不匹配的插入，而不是运行时间 API 更改附件- 仅记录历史。 `truncated-journal-at-use/{cancelled,no-effect}` 移除了投影后允许重试的终端条目。 运行时负载必须以零快照拒绝，直接承诺 - 拒绝而不修改所有/entries记录，包括相邻范围。 一旦原日志被退回，负载和通常的承诺就必须通过。 因此该集检测到一个信任投影而不是重播的适配器，而测试夹具则通过输掉租约来掩盖拒绝。 如果接受的方案排除了构造上的不匹配，则需要单独测试其约束和协调断层界限；不能禁用约束或不易地替换运行时模式。 `SetOperation`也被用于故意自相矛盾的投影测试夹具：它是对上下文检查的断层注入，不允许运行时间改变接受的意向。 `SetPlacement`类似地只更改了放置投影，保留了Plan和Operation的/Effect版本；钩子对所有工厂都是强制性的。 这并不是关于未来计划所允许的安置的可变性的决定。 在整合现实世界计划时，您需要将这些测试夹具 s 与其不可改变的制约一致；您不能悄悄地关闭约束或者用绿色结果取代现实世界的`CommitAttempt`。 在出现负面的安置情况后，必须通过原安置返回和通常的承诺。 这个阳性对照 N-3探测到测试夹具，它以过期的租约来掩盖故障。 个人阳性对照对`SetOperation`的类似潜在副作用不包括在内。 `ReplaceClaim` / `ExpireClaim`使用lease/clock适配器。 种子中的Operation版本是有条件的；Effect及其Attempt版本来自成功的`BeginAttempt` / `Advance`，而不是任意设定在重播中。 schema/canonicalization在测试夹具中的存储版本不选择新的SQL方案。

对于`Operation.ID`与密钥和`Plan.MatchesEffect(Effect)`的内部差异，`Run`尚未包含单独的负测试夹具。 模型在被执行时会检查它们，但移除这些检查时，当前集无法检测到。 一个真正的适配器需要直接负数或单独检查使这些连接成为可能的不可变的PK/FK电路限制。

[独立审查员审查员](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-rp01-2026-10-14.md)采用的截断日记的**活动seeds/replay(AP-02)是在独立审查后通过的。**案例 RP-01。 [独立审查员审查员](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-rp02-2026-10-14.md)通过的RP-02。 扩展N-5由[检查](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-n05-2026-10-14.md)采用。 N -4 由[审查员](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-n04-2026-10-14.md)通过。 新设 RP-03 大小写 **未审查**； [拥有者](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-rp03-2026-10-14.md). `Factory`和`RecoveryFactory`得到的`[]Seed`带有不可变的元数据，`EffectVersion`和精确的`Journal`，没有完成的`Effect`。 每个`effect.JournalEntry`包含的表型为`begin_attempt` / `advance`，AttemptID，其产生的Effect /Attempt版本和原始的`effect.Input` 用于推进。 BeginAttempt需要空输入和Attempt版本的0。 顺序由整个Effect杂志设定：版本必须不断与成功的过渡重合。

`effect.Replay(identity, entries, committedVersion)`经过`New`，`BeginAttempt`和`Advance`。 未知的事件，不正确的键入基础或绑定，不可允许的/retry过渡，版本违反，省略记录，或者未修改的已承诺版本的截断，都给出错误和零Effect。 `Seed.Snapshot()`通过重播计算预期的投影进行设置；运行时的`LoadAttempt`必须读取并重播真实的权威记录。 成功的`CommitAttempt`在解剖学上加上了1个BeginAttempt的录制与新的/CAS版本投影。 已保存的输入和旧条目是不可改变的。 `Run`，恢复和查询恢复通过独立的`InspectJournal`检查日志在承诺，选择退出和后续读取时的安全性。

RP-02：`substituted-journal-at-use/{cancelled-vs-dispatched,no-effect-vs-uncertain}`以等长和承诺的版本取代另一个有效的日志，保持可重试投影和相邻范围。 在日记 Attempt 执行或带有标记的 UNKNOWN 中，因此直接承诺必须拒绝，而不包含条目。 装入允许两个安全结果：一个完全零的快照带有错误，或者一个快照带有来自日志的准确的Effect。 即使在成功验证后，也禁止归还过时的投影事实。 原日志随后被还原；负载和通常的承诺再次随前代号通过。 新案件检查复播结果的使用情况；案件RP-01检查截断。 这不是任何补液方法的详尽证明。 您可以从归档目录中获取 RP-02 并控制允许的零失败。

```sh
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py RP02-journal-value-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/RP02-journal-value-implementation-2026-10-14-evidence-runner
```

Runner使用Go覆盖，不重写源代码。 `-race`下需要绿底，9个变异体各有一个特定的命名语义FAIL，以及一个不可变源哈希值；建设失败和数据竞争不被认为是杀。

`exact-event-seeds/{reconciled-twice,waited-twice}`脚本具有相同的Effect预测；一个日记被另一个日记取代，即使有等版本的准确输入也会被检测到。 快照仍未定义杂志， Mutex-model在加载时重放日志，并承诺将其与投影一起存储在共享内存中。 这不是一个DB-backed恢复，只附加的SQL限制或WAL耐久性测试。 Replay不认证一致的互换日志，不核查签名或从Base 元数据获得授权。 Codec/canonical字节，存储格式版本，schema，DB角色和独立审计完整性仍然是独立的门。 N-4：`LoadAttempt`和`AttemptReader`允许在过期后授权的故事读取，只要完整的worker/epoch密钥保持时态。 读取不扩展租约；承诺需要实时索赔，并单独检查所有大门。 在`ReplaceClaim`之后，旧键以零结果失败，新键读取旧故事。 这是当前工作进程恢复端口的政策，而不是执行用户身份API或审计员的读取权。 /scoped赠款，时钟信任和过期边界认证不予验证。 型号`expired`是测试夹具的语句，而不是表的表示。 [审查员](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-application-store-2026-10-14.md) 采用的上一个AP-01和查询恢复。 新的diff和证据在[交接事件重播](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-effect-event-replay-2026-10-14.md)中。

这些情景中的**名声**门否认不应改变条目。 在可能作出承诺后失去反应是另一情况：错误不能证明回滚。 下面的可选`RunCommitRecovery`需要明确的适配器特定断层钩；应用程序不再自动重复执行。 该工具包不检查经认证的DB角色、SQL isolation/durability、钟表正确性、恢复、证明签名、预算、放置装置或Kubernetes围栏。 一个成功的变种模型不会关闭这些门。

从寄存器的根：

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-CONTRACT-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-CONTRACT-implementation-2026-10-08-evidence-runner
```

发射前应丢失跑步输出目录。 变异体只通过Go覆盖来改变测试模型；adapter/application源没有被覆盖。 编译失败，数据竞争和外置的FAIL不被认为是杀：跑者需要特定的子测试和语义诊断，绿底，恒源哈希值，没有wall/monotonic漂移超过60秒。 先前的合同在规定的模式界限内被接受；事件seeds/replay，放置控制N-3，RP-01/RP-02和N-5被审查员接受。 N-4也被采纳；新的RP-03 diff **未审查**。 [发件](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-attemptstore-contract-2026-10-08.md)中的历史证据和限度。

<a id="потеря-ответа-после-proposal-commit"></a>

### 提案提出后失去答复

`RunCommitRecovery(t, recoveryFactory)`是一套单独的18脚本。 `RecoveryFixture`以一次性的commit/load和`Reopen`错误来补充原版`Fixture`，它打开了新的运行时客户端来进行相同的权威记录。 实际适配器必须在真实执行路径上调用这些钩子。不得用模型替代 `CommitAttempt`，也不得在 `Reopen` 时重新生成种子。 缺少钩或安装错误给出FAIL，而不是SKIP。

检查两个预定义的**测试环境 测试**结果：命令没有应用，命令用丢失的响应保存。 对于两者，客户端都收到相同的传输，`context.Canceled`或`context.DeadlineExceeded`错误：错误的类型不能确定回滚。 这是对返回错误的注入，而不是对真实的最后期限/ 网络中断的验证。 原请求上下文在回复后取消；恢复使用新上下文和新创建的`AttemptService`。

在每一种情况下：

1. 服务返回0Effect，错误导致load/commit完全一次。
2. 私有化的`Inspect`验证了实际保存的全部快照和邻域范围的不可磨灭。
3. 第一次回收负载以错误结束：新录制和隐藏重复被禁止。
4. 通过新运行时间客户端的下一个负载读取实际承诺结果。
5. 如果不应用命令，读完后明确要求的重播会保存一个完全的建议。 如果命令被保存，新服务会拒绝相同的AttemptID和另一个ID同时用于仍然开放的Proposed Attempt；直接重复原Stale命令会不写就收到`ErrConflict`。

每个选项都会被检查一个空的Effect，即发送前的取消，并用前一个标记键入`NO_EFFECT`。 完整的故事被保留下来；新的Attempt没有获得Guard，预留，命令或I/O.分辨率。

```go
func TestDatabaseAttemptStore(t *testing.T) {
    attemptstore.Run(t, newDatabaseFixture)
    attemptstore.RunCommitRecovery(t, newDatabaseRecoveryFixture)
}
```

示例中的两个工厂均为计划中的适配器专用实现。本版本尚未提供这两个工厂。 `commit_recovery_test.go`只将集合应用到现有的mutex模型中。 本型号的`Reopen`在相同的内存上重现包装器；过程崩溃，PostgreSQL transaction/WAL耐久性以及真实的运输故障没有经过测试。 套件计数器观察到服务到端口的呼叫；内部数据库声明和可能的内部重试适配器需要单独追踪。 新的生产回收使用案例尚未实施。

```sh
GOCACHE=/tmp/diplom-resume-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesCommitRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-RECOVERY-implementation-2026-10-08-evidence --file run-mutants.py --output tmp/STORE-RECOVERY-implementation-2026-10-08-evidence-runner
```

回收跑者使用Go重叠方式进行12违反service/model的行为；需要具体命名的FAIL和诊断，绿色基础，没有数据竞争，以及不可变源哈希值。 没有寄存器 Go 源代码被重写。 之前的回收套件被接受为模式规格；工厂转换为事件种子和日记检查被审查者接受；强制SetJournal也被RP-01重新检查采用。 RP-02和N-4也被独立重新检查通过；新的RP-03案例**未审查**。 [历史交割和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-attemptstore-recovery-2026-10-08.md).

<a id="чтение-после-перезапуска-клиента"></a>

### 客户端重新启动后读取

`RunQueryRecovery(t, recoveryFactory)`连接了`AttemptQueryService`与同一工厂重新开放的运行时端口。 这是与32脚本(28的前身和4个N-4)独立的适配器合同；生产代码查询和新的测试夹具钩没有添加。 无论查询结果如何，`Inspect`都会检查实际记录。

- 18是两个提议承诺结果，三个同样反复出现的错误，以及三个背面变体的组合。 第一次恢复负载错误仍然是一次完全零结果的错误；下一次负载区分了记录的和未写好的Attempt，保留了上下文和整个故事。 阅读前Attempt和独立的邻域范围也会被检查。
- 初读成功后对Operation的8个更改：5个不活跃状态，未知状态，取消和超会场旗帜。 同一客户端和第二个重新开机的客户端读取了新版本；旧的脱离结果不会改变。 UNKNOWN和`may_have_been_sent`被保存，缺失的ID不删除此历史。
- 更改worker/epoch后，旧的全键不会返回可用的快照；新鲜的密钥读取了以前的UNKNOWN Attempt。 这是元数据绑定测试，不是读取授权的证明，是真实的租约时钟或Kubernetes栅栏。
- 过期的当前索赔为UNKNOWN，关闭Operation，取消孩子和NO_EFFECT - child通过重新开放的客户端。 录音和NotRecorded保留了完整的上下文/杂志；可重试的故事仍然拒绝过期。 改变worker/epoch不会改变历史，
- 初始成功读取后有意自相矛盾的被接受上下文会产生错误和零结果。 它使用现有的`SetOperation`特权，与之前的测试夹具的限制。

每个查询都执行一个服务到端口的负载；不执行呼叫。 请检查在读完后保存的全部记录的不可更改性。 内部的SQL语句，中间条目或适配器重试需要单独追踪目前的适配器。 `NotRecorded` 不允许重试，也不证明没有 外部操作的实际效果。

```go
func TestDatabaseAttemptQueries(t *testing.T) {
    attemptstore.RunQueryRecovery(t, newDatabaseRecoveryFixture)
}
```

示例中的工厂尚不可用；当前运行使用一个mutex模型，并在共享内存上重新打开包装。 进程崩溃和DB耐久性尚未测试。 模型上没有隐含的迁移，重置种子或回落。

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/attemptstore -run '^TestReferenceModelSatisfiesQueryRecoveryContract$'
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py STORE-QUERY-implementation-2026-10-09-evidence --file run-mutants.py --output tmp/store-query-runner
```

Runner通过重叠验证12违反query/runtime模式的行为：称为语义FAIL，绿底，不需要数据竞争和匹配源哈希值。 产出目录应为新的。 以前的28方案被审查者接受；事件seeds/journal检查的译文也被[AP-02审查](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-effect-event-replay-2026-10-14.md)接受。 RP-01的工厂延伸由[检查](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-rp01-2026-10-14.md)采用。 [检查](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-rp02-2026-10-14.md)通过的RP-02。 4例`expired-claim/*`案例 N -4被[检查](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-n04-2026-10-14.md)采纳。 [历史交接](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-attemptstore-query-recovery-2026-10-09.md).

请检查access-date=中的日期值 (帮助) 新重播和敏感日记预告：

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./internal/aprime/effect ./conformance/attemptstore
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py AP02-event-replay-implementation-2026-10-14-evidence --file run-mutants.py --output tmp/AP02-event-replay-implementation-2026-10-14-evidence-runner
```
