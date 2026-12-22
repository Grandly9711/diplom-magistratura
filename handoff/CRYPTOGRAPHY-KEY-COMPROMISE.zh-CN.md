# 密码模型和妥协私钥

<details>
<summary>其他语言</summary>

[Русский](CRYPTOGRAPHY-KEY-COMPROMISE.md) · [English](CRYPTOGRAPHY-KEY-COMPROMISE.en.md) · **简体中文**

</details>

<a id="криптографическая-модель-и-компрометация-закрытого-ключа"></a>

TARGET-A的安全扩展。 该文件主要提及OCI文物的签名密钥。 PostgreSQL和Kubernetes的mTLS密钥有独立的，较短的证书生命周期，但使用相同的即时撤销和旋转原理。

<a id="1-непреодолимое-ограничение"></a>

## 1. 不可逾越的限制

如果攻击者收到私钥的签名器，正确的签名就不再证明是谁创建的。 加密算法无法区分密钥的拥有者与使用该密钥确切副本的攻击者。

因此，不能将该决定简化为对同一签字的重新核对。 要求：

- 撤销 信任密钥；
- 限制时间窗口；
- identity/provenance的独立证据；
- 与钥匙有关的所有文物清单；
- 重新授权已部署的摘要；
- 释放新的密钥或向短寿命密钥过渡。

故意将私钥转让给第三方被认为不亚于盗窃：事件立即获得`confirmed`的状态，妥协窗口的开始时间不晚于接收者可以复制密钥的第一个时刻。 “拿回钥匙”是不够的 — — 数字拷贝不能被视为被销毁，因此以前的密钥生成不再返回`active`。

