# 为冻结的 Pod 结果签名

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

v2 签名方核验独立保存的上下文和 027 中结果的原始字节。028 保存已验证信封和回执，供再次读取。

**如何解读结果**

原始回执标识 P‑256 信封。追加 ML‑DSA 后，外层信封有独立的摘要。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [sign.go · WithSigner](../../internal/aprime/bootstrap/podoutcome/sign.go#L34)

检查或样例 · [check.py · main](check.py#L234)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/podoutcomesign/check.py --help
```

<a id="record"></a>

<a id="present-pod-v2-kms-signing"></a>

## 目前 - Pod v2 KMS 签名

这个选入阶段只标出在新鲜实际的Pod /qualification/current head/outcome权威后，保留了CI验证的精确027 冻结的v2声明。 它增加了028个，并分离了signer/funding能力。 不允许隐含的v1策略，ResourceBinding，拥有的更新，重试该操作，退款或持有释放。 外部的offline/current v2接收仍然是单独的消费门。

一个显著的签注LOGIN/OID/purpose/scope只获得signing/history API和它自己的primary/head证书加上只读主时钟。 其所需的024Controller成员必须提供WITH INHERIT FALSE，SET FALSE；签署APIs拒绝继承或SET-capable Controller成员。 实际LOGIN/OID 注册仍然是强制性的，没有继承请求的发放或收藏读取。 它不能冻结有效载荷、最终确定、自筹资金或进入tables/owner的作用。 私人terminal/proof读取器在新签名器能力下字面上复制了027规则；027功能，API和剖面图保持不变。 KMS令牌只允许一个不可变的版本的read/sign配置。 没有私密的 outcome/Witness/operator 密钥输入运行时间挂载。 测试使用缓存的OpenBao UBI 2.7.2，并配有服务器生成的不可出口的P-256键和TLS1.3/mTLS，从不使用高山或生产证书。

开始在RC锁下重新验证精确的冻结字节，然后在解剖学上执行一个新的写-ahead标记和两个可能的接触。 只有确认的新标记确认允许IO。 完全重新装入当前proof/authority，并在parent/head/budget锁下标记。 单用途不透明符号授权一个明确的GET密钥 元数据 然后在二进制的SHA256(DSSE PAE)上加一个POST符号，精确的公用SPKI并检查不可变版本。 重新检查在HTTP字节之前和远程签名之后，每个TLS握手之后运行。 没有重试、重定向或第三次拨号。

实际返回的DER和完整的DSSE信封被密码验证为SAME冻结字节。 一条规范信封和强制审计事件进行解剖；推迟反向FK防止孤儿接受行。 错误或不确定的接受返回零。 已保存的重播重新验证当前证明和实际的ECDSA没有新的提供者联系方式。 不确定后明确重试使用新的指令，相同的冻结PAE和另一个保守的充电回合。 资金不能 reset/refund 固定时间 1..16 圆桌会议预算。

历史阅读器在丢失acknowledgement/revocation后恢复精确的字节，并标注其历史。 SQL仍然可以接受假签名元数据；实际保存的封装加密必须拒绝。 单是History/DB标签并不能确定CI的成功。 缺失的搜索无法证明回滚。 已过期的选定最后期限拒绝当前签名；不存在终端刷新或有效载荷旋转重写。 主头和外头没有分布式原子transaction/restore护栏。

```sh
aprime-pod-outcome-sign <sign-config.json> <retained.json> <request.json>
aprime-pod-attestation-read <pod-config.json> <attempt-id>
python3 -I -B conformance/podoutcomesign/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.116.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
```

单位测试使用实际的P-256数学而不是明确的内存分类账，而不是真实的SQL或提供者证据。 直播测试由实际的Executor/kind/Cilium/Pod Witness，terminal/freeze，primary/independent PG组成，并真正通过一个受控的mTLS断层边界过境。 代理在响应断层之前向实际提供者转发，并只保留已消毒的digest/version事实。 需要清理和源头针。 命名的突变控制证明了特定的检测，没有完全覆盖或独立接受。 总体审计，制作custody/restore和出版继续开放。

5个新的复制源控制需要完整的GREEN → 命名语义的RED → 完全恢复的GREEN：标记前证明，TLS当前证明，签名后重新检查，实际的ECDSA和准确的PAE 摘要。 以前的v2冻结控制仍然是单独的回归证据。 允许的SQL冷冻字节毒药必须在标记或KMS IO 之前失效。
