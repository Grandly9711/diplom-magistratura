# 验证 DSSE 字节

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

验证器从可信来源取得 Ed25519 公钥、预期类型和摘要，核验 DSSE 预认证编码上的签名并返回刚验证的原始字节。

**如何解读结果**

应检查内容改变及公钥不符时的拒绝。要得出发布结论，还须核验授权并解释声明内容。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [envelope.go · ValidJSONEncoding](../../internal/aprime/adapters/dsse/envelope.go#L42)

检查或样例 · [check.py · main](check.py#L23)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/dsse/check.py --help
```

<a id="record"></a>

<a id="dsse-signature-primitive-implemented-pending-peer-acceptance"></a>

## DSSE 签名原始( 已执行，待同行接受)

`cmd/aprime-verify`在外部供应的Ed25519 公钥、预期的有效载荷类型和完整的SHA-256下核实准确的有效载荷字节。 它只发出元数据的签名。 `internal/aprime/application/signature`拥有核查港； `internal/aprime/adapters/dsse`执行与Go标准库的签名和校验。 没有依赖或遗留的CLI行为改变。

公钥和预期的摘要必须来自认证的呼叫器配置。 从一个不信任的信封中计算预期的摘要不会确定预期的请求。 `keyid`是一个未经认证的提示，从不选择密钥。 呼叫者消耗`Verified.Payload`，适配器验证的相同字节，而不是再次解析信封。 端口保证密码通信；应用程序检查元数据并拥有缓冲器。

```sh
go run ./cmd/aprime-verify --envelope observation.dsse.json \
  --public-key pinned-public.pem --payload-type application/vnd.in-toto+json \
  --payload-sha256 sha256:EXPECTED_64_LOWERCASE_HEX_DIGITS
python3 -I -B conformance/dsse/check.py --output /absolute/new/evidence
```

CLI出口代码：经核实的0(或`--help`)； 1 signature/binding 检查失败； 2 input/configuration/output失败。 核查失败不会成功 JSON。 PEM输入接受一个PKIX Ed25519 `PUBLIC KEY`，没有headers/trailing块。 Sign是内膜原始，而不是密钥管理服务或KMS适配器。

配置限制：有效载荷1 MiB；信封2 MiB；有效载荷类型1024 UTF-8字节； 64签名； envelope/signature 对象的128字段； JSON深度为64。 标准与URL-safe Base64，加法与不加法，均得到支持。 无效的UTF-8，未发售的UTF-16代名词，重复字段和已知名字的大小写化名被拒绝。 无关的扩展字段被忽略。 签名数组执行1 - 1对照一个固定的公钥进行核查，而不是阈值信任政策。 最多64 Ed25519 核查每次引用时，都会有限定的PAE。

四金矢量使用PUBLIC的RFC的8032测试种子；它不是操作键。 `check.py`在Python中独立重建PAE，与OpenSSL的标志，比较冷冻的签名，构建和执行真实的CLI，检查拒绝，运行race/fuzz测试，并在可支配源副本中杀死五个语义变异者。 对每个变异体来说，一个命名的测试断言必须失败； setup/compile 错误不计数。 输出包括命令，退出代码，日志，diffs和源哈希值。 临时的私钥测试文件和已建二进制文件在运行成功后被移除。 运行失败可能会留下公共测试抓痕目录进行诊断。

相关规格：[DSSE协议 v1.0.2](https://github.com/secure-systems-lab/dsse/blob/v1.0.2/protocol.md)，[DSSE 信封](https://github.com/secure-systems-lab/dsse/blob/v1.0.2/envelope.md)，[Go Ed25519](https://pkg.go.dev/crypto/ed25519)，[RFC 8032 测试向量](https://www.rfc-editor.org/rfc/rfc8032#section-7.1)。

此切片不执行Statement/v1上游，challenge/target/freshness，签名信任bundle/current键purpose/revocation，独立使用站点PEP，Witness过程，SQL终结处理或类型送出。 这些仍然是TARGET。 有效签名既不是经过核实的部署，也不是可信的结果证明。
