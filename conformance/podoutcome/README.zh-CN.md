# 特定镜像的 Pod 结果

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

检查读取 Create 的完成记录并复核 Pod 证据和平台资格，将精确目标、镜像与观测绑定到预期发布。

**如何解读结果**

字段匹配说明观测结果。镜像发布者的身份需由 Kubernetes 独立的准入策略核验。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Details](../../internal/aprime/application/podoutcome/service.go#L113)

检查或样例 · [check.py · main](check.py#L219)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/podoutcome
```

<a id="record"></a>

<a id="present-pod-v2-unsigned-outcome-and-pre-kms-freeze"></a>

## Pod v2 未签名结果和KMS前冻结

此选择只创建配置文件获得`succeeded / fields_match / unknown / unbound`从026个合格完成并实际重新验证准确的Pod证明，物理平台资格，新鲜的独立头和保留CI/plan. 它授予不拥有ResourceBinding，拥有更新，重试该操作，hold/budget发布，KMS签名，发布或外部的CI成功。

v1观测到的缺失payload/policy/SQL001 – 026保持闭塞状态。 新027拥有独立的policy/event/head/payload表，一个明确的结果能力和一个终端阅读器。 根签名的 `aprime-outcome-authority/v2` DSSE 策略只授权 `https://example.invalid/aprime/verified-outcome/present-pod/v2`。 实际的Ed25519根校验标定了一个P-256 SPKI/immutable未来供应商版本。 结果根独立地纳入资格单键配置； DB 策略镜像无法提供可信任的根。 没有读取私有结果键。

Prepare 构建一个不写字的脱落的不透明候选人。 冻结重新装入主质RC parent/terminal/selected/latest-round/Witness信任和结果头锁并重复实际核查。 精确的字节对称，最终的journal/original 回执，只创建体，artifact/target/physical集群，完整的CI/plan和呼叫器终端版本必须匹配。 原选中的截止日期仍然是上限；不批准新发送 租约。 为未来的外部核查人保留了准确认证的资格信封，而不改变其签名格式。

一份未署名的报表和一份DSSE PAE 摘要 每份Attempt是不可改变的，在解剖上带有强制性审计事件。 第一提案修正了信息issuedAt；重放使用存储的时间和规范第一指令。 另有候选人拒绝。 不确定的COMMIT打印无回执。 一个单独的稳定-Attempt历史阅读器在撤销之后恢复精确的字节，没有当前的批准或自动重报。

SQL 是，这是 元数据不是Ed25519，是说..。 一个DB-only假的succeeded/wrong-key证明必须失败实际的preparation/freeze. A授权的SQL编剧仍然可以存储具有正确新哈希值的星形等效的非星形字节；这样的一行仍然不可信。 `VerifyFrozen`重建了新鲜实际的proof/policy/retained CI的预期字节，并拒绝在未来的KMS引用之前有任何中毒的byte/hash/context。 仅储存的摘要 从未授权签名；此切片中不存在签名端口。 即将到来的KMS成分必须叫那个警卫，只签了确切的PAE。 Primary/head当局没有分布式原子交易或恢复栅栏。

```sh
aprime-pod-outcome-prepare <freeze-config.json> <retained.json> <request.json>
aprime-pod-outcome-freeze <freeze-config.json> <retained.json> <request.json>
aprime-pod-outcome-read <pod-config.json> <attempt-id>
python3 -I -B conformance/podoutcome/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.111.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podoutcome/mutate.py --output <new-controls>
```

单位测试在明确的内存分类账上构成真实的签名；之后没有活财产。 拥有的现场测试由真实的Executor/kind/Cilium/Pod Witness /terminal和独特的outcome/head LOGIN组成。 仅使用缓存的被绑定的Debian Docker资产。 Cleanup/source清单是强制性的。 8个复制源控制需要完整的GREEN → 命名语义的RED → 恢复完整的GREEN。 这些发现和作者的包裹并不构成独立的接受或覆盖证明。

封闭语句的图案和准确的payload/PAE金向量在此目录中发布。 代码文档来自保存的活性-03公共实验室数据；仅重编码检查序列化，从未出现过当前资格或接受。 仍然有证据的窗口：一个已过期的选定期限拒绝新的冻结或未来的签名核查。 无法自动刷新终端观测、有效载荷替换、权威旋转重写或晚期KMS重试。

封闭的v2计划包括`i2p_destination_tls`。 编码器和独立解码器在请求和终端上下文中需要相同的公认配置。 在`conformance/podobservation`中，离线的I2P 测试夹具冻结了合格路线，并将签注人的确切信封传递给仅公钥消费者。 拒绝案件包括不匹配的剖面图，合格目标以及签名的Witness路由。
