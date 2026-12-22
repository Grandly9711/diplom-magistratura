# OperationStore 恢复期间创建保护

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-RESTORE-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-RESTORE-2026-11-11.en.md) · **简体中文**

</details>

<a id="защита-create-при-восстановлении-operationstore"></a>

对**ec4d6a6b28a8bba2d7f80dbeb3ea4b9a5199f99f**的审计。 一个开发者对执行情况和证据进行了自我审查。

<a id="отправка"></a>

## 送来。

aprime-dispatch-proxy/v1配置文件执行 v2 执行器检查，确认本地消费，并与 Kubernetes 建立 TLS 会话。 在发送之前，它会捕捉到一个单独的PostgreSQL中的单个分辨率，并带有自己的存储，TLS和LOGIN。 一旦COMMIT被确认，代理机构会重新验证当前权威，然后只转发请求。 不确定的COMMIT结果阻止了这一尝试的发送。

外部注册将授权请求链接到一个精确的命令。 principal/request_id在相同范围的所有时代中都是独一无二的。 更改符号，WorkID，或时代不会为同一请求给出第二个解析。 外部历史在OperationStore恢复后存活下来，可供操作者使用独立的Witness进行验证。

<a id="docker-стенд"></a>

## Docker-测试环境

- 首个Create收到HTTP201。 重新启动进程并在源码上重复同样的请求被本地消费拒绝。
- PostgreSQL逻辑备份在标记固定后和消耗前被移除。 在pg_restore之后，同一标记再次通过当地消费。 外面的杂志说不行。 Kubernetes在恢复前后完全看到了一个Create，而GET则将HTTP 404返回到远程原始对象的原址。
- 试图针对同一请求发出第二次WorkID的尝试被一个独特的限制所拒绝。 HTTP 201和新的UID收到了单独的授权请求。
- 关闭将时代提升为2，并保留了两个外在分辨率。 开业时没有新的LOGIN被拒绝。 删除RoleBinding后，前一个mTLS账户在干线运行Create上收到了HTTP 403。
- 最终7次发射和测试环境清理检查全部通过。 中间发射保留了重播屏蔽的证明，最后在RBAC验证中以调用错误告终。 他的报告和标本都包含在包里。

在没有网络的Docker上，通过13源门检查。 哈希值 705输入与Git被审计对象进行核查。 Go赛程结束为166包赛，赛事有2427PASS赛事，没有FAIL赛事。 在源门内进行了历史完整性检查。 完整的初始历史审计在一揽子审计中具有单独的地位。

<a id="рабочий-контур-и-границы"></a>

## 工作线路和边界

工作底数和工作底数比较 检查点 与 快照 工作前确认 3 序列，初始修订 5 和 SHA-256 检查点 1dea8a47b337bfaffc64ed8e21f912832680cc632bd53fc0b98d7934aa8c11fe。 Inode 检查点，保存文件的校验和与OID的工作角色匹配。 6个集装箱工作，没有不完整的旋转记录。 检查工作电路是通过读取完成的。

对通过明确启用的配置文件接受的Creats，保护是有效的。 工作电路继续提供可信赖的状态。 一个代理部署需要单独的权限存储器和撤销直接创建保护范围内的权力。 过渡现有范围需要核对以前发送的行动。 新时代的开启仍然是操作程序，撤销路线固定，Witness对齐。 恢复外部权威本身、实际主要切换和全面重新开放程序需要不同的资格。

[设置保护配置文件](../../../../sql/dispatchfence/README.zh-CN.md) · [报告Docker](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/docker-report.json) · [审计 Kubernetes](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/kubernetes-audit.json) · [平面和检查点调节](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/floor-checkpoint.json) · [摘要和宣言](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.md)
