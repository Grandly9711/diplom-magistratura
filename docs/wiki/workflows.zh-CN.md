# NeGNU SHUE — UML 与工作流程

<details>
<summary>其他语言</summary>

[Русский](workflows.ru.md) · [English](workflows.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [实体](entities.zh-CN.md) · **图解与算法** · [模块目录](modules.zh-CN.md) · [密码机制与镜像准入](cryptography.zh-CN.md)

本页跟随一次发布，说明它如何跨越系统中的权限边界。时序图从上往下阅读，流程图给出判断条件，UML 类图说明这些判断关联哪些数据。[字段名称与含义](entities.zh-CN.md#identifiers)

**目录**

- [组件与写入边界](#layers)
- [UML — 从请求到签名结果](#objects)
- [准入与发送算法](#admission)
- [UML — 单次尝试的状态](#states)
- [UML — 见证采集与结果签名](#proof)
- [验证结果报告及其委托](#signature-policy)
- [历史验证与当前验证算法](#trust)
- [传递签名拒绝与定位网络失败阶段](#delivery)
- [向 Argo CD 发布结果的算法](#publication)
- [删除 CR 时的 Retain 算法](#retain)
- [按用途索引命令](#commands)

<a id="layers"></a>

## 组件与写入边界

```mermaid
flowchart TD
  CI["CI / SecureWorkload"] --> In["准入与 Guard"]
  In --> DB[(OperationStore)]
  DB --> Ex["执行器"]
  Ex -->|Create| API["Kubernetes API"]
  API -->|GET 与 LIST 响应| W["独立见证方"]
  W --> Ev["证据选择与终结"]
  Ev --> DB
  DB --> S["签名服务"]
  K["KMS"] -->|签名| S
  S --> D["DSSE"]
  D --> V["消费方"]
  Pol["策略头与独立下限"] --> V
  D --> P["状态发布组件"]
  P -->|/status| API
```

箭头表示数据流。准入、执行、见证、签名和状态发布分别使用自己的身份。PostgreSQL 保存事务历史。消费方的策略来源和状态下限拥有独立权限及存储。应用服务调用各自用例定义的接口，由 `bootstrap` 层提供外部协议实现。[Go 分层](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md) · [存储接口与适配器](../../internal/adapters/postgresql) · [独立下限](../../sql/checkpointfloor) · [策略头](../../sql/policyhead)

<a id="objects"></a>

## UML — 从请求到签名结果

```mermaid
classDiagram
  direction TB
  class WorkloadOrigin {
    UID
    Generation
    SpecDigest
  }
  class AdmittedOperation {
    OperationID
    PlanID
    ClientRequestID
  }
  class ActionPlan {
    Metadata()
    Precondition()
  }
  class TargetSpec {
    Fields()
  }
  class Effect {
    Identity()
    BeginAttempt()
  }
  class AttemptSnapshot {
    ID
    Number
    State
  }
  class Binding {
    SelectionID
    AttemptID
    EnvelopeDigest
    PodUID
  }
  class Completion {
    SelectionVersion
    PlanDigest
  }
  class FrozenPayload {
    Payload
  }
  class SigningResult {
    AttemptID
    EnvelopeDigest
  }
  WorkloadOrigin ..> AdmittedOperation : AdmitWorkload()
  AdmittedOperation ..> ActionPlan : PlanID
  ActionPlan --> TargetSpec : Metadata
  Effect ..> ActionPlan : PlanID
  Effect "1" *-- "0..*" AttemptSnapshot
  Binding ..> AttemptSnapshot : AttemptID
  Completion --> Binding
  Completion ..> FrozenPayload : Freeze()
  SigningResult ..> FrozenPayload : PayloadDigest
```

实线表示保存的值，菱形表示聚合中保存的一组尝试，虚线表示 ID 引用或处理依赖。`SigningResult` 指 `outcomesign.Result`，`Binding` 指已选定的 Pod 证据。`WorkloadOrigin` 用于 CR 准入路径。通过核对独立取得的记录中的 `OperationID`、`PlanID`、`AttemptID`，可以检查本次尝试是否属于同一计划。[releaseadmission.WorkloadOrigin](../../internal/aprime/application/releaseadmission/service.go#L121) · [plan.ActionPlan](../../internal/aprime/plan/plan.go#L142) · [effect.Effect](../../internal/aprime/effect/aggregate.go#L125) · [podselection.Binding](../../internal/aprime/application/podselection/service.go#L55) · [podfinalization.Completion](../../internal/aprime/application/podfinalization/service.go#L71) · [outcomesign.Result](../../internal/aprime/application/outcomesign/service.go#L46)

<a id="admission"></a>

## 准入与发送算法

```mermaid
sequenceDiagram
  participant C as CI
  participant A as 准入与 Guard
  participant B as OperationStore
  participant E as 执行器
  participant K as Kubernetes API
  C->>A: 请求与独立预期值
  A->>A: 核验发布、目标与当前策略
  A->>B: 提交本项工作的准入记录
  Note over A,B: Guard 决策时已有计划和尝试
  A->>B: 许可指定的尝试
  E->>B: 核验命令并提交一次使用记录
  alt 已确认使用记录并通过写前检查
    E->>K: POST Deployment
    opt 收到响应
      K-->>E: API 响应
    end
  else 写入权限未得到确认
    E->>E: 结束调用并返回错误
  end
```

发布授权先经验证，再持久化准入。Guard 对已有尝试重新核对保存的上下文。有独立约束的 v2 配置还要求独立服务在写入前确认许可已使用。调用传输前的提交若不确定，发送即中止。若可能已经发送但响应丢失，则须读取日志并检查独立观测。[releaseauth.Service.Verify](../../internal/aprime/application/releaseauth/service.go#L193) · [Service.AdmitWorkload](../../internal/aprime/application/releaseadmission/service.go#L185) · [Service.Allow](../../internal/aprime/application/releaseadmission/service.go#L197) · [executor.Service.Execute](../../internal/aprime/application/executor/service.go#L283) · [executor.AuthorizedCommand.Claim](../../internal/aprime/application/executor/service.go#L160) · [发送恢复边界](../../sql/dispatchfence/README.zh-CN.md)

<a id="states"></a>

## UML — 单次尝试的状态

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> reserved: guard_allow
  proposed --> denied: guard_deny
  proposed --> noop: guard_noop
  proposed --> cancelled: cancel_before_dispatch
  reserved --> cancelled: cancel_before_dispatch
  reserved --> executing: dispatch_committed
  executing --> verifying: response_received
  executing --> failed_no_effect: no_effect_proven
  executing --> indeterminate: dispatch_uncertain
  verifying --> succeeded: effect_observed
  verifying --> failed_no_effect: no_effect_proven
  verifying --> reconciled_absent: current_absence_observed
  verifying --> indeterminate: evidence_unavailable
  indeterminate --> indeterminate: observe_or_wait
  indeterminate --> reconciling: reconciliation_started
  reconciling --> succeeded: effect_observed
  reconciling --> failed_no_effect: no_effect_proven
  reconciling --> reconciled_absent: current_absence_observed
  reconciling --> indeterminate: still_unknown
  reconciling --> attention_required: escalate_reconciliation
```

状态名和事件名均为协议中的实际值。例如，`response_received` 进入 `verifying`，此时仍需证据。没有出边的状态表示该 `AttemptID` 已终结。即使后来观测到对象不存在，断言过去没有产生效果仍需另行举证。新尝试的创建资格另行检查。[attempt.Transition](../../internal/aprime/attempt/state.go#L106) · [Effect.BeginAttempt](../../internal/aprime/effect/aggregate.go#L173) · [聚合条件](../../internal/aprime/effect/aggregate.go)

<a id="proof"></a>

## UML — 见证采集与结果签名

```mermaid
sequenceDiagram
  participant W as 见证方
  participant K as Kubernetes API
  participant B as OperationStore
  participant F as Pod 终结服务
  participant S as 结果签名方
  participant M as KMS
  W->>B: 领取任务并记录访问次数
  W->>K: GET / LIST
  K-->>W: 八份原始响应
  W->>W: 核验投影并签署观测
  W->>B: 记录经过核验的见证字节
  F->>B: 重读所选证据与版本
  F->>B: 提交终结结果
  Note over B,S: Freeze 在签名前固定声明字节
  S->>B: 预先记录可能的密钥调用
  S->>M: 对 DSSE 签名输入作签名
  M-->>S: 签名
  S->>B: 验证并保存封装与回执
```

八份响应依次包括 Namespace、ServiceAccount、首次读取的 Deployment、ReplicaSet 列表、Pod 列表、选定的 ReplicaSet、选定的 Pod，以及再次读取的 Deployment。它们覆盖一个观测时间段。验证器将物理 UID、所有者关系和容器与固定模板核对。选择证据、终结、固定字节和签名各有独立权限及回执。签名响应丢失后，读取方通过稳定记录查找已确认的封装。[podobservation.Bundle](../../internal/aprime/application/podobservation/service.go#L104) · [podobservation.Service.Assess](../../internal/aprime/application/podobservation/service.go#L370) · [podselection.Service.Record](../../internal/aprime/application/podselection/service.go#L151) · [podfinalization.Service.Finalize](../../internal/aprime/application/podfinalization/service.go#L126) · [podoutcome.Service.Freeze](../../internal/aprime/application/podoutcome/service.go#L158) · [outcomesign.PodService.Sign](../../internal/aprime/application/outcomesign/pod.go#L73)

<a id="signature-policy"></a>

## 验证结果报告及其委托

读取方提供预期发布与策略。在严格模式下，验证器先确认第二把公钥的授权，再验证同一 DSSE PAE 上的两份签名，随后核对发布观测。密钥不符、作用范围不符或缺签均会被拒绝。

```mermaid
sequenceDiagram
    participant O as 可信操作者
    participant V as Verifier
    participant R as 带有两份签名的报告
    O->>V: 配置和委托
    O->>V: 独立保存的预期发布
    R->>V: DSSE PAE
    V->>V: 核验两份签名
    V-->>O: 历史结论或拒绝
```

[Wiring](../../internal/aprime/bootstrap/podoutcomeverify/run.go) · [AuthenticateEnvelope](../../internal/aprime/adapters/outcomehybrid/verify.go#L113) · [密码机制与镜像准入](cryptography.zh-CN.md#reproduce)

<a id="trust"></a>

## 历史验证与当前验证算法

```mermaid
flowchart TD
  Input["独立预期值与封装"] --> Mode{"验证方式"}
  Mode -->|AsOf| H["在 AsOf 时刻核验签名及证据"]
  H -->|OK| Hist["CISuccess=true, CurrentTrust=false"]
  Mode -->|Current| C["核验时钟、密钥状态与有效策略"]
  C --> V["验证结果，推进独立下限与本地副本"]
  V --> Re{"已确认新鲜度和持久化？"}
  Re -->|是| Yes["CurrentTrust=true"]
  Re -->|否| Err["拒绝"]
  C -.-> Err
  H -.-> Err
```

历史验证所用的时间、信任根和工作预期来自候选报告以外的渠道。当前验证读取可信时钟。独立服务先确认新的下限，随后持久化本地文件并再次核对确认结果。若独立下限领先于本地文件，须显式恢复。已过期、必需策略服务不可用或写入未确认，都会使当前信任验证无法成功。[CLI 模式](../../conformance/podoutcomeverify/README.zh-CN.md) · [podoutcomeverify.Service.Verify](../../internal/aprime/application/podoutcomeverify/service.go#L76) · [outcomecurrent.PodService.Verify](../../internal/aprime/application/outcomecurrent/pod.go#L107) · [checkpointfence.Store.Update](../../internal/aprime/application/checkpointfence/fence.go#L86) · [checkpointfence.Store.Recover](../../internal/aprime/application/checkpointfence/fence.go#L127)

<a id="delivery"></a>

## 传递签名拒绝与定位网络失败阶段

```mermaid
flowchart TD
  Pub["已确认的发布修订"] --> Relay["中继核对状态流并将 pin 入队"]
  Relay --> Q[(Queue)]
  Config{"路由有效？"} -->|是| Select["选择仍在有效期内的 queued 任务"]
  Q --> Select
  Config -->|否| Early["在 Claim 前拒绝"]
  Select --> Claim["确认领取同一修订"]
  Claim --> Open{"读取端凭据有效？"}
  Open -->|否| Attention["传递未获确认"]
  Open -->|是| Get["SOCKS CONNECT → mTLS → GET"]
  Get --> Adopt{"是否有指定修订的回执？"}
  Adopt -->|是| Done["completed"]
  Adopt -->|否| Attention
```

SOCKS 分支对应 `tor_exit_tls`。工作进程加载配置时，在打开队列前检查地址是否为空。读取端本地证书无效时，客户端构造会在 `Fetch` 之前失败，此时任务可能已经领取。路由通过检查后，可从三处观察网络行为。[队列与消费方](entities.zh-CN.md#queue) · [deliveryjob.Run](../../internal/aprime/bootstrap/deliveryjob/run.go#L45) · [ReadFollowConfig](../../internal/aprime/bootstrap/truststatecycle/run.go#L242) · [PodFeedConfig.Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44) · [truststatehttp.NewTorExitClient](../../internal/aprime/adapters/truststatehttp/client.go#L78) · [deliveryjob.RunNext](../../internal/aprime/application/deliveryjob/next.go#L22)

| 观察位置 | 事件 | 能够说明什么 |
|---|---|---|
| 带跟踪的 Go 客户端 | `DNSStart`、`ConnectStart` 和地址 | 启动了名称查询，或尝试连接代理或其他地址。 |
| 本地代理 | 接受 TCP 连接，继而解析 SOCKS CONNECT | TCP 已抵达监听器；要确定请求的目标还须解析请求。 |
| HTTPS 服务 | GET 与 HTTP 字节 | 应用数据已到达处理程序。固定公钥不匹配时，可能出现一次 SOCKS 连接和零次 GET。 |

实验记录区分 `curl/Python` 和 `NeGNU SHUE/Rust` 的参与方。外部客户端与 Go 测试的计数器覆盖不同，`no_reader` 使用 curl。离线 Tor 共识比较单独报告内容是否一致、在 `--at` 时刻的新鲜度，以及 `authority_signatures_verified=false`。判断 P2P 连通性还需要应用层邻居观测、节点运营归属及独立观测者的可用性数据。[TestTorOutcomePublicationRelayAndRunNext](../../conformance/podobservation/tor_delivery_test.go#L46) · [SPKI 实验](../../scripts/security/testdata/spki-lab/run.py) · [共识比较](../../scripts/security/tor_consensus_diff.py) · [测量范围](../security-local.zh-CN.md)

<a id="publication"></a>

## 向 Argo CD 发布结果的算法

**主配置使用 Kubernetes 和 Argo CD。** Argo CD 从 Git 应用 Deployment 和 `DeploymentVerification` 请求。NeGNU SHUE 独立核验发布授权签名、副本状态和每个 Pod 中目标容器的实际镜像，仅写入请求的状态。

[俄文操作指南](../../cmd/negnu/OPERATIONS.md) · [Argo CD 清单](../../k8s/argocd/negnu) · [报告核验](../../internal/aprime/application/argoverify/report.go)

**独立模式。** `SecureWorkload`、Guard 和 Executor 采用独立部署流程。每个 Deployment 只指定一个管理方。

```mermaid
flowchart TD
  A["含 UID 与代数的准入记录"] --> B["核对操作、尝试及封装"]
  R["签名回执"] --> B
  B --> V["历史验证"]
  V --> T{"CR 实例与代数是否匹配？"}
  T -->|否| Stop["停止发布"]
  T -->|是| S["核对状态，有变化时写入"]
  S --> Argo["Argo CD health"]
```

单次发布命令 `run-once` 接受 API 配置和包含已登记数据的目录。发布方读取指定 CR，核查证据后通过 `/status` 子资源写入。再次运行时，若投影相同则无需再次写入。Argo CD 按 CR 代数和状态决定显示内容。签名历史结果的消息带有评估时间。[命令与 API 日志](../secureworkload-status-command.zh-CN.md) · [AdmittedAttempt.Bind](../../internal/aprime/application/podoutcomeverify/publication.go#L61) · [secureworkload.PublishOnce](../../internal/aprime/adapters/secureworkload/publish.go#L36) · [secureworkload.Publisher.Reconcile](../../internal/aprime/adapters/secureworkload/status.go#L93) · [Argo CD 规则](../../k8s/argocd/secureworkload-health.lua)

<a id="retain"></a>

## 删除 CR 时的 Retain 算法

```mermaid
sequenceDiagram
  participant R as Retain
  participant K as Kubernetes API
  participant B as OperationStore
  R->>K: GET 已登记的资源
  K-->>R: UID, resourceVersion, finalizers, deletionTimestamp
  R->>B: 登记信息与最新观测
  B-->>R: 对该计划已提交的决策
  alt add / remove
    R->>K: PATCH 并校验 UID 与 resourceVersion
    R->>K: 下次协调时重新 GET
  else hold
    R->>R: 安排再次读取
  end
```

决策仅针对一个已登记 UID 和计划。若仍有其他组件的终结器，下次 GET 可看到同一 UID 及被保留的键。移除最后一个终结器后，GET 返回 NotFound 可确认资源已删除。授权错误或网络错误会中止读取。Retain 策略保留 Deployment。双副本实验须分别核对首次关闭的次数、其他组件的终结器及应用本身的响应。[workloadretain.Registration](../../internal/aprime/application/workloadretain/retain.go#L18) · [workloadretain.Decision](../../internal/aprime/application/workloadretain/retain.go#L72) · [finalizerController.Reconcile](../../internal/aprime/adapters/secureworkload/finalizer.go#L71) · [finalizerController.patch](../../internal/aprime/adapters/secureworkload/finalizer.go#L141) · [双副本环境与输入](../../k8s/argocd/retain-pair/README.zh-CN.md)

<a id="commands"></a>

## 按用途索引命令

各类命令说明了输入或结果，并可跳转到实际入口。`main.go` 中给出了参数和后续调用的应用模块。操作示例与实验命令见[操作手册](../../RUNBOOK.zh-CN.md)。

**发布准入与平台资格** 按明确提供的预期值验证发布签名及独立签名的平台资格。 [aprime-release-check](../../cmd/aprime-release-check/main.go) · [aprime-platform-verify](../../cmd/aprime-platform-verify/main.go)

**执行变更** 两个执行器配置执行范围受限的 Create。受保护的发送使用独立登记的代理。 [aprime-executor](../../cmd/aprime-executor/main.go) · [aprime-executor-v2](../../cmd/aprime-executor-v2/main.go) · [aprime-dispatch-proxy](../../cmd/aprime-dispatch-proxy/main.go)

**Deployment 观测** 采集原始响应、核验签名并比对字段。v2 投影会处理允许的默认值。 [aprime-witness](../../cmd/aprime-witness/main.go) · [aprime-witness-capture](../../cmd/aprime-witness-capture/main.go) · [aprime-observation-check](../../cmd/aprime-observation-check/main.go) · [aprime-observation-inspect](../../cmd/aprime-observation-inspect/main.go) · [aprime-observation-inspect-v2](../../cmd/aprime-observation-inspect-v2/main.go)

**资源缺失结论** 选择证据并确认观测时资源不存在。后续命令准备、固定、签署和验证这一配置的结果。 [aprime-observation-select](../../cmd/aprime-observation-select/main.go) · [aprime-observation-finalize](../../cmd/aprime-observation-finalize/main.go) · [aprime-outcome-prepare](../../cmd/aprime-outcome-prepare/main.go) · [aprime-outcome-freeze](../../cmd/aprime-outcome-freeze/main.go) · [aprime-outcome-sign](../../cmd/aprime-outcome-sign/main.go) · [aprime-outcome-verify](../../cmd/aprime-outcome-verify/main.go) · [aprime-outcome-verify-current](../../cmd/aprime-outcome-verify-current/main.go)

**Pod 存在性 v2** 采集并评估八份响应，记录所选证据，再单独终结尝试。读取命令提取已提交记录。 [aprime-pod-witness](../../cmd/aprime-pod-witness/main.go) · [aprime-pod-inspect](../../cmd/aprime-pod-inspect/main.go) · [aprime-pod-select](../../cmd/aprime-pod-select/main.go) · [aprime-pod-selection-read](../../cmd/aprime-pod-selection-read/main.go) · [aprime-pod-finalize](../../cmd/aprime-pod-finalize/main.go) · [aprime-pod-finalization-read](../../cmd/aprime-pod-finalization-read/main.go)

**Pod v2 结果** 准备未签名声明、固定字节并请求签名。读取载荷与读取已签发的证明会得到两种不同产物。 [aprime-pod-outcome-prepare](../../cmd/aprime-pod-outcome-prepare/main.go) · [aprime-pod-outcome-freeze](../../cmd/aprime-pod-outcome-freeze/main.go) · [aprime-pod-outcome-read](../../cmd/aprime-pod-outcome-read/main.go) · [aprime-pod-outcome-sign](../../cmd/aprime-pod-outcome-sign/main.go) · [aprime-pod-attestation-read](../../cmd/aprime-pod-attestation-read/main.go)

**消费端验证** 为 Pod 选择历史或当前验证。通用 DSSE 工具单独检查签名与预期摘要。 [aprime-pod-outcome-verify](../../cmd/aprime-pod-outcome-verify/main.go) · [aprime-pod-outcome-current](../../cmd/aprime-pod-outcome-current/main.go) · [aprime-verify](../../cmd/aprime-verify/main.go)

**信任状态分发** 独立的 HTTPS 服务提供签名发布内容。获取与接受操作推进获授权消费方的检查点。 [aprime-trust-state-publish](../../cmd/aprime-trust-state-publish/main.go) · [aprime-trust-state-serve](../../cmd/aprime-trust-state-serve/main.go) · [aprime-trust-state-fetch](../../cmd/aprime-trust-state-fetch/main.go) · [aprime-trust-state-adopt](../../cmd/aprime-trust-state-adopt/main.go)

**Pod v2 发布与读取** 发布方读取拒绝事件，循环对重复读取设定时间上限，消费方接受签名状态。 [aprime-pod-trust-state-publish](../../cmd/aprime-pod-trust-state-publish/main.go) · [aprime-pod-trust-state-publish-until](../../cmd/aprime-pod-trust-state-publish-until/main.go) · [aprime-pod-trust-state-fetch](../../cmd/aprime-pod-trust-state-fetch/main.go) · [aprime-pod-trust-state-follow](../../cmd/aprime-pod-trust-state-follow/main.go)

**任务与调度** 发布方与消费方各有自己的任务。中继传递 pin，工作进程确认交付，调度器定期运行一个已配置的工作程序。 [aprime-pod-trust-state-job](../../cmd/aprime-pod-trust-state-job/main.go) · [aprime-pod-trust-state-delivery-relay](../../cmd/aprime-pod-trust-state-delivery-relay/main.go) · [aprime-pod-trust-state-delivery-job](../../cmd/aprime-pod-trust-state-delivery-job/main.go) · [aprime-v2-delivery-schedule](../../cmd/aprime-v2-delivery-schedule/main.go)

**检查点与恢复** 核对独立下限、读取已保存状态，并在恢复时按单独授权切换服务实例。 [aprime-checkpoint-fenced](../../cmd/aprime-checkpoint-fenced/main.go) · [aprime-floor-recovery](../../cmd/aprime-floor-recovery/main.go)

**CR 生命周期** 发布组件写入已验证的状态。删除时，Retain 核对已登记的对象并处理计划关闭。 [aprime-secureworkload-status](../../cmd/aprime-secureworkload-status/main.go) · [aprime-secureworkload-retain](../../cmd/aprime-secureworkload-retain/main.go)
