# 带平台资格验证的执行器

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

v2 执行器使用相互独立的策略信任根和物理平台资格信任根，核对模板、会话和所选路由的有效策略。

**如何解读结果**

应测试其他环境的有效签名声明是否被拒绝。仅同名 Deployment 不足以标识目标。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [main.go](../../cmd/aprime-executor-v2/main.go)

检查或样例 · [check.py · main](check.py#L255)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/executorqualified/check.py --help
```

<a id="record"></a>

<a id="explicit-dual-root-executor-v2-reference-path"></a>

## 明确的双根执行器 v2 参考路径

`aprime-executor-v2 <trusted-config-v2-or-proxy-v3.json> <retained-request.json>` 选择合格的创建路径。 直通路线采用独立的`aprime-executor/v2`靴式。 Tor出口和本土的I2P路线都需要在两个CLI中设置`aprime-dispatch-proxy/v3`靴子及其独立的连续门。 [I2P会话 注册](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md#executor-v2-и-dispatch-proxy-для-i2p). [Tor会话 注册](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md#executor-v2-dispatch-proxy-и-sql). HTTP 201为运输回执 元数据。

新的签名胶囊内容类型：`application/vnd.aprime.executor-policy.v2+json`；文档版本`aprime-executor-policy/v2`。 封闭的本土DTO是`executorpolicyfile.DocumentV2`：根identity/purpose的时代和短时间窗口，一个精确保留了的指令加冻结的BodyDigest，俘获了CA/server名称，没有变化的KeyedPolicy的release/artifact材料，准确的资质ID/revision/有效载荷摘要，独立的资质信封和固定平台key/epoch.的Unknown/null/duplicate/aliased字段拒绝。 原始签名的字节被验证；没有再序列化提供签名预期值。

单独配置的平台root/key和完整的注册不从胶囊或PostgreSQL中选择。 两种签名，明显的信任域密钥，完整的command/body/owner/exact image/session绑定和主时有效性都反复检查。 大门的合格文本是`qualificationID NUL decimalRevision NUL payloadDigest`的版本散列；平等无济于事。 不透明的合格结果保留其控制domain/root/separation出处。

`sql/policyhead/001_current_capsule.sql`属于一个独立的管理主机，与OperationStore storage/CA/credentials.分离。信任的拥有者明确提供身份，注册，初始history/head和LOGIN/OID范围。 运行时间只接收`aprime_policy_head_reader`，准确的`current_head` EXECUTE，没有core-table/publish/enroll/reset能力。 服务器重新检查实际的SESSION_USER/OID/purpose，范围为注册，主机和RC，每读一次。 仅所有者发布锁定旧头，检查修订版AND 摘要，附加下一份修订版，并在原子上更改当前。 它还检查实际业主的呼叫者身份，因此意外EXECUTE赠款不足。

运行时的读者从不把writes/advances当作头。 它读出在每次使用时 检查双根后的新确认头部。 Changed/inactive/unavailable / 未确认状态返回 0。 失踪状态从不招生。 恢复本地的capsule/config不能降低独立保留当前头部。 恢复独立当局本身需要外部围起来的化身，这仍然是明确的操作程序，而不是声称的新恢复协议。

明确的合格运输在TLS前和握手后独立认证其冷冻电线，以及正常的locked/recheck PEP路径。 所有消耗的use/budgets/holds在被拒绝或答复不确定后仍保留；不进行重试、重定向、SSA/adoption、退款或自动重新计划。 当前头客户端certificate/loaded链和实际核实的服务器链，使用每个管理层读取的主时钟进行重新检查，包括在COMMIT 之后。

需要编写Debian Go1.27.3/PostgreSQL18.6 Docker图像。 没有拉力，高山图像，外部的DB或用户集群。 使用新产出：

```sh
python3 -I -B conformance/executorqualified/check.py \
  --output handoff/new-qualified-v2-live
python3 -I -B conformance/executorqualified/mutate.py \
  --output handoff/new-qualified-v2-mutations
```

直播跑者使用实际不变的OperationStore001 – 023 producer/Guard / marker/consume API，分离的Go processes/credentials，两个PostgreSQL例，两个PKI和一个真正的回转mTLS服务器。 它检查精确的one-POST/no重播，完成TLS后的头部撤销，恢复文件重启拒绝，既包括根签名，范围，也包括只读 LOGIN/OID/CAS控制。 SQL scope/CAS移除必须揭露已命名的语义侵犯，恢复必须再次拒绝。 Go 移除控制只运行于复制的源头中，并完全恢复GREEN。

平台注册，资质出版商和API响应是**测试夹具**：HTTP 服务端点不是Kubernetes，namespace/SA/runtime的事实是合成的。 这限定了这种集成路径，而不是实际硬化的Kubernetes发布，物理信任域隔离，自动化生产出版物或独立的Pod /default-aware Witness /outcome消费者。 这些仍然是单独的接收门。 生产推出和root-custody/OperationStore恢复没有启用。 未公布的更改可以被扣在签名的租约过期前(最多120秒)；公布的独立头更改在后续的当前检查时拒绝。 这些检查不会在解剖上撤回已经写给Kubernetes的请求。
