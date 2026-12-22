# 运行 Pod 剖面图 v2 – 拟议的决定和合同 diff

<details>
<summary>其他语言</summary>

[Русский](PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.ru.md) · [English](PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.en.md) · **简体中文**

</details>

<a id="running-pod-profile-v2--proposed-decision-and-contract-diff"></a>

现状：**PROPOSED / NOT ACCEPTED / NOT ENABLED IN A′**。 拥有者任务切片5。 现有的已关闭的v1编码器，署名bytes/goldens，消费者，FSM和正式的不变量保持不变。 下面的单独候选脚本是实验，而不是一个被接受的执行者PEP或者证明当前v1运行硬化的Pods的证据。

<a id="selected-exact-policy"></a>

## 选定的确切政策

选择一个小 Linux 创建配置文件，`aprime/deployment-template-bytes/v2`。 它使用一个专用的namespace/enrolled目标，并且精确的是一个运行中的复制品。 没有可选的削弱或任意的Kubernetes场逃生舱门。

| 外地 | v1 AS-IS | Proposed v2 |
|---|---|---|
| 描述歧视者 | v1 仅在当前执行器中 | 明确v2选入，外部绑定schema/profile 摘要 |
| Deployment 复制品 | 可选的、非负式的插图32 | 必需整数1；上界1；0 是一个单独的已退出的问题 |
| 战略 | 不支持的 v1 线条 | 要求完全重现； 命名空间 Pod quota1 |
| Names/labels | 现有的target/label检查 | 准确注册的namespace/name/container/owner； DNS标签名称63； selector/template `app` 平等目标名称 |
| Pod ServiceAccount | 不支持的 v1 线条 | 明确`app-runtime`，单独提供，无资源RBAC，符牌自动挂载=假在SA和Pod上 |
| Pod 特权 | 无法用 v1 线表示 | runAsNonRoot = true，UID/GID10001，RuntimeDefault 秒comp |
| 集装箱特权 | 无法用 v1 线表示 | 明确相同的非根UID/GID，allowPrivilegeEscalation=假，readOnlyRootFilesystem=真，投[ALL]，没有增加capabilities/privileged。 |
| 资源 | 不支持的 v1 线条 | CPU10m/memory16Mi/storage16Mi；限值CPU100m/memory64Mi/storage64Mi，确切的罐头数量 |
| 图像 | 固定的摘要 | 1个独立注册的准确的不可改变image/container； IfNotPresent；无标签分辨率 |
| 增加的Pod投入 | 关闭的v1 字段 | 没有volumes/PVC/Secret/hostPath/projected的符号，env/envFrom，commands/args，init/ephemeral/extra的容器，imagePullSecrets，主机命名空间或runtimeClass。 |

这些保守的资源值可以限定得到批准的微小探测器，而不是任意应用。 较大的工作量需要再审查一次version/policy，而不是在测试失败时扩大限制。 Linux/UID/image兼容性，执行CNI，PSA，录取和配额是明确的平台先决条件，而不是工作量提供的假设。 `app-runtime`必须独立注册，实际注册为SA UID，且无有效的direct/group/cluster补助；娱乐需要重新获得资格。

机读拟体方案为[`profile.schema.json`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/profile.schema.json)。 每个物体都关闭了。 机身本身仍为Kubernetes型Deployment型；其profile/version型在独立签署的授权中，并非未知的Kubernetes型顶级场。 v1没有扩展为接受这些字段。

<a id="exact-bytes-and-affected-consumers"></a>

## 精确字节和受影响的消费者

冻结准确有效的UTF8 创建正文，拒绝BOM，duplicate/null/unknown字段和不支持的类型。 明确v2歧视者下的`SpecDigest = SHA256(exact frozen body bytes)`。 测试夹具编译器使用定型紧凑的JSON；核查器哈希值保留字节，而不是重排调用器输入。 添加security/resource字段会改变正体和摘要。 旧授权，plan/template 哈希值，DSSE PAE，冷冻结果和金币不能被重新使用或更新，以认证新配置文件。

一项公认的实施需要这些不同的修改：

