# 为观测缺失结果签名

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

签名方读取本次尝试已冻结的 Statement，调用登记的 OpenBao 密钥版本，并在持久化前验证返回的 ECDSA 签名。

**如何解读结果**

历史回执标识已保存的信封，不能授权重试操作或修改资源。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Claim](../../internal/aprime/application/outcomesign/service.go#L100)

检查或样例 · [check.py · main](check.py#L250)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/outcomesign/check.py --help
```

<a id="record"></a>

<a id="outcome-kms-signing-and-envelope-verification"></a>

## 结果 KMS 签名和信封核查

`aprime-outcome-sign <config.json> <request.json>` 通过一个明确配置的标记，显示现有精确的冷冻观测缺失报表 OpenBao 过境 key/version. 它能验证回来的 ECDSA/DSSE 信封，并输入一个接受的信封，加上每个信封的事件 Attempt 排放前 JSON。 `reconciled_absent`仍然描述了目前的缺位和未知的影响历史。 它不批准重试该操作，UID/ownership，退款，保留释放，公布或部署成功。

这是捆绑的OpenBao软件KMS配置，而不是hardware/HSM或云KMS资格。 [概况决定](../../docs/wiki/records/handoff/ADR-2026-11-08-OUTCOME-KMS.zh-CN.md)记录了它的信任和联系边界。 运行时过程中没有本地结果私钥或SDK证书的发现。

在自有的 quiescent 商店上安装 020 之后的新 `021_outcome_kms_signing.sql`。 历史移徙来源保持不变。 所有者在`observation_principals`中注册了一个新的LOGIN/OID/scope，目的为`controller`，为现有的校验读器和单独的`pipeline_outcome_signer`能力提供`pipeline_controller`。 提供自己的DB mTLS证书。 旧的Controller，Witness 和执行者证书不能开始签名或接受信封。 取消对4个新所有者表格的直接访问。

独立注册的结果SecurityOperator为一次圆形限制提供资金：

```sql
SELECT pipeline_api.fund_outcome_signing(attempt_id, rounds); -- 1..16
```

此限制不能由此API 提高、 重置或退款。 新确认的圆形保守收费**两个可能的联系人**，元数据读和签，与不可变的`may_have_contacted_kms`标记相同。 标记COMMIT必须在任何提供者联系之前确认。 Failed/uncertain尝试保留充电。 运行时间从不重用I/O的标记，自动重试一个请求，跟随方向调整，掉回另一个服务端点或者选择`latest`。 一种明确的重试使用新的CommandID和存储的SAME payload/PAE 摘要。 已接受的信封被重新验证，并返回时没有新的联系人或回合。 不同的有效ECDSA签名无法取代其规范字节。

`observation.SignConfig`有`Freeze`(公众根植的proof/authority配置在[成果冻结](../outcomefreeze/README.zh-CN.md)中记录)和`KMS`：

```json
{
  "Endpoint": "https://192.0.2.10:8200",
  "ServerID": "00000000-0000-0000-0000-00000000e003",
  "Mount": "outcome-transit",
  "Key": "outcome",
  "Version": 1,
  "TokenFile": "/run/outcome-kms/token",
  "TLS": {
    "CAFile": "/run/outcome-kms/ca.pem",
    "CertificateFile": "/run/outcome-kms/client.pem",
    "KeyFile": "/run/outcome-kms/client.key",
    "ServerName": "bao.example.test",
    "LeafSPKIDigest": "sha256:<64 lowercase hex digits>"
  }
}
```

只接受字形-IP HTTPS的起源。 普通TLS 1.3 chain/name/time检查，明确叶 SPKI 披针和客户端证书是强制性的。 令牌文件必须是没有group/other权限的有边框的正则文件；令牌白空被拒绝。 为这个键的元数据和显式预刻符号(测试过的ACL保存在直播报告中)提供最小优先的符号。 Bootstrap不能推断任意提供的信物的实际权限。 DB和KMS证书是分开的，从未从结果字节中提取。

根签名的权威必须命名这个精确的逻辑提供者身份：

```text
openbao-transit://<ServerID>/<Mount>/keys/<Key>/versions/<Version>
```

操作员将ServerID映射到配置的mTLS endpoint/pin. 信封或提供者响应无法选择该映射。 运行时间首先读到`GET /v1/<Mount>/keys/<Key>`，对照独立的根基政策检查准确版本的实际P-256 SPKI，并要求使用Plaintext 备份禁用的nonderived/nonexportable材料。 然后发送一个`POST /v1/<Mount>/sign/<Key>/sha2-256`，其二进制SHA-256(DSSE PAE)编码为基数64，明确`key_version`，`prehashed=true`，`hash_algorithm=sha2-256`，`marshaling_algorithm=asn1`。 错误的prefix/SPKI版本，格式错误或不确定的回复不会产生信封。 运行时错误信息中从未出现过密件。

对于合格的2.7.2 API，`key_version`是规范小数的**字符串** `"1"`(服务器接受CLI-style字符串)。 这允许精确的字符串 ACL；观察到的数值- JSON 参数比较拒绝等值的数值 ACL。 测试夹具证明了准确的版本字符串成功，而missing/default-zero，另一个版本，数字编码和错误的prehash/hash/marshaling参数则被拒绝。 适配器仍然是stores/validates版本作为正整数，只接受对应的签名前缀和绑定版本的SPKI。

完成交易持有parent/Attempt/proof/Witness/authority锁通过KMS并接受COMMIT。 当前DB时间和实际的root/Witness/body / CI/frozen-byte检查在每个TLS握手后在HTTP字节前重复，在签名后重复。 适配器最多允许每个请求一个拨号。 审计错误晚期卷回了接受的信封和事件；较早的marker/charge仍然存在。 过期或授权的改变可使未签名的冻结有效载荷永久无法识别；运行时间不能重生或互换其权威。

信封校验参数 DSSE 框架、核实 ASN.1 DER ECDSA 超过精确解码器 type/payload PAE 根据外部政策 SPKI，然后比较 SAME 经认证的有效载荷字节及两者 摘要 和刚被冻结的候选人 它在加密前从未对声明进行序列化。 标准，URL-safe，加法和生基64，未知的元数据和多个签名都得到支持。 必须在外部密钥下至少通过一个实际签字； `keyid` 是一个不信任的提示。 Duplicate/case别名，无效的Unicode，无效，跟踪数据，错误的bytes/type/hash/key/DER拒绝。 数据库`accepted`不是密码权威，包括在缓存重放上。

`read_outcome_attestation(attempt_id)`是在不确定的接受后进行的范围化历史字节检索 COMMIT。 它不给予未来的KMS联系或当前信任 /CI保证。 缺失的结果并不能证明飞行中的COMMIT是无效的。 后期的普通签名引用仍然需要新鲜的proof/authority并验证保存的信封。 一个独立的离线CI语义验证器，目前的撤销 快照发行和出版门仍然在后续工作；这个套房中独立的OpenSSL证明了信封的签名，没有完成离线CI的接受。

带有明确缓存工具的Run和普通的Docker(无高山)：

```sh
python3 -I -B conformance/outcomesign/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomesign/mutate.py --output /new/evidence/mutants
```

活的测试夹具拥有PG，类型和官方的OpenBao UBI容器，启动时将图像ID标注，并在`finally`中删除。 OpenBao 2.7.2运行非Dev，拥有单节点Raft，声明式审计，TLS 1.3 /mTLS和服务器生成的私人材料。 单独设置 initializes/unseals 和 规定 符。 Operator/root / 未封存的材料，原始审计秘密，二进制和库贝配置不是证据。 运行时的签名机挂载包含公开的policy/trust及其DB/KMS证书；没有Witness /outcome/root 私钥或Kubernetes证书。 拥有的过失代理在dropping/corrupting前转发到实际 Transit a Sign response；它不能产生结果签名。 保留供应商审计的，实行消毒处理。
