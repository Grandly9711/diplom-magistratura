# 在明确时间进行离线观察-缺失核查

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.ru.md) · [English](ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.en.md) · **简体中文**

</details>

<a id="offline-observed-absence-verification-at-an-explicit-time"></a>

08.11.2026. `7bce8765`之后的执行决定，延长已接受的[证明 ADR](ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)。 Independent/general审计由所有者推迟进行。 这个切片不会改变旧的SQL或冷冻的有效载荷。

独立消费者从公共档案中验证现有的`reconciled_absent` Statement/v1和嵌入式的ObservationWitness证明，没有DB/KMS/Kubernetes证书或网络访问权。 呼叫器提供预期CI/plan/work和确认的终端版本针与候选人无关。 范围，公共根，authority/bundle披针，快照地板，年龄限制和`AsOf`都是值得信赖的靴子圈。 消费者从未从其审查的信封中提取其根、目标预期或评估时钟。

使用两套由词根签名的单键状态文档，每个信任域一个。 每个`aprime-offline-trust-state/v1`文档绑定一个稳定的快照 - 流式ID，控制域，范围ID和精确的目标，目的，域时标，流式修订，键式ID/digest，精确的authority/Witness捆绑摘要，状态和validity/issuance倍。 DSSE介质类型为`application/vnd.aprime.offline-trust-state.v1+json`。 结果权威根会标志结果状态；独立见证方根会标志Witness状态。 根必须不同。 状态 快照 无法替换一个权威键或改变其目的。 只有活动通行证； revoked/suspected/unknown，错误的scope/bundle/key，stale/future状态或值低于外部地板时失败关闭。 结果和Witness时代仍然分开。 这不是TUF执行或阈值恢复。

全信封哈希值，根哈希值和最小epoch/revision保留在候选外。 自动分发，从实际的SecurityOperator事件可信地发布状态，持续单调检查和根旋转都是后续协议。 符合性操作员在快照上标注了单独的测试夹具根；消费者中没有私人-root读取器。 一个故意提供老pins/floors和历史评估时间的呼叫者只得到这个历史结论，而不是当前信任。

`AsOf`是明确信任的时钟输入。 两种状态的快照必须有效，并且严格小于`AsOf`的外部限定的快照年龄。 根，政策和Witness有效性同时检查。 Evidence新鲜度来自KMS-authenticated DB `received_at`，签名质疑到期，宣布发行者年龄政策(不得超过独立的消费政策)，以及Witness信任间隔。 Controller `issuedAt`是信息纪年；它不能刷新证据。 `ValidUntil`是所有证明，信任和快照 - 年龄界限的最小值，专属。 它不提供未来效应能力或Kubernetes/current-DB现场保障。

核查命令是实际的根签名和状态，实际的ECDSA/DSSE在准确不透明的有效载荷之上，然后声明decoding/semantic检查，然后实际嵌入Witness签名，challenge/Attempt/target，身体和新鲜度。 同一经认证的原始有效载荷被交付到解码器。 这个剖面图需要其现有的Go - struct canonical 序列化，只检查AFTER密码；它不是JCS，也不是对通用的DSSE施加的限制。 信封元数据，基数64变体和多个签名保留现有的DSSE行为；2。 `keyid` 从不选择信任。 Unknown/ambiguous/null 配置字段失败关闭。

结果记录了assessment/receipt/validity乘数，准确的payload/envelope 摘要，身份，独立的纪元和快照 IDs/revisions/digests. A经核实的缺席总是有`CISuccess=false`。 CLI出口**3**是指用JSON stdout进行验证的非成功结果；出口**1**是用空 stdout的invalid/unavailable；出口**2**是用法。 在此切片中没有支持的输入输出CI成功退出0。 添加`succeeded`需要自身判决特定证明执行和门。

离线terminal/journal 元数据是独立核实的结果符号的断言，而不是新鲜的DB查询。 消费者独立地检查嵌入的Witness事实，但不能确定因果关系，没有后期变化，历史NO_EFFECT，当前最新一轮或全球唯一被接受的存储。 它不给予所有权，重试该操作，保留释放、退款或公布。

主要电线合同：

- [DSSE 1.0.2](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md)
- [插入到报表 v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)

可运行consumer/profile：[README](../../../../conformance/outcomeverify/README.zh-CN.md)。

[原始文档](../../../../handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md)