| 边界 | 所需版本更改 |
|---|---|
| CR/spec/intake合同 | 新的闭合配置选择和计划；没有任意的原始 PodSpec 字段；发行器独立绑定 v2 body/schema 摘要 和 准确的 target/artifact |
| Authorizer/release政策 | 在独立的policy/predicate中明确v2 canonicalizationVersion/profile 摘要；保留完整的sourceRevision/configRepository/intentRevision/locator上下文和当前的authority/time检查。 |
| Plan/Guard/capsule | Retain v2 歧义，准确的body/profile 摘要 和当前独立签名的PlatformQualification ID/revision/digest；没有DB-selected 信任锚 |
| 执行者codec/transport | 单独选择的 v2 验证器仅通过合格的策略选择；当前的 ValidateCreate/v1 保持关闭；字节保存 创建和现有的 marker/use/charge/no-retry 规则保持完整 |
| 服务器录用 | 校验直接调用 Mutate 和 调用后的 Controller - 创建的 Pods，而不仅仅是客户端代码；精确的 target/image/SA/security/resources/replica 限制加 命名空间 配额 |
| 观察比对 | 比较所有使用合格default/quantity语义的v2 security/SA/resource字段，而不仅仅是image/name；在录取后检测mutation/injection |
| 运行中 - Pod 观测 | 新定界独立Pod /owner-UID观察profile/capability；目前准确的Deployment - 只有Witness没有默默地给予命名空间 - 宽的Pod /Secret权利。 |
| 结果codec/verifier | 如果要求这些属性，版本的context/profile 承诺；旧的v1 结果不追溯性地断言 Pod 硬化 |
| 平台资格 | 准确的API/admission/CNI/runtime/SA 注册和freshness/rollback政策；3。 unsupported/unknown 先决条件在变异 I/O 之前拒绝发送 |

实际服务器生成的revision/status/default 元数据位于已签名的创建机构之外。 admission/matching投影必须区分允许的服务器簿记和拥有的安全字段。 新的API versions/fields或突变的webhooks需要资质；键入的CEL接受YAML并不是一个闭合的生电线计划的证据。 候选的CEL探测安全领域；一个完全默认的v2 PEP/observer仍然是未来的执行门。

运行时间v2 注册必须具有独立的电流PlatformQualification，绑定命名空间，SA UID，图像，admission/binding/parameter 哈希值，PSA，配额，CNI/runtime 和测试的API 拖力。 Missing/expired/forked/unsupported资格或失败的前提条件意味着没有v2的发送。 不允许返回v1、自动注册、更广泛的证书、跳过验证或budget/TTL增加。 本地标签或成功的Mutate-creditive read 无法对权威进行薄荷。 Dispatch /authority/fencing的变体得到保留；它们的模型影响必须作为实施接受前的明确改进加以审查。

<a id="runnable-candidate-probes"></a>

## 可运行候选探测器

[`probe.py`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe.py)生成一个临时的Ed25519 测试夹具密钥和实际的DSSE PAE签名。 它接受有效机构，然后独立核查16个被禁机构的签字，然后要求政策拒绝。 象征性选择退出的制约被损坏的签名和删除是单独的控制。 仅仅腐蚀一个签名的机构不被视为一项政策测试。 这种单独的拟议有效载荷类型显然是一种实验，没有生产v1 release/dispatch的消费者接受。

[`probe_live.py`](../../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe_live.py)规定单独拥有的命名空间，明确创建-仅Mutate主机，app SA，配额和候选人Deployment /Pod在之前合格的Cilium台的录取政策。 它在绕过客户政策的同时，直接向API提交同样的正确签名的违禁机构，检查明文403，removes/restores 1绑定一个命名的接受控制，然后检查实际运行Pod和运行时间UID/capabilities/token/socket缺位。 经批准的探测器的CMD在其密封的测试夹具图像内；不需要容器指令覆盖或秘密挂载。

遗留的Jenkins政策上游在**不同候选人names/namespace**下复制，附加v2限制。 这并不能使Jenkins配置成为A′发布权限，也不能对已有的签名工作量路径进行限定。 所有私有的signing/token材料仍然是暂时的，没有使用用户集群，强制的cleanup/source漂移失败返回非零。

已编写 Docker - 只有命令和具体观察在候选包的 README/evidence. 初始离线合同探测器通过 16 实际签署了政策负数和 signature/removal 控制。 直播观察单独记录；它们不执行产品中的v2。

<a id="acceptance-still-required"></a>

## 仍需接受

在拥有者接受后，执行版本的ports/codecs/schema/consumer和平台-注册切片，然后对完整的真实的A′路径进行资格审查。 最少：有效的硬化创建； token/foreign SA/root/privilege/host namespaces/Secret/ capability/image/resource/replica 拒绝客户和直接拒绝 API；实际接纳后 Pod；正确签名而不是无效请求； default/quantity和注射-Pod检测；未支持的平台在穆塔特接触前拒绝；没有v1重新解释；现有的Guard/PEP/single-use/freshness/DSSE/floor/no-retry阴性测试仍为绿色。 每个关键清除需要命名为RED，并恢复GREEN。 候选探测器不会关闭这些未来的integration/release门。

[原始文档](../../../../handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md)
