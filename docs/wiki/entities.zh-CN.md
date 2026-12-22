# NeGNU SHUE — 实体参考

<details>
<summary>其他语言</summary>

[Русский](entities.ru.md) · [English](entities.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · **实体** · [图解与算法](workflows.zh-CN.md) · [模块目录](modules.zh-CN.md) · [密码机制与镜像准入](cryptography.zh-CN.md)

等宽字体的名称可在 JSON 或 Go 源码中检索。类型链接指向声明，方法链接指向作出相应决定的位置。以下各条目以一次获准的容器发布为例。[实体关系 UML 图](workflows.zh-CN.md#objects)

**目录**

- [如何关联不同记录中的标识符](#identifiers)
- [变更目标 — TargetSpec](#target)
- [发布意图与请求来源](#intent)
- [操作、计划与效果](#plan)
- [尝试、Guard 许可与发送](#attempt)
- [平台资格与授权依据](#qualification)
- [见证任务与签名观测](#witness)
- [选定证据与终结记录](#selection)
- [固定载荷、DSSE 封装与签名回执](#envelope)
- [谁决定必须使用哪种算法](#signature-policy)
- [读取端的预期值与结果](#verdict)
- [OperationStore、事务与回执](#storage)
- [密钥状态、检查点与独立下限](#checkpoint)
- [发布、传递任务与报告令牌](#queue)
- [读取端身份与传输路由](#feed)
- [状态发布与 Retain 的生命周期](#gitops)
- [日志条目与终端查看器](#viewer)

<a id="identifiers"></a>

## 如何关联不同记录中的标识符

| 字段 | 它回答的问题 | 核对位置 |
|---|---|---|
| `ClientRequestID` / `OperationID` | 接纳了哪个请求，对应哪项逻辑操作？ | [releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [effect.Identity](../../internal/aprime/effect/aggregate.go#L15) |
| `EffectID` / `AttemptID` | 计划执行哪项动作，当前调查的是哪一次尝试？ | [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) |
| UID / `generation` / `resourceVersion` | 是否为同一 CR 实例、同一代期望状态？上次读取的版本是否仍可用于本次写入？ | [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) |
| `DeploymentUID`, `ReplicaSetUID`, `PodUID`, `ImageID` | 实际观察到哪条资源链以及哪个运行时镜像？ | [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118) |
| `SnapshotID` / `Revision` / `Sequence` | 哪条密钥状态流、该流的哪次发布、消费方自身已推进到哪一步？ | [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) |

<a id="target"></a>

## 变更目标 — TargetSpec

发起方给出集群标识、命名空间、API 版本、资源种类、资源名称和容器名称。例如，不同命名空间内名为 `release` 的资源是两个目标。构造函数校验 Deployment 目标的格式，计划保存完整目标值。物理 API 身份与连接凭据在平台登记时另行核验。[目标字段](../../internal/aprime/target/spec.go) · [target.New](../../internal/aprime/target/spec.go#L43) · [platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59)

<a id="intent"></a>

## 发布意图与请求来源

发布从 CI 独立保存的预期值和已签名的发布授权文档开始。准入上下文把意图与目标及精确的请求数据关联起来。验证方核对可信签发者、有效时间及预期内容。准入时使用先前保存的文档，事务确认后生成回执。请求上的签名本身不能说明镜像已经运行。[releaseadmission.Context](../../internal/aprime/application/releaseadmission/service.go#L78) · [releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185)

若请求来自 Kubernetes 自定义资源 `SecureWorkload`，`WorkloadOrigin` 会记录其 UID、代数、请求 ID 和规格摘要，便于把后续读取与首次准入对应起来。同名 CR 被重新创建后具有新的 UID，需要单独绑定。[准入迁移](../../sql/operationstore/036_secureworkload_intake.sql) · [releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121)

<a id="plan"></a>

## 操作、计划与效果

**操作**汇总已接纳请求对应的逻辑工作。**计划**固定变更种类、精确目标、源数据引用及前置条件。创建资源要求有目标缺失的观测。更新模型要求对象的 UID、所有者和已读版本与绑定记录一致。能构造更新计划说明领域模型支持该表达；具体执行覆盖范围需查看相应配置的实验。[plan.Metadata](../../internal/aprime/plan/plan.go#L42) · [plan.NewCreate](../../internal/aprime/plan/plan.go#L162) · [plan.NewUpdate](../../internal/aprime/plan/plan.go#L182) · [Executor v2 实验环境](../../conformance/executorv2kind)

**效果**表示要实施的动作，同一动作的各次尝试共用一段历史。其标识关联操作、效果和不可变计划。开始尝试或接纳事件会产生新版聚合。可以凭身份和历史区分首次尝试、条件允许的后续尝试以及同一命令的重放。领域模型自身不执行网络写入。[effect.Identity](../../internal/aprime/effect/aggregate.go#L15) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173)

<a id="attempt"></a>

## 尝试、Guard 许可与发送

`AttemptSnapshot` 记录一次有编号的尝试。状态说明协议到目前为止能对结果作出什么判断。发送前，Guard 核对尝试、观测和决策。执行器用当前许可核验具体命令，并在调用 API 前持久化“可能已发送”的标记。恢复时可据此判断是否需要核对已有结果。收到服务器响应后进入验证阶段。[effect.AttemptSnapshot](../../internal/aprime/effect/aggregate.go#L99) · [releaseadmission.GuardRequest](../../internal/aprime/application/releaseadmission/service.go#L92) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160)

`indeterminate` 保留结果的不确定性。`reconciled_absent` 记录观测当时对象不存在。`failed_no_effect` 需要证据证明本次尝试在历史上没有产生效果。后续处理所依据的事实因状态而异。[完整状态转换](workflows.zh-CN.md#states) · [uncertainty.Service.Record](../../internal/aprime/application/uncertainty/service.go#L93) · [attempt.Transition](../../internal/aprime/attempt/state.go#L106)

<a id="qualification"></a>

## 平台资格与授权依据

平台资格文档是对物理平台及其评估条件的签名声明，包含 API 身份与服务器密钥、命名空间和 ServiceAccount 的 UID、目标容器和镜像。独立提供的 ID、修订号与摘要用来锁定具体文档。密钥、环境或有效期变化时须重新核验。正在运行的 Pod 状态由见证方提供。[platformqualification.Target](../../internal/aprime/application/platformqualification/service.go#L59) · [platformqualification.Service.Verify](../../internal/aprime/application/platformqualification/service.go#L226) · [资格检查](../../conformance/platformqualification)

<a id="witness"></a>

## 见证任务与签名观测

`Challenge` 将任务与具体工作及到期时间绑定。见证方用只读权限查询 Deployment、ReplicaSet 和 Pod，`Bundle` 保留相应原始响应。签名消息同时绑定任务、当前策略版本和平台资格。接收方保存原始字节及接收时间。[podobservation.Challenge](../../internal/aprime/application/podobservation/service.go#L71) · [podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Collect](../../internal/aprime/application/podobservation/service.go#L270)

评估时重新检查签名并提取受保护字段，核对资源所有者关系、UID、容器状态、运行时 `ImageID` 和预期镜像。结果说明观察到了哪些对象。要确认这些对象是由该请求创建的，还需要独立的因果证据。[podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [Pod 投影检查](../../internal/aprime/adapters/observationprojection/pod.go) · [podoutcomeverify.WitnessProof](../../internal/aprime/application/podoutcomeverify/types.go#L35)

<a id="selection"></a>

## 选定证据与终结记录

`Binding` 保存选择 ID、尝试 ID、签名字节的摘要、物理 UID、资格与有效期，用于以后准确指明选中的证据。`Completion` 将该证据关联到操作与尝试的终结记录、计划数据及 CI 上下文。终结服务在持锁期间重新评估证据并校验预期版本。事务结果未确认时，调用方可用稳定 ID 读取已保存的结果。[podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126)

<a id="envelope"></a>

## 固定载荷、DSSE 封装与签名回执

终结后，系统生成描述结果的 in-toto 声明。`Freeze` 固定本次尝试对应的精确字节。签名服务使用这一载荷，记录 KMS 调用并核验返回的签名。DSSE 封装包含载荷类型、Base64 编码的载荷及签名。读取方按自身登记信息选择可信密钥。摘要用于标识字节，真实性由签名验证确认。[podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomefreeze.FrozenPayload](../../internal/aprime/application/outcomefreeze/service.go#L63) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73) · [KMS 适配器](../../internal/aprime/adapters/outcomekms/openbao.go)

签名回执把签发结果与尝试和固定字节关联起来。发布方还要与独立读取的准入记录及目标 CR 核对。其他尝试的回执无法满足该绑定，应当被拒绝。[outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [发布登记](../../conformance/podoutcomeverify/README.zh-CN.md)

<a id="signature-policy"></a>

## 谁决定必须使用哪种算法

操作者在读取报告前选择验证模式。经典模式使用授权文档中的 P‑256 公钥。严格模式增加独立的 ML‑DSA‑44 根及其签署的委托。两种模式都验证同一 Statement 的精确字节，外层信封的摘要不同。 [Enrollment](../../internal/aprime/adapters/outcomehybrid/verify.go#L36) · [DelegationInput](../../internal/aprime/adapters/outcomehybrid/verify.go#L64) · [密码机制与镜像准入](cryptography.zh-CN.md#signature)

<a id="verdict"></a>

## 读取端的预期值与结果

可信方在打开候选报告前提供 `Expected`，其中固定终结记录、计划、版本、上下文和 Pod 预期数据。历史验证器在指定的 `AsOf` 时刻核验外层签名、原始见证证据及平台资格。`EvidenceReceivedAt` 是证据接收时间，`ValidUntil` 限定本次判断的时间上限。`CISuccess` 表示该请求的条件得到满足。历史验证的 `CurrentTrust` 保持为 `false`。[podoutcome.Expected](../../internal/aprime/application/podoutcome/service.go#L46) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [podoutcomeverify.Result](../../internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="storage"></a>

## OperationStore、事务与回执

OperationStore 是执行端的工作账本，关联准入、计划、尝试版本、证据选择及签名字节。应用代码取得按角色限定的接口。事务在持锁状态下比对预期版本，并一起提交相关变更。回执标识已经确认的记录。若提交确认响应丢失，可按稳定 ID 读取已保存状态。独立核验需要原始签名字节。[迁移与不变量](../../sql/operationstore/README.zh-CN.md) · [已准入尝试](../../sql/operationstore/037_secureworkload_attempt.sql) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

在恢复配置中，发送许可历史、发送日志的锚点以及授权服务实例的登记分别保存在独立存储中，从而可将恢复副本与独立保存的锚点核对。消费方则有自己的密钥状态检查点。这些记录分别回答“命令是否允许发送”与“读取方已接受哪份签名密钥状态”。[发送门控](../../sql/dispatchgate/README.zh-CN.md) · [发送授权日志](../../sql/dispatchfence/README.zh-CN.md) · [日志锚点](../../sql/dispatchanchor/README.zh-CN.md) · [实例登记](../../sql/dispatchcontinuity/README.zh-CN.md) · [消费方检查点](#checkpoint)

<a id="checkpoint"></a>

## 密钥状态、检查点与独立下限

结果签名方与见证签名方各有独立的状态流。检查点的 `Head` 保存两份签名状态及序号，`Floor` 在独立恢复域中将序号与摘要、消费方登记关联。另一个对象 `podobservation.Head` 标识执行器当前有效的策略。当前验证器在持久化检查点前后，重复核对该策略、时钟及已提交的状态。[outcomecurrent.Head](../../internal/aprime/application/outcomecurrent/types.go#L30) · [outcomecurrent.Floor](../../internal/aprime/application/outcomecurrent/types.go#L47) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [有效策略](../../internal/aprime/application/podobservation/service.go)

恢复旧的本地文件后，独立下限能够发现序号倒退，或发现同一序号上摘要不同。恢复流程重新验证签名状态后才持久化确认的副本。若两个恢复域同时回滚，则超出这项检查的覆盖范围。[outcomecurrent.PodService.Adopt](../../internal/aprime/application/outcomecurrent/pod.go#L79) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127) · [撤销实验](../trust-revocation.zh-CN.md)

<a id="queue"></a>

## 发布、传递任务与报告令牌

`DeliveryPin` 指明一项签名拒绝的用途、流、修订号、纪元、摘要和有效窗口。中继把这些元数据写入已独立登记的消费方队列。`Scope` 固定服务实例、检查点、登记与状态流。因此，同一修订号在两个队列中仍可区分。[truststatepublish.Event](../../internal/aprime/application/truststatepublish/event.go#L10) · [outcomecurrent.DeliveryPin](../../internal/aprime/application/outcomecurrent/delivery.go#L12) · [deliverydispatch.Relay](../../internal/aprime/application/deliverydispatch/relay.go#L46) · [deliveryjob.Scope](../../internal/aprime/application/deliveryjob/service.go#L25)

`Status` 记录 `queued`、`claimed`、`completed` 等处理状态。选中有效任务后，已提交的 `Claim` 向工作进程返回私有报告令牌。完成任务要求有回执证明该消费方确实前进。`attention_required` 会留下可查记录。任务状态及回执用于确认传递完成，当前信任则由单独的结果验证确定。[deliveryjob.Status](../../internal/aprime/application/deliveryjob/service.go#L49) · [deliveryjob.Claim](../../internal/aprime/application/deliveryjob/service.go#L87) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22) · [传递算法](workflows.zh-CN.md#delivery)

<a id="feed"></a>

## 读取端身份与传输路由

数据源配置选择一个 HTTPS 来源和一种访问方式：直连 mTLS、经 SOCKS 的 Tor，或经 SAM 的 I2P。在 Tor 配置中，路由摘要绑定 HTTPS 端点与代理的数值地址，`CADigest` 固定 CA 文件，`CredentialDigest` 固定读取端自身叶证书的 DER。TLS 握手校验服务器的固定公钥。SOCKS 地址为空会在领取任务前导致配置读取失败。读取端证书有效期在构造客户端时及连接之前检查。[PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [PodFeedConfig.Open](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L68) · [TorFeedConfig.open](../../internal/aprime/bootstrap/truststatedelivery/tor.go#L34) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78)

<a id="gitops"></a>

## 状态发布与 Retain 的生命周期

`PublicationTarget` 指定用于发布的集群、资源名、UID 和代数。发布组件把独立取得的操作与尝试记录同签名回执核对，重复历史验证后生成 `status` 更新。Argo CD 读取此投影。所显示的评估时间属于该份签名结果。[podoutcomeverify.PublicationTarget](../../internal/aprime/application/podoutcomeverify/publication.go#L19) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [Argo CD 健康规则](../../k8s/argocd/secureworkload-health.lua)

`Registration` 将已准入的 UID 与计划、数据库及 API 组绑定。`Observation` 记录刚读取的 CR，包括版本、删除状态和本控制器的终结器是否存在。数据库提交决策后返回 `Decision`。控制器更新元数据时需带上 UID 和 `resourceVersion`，并保留其他组件的终结器。独立回执把首次关闭关联到计划与操作。应用可用性须通过实际访问应用测量。[workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Observation](../../internal/aprime/application/workloadretain/retain.go#L55) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [数据库迁移 039](../../sql/operationstore/039_secureworkload_finalizer.sql)

<a id="viewer"></a>

## 日志条目与终端查看器

查看器把 JSON 或 JSONL 输入转换为 `Record`，供屏幕或纯文本模式显示。可以在两种模式打开同一份记录，对照参与方、事件和计数器。签名、当前信任及计划关闭的判断来自原始报告的签发组件。CI 应保留验证器的退出状态。[Record](../../aprime-tui-cicada/aprime_tui.py#L59) · [main](../../aprime-tui-cicada/aprime_tui.py#L953) · [输入示例](../../aprime-tui-cicada/transport.jsonl)
