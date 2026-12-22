# 从结果不明的写操作中恢复

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

应用流程将读取、条件写入和 PostgreSQL 复读结合起来，同时核对操作与尝试版本。

**如何解读结果**

恢复时须确定实际提交的记录。仅凭超时无法判断事务结果。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [service.go · New](../../internal/aprime/application/uncertainty/service.go#L75)

检查或样例 · [run.py · main](run.py#L64)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --help
```

<a id="record"></a>

<a id="прикладной-сценарий-фиксации-неопределённого-исхода"></a>

## 固定的应用情景 结果未确定

AS-IS：`internal/aprime/application/uncertainty.Service`通过现有的`AttemptQueryService`读取一次精确的尝试，通过`Effect.Advance`输出一个交叉点，并引用其狭义的`Writer`一次。 `uncertaintyport.Adapter`将团队转移到已经证明的`uncertaintywriter.Writer`。 旧的软件包和SQL没有更改。 应用软件包已移至`internal/aprime/application/uncertainty`中的23.10。 以往的证据通过当前闸门在固定的Git审计中检查；其inventories/hashes不更改。 相关：适配器 – 应用情景 – 应用ports/domain.

剖面：仅限`executing`，Effect v3 / Attempt v2的首次尝试，过渡至`indeterminate`，v4 / v3。 版本来自阅读。 呼叫器只传输AttemptKey，AttemptID，和GateKey；物理母体仍然保留了SQL检查存储在锁下附件的语句。

取消或替换的Operation允许对可能的装运进行分类。 关闭的大门并不妨碍这种记录。 新的索赔可以用自己的有效钥匙和权威记录不确定性。 非活动注册，过期的租约，在读写之间变更债权或CAS，他人权威和错误的家长导致SQL失败。

`Record` 只有在零写入和上下文检查后返回Effect。 这是一个确认的过渡投影，而不是新的快照数据库。 每一个错误，结果都是零。 `ErrWriteUnconfirmed`伴有任何写作错误，包括已知的SQL故障，以及电话后看到的取消。 原因存储在错误链中。 这种答复并不意味着回滚或允许重新发送。 为了回收元数据，呼叫者单独拨打`AttemptQueryService`，并配有有效的密钥和合适的上下文。 服务内部没有回放或恢复。 `indeterminate`保存后重复的`Record`会得到`ErrUnsupported`给编剧。 这不是一元化的API成功率。

<a id="историческая-приёмка-18102026"></a>

### 18.10.2026 的历史记录

- PostgreSQL 18.6 Go 1.27.1 pgx 5.11.0 数据竞争检测器：20 脚本 22 PASS 回执(20 子案，父案，桥面配置检查)。
- 现实生活中的个人LOGIN s用于读写；历史读取通过PostgreSQL适配器，服务，桥梁，以及编剧，在一个单一的测试过程中连接。
- Create/Update，匹配本地ID外国域名，closed/cancelled/superseded 权利，父母，退休，新债权。 运算符通过完成读写来捕捉版本或时代**介于**的改变 – 这是对 stale 快照 的测试，而不是竞争性工作进程的负载测试。
- COMMIT前出错 COMMIT后出错，COMMIT后取消，真实的延迟失败执行配置。 单独读取检查输入的快照全数；两种可能的结果都禁止`BeginAttempt`。 这些是受控驱动故障，而不是TCP破裂或Kubernetes故障。
- 完成 16 表格对齐；成功后，只进行预期的尝试，Effect 和一个带有原始输入和认证的字符更改的日记条目。 前缀和邻居的记录被保存。 没有自动读写/重写。
- 2/2直播变种传播CAS和9/9重叠服务变异体因特定故障被捕获，没有编译错误/SKIP/恐慌/超时。
- 17/17 一般性审计，包括前审计员的12 在21的根部，测试包通过；新的43 PASS 回执服务。 之前唯一的可选测试SKIP是格鲁维运行时间，不计为通过。

<a id="перепрогон"></a>

### 超时驱动

每个`--output`必须是一个新的目录。 Docker跑车只使用自己的容器，其前作的图像为`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`，没有网络，已公布的端口，绑定挂载和下载；只删除它。

```sh
python3 -I -B conformance/uncertaintyflowpg/run.py --output /tmp/aprime-uncertainty-flow-baseline
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_operation_cas --output /tmp/aprime-uncertainty-flow-op-cas
python3 -I -B conformance/uncertaintyflowpg/run.py --variant wrong_attempt_cas --output /tmp/aprime-uncertainty-flow-attempt-cas
python3 -I -B conformance/uncertaintyflowpg/review.py --output /tmp/aprime-uncertainty-flow-controls
python3 -I -B scripts/check-aprime.py --live-postgres --output /tmp/aprime-uncertainty-flow-current
```

旧的`verify.py`和直立的`audit.py`属于前的layout/evidence.，他们的历史说法运行着当前大门的被封装的剖面图；新的布局不需要编辑旧的包。 转帐比较在[`HANDOFF-implementation-uncertainty-layout-2026-10-23.md`](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-uncertainty-layout-2026-10-23.md)中。

预计的 阴性对照 运行器仅在指定测试的精确语义投放时返回 0；内部 Go 退出 1。 审计员检查保存的字节和结果，而不是运行新的数据库或发出独立的接受。 作者的分析和拒绝发射在[`HANDOFF-implementation-uncertainty-service-2026-10-18.md`](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-uncertainty-service-2026-10-18.md)中描述。

<a id="границы"></a>

### 边界

作者的审查正在进行中。 未执行的有普通`Advance`，全`AttemptStore`，Guard/dispatch-prefix工作流程记录，生产工作进程，Ed25519，Argo CD签名或发送到Kubernetes。 SQL仍然是符合规定的办法。 活的测试环境从测试夹具操作员创建的前缀开始。 C5控件在本办法中缺失，且本切片无法证明。 承诺 profile check将已知的信任边界保存到SQL适配器上；它并没有成为防止任意的SQL调用器的一种保护。

接下来的狭义步骤是记录回执的接收情况：不从API响应中推断`succeeded`，保留CAS，日记，和未定义的COMMIT的相同学科。
