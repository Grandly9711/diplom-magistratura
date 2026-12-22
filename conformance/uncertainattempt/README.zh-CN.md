# 记录不确定的派发结果

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

外部效果尚无法确定时，SQL 函数将首次尝试从 Executing 转为 Indeterminate 并记入日志。

**如何解读结果**

再次读取应返回已记录的不确定状态。该状态本身不能授权再次修改资源。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [writer.sql · write_api.lock_uncertainty_context](writer.sql#L9)

检查或样例 · [run.py · main](run.py#L348)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/uncertainattempt/run.py --help
```

<a id="record"></a>

<a id="первая-запись-неопределённого-исхода"></a>

## 结果未确定 的第一个条目

**AS-IS，原型：**型电力机车 SQL型电力机车 `write_api.record_dispatch_uncertainty`型电力机车 保留了首个Attempt型电力机车中的一个路口**执行中 Indeterminate**型电力机车。 它与之前的authority/projection/writecontext/initial-attempt 测试夹具是单独的叠加，不是生产迁移，也不是总的`AttemptStore` / `Advance`。

**TESTED:** PostgreSQL 18.6, Go 1.27.1; 38 GREEN 脚本 14/14 阴性对照 一个单独的预期RED 不添加日记条目。 53独立数据库 106服务器功能 回执，7确认`pg_blocking_pids`屏障 13通过真实的Go Decode/Replay/query. 1207 SQL调用指所有测试环境调用，包括设置/观察/负调用；这不是成功过渡的次数。 作者检讨。

<a id="узкий-контракт"></a>

### 狭义合同

调用有16参数：

```sql
SELECT write_api.record_dispatch_uncertainty(
  store_uuid, schema_version, canonicalization_version,
  domain_id, placement_id, scope_id, physical_cluster_id,
  worker_id, epoch, operation_id, effect_id, plan_id,
  expected_operation_version, expected_effect_version,
  attempt_id, expected_attempt_version
);
```

调用者信任适配器打开与`synchronous_commit=on`的主要**READ WRITE / READ COMMITTED**交易，仅限于lock/idle 超时，并将此配置保存到COMMIT。 在测试环境锁超时 4s中，闲置交易超时 10s。 `RETURNS void`完成SQL呼叫；持久成功只有在COMMIT 之后才有可能。 失联响应COMMIT需要一个新的范围read/reconciliation，自动重复被禁止。 此呼叫的运行时间 Go 适配器尚未可用。

成功的挑战要求：

- 实际数 `SESSION_USER` /OID 与 工作进程 和 **单独书面赠款** 准确数字 domain/placement/scope；作用 `uncertainty_writer` 只允许此切入点，无法提供私人助手；
- (a) 完全储存的针头和路径 放置 + 父母 → Operation → Effect → Plan；
- 屏蔽 **(c) 索赔 Operation → Effect → Attempt**，当前 holder/epoch未过期 租约，CAS Operation /Effect/Attempt；
- 1Attempt：编号1，版本2，状态执行，may_have_been_sent；4。 Effect版本的3；零Receipt的/Outcome，没有完成
- 三部刊物`BeginAttempt / GuardAllow / DispatchCommitted`。 请检查原始输入的全部内容、版本、装订、类型和非空链接 Guard/Command/Reservation. 此检查只执行此前缀，任意历史 SQL 不丢失；
- 保存 Plan /accepted 意向；可打印的 ASCII 引用从初始写器中继承，密钥是本地的 UUID，没有别名；
- 登记号`active`。 Operation可以是active/cancelled/superseded，包括cancel/superseded旗。 Gate可以关闭或中止：不确定记录不需要新的许可即可发送。 Completed/rejected Operation和退役注册不包含在这个狭义的剖面中。

SQL本身输出无基的`dispatch_uncertain`，Attempt版本的3和Effect版本的4。 精确添加一个带有worker/epoch / **LOGIN OID** 和 DB 时间的日记条目。 旧条目，Guard/Command/Reservation，may_have_been_sent，Operation，闸门，索赔和证明元数据被保存。 出站前重复进行保护性检查，包括最后一次DML/trigger等待后新鲜的租约。

取消运营和关闭闸门使得[合同§6.2/§7](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)和[大门边界](../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-store-boundary-implementation-2026-10-15.md)可以进行分类。 新增了检查点私人分类法；之前带有强制活性Operation的检查点 **新设** Attempt没有更改。

| SQLSTATE | 谓曰。 |
|---|---|
| PDU01 | 交易概况不当 |
| PWC02 | /store 针头没有权威或完整的密钥 |
| PDU02 | Claim /lease/CAS，registration/Operation 或保留上下文不合适 |
| PDU03 | 不支持预期的 versions/Attempt 或损坏的前缀 |
| PIA04 | 现有的延期警卫发现同步关闭在COMMIT |
| 42501 | 无EXECUTE/私有电子表格访问/SET ROLE权利 |

对UPDATE的推迟约束触发装置可防止**临时**在调用后`synchronous_commit=off`发生。 它不封存配置文件：`SET CONSTRAINTS ALL IMMEDIATE; SET LOCAL synchronous_commit=off; COMMIT` 路径通过单独的边界大小写成功复制。 在承诺之前保留该特征仍然是受信任的适配器的责任。 Lease在最后的DML之后进行测试，而不是单独的承诺时间钩。

<a id="прогон-и-проверка"></a>

### 运行和检查

从寄存器的根部，安装了 Docker 和已有的图像：

```sh
python3 -I -B conformance/uncertainattempt/run.py --output /tmp/aprime-uncertainty-new
python3 -I -B conformance/uncertainattempt/verify.py --output /tmp/aprime-uncertainty-checks-new
python3 -I -B scripts/check-historical-evidence.py --original-audit UNCERTAIN-ATTEMPT
```

输出目录应为新目录。 Runner只创建自己的`postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c`容器，没有网络，ports/mounts，下载和输入DB 服务端点，然后随卷一起删除。 本地信任验证LOGIN角色，而不是TLS/password认证。

测试夹具帮助器在发射PostgreSQL前通过一个真实的`Effect.Advance`来构建预期的Executing/Indeterminate；操作员将字段扩展为scalar行。 最初的Guard/Dispatch是**测试夹具**，这些步骤的制作作者不加入。 SQL不接收呼叫器聚合，事件，基础，下一个状态或日记。 Go 检查上传的已读文档，包括相同的- Effect 重试禁令。 这是 psql_ file_ Go，不是运行时的 database/sql 写入器。

create/update，不同店铺的同一本地身份证，closed/suspended，cancel/supersession，回滚，null/stale键，其他人的LOGIN/丢失补助，RO/RR/sync-off，retired/expired/replaced索赔和新恢复的工作进程，保留Intent/Plan和8个前缀赔偿金进行测试。 新演员不重写前缀。 承诺后重复被拒绝。 INSERT 日记错误注入滚回先前修改过的projection/version.

赛车：作家commit/rollback在第二作家面前 租约在等待父时和DML之后过期；在作者等待大门时，赠款被撤回或Operation CAS被更改。 等待由服务器确认，过期由DB时钟检查。 在所有16表格中比较了正面情景和回滚的足迹。

14控制削弱journal/state/dispatch/Input/counter/actor，历史调和，Attempt /Operation/Effect CAS，范围权限和最终租约栅栏；两个增加不正确的活动Operation /open门要求。 后者发现没有正确分类，而不是未经授权的输入。 在危险控制中，测试会发现接到的呼叫/错误脚印；并非所有这类交易都带到COMMIT。 设置失败，其他SQLSTATE，崩溃和超时不算作探测。

<a id="границы"></a>

### 边界

完全`AttemptStore`，通用Advance/retry，不可变现性生产注册，Guard/PEP/预算/控制器，C5控件，证明/签名Witness，物理Kubernetes结果和TCP/HA/WAL损失核实不包括在本切中。 正确的前缀确认了元数据的结构一致性，而不是Guard/Command的加密，也没有证实请求是发送的。 由该信任边界以外的经营者/所有人替换商定的前缀计划。

运行时间没有直接的DML，而以前的日记仍然是仅附加的。 Owner/DB服务器是信任的；所有未来的claim/membership/lifecycle编剧都需要遵循相同的锁序和不可变规则。 PostgreSQL上的完整符合度没有实现。 /core的旧固定削减没有改变。

下一步：狭义的Go适配器这个电话，在未经证实的承诺下用zero/reload行为；然后以单独的接待方式扩展过渡家族。
