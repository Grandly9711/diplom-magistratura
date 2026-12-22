# 签发禁用事件

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

发布方读取 SecurityOperator 事件并核对数据流用途，将签名状态与事件绑定供登记的读取方访问。

**如何解读结果**

源端发布与客户端采纳撤销分别记录时间。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [service.go · New](../../internal/aprime/application/truststatepublish/service.go#L121)

检查或样例 · [check.py · main](check.py#L212)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -buildvcs=false -count=1 ./conformance/truststatepublish
```

<a id="record"></a>

<a id="securityoperator-event--signed-trust-state-publication"></a>

## SecurityOperator事件 – 已签名的信托国家出版物

这是v1离线KeyState配置的一发**仅拒绝**发布机。 022在解剖学上捕捉到实际的录入结果撤销或Witness suspect/revoke事件。 它需要001 – 021和自有的quiescent迁移安装。 历史migrations/evidence不变。 活动注册，恢复，定期刷新，根旋转和网络分布是单独的协议。

`aprime-trust-state-publish <publisher-config.json>`用确认的COMMIT冻结了精确的规范有效载荷字节，为此标注了明确的操作员Ed25519根文件，在验收时实际验证signature/current事件，然后在目前的源锁下安装一个公共捆绑。 故障退出1 带有空 stdout；使用退出2。 成功退出0**仅用于交付**，从未成功部署CI。 没有隐含的重试、认证发现或守护进程。 发包箱是自动的；操作员为已知的流源引用出版商。

root的PKCS8私人文件必须是正则的，属于过程的UID，0600，没有叶的symlinks/hard链接。 这是可信任的操作员文件保管，**不为根 KMS/HSM 保护**。 只有这个单独的出版商才能收到该文件和一个针对特定目的的出版商DB mTLS证书。 现有的Controller，Witness，结果的KMS标志以及公共消费者配置都不接收。

<a id="operator-provisioning"></a>

### 运算器提供

外部运行时间，使用明确的公用标针和先前签署的有效KeyState加其最初签署的authority/Witness代表团。 基线为历史注册；过期未刷新。 当前的事件状态被固定为30秒，必须符合外部根有效性。

作为迁移所有者，在`trust_state_streams`中插入一行，精确的基线为JSON，snapshot/scope/purpose/key/bundle/root 披针，基线为epoch/revision和(仅结果)权威为ID。 在基准修订时插入其`trust_state_heads`行，与`blocked=FALSE`。 为该流将实际出版商LOGIN及其目前的`pg_roles.oid`输入`trust_state_publishers`，只授予`pipeline_trust_state_publisher`组。 这些定义仅是附件；运行时间不能录入或重设它们。 重造的LOGIN与不同的OID被拒绝。

对于已注册的Witness密钥，在`witness_state_operators`中额外注册其实际撤销器LOGIN/OID/key，同时加入现有的`pipeline_incident_responder`组。 调用者提供的`actor_ref`被忽略，因为authorization/provenance.结果取消者保留了020的独立LOGIN/OID/scope 注册和组。

预先提供一个可信任的0700输出目录，其中包含常规的0600 `lock`和`head.json`，由出版商UID拥有。 初始头是公共的JSON对象：

```json
{"State": "<complete decoded baseline KeyState object>",
 "Anchor": "<external StateAnchor object, without RootPublicKey>",
 "Envelope": "<standard-base64 exact baseline DSSE envelope>"}
```

上面的字符串是**对象** 的占位符，而不是一个可运行的例子。 头部revision/stream身份是值得信赖的初始层。 缺少状态从不自动初始化。 路径祖先和filesystem/owner是值得信赖的； 整个目录的回滚没有设置栅栏。 完整的计划是`application/truststatepublish`中的`Publication`；活的测试夹具提供的实际对象。

严格的配置方案是 `bootstrap/truststatepublish.Config`：`Anchor`，`AuthorityID` (空为：Witness)，`RootPublicKey`，`RootPrivateKey`，`BaselineFile`，`DelegationFile`，`OutputDirectory`，并明确 `Database` address/port/name/user/TLS. 公共基线 摘要 和 根键 摘要 是外部的针。 `Database.TLS`跟随现有的CA/client certificate/key，服务器名称和叶子 SPKI pin profile。 PG 环境变量被拒绝。 现场电带包含一个完全自有的供货例子；它从不输出私钥。

<a id="delivery-and-consumer-boundary"></a>

### 交货和消费边界

文件包含`State`，`Anchor`，基数64 `Envelope`，`PayloadDigest`，以及数据库封装的`Source`。 只有 v1 KeyState 才有 root 符号。 源头位于该有效载荷之外，是**不是离线加密事件证明**。 安装使用羊群，文件fsync，原子重命名和目录fsync。 同样的修订需要相同的整包； epoch/revision 回滚，流变和等修正叉拒绝。 Replay 无法扩展事件有效性。

一个新的源事件使得旧的SQL出版物无法通过目前的网关。 不支持的 bundle/authority 旋转块发布。 被翻转的Witness地位不能通过它的遗留API削弱为suspected/active。 Witness撤销保留其遗留的时代；其快照修订进步。

消费者必须独立采用新Anchor的封装摘要和最小epoch/revision，解码封装到其StateFile中，并保留其先前信任的公用根。 SQL接受单是验证没有签名：一个失密的出版商DB证书可以毒死一行不可改变(可用性)，但真正的出版商在文件交付前会检查密码。 旧的分布式活性字节带旧的针头可能一直可用到旧的过期。 即时全球撤销，远程出版物和消费者的持久性检查点不是由这个片段提供的。

<a id="focused-qualification"></a>

### 重点资格

```sh
go test -buildvcs=false -count=1 ./conformance/truststatepublish
python3 -I -B conformance/truststatepublish/mutate.py --output <new-directory>
python3 -I -B conformance/truststatepublish/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

直播简介拥有并清理了可支配的Docker PostgreSQL，类型和UBI OpenBao资源。 它在撤销前产生一个实际的KMS结果，使用单独的purpose-root/publisher挂载，驱动实际的SecurityOperator SQL事件，与OpenSSL独立检查根签名，使用已禁用的网络消耗公共输入。 初始活动快照是操作员测试夹具。 它检查source/outbox 回滚 延迟接收失败，实际被封存的事件交付，Stale 准备的签名，所有三个实际的COMMIT 回复损失，SQL-accepted 糟糕的签名拒绝，role/OID 分离，非RC 拒绝(实际有SQL 语义删除并恢复正检查)，旋转封存和实际的30-second 过期。 它不执行general/independent审计或声称工作量rollout/image执行；复制品为零，自有测试不需要工作量Pods。

单位故障模型与实际PG交易分别标注。 突变控制需要命名语义RED，基线PASS并恢复PASS；设置或编译失败从不计数。 Fsync成功被执行，但突然的process/host崩溃和注入的fsync/rename失败没有被这个配置描述文件所限定。
