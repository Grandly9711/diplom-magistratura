# OperationStore恢复后开启Dispatch管理局新时代。

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-RECOVERY-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-RECOVERY-2026-11-11.en.md) · **简体中文**

</details>

<a id="открытие-новой-эпохи-dispatch-authority-после-восстановления-operationstore"></a>

对`3cf82b61cf520f7b53c21ea79ac1db56c12bb0b4`的审计。 执行、核查和自我审查由一名开发者进行。

`002_live_proxy_enrollment.sql`迁移在时代开始时验证注册的PostgreSQL LOGIN可供进入，保留OID，进入代理角色，没有所有者特权。 撤销访问和对账确认由运营商在摘要回收日志中记录。

<a id="проверка-в-docker"></a>

## Docker测试

- 备份在第一次请求前从原来的OperationStore中移除。 创建已接收的HTTP 201。 独立的mTLS GET确认了UID Deployment，一个外部杂志保留了1时代的1号码。
- 运营商关闭了范围，撤销了之前的政策负责人，并完成了原OperationStore和Dispatch管理局的开放式PostgreSQL会话。 与旧权力的新联系被拒绝。 在Kubernetes RoleBinding被移除后，旧证书在新连接和之前打开的TLS会话中收到了HTTP 403。
- 在`pg_restore`之后，在恢复的数据库中找不到旧的标记。 外部用途被保留。 翻新后的基地接受了新的LOGIN范围证书，并拒绝了上一份证书。 在检查了原来的UID之后，操作员移除了测试的Deployment。
- 使用`NOLOGIN`的新代理机的记录使得范围关闭。 在激活了单独的LOGIN，检查了它的mTLS路由，并失败了以前的LOGIN之后，运营商迎来了2时代。 principal/request_id的独特性使得一个旧请求的重新登记一直受阻。
- 新的请求从恢复的数据库中获得了批准、接纳和Guard。 Kubernetes从新的代理机中取下一个Create，并发行了新的UID。 外部杂志增加了使用号2，并保持1时代记录不变。

6次最后检查都通过，测试环境已清除。 在处理策略头输出和关闭TLS客户端时，两个中间运行在跑步错误时停止。 原因和状况在摘要中保留。

13源门检查完成。 711输入值通过Git经审计的修订进行核实。 Go 记录的竞争 2427 PASS 测试事件无 FAIL 绕行时 166 包裹。

<a id="рабочий-контур"></a>

## 工作线路

迁移是在单独的测试环境上实施的。 在工作线路中，通过读取进行调节。 楼层保留了3序列，源头仍保留在5修订版上。 散列和inode 检查点匹配。 6个运输集装箱仍然有其识别资料和发射时间。 Creative的工作进程保留了1时代和之前的UID可用的Deployment。

测试环境覆盖一个PostgreSQL主机内逻辑恢复后打开的操作员。 Kubernetes对账由单独的Overtion证书进行，并由API审计记录。 物理切换初级并恢复Dispatch管理局本身需要单独的资质。

[假设情况测试环境](../../../../conformance/dispatchrecovery/check.py) · [报告Docker](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/docker-report.json) · [平面和检查点调节](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/working-floor-checkpoint.json) · [视察摘要](../../../../handoff/DISPATCH-RECOVERY-2026-11-11-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.md)
