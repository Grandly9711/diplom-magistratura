# 从 PostgreSQL 读取尝试历史

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

读取器按工作标识重放已保存的事件。查询服务返回效果版本和指定尝试的状态。

**如何解读结果**

核对日志顺序和数据库身份。读取方可凭尝试 ID 在数据库角色的权限范围内查询历史。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [reader.go · New](../../internal/adapters/postgresql/attemptreader/reader.go#L36)

检查或样例 · [run.py · main](run.py#L69)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/attemptpg/run.py --help
```

<a id="record"></a>

<a id="postgresql-attemptreader-чтение-истории-без-gatekey"></a>

## 在 PostgreSQL 中读取尝试历史，无需 GateKey

**已测试的原型**，基于 **3564c7b**，测试日期为 2026 年 10 月 17 日。[`attemptreader` 适配器](../../internal/adapters/postgresql/attemptreader/reader.go) 实现了使用方定义的 `application.AttemptReader` 接口。写入尚未得到确认时，`AttemptQueryService` 仅凭 AttemptKey 即可找回元数据。当时尚未实现运行时的依赖组装入口和完整的 AttemptStore。

根模块直接使用标准库 database/sql。单独的 Go 模块将已有的 pgx 依赖固定为 **5.11.0**。作者在 **Go 1.27.1 和 PostgreSQL 18.6** 上启用数据竞争检测运行了测试。报告中没有独立验收记录。

<a id="read-contract"></a>

### 读取接口的约定

`attemptreader.New(pool, expectedStore)` 不进行输入输出。连接池、LOGIN、TLS、主库地址、超时和生命周期均由依赖组装入口配置。`LoadAttempt(ctx,key)` 开启独立的只读 READ COMMITTED 事务，执行一条固定的参数化 SELECT，校验文档并提交。包括取消和 COMMIT 失败在内的任何错误都会返回零值快照，适配器不会重试。在执行应用查询前，database/sql 可以重新获取连接或重试 Begin。

SQL 函数 `read_api.load_attempt_document` 接收 **11 个参数**，根据完整的域、部署位置和作用域定位实际父记录。现有读取函数核对 SESSION_USER 的实际 OID、作用域内的授权、预设的存储库／模式／规范化标识、完整的键，以及当前工作进程和纪元。租约到期、Operation 或关卡关闭、注册注销之后仍可读取历史。领取者变更时旧键失效，新持有者可以读取已有记录。

SQL 包装函数及底层函数均声明为 STABLE。查找父记录和生成投影共享同一条 SQL 语句的快照。下述并发测试覆盖了这条路径。[PostgreSQL 18 函数易变性文档](https://www.postgresql.org/docs/18/xfunc-volatility.html)

严格格式的 `aprime.witness-finalization-read/v1` 封装包含实际的 Work、Gate 和日志，**record 字段始终为 null**。内部使用的全零 UUID 不占用任何标识符，也不限制历史记录的选择。即使某个真实 AttemptID 恰好为全零，也会清除选中的完成记录。编解码器通过 Replay 重建 Effect 并核对投影。AttemptQueryService 在本地检查键、Plan、意图和部署位置，无需第二次查询数据库。适配器只返回 Work。

此接口读取元数据。历史中的 `succeeded` 只表示已存储的状态，不能据此确认签名、证明内容或 Deployment 的实际结果。该函数仍沿用先前的终结投影，包括查询完成记录的内部 SELECT。此 API 不校验完成记录的业务含义。

<a id="профиль-идентификаторов"></a>

### 标识符格式

SQL 原型使用数据库原生的 UUID 类型。存储库标识及 AttemptKey 中的所有 ID 都必须使用规范的小写 UUID，版本为 PostgreSQL 正整数。在访问数据库前，适配器不会转换不透明键、接受大写别名或映射 UUID。核心仍保留不透明引用的通用约定，这些限制仅适用于该适配器。

`AttemptQueryService.ReadAttempt` 从已经校验的完整历史中选取 AttemptID，无需将它传入 SQL。找不到指定的不透明标识符时返回 NotRecorded。该结果只描述本次作用域内的读取，不能证明外部操作没有产生效果，也不能授权再次写入。

<a id="проверка"></a>

### 验证

**第二次运行包含 21 个实测场景，生成 22 条 PASS 回执**，耗时 19.464 秒，无跳过或挂起。七次通过的 PostgreSQL 运行保存了 **147 条函数回执**，记录了服务器上的确切定义、所有者、SECURITY DEFINER、search_path、执行 ACL 和易变性。测试创建的容器和卷均已删除。运行器不接受外部地址，不下载镜像，不发布端口，也不挂载宿主机目录。

| 场景 | 观测结果 |
|---|---|
| Empty / Proposed / Update | 准确的类型化上下文与历史，包括 MaxInt64 版本和不透明的 UID/RV。 |
| MultiUnknown | 已取消的前序记录和新的 UNKNOWN 均已保存，两次 Attempt 都可读取。 |
| Succeeded | 未取得终结回执也可读取元数据。这不会产生 Verified 判定。 |
| ZeroCompletion | 具有全零 UUID 的真实 Attempt 与异常的完成记录均未妨碍元数据读取。 |
| Expired / Closed / Completed / Retired | 历史仍可读取，租约、状态和授权保持原值。 |
| ReplacedClaim | 旧键返回 PRA03，新持有者能看到原有历史。 |
| ForeignLOGIN / WrongScope / WrongPlan / MissingEffect | 返回 PRA03 和零值结果。缺失的 Effect 不会被报告为 NotRecorded。 |
| ForeignDomain | 另一个逻辑存储库即使使用相同的局部 ID，也只能通过自身实际的 LOGIN 读取。 |
| CorruptHistory | 缺少初始记录的投影在编解码器重放时被拒绝，读取过程不会修复它。 |
| CommitError | 真实的只读 COMMIT 之后出现驱动错误，返回零值结果。 |
| PrivateTables | 直接 SELECT/UPDATE 和尝试 SET ROLE 切换为所有者，均返回 42501。 |
| AmbiguousWrite | initialwriter 实际提交后驱动报错，新的读取接口成功恢复 Proposed。 |
| Snapshot | 服务器确认同步点后，操作者修改父记录与上下文。本次读取看到完整的旧快照，下次读到新快照。 |

常规场景核对了全部 **16 张底层表**，包括相邻记录。每次结束后 MaxOpenConns=1 的连接池仍可使用，默认的 SERIALIZABLE 与 READ WRITE 均已恢复。快照场景另行检查了操作者修改后的状态，并确认下一次读取没有引入额外更改。

**六个实测对照均得到预期结果。** READ WRITE 和 Repeatable Read 均返回 PRA02。忽略 COMMIT 错误会错误地返回可用结果。选择错误的父记录在 ForeignDomain 中返回 PRA03。保留完成记录使编解码器在 ZeroCompletion 中拒绝输入。将包装函数声明为 VOLATILE 后，在已确认发生父记录变更的情况下返回 PRA03。后面这些对照发现的是合法读取被拒绝。基线与 VOLATILE 对照均通过 pg_blocking_pids 确认了各自的服务器同步点。

根模块的读取测试含三个顶层测试及其子测试，共得到 **21 条测试记录**。覆盖 Rows、Close、行数、损坏的文档与上下文、ErrBadConn、COMMIT 和取消。构建、vet、gofmt、竞争检测、嵌套模块 vet 及九项既有检查合计 **14 项全部通过**。19 个根模块包运行了测试。一个原有的可选 Groovy 测试被跳过。没有测试的包未计入覆盖数。实测数据库场景没有跳过项。

**AR-01 | P3 | 测试夹具修正。** 第一次运行构建第二个 Attempt 时复用了 Guard 和预留记录的引用。领域核心在访问数据库之前拒绝了该输入。失败记录仍保留；现在每个 Attempt 都使用自己的引用。问题出在测试数据的构造过程。

```sh
python3 -I -B conformance/attemptpg/run.py --output /tmp/aprime-attempt-read-new
python3 -I -B conformance/attemptpg/run.py --variant volatile_wrapper --output /tmp/aprime-attempt-read-negative-new
python3 -I -B conformance/attemptpg/verify.py --output /tmp/aprime-attempt-read-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-ATTEMPT-READER
```

其他变体包括 read_write、repeatable_read、ignore_commit_error、wrong_parent 和 selected_completion。需要新的输出目录、Docker、Go 以及本地已有的指定 PostgreSQL 镜像。准备失败、构建失败、崩溃、超时或跳过均不能计为发现了注入的缺陷。

操作者夹具未实现不可变的准入或注册记录。更换父记录用于 MVCC 故障注入。完成错误在实际 COMMIT 后由驱动程序注入。本次实验未覆盖 TCP 断连、崩溃恢复、WAL、高可用、TLS 或口令认证，也未加入签名、Guard、C5、独立进程或 Argo 检查。`conformance/attemptstore.Run/RunQueryRecovery` **没有在 SQL 后端运行**。完整的写入、重试和 Advance 路径以及通用的不透明键格式仍属目标要求。