NIST指折合回收探测和通知，撤销，释放替换密钥，受影响信息和审计行动的账户：[NIST SP 800-57 部分 2 Rev。 1](https://csrc.nist.gov/pubs/sp/800/57/pt2/r1/final)。

<a id="2-рекомендуемая-базовая-модель-подписания"></a>

## 2. 建议的签字基准模型

对于论文范围，首选的是Sigstore的identity-based/keyless签名：

1. CI通过OIDC获得短寿命的工作量身份。
2. Cosign在内存中创建了麻黄键对。
3. Fulcio与公钥有联系，持有一份简短的身份证明。
4. 签名、证书和纳入证明均在Rekor记录。
5. 管道-工具检查摘要，发行商，subject/workflow身份，证书有效性，透明度证明和当地信任政策。

关闭的ephemeral密钥不保存到PostgreSQL，Kubernetes Secret或文件系统。 Sigstore明确描述短寿命证书，ephemeral keys，以及仅附件透明日志为减少长寿命的密钥问题：[Sigstore 安全模型](https://docs.sigstore.dev/about/security/)，[无密钥概览](https://docs.sigstore.dev/cosign/signing/overview/)。

Keyless 不消除CI/OIDC身份妥协。 它减少了被盗关键材料的时间和范围，透明度记录使可疑的签名可以被察觉。 监测日志是模型的一个基本部分。

如果没有无密钥，则例如KMS/HSM-backed密钥：

- 私钥是不可出口的。
- CI只得到`sign`的正确，而不是键读。
- 签署许可期限短，与工作量身份有关；
- root 密钥信任策略被存储离线；
- 高风险释放需要独立的阈值批准，如2 -of-3。

角色和门槛签名的分离减少了损害单一钥匙的后果；这一原则是TUF：[软件更新系统中可存活的密钥泄露](https://theupdateframework.io/papers/survivable-key-compromise-ccs2010.pdf)的基础。

<a id="3-что-должна-проверять-artifactauthorization"></a>

## 3. ArtifactAuthorization应该检查什么？

从图号03的`signatureRef`行字段是不够的。 试验结果必须是无变异的`ArtifactAuthorization`，并注明如下：

| 字段 | 谓曰。 |
|---|---|
| `artifact_digest` | 精确的 OCI 显示 摘要 |
| `signature_bundle_digest` | 摘要 完整核查捆绑 |
| `signer_identity` | 期望的 CI/workload 身份，不是任意字符串 |
| `issuer` | 允许的OIDC发行商或PKI CA |
| `key_id/certificate_fingerprint` | 查明所使用的核查材料 |
| `signed_at/integrated_time` | 已检查的签名/登录时间 |
| `transparency_log_entry` | 参考和摘要 包含证明 |
| `trust_policy_id + version` | 授权规则的准确版本 |
| `trust_epoch` | 信任状态的全球版本 |
| `verdict` | 允许、拒绝、隔离或不确定 |
| `evidence_id` | 不可更改的核查证据 |
| `valid_until` | 决定使用期限的限制 |

签名将签名有效载荷与摘要图像连接，并允许您验证证书身份和签发者：[Sigstore 校验](https://docs.sigstore.dev/cosign/verifying/verify/)。

<a id="4-trust-epoch"></a>

## 4. 信任纪元

密钥信任的每次变化都会增加单调的`trust_epoch`。

- 添加/删除签名人身份；
- 怀疑或确认妥协；
- 撤销 证书/密钥；
- (a) 改变阈值；
- 更换root/intermediate材料
- 更改可接受签名时间规则。

`ArtifactAuthorization`，`ActionPlan`，`GuardDecision`和`AuthorizedCommand`记录了它们创建的时代。 执行者PEP，就在网络发送前，将命令的时代与当前时代的PostgreSQL进行比较。 不一致意味着放弃外部影响和新的规划。

这结束了并发竞争：在卫队决定后，但Kubernetes请求之前，键本可以被撤销。 信任纪元并不完全产生外部效应，也不取代对账。

<a id="5-протокол-при-подозрении-или-подтверждении-компрометации"></a>

## 5. 怀疑或确认妥协时的议定书

<a id="фаза-a--containment"></a>

### A阶段 -- -- 遏制

1. 仅用 `suspected_at`，`detected_at` 键写入附件 `KeyCompromiseEvent`，源证据和未定义的下限折中窗口。
2. 将key/identity翻译为`suspected`或`revoked`。
3. 原子增加`trust_epoch`，并发布新的不可变的信托政策版本。
4. 如果授权仅取决于此密钥，立即禁用新部署。
5. 从旧时代禁用未发AuthorizedCommand。
6. 停止在CI/KMS/OIDC中签名许可并取消活动证书。

允许一名经特别授权的事故反应员进行闭塞故障。 将密钥或身份还给`trusted`必须需要独立的批准，例如2 -of-3，这样攻击者就不能用同一受损的通道恢复信任。

<a id="фаза-b--определение-области-воздействия"></a>

### B阶段 -- -- 确定影响区

对于`key_id`，签名人身份和信任政策版本查找：

- 全部( E) `ArtifactSignatureEvidence`；
- 全部( E) `ArtifactAuthorization`；
- (a) 所有公认的意图和计划，并配有适当的文物摘要；
- (a) 根据这些授权部署的所有现有`ResourceBinding`；
- 所有未定和不确定的尝试。

如果不知道发起妥协的可靠时间，则所有带有这一密钥的签名都被视为可疑。 您不能自动宣布签名“在发现之前”安全。

如果存在可核查的透明度时间戳和独立确定的妥协上限，该政策可单独允许在该边界之前建立历史签字。 这一决定应当明确、措辞明确并经过审计。

<a id="фаза-c--уже-работающие-workload"></a>

### C阶段 - 已投入使用的工作量

对于每个受影响的主动约束：

1. 执行 只读 重验证实际图像 摘要
2. 在新授权无法获得的情况下，将约束转移至 `quarantined`。
3. 禁止这种文物自动update/retry 摘要；
4. 如果已知先前批准的有独立证据的摘要，则将回滚作为新的Plan /Effect提供，并再次持有守备。
5. 如果已知的好摘要缺失，那么`attention_required`不会自动删除。

密钥泄露不应自动去除工作量：删除会增加损害，本身就是一种外部影响。 一个安全的自动行动是阻止新的突变并设定revalidation/quarantine.。

<a id="фаза-d--восстановление-доверия"></a>

### D阶段：恢复信任

1. 释放一个新的identity/key代；有长寿的密钥，在KMS/HSM中是不可出口的。
2. 以独立的root/threshold批准方式更新信任政策。
3. 重新组装或独立核查已知的好OCI 摘要。
4. 签署新身份并获得新的透明度证明。
5. 以新的信任纪元创建新的`ArtifactAuthorization`。
6. Re-plan/redeploy只能通过普通的Guard受约束的工作流程提供。
7. 只有在考虑了所有具有约束力的和有待作出的企图之后，才结束这一事件。

<a id="6-состояния-ключа"></a>

## 6. 密钥条件

| 状态 | 新安装 | 已经投入使用的工作量 |
|---|---|---|
| `active` | 政策允许 | 正常控制 |
| `suspected` | 未关闭 | 重排 + 隔离 |
| `revoked` | 被禁绝。 | 重新授权是强制性的 |
| `retired` | 新签名被禁止；旧签名被历史政策禁止 | 只有经过核实的时间才允许这样做。 |
| `destroyed` | 被禁绝。 | 元数据 密钥 ID 保存供审计 |

<a id="7-разные-уровни-компрометации"></a>

## 7. 不同程度的妥协

| 已经妥协了 | 反应 |
|---|---|
| 工艺 私钥 | 撤销 签名器，信任纪元 ++，重新验证受影响的 摘要 |
| CI/OIDC工作量标识 | identity/issuer索赔禁令、CI证书轮换、透明度记录分析 |
| 信托政策 signing/root 密钥 | 通过在线前的独立离线密钥进行紧急根旋转；全面部署冻结 |
| PostgreSQL 客户端 mTLS 密钥 | 撤销 客户端 certificate/CRL 停止 DB 角色，新的证书和证书参考 |
| PostgreSQL 服务器 TLS 密钥 | 服务器 cert/key 旋转，pin/CA 更新，客户端锁定以检查- 关闭 |
| Kubernetes 客户端证书 | 撤销 RBAC 证书，会场闭幕，容量范围证书重制 |

<a id="8-необходимые-тесты"></a>

## 8. 需要进行的测试

1. 密钥在Guard允许与PEP发送之间成为`suspected` - 没有发送突变。
2. `trust_epoch++`之后的旧AuthorizedCommand被偏转。
3. 带有数学正确签名的Artiffact 撤销密钥接收拒绝。
4. 未知的折中时间键将所有相关的授权翻译为隔离。
5. 以前确认的妥协边界只根据明确规定的历史政策处理透明度证据。
6. 一个有效的签名符不能满足2 -of-3的政策。
7. 重新信任不可能通过一个已损坏的签名器通道。
8. 主动绑定在key/identity中列出，不绕过或完全外部扫描。
9. 自动回滚不运行，没有独立授权的已知好摘要。
10. PostgreSQL没有私人的私钥和纯文本证书。

<a id="9-граница-научного-утверждения"></a>

## 9. 科学确认的界限

作品可能声明协议限制检测到的妥协的效果，取消旧权限，并提供可追溯的再验证。 它不应声称能够单独通过签名识别钥匙被盗，或确保在出现独立的妥协信号之前识别所有恶意签名。
