# NeGNU SHUE — Kubernetes 部署验证

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

**概览** · [实体](docs/wiki/entities.zh-CN.md) · [图解与算法](docs/wiki/workflows.zh-CN.md) · [模块目录](docs/wiki/modules.zh-CN.md) · [密码机制与镜像准入](docs/wiki/cryptography.zh-CN.md)

<a id="intro"></a>

## NeGNU SHUE验证什么

**SHUE** 全称为 Service Hosting and Unified Execution（服务托管与统一执行）。

**主配置使用 Kubernetes 和 Argo CD。** Argo CD 从 Git 应用 Deployment 和 `DeploymentVerification` 请求。NeGNU SHUE 独立核验发布授权签名、副本状态和每个 Pod 中目标容器的实际镜像，仅写入请求的状态。

[俄文操作指南](cmd/negnu/OPERATIONS.md) · [Argo CD 清单](k8s/argocd/negnu) · [报告核验](internal/aprime/application/argoverify/report.go)

**PostgreSQL 审计日志。** 可按用户名、事件及四个严重级别调查。[面板](scripts/negnu-panel/README.zh-CN.md) 区分管理员、操作员和审计员权限。签名检查点独立于数据库存储。[配置和信任边界](sql/argoverify-audit/README.zh-CN.md)。

**正在开发** Podman、FreeBSD Jails 与 BastilleBSD 配置以及 P2P 网络服务可用性检查。

**独立模式。** `SecureWorkload`、Guard 和 Executor 采用独立部署流程。每个 Deployment 只指定一个管理方。

本项目前称 A′。现有的 `aprime-*` 命令、签名格式标识符和归档报告中的客户端名称沿用原有拼写。

**目录**

