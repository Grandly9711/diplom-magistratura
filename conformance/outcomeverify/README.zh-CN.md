# 验证已签名的缺失报告

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

读取方提供独立信任根、预期请求及评估时刻。验证将外层信封与内部见证和作用范围绑定。

**如何解读结果**

真实的 reconciled_absent 结果可输出 JSON 并以 3 退出。签名有效性、CISuccess 与结果类别需分别解读。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [service.go · New](../../internal/aprime/application/outcomeverify/service.go#L57)

检查或样例 · [check.py · main](check.py#L178)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/outcomeverify/check.py --help
```

<a id="record"></a>

<a id="standalone-offline-outcome-consumer"></a>

## 独立的离线结果消费者

```sh
aprime-outcome-verify trust-config.json expected.json envelope.json
```

此只读 CLI 检查现有的已签名的观测- a缺位配置及其嵌入式的ObservationWitness 证明与独立保留的 CI/plan/work. 它只读有界的公共文件。 没有DB/KMS/Kubernetes证书，HTTP客户端，私人根部的签名能力或自动的root/key查询功能被接线。

退出**3**加JSON是有效的`reconciled_absent`索赔，与`CISuccess=false`并列。 退出 **1** 表示 rejected/unavailable 输入和空 stdout； **2**为用法。 本判决没有CI成功退出0。 使用结果语义；观察到的缺位永远不会成功部署，历史的NO_EFFECT 或 重试该操作。

公众`bootstrap/outcomeverify.Config`有：

- `AsOf`：明确可信的评估时间，独立于候选人提供；
- `Scope`：预期的store/cluster/namespace/Deployment/container和endpoint/SPKI针；
- `MaxSnapshotAgeMilliseconds` (1..86400000), `MaxEvidenceAgeMilliseconds` (1..600000);
- `Outcome`：`AuthorityFile`，`StateFile`，`RootPublicKey`，现有根基权威 `Anchor` 输入 `Authority` 字段，以及 `State` 锚；
- `Witness`：`TrustFile`型，`TrustDigest`型，`StateFile`型，`RootPublicKey`型，`State`型主锚。

各别 `State` 锁定修正 `SnapshotID`，`ScopeID`，`ControlDomainID`，`Purpose`，准确 `EnvelopeDigest`，`RootKeyDigest`阳性 `MinimumEpoch`/`MinimumRevision`外部 `RootNotBefore`/`RootNotAfter`。 root字节从明确的PUBLIC KEY PEM文件中读取；内置的root-byte字段，未知的配置，无名和别名拒绝。 结果状态使用其权威根； Witness使用其独立的信任根。 结果和Witness根源必须不同。

[`state.schema.json`](state.schema.json)描述公共一键状态 DTO。 其精确的Go字段顺序JSON字节在DSSE中以payloadType `application/vnd.aprime.offline-trust-state.v1+json` 表示根号。 版本为`aprime-offline-trust-state/v1`。 `epoch`属于该目的信托领域；2。 `revision`属于它的快照流。 使用时状态必须活跃。 每个州必须指定准确的外部 authority/Witness 捆绑和密钥 摘要。 没有通过信封提示来选择关键材料或授权。

Root/status出版物是独立的运营商责任。 CLI不从DB valid/accepted行制造快照，无法在此只读配置图中发现看不见的撤销或保持较新的地板。 外部绑定的hashes/floors和单独的根签名使候选人无法选择自己的旧快照。 降级的外部配置本身是消费者的保证之外。 Scope/key旋转和阈值恢复需要单独的协议。

`expected.json`是`outcomepreparation.Expected`：完全独立的CI上下文，work/template和确认的terminal/plan版本的针头。 查看候选人前先给Retain。 Bootstrap恢复JSON-omitted的意向。Template从独立的Work。Template。 它从未复制过结果中预期的principal/client/revision / artifact/target/transport。 准确的上下文，单一不可变的OCI主题，目标，所期望的template/artifact，plan/Attempt身份，权威和终端绑定都必须全部匹配。

消费者认证原始的ECDSA/DSSE字节BEFORE解析语句，然后只接受准确的当前版本的规范剖面。 它在外部扎根的公共信任下重新验证实际嵌入的Witness Ed25519，包括相同的认证有效载荷，签名摘要，challenge/Attempt/exact目标，保留响应体摘要和404状态语义。 KMS-authenticated received_at 和挑战窗口在 AsOf 外部检查。 信息Controller issuedAt和Witness observedAt不能更新证据。

所申报的发行人举证年龄政策必须符合消费者的独立限额。 拥有的PG基线使用300000 ms；它的1分钟的挑战和30-second状态的快照进一步封顶了这个套房的实际间隔。 配有60000 ms的消费者有意拒绝这种更广泛的发行商政策，即使挑战很短。 明确选择外部政策。

结果包括`AsOf`，`EvidenceReceivedAt`，独家的`ValidUntil`，判决，未知效果历史，身份，payload/envelope 摘要和两个都属于快照 IDs/revisions/digests/epochs. 它描述了在那个命名的时间的信任。 在同一AsOf重播相同的历史公共投入是决定性的；这并不能建立当前壁点信任，活的缺席，当前最新的DB回合，全球接受-信封的独特性或Kubernetes因果关系。 出版物和其他判决仍然是分开的大门。

在普通的Docker中，没有阿尔卑斯山，使用明确的缓存工具的Run：

```sh
python3 -I -B conformance/outcomeverify/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B conformance/outcomeverify/mutate.py --output /new/evidence/mutants
python3 -I -B conformance/outcomeverify/mutate_cli.py \
  --output /new/evidence/cli-mutant --public /new/evidence/live/consumer
```

实验室将现有的制片人组成，而不对其测试夹具的助手进行子分类。 一个实际授权的执行器 Create，Witness GET 404 和标记支持的KMS 结果准备一个真实输入。 其根操作员随后会创建公共的快照，并故意使**已签名的 KMS**向量畸形。 这些额外的签名是生产标记协议外的对抗性测试夹具联系人，明确单独报告。 没有私钥或令牌输入证据或消费者。 第一次消费者运行只使用公共挂载和`--network none`。 所有生产商PG/kind/OpenBao服务随后在最终positive/negative消费矩阵运行前关闭。 成功的校验仍然返回代码 3，从未成功 CI。

[决定和边界](../../docs/wiki/records/handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.zh-CN.md).
