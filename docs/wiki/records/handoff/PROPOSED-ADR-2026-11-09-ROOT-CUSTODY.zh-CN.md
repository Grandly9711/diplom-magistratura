# 离线根和受限制的拒绝出版商——拟议决定

<details>
<summary>其他语言</summary>

[Русский](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.ru.md) · [English](PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.en.md) · **简体中文**

</details>

<a id="offline-root-and-constrained-deny-publisher--proposed-decision"></a>

现状：**OPEN DESIGN / NOT IMPLEMENTED / NOT ACCEPTED**。 安全任务之切片6 现有界限简介仍被诚实地称为**由可信任的操作员执行的文件根保管**。 根持有者妥协不通过本地的`SignState`状态检查来控制。 本提案没有默默地改变现有的已签名的v1型，消费型，捆绑型或检查点型。

<a id="current-capabilities-and-evidence-boundary"></a>

## 目前的能力和证据边界

`bootstrap/truststatepublish`明确加载一个PKCS8 Ed25519根并复制到一发的标志器中。 该过程中的RCE可以在诚实的拒绝-只使用函数以外的根。 这并不能证明每个消费者都会接受任意的根签名字节：独立针头，上下文和粘性否定仍然适用。

经审查的构成和拥有的测试夹具现场直播将这些挂载分开：

| 运行时间 | 所需私人材料 | 根 私钥 允许吗？ |
|---|---|---|
| 目前一弹一弹的出版商 | 其域根文件和自己的出版商 DB mTLS 密钥 | 是，明确信任的文件根配置文件 |
| 公共饲料 | feed 服务器 TLS 密钥；已注册的读取器 CA/SPKI 是公开的 | 否 |
| Consumer/floor 客户端 | 其自己的feed/floor客户端TLS密钥；公用root/bundle/state披针和检查点 | 否 |
| Controller | 其DB TLS 键和公开的trust/policy 输入 | 否 |
| Witness | 其自己的Witness 私钥，只读 Kubernetes和Witness DB的身份。 | 没有； Witness 键是单独授权的能力 |
| 结果运行时间签名符 | 窄的KMS token/mTLS 及其自己的DB TLS 身份；公共当局根基 | 否；结果 私钥 留在合格供应商那里 |

在实验室中观测到单独的configurations/directories/container载体的能力分离。 它们并不证明是独立的hosts/administrators，也不包含主机-root妥协。 生产地貌、进行清点和有效认证权需要他们自己的部署资格。 从DB-credential-only阴性测试中无法推断出更广泛的RCE隔离结果。

