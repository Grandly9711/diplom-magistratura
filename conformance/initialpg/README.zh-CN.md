# 首条记录的 PostgreSQL 适配器

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

Go 适配器通过 database/sql 将首次尝试提案传给 PostgreSQL。测试使用专门的写入角色核对结果。

**如何解读结果**

应将回执与已提交状态核对。可提议首次尝试的权限不能授权重复外部动作。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [writer.go · New](../../internal/adapters/postgresql/initialwriter/writer.go#L39)

检查或样例 · [run.py · main](run.py#L60)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/initialpg/run.py --help
```

<a id="record"></a>

<a id="go--postgresql-первая-попытка"></a>

## Go — PostgreSQL：第一次尝试

**TESTED原型，17.10.2026型，基座为974b198型。** 狭义适配器[`initialwriter`](../../internal/adapters/postgresql/initialwriter/writer.go)从之前的SQL切片中称为实验性`write_api.commit_initial_attempt`。 它只记录了第一个Proposed空的Effect。 满式`application.AttemptStore`，retry/Advance和生产线仍然是TARGET。

适配器使用标准的`database/sql`；root go.mod没有改变。 这个独立的Go模块锁定了之前的pgx **v5.11.0**。 测试过 Go **1.27.1**，PostgreSQL **18.6**，与 `-race`。

<a id="контракт-вызова"></a>

### 电话合同

依赖组装入口以这些功率传送池 LOGIN和固定的StoreIdentity在`initialwriter.New`中。 寿命池与召者俱住。 `CommitInitialAttempt(ctx, gate, AttemptCommit)`接受范围化的密钥，CAS和AttemptID，不更换aggregate/Plan/Input. Gate增加一个不在AttemptCommit的物理母；会员资格检查SQL。

每一次呼叫都会打开自己的READ COMMITTED交易。 在数据查询被明确执行`SET TRANSACTION READ WRITE`前，再固定`synchronous_commit=on`，`lock_timeout=3s`，`idle_in_transaction_session_timeout=10s`。 一个参数化的SELECT调用一个写入器；只有在成功进行COMMIT和取消检查后，才可能实现零。 SQL 自行建构 Proposed /counter/genesis. 这是 元数据 承诺，而不是 Kubernetes I/O. 分辨率

明确的READ WRITE是强制性的：`ReadOnly:false`的pgx在LOGIN默认时离开访问模式。 最初的只读 LOGIN适配器在所有13直播病例中都获得了PWC01。 **GIW-01 (P3 ) 复制并更正**；此已拒绝的运行被保存，删除固定再次给预期的失败。

在原型中，没有别名的规范小写 UUID，正式PostgreSQL整数存储版本，当前时代和ExpectedEffectVersion = 0被接受。 SQL单独检查实际的LOGIN/OID，写出ACL，租约，CAS和保留上下文。 WorkerID 不是证书。

任何错误都会保存原始原因。 SQLSTATE通过驱动器的`SQLState() string`提供；全AttemptStore错误中的通用映射不在此列。 任何COMMIT错误，包括已知的推迟拒绝，也都收到`initialwriter.ErrUnconfirmed`。 COMMIT 之后的取消也确认返回 ErrUnconfirmed。 在COMMIT之前，错误导致回滚；连接被释放。 不自动重试。 database/sql可以在营业电话之前重复获取/开始；在交易书写中不再被调用。

<a id="наблюдаемые-проверки"></a>

### 值得观察的审计

最终**运行 7：13 实案 / 14 测试 回执**，没有SKIP。 运行时写作机通过真实的pgx LOGINs工作；一个单独的已有的Go读取器恢复了条件，并将其与SQL之前所建的`application.ProposeAttempt`进行对比。

| 验证 | 结果 |
|---|---|
| 创建、 SSA 更新、 关闭闸门 | 准确 Proposed + Effect v1 + 起源；关闭不发布发送 |
| 原始脚印 | 所有16表；一个目标计数器，一个Attempt /genesis，相邻的Effect和保留的context/ACL不变。 |
| 实际LOGIN/ACL，stale CAS，过期租约 | PWC02/PWC03，没有记录。 |
| 日志触发失败 | 未保存PIF01和Attempt /counter |
| 成功重播 | 新的明确挑战得到PWC03，故事没有改变 |
| 驱动错误到 COMMIT | 实际ROLLBACK，ErrUnconfirmed，新鲜读取为空的Effect |
| 实际COMMIT之后的驱动故障 | ErrUnconfirmed，新读见 Proposed；明确拒绝重复 |
| COMMIT 后取消 | ErrUnconfirmed + 上下文。已取消，已恢复记录 |
| 推迟的事务提交失败 | PIA04 + ErrUnconfirmed，记录滚回 |
| Profile/pool生命周期 | 写入前：on/READ COMMITTED/READ WRITE/3s/10s；仅适合连接的调用池后，恢复 LOGIN 默认值 |

**运行8–10：3/3直播阴性对照**通过临时的Go重叠：删除明确的READ WRITE并关闭synchronous_commit给予PWC01；忽略COMMIT错误错误返回捕获AfterCommitError的零。 **1/1 单元控制**移除延迟的回滚：脚本驱动程序检测到不免除交易。 这不是SQL/authentication证据。

根套件包含**22 刻录测试 回执**(4顶级+子测试)。 Build/vet/gofmt/race，窝式司机兽医 和8名前包审计师是**13/13**。 root：18测试包，一个前可选的遗产Groovy SKIP；没有测试的包不视为验证。 现场病例SKIP不可用。

```sh
python3 -I -B conformance/initialpg/run.py --output /tmp/aprime-initial-go-new
python3 -I -B conformance/initialpg/run.py --variant inherit_read_only --output /tmp/aprime-initial-go-negative-new
python3 -I -B conformance/initialpg/review.py --output /tmp/aprime-initial-go-review-new
python3 -I -B conformance/initialpg/verify.py --output /tmp/aprime-initial-go-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-INITIAL-WRITER
```

其他跑步选项为`without_sync_profile`，`ignore_commit_error`。 您需要一个新的输出，Go/Docker 和已经安装的 PostgreSQL 图像。 Runner不接受他人的数据库，不下载图像，不发布端口，不挂载主机路径。 其所有集装箱都已从数量中移除；主机悬浮未被发现。

COMMIT后的错误是**真正的 COMMIT 后驱动断层注射**，而不是TCP。 网络失联，WAL/disk坠毁，HA/restore，TLS/password，生产connection/timeout保单不测试。 3s /10s – 原型设置 依赖组装入口需要设定最后期限，这些设置并不限制任何COMMIT 等待。 信任的适配器保留了配置文件，但是 SQL 延迟触发不能单独保护被调用者更改 constraints/settings. 创建操作员的私人记录 测试夹具；不可变 acceptance/enrollment 尚未执行。 不添加签名、Guard、C5/dispatch、进程和Argo。

作者对执行情况的审查已经完成；审查者没有独立的接受。 [报曰。](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-go-initial-writer-2026-10-17.md).
