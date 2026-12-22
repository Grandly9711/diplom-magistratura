# 创建首次执行尝试

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

事务持有者提供复合工作键和预期版本。SQL 函数仅为历史为空的效果创建 Proposed 记录。

**如何解读结果**

提交后再次读取应得到同一条记录。执行外部动作还需要独立许可。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [writer.sql · write_api.initial_keys](writer.sql#L16)

检查或样例 · [run.py · main](run.py#L388)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/initialattempt/run.py --help
```

<a id="record"></a>

<a id="первая-попытка-атомарная-запись-proposed-и-genesis"></a>

## 第一次尝试：对Proposed和Geneis进行原子记录

**TESTED原型车**，基座66ff68c，基座17.10.2026。 PostgreSQL 18.6, Go 1.27.1. Run6：**26 GREEN / 20 变种 / 1 期望 RED**，1082 SQL呼叫，4确认服务器屏障，376功能 回执和42验证 现有Go codec/query.清理真伪。 这是作者的检讨，没有独立的检讨。

`write_api.commit_initial_attempt`创建**只是第一次尝试一个空的Effect。**。 1个呼叫器交易记录Proposed，其中AttemptVersion = 0，EffectVersion = 1，1个`BeginAttempt`日记条目输入为零。 它在审计有效载荷中保存了原认证的worker/epoch/LOGIN OID。 Operation、Plan、安置、租约、赠款和邻里记录不变。

这是第一个超越实验范围记录的SQL编剧，而不是一个完整的`application.AttemptStore`执行：没有retry/Advance，生产计划，Go DB编剧，过程或Argo CD。 PostgreSQL上未更改的AttemptStore Run仍然是**NOT RUN**。 呼叫器只传输密钥，预期的CAS和AttemptID，而不是新的状态，聚合，输入，守护或证明。

```sh
python3 -I -B conformance/initialattempt/run.py --output /tmp/aprime-initial-new
python3 -I -B conformance/initialattempt/review.py --output /tmp/aprime-initial-review-new
python3 -I -B scripts/check-historical-evidence.py --original-audit INITIAL-ATTEMPT
```

运行者需要Python 3，Go，Docker以及一个预设的前PostgreSQL - 测试环境的固定图像。 不接受他人的服务端点，不下载图像，不创建您的容器，而不使用network/ports/host 挂载符，并从卷中移除。 新产出是强制性的。 旧的authority.sql，projection.sql和写入的内核是不加修改地加载的，然后是新的覆盖。 安装时Attempts/journal应为空。 生产SQL/001/002/003/K24不变。

<a id="профиль-и-проверка-записи"></a>

### 概况和记录核查

精确的LOGIN/OID映射并单独写入之前的检查点的ACL。 执行初始API只收到`initial_attempt_writer`。 只读或检查点组没有这一权利。 WorkerID是断言，不是证书。 私人桌上没有直接的DML运行时间。

门下_索赔_ Operation → Effect 锁定被检查为全范围密钥，主键 READ COMMITTED READ WRITE，synchronous_commit 上，现场直播 holder/epoch/lease活动 Operation /registration 和 CAS。 此外，取消/超会场旗帜，保留Plan vs 已接受的意向，并检查准确的放置目标。 非空的Attempts/journal在EffectVersion = 0时，未经修复即被拒绝。

Plan验证器是可编码的v1的明显有限的形式配置：准确的JSON密钥，整数修订为MaxInt64，apps/v1 Deployment目标，Create/SSA 更新先决条件。 非空质元数据 refs仅限于无空位的可打印ASCII。 身份证——本地UUID。 子集不规范字符串，也不添加UUID别名。 UID/resourceVersion通过行保存；在更新中，不透明的RV `rv/9007199254740993`会被检查。 正数Plan 测试夹具使用direct_mtls。 这些是结构检查，不是authorization/evidence/signature核查。

AttemptID是目前`control_domains.store_uuid UNIQUE`原型的**逻辑 store/domain**独有的；在另一个范围测试冲突。 另一家逻辑店可能有相同的本地ID。 这不是通过最终生产ID/registry政策，也不是重复的物理集群注册解决方案。

在最后的INSERT/UPDATE之后，重复了一个受保护的上下文检查：另一个范围的独特索引可以在初始的租约测试后延迟INSERT。 在经过测试的并发竞争中，服务员握着自己的Effect锁，锁着另一扇门的ID，租约过期，最早的编剧卷回。 当前写入器将所有更改都卷回；变异体不经最终检查成功执行过期尝试。

<a id="транзакция-ошибки-и-журнал"></a>

### 交易、错误和日记

SQL返回 - 功能 **在呼叫者COMMIT之前**。 这不耐用 回执 而不决断，I/O. 成功与否，请在后面另读一次 COMMIT。 ROLLBACK，日记触发错误，保存点回滚和终止后端到COMMIT离开原始记录。 承诺后请求重播收到拒绝，而不是重复成功的解答；没有自动重试。

| SQLSTATE | 拒绝 |
|---|---|
| PIA01 | 外部仅初始配置：非零预期的Effect版本或NULL AttemptID |
| PIA02 | 错误保留Plan /Intent/target或取消/superseded Operation |
| PIA03 | 无空历史，双张 AttemptID 或已知冲突 |
| PIA04 | 推迟部署的警戒探测器意外发现synchronous_commit=关闭 |
| PWC01…03 | 配置，authority/key 和 eligibility/CAS 从上一个 检查点 开始 |

Journal UPDATE/DELETE/TRUNCATE trunn 55000 连运营商也一样。 Owner/superuser可以改变DDL/失效触发器；没有独立的WORM/anti-tamper证明。 投影和起源由SQL建造，预期的快照通过Go `ProposeAttempt`单独建造。 所有16表的原始盘点比较了完整的足迹；演员时间只允许在所测量的服务器-时间间隔内。

延迟约束触发在呼叫后捕获到通常的synchronous_commit变化。 **这是防止错误的保护措施，而不是密封的交易政策。** `SET CONSTRAINTS ALL IMMEDIATE` 允许您提前检查您的配置，然后修改并承诺。 这种方法基于GREEN边界控制。 需要未来的可信任的适配器来保持配置到COMMIT的水平。 Crash/HA/disk耐久性和网络COMMIT响应的实际损失没有经过测试。

测试夹具 LOGIN有闲置交易 超时 10s 调用者指定lock_timeout 3s。 这些是USERSET调用器可能改变的测试环境设置；生产政策和Go pool/transaction生命周期尚未实施。 本地信任 – 没有TLS或密码检查。

<a id="evidence-и-self-review"></a>

### Evidence 和自评

Typed 测试夹具工具没有DB证书。 它将一个独立的预期的Create/Update建议构建到SQL，然后用现有的Decode/Replay/QueryService.检查返回的SQL文档 这是psql_file_Go路径；真实的Go DB读取器通过之前的剪切来验证，这里不添加Go的写入适配器。

20变异体检查journal/state/dispatch/Input/counters，CAS转发，Intent/Plan/placement/flags/history，全店的ID，最终租约栅栏，演员，仅附件的日记和承诺守护。 一个变异体不会写坏记录，但拒绝正确的查询：最终检查点通知了一次错失的反增量。 它是功能回归控制，而不是不安全的写反例。

跑者IA-03 P3 更正：未正确确认即退出0 检查器 现在SetupFailure。 在播放错误的分类前被冻结，在**12/12**之后。 在实际的SQL运行中，所有检查器输出都正确；没有声称有假杀。 已拒绝的设置运行被保存，不计数。 Root build/vet/race/gofmt和7名前审计师通过；1名老的可选格鲁维 SKIP。

[报告和限制](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-initial-attempt-2026-10-17.md).
