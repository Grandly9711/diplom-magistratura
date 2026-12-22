# 带版本的 Pod 证据选择

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

选择器将合格观测与尝试及选择版本绑定。后续阶段可按已存引用重读精确证据。

**如何解读结果**

应核对 qualified_present_pod/v1 证据类型和最新选择记录。尝试终结是独立步骤。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Details](../../internal/aprime/application/podselection/service.go#L113)

检查或样例 · [check.py · main](check.py#L207)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/podselection/check.py --help
```

<a id="record"></a>

<a id="qualified-present-pod-proof-selection"></a>

## 合格当前 - Pod 证明选择

此元数据 - 只遵循已签名的Pod观测024。 它引入了证明类型`qualified_present_pod/v1`，一种单独的选择器能力，不可改变的记录和每Attempt选择的head/version in 025。 它无法实现一个终端状态，ResourceBinding，结果上游，KMS，CI成功或重试该操作。 旧的v1/absence证据，迁移源和冻结的签名格式没有改变。

保留输入是现有的显式`podobservation.Expected`；请求只提供稳定的SelectionID和独立的Attempt /Operation/ current-fence/selection版本的针头。 不从候选数据库数据构建可信任的工作、根或头针。 数据库只装入最新解答的已注册的Pod回合。 以后的轮子会堵住所有旧证据

Prepare验证实际的DSSE字节，准确的body/default投影，key/epoch，receipt/challenge年龄，精确的主动独立头部和实际资格。 仅 `fields_match` 具有历史影响的 `unknown` 可选择。 新的`podobservation.Service.Assess`与Inspect共享这些规则；单是供应的快照并不能确定SQL流性。 交易分类账拥有这一责任。 外部当局经核实的检查时间也必须在协调员租约之前；一个呆滞的快照乘数戳不能放弃。

不透明的建议书冻结了准确的payload/envelope 哈希值，work/target，Deployment /ReplicaSet/Pod UIDs，node/image，Witness key/bundle/epoch以及独立的head/qualification引用。 截止日期是最早的挑战，回执年龄，密钥，资格或协调员租约绑定。 记录打开新的初级READ COMMITTED交易并重新装入被允许的家长，NO KEY UPDATE Attempt，当前request/trust/store/fence上下文。 它重复这些锁下的实际核查，需要相同的绑定和所有的CAS针。 事件和头部推进在解剖上进行。 Failed/uncertain COMMIT 的产量为 回执；呼叫器由稳定的ID 恢复，无需盲目重新提交或退款。

`pipeline_pod_selector`是一种明显的附加能力。 实际的LOGIN还必须有024个Controller会员和目前的LOGIN/OID/purpose/scope 注册。 现有的只读 Controller /Witness角色没有获得选拔补助金。 运行时间只有EXECUTE； SQL验证references/versions/freshness，而不是加密。 选取者证书可以通过其API来表示元数据；存储的断言不是独立信任的结果或使用能力。

```sh
aprime-pod-select <config.json> <retained.json> <request.json>
aprime-pod-selection-read <config.json> <selection-uuid>
```

现有的严格的Controller - 只提供Pod配置格式，提供明确的主和单独的头证书。 Kube/signing 字段被拒绝。 记录使用另一个主连接，因此实际的authority/time 读取不尝试将交易嵌入到记录交易中。 历史检索只使用范围初选能力和实际TLS/store检查。 它在证据expiry/head/key 撤销之后刻意工作，并标注其产出的历史；它没有执行crypto/currentness批准。 缺失的搜索无法证明飞行中写入不会被执行。

独立头目被重新检查，但是没有原子交易跨越两个PostgreSQL当局。 选择是历史上的元数据，作为核查，从不对后来的head/qualification变化进行租约。 未来的终端/freeze/sign消费者必须再次解决准确的选择和当前头部，在自己的使用站点验证字节并保留CI/plan上下文，并应用一个明确的版本的判决配置。 目前v1结果没有接受此证明。

单位测试使用真实的DSSE /qualification 与内存存储器和公用测试夹具；它们不证明PostgreSQL/TLS/Kubernetes. 现场选择输入创建自有缓存的Docker/kind/Cilium/PG位，使用单独的流程挂载，实际签名的Pod响应，SQL 上游removal/restoration，暂停的只符合性建议，服务器可观察的队列发行器锁，延迟写入回滚以及实际被扣留的COMMIT完成。 测试夹具 暂停仅存在于`fixture/main.go` 中。

```sh
python3 -I -B conformance/podselection/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.107.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podselection/mutate.py --output <new-controls>
```

清理整顿和源头不变检查是强制性的。 命名的语义控制需要GREEN → 预期的RED → 恢复的GREEN；这些具体的检测并不证明是详尽无遗的覆盖或独立的接受。 没有涉及用户集群，高山，下载，真实的KMS或更广泛的生产资格。
