# ADR：信任边界 尝试的结果和Witness 证据

<details>
<summary>其他语言</summary>

[Русский](ADR.md) · [English](ADR.en.md) · **简体中文**

</details>

<a id="adr-граница-доверия-к-результату-попытки-и-witness-evidence"></a>

日期：2026-09-28。 状况：为TARGET A′通过。 基于：`witness-signature-check-2026-09-28`存档，2修订版，以及更新的`AGENT-CONTEXT.md`。

29.09改进：`ADR-2026-09-29-ATTESTATION-INTEROP.md`指定了外部的`VerifiedOutcomeAttestation`格式为内到Statement/v1+DSSE，工艺名称为`ObservationWitness`(旧SQL名称是兼容的别名)。 通过DSSE 准确字节的签名语句取代下面关于Canonical字节认证签名的非具体描述；2。 信任边界 I31和基型不变。

<a id="решения"></a>

## 决定

1. **数字I31接受。** I25 – I27仍然无人居住。 I31：*创建活动ResourceBinding，并将EffectAttempt转移至SUCCEEDED，需要有效签名Witness，以覆盖与这一尝试和确切目的相关的证据；之后每次修改为现有约束，都需要重复签名验证的证据，证明这个约束在当前固定信任捆绑上。 撤销密钥需要隔离的依赖性绑定*。 `valid`进入PostgreSQL只证明Controller已经获得批准，但不能代替密码验证。 按计划更换配置包时，可以在数据库中保留现有绑定。重新验证完成之前，其状态为 **不可移动**。 这种区别必须反映在状态模型和界面中。

2. **签名的外部结果包含在TARGET A′中。** 其类型为`VerifiedOutcomeAttestation`，而非`ExecutionReceipt`：后一个实体已经表示只有API响应。 数据库中的`SUCCEEDED`并不作为CI和审计员的自我确认。 对于Witness基于证据的结果，Controller只在签名验证 Witness自身新鲜度和将证据定位到确切目标，尝试和期望状态之后，并在允许完成尝试之后才发出认证；其余判决的依据在5的改进中。 它不签署从数据库读取的状态字符串，而不重新构建从打入的基数中得出的结果。 认证内容包括格式版本，Operation /Effect/Attempt标识符，摘要 不可变换的计划标识符，摘要 文物，集群和资源身份，预期状态，类型和证明参考，各自域的信任纪元，发布时间，判决和签名人密钥ID。 对于Witness基于证据的结果，它还包含摘要 canonical字节证据，签名和关键标识符Witness，摘要其信任捆绑，以及挑战窗口字段。 整个认证的坎诺字节由单独的不对称密钥签名，用户可以访问 Controller 通过 KMS。 CI插件和离线审计师检查认证签名，信任链，查询合规性，过期日期和撤销可用状态；在Witness证据存在的情况下，他们也验证其签名和与判决的关联。 出于其他原因，应核对适当的打字证据。 在没有新鲜状态的情况下，撤销离线验证只给一个*输出到指定的日期/时代的*，而不是保证当前是否适合。 认证在成功签名后才会发布；如果KMS失败，可以保存数据库状态，但外部成功不被宣布，并且在同一Attempt ID上重复发布。

3. **用户意向签名 - FUTURE/OUT.** 对于文凭配置，输入请求经过认证，授权，并附有主，准确的修改和摘要意图，用户选择的传输配置和目标区域。 已发布的系统授权与这些字节相关联。 您不能由此推断用户签名的不否定。

4. **授权器是`pipeline_controller`在THESIS中的逻辑组件。** 他在发布`AuthorizedCommand`前作出决定，检查OCI的签名，以及对确切计划的政治限制。 专门的职能和最低限度的数据库权利得到保留；将角色放在一个单一的进程中不会在完全抓住时产生独立的边界。 将授权器移到单独的进程，权限域为 FUTURE；建筑界面必须允许这种取走。

<a id="уточнения-к-решению-2-не-меняют-решений-закрывают-неоднозначности"></a>

## 改进2解决方案(不改变决定，消除模糊不清)

