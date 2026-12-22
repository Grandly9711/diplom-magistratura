# 在KMS之前产生结果授权和确切的有效载荷冻结

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.ru.md) · [English](ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.en.md) · **简体中文**

</details>

<a id="outcome-authority-and-exact-payload-freeze-before-kms"></a>

作者implementation/self-review根据所有者的明确要求；一般和独立的审计仍被推迟。 扩展已接受的 ADRs 证明和准备简介。 这里只支持观测到的`reconciled_absent`。

<a id="authority-and-lifecycle"></a>

## 权威和生命周期

结果键属于`outcome_attestation`，拥有自己的权威ID，时代，修订，范围和撤销历史。 所支持的公钥套件为`ecdsa-p256-sha256-asn1-der`；未来的签名人必须在准确的DSSE PAE的SHA-256上签名，并在此P-256 SPKI下验证返回的ASN.1 DER签名。 这是所选择的线条剖面图，而不是证明某个特定的KMS产品具有互操作性。

PostgreSQL外的Ed25519政策根会标出规范`aprime-outcome-authority/v1`文档。 运行时间验证其实际签名，准确外部标注的envelope/root 摘要，一个注册目标，目的，key/SPKI 摘要，状态，独立的epoch/revision层和有效性。 生产靴子使用与Witness根和私钥区别的根。 信封密钥ID只是一个不可信的提示。 没有进行抓取或密钥发现。

`KeyRef`命名一个经运营商批准的不可移动提供者key/version. 实际提供者identity/endpoint/credential和GetPublicKey通信是未来的适配器门；这个阶段从不跟随别名或引用KMS API。

新的020具有所有者自转的范围化的LOGIN/OID映射和单独的`pipeline_outcome_security`能力。 其管理层API记录了一个政策镜像，并附有修订CAS； root/envelope函证在结构上进行检查，而不是用PostgreSQL进行加密。 运行时间独立检查真正的根签名。 Rotation/scope change/revocation只推进结果纪元。 已撤销的密钥IDs/material无法恢复，包括在另一个权力机构ID下恢复。 Witness /artifact信任状态不通过结果管理更新。

<a id="exact-first-payload"></a>

## 精确的第一个有效载荷

冻结取用现有的独立的CI/plan/work输入和合格的终端证明。 实际root/Witness/body/currentness检查在飞行前进行，并再次在parent/Attempt/evidence/Witness/current-authority锁下进行。 当局负责人SHARE通过COMMIT坚持不懈，将rotation/revocation.释放的快照序列化，提案，摘要字段和历史读物永远不是未来的标志能力。

完整的观测-缺席声明使用单独版本的上游`https://example.invalid/aprime/verified-outcome/v1`，并嵌入精确的权威信封，policy/key/purpose/epoch，request/plan/target/OCI主题和Witness证明。 URI是当地概况标识符，不是公开的registry/ingestion索赔。 仅以备忘的上游从未作为结果签名。

信息`issuedAt`是从第一个提案的一致DB时间中选择一次，而不是终端时间或后来的重试时钟。 Commit保持不变。 一旦一行存在，一个新的过程会重新使用它保存的issuedAt，但在比较字节之前重建并验证所有当前proof/context/authority。 两次独立的飞行前可以选择不同的时间：一次胜出，而冲突的候选人失败；一次明确的后期read/recheck可以回收规范有效载荷。 没有自动重新提交、替换或重新计划。

每Attempt有一个不可改变的有效载荷行 和一个审计事件在解剖学上进行。 准确的DSSE PAE的原载载SHA-256和SHA-256均被SQL保留并独立限制。 等重播放返回无新事件时的 Canonical 第一命令引用。 改变后的有效载荷、权威、证据或上下文不能覆盖它。 Afailed/lost COMMIT 生成无回执；由稳定的Attempt 进行范围检索可以恢复历史精确的字节，缺失的查询不能证明飞行中的回滚。

有效载荷大小为1 MiB，对于现有的DSSE原始；早期的预制仅限3 MiB 捆绑不默默地带入签名配置。 罐头矢量，payload/PAE 哈希值和这里的封闭结构造型轮船。

<a id="separate-gates"></a>

## 分开的大门

本片中不存在KMS证书，KMS呼叫，结果为私钥，签名结果信封，发布或外部的CI成功。 经确认的冻结行本身并不能解决Controller-DB-credential边界。 未来的签名者必须针对独立保留的CI和判决特定的proof/current权限，重新验证冻结的精确字节，拒绝poison/mismatch/expiry，然后才使用单独划定的KMS证书。 在重新试验期间，它绝不能再生有效载荷。 每Attempt个接受的经核实的信封和不确定的KMS回复恢复需要自己的测试。

当前Witness的证明对于freeze/replay仍然必须是新鲜的；历史读作只读于expiry/revocation返回数据之后。 时钟健康，根分布超出精确pins/floors，全DB恢复围栏，多结果algorithms/verdicts，KMS/provider/offline验证器互操作性和出版性仍然开放。 不引入新的Kubernetes呼叫，终端过渡，所有权，重试，持有放行，预算退款或历史NO_EFFECT。 SQL 001 – 019和历史证据保存完好。

格式引用：[Statement/v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)和[DSSE协议 v1.0.2](https://github.com/secure-systems-lab/dsse/blob/master/protocol.md)。

[原始文档](../../../../handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md)
