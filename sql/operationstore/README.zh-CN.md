# OperationStore 迁移链

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

OperationStore 保存操作、尝试版本、证据、任务和 SecureWorkload 登记。编号迁移规定写入方和允许的转换。

迁移 001–013 定义尝试日志与基础准入；014 保存发布上下文，015 处理执行器派发。024–028 串联 Pod 证据、选择、终结、冻结及经典签名。029–035 增加状态发布和传输配置。036–040 关联 SecureWorkload 接收、尝试、关闭计划和终结器阶段版本。授予数据库权限前，应逐项确认登录身份、记录和读取者。

**如何解读结果**

解读结果前应核对模式版本、角色和存储身份。新构建须保留已被使用的版本及签名字节。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [039_secureworkload_finalizer.sql · pipeline_admission.enroll_lifecycle_before_intake](039_secureworkload_finalizer.sql#L21)

检查或样例 · [001_attempt_invariants.sql · pipeline_core.enforce_attempt_fsm](001_attempt_invariants.sql#L15)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
python3 -I -B conformance/operationstore/postgresql/test-receipts.py
```

<a id="record"></a>

<a id="postgresql-инварианты-попытки-свидетельства-и-журнал-поверх-снимка-1209"></a>

## PostgreSQL：未遂、证据和期刊的变动 快照 12.09

07.11.2026 DLC：新的只创建的[`015_executor_dispatch.sql`](015_executor_dispatch.sql)连接了被接纳的`001–014`与大门`001 + 003`，实际的preparation/budget reservation/marker和真实的Go执行器PEP。 这是一个明确的可支配配置，而不是生产升级；之前的SQL没有改变。 [合同和小组](../../conformance/executorjoin/README.zh-CN.md), [自标](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-executor-join-2026-11-07.md).

评论家的切片16.10.2026，由所有者指示关闭文章中命名的SQL限制。 任务为[WIP](../../handoff/ARCHIVE.zh-CN.md#wip-reviewer-sql-attempt-invariants-2026-10-16.md)。

执行16.10：[同行审查](../../handoff/ARCHIVE.zh-CN.md#review-implementation-sql-attempt-invariants-2026-10-16.md)后，跑者由SAI-01/02增强：别人的证明不完成absence/NO_EFFECT，终端行不接受诊断UPDATE；添加三个变异体。 SQL迁移本身没有改变。 补编的实际接受情况见[执行情况报告](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-sql-attempt-review-fixes-2026-10-16.md)。

`001_attempt_invariants.sql` – **在历史准入之前的符合规定移徙**：12.09目标电路和28.09包从[`handoff/witness-signature-check-2026-09-28/`](../../handoff/witness-signature-check-2026-09-28)。 该套装包括角色靴子，研究记录以及Witness 22.09和28.09的迁移。 这不是一个从13.09中丢失的v1，也不是一个被接受的操作商店基地。 软件包文件不变。 CLI和Go不使用迁移代码。

<a id="что-закрыто"></a>

### 关门了

| 规则。 | 放在数据库里了 | 积分 |
|---|---|---|
| R1. `effect_attempts`机(图解09 [ARCHITECTURE-REPORT](../../handoff/ARCHITECTURE-REPORT.zh-CN.md) )。 | 拥有权利UPDATE和INSERT的`pipeline_writer`可以翻译尝试`proposed → failed_no_effect`或立即插入它。 之后，12.09触发器允许同样的Effect(I14)尝试。 | `effect_attempt_fsm`触发器在INSERT和UPDATE上。 尝试只从`proposed`开始而不发送。 过渡 - 仅在图中，带有`state_version + 1`。 `may_have_been_sent`标记及其时间不被删除或重写。 没有过渡，投影不会改变，终点线不变。 |
| R2. 有证据的判决 | 移动到 `succeeded` 与证书无关 | 触发`effect_attempt_verdict_proof`。 `succeeded`要求证明这次尝试的Witness的证据(`matches`，`verified`，`observed`，`present`)，并记录有效签名验证(`evidence_signature_valid` of 28.09)。 `reconciled_absent`要求同样的证据说明目前的缺勤情况。 `failed_no_effect`要求回执使用`absence_proven`进行这种尝试，或者以有效验证为证据的Witness `no_effect_proven`。 |
| R3. 请求年龄 | `submit_evidence` 检查了 信任纪元 密钥，但未检查请求 | 请求必须在当前的信任纪元中发布。 |
| R4. 仅用于添加的`observation_requests` | `state`和`answered_at`则被UPDATE所取代。 `RAISE`前面的`UPDATE … SET state='expired'`随错误滚回，过期的请求永远看起来像`issued` | 查询行不变(UPDATE和DELETE甚至被所有者拒绝)。 答案用`pipeline_audit.observation_request_answers`写成；主密钥排除第二个答案。 状态来自`pipeline_api.observation_request_status`：`answered` 它来自一个杂志。`stale_epoch` → `expired` 计算 |

`submit_evidence`保留了相同的签名，所有者，权利和错误文本，因此22.09和28.09测试在迁移后也适用。

<a id="права-и-ошибки"></a>

### 权利与错误

- 对运行时间角色没有新的录制权。 答案日志仅由`submit_evidence`(`SECURITY DEFINER`，`pipeline_owner`的拥有者)编写。 读其`pipeline_auditor`和`pipeline_backup`。 状况说明以Controller、审计员和备份提供。
- 从挑战角色执行R1触发器，只读`OLD` / `NEW`。 R2 - 来自`pipeline_owner`的`SECURITY DEFINER`触发器：`pipeline_writer`没有读取Witness表，向外看，触发器只给出"接受"或"拒绝"。
- 规则失败 – SQLSTATE `23514`带有规则文本。 改变不可变字符串为`55000 … is append-only`。 直接记录运行时间到新对象为`42501`。

<a id="002-состояние-attempt-и-журнал-в-одной-транзакции"></a>

### 002：一次交易中的Attempt状态和日志

执行补编，16.10：[`002_attempt_journal.sql`](002_attempt_journal.sql)在`001`，**提前处理**之后应用。 迁移将`ACCESS EXCLUSIVE`带到尝试和他们的日记，要求两个表格都是空的，如果历史已经存在，则拒绝`23514`。 回填和对现有商店的更新没有执行；当前行不作为恢复的日志发布。 这是历史套件的相同符合性剖面图，没有连接到Go CLI。

`AFTER INSERT OR UPDATE`记录了与`seq=0`的起源，每个状态都会改变为现有的`pipeline_audit.attempt_transitions`。 `seq=state_version`；过渡随**Attempt，旧版本和旧状态**继续。 如果日志输入错误向后滚回投影更改的整个操作员。 不改变状态的诊断UPDATE不会产生过渡。 FSM，卫视，调度和判决防守规则仍然检查`001`和历史包。 `002`并没有削弱它们。

触发器从`pipeline_owner`写出，有固定的`search_path`和全表名称；直接函数调用关闭。 运行时间剥离INSERT/UPDATE/DELETE/TRUNCATE日记账(`42501`)；审计员和备份保留SELECT。 历史附件唯一触发器继续拒绝UPDATE/DELETE，甚至在所有者(`55000` )中也拒绝。 Owner/superuser和独立的WORM出口仍然不受这种保护。 `actor_epoch`是投影的时代，event/reason描述了数据库的改变；它们不认证作者或替换证明。

**交易合同：**呼叫器执行UPDATE，并带有预期状态和版本，检查行数，完成COMMIT。 记录日志会自动跟随UPDATE；呼叫者发出的第二张INSERT已经不再需要，并且被禁止。 UPDATE的返回并不意味着COMMIT。 对于外部的I/O，仍然有相同的义务首先修复`may_have_been_sent`。 失去对COMMIT的响应，不允许Effect重复；它不是外部发送的验证。

接受`002`：**4 期望的RED，14/14变种，18/18 GREEN**，全部为**15 `001` 脚本和两个历史的SQL 回归**。 分离LOGIN s在READ COMMITTED下测试两个CAS赛车结果，并加锁服务器检查：COMMIT胜者离开等待0线路； ROLLBACK允许它完成一个单一的过渡。 检查过独立尝试，ROLLBACK，保存点，操作器中日志失败，并有两个尝试和后端完成到 COMMIT。 这是作者的自我审查执行；独立的重新检查不宣布。 [报告和限制](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-attempt-journal-2026-10-16.md).

<a id="003-выбранный-witness-proof-cas-и-повтор-завершения"></a>

### 003：选中的 Witness 证明，CAS 和完成重播

执行DLC：[`003_witness_finalize.sql`](003_witness_finalize.sql)放置在`001` / `002`之后，第一个Attempt之前。 非空表上的安装被`23514`拒绝，没有剩余的DDL/ACL. API只能由Controller提供：

```sql
SELECT * FROM pipeline_api.finalize_witness_attempt(
    :attempt_id, :expected_state, :expected_version, :verification_id
);
```

调用者传输特定的`verification_id`；最终状态不传输。 `matches/verified/observed/present`给出`succeeded`，`currently_absent/absent`给出`reconciled_absent`。 证明书必须提及这个Attempt，并有当前记录的有效有效验证。 同一企图的另一有效记录并不能使选定的unchecked/unverifiable/invalid证明或另一Attempt证明合法化。 核查仍然是历史包的元数据大门，而不是密码。

| 结果 | 谓曰。 |
|---|---|
| `applied` | 当前交易中记录了投影、日志转换和选定证据；调用者仍需要完成COMMIT |
| `replayed` | 相同的初始预期state/version和证明已经完成Attempt；保存的历史结果返回 |
| `conflict` | 期望没有匹配，或者已经保存了其他的证明/ 期望；没有更改。 |
| `not_found` | Attempt 不可用；无更改 |

`witness_finalizations`总是链接Attempt，它的日志过渡，`verification_id`和特定的`signature_check_id`。 首先，UPDATE通过`002`创建一个过渡，然后用即时的FK写出证明。 `SET CONSTRAINTS ALL IMMEDIATE`，让我们说说看。 任何一步的错误都会使所有三个组件都倒退。 运行时间不能直接写入表格。 直接写入器向这两个终端状态的过渡是关闭的；新的API是从`pipeline_owner`。 Owner/superuser仍留在此边界之外。

API只支持**READ COMMITTED**，而其他隔离级别则拒绝`22023`。 它阻断了Attempt FOR UPDATE，选择的证据FOR UPDATE和字符串trust_state，store_metadata，witness_keys FOR SHARE到COMMIT。 这与现有的签名检查记录锁和信任元数据更改一致：等待后，检查是在当前数据上进行。 终结器分离共享锁。 超时 / 错误需要您完成交易并恢复结果；应用程序必须指定有限的lock/statement/idle-in-transaction 超时。 LOGIN的工业特征不是通过这种符合性-切片确定的。

**Replay不是一个新解决方案：** 在撤销API之后，通过之前的精确论证返回完成的事实。 新的变异和外部验证需要不断进行核查。 测试了应用程序在自动承诺和重复同样的参数后放弃响应的情况；COMMIT网络包的丢失和崩溃的PostgreSQL没有建模。

接受：**2预期RED，14/14变种，23/23 GREEN，31/31回归。**：12兼容`001`脚本，17日记脚本和两套历史SQL。 三种较旧的writer-success/absence直接假想方案被替换为明确的API证明，装订和终极无常性检查。 有**7 服务器锁定屏障**新赛制：两款终结器令；在完成前更改key/bundle/epoch/invalid-check；在取消前完成。 时代的改变是特权测试夹具，而不是新的SecurityOperatorAPI。 [报告和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-witness-finalize-2026-10-16.md).

<a id="дополнение-rollback-доверия-concurrent-replay-и-check-binding"></a>

#### 回滚 信任，同步重放和检查绑定

在`fac189d`之后，一个单独的加载器[`finalize_recovery.py`](../../conformance/operationstore/postgresql/finalize_recovery.py)在原剖面中增加了7个假想和2个变种。 SQL和之前的跑者不改变。 接收：**2 RED，16/16 变种 30/30 GREEN，31/31 回归**，所有以前的案件都保存下来。

增加了4个待置信托更改ROLLBACK，两个竞争性的相同呼叫(COMMIT → 重播，ROLLBACK → 应用)，在另一个有效的验证其他Attempt上对选定的signature_check_id进行验证。 新剧本新增6个服务器锁屏障。 两个新的变异体表现出不正确的重播结果，并保留了别人的支票与正确的终端状态；没有声称他们通过了之前的套装。 [发牌](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-finalize-recovery-2026-10-16.md).

一个单独的[新存储规格](../../handoff/ARCHIVE.zh-CN.md#witness-finalization-store-boundary-implementation-2026-10-16.md)区分了稳定的指令，当前访问密钥和历史读取，链接Operation /Effect/Attempt CAS，scope/lease 和常见的门。 这是TARGET，没有新的端口，运行时间，或接受的策略。 扩展历史运行不检查其矩阵 FZ-01..。20。

<a id="воспроизведение"></a>

### 复现

我们需要Python 3和Docker。 图像与[SQL - 门芯](../dispatchgate/README.zh-CN.md)相同，固定的摘要 PostgreSQL 18.6；跑者不下载。

```sh
docker pull postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c
python3 -I -B conformance/operationstore/postgresql/check.py --output <новый каталог>
```

对于`001` + `002`，在单独的新的目录中：

```sh
python3 -I -B conformance/operationstore/postgresql/journal.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py ATTEMPT-JOURNAL-implementation-2026-10-16-evidence --file audit.py --output tmp/ATTEMPT-JOURNAL-implementation-2026-10-16-evidence-runner
```

对于`001` + `002` + `003`，在新目录中：

```sh
python3 -I -B conformance/operationstore/postgresql/finalize.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-implementation-2026-10-16-evidence-runner
```

扩展回收简介，在新目录中：

```sh
python3 -I -B conformance/operationstore/postgresql/finalize_recovery.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence --file audit.py --output tmp/WITNESS-FINALIZE-RECOVERY-implementation-2026-10-16-evidence-runner
```

`finalize.py`使用相同的孤立的测试环境，在测试夹具前放置3个迁移，并拍摄精确的输入。 它在`002`上的RED显示直接的writer-success/absence.安装/ACL/NULL UUID在单独的容器中额外测试了[`probe.py`](../../handoff/ARCHIVE.zh-CN.md#witness-finalize-implementation-2026-10-16-evidence)。 此脚本在旁边使用一个新的固定的`probe`目录，如果目录已经存在，则拒绝；保存的结果不是覆盖的。

`journal.py`再利用测试环境和`check.py`情景，在测试夹具之前设定迁移，并存储所有SQL/Python输入中准确的快照。 他在`001`上的4个RED s显示没有起源和过渡，直接假的INSERT并投射独立于日志失败。 `--red-only`只开始这个阶段。 变异体按其甲骨文和SQLSTATE计算：两次增强的正路径检查称为精确失败。 超时，设置或其他错误不会杀死。 `audit.py`检查保存了散列，SQLSTATE和锁屏障，不运行Docker，也不替换直播运行。

运行者`check.py`在没有网络或端口的情况下创建自己的容器。 数据库模板的收集情况如下：28.09包，测试夹具13.09-subset梳理，Witness键，然后是`001`。 每个脚本通过LOGIN `opstore_writer`，`opstore_controller`和`opstore_witness`分别运行在模板的复制中。 其阶段：

1. **RED.** 对于被禁止的记录，没有迁移的基部必须有一个**接受**操作符(SQLSTATE 00000)，情节必须失败其甲骨文。 `expiry_derived`检查另一个缺陷：延迟提交已经收到23514，但一旦被拒绝，请求被错误地理解为签发。 RED地位并不意味着接受逾期证据。 强化集包含12演示11记录和1不正确的衍生状态。
2. **变异体。** 移位必须失败其命名的甲骨文：接受禁入，拒绝可接受的路径，或发出不正确的状态。 `no_effect_witness_ignored`使得规则更加严格，并受到正面的考验。 Setup/timeout或基于任何其他原因的拒绝不被视为变种发现注入的错误。
3. **GREEN.** 所有情景都发生在不变的迁移上，包括正向途径`succeeded`，`reconciled_absent`，`failed_no_effect`，并在NO_EFFECT之后重复。
4. **退转。**测试 22.09和28.09在迁移后完成。

<a id="004-evidence-этого-target-и-после-dispatch"></a>

### 004：该目标在发送后的证据

审查者切片，22.10.2026，关闭FW-01/FW-02 [自由职业者](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-journal-finalize-k24-2026-10-22.md)，用于R2扳机从`001`。 [`004_witness_evidence_binding.sql`](004_witness_evidence_binding.sql)被放置在`001` / `002` / `003`之后；现有的字符串没有重写，DDL被执行在尝试表的`SHARE ROW EXCLUSIVE`锁下。

私家侦探 `pipeline_audit.witness_evidence_bound(attempt, verification)` 只有在证据对这项企图的挑战做出回应时，才属实。`resource_id` 联 合 国 Effect，而挑战则由 **以后再说** 日记的首次转换 `executing → verifying/indeterminate`。 时代杂志把触发器`002`； 作者的`dispatched_at`不使用。 R2需要在所有三个Witness分支中有一个上游。 回执为`failed_no_effect`的分支没有改变。

关闭：发送前或发送期间收到的Witness回复，以及另一个Deployment的回复，不再以`failed_no_effect`的方式关闭尝试，不再打开同一Effect的重试，也不允许`003`输出`succeeded` / `reconciled_absent`。

编号`005`仍向所有者开放 `003`：R2检查出**谁都行** 第二次附证，同句`finalize_witness_attempt`保存了选定的非附证(信息假想) `selected_gap`。 校正 – 调用所选`p_verification_id`的上游。 FW-03(`expected_digest`至Effect)和FW-04(新鲜度/最后反应)没有解决。 应该是单调的DB表。 在超时不确定的SQL之后发出的请求，并不区分栅栏执行器。

运行者`binding.py`检查：`001–003`(6情景)上的RED，5变种，GREEN(9)，所有`001`/`002`/`003`脚本的回归和22.09/28.09测试。 [报曰。](../../handoff/ARCHIVE.zh-CN.md#handoff-reviewer-witness-evidence-binding-2026-10-22.md).

<a id="005-привязка-именно-выбранного-proof"></a>

### 005：选定证据的约束

`004`的执行加载：[`005_selected_witness_binding.sql`](005_selected_witness_binding.sql)在`001–004`之后，即第一个Attempt创建之前安装。 在 `ACCESS EXCLUSIVE` 下检查是否有私有的上游 `004` 和一个空的尝试表；失败 - `23514`。 未对之前的航站线实施在线升级和校正。

在`finalize_witness_attempt`中，在收到选定的证据后会添加一个`witness_evidence_bound(p_attempt_id,p_verification_id)`呼叫。 拥有另一个合适的证据，你无法保存关于另一个Deployment的早期证据或证据。 失败不会改变 Attempt、 日志和保存的结尾。 身体的其余功能，所有者，权利，CAS，信任锁和历史重播从`003`中保存下来。

`004/005`的共同边界是第一个退出执行。 Evidence，在不确定后请求，可用于调节。 这不是“最后的答案”规则，也不是一扇新鲜的窗户。 FW-03/FW-04仍然开放。 重复已保存的补全返回历史结果，而不重新授权证明。

RT-01在加成`006`(`275725e`)后关闭：已经创建的Effect的目的和身份是不可改变的。 守卫`005`本身需要这种保护；在一个没有`006`编剧的链条上，它仍然可以重新瞄准Effect。 [审查《公约》的执行情况](../../handoff/ARCHIVE.zh-CN.md#review-implementation-effect-identity-2026-10-22.md)独立接受。 TI-01仍然开放：最初的目的和Guard可以绕过被接受的意图/计划写成；见下文第`006`节。

```sh
python3 -I -B conformance/operationstore/postgresql/selected_binding.py --output <новый каталог>
# Выгрузить оригинал для воспроизведения на закреплённой ревизии.
python3 -I -B scripts/archived-evidence.py SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence --file probe.py --output tmp/SELECTED-WITNESS-BINDING-implementation-2026-10-22-evidence-runner
```

第一个执行者要求放弃所选的无约束证据，如果同一尝试已经拥有同一判决的另一个附带条件的证据；检查准确的SQLSTATE、诊断信息和数据不可更改性。 第二次检查安装失败，以及`001–005`上的前七次回收情况。 [报告和接受限额](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-selected-witness-binding-2026-10-22.md). [独立的`004` 重新检查](../../handoff/ARCHIVE.zh-CN.md#review-implementation-witness-evidence-binding-2026-10-22.md).

<a id="006-неизменяемая-цель-effect"></a>

### 006：Effect的不可变目标。

RT-01的审查者切片：[`006_effect_identity_immutable.sql`](006_effect_identity_immutable.sql)在`SHARE ROW EXCLUSIVE`下设定为`004`(和`005`)后，至`effects`；没有`004`从`23514`到DDL失败。 `effect_identity_immutable`触发器只允许在`pipeline_core.effects`中更改`state`，`state_version`和`updated_at`(allowlist：新列在输入前不变)。 包括所有者和超级用户在内的任何角色的任何其它变化都从`23514 effect identity is immutable`中偏转，修改后的列在DETAIL中列出。 没有这个，编剧可以重新瞄准Effect，而上游的`004`与守卫的`005`一起采集了外星人Deployment的证据。 安装前登记的替代物不被发现。

```sh
python3 -I -B conformance/operationstore/postgresql/effect_identity.py --output <новый каталог>
```

Runner在`001–005`上显示RED，用于3个RT-01轨道，改变每个身份列和超级用户替换；用一个命名的甲骨文杀死5变异体。 GREEN – 在`001–006`上，互换路线 – 在`001–004+006`上也是。 回归包括所有`001–005`情景，`003`恢复和22.09/28.09历史测试。 `004`脚本没有`005`，因为`005`更早的失败以及它的诊断。 [报曰。](../../handoff/ARCHIVE.zh-CN.md#handoff-reviewer-effect-identity-2026-10-22.md). [执行情况独立审查](../../handoff/ARCHIVE.zh-CN.md#review-implementation-effect-identity-2026-10-22.md)在`03f8675`上：`006`被接受历史简介，RT-01关闭。 重复跑步和附加探测器(新列，准确的DETAIL，函数字节) - 退出0。

`006`只覆盖**变动**目标。 Writer仍然可以任意使用**创建** Effect：在通过的计划中添加的离计划资源，或者在另一个集群上添加同名的Deployment。 他可以插入一个护卫解决方案。 这是TI-01 (High，执行的主人)。 [目标学习](../../handoff/ARCHIVE.zh-CN.md#review-reviewer-target-integrity-2026-10-22.md). 因此，`004–006`证明了"这个Effect的记载目的的证明"，而不是"关于正确目标"。 对当前链条有负面测试：直接记录运行时间角色在Witness表格中，并试图绕过触发器(`session_replication_role`，`DISABLE TRIGGER`，`CREATE TRIGGER`)获得`42501`。

<a id="007-scoped-admission-и-печать-плана-ti-01"></a>

### 007：范围化招生和计划印刷(TI-01)。

[`007_plan_admission.sql`](007_plan_admission.sql)在历史符合度方案上执行一个窄边界`001–006`。 GREEN作者的检查，预期将对执行情况进行独立审查； TI-01尚未关闭。 [与PB-01 Answers公司签订的合同...PB-07](../../handoff/ARCHIVE.zh-CN.md#plan-admission-store-boundary-implementation-2026-10-22.md), [证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-plan-admission-2026-10-23.md). 前几节中关于可用作家爬行的指称，是指一个高达`007`的配置文件。

平台登记范围(owner/cluster/namespace)和真实的LOGIN，目的单一。 新的NOLOGIN组是`pipeline_intake`，`pipeline_planner`，`pipeline_observer`，和`pipeline_guard`。 工作进程 用途 `pipeline_writer`。 每个API对照一个已关闭的登记册检查`SESSION_USER`。 运行时间在intent/plan/resource/cluster/session/run/Operation/Effect/Attempt/binding中没有原始的DML，观察和守卫。 成员、SET、ROLE和GUC不能取代登记册。

API具有意向，创建范围会话，编写/补充/打印计划，项目输出Effect，提供Attempt，记录观察和守护，执行CAS reserve/marker/classification或取消Operation。 头锁堵旧版新工作。 封条清单不变后； 摘要由服务器计算。 Effect项目最多一个。 重复规则仍然是同一Effect的新Attempt规则。 Guard与文物授权和政策意图有关，新观察和计算摘要；这些链接在reserve/marker. 拥有更新保存container/binding/UID/RV之前重新检查，等待当前trust/key.

```sh
python3 -I -B conformance/operationstore/postgresql/admission.py --mutants --output <новый каталог>
python3 -I -B conformance/operationstore/postgresql/admission_extra.py --output <другой новый каталог>
```

运行者在没有外部的服务端点的情况下创建PostgreSQL，并移除其容器。 第一套是52 GREEN和20杀死的变异体；第二套是10 GREEN和3故障安装。 预探测的`001–006`重复了7条错误的轨道和成功的法律控制(总共8条去执行)。 正路径使用单个的LOGIN/API和真实的SQL Witness submit/check/finalize；签名字节仍为元数据 - 测试夹具。 Admin只用于bootstrap/fault注射，不代替Guard API。

在选定的可支配的测试环境上，在`006`和`005`之后，只安装操作员，之前的写入器停止，没有未完成的历史调度。 错误卷回DDL和ACL。 旧图不获封，旧行不自动获得资格。 FK被添加到新的"影响"中，带有`NOT VALID`，历史线条没有被重写。 这不是在线升级。 原Go编目基线使用一个可达`007`的配置图；新API的生产线条尚未可用。 选择工作会话 API worker/observer 从平台拥有的cluster/scope 中，在拥有者响应此选项之前。

封印和SQL标记不是外部的I/O.分辨率；这些发行签名，TLS pin/PEP，一般的gate/hold/scoped 租约集成，FW-03/FW-04和工业迁移仍然是单独的任务。 旧的广泛阅读权并不证明是范围很广的保密性。 历史电路的全球栅栏没有被范围租约所取代。

<a id="008-authorizer-и-platform-fence-ad-01ad-02"></a>

### 008：授权器和平台围栏(AD-01/AD-02)

[`008_admission_authority.sql`](008_admission_authority.sql)设置在`007`之后。 关闭运行时间生于`pipeline_security`的DML，`evidence_objects`，fence/epochs以及进入序列纪元。 `pipeline_authorizer`和`pipeline_coordinator`在注册中是单独的角色和purpose/scope；在编剧中额外的EXECUTE并不能取代它们。 [移交和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-admission-authority-2026-10-23.md).

授权者记录元数据外部DSSE对操作员拥有的镜像捆绑`release_authority`的检查：pin/version，active/current政策，一个签名人和有限期限。 精确的envelope/payload字节得到维护。 SQL不验证JSON的签名或含义；真实的Go验证器和独立的PEP仍然是TARGET。 第一个剖面图拒绝多签名者政策。 未检测到安装前已经记录的替代物。 测试字节不是真正的DSSE证明。

协调员执行全球历史时代的CAS advance/renew，服务器计时为租约，原子稳定指令为回执。 Replay不扩展租约。 标记通过fence/epoch锁与rotation/renewal进行序列化。 这不是范围化生产租约。 工作进程 A不再运营全球围栏。

```sh
python3 -I -B conformance/operationstore/postgresql/admission_authority.py --output <новый каталог>
```

作者的结果是`007`上的2 RED，15 GREEN，4变异体，55回归`008`，1安装失败，没有`007`；所有容器被移除，退出0。 预计将进行独立的重播。 TI-01在AD-03上保持开放。AD-05：麻黄会话仍然与`007`中的计划相连，生命周期denial/cancel/status要求下一个切入`a20c0c1`解决方案。

AD-06仍为信任边界：工作进程插入最终无效果的回执，并可以打开同一Effect的重试。 目标执行器执行有条件的记录：由 UID / `resourceVersion` 拥有更新，仅在没有对象的情况下创建。 这个SQL - 测试环境 Kubernetes没有引起，也没有证明这些先决条件。 完成证明 B09 不通过观察以前的RV 关闭。

<a id="009-release-scopecurrent-pin-и-явный-platform-coordinator"></a>

### 009：发布 scope/current pin 和 清晰的平台协调员

[`009_release_authorization_scope.sql`](009_release_authorization_scope.sql)从对`008`的重新审查中修正AU-01/AU-02/AU-03。 `008`后在一次性测试环境上安装，未加说明意向即停止。 旧的核心行被保留；没有release_checks的遗留授权没有资格。 试图安装已经接受的意向在交易中失败。

从owner/cluster/namespace接收到注册范围，需要授权者在当前的针头、政策、标志、信任纪元和最后期限上对同一区域进行核查。 Guard在record/reserve/marker.上重复了这个测试，移除了任意的10 - 分钟新鲜的ArtifactAuthorization：valid_until等于在签名人名词内宣布的已签名的notAfter。 签名验证/意为DSSE，并将上游与目标意图相匹配，仍然是Go verifier/PEP.的任务。

一个全球围栏需要单独的操作员拥有的platform_coordinators条目；一个协调目的的工作空间是不够的。 专用平台范围被使用，范围化的epochs/leases仍然是TARGET。 移动助手和新的登记册被清除所有实际ACL，包括直接LOGIN赠款和DEFAULT PRIVILEGES，然后只发给公共API许可。

```sh
python3 -I -B conformance/operationstore/postgresql/release_scope.py --output <новый каталог>
```

作者的结果：3 RED在`008`上，17 GREEN上，6变种，70回归在`001–009`上；另外两个ACL RED/GREEN和两个安装失败。 11/11号总门； 由于无法进入API，GitHub - 主持运行没有被观察到。 [移交和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-release-scope-2026-10-26.md). `009`独立验收在`f0b1b1e`完成：AU-01...AU-03关闭。 TI-01仍然开放。 AD-03/AD-04/AD-05，每届Attempt协调员会议和新的Operation结果尚未列入本节。

<a id="010-закрытие-допуска-отдельно-от-исхода-operation-ad-05"></a>

### 010：将准入与Operation(AD-05)结果分开关闭。

[`010_operation_outcome.sql`](010_operation_outcome.sql)在`009`之后设置，没有被接受的计划。 `operation_closures`是取消/更换的第一个原因。 可能未分类的Attempt使得`indeterminate`的公共地位没有terminal_at。 选取的Witness 终结处理在解剖上更新了Operation的结果；延迟取消并不能抹去成功，目前的缺位并不意味着历史性的NO_EFFECT。

公开的step/finalizer包装带头_Operation_计划_Attempt；以往执行仍为私密。 实际的直立和默认的ACL被移除，然后公共的API只能由writer/controller能力发布。 一个投影错误将返回 Attempt，一个日志，并在一次交易中选择证据。 安装失败可保存原定义，OID，所有者，ACL和触发器。 这是离线的元数据配置，而不是生产升级或签名的结果。

```sh
python3 -I -B conformance/operationstore/postgresql/operation_outcome.py --output <новый каталог>
```

作者摘要：2 RED在`009`上的变种，26 GREEN，7行为/权利的变种，85回归，3安装验证和3的变种；目前的门11/11，动作林特出口0。 工作流程包含一个单独的运行步骤；主机运行未执行。 AD-05的独立接受由审查者在`afd1b29`中进行。 AD-03/AD-04和FSM Attempt不改变。 [移交和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-operation-outcome-2026-10-26.md).

<a id="011-owner-search_path-и-регистрация-роли-по-oid"></a>

### 011：所有人search_path和在OID中的角色登记

[`011_authority_hygiene.sql`](011_authority_hygiene.sql)在`010`之后应用，没有被接受的计划。 运算符以 role_oid 来限定当前 principal/platform 条目；这不是对缺失故事的重建。 运行时间应与SESSION_USER名称和OID相同。 重命名关闭访问，重生成的角色不会继承上一个条目。 平台OID单独验证，NAME-only遗留会话机构为非公开的私人ACL。

5个被管理的计数器的所有功能，无论所有者，包括引用器帮助器和触发器，都先收到pg_catalog，最后收到pg_temp；只保留可信赖的被管理的计数器。 撤销 TEMPORARY在PUBLIC中是每个数据库中单列的靴子约束任务。 Shadow测试故意返回TEMP，用于放大负场景。

```sh
python3 -I -B conformance/operationstore/postgresql/authority_hygiene.py --output <новый каталог>
```

作者在更正HY-01(`6819f93`)后的结果：`010`上的4 RED，7 GREEN，8变种(包括前过滤器pipeline_owner)，4安装，111回归；普通门11/11，动作林特出口0。 添加了新的 CI 步骤；主机运行没有被观察到。 预计会独立接受`011`。 AD-03/AD-04，一个新的共享商店，加密以及OID在单独门配置中的角色不包含在这个迁移中。 [移交和证据](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-authority-hygiene-2026-10-26.md).

<a id="границы"></a>

### 边界

- Receipt写作`pipeline_writer`本身，因此`failed_no_effect`的R2捕捉到缺少证据的过程，而不是恶意编剧。 `evidence_signature_valid`是一种Controller记录的校验，而不是数据库加密(I31 )。
- 在`001`中，没有与`attempt_transitions`通信。 `002`关闭了state/state_version，但没有完全重播所有Attempt字段，打字原因和证据。
- `002`测试了READ COMMITTED下单场CAS赛事和独立尝试赛的两个结果。 CAS仍然落后于挑战者；完整的FSM，store/scope/lease合同赛车和其他隔离级别没有覆盖。
- 完成COMMIT的后端被验证；崩溃PostgreSQL/host，WAL耐久性以及对COMMIT的响应损失没有被验证。
- `003`只执行两个Witness判决。 其余成果中的API，scope/store/lease授权，完整重播场和工业迁移仍为TARGET。 `003`赛车的赛车设定仅限于列出的顺序，而不是所有组合的置信变化。
- `003`故障卷回SQL操作器；这里没有单独的耐久的/security事件反弹日志。
- 本剖面图中的`reconciled_absent`总是需要Witness；没有不可观察的变体。
- 新旧日记的TRUNCATE只通过权利关闭，如12.09中：行触发。

<a id="012-устойчивый-план-session-attempt-и-coordinator-cancellation"></a>

### 012：可持续计划，会议Attempt和协调员取消

[`012_attempt_sessions.sql`](012_attempt_sessions.sql)从26.10.2026执行AD-03/AD-04所有者的决定，在被采纳的`011`之上。 v2计划并不包含麻黄session/epoch；协调员以OID issuer/beneficiary.发放一笔赠款 每个物理Attempt有一个单独的不可变的会话，一个新的Guard和一个划时代的绑定。 关于修订的一项计划已保存下来。

`cancel_admitted_attempt(uuid,bigint,bigint,text)` 可用coordinator/platform 用于`proposed` → `reserved`。 兼容的`cancel_proposed_attempt`仍然严格适用于`proposed`。 工作进程只通过`finish_admitted_attempt`完成录制的Deny/NoOp；通用的`RecoveryBeforeDispatch`删除。 两次取消都检查当前epoch/CAS，`not_committed`，优先Deny/NoOp，并在同一标题下引起时钟/时间/头数据库的上游 Operation 计划 Attempt = 栅栏锁 储备。

| 参考状态 | 技术原因 | 最终原因 |
|---|---|---|
| 拟议数 | SessionExpiredBeforeReserve, EpochChangedBeforeReserve, GuardAllowExpiredBeforeReserve | AuthorizationExpiredBeforeReserve, OperationCancelled, OperationSuperseded |
| 保留 | SessionExpiredBeforeDispatch, EpochChangedBeforeDispatch, GuardAllowExpiredBeforeDispatch | AuthorizationExpiredBeforeDispatch, OperationCancelled, OperationSuperseded |

因技术原因取消时，允许新的 Attempt/session/Guard. 遇到终止原因后，不得执行新的 Attempt。 `OperationSuperseded`需要N+1修改的负责人；一个关闭记录是不够的。 授权过期在`pipeline_api.operation_status`中显示为`rejected`；历史字符串Operation以确切的原因存储`cancelled`，而不改变旧的CHECK。 SE-02：如果授权已经过期，有关闭或头部切换到N+1，则技术原因被拒绝：需要明确结束原因。 `reject_expired_operation(OperationID, expected_version, expected_epoch)`在coordinator/platform中可使用，但授权过期，没有直播Attempt。 每个先前发送的Attempt必须是`failed_no_effect`；未具体说明或以其他方式发送的工作会阻断故障。 在头下 Operation 计划 栅栏锁 她写着不可改变的`operation_rejections` 关闭和公开的`rejected` 解剖。 第一次Attempt之前的拒绝和技术性取消之后的放弃不再需要改变Attempt的历史。 `failed_no_effect`的标记被作为历史存储；这样的放弃终止了对下一个储备的权利，不宣告过去的Attempt没有同意。 在与UNKNOWN混合的历史中，否认是被禁止的；被证明的结果不是重写。 这是API清理，不是自动过期跟踪过程。

废除、证明、期刊和原子投影。 Guard队在取消后不作记录。 Go FSM 图中的09和SQL FSM保留了常见的过渡。 `effect.Replay`接收`proposed → cancelled`。

SE-01：运行时间被剥夺DML在budget_accounts，budget_reservations，recovery_episodes和冷却，包括直接LOGIN/column赠款。 Receipt只有在标记之后和从真实的LOGIN/OID锚定的工作进程开始才被允许。 这不能证明外部操作的实际效果 拥有者从28.10作出的决定是2的一个变体：保留和预算的撤回仍然是TARGET。 测试夹具 注销后保留准备金； reserved_value没有减少。 这并不是一项已履行的保证。

attempt_sessions.py已添加到CI中。 两个溶液的预应器RED从具有SHA-256验证的不可改变证据包中读取。 不需要Git历史本土跑车。 `--only name[,name]`运行一个子集，而不是整个配置。 单独存在aprime_gate会被拒绝，直到有保留的分类账绑定：一般运行时间电路，PEP/TLS/Ed25519/DSSE，范围化的lease/HA，这种迁移没有执行。 `001–011`和之前的证据没有被改写。 [第一项决定](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-attempt-sessions-2026-10-26.md); [矩阵和SE-01](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-cancellation-matrix-2026-10-28.md); [Operation 和 SE-02 失败](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-operation-expiry-2026-10-28.md).

`012`之后的历史性靴子没有重启：它恢复了`pipeline_writer`的广泛权利。 本地跑者检查其可支配测试环境的目录，包括专栏赠款。

SE-03：[已验证的failed_no_effect 失败](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-no-effect-expiry-2026-10-28.md)保留了之前的发送和证明，仅终止进一步录取。


<a id="новый-runtime-collection-profile-013"></a>

### 新建运行时间收藏配置 (013 )

`013_observation_bytes.sql`在012 scoped/OID Witness网关和不可变的payload/envelope字节之后添加了真实的Go进程。 旧的`submit_evidence`保留了历史剖面图，但拒绝新的`deployment-read-v1` / `aprime-observation/v1`剖面图；新网关检查非ce，DB过期，scope/key和原子存储字节和证明。 终站终结处理在FW-04之前被禁止，包括没有字节行的遗迹形状的证明。 它是一个历史链条上的功能简介，而不是一个单一的生产安装器。 SQL本身没有检查Ed25519。

代码，核实的边界和NOT RUN kind/govulncheck在[交接时间](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-witness-runtime-2026-10-28.md)；发射在[conformance/observation](../../conformance/observation/README.zh-CN.md)。

<a id="captured-response-и-last-issued-inspection-016"></a>

### 扣押答复和最后签发的检查(016)

`016_observation_matching.sql`在`013–015`之后安装在一个明显拥有的，quiescent的商店上，没有之前的v1收藏挑战。 添加具有原子记录签名的答案和范围/Attempt正弦数的不可改变的精确响应字节。 最新发布的读物如果有新的未答复、无效或没有尸体，则不选择旧的有利证据。 发放用途 NO KEY UPDATE 兼容 FK KEY SHARE；检查是 SHARE。 SQL不能取代签名验证和对理想字段的比较。 `013`对终端终结处理收藏配置的禁令得以维持。 [概况和复制](../../conformance/observationmatch/README.zh-CN.md).

<a id="typed-nonterminal-selection-017"></a>

### 型号非定型选择(017)

在016之后的`017_observation_selection.sql`会添加不可变的元数据选择，并且每张Attempt head/version. 范围化的Controller API会重复最新的回合，Attempt /Operation/epoch/selection CAS，并在parent/Attempt/evidence / 信托锁下出现新鲜度；应用程序会在同一交易中恢复实际的signature/body。 Stable ID支持只读恢复丢失的COMMIT回复。 这不是终端证明：Attempt /Operation，budgets/holds和ResourceBinding没有更改，对013的禁令得以保留。 SQL 元数据 不取代密码学。 [合同和复制](../../conformance/observationselection/README.zh-CN.md).

<a id="qualified-observed-absence-terminal-consumer-018"></a>

### 合格观察-缺勤终端消费者(018 )

017之后的`018_observed_absence_finalization.sql`只允许新的合格验证 ~ reconciled_absent路径：准确的当前选择，实际应用 signature/body 重新检查和在一个终端交易下SQL currentness/CAS。 State/journal/Operation投影，签名检查和两个原子证明记录。 旧Raw Collection API仍然失败，没有新的合格记录。 Attempt保留了与FK兼容的NO KEY UPDATE，KEY SHARE队列发行器。 没有历史NO_EFFECT，同-Effect重试，UID装订，hold/budget退款或外部证明。 现有的SQL 001 – 017来源和证据不变。 [合同和复制](../../conformance/absencefinalization/README.zh-CN.md).

<a id="unsigned-outcome-preparation-reader-019"></a>

### 未署名的结果编写阅读器(019 )

`019_absence_outcome_read.sql` 之后 018 仅添加范围d Controller RC 读取 API 合格人员 reconciled_absent 证明。 检查终端日记，选中的proof/head/latest圆，当前信任 /check/freshness，并返回精确的字节+被冻结的已承认上下文。 实际签名和独立保留的CI上下文由Go消费者重新检查。 SQL 001 – 018来源不改变。 没有状态/认证记录，没有签名人，KMS，没有重试，释放搁置或退款记录。 [合同和复制](../../conformance/outcomepreparation/README.zh-CN.md).

<a id="outcome-authority-and-exact-payload-freeze-020"></a>

### 结果授权和确切的有效载荷冻结(020)

`020_outcome_authority_freeze.sql`在Attempt上增加了单独的结果SecurityOperator LOGIN/OID/scope，epoch/revision/policy反射镜和不可移动的有效载荷+审计事件。 实际的外部root/Witness/CI验证由Go在RC锁下进行。 SQL比较了context/raw字节，有效载荷SHA-256和准确的DSSE PAE SHA-256；平等重播节省了第一个issuedAt和规范指令，冲突失败。 权威rotation/revoke通过头型SHARE序列化为有效载荷COMMIT，不改变Witness/artifact时代。 丢失的COMMIT 后的历史查询不签发签名权限。 KMS/signed envelope/publication尚未提供。 SQL 001 - 019来源和历史证据不变。 [合同和复制](../../conformance/outcomefreeze/README.zh-CN.md).

<a id="marker-backed-outcome-kms-signing-021"></a>

### 标记支持的结果 KMS 签名 (021 )

`021_outcome_kms_signing.sql`增加了一个单独的签注能力，一次性出资的结果SecurityOperator圆限，一个不可改变的写头标记，上面可能有两个KMS联系人和一个接受的信封+审计事件在Attempt上。 I/O之前有一个确认的COMMIT标记；失去响应不能返回限制，不允许重复I/O超过同一标记。 明确的重试只能签同冻结的字节。 Go在RC锁下重复实际的root/Witness/CI/frozen-byte检查，KMS SPKI通信以及ECDSA/DSSE核查，以接受COMMIT。 SQL 标签不是加密的。 历史信封查询不发放签名赠款或当前的CI保证。 SQL 001 – 020来源不变；离线的CI consumer/publication 仍为独立的门。 [合同和复制](../../conformance/outcomesign/README.zh-CN.md).
<a id="022-trust-state-publication"></a>

## 022 信任状态出版物

`022_trust_state_publication.sql`新增了所有者注册的不可移动流，实际的LOGIN/OID/stream出版商注册，范围为Witness撤销器，以及原子SecurityOperator事件发售箱。 只有revoked/suspected 快照可以由单独的一发Go服务发布。 原始的根加密、当前源重检查和持久单音本地发送是强制性的； SQL 标签单独认证无签名。 供养及限量见`conformance/truststatepublish/README.md`和`handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md`。

<a id="036-первая-приёмка-secureworkload"></a>

### 036. 第一次SecureWorkload接收

具有`pipeline_secureworkload_intake`作用的注册LOGIN接收一个策略并存储释放上下文，以在Go中重新验证。 通过`pipeline_api.admit_secureworkload`，它在解剖学上记录了接受的意向，并观察到了UID和生成。 在查询域的存续期内，对称的“控制域，clientRequestID”和问题信封可能只对应一个这样的接收。 正常接受计划的历史保存，而不追溯添加UID。

调度器在稍后日期指定Operation ID。 `pipeline_api.read_secureworkload_operation`只读到在呼叫者接受区的意向和审计沟通。 场组成，阳性对照，CR再创作和竞技重播检查本地测试环境。 [SQL](036_secureworkload_intake.sql) · [命令和标准](../../conformance/releaseadmission/README.zh-CN.md#первая-приёмка-secureworkload)

<a id="037-принадлежность-попытки-принятому-поколению"></a>

### 037. 属于被接收的一代人的企图

一旦尝试成功，LOGIN就会收到`pipeline_api.read_secureworkload_attempt(intent_id, revision, attempt_id)`。 函数映射了CR的存储来源，密封计划，操作，效果和接受尝试。 返回带有这些标识符的公开记录，UID和生成，存储身份和摘要释放权限。 对于外国领域或不兼容的审计和尝试，`23514`返回。

存储的链接在下一代被采纳后可供历史验证使用。 签署结果的发放将规定在签字人账户下与028计划分开阅读。 状态发布器拥有对命名为Kubernetes对象的文件导出和权利。 [移徙](037_secureworkload_attempt.sql) · [用单独的LOGIN进行核查](../../conformance/releaseadmission/README.zh-CN.md#попытка-принятой-операции)

<a id="038-закрытие-допуска-при-удалении-зарегистрированного-secureworkload"></a>

### 038. 删除注册SecureWorkload时关闭录用

运营商单独指派一个LOGIN组`pipeline_secureworkload_retainer`，并在`pipeline_admission.secureworkload_retain_principals`中保留其名称，OID，计划以及Kubernetes API组。 这个角色拥有一个应用能力，即`pipeline_api.retain_secureworkload(store_id, plan_id, observed)`调用。 网关将读者的观察与UID和第一代036匹配，屏蔽当前修订和操作，并在关闭的同时记录第一个回执。 重播时，它会返回`already_closed`。 关闭较早时，`closed_elsewhere`会以另一种方式以原作者身份返回。 一项尝试的分类仍然取决于现有的预测机制。 [移徙](038_secureworkload_retain.sql) · [测试和账户需求](../../conformance/releaseadmission/README.zh-CN.md#автоматическое-закрытие-допуска-retain)

<a id="039-финализатор-для-зарегистрированного-uid"></a>

### 039. 终结器 用于登记的UID

在Retain v2剖面图中，操作员先进入物理集群，UID，域，命名空间，名称和API组进入`pipeline_admission.secureworkload_lifecycles`。 该插入与036的首个取号序列化。 对于一个已签名的`aprime/deployment-template-bytes/v1`配置文件，SHA-256用于精确的UTF-8字节的`spec.deploymentTemplate`字符串，包括行译。 对于在Go JSON 代表符中标注全部`spec`的配置文件，操作员在注册UID时在`full_spec_profile`中指定其确切名称。 网关从不可改变的发布上下文比较名称，并验证一个选定的指纹。 如果出现不匹配，则选择`blocked`阶段。 计划一经建立，运营商便通过038登记系统将单独的LOGIN及其OID与计划及API组联系起来，并发行`pipeline_secureworkload_finalizer`组。

`pipeline_api.manage_secureworkload_finalizer`网关使用注册主数据库和操作状态。 在`pinning`阶段，可提出新的尝试。 备份和第一个发送标记需要用名为GET的控制键在原UID后固定的`pinned`。 拆除后，对原计划的准入即为关闭。 现有预算储备，装运准备，未拆卸的尝试和主动或隔离锚地，需要其所有人另行决定。 在安全的Retain中，主数据库保留了`releasing`阶段的原因和时间。 下一个没有原UID键的GET确认了`released`。 阶段和时间可以从当地经验中与初级快照比较。 [脚本和团队](../../conformance/releaseadmission/README.zh-CN.md#финализатор-retain-v2)

<a id="040-retain-phase-version"></a>

### 040. Retain 阶段版本

控制器在 GET 指定对象之前，从主库读取已登记计划的阶段版本。主库在锁内比较版本。阶段变化时，`retry` 回执携带观察版本和当前版本，控制器在下一轮重新读取主库和 API。每轮最多 45 秒，至多提交一次决策与一次条件 PATCH。应用迁移 040 后，以当前构建启动两个副本。

应用迁移 040 后，以当前构建启动两个副本。旧进程无法提交缺少阶段版本的观察。如果迁移前记录为 `released`，但仍观察到同一正在删除的 UID 持有终结器，且原有关闭记录和工作状态满足要求，主库可重新开启移除步骤。首次凭据保留。`blocked` 计划仍需由负责人处理。 [迁移](040_secureworkload_lifecycle_version.sql)

<a id="041-secureworkload-plan"></a>

### 041. 准备 SecureWorkload 计划

使用独立的 LOGIN，登记用途为 `planner`，授予角色 `pipeline_secureworkload_planner`，调用 `pipeline_api.prepare_secureworkload_plan`。准入前返回 `Pending`。函数锁定当前修订版本并核对 CR 绑定、信封摘要和数据库中的当前策略。使用同一 PlanID 重放将返回同一活跃操作的 ID。冲突会中止事务。此角色无权添加资源或封存计划。[迁移](041_secureworkload_plan.sql) · [俄文操作指南](../../cmd/aprime-secureworkload-intake/OPERATIONS.md#plan)
