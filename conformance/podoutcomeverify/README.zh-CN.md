# 独立验证 Pod 报告

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

读取方预先提供信任根、预期任务和 AsOf。混合模式要求同一 Statement 具备 P‑256 和 ML‑DSA‑44 签名，并有独立根签署的委托。

从独立来源准备 `CONFIG`、`EXPECTED` 和 `ENVELOPE`。`AsOf` 指定历史评估时刻。将 `ImageID`、`PodUID`、观测时间和 `EnvelopeDigest` 与输入核对。历史核验成功仍为 `CurrentTrust=false`。若要求第二份签名，请在可信 `CONFIG` 中选择严格模式并登记公开委托。实时评估还需要当前状态源和检查点。

**如何解读结果**

历史核验成功时 CISuccess=true、CurrentTrust=false。删除、损坏或替换必需签名都会导致拒绝。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [run.go · ReadConfig](../../internal/aprime/bootstrap/podoutcomeverify/run.go#L70)

检查或样例 · [check-mldsa44.py · invoke](check-mldsa44.py#L17)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

需要 go.mod 指定的 Go 版本、支持 ML‑DSA‑44 的 OpenSSL 和 Git 归档证据。CLI 构建方法与拒绝条件见密码机制一文。

```sh
python3 -I -B conformance/podoutcomeverify/check-mldsa44.py --verifier tmp/bin/aprime-pod-outcome-verify
```

<a id="record"></a>

<a id="independent-present-pod-v2-outcome-consumer"></a>

## 独立现成-Pod v2 结果消费者

`aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE`只读有界公共文件。 它认证了实际的P256/DSSE BEFORE语句解码，然后检查独立的准确的CI/plan/terminal/work/node/head/qualification针头，实际的Witness和平台Ed25519，保护的Pod投影和原始的回执 / challenge/deadline. 单独签署的purpose/root状态必须在明确的`Trust.AsOf`状态下是活跃的和新鲜的；签名人issuedAt不能续签证明。 只接受不变的present-Pod/v2 `succeeded / fields_match / unknown / unbound`配置。

exit0+`CISuccess=true, CurrentTrust=false`描述在明确评估时间提出的确切请求。 它是在命名根/ 快照 下的历史知识，而不是当前壁点信任，因果关系，所有权，无效果，新的约束或重试权限。 错误给出退出 1 和空 stdout；uservation 2。 V1缺损配置及其单独的非成功CLI保持不变。

公共`bootstrap/podoutcomeverify.Config`包含：

- `Version="aprime-pod-outcome-consumer/v2"`;
- `Trust`：现有的公用scope/AsOf/limits，结果authority/root/state文件针头，独立根植的Witness bundle/state针头；4。
- `Qualification`：`RootPublicKey` PEM路径，独立的`Anchor`和完整的`Expected`物理的spec/binding/separate-key 注册。

预期输入是完整的独立保留 `podoutcome.Expected`：CI 上下文，plan/terminal 版本和 `Pod` work/node/head/qualification. 电话 JSON-omitted 意向。模板从保留中恢复 Pod.Work。温和的。 不从候选人中构建预期值或根。 内置根字节，credentials/endpoints/unknown字段，无效且模糊的别名拒绝。

`aprime-pod-outcome-current verify CONFIG EXPECTED ENVELOPE`还需要新鲜的初级mTLS读取一个独立的主动政策头和一个单独的地板CAS，Linux 检查点的持久性和处理壁时点样本。 精确头被重新检查为before/after加密，并在持续后进行。 没有配置AsOf，offline/static-floor倒置，KMS/OperationStore/Kubernetes能力存在。 exit0包括`Outcome.CISuccess=true, CurrentTrust=true`和确认的`Checkpoint` 回执。 这意味着在报告时间有新的、已知的信任，而不是对隐形撤销或分布式多权威快照的了解。

与`AsOf`，`ValidUntil`和`CurrentTrust`并列读取`EvidenceReceivedAt`和`ImageID`。 目前的CLI在`Outcome`下筑巢这些田地。 被拒绝的核查有错误退出，结果无结果。 本地延迟的撤销实验在两种模式中重复使用相同的签名信封。 第二次检查用两个存档组群的公开报告对历史CLI进行运行，每个组群都有自己的保留根和预期目标。 [命令和观察](../../docs/trust-revocation.zh-CN.md)

目前的配置有`Version="aprime-pod-outcome-current/v2"`，`CheckpointDirectory`，最初独立保留`Floor`，`Verification`(上面的公开配置与AsOf，omitted/zero)，`FloorAuthority`服务/化身和`Database`，以及`HeadAuthority.Pin`加一个独特的`Database`。 每个连接修正IP/port/name/LOGIN/TLS； PG * 环境输入拒绝。 运行时只有楼层写作机和政策头阅读器TLS键，没有outcome/Witness/root 私钥或符号。 预拨的0700 检查点有0600 lock/head.json； missing/corrupt状态从未初始化自身。 现有的v1 checkpoint/floor和签署的密钥状态格式作为数据协议被重新使用，从不作为v1验证器。

`... adopt CONFIG PURPOSE PUBLICATION`坚持实际签署的否认，独立于outcome/head的有效性。 `... recover CONFIG`需要单独注册的只读地板回收LOGIN。 Adoption/recovery出口0为行政性，而非CI成功。 丢失的远程 CAS COMMIT 返回0；远程可能位于前方，本地状态没有静态修复，校验不能重复盲的 CAS。 明确的回收只复制了确认无误的正面。 已知的拒绝在过期后和旧配置后继续拒绝；恢复本地缓存不能降低外部层。

生产根 custody/distribution，活性 refresh/new-key 注册，全floor/head-authority 恢复，墙钟完整性仍为独立的大门。 V2 SecurityOperator - 到- 快照 发布在此不添加；根签名的v2状态 provisioning/delivery 是一个独立的义务。 目前的核查使用了已知的新鲜快照，而不是OperationStore accepted/status的断言。 Pod的事实描述了一个有界限的八读间隔，而不是原子或运行时间的测量。 一般审计仍然推迟。

Docker跑者会以一个标记背面的v2签名和一个独立的消费者组成真正合格的Executor/kind/Cilium/Witness/PG/OpenBao UBI。 恶意测试夹具之上的额外有效外签字是明确操作者KMS重签，而不是生产标记的发行。 目前测试使用不同的初级floor/head证书，真实丢失的COMMIT和明确的recovery/rollback/deny案例。 然后，所有服务在仅限公用网络-无离线矩阵之前停止。 强制清理和源头针头不得放弃。 命名源控件使用完整的GREEN → 命名语义 RED → 完整恢复的GREEN，不是覆盖索赔。

```sh
python3 -I -B conformance/podoutcomeverify/check.py --output <new-directory> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet <owned-unused-subnet> \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podoutcomeverify/mutate.py --output <new-directory>
```

<a id="экспорт-квитанции-из-operationstore"></a>

### 从OperationStore出口的回执

在准备新的公众简介时，签名者角色所有者可以读取之前接受的尝试ID认证。 一个单独的新的配置目录预置`config.json`，`expected.json`和公共材料。 以下命令中，`$reader_profile`属于数据库证书持有人，`$attempt_id`取自预期作品。 改名只使用代码0进行。

```sh
aprime-pod-attestation-read "$reader_profile" "$attempt_id" > "$profile/receipt.pending" &&
    mv "$profile/receipt.pending" "$profile/receipt.json"
```

书记官用`Historical=true`和`Attestation.Replayed=true`检查整个JSON，将签名的信封与预期的工作联系起来，并将文件所有字节的SHA-256与最终字符串翻译一起钉上。 对于以前保存的平坦的回执签名，也支持按其原始字节进行注册。 出版商接收公开目录，独立存储摘要注册及自己的Kubernetes API简介。 [阅读团队](../../cmd/aprime-pod-attestation-read/main.go) · [审查两个档案读物](test-registration.py)

<a id="сохранение-и-восстановление-публикации"></a>

### 保存和恢复出版物

一个注册将历史的Pod v2结果与一代`SecureWorkload`联系起来。 在准备中，操作员从一个独立存储的封装副本中指定了`Target`与字段的`ClusterIdentity`，`Namespace`，`Name`，`UID`和整数的`Generation`，以及`EnvelopeDigest`。 检查了前三个目标领域，以便开展预期行动。 UID的所有权和这一操作的产生由运营商决定。 在档案实验中，Kubernetes API将UID和生成给予测试资源。

公共简介目录必须包含`config.json`，`expected.json`和`receipt.json`。 每次运行时都应允许公共密钥的路径和在配置中签名的文档。 第一个命令在信任的环境中注册时执行，它有一个以前准备的绑定文件和自由退出路径。 第二个是在回收期间进行的。 举例来说，命令是在一次性容器内运行的。

```sh
aprime-pod-outcome-verify --prepare-registration "$profile" --binding "$binding" > "$profile/registration.json"
aprime-pod-outcome-verify --registered "$profile" --pin "$enrolled_pin"
```

在成功准备后，运营商保留了准确的字节。`registration.json`并通过独立保护配置将其传递到SHA-256物种`sha256:<64 строчных hex-символа>`出版社。 重启时，`enrolled_pin`会从此配置中取出。 平覆盖宣言结尾处一行的翻译。 替换绝对路径，`AsOf`时间，或格式化三个输入文件中的任何一个，都需要单独注册。 取代最独立的针头超出了经验范围。

| 步骤。 | 什么消费者支票 | 可观察到的结果 |
|---|---|---|
| 筹备 | 预期工作、独立根基、DSSE、元数据、回执和历史评估时间 | stdout包含一个显示版本的`aprime-secureworkload-publication/v1`，其值为`Binding`，`ConfigDigest`，`ExpectedDigest`，`ReceiptDigest` |
| 新进程 | 先是披针宣言，然后是三个文件的相同字节的SHA-256，它将拆解。 然后在报告上签字，并将报告与行动联系起来。 | 代码为0和JSON，配有`Target`，`StoredAt`和`Outcome`。 `Outcome.CurrentTrust=false`的历史成果。 |
| 回执、目标或估计时间变化 | 与独立保存的字节进行比较 | 代码 1，诊断信息用 stderr，空 stdout |
| 注册与文件一致，但签名被损坏 | 保存的信封的加密校验 | 代码 1，空 stdout |

从工程根部重复，运行`sh conformance/gitopshealth/run-docker.sh`。 `pod-publication-registration`步骤从Git历史中提取公共数据，并通过对每次验证分别进行的过程触发CLI。 步骤`secureworkload-envtest`措施`PUT /status`调用局部API并重读对象。 最初的`aprime-pod-outcome-verify CONFIG EXPECTED ENVELOPE`模式也包含在阳性对照中。 [测试 CLI](test-registration.py) · [Kubernetes API的经验](../gitopshealth/README.zh-CN.md)

<a id="регистрация-по-попытке-operationstore"></a>

### 为在OperationStore的尝试进行登记

要注册`aprime-secureworkload-publication/v2`版本，受信任方收集5个公开条目。 每个条目都为核查提供了单独的基础。

| 档案。 | 来源和核查 |
|---|---|
| `config.json` 和 `expected.json` 键 | 预先登记的密钥、历史核查时间和预期工作，包括集群、目的、意图、计划、运作、效果和尝试。 |
| `attempt.json` | 在LOGIN接收下，从`pipeline_api.read_secureworkload_attempt(intent_id, revision, attempt_id)`接收1个JSON。 包含第一个采用的UID和生成，摘要规格，释放解析度和尝试操作的归属。 |
| `release-envelope.json` | DSSE分辨率的精确字节，其签名在接受时得到验证。 他们的SHA-256通过037出口的`Operation.ReleaseEnvelopeDigest`验证。 |
| `receipt.json` | 从一个单独信任的订阅者频道中完成 stdout `aprime-pod-attestation-read`。 需要使用`Historical=true`和`Attestation.Replayed=true`。 核查者检查Pod结果的签名，自己的摘要，Attempt的ID和时间。 |

在环境内部，有一个工作人员小组，在`profile`中具体说明已编制的目录。 `registration.next`路径被设计为在新目录中运行。 在成功验证后，将摘要宣言保存在安全的出版商配置中。 对于新进程，`enrolled_pin`取自此配置。

```sh
aprime-pod-outcome-verify --prepare-store-registration "$profile" > "$profile/registration.next" && mv "$profile/registration.next" "$profile/registration.json"
aprime-pod-outcome-verify --registered "$profile" --pin "$enrolled_pin"
```

重新启动后，核查者重新确认所有5个输入的字节，输出接受输出时的绑定值，并检查所签结果。 带有运算符绑定的v1配置文件使用之前的格式。 A组和B组材料可以核查商定的签名和交叉档案时的故障。 UID和这些档案控制中的生成设置了本地的测试环境。 [CLI 检查](test-registration.py) · [新的开发银行的经验](../releaseadmission/README.zh-CN.md#попытка-принятой-операции)
