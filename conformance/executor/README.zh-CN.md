# 执行一次 Create

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

执行器将预期命令与保存的尝试核对，重新验证策略，在写入前提交许可使用记录，然后才授权传输层调用一次 API。

**如何解读结果**

分别统计已提交的许可使用、传输调用与 Kubernetes 响应。判断镜像是否运行还需见证。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [service.go · Claim](../../internal/aprime/application/executor/service.go#L160)

检查或样例 · [check.py · main](check.py#L271)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/executor
```

<a id="record"></a>

<a id="executor-pep-first-create-slice"></a>

## 执行器 PEP：首先创建切片

`application/executor`，`executorpolicy`，`executorcodec`，`executorstore`和`kubemutate`的开发者兼容性。 这是一位作者的自我审查；独立审查和一般审计由所有者推迟进行。

这个跑者描述了孤立的001 + 003配置。 随后的明文[运行 TORE 015桥](../executorjoin/README.zh-CN.md)将真正被承认的准备和attempt/contact预算与相同的PEP联系起来。 `executorstore`也暴露了它的可选的确认的认可标记API；它不被这个孤立的跑者使用，也不允许发送。

假规则为：**在TLS之后再次检查现有权威之后，一个新确认的一次消费COMMIT可能达到一个准确的Deployment POST。** Replay，复制能力，不确定的COMMIT，stale 权威，无效的签名或无支持的突变都决不能获得另一个物理调用。

<a id="composition-and-authority"></a>

### 组成和权力

- 纯服务保留独立的完整摄入语境和命令。 它将它们与不可改变的准备装订比较，检查当前的gate/roster/incarnation/worker/epoch，Guard decision，租约和会话到期，然后在消费交易中要求强制进行真正的检查。
- `executorpolicy`在保存的精确字节和现有的发布"预期"剖面图上验证真实的释放DSSE，然后是**单独** Ed25519签名的文物许可。 密钥，purpose/status/window/epoch，剖面资格和捕获的会话，在每个检查时来自`Source.Current`。 没有DB `valid`旗或缓存的 Guard 允许给予许可。 来源必须是经独立认证的现地方当局；其生产装载机仍然开放。
- 定制文物上游约束一个SHA-256主题，域，发行者，密钥，政策版本，划时代，部署动作和失效。 它不主张OCI出处、登记身份或透明度。
- `aprime/deployment-template-bytes/v1`绑定了**完全精确的 Deployment JSON 字节**的SHA-256。 这是一个狭义的实验室简介，而不是提议的SecureWorkload/JCS投影。 闭合的编码器只接受apps/v1 Deployment，精确的name/namespace/owner注释，匹配标签，可选的非负式复制品，以及一个命名的容器，其图像不可变的摘要。 模糊的JSON，化名，无效，额外字段和不支持的 pock 选项拒绝。 它从来不会将保留的尸体重新序列化。
- `executorstore`使用一个显式的初级mTLS连接和READ COMMITTED交易，在parent/claim锁下进行检查，只为确认的新鲜消耗返回成功。 `003_executor_pep.sql`延伸**孤立的发送门 001**，使得001/002和操作Tore 001 – 014不变。 新的操作员只使用OID和不可变的制备针最初是空的。 SQL不能检查DSSE；执行器角色和信任的Go进程仍然是信任边界的一部分。
- 消费后，服务会重新检查。 其不透明命令没有公共构建器；副本共享一个Claim。 运输认证专用的MutateOwned证书，CA/name/SPKI和明文的IP 服务端点，在TLS之后再次重新检查，然后发送一个固定的POST。 代理，HTTP/2，重定向，连接再利用，自动重试和倒置被禁用或拒绝。 无法通过命令提供替换路径，机体，目标，证书或配置。

`Result.UseCommitted=false`表示**未经证实**，永远不能证明一个未使用的标记。 丢失的COMMIT回复会让使用被承诺和虚假。 任何经证实的消费即使在TLS拒绝、HTTP409拒绝或失去反应时仍会继续消费。 HTTP response/status/body 摘要是运输元数据，不是部署判决，ResourceBinding，NO_EFFECT的证明，或允许resend/release持有。 上次检查后晚期撤销在Kubernetes服务器上不设栅栏。

<a id="run"></a>

### Run

跑者只接受其拥有的DB和回转API。 它从不使用kubeconfig或外部的DB URL。 需要缓存普通的Debian Docker图像；没有拉和高山。 `/tmp/aprime-pg-modcache`必须包含准确的`go.mod` / `go.sum`模块。 Build使用无网络。 图像标记在运行时间前解决到ID；每个新输出目录必须缺失。

```sh
env GOTOOLCHAIN=local GOPROXY=off GOSUMDB=off \
  GOMODCACHE=/tmp/aprime-pg-modcache GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -count=1 ./conformance/executor \
  ./internal/aprime/application/executor ./internal/aprime/adapters/executorcodec
python3 -I -B conformance/executor/check.py --output /tmp/pep-new-evidence
python3 -I -B conformance/executor/mutate.py --output /tmp/pep-new-mutants
```

`runtime_test.go`编译实际密码，严格编码和回转mTLS HTTP，带有**假分类账**。 `check.py`在Docker中构建了一个Go进程，并用**真实的PostgreSQL 18**，一个真实的用途分类账，OpenSSL - 生成的签名和一个拥有的Python mTLS HTTP 测试夹具运行。 Go运行时间为非root，只读，没有签名键，并且只使用主机联网用于明确拥有的回路端。 API的测试夹具为**不为Kubernetes**。 公共证据包含requests/policies/public密钥和SQL/process 回执；临时signing/client 私钥被销毁。 PG断层代理公司拥有测试PKI，并放弃了真正的后端COMMIT完成；这是一个断层测试夹具，而不是敌对的-MITM实验。

直播套房检查 准确POST/no重播 糟糕发布签名 外国指令 文物目的 卫视拒绝 错误的TLS pin，重定向 AlreadyExists 丢失HTTP响应 后TLS 撤销，stale gate/lease/worker/OID 丢失COMMIT响应 承诺use/no HTTP/no重播。 突变跑者只更改临时源副本；compile/setup错误从来不算作检测。

<a id="open-product-work"></a>

### Open产品工作

本闸机配置中的Preparation/claims/reservations/qualification是特权合成的测试夹具。 其真正的生产商，完整的budget/hold核算和从释放-允许操作中连接的桥架001 – 014不是通过这个切片实现的。 生成的本地政策文件是运营商的断言，而不是一个签名的信托捆绑加载器，注册或一个可信赖的Controller摄入管道。 开发者工艺刻意没有生产CLI集成。

拥有 SSA 更新和通过失败，待核实 Witness/binding 和 FW-03/FW-04. Tor 简介，实际 Kubernetes mutation/RBAC/SSA，独立的成果分类和生产部署仍然开放。 现有的证人收集限制没有改变。 通过这间套房并不能关闭所有的K4/K12门。
