# 执行器策略与会话

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

验证方重新核对签名策略与独立登记的会话，端点身份及可信密钥由运维方给出。

**如何解读结果**

版本、路由或权限变化时，须在写入前停止旧命令。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [checkpoint_linux.go · OpenCheckpoint](../../internal/aprime/adapters/executorpolicyfile/checkpoint_linux.go#L27)

检查或样例 · [check.py · main](check.py#L126)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/executorpolicy/check.py --help
```

<a id="record"></a>

<a id="signed-executor-policy-and-captured-session"></a>

## 已签署执行人政策和抓取会议

此作者拥有的切片执行单用户使用的外部政策源 Create PEP。 General/independent的审计仍然推迟。 它不添加SQL迁移，也不改变admission/Guard内核或结果规则。 [执行情况简介](../../docs/wiki/records/handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.zh-CN.md)声明了信任和新鲜度的限制。

`go build ./cmd/aprime-executor` 构建严格的单命令入口：

```sh
aprime-executor /explicit/bootstrap.json /explicit/retained-request.json
```

Bootstrap and request是`internal/aprime/bootstrap/executor/run.go`定义的单独的封闭式JSON计划。 Bootstrap 标注了政策权威，政策路径，独立的检查点目录，会话参考，Kubernetes 服务端点和明确的Kubernetes/PostgreSQL mTLS材料。 请求只持有预期值，Base64 模板和 MarkerVersion。 服务端点，密钥和证书路径从不来自请求或PostgreSQL。 未知，重复，别名，无效或畸形的字段在能力之前拒绝。 JSON接受不是授权。

专门政策根基表明 DSSE 装有有效载荷类型的信封 `application/vnd.aprime.executor-policy.v1+json`。 它的闭塞文档计划在`internal/aprime/adapters/executorpolicyfile/source.go`中：准确的指令，车体散列，政策授权和实际的公钥，捕获的session/CA/name，修订和有效性窗口不超过120秒。 根与释放和文物钥匙不同； DSSE keyid 只是一个提示。 生产来源在每次检查时，包括在TLS之后，核查实际的签名和重新装入。 强制的release/artifact验证，加入SQL消耗，不透明的单用途发送能力仍然在路径中。

提供检查点明确作为运行时间的UID：一个0700目录，包含0600常规的`lock`和`head.json`文件。 头是单独信任的初始`{"PolicyID":"…","Revision":1,"Digest":"sha256:…"}`；它的摘要 哈希值是精确解码的签名有效载荷字节。 Deployment供应了这个最初信任的楼层。 运行时从不创建缺失状态，选择自己的初始修订或重新设置地板。 将此目录保存在 request/policy 出版商的可写挂载之外，并保留到整个进程重新启动中。 认证后，及时进行更高修改后，才会发布政策，甚至会在 撤销 或命令不匹配。 相同的修改，不同的字节和较低的修改拒绝。 Linux群，file/directory fsync和原子取代序列化接受；非Linux 检查点构造失败关闭。

TLS材料被装入一次密封的手柄。 源 元数据 和运输即使路径旋转，也会使用相同的捕获字节。 每一个返回的运输配置被解开； chain/name/time/SPKI 检查仍然在真实的TLS进行。 会话ID，集群身份，资格和初始层仍然是上游可信赖的断言；这不是enrollment/qualification服务。

程序会因错误而释放 stdout。 退出0是指可提供元数据运输，包括HTTP 403/409。 UseCommitted = 虚构的消耗表示没有得到确认；它从未证明未使用状态。 这里没有任何内容重复请求、采用现有的Deployment或作出结果裁决。

拥有的普通Debian Docker配置文件的Run带有缓存的`golang:latest`和`postgres:latest`图像(实际图像ID被记录)。 不使用高山：

```sh
python3 -I -B conformance/executorpolicy/check.py --output /new/evidence/loopback
python3 -I -B conformance/executorpolicy/check.py --output /new/evidence/kind \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/executorpolicy/mutate.py --output /new/evidence/mutations
```

每项产出都必须缺席。 检查跑车规定拥有内部网络和一次性PG/kind，将权威私钥从运行时间挂载中分离出来，挂载bootstrap/request 只读和检查点可写，并验证清理。 它保存公共胶囊、检查站、处理结果和SQL记录誊本。 循环回放配置文件可以证明后-TLS 撤销和单独的进程回滚拒绝。 类型配置重复了实际创建的201/409/RBAC 403，复制品=0，没有Pods。 突变跑者在没有网络的情况下改变孤立的复制件，要求预期的Go测试的断言失败；2。 build/setup 错误不计数。

源头是一个离线短篇租约：屏蔽一个未见的新修订可以保留一个旧的签名政策直到到期。 它不提供即时在线的撤销，可信赖的拥有者文件系统恢复栅栏，权威enrollment/root旋转，OCI/JCS出处，Witness匹配或FW03/FW04结果完成。