聚焦的[source/recorded-mount库存](../../../../handoff/ARCHIVE.zh-CN.md#root-custody-inventory-2026-11-09.md)和散列式的JSON确定了准确的覆盖范围。 较早的feed/consumer证据是只读；当前023结果回归提供了较新的签名路径。

<a id="selected-future-contract"></a>

## 选定的未来合同

将每个根离线，每个信任域。 根式标志一个准确的`aprime-deny-publisher-delegation/v1`声明，包含：

- RootDomainID，DelegationID，单调递增的revision/epoch和状态；2。
- `deny_state_publication`、1个ScopeID/StreamID和1个现有主题purpose/key/key-digest/enrolled-bundle-digest；
- 在线 Ed25519 公钥 /digest，算法和观众准确识别否定状态的v2验证器；
- 允许的状态为 `suspected` 和 `revoked`，最大事件寿命为 30，授权有效性为 最多 24h，明确 issuance/expiry 倍。

没有通配符，基于密钥的密钥发现，活动状态发布，root/bundle/key 注册，范围扩展或证书薄荷等授权。 活动注册和替换键需要离线根仪式。 数据库镜像不是根权威。 拒绝未知的fields/profile/version。

在线输出为**新设**`aprime-deny-state/v2`payload/type，绑定代表团ID/revision/digest，准确录制的subject/context，状态，epoch/revision，SourceEventDigest和不可变事件时间到期。 它使用精确的版本字节和DSSE PAE；没有v1重新解释，没有签名的上下文或算法谈判。 寿命以事件时间+30s和代表团到期为界。 Re-sign/replay 无法刷新 stale 事件。 SourceEventDigest 承诺提供源字节；它不是特定SecurityOperator身份的证明，除非验证一个单独的限定事件signature/authority。 目前的v1源是未署名的出处，并且保持不变。

<a id="independent-enforcement-and-key-placement"></a>

## 独立执行和关键位置

在线出版商只有其外盒阅读身份和范围广泛的引用证书。 它既不持有根，也不持有在线私钥。 单独的政策签人持有不可出口的在线密钥和独立read/policy能力。 它的请求是`PublishDeny(StreamID, Revision)`，绝不是任意的字节或符号。 它独立地检索当前被冻结的事件，验证delegation/current的针头和准确的scope/key/purpose/status/time/revision，然后序列化和在准确允许的有效载荷上签字。 Missing/currentness模糊拒绝签名。

签名边界需要单独的认证，deployment/admin控制，政策状态和审计。 它不能依赖出版商提供的SQL标签，JSON验证结果或不受限制的HSM `Sign`许可。 向出版商直接披露任意签名的提供者，即使密钥是不可出口的，也不符合这种设计。 其实际Ed25519/DSSE/provider语义必须在注册之前获得资格；仅提供商在场不是证据。

每个消费者都独立验证离线根代表团的签名，目前的代表团status/floor和上下文，准确的在线签名，以及拒绝的唯语义限制。 即使政策签署人诚实，这仍然是强制性的。 失密的在线密钥可在其授权范围内造成拒绝；加密有效的active/foreign-purpose/foreign-key文件仍未能通过消费者政策。 出版商、签字人和HSM妥协是不同的威胁。

<a id="revocation-rotation-and-migration"></a>

## 撤销、轮换和迁移

离线根标志 具有较高revision/epoch.消费水平的代表团revocation/rotation 保留独立的单调代表团和主题状态地板，拒绝等修正叉，并保持主题拒绝粘度。 新的授权密钥无法澄清一个现有主体否认，替换根或激活一个主体。 退赛是该注册科目的吸收：无论是签名者还是消费者都不得将其降级为疑犯，包括代表团轮换或检查点副本后。 被翻转的keys/old代表团不能通过恢复的publisher/DB. Root更改而复活，需要单独经过审查的带外仪式和外部的anchor/checkpoint剪接；它们不是在线出版商API。

Distribution/availability是明确的：已经分布的有效字节可以一直使用到其边界到期为止； 撤销并不是瞬间世界性的。 政策签署人stop/revoke在该边界立即终止新的援引；消费者保证需要目前的授权status/floor和时间。 失踪、过期或退缩状态拒绝使用。 没有反复出现的refresh/longer TTL被走私进来，以改善供应。

移徙可选择采用新的核查人和独立的授权底稿合同。 旧v1文件根消费者保留其准确的语义和限制。 新的出版商产出不被旧的解码器接受。 根文件仅在offline/delegated路径通过自己的接受后从在线运行时间中删除；此文档不会旋转现有的密钥或生产证书。

<a id="threat-and-acceptance-matrix"></a>

## 威胁和接受矩阵

所有未来的程序列都是**NOT RUN** 目前的source/fixture能力分离不同于本提议的资格。

| 场景 | 法定结果 |
|---|---|
| 目前对确切注册科目的有效授权否认 | 独立签名人和消费者接受精确的字节；没有激活能力 |
| 更正活动、 外国 scope/key/purpose/bundle 或额外字段的在线签名 | 消费者在语义学上拒绝，独立于publisher/signer 验证 |
| 出版商 RCE/DB 证书被盗，任意签名请求 | 没有原始的 Sign/root/key 访问；拒绝 政策标志；消费者拒绝任何外观签名输出 |
| 在线密钥盗窃或签名人妥协 | 确认代表团内的Denial/DoS；不接受active/foreign-context |
| 重播事件，后签、 过期或旋转代表团 | 没有刷新寿命或回滚； 拒绝old/forked修订 |
| 撤销代表团，恢复publisher/primary/checkpoint 副本 | 当前独立的 floor/status 块旧权威；不支持的地板恢复关闭 |
| 检查有效的过程 mounts/env/provider ACLs | 根不在feed/consumer/Controller/Witness/outcome/publisher中；狭义的签名人引用和提供者权利被验证 |
| 删除消费者 purpose/status/context 单项检查 | 正确签名的禁用测试夹具成为命名的RED；恢复的核查员返回GREEN |
| 离线根折中或常见的host-root/admin折中 | 明确不在所声称的封闭域之外； 所需re-enrollment/rotation |

实施需要所有者批准，新版schemas/codec/ports，独立signer/verifier和地板测试，直播provider/mount检查和有文件可证明的部署信任域地形。 在此之前，root监管仍然是开放的release/design门，文件根折中仍然是明确的限制。

[原始文档](../../../../handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md)
