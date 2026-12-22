# 经 PostgreSQL 写入不确定状态

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

适配器把预期版本与未完成工作的范围传入 SQL，调用方得到写入指定尝试转换的结果。

**如何解读结果**

旧版本必须被拒绝。响应不明确时，须重新读取状态确认结果。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [writer.go · New](../../internal/adapters/postgresql/uncertaintywriter/writer.go#L54)

检查或样例 · [run.py · main](run.py#L66)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/uncertainpg/run.py --help
```

<a id="record"></a>

<a id="go-адаптер-записи-неопределённого-исхода"></a>

## Go - 记录适配器 结果未确定

**AS-IS，原型：** `internal/adapters/postgresql/uncertaintywriter`导致SQL `record_dispatch_uncertainty`从**5735b4f**中被固定。 仅支持第一个Attempt：Executing/v2 at Effect /v3 → Indeterminate /v3 at Effect /v4. SQL本身输出状态和日记输入。 完整的`AttemptStore`，通用Advance，Controller /Executor和生产依赖组装入口没有执行。

**TESTED:** PostgreSQL 18.6, Go1.27.1, pgx5.11.0; **21 现场病例 / 22 PASS 回执**，**5/5 实时控制 + 1/1 驱动程序清理控制**，26 PASS 回执 新的根单元套房。 一般**16/16**，20测试根包。 作者审查；审查员独立审查。

<a id="api-и-транзакция"></a>

### API 和交易

`New(*sql.DB, application.StoreIdentity)`不执行I/O. 池主指定真实的LOGIN，主路由，TLS，截止日期和池的生命周期。 `Command`是这个原型适配器的狭义DTO，而不是新的由使用方定义的应用端口：在连接过程之前需要单独的应用合同。

`RecordDispatchUncertainty(ctx, Command) error`接受完整的AttemptKey，GateKey，AttemptID和预期的Operation /Effect/Attempt. 原生小写UUID，没有别名，正时，非空切除的工作进程，SQL整数存储版本。 拒绝其他存储夹、 不支持的版本或错误的请求 I/O. **3/2** 支持的数字修正 SQL 前缀，不替换 CAS：SQL 以保存的记录来比较它们。

为可接受的请求创建了新的READ COMMITTED交易：

1. 明确`SET TRANSACTION READ WRITE`，`SET LOCAL synchronous_commit=on`，`lock_timeout=4s`，`idle_in_transaction_session_timeout=10s`。
2. 一个固定参数化的SELECT，**16 绑定**，没有调用状态，证明，事件，集合或调用者拥有的交易。
3. 检查命令标记：一行；然后是COMMIT，并重新检查ctx。 在COMMIT尝试之前，故障分支通过回滚关闭。

经核实的pgx版本中的`ReadOnly:false`继承了默认访问模式，因此一个明确的`SET TRANSACTION READ WRITE`是强制性的。 Live LOGIN被具体配置为READ ONLY / SERIALIZABLE / synchronous_commit = off。 观察者读取了真实的**商业挑战**服务器配置：RW/RC/on，4s /10s，预期SESSION_USER。 SQL单独检查此配置文件和实际的LOGIN/scoped写权限。

没有只确认承诺元数据。 `ErrUnconfirmed`在成功COMMIT后注意到COMMIT尝试错误或取消时返回，包括已知推迟的SQL失败的保守分类。 最初的原因持续在`errors.Is` / `errors.As` 和 SQLSTATE。 其余错误也不包含已恢复的服务器快照，不允许盲目重试。

适配器不重复业务呼叫。 `database/sql`可以在它之前重复获得/Begin连接。 单位负测试单独服务ErrBadConn呼叫和COMMIT；不重复呼叫。 在无期结果后，呼叫者使用新的范围阅读，并分别决定下一步工作。

<a id="что-проверено-в-postgresql"></a>

### PostgreSQL测试过的东西

每个案例使用单独的克隆DB和真实的LOGIN。 读取恢复通过**只有可读性。**的单独角色，即现有的`attemptreader.Reader`和`AttemptQueryService`。 Writer 池仅限于一个连接；在每个分支之后，检查其可用性和返回的LOGIN默认值。 这可以检测废弃的交易和SET LOCAL的泄漏。

检查过Create/Update，本地-ID碰撞另一家店，关门，cancelled/superseded Operation，明确重播，异形LOGIN，缺失写作补助，stale Operation CAS，expired/replaced索赔，新恢复工作进程，日记INSERT错误，实体母错误和退休登记。

| 完成处 | 保留条件 | 适配器错误 |
|---|---|---|
| 普通 COMMIT | Indeterminate | 无 |
| 驱动程序生成真实的 ROLLBACK 而不是 COMMIT，然后错误 | 执行 | ErrUnconfirmed + 注射因子 |
| 驱动程序在真实 COMMIT 后返回错误 | Indeterminate | ErrUnconfirmed + 注射因子 |
| 在当前 COMMIT 后取消 ctx | Indeterminate | ErrUnconfirmed + 上下文。已取消 |
| 驱动程序在COMMIT 之前更改同步，延迟触发失败 | 执行 | ErrUnconfirmed + PIA04 |
| 确定父锁等待时取消 | 执行 | 上下文。已取消，COMMIT没有调用 |

驱动故障只更改**现实生活** pgx交易完成，而不是SQL行，证书或证明。 TCP没有停止。 在这些分支之后，读取恢复了全部输入的Work。 执行和Indeterminate仍为非定数，保留MayHaveBeenSent，并禁止同-Effect重试。 重复已保存记录的单独尝试在不更改表格的情况下获得PDU02。 新的 worker/epoch 不重写上一个日记前缀。

运营商独立比较所有16表格的全部足迹：一个Attempt，一个Effect计数器和一个日记条目。 新输入的所有字段都会对照Go视图检查，前一个前缀和邻接条目没有变化。 演员根据单独获得的LOGIN OID，工作进程，时代和服务器时间间隔进行测试。 JSON PostgreSQL中的OID具有字符串表示；它不是来自调用者DTO的任意数字或值。

每个PG运行会节省3个服务器的回执：实际机体SHA/owner/definer / volatility/search_path/EXECUTE用于两个不确定的函数，Attempt改为API。 其余的依赖性通过源SHA和模板安装日志来保障。

<a id="воспроизведение"></a>

### 复现

从根，带有本地的Go/Docker和一个先前存在的固定图像：

```sh
python3 -I -B conformance/uncertainpg/run.py --output /tmp/aprime-uncertain-go-new
python3 -I -B conformance/uncertainpg/run.py --variant ignore_commit_error --output /tmp/aprime-uncertain-control-new
python3 -I -B conformance/uncertainpg/review.py --output /tmp/aprime-uncertain-cleanup-new
python3 -I -B conformance/uncertainpg/verify.py --output /tmp/aprime-uncertain-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-UNCERTAINTY-WRITER
```

输出目录总是新的。 Runner创建/移动被绑定的PG容器和体积；没有自定义的服务端点，端口，挂载，网络或图像拉动。 图片：`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`。 测试夹具帮助者最多为SQL，没有资格证书。 无权限基线跑步器不会错写为SKIP，而是以错误结尾。 root测试不运行此单独的模块，也不下载pgx；root依赖性没有修改。

五个活变体：READ ONLY继承，缺乏同步，隐藏的COMMIT错误，错误的Attempt CAS绑定，隐藏在COMMIT之后的取消。 控制READ ONLY，同步和CAS 捕获失败 正确请求；故障控制 捕获错误合同违反，没有发明不安全的Kubernetes效果。 通过覆盘清理控制可移除回滚，并且必须掉入一个开放交易。 建立错误，竞争，恐慌，SKIP，超时或错误的原因不被视为杀。

<a id="границы-и-дальнейшая-работа"></a>

### 边界和今后的工作

Go 刻录器不向 SQL 添加权威，也不验证密码。 Guard/Dispatch前缀仍为操作员测试夹具；第二位Attempt，通用Advance/retry，生产enrollment/immutability，C5/holds，Witness /PEP，Kubernetes/Argo和HA/WAL不通过此切片验证。 本地信任不测试TLS/password.驱动器，而依赖组装入口是信任的；呼叫器设置ctx/deadline，保护池，以及LOGIN。

推迟的SQL配置守护通过SET CONSTRAINTS IMMEDIATE保留了已知的绕行；这个适配器保持其交易与调用者关闭，在调用后不会更改同步。 这不是针对受损的driver/DB车主的保护。 提交人的复审和验票审计师不能替代独立复审。

接下来的安全步骤是采用由使用方定义的端口和相同的read/error合同的应用分类方案；通用的SQL Advance单独扩展。
