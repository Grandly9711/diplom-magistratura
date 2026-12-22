# 写入尝试的上下文和权限

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

函数锁定复合键上下文，核验登录权限、当前租约与操作的活动状态，之后才能依据已确认上下文写入。

**如何解读结果**

将租约过期时的拒绝与租约有效的对照组比较，并在两者中记录工作身份。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [kernel.sql · write_api.require_scope](kernel.sql#L23)

检查或样例 · [run.py · main](run.py#L344)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/writecontext/run.py --help
```

<a id="record"></a>

<a id="write-контекст-перед-реализацией-attemptstore"></a>

## 执行 AttemptStore 之前写入上下文

**TESTED原型车**，17.10.2026基数 b03768b，PostgreSQL 18.6。 Run5：**32 GREEN，23/23 变异体，1 期望 RED**，1226 SQL呼叫，18确认服务器屏障，112功能回执，清理真实。 作者的核实；没有独立接受审查者。

这是读取适配器之后的下一个准备部分。 `write_api.lock_attempt_context`检查复合工作键，个人写作补助，当前claim/lease，活动Operation，活动注册和锁下Operation /Effect CAS。 它属于**不写Attempt**，不执行`AttemptStore.CommitAttempt`，Replay，重新测试资格，Guard或调度。

```sh
python3 -I -B conformance/writecontext/run.py --output /tmp/aprime-write-context-new
python3 -I -B conformance/writecontext/review.py --output /tmp/aprime-write-oracle-new
python3 -I -B scripts/check-historical-evidence.py --original-audit WRITE-CONTEXT
```

您需要 Python 3，Docker 和 已经安装的 PostgreSQL 前 测试环境 图像。 Runner不下载图像，不接受他人的服务端点，只创建自己的容器，没有网络，端口和主机挂载。 新产出是强制性的。 老套件使用不变的authority.sql，操作员测试夹具和运输；生产SQL，核心Go和收到的读切片不改变。

<a id="права-транзакция-и-блокировки"></a>

### 权利、交易和封锁

`write_context_caller`只赋予了EXECUTE公共的检查点功能。 `read_security.write_scope_grants`是一个单独的运营商管理的ACL：现有的读赠不会自动转换为一个。 在测试夹具中，运营商明确发放赠款并创建真实的LOGIN/OID映射。 具有相同WorkerID的不同LOGIN s仍然是不同的主音。 `SET ROLE`不改变SESSION_USER。 禁止直接使用DML/SELECT私人表格和拨打私人助手运行时间。

调用需要主机，READ COMMITTED READ WRITE，synchronous_commit=on。 SECURITY DEFINER特性是固定的search_path和全关系名称。 锁定前检查外部密钥，然后选择独行锁：

```
gate → coordination claim → Operation → Effect
```

在等待后，允许永久的会员资格和写作权限再次出现；另一扇门没有更换。 Lease由**锁好之后**通过`clock_timestamp()`验证。 在请求等待行中，期限可能会到期。 /statement交易的起始时间和锁定的时间戳不足以进行这种核实。 时间差异在[PostgreSQL 日期时间](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-CURRENT)中描述，行锁保留在[明确锁定](https://www.postgresql.org/docs/18/explicit-locking.html#LOCKING-ROWS)中描述。

VOLATILE的切入点使内部读取新鲜；私人的STABLE授权助手获得每个调用语句的快照。 这是与总体STABLE 快照 读作API 时有意不同的配置。 基座为[函数波动](https://www.postgresql.org/docs/18/xfunc-volatility.html)，检测结果为revocation/claim/CAS/retire/parent损坏。

| SQLSTATE | 谓曰。 |
|---|---|
| PWC01 | 当前交易概况不合适 |
| PWC02 | 不完整/外国钥匙或权威，包括NULL CAS |
| PWC03 | Holder/epoch/lease、寿命周期或CAS不允许检查点 |
| 55P03 | 配置的 lock_timeout 已工作；已完成上下文未返回 |

锁保存到呼叫者交易结束。 跑者安装了lock_timeout 3s；一个单独的脚本使用100ms，并在失败后检查恢复。 这是已配置的 超时 检查，**没有** 禁止用户更改设置。 未来的adapter/LOGIN政策应当指定限定的等待和闲置交易超时。 成功呼叫后暂停的呼叫者仍然可以守住该门。

<a id="что-доказывают-сценарии"></a>

### 剧本证明了什么

单独的Nowait探测器检查所有四行保留到COMMIT/ROLLBACK. 三张wait/probe的情景，按锁序检查每个邻居对。 Lease在每个关卡等待时过期；服务器屏障在过期前确认，然后服务器时钟在发布前确认过期。 具有早期时间戳的变异体接受这一逾期索赔要求，目前的选择拒绝了。

初始测试变更索赔后的竞争，CAS，退休，写ACL或安置父母。 后者是优先的损伤注射，而不是运行时间API的安置重新安排。 被压抑的密钥/ 外国父方不会收到上下文。 NULL型机车 Operation型机车 /Effect型机车 CAS型机车单独测试：SQL型机车 UNKNOWN型机车不绕过比较。 其他大门的相邻范围不等待而工作，封闭的大门作为封闭的上下文保存——检查点不发明Open /dispatch权威。

所有14表格的完整原始目录由单独的操作员会话读取，在解锁待决请求之前，没有运行时间filters/Replay/repair.允许的测试夹具更改会被捕获。 语义变异者杀死需要特定的OracleFailure；异形SQLSTATE/schema/permission/timeout/disconnect需要设置错误。 离线甲骨文审查在 8 注入结果对上检查此值，没有新的数据库。

<a id="граница-перед-реальным-writer"></a>

### 真正的作家的边框

返回的JSON - 麻黄上下文**本交易中**，不耐久的回执，以后使用的能力或许可。 Lease和权威可以立即过时；呼叫者可以回滚交易或更改配置。 检查点 更改 synchronous_commit = 关闭后的设想，并成功完成空交易。 此COMMIT中没有失败的保证，也没有新的SG-01固定。 未来的写作者必须将支票与其实际写作点结合起来。

没有实际的注册，完整的schema/append-only协议，匹配所有writers/lifecycle API，Attempt FSM/retry/journal一致性，接受intent或Plan - 内容验证，AttemptID独有性，密码学，C5/release，TLS /password auth，HA或崩溃耐久性。 年长的测试夹具当局有合成历史，不作为有效的域重播种子发行。 第一个Go的写法适配器和修改后的AttemptStore的兼容性仍为TARGET。 UUID剖面图仍然与不透明的测试夹具不兼容，没有单独的解决方案。

[报告和自我审查](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-write-context-2026-10-17.md).
