# 范围读取权限：SQL原型

<details>
<summary>其他语言</summary>

[Русский](AUTHORITY.md) · [English](AUTHORITY.en.md) · **简体中文**

</details>

<a id="scoped-read-authority-sql-прототип"></a>

原型为**PostgreSQL上的TESTED 18.6：** 生型为JSON 生型为API 生型为`read_api.inspect_effect`，生型为**运行3：21 GREEN，26/26变种，一个前-RED**。 它是一个独立的可执行原型，在符合性上，没有Go适配器和生产迁移。

```sh
python3 -I -B conformance/finalizationstore/postgresql/authority.py --output /tmp/aprime-scoped-read-new
python3 -I -B scripts/check-historical-evidence.py --original-audit SCOPED-READ-AUTHORITY
```

Python 3，Docker 和来自check.py的绑定图像必须事先设置。 输出是一个新的目录。 Runner不接受外部的服务端点，不下载图像，只创建其容器，没有/ports/host挂载的网络，并从卷中移除。 历史的schemas/runners s 不改变或加载。

拥有者 – NOLOGIN，运行时间有没有core/security的EXECUTE DML/SELECT. SECURITY DEFINER检查原`SESSION_USER` – LOGIN OID → 工作进程，**单独** domain/placement/scope 赠款和定义者内部的当前holder/epoch. CURRENT_USER是该功能的拥有者。 测试了两个LOGIN s，同样的WorkerID和不同的赠款，以及一个普通的DROP/CREATE名称与新的OID。

完整的密钥包括商店UUID/schema/canonicalization，domain/placement/scope，注册母，Operation /Effect/Plan和worker/epoch. PRA03拒绝，没有JSON行。 缺失Effect是一个错误，缺失AttemptID会保存整个日记。 Expiry/closed gate/retired registration/superseded Operation可以不更新读取。 历史完成演员不换新持有者。

配置 API：初级，只读 READ COMMITTED，STABLE 函数和完全合格的关系；不正确的配置 - PRA02。 源不包含屏障：只有测试副本在上下文SELECT之后会慢下来。 pg_blocking_pids 确认等待操作员执行。 正常的读数在前面看到完整，下一个读数在后面。 VOLATILE变种返回杂交环境 v1/history 2。

scope/domain/worker/key故障，多张Attempts/missingID，在两种订单中都进行索赔重置，直接privileges/SET ROLE/session授权，5个FK/unique限制和临时攻击测试。 后者为主人制造了假的principal/grant和SELECT：不合格的变异体确实给别人的JSON，带有SQLSTATE的00000。 正确的函数返回PRA03。 文档 PostgreSQL：[定义者](https://www.postgresql.org/docs/18/sql-createfunction.html)，[会话标识](https://www.postgresql.org/docs/18/sql-set-session-authorization.html)，[快照 波动](https://www.postgresql.org/docs/18/xfunc-volatility.html)。

Go materialization/adapter effect.Replay/FSM Witness proof/check 发布授权，仅限附件编剧，直播enrollment/roster，租约 - 写入时钟，C5 和证明没有执行。 Plan /events/result是原始的特权测试夹具载荷；合成事件无效Go Effect日记。 SQL UUID编码器与不透明的Go引用无关。 托拉斯运输集装箱没有核查各域(RSM-02b)之间重复的TLS/password.实物登记，这仍然是一项开放政策。 完全的RSM/FZ和Go符合性 Run在此不声明为PASS。

[发牌](../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-scoped-read-authority-2026-10-17.md), [自我审查](../../../handoff/ARCHIVE.zh-CN.md#review-implementation-scoped-read-authority-self-2026-10-17.md).
