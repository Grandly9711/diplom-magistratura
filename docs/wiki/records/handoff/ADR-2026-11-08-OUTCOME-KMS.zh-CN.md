# 成果签署：明确OpenBao过境概况

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OUTCOME-KMS.ru.md) · [English](ADR-2026-11-08-OUTCOME-KMS.en.md) · **简体中文**

</details>

<a id="outcome-signing-explicit-openbao-transit-profile"></a>

08.11.2026. 020之后下一个定界片段的执行决定；A′审计和TARGET接受的总体情况仍然推迟。 这扩展了[证明合同](ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)，同时不改变旧的迁移源，冻结的有效载荷格式或历史证据。

对OpenBao Transit ECDSA P-256/SHA-256/ASN.1 DER 使用一个显式提供者适配器，带有强制的不可变键版本。 没有引入通用的SDK，密钥发现，自动提供者倒置或本地的私钥路径。 根策略的逻辑ServerID/key/version参考图被映射到一个已配置的字形-IP HTTPS 服务端点，并由操作员独立绑定的TLS身份。 每轮新回合检查实际版本的GetPublicKey通信。

测试过的2.7.2 API接受CLI-style小数字符串为`key_version`。 发送一个词条正小数字符串，这样提供者ACL就可以要求精确的`"1"`。 实际探险发现其数值参数比较拒绝了一个数值JSON请求的等值和字符串ACL值。 没有弱化数字版本限制：missing/zero/other-version/wrong-encoding请求被测试拒绝，运行时间也检查所配置的版本，响应前缀和实际的SPKI。

本地资质简介使用官方OpenBao **2.7.2 UBI**，图像为ID `sha256:6a8ae589ca35518375d1ded9503c81f7888f0985162f2a6a28207055a0840b86`，寄存器为摘要 `sha256:822755226a0796a2ec18a395083c92e5ad57f49bf3ce4180a413b2361fac5c22`。 版本和OS从证据中的实际图像读取。 服务器生成结果密钥；运行时间接收公用SPKI，一个标定的符号，并分离出mTLS证书。 单节点Raft和声明文件审计遵循目前的2.7配置。 这测试了一个远程软件KMS，而不是硬件隔离，HSM/FIPS，生产HA，云KMS或供应商灾难恢复。

在提供商I/O之前，承诺一个新的不可变的签名标记，并用两个可能的接触器，即密钥元数据和Sign，对一个曾经资助的1。16-round预算进行充值。 重用标记从不给I/O. 不确定的COMMIT 不给任何东西。 经过不确定的KMS响应后，新的明确圆可能只签下SAME冷冻有效载荷和准确的DSSE PAE 摘要。 试图保留收费失败；没有提供退款或限制重置。 缓存重播时没有使用新的 marker/contact.

签名应用程序会消耗已有的扎根authority/Witness/body / CI/frozen-byte 检查。 它通过提供商I/O和信封接收来持有当前的DB proof/authority锁，在HTTP和Sign之前和Sign之后的TLS握手后进行重新检查，并在一个规范信封加事件发生之前验证实际的ECDSA/DSSE。 一个Attempt接受一个信封。 ECDSA非定型可以跨明确回合创建不同的有效远程签名；后期的则不能取代第一个被接受的字节。 通过稳定的Attempt检索，可以收回丢失的接受确认；它从来不是重复签名的指示。

数据库signature/accepted标签无法建立外部信任。 适配器检查由DSSE认证的相同原始有效载荷字节； `keyid` 无法选择密钥。 每一次普通的重播中，一个被接受的行实际上都会被重新验证。 SQL增加了scope/LOGIN/OID，RC locking/currentness，exact-byte/hash，预算和原子学的变数，不假装执行ECDSA。 在可信任的运行时间之外拥有KMS令牌的恶意方可以绕过其接触协议；令牌保管和真正的提供者ACLs仍然部署信任假设。

完整的Statement/schema仍然是020冻结的版本。 该片对照新认证的材料对信封进行内部核查，并核对具有独立OpenSSL的真正供应商签名。 独立的离线验证员必须在将一个信封解释为CI接受之前，加上自己的封装revocation/epoch 快照，判决特定的Witness验证和独立的CI预期。 Publication/Archivista/Chainloop互操作性和succeeded/owned更新判决仍然是独立的门。 `reconciled_absent`保留了未知的影响历史、消耗的预算和持有，没有所有权、重新试验或成功。

咨询了主要供应商合同：

- [2.7.2 发布](https://github.com/openbao/openbao/releases/tag/v2.7.2)
- [过境API](https://openbao.org/docs/api/secret/transit/)
- [raft 后端( R)](https://openbao.org/docs/configuration/storage/raft/)
- [申报性审计](https://openbao.org/docs/configuration/audit/)
- [DSSE PAE](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md)

实施和可操作边界：[结果符号 README](../../../../conformance/outcomesign/README.zh-CN.md)。

[原始文档](../../../../handoff/ADR-2026-11-08-OUTCOME-KMS.md)