[NeGNU SHUE验证什么](#intro) · [本页术语](#terms) · [一次发布的完整路径](#walkthrough) · [模块与数据归属](#modules) · [入门命令](#quickstart) · [构建与验证](#build) · [如何解读实验结果](#evidence) · [延伸阅读](#resources)

| 读者的问题 | 阅读入口 |
|---|---|
| 为什么收到 Kubernetes 响应后仍需检查？ | [从准入到结果](docs/wiki/workflows.zh-CN.md#admission) |
| 哪些组件可以写入集群、数据库或调用签名服务？ | [模块索引](#modules)和[组件图](docs/wiki/workflows.zh-CN.md#layers) |
| 日志中的标识符对应什么？ | [实体与字段索引](docs/wiki/entities.zh-CN.md#identifiers) |
| 今天还能依赖一份已保存的报告吗？ | [两种验证方式](docs/wiki/workflows.zh-CN.md#trust) |
| 如何运行检查并解读输出？ | [入门命令](#quickstart)与[实验记录](#evidence) |
| 传输保护、发布者签名与结果签名有何区别？ | [TLS、OCI 与双签检查](docs/wiki/cryptography.zh-CN.md) |
| 不知道函数名称时如何找到模块？ | [按任务浏览并定位代码](docs/wiki/modules.zh-CN.md) |

<a id="terms"></a>

## 本页术语

| 术语 | 在NeGNU SHUE中的含义 |
|---|---|
| CI、GitOps、CR | CI 构建并检查应用。Argo CD 从 Git 同步清单。`DeploymentVerification` 资源发起核验请求，结果写入其 `/status` 子资源。[状态发布](docs/wiki/workflows.zh-CN.md#publication) |
| Deployment、ReplicaSet、Pod | Deployment 声明应用模板，ReplicaSet 据此维持所需的 Pod 数量，Pod 中运行容器。见证方核对三者的身份及关联。[观测](docs/wiki/entities.zh-CN.md#witness) |
| DSSE、KMS | DSSE（Dead Simple Signing Envelope）用签名保护载荷类型与精确字节。KMS 是授权签名方调用的密钥管理服务。[结果签名](docs/wiki/entities.zh-CN.md#envelope) |
| mTLS、SPKI | 双向 TLS 中服务器与客户端均出示凭据。SPKI（Subject Public Key Info）是证书中编码公钥的结构。客户端用事先登记的 SPKI 摘要检查服务器密钥。[读取配置](docs/wiki/entities.zh-CN.md#feed) |

<a id="walkthrough"></a>

## 一次发布的完整路径

```mermaid
flowchart LR
  Git --> Argo[Argo CD]
  Argo --> D[Deployment]
  Argo --> Q[DeploymentVerification]
  D --> RS[ReplicaSet] --> P[Pods]
  Q --> W[NeGNU SHUE]
  D --> W
  RS --> W
  P --> W
  W --> S[DeploymentVerification.status]
  S --> Argo
  S --> V[negnu verify]
```

观察者发布有效期不超过 90 秒的签名快照。CI 使用独立取得的请求 UID 和代数运行 `negnu verify`。Argo CD 的 `Synced` 表示已同步，`Healthy` 表示最近一次健康评估通过。

**独立执行流程**

1. **变更前。** 准入组件接收已签名的请求，并独立取得预期目标。逻辑操作标识正在处理的请求，计划规定具体工作，每次尝试有单独的 ID。Guard 的许可绑定这份计划与这次尝试。[请求与计划](docs/wiki/entities.zh-CN.md#intent) · [Service.Allow](internal/aprime/application/releaseadmission/service.go#L197)
2. **写入时。** 执行器在发出变更请求前记录“可能已发送”。响应丢失时，运维人员可以按尝试 ID 查询后续的观测。超时会让结果处于未确定状态。[尝试的状态转换](docs/wiki/workflows.zh-CN.md#states) · [executor.Service.Execute](internal/aprime/application/executor/service.go#L283)
3. **观测后。** 见证方用独立身份读取资源链，对观测作签名。所选尝试的证据通过核验后才可完成终结。随后，独立的结果签名方对已经固定的结果字节签名。[证据的生成顺序](docs/wiki/workflows.zh-CN.md#proof) · [podobservation.Service.Collect](internal/aprime/application/podobservation/service.go#L270) · [outcomesign.PodService.Sign](internal/aprime/application/outcomesign/pod.go#L73)
4. **在读取端。** 将 `ImageID`、`EvidenceReceivedAt` 和 `AsOf` 一起解读。它们分别表示运行时报告的镜像、收到证据的时间和本次评估所针对的时刻。历史结果可以同时出现 `CISuccess=true` 和 `CurrentTrust=false`。依赖当前信任的决策需要当前验证及其检查点回执。[结果字段](docs/wiki/entities.zh-CN.md#verdict) · [podoutcomeverify.Result](internal/aprime/application/podoutcomeverify/types.go#L118)

<a id="текущая-реализация"></a>
<a id="modules"></a>

## 模块与数据归属

主配置中，[观察者](cmd/negnu/observe.go) 读取 Kubernetes，[验证程序](cmd/negnu/main.go) 离线运行。下图展示带操作日志的独立执行流程。

```mermaid
flowchart TD
  Req["签名请求"] --> Gate["计划准入"]
  Gate --> Api["尝试变更 Kubernetes 资源"]
  Api --> Wit["独立读取资源"]
  Wit --> Doc["签名结果"]
  Doc --> Past["指定时刻的验证"]
  Doc --> Now["通过检查点验证当前信任"]
```

箭头表示一次成功结果的形成过程。若发送结果不确定，后续步骤取决于可获得的证据。[失败与恢复路径](docs/wiki/workflows.zh-CN.md#states)

| 职责 | 决策方与跨边界的数据 |
|---|---|
| 领域模型 | 目标、计划、效果和尝试状态机在内存中校验值与状态转换。[目标](internal/aprime/target) · [计划](internal/aprime/plan) · [效果](internal/aprime/effect) · [尝试](internal/aprime/attempt) |
| CI 与发布 | Jenkins 使用限定的角色构建。准入组件按预期上下文核验发布签名。平台资格验证把环境与签名的约束关联起来。[Jenkins](k8s/jenkins) · [CI 观察角色](k8s/ci/observer.yaml) · [releaseauth.Service.Verify](internal/aprime/application/releaseauth/service.go#L193) · [platformqualification.Service.Verify](internal/aprime/application/platformqualification/service.go#L226) |
| 执行与日志 | Guard 校验许可。执行器核验命令与权限，适配器负责发出请求。OperationStore 保存已提交的决策和版本。独立服务限制恢复后的重复发送。[执行器](cmd/aprime-executor-v2) · [代理](cmd/aprime-dispatch-proxy) · [迁移](sql/operationstore/README.zh-CN.md) · [发送约束](sql/dispatchfence/README.zh-CN.md) |
| 观测与证据 | v1 路径描述观测时资源不存在。Pod v2 路径验证目标 Pod 是否存在，选择证据并按该结论的规则终结尝试。[缺失](internal/aprime/application/absencefinalization) · [Pod](internal/aprime/application/podobservation) · [选择](internal/aprime/application/podselection) · [终结](internal/aprime/application/podfinalization) |
| 签名与读取 | 准备阶段固定内容，KMS 适配器调用密钥服务，消费方验证 DSSE 封装、预期值与见证证据。[KMS](internal/aprime/adapters/outcomekms) · [历史验证 CLI](cmd/aprime-pod-outcome-verify) · [当前验证 CLI](cmd/aprime-pod-outcome-current) |
| 传递与恢复 | 发布方提供可读取的签名状态，中继把版本引用放入队列。工作进程将数据交给消费方，消费方独立记录已接受的进度。[调度](cmd/aprime-v2-delivery-schedule) · [传递](docs/wiki/workflows.zh-CN.md#delivery) · [恢复](cmd/aprime-floor-recovery) |
| GitOps 与界面 | 发布组件将结果映射到 `SecureWorkload/status`。Retain 管理自己负责的终结器。Argo CD 显示资源健康状况，终端查看器读取已保存的结果。[发布组件](cmd/aprime-secureworkload-status) · [Retain](cmd/aprime-secureworkload-retain) · [Argo CD](k8s/argocd/secureworkload-health.lua) · [TUI](aprime-tui-cicada/README.zh-CN.md) |

各命令的入口位于 `cmd/`。应用服务定义所需接口，适配器使用 PostgreSQL、Kubernetes、TLS 或 KMS 实现接口。启动时，`bootstrap` 组装具体实现并传入配置、凭据和时钟。[命令](cmd) · [服务](internal/aprime/application) · [适配器](internal/aprime/adapters) · [组装层](internal/aprime/bootstrap) · [导入边界检查](internal/architecture)

<a id="терминальный-журнал-a"></a>
<a id="quickstart"></a>

## 入门命令

```sh
mkdir -p tmp/bin
go -C cmd/negnu build -buildvcs=false -mod=readonly -o ../../tmp/bin/negnu .
tmp/bin/negnu --help
```

在仓库根目录使用 Python 3.12 或更高版本，以纯文本读取一份已保存的实验日志。对照客户端名称与服务器记录的请求数。保存的日志中，`enrolled` 有一次 GET、132 个 HTTP 字节，`other_key` 有零次 GET、零个 HTTP 字节。不带参数运行查看器可打开交互式演示。[输入格式与按键](aprime-tui-cicada/README.zh-CN.md)

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

第二条命令需要 Go、OpenSSL 及项目的 Git 历史。它会构建验证器，并核查两个实验集群的已保存报告。要验证自己的历史结果，依次将信任配置、独立预期文件和 DSSE 封装传给 `aprime-pod-outcome-verify`。在 Bash 中，可用 `set -o pipefail` 在将标准输出传给查看器时保留验证失败的退出状态。[输入格式与退出码](conformance/podoutcomeverify/README.zh-CN.md)

<a id="сборка-и-проверки"></a>
<a id="build"></a>

## 构建与验证

请在 Linux 构建环境中使用清单指定的 Go 版本。第一条构建命令针对根模块的命令。状态发布组件和 Retain 分别作为独立模块构建。[根模块](go.mod) · [发布模块](cmd/aprime-secureworkload-status/go.mod) · [Retain 模块](cmd/aprime-secureworkload-retain/go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
go -C cmd/aprime-secureworkload-retain build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-retain .
```

源代码检查需要一个新的报告目录。加上 `--live-postgres` 可运行五组一次性 PostgreSQL 检查。下方 `--demo` 命令使用本地 Tor 文档。[完整检查的前置条件](docs/testing.zh-CN.md) · [本地安全检查](docs/security-local.zh-CN.md)

```sh
python3 -I -B scripts/check-wiki.py
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/security/tor_consensus_diff.py --demo
```

<a id="локальные-проверки-безопасности"></a>
<a id="evidence"></a>

## 如何解读实验结果

| 来源 | 可以支持的结论 |
|---|---|
| [撤销时间线](docs/trust-revocation.zh-CN.md) | 在已记录的 20 秒窗口实验中，当前信任检查在发布后第 15 秒首次拒绝。独立对照 GET 在第 18 秒取得撤销记录。两个时间分别反映停止确认信任和实际收到撤销的时刻。 |
| [两个 Retain 副本](k8s/argocd/retain-pair/README.zh-CN.md) | 核对计划首次关闭的记录，以及其他组件的终结器是否保留。应用可用性须通过单独访问应用来测量。目标集群需要登记自己的 UID、计划与身份。 |
| [Tor、mTLS 与扫描器](docs/security-local.zh-CN.md) | 该配置读取一个固定的 HTTPS 服务。客户端跟踪连接尝试，代理记录 TCP 和 SOCKS CONNECT，服务器统计 HTTP 请求。已保存共识的一致性反映的是内容。评估 P2P 隔离需要独立应用连接的观测。 |
| [发送模型](formal/dispatchgate/README.zh-CN.md) · [研究范围](docs/AS-IS-TARGET-MATRIX-2026-09-29.zh-CN.md) | TLA+ 在给定的有限配置中检查不变量。Recovery Advisor 属于研究目标。具体部署的可用性和恢复能力需要在相应环境中测量。 |

<a id="структура-и-документация"></a>
<a id="resources"></a>

## 延伸阅读

- [实体参考](docs/wiki/entities.zh-CN.md) · [UML 与算法](docs/wiki/workflows.zh-CN.md) · [操作手册](RUNBOOK.zh-CN.md)
- [包布局设计决策](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md) · [威胁模型](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.zh-CN.md) · [历史资料目录](handoff/ARCHIVE.zh-CN.md)
- [论文实验资料](docs/experiments-for-publication.zh-CN.md) · [本地监测与报告](docs/security-monitoring.zh-CN.md) · [准备双副本部署包](conformance/retainpackage)

[架构决策与测试记录](docs/wiki/records.zh-CN.md)
