# 一次性派发许可

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

代理发送 HTTP Create 前，在独立数据库确认一次性许可。该记录在 OperationStore 恢复后仍可标识原操作。

**如何解读结果**

许可消费和 Kubernetes 实际效果需分别观测。结果不明时应核对保留的记录。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [001_dispatch_fence.sql · dispatch_fence_core.immutable](001_dispatch_fence.sql#L87)

检查或样例 · [002_live_proxy_enrollment.sql · dispatch_fence_core.open_scope](002_live_proxy_enrollment.sql#L5)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该测试使用样例存储核对执行器的五种决定。要验证独立主库中的 SQL，请按原始协议测试。

```sh
go test -count=1 -v -run '^TestProtectedDispatchConfirmsIndependentBurn$' ./internal/aprime/application/executor
```

<a id="record"></a>

<a id="независимая-защита-отправки"></a>

## 运输的独立保护

`aprime-dispatch-proxy`服务于`aprime-dispatch-proxy/v1`配置。 它在创建前使用已有的v2检查，并在写入HTTP前在单独的PostgreSQL中确认一个单解。 记录正在OperationStore恢复中。

<a id="развёртывание"></a>

### 部署

1. 将`001_dispatch_fence.sql`和`002_live_proxy_enrollment.sql`应用到一个单独的PostgreSQL主机上，并配有自己的PGDATA，TLS，备份，以及操作员。 对于第一次迁移的安装，足够使用第二次。 `aprime_dispatch_fence_proxy`角色只有`burn`的调用。 进入范围管理属于外部存储操作员。
2. 操作者登记`scopes`的常数为`authority_id`，`lineage_id`，`scope_id`，预期为`store_id`和`domain_id`。 `scope_id`与受保护溪流的CoordinationID重合。 登记时范围关闭。 `principals`指定一个单独的LOGIN，其中OID与`pg_roles`并列，以及当前恢复时代。
3. 从独立接受的请求中，您将获得`aprime-dispatch-proxy describe-work request.json`团队的注册域。 操作员在当前时代对照授权的释放检查数据并登记`work`。 principal/request_id对在所有时代的恒定范围内是独一无二的。 CommandDigest锁定了原机体的准确指令字段和摘要。 在信任的配置中设置单独的 WorkID。
4. 运营商通过使用摘要确认，调用`dispatch_fence_core.open_scope`确认路径限制和历史调节。 只有代理容器才收到受保护范围的MutateOwned证书。 前直接客户正在取消创建和关闭通往这个API的通道的权利。 Kubernetes绝缘和代理启动权包含在轮廓设置中。

代理配置包含`Version`，`Executor`配置为完全可信任的执行器v2配置，`Fence`配置为独立的PostgreSQL mTLS连接，而`Work`配置为字段`AuthorityID`，`LineageID`，`ScopeID`，`WorkID`，`Epoch`。 运行

```sh
aprime-dispatch-proxy run trusted-proxy.json retained-request.json
```

已签名的v2胶囊字节保留了它们的语义学。 在这一概况中，需要核查这些清单以及外部登记和新确认的COMMIT。 COMMIT未证实的连接错误，旧时代，重复的Work 都未能到达POST。 发送后失去反应需要独立的核查。

<a id="восстановление"></a>

### 恢复

操作员通过`dispatch_fence_core.close_scope`关闭范围。 时代日益壮大，许可证的历史得以保存。 开通前，运营商关闭之前的线路，取消原代理机的权力，完成旧的连接，用Witness检查未知结果。 新时代记录的发现检查表明，一个有效的无特权PostgreSQL LOGIN拥有相同的OID和成员作为代名词。 操作员传送摘要确认的栅栏检查和调节。 新工作得到独立的批准和登记。 旧作品和`uses`记录的密钥被保存。

恢复电路只使用Create的安全代理。 常规的v2执行器仍然可供其原始配置。 新的`aprime-dispatch-proxy/v2` profile和独立的主播PostgreSQL被用于在回滚日记中屏蔽Create。 更改站点时检查栅栏需要单独的资质。 [设置杂志主播](../dispatchanchor/README.zh-CN.md)

[工作 Docker - 电路](../../scripts/docker-delivery/WORK-LOCAL.zh-CN.md#защищённый-create-через-proxy) · [核查防范措施的终止](../../conformance/dispatchrestore/check.py) · [测试新时代的开启](../../conformance/dispatchrecovery/check.py)
