# 发送许可契约

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

可执行契约通过工厂调用登记、标记和使用许可的接口，日志记录合法转换的顺序。

**如何解读结果**

将预期纪元和版本与响应核对。模型结果仅适用于所测试实现的契约。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [gate_ports.go · PhysicalClusterID](../../internal/aprime/application/gate_ports.go#L11)

检查或样例 · [suite.go · Run](suite.go#L20)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/dispatchgate
```

<a id="record"></a>

<a id="dispatch-gate-исполнимая-спецификация-портов"></a>

## Dispatch 闸门：可执行端口规格

`Run(t, factory)`检查个人[大门端口](../../internal/aprime/application/gate_ports.go) s，并直接拨打。 导入数据包不会打开数据库，也不会将发送连接到CLI。 目前唯一的工厂是`model_test.go`中的测试型号Mutex。 [审阅员](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-dispatch-gate-model-2026-10-15.md)对开头的一节进行了审查：没有屏蔽语。 GR-01/02的修饰在[对执行工作的回应](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-gate-model-gr01-gr02-2026-10-15.md)中描述，由[独立审查员审查员](../../handoff/ARCHIVE.zh-CN.md#recheck-reviewer-dispatch-gate-model-2026-10-15.md)关闭。 还考虑了单独的[TLA + 型号](../../formal/dispatchgate/README.zh-CN.md)；与第五名证人一起增加的TR-01将等待简短的重新检查。

```sh
GOCACHE=/tmp/diplom-go-cache go test -buildvcs=false -race -count=1 -v ./conformance/dispatchgate
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence --file run-mutants.py --output tmp/DISPATCH-GATE-RECHECK-implementation-2026-10-15-evidence-runner
```

不应提供变异跑车目录。 它只通过临时的Go叠加应用19变体。 需要绿底，FAIL的具体情景，并有预期的语义诊断，没有建设failure/data竞争，以及哈希值源的不可改变性。 历史RED DGR-05和最终结果在[发件](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-model-2026-10-15.md)中。

| 规格中的案例 | 是什么测试这个切口 | 还有什么没打开？ |
|---|---|---|
| DG-01/02 | 两个原子序列 close/marker，常见的断面，一个集合的两个范围；同时调用 | COMMIT、 rollback/WAL、 交易屏障的父行锁定 |
| DG-05/06/08编 | 分离两个 PhysicalClusterID，全存储键，准确的 metadata/CAS/command 引用 | 经核证的名册和一个组中两个服务端点 s的解析，真正的enrollment/route核查 |
| DG-07, DG-28 | 在 marker/consume 之前重新检查当前索赔；失败和同一持有人的新时代。 只有在流离失所时才拒绝不关闭 | DB 租约 协议，B13 信任的时钟，真实权利排水器 |
| DG-09/10/25编 | 新鲜的消费只一次，concurrent/replay/reopened客户端，在犯错误之前/之后相同，0次回执 | Process/DB坠毁，网络，COMMIT确认和单次物理运输 |
| DG-26编 | 拒绝和准确证明 参考，保存marker/hold，禁止消费后拒绝，不完整和替代用途日记账 | B09 verification/classification 真实的hold/budget/finalization |
| DG-16/27编 | 准确历史重播，Changing/incident后弃用，新招生时代，保存后期设置。 abort/Changing在排名和同时进行 | 验证器，P0 连续性，certificate/permit 无效，平台间锁 |

这些是终极的试金石情景。 TLA+，详尽的型号检查，DG-03/04，完整的DG-11...24，B3发布和常规的advance/resume在此不执行。 完全接受所有DG，AC，CT和B3仍为**NOT RUN**，B3关闭。

`Seed`明确规定了仅用于测试的合格Open(P0)。 运行时间注册仍应开始关闭。 `AssumeAbortBasis`特权地安装了带有精确约束的合成不可变记录；这是一个模型条件，而不是来自调用器的`valid=true`，而不是密码验证。 更改trust/use/generation使得记录不适用。 `AssumeStage`也只是测试夹具：排水的翻译不能证明completion/continuity.

GR-01：`DispatchRefusal`包含一个精确的标记，没有来自呼叫者的全局分类账CAS。 存储解剖检查未使用/残疾，并指定下一个使用引导器版本。 记录另一个范围不会使这种请求过时。

GR-02：`AssumeStage`只允许前置设置：Quiescing → Draining/Drained 排水 → 排水 → 变化 → 验证。 `EnterChanging`保留了独特的ChangeStarts历史。 一个特权`SetGateProjection`可以破坏投影而不改变这个历史。 更改后仍有义务拒绝中止。 历史日记无论目前阶段如何都会被检查。

`Reopen`在共享内存上更改客户端包装。 InjectFault 在测试中设置承诺结果；没有输入真正的网络断层。 `Hold`和`ReservationWrites`是模型会计断言，但Operation的/Effect/Plan日记账在此没有执行。 必须用 SQL 适配器检查它们的真实原子性。 使用日记账与投影分开存储和核实；其错误不会成为未发售的证据。 合成角色将模型的客户分开，但不证明PostgreSQL授予或呼叫者认证。

Open既未读出，也未读出回执标记，UseAuthorized重复给I/O.，只有刚确认的`ConsumeDispatchUse == nil`才能立即将控制转移给一个唯一可信赖的运输呼叫；没有运输执行。 Close 不撤销所授予的许可，中止不能清除 UNKNOWN/hold.

扩展名 K22/K23(roster/incarnation) 由单独的[PostgreSQL 内核](../../sql/dispatchgate/README.zh-CN.md) 检查：DG-29/RG-T13 和 DG-30/RG-T14 与真实的sessions/barriers. 以前的Go 参考型号和 TLA + 参考原 K20 切片； roster/incarnation号在此不建模。 SQL情景并不自动扩大其证据范围。
