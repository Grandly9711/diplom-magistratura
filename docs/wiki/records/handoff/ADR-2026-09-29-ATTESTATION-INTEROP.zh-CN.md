# ADR - 独立观察员的成果格式和名称

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-09-29-ATTESTATION-INTEROP.ru.md) · [English](ADR-2026-09-29-ATTESTATION-INTEROP.en.md) · **简体中文**

</details>

<a id="adr--формат-результата-и-имя-независимого-наблюдателя"></a>

日期：29.09.2026。 现状：**为TARGET A′通过；未执行**。 它从28.09中指定了ADR，并在写入Go释放代码之前适用。 现有的SQL迁移和图描述前名，不认为是本决定重写。

<a id="решение-1-переносимый-формат-verifiedoutcomeattestation"></a>

## 1 溶液：便携式格式 VerifiedOutcomeAttestation

公布的结果是，在已签名的DSSE信封内有一个内到的`Statement/v1`。 `predicateType`是`VerifiedOutcomeAttestation`项目管理下的一个单独版本的URI。 JSON Schema 上游，代码，金质矢量和验证规则一起发布。 `subject`将语句与至少**OCI 不可移动文物 由 摘要 制作** 关联；必要时，加入所期望状态的不可变的快照的摘要。 组团身份 命名空间，Deployment UID 容器，主机，Git/intent修订 `client_request_id`，`operation_id`，`effect_id`，`attempt_id` 运输，判决，打字基，信任纪元和evidence/challenge 被置于一个带有明确强制性字段的上游。 在资源创建前没有UID的情况下，打字结果表示没有，而不是虚构的UID。 一个摘要图像不能视为Deployment图像的证明。

DSSE通过DSSE提供的机制标出**精确字节语句和payloadType**。 `payloadType = application/vnd.in-toto+json`. 签名通过KMS使个人`outcome_attestation` TrustDomain 键。 在加密检查之前，验证人不会重新组装所签的有效载荷。 对于KMS故障后的偶发重复，序列化的语句和摘要字节在Sign前为Attempt固定一次；时间变化的字段不会产生新的有效载荷。 数据库存储了Attempt及相关的摘要的单一认可认证，但一个没有可核查的DSSE信封的字符串并不意味着外部成功。 现有的`signed_content_digest` Witness证据和I29/I31规则保存下来：ObservationWitness签名在自己的规范字节上单独核实，其证据只包含在上游中以依赖它的判决。

CI/离线审计员检查DSSE，键及其purpose/epoch/revocation，`Statement._type`，`subject`和`predicateType`，然后精确匹配预期的`client_request_id`，主机，revision/digest，目标和运输。 对于`succeeded`和观察到的`reconciled_absent`，它检查ObservationWitness的签名，新鲜度，以及准确的目标；对于其他终端结果，它检查相应的打字底。 `issued_at` Controller并不证明新鲜；根据前作ADR使用DB `received_at`和挑战窗口。 在没有撤销的最新信息的情况下，离线核查描述了特定时代的信任状态，而不是永恒的现实。

格式通过兼容系统简化了**养护和运输**。 我们不会承诺“正确对待Archivista/Chainloop”，也不会保证他们的国家政策会理解我们的习惯：首先， 单独测试 KMS - 兼容签名，PAE，keyid，旋转，`invalid`和负subject/attempt/target.互换案例 Chainloop在被其公开的API和测试显示之前，不声称摄入任意的外部DSSE。

<a id="решение-2-имя-компонента"></a>

## 解决方案 2：组件的名称

用于尝试后对Kubernetes状态的独立观测的过程和接口的规范名称**`ObservationWitness`**。 `in-toto Witness`是证明供应链步骤的单独工具。 在旧图和SQL `Witness`中，`witness_keys`，`submit_evidence`代表我们的`ObservationWitness`；迁移的兼容性比即时机械重命名表格更重要。 新的Go API和用户文档使用全名。 不要将`ObservationWitness`与Controller发布的`VerifiedOutcomeAttestation`混合，或与独立审计师混合。

<a id="диагностическая-польза-и-границы-утверждений"></a>

## 诊断利益和陈述限制

- 对于蓝色团队：日记链接了**已接受**意图，Guard，Attempt，观察和签名结果。 Git/Committee的外部签名只有在source/release授权单独核实时才算入。 绕过异形突变通过/audit观测政策和UID/desired 快照比较揭示；单靠漂移并不能证明变化的起源，并不总是表示`Foreign`。
- 对于白色团队：验证可以不信任当前/Argo数据库状态而进行核查，但对于固定的公钥，ObservationWitness的独立性，证明类型，以及撤销政策仍有信心。 它证实了在这些条件下观察到的**报到**状态，而不是Kubernetes查询的永久状态或因果作者身份。
- 将JSON/syslog导出至SIEM，并举例说明audit/Falco-规则“Deployment突变不是来自执行器”是继核心之后的产品适配器。 带有`operation_id`和摘要证明的摘要是相关线索，可以伪造：规则对照一个签名的有效载荷和Kubernetes审计演员来检查。 字段/规则及其误报在测试集群中检查。
- 科学的独特性和缺乏直接的模拟不能从这个工具地图中推断出来。 一项有限的*索赔，涉及经具体授权的*反应损失的确认结果，通过系统的模拟搜索和可复制的比较加以核实。

<a id="источники-и-приёмка"></a>

## 来源和接收

- 插入到语句 v1：https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md
- 输入至DSSE信封：https://github.com/in-toto/attestation/blob/main/spec/v1/envelope.md
- 正对Witness：https://github.com/in-toto/witness
- 档案：https://github.com/in-toto/archivista
- 链路：https://github.com/chainloop-dev/chainloop

接受：参考Statement/envelope和计划；阳性/负性离线测试 KMS重试给出了相同的有效载荷字节和一个被接受的认证；在不正确的主体，客户端请求，异形Attempt，签名，和撤销的情况下失败；在事先没有承诺自定义的上游支持的情况下，将Archivista/Chainloop的测试结果分开。

[原始文档](../../../../handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md)