1. **通知CI请求。** 证书包括本金、审计和 摘要 所接受意图的选定运输概况(解决方案) 3)。 如果没有这些签名，CI可以验证签名，但不能证明认证是对他的请求的回应；否则，可以替代他人的有效认证。 拍摄时，CI存储一个独特的`client_request_id`或接收`operation_id`；验证者将预期标识符与签名值进行比较。 本金和摘要的巧合不足以满足两个相同的询问。
2. **分开的密钥任务。**认证密钥是指TrustDomain自身拥有自己的时代，旋转和撤销的`outcome_attestation`。 妥协这把钥匙并不能提升签名文物和Witness的时代，反之亦然。
3. **时间为I29。**发布时间由Controller设定为信息化。 对于新鲜度，认证内容包括`received_at`证据(DB时间)和挑战`expires_at`窗口；消费者通过它们来评估新鲜度，而不是通过签名人的手表。
4. **释迦牟尼经。** 对Attempt(数据库中的独特性)的认证不得超过一次。 KMS故障后再放行，只允许在没有保存的认证之前；否则，保存的就返回。 ECDSA签名是非定型的，因此"一权"是由Cononical内容的摘要而不是签名的字节决定的。
5. **证据的判断和类型。**验证可以记录尝试的任何最终结果(`succeeded`，`failed_no_effect`，`reconciled_absent`，`attention_required`，以及`denied`，`noop`，`cancelled`)，但包含一个类型并引用了足够的基础。 `succeeded`和`reconciled_absent`需要有效的Witness证据。 `failed_no_effect`可以在效果前依靠记录的最后偏差，`denied`在GuardDecision上，`cancelled`在发送前依靠取消记录。 `attention_required`只表示升级及其原因，而非缺乏效果；有时没有有效的Witness证据。 CI只将`succeeded`视为在相同上下文下的成功。 从违抗者的任意参数中无法推断出任何判决。
6. **数据中的反射。** 您需要一个`outcome_attestations`表( 尝试、 判断、 证明类型和参考，如果有的话 —— 校验、 摘要 条条内容、 签名链接、 密钥 ID、 数据库时间) 和一个记录程序。 它验证了终端状态，尝试证明的遵守性以及特定判决的政策：`evidence_signature_valid`对于基于Witness观测结果的要求，但并不无条件适用于发送前的失败或者没有证书的`attention_required`。 当重复使用相同的Attempt和相同的摘要时，保存的认证会被返回；另一个摘要被拒绝。 只有保存的和经加密核实的签名才能公布。 数据库字符串是一等功和审计的索引，信任由签名KMS决定。

<a id="границы-обещаний-и-приёмка"></a>

## 承诺和接受的界限

- 只有Controller账户上的DB泄漏可能损坏字符串，但不应允许您释放一个信任的`VerifiedOutcomeAttestation`或重新检查执行器PEP。 全面接管Controller或其`kms:Sign`权利超出了这一承诺。 还需要有一个拥有自己政策的独立签字人来抵御这种威胁。
- KMS保护私钥，但本身并不验证正在签名的消息的含义。 签名权必须从DB账户中分离；认证密钥算法是从特定的KMS的能力中选择的，不需要与Ed25519 Witness 匹配。
- 在撤销键后，相关的主动绑定到隔离。 预定的旋转在重新检查前停止**受影响约束的变异**，尽管其他系统操作仍在继续。 已成功离开Kubernetes的请求不会被追溯撤销：在发送前，您需要检查当前信任纪元 / 访问权限，然后调节。
- 接受证据：幸存的快照 12.09和合同(损失的13.09工作v1)提出的新的基本SQL计划； Go - 在Controller和执行器中测试一般的罐装化和固定捆绑；通过DB - 作用进行假的`valid`测试；对他人的目标，旧的尝试，重玩，旋转和撤销进行负面测试；对两个签名进行离线核查，并拒绝未经认证的假的`SUCCEEDED`；在KMS暂时失败后，一手释放。 PostgreSQL 16.13，11/11 和22/22 三个死亡的变异体只测试从12.09向快照计划迁移，没有列出Go属性。

<a id="ссылки-на-первичную-документацию"></a>

## 主要文件参考资料

- Sigstore 策略控制器：https://docs.sigstore.dev/policy-controller/overview/
- TUF，关键角色和撤销：https://theupdateframework.io/docs/metadata/
- KMS `Sign` 权利和外部核查：https://docs.aws.amazon.com/kms/latest/APIReference/API_Sign.html
<a id="более-позднее-уточнение-29092026"></a>

# 最近对29.09.2026的澄清

`ADR-2026-09-29-GITOPS-SCALE.md`采用Argo CD /CRD和可缩放控制平面作为研究生产品目标。 其可核查的放行授权适用于工业GitOps输入；以上3关于用户个人签名的CLI文凭的决定仍然有效。 在旧的`FUTURE/OUT`标签发生冲突时，应用后期的ADR。 这是一项要求，而不是实际的档案机会。
