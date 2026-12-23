# NeGNU SHUE · 模块目录

<details>
<summary>其他语言</summary>

[Русский](modules.ru.md) · [English](modules.en.md) · **简体中文**

</details>

[首页](../../README.zh-CN.md) · [密码机制与镜像准入](cryptography.zh-CN.md)

请按用途选择条目。每篇文章说明决定、数据及结论边界，并链接至实现与验证材料。三份已固定哈希的原始文件另附导读。

**主配置使用 Kubernetes 和 Argo CD。** Argo CD 从 Git 应用 Deployment 和 `DeploymentVerification` 请求。NeGNU SHUE 独立核验发布授权签名、副本状态和每个 Pod 中目标容器的实际镜像，仅写入请求的状态。

[俄文操作指南](../../cmd/negnu/OPERATIONS.md) · [Argo CD 清单](../../k8s/argocd/negnu) · [报告核验](../../internal/aprime/application/argoverify/report.go)

**独立模式。** `SecureWorkload`、Guard 和 Executor 采用独立部署流程。每个 Deployment 只指定一个管理方。

<a id="admission"></a>

## 准入与执行

- [发送许可契约](../../conformance/dispatchgate/README.zh-CN.md) — 可执行契约通过工厂调用登记、标记和使用许可的接口，日志记录合法转换的顺序。
- [执行一次 Create](../../conformance/executor/README.zh-CN.md) — 执行器将预期命令与保存的尝试核对，重新验证策略，在写入前提交许可使用记录，然后才授权传输层调用一次 API。
- [关联准入与执行](../../conformance/executorjoin/README.zh-CN.md) — 实验将已准入工作从授权和 Guard 推进到 SQL 准备、预留、标记及消耗许可。被测试的 Create 使用原计划和会话配置。
- [在一次性 Kubernetes 中执行 Create](../../conformance/executorkind/README.zh-CN.md) — 此配置对独立 Kubernetes API 和 OperationStore 运行准入与执行器，观测将一次执行请求与 API 的实际响应关联。
- [执行器策略与会话](../../conformance/executorpolicy/README.zh-CN.md) — 验证方重新核对签名策略与独立登记的会话，端点身份及可信密钥由运维方给出。
- [带平台资格验证的执行器](../../conformance/executorqualified/README.zh-CN.md) — v2 执行器使用相互独立的策略信任根和物理平台资格信任根，核对模板、会话和所选路由的有效策略。
- [在 kind 中验证具备资格的 Create](../../conformance/executorv2kind/README.zh-CN.md) — 本地集群、PostgreSQL OperationStore 与独立有效策略源共同参与一次 v2 执行。物理平台与组件版本应以报告为准。
- [Kubernetes 更新和字段所有权](../../conformance/kubernetes/README.zh-CN.md) — 初次 Create 后，套件检查转为服务端应用更新的前置条件。对象身份和字段管理者共同约束允许的变更。
- [平台资格核验](../../conformance/platformqualification/README.zh-CN.md) — 操作者按预先登记的身份及有效期核对平台声明。核验后的绑定供后续合格执行使用。
- [从发布授权到准入和 Guard](../../conformance/releaseadmission/README.zh-CN.md) — 授权器核验签名发布许可并保存上下文。接收方将其与自身请求核对，Guard 在签发许可前再次检查计划和尝试。
- [接收前验证发布授权](../../conformance/releaseauth/README.zh-CN.md) — 验证方读取冻结的 DSSE 信封与预期发布上下文，将目标与镜像绑定到独立登记的密钥。
- [允许的 v2 运行 Pod 模板](../../conformance/runningpodv2/README.zh-CN.md) — 检查解码 Create 请求体，按版本约束核对容器、ServiceAccount 和镜像，供后续观测与该模板比较。
- [派发许可的形式模型](../../formal/dispatchgate/README.zh-CN.md) — 模型状态包含参与者、标记及许可消费情况。TLC 在指定配置边界内遍历状态转换。
- [Running Pod v2 配置提案](archive-guides/running-pod-proposal.zh-CN.md) — 提案规定资源模板、容器字段及 ServiceAccount 约束。其模式与示例展示当时讨论中的契约变更。
- [独立的派发日志锚点](../../sql/dispatchanchor/README.zh-CN.md) — 独立主库保存许可日志已确认的最新位置。下一次派发时，代理将该锚点与当前状态核对。
- [锚点恢复登记库](../../sql/dispatchcontinuity/README.zh-CN.md) — 登记库保存锚点实例标识，并在恢复期间暂停新的 Create。恢复运行前操作者核对日志、锚点和登记库状态。
- [一次性派发许可](../../sql/dispatchfence/README.zh-CN.md) — 代理发送 HTTP Create 前，在独立数据库确认一次性许可。该记录在 OperationStore 恢复后仍可标识原操作。
- [派发暂停角色](../../sql/dispatchgate/README-SUSPENDER.zh-CN.md) — 该迁移在基础 gate 上增设独立的暂停角色，其操作只影响指定范围的准入状态。
- [SQL 派发准入存储](../../sql/dispatchgate/README.zh-CN.md) — 存储记录参与者、标记状态及许可消费，转换时核对参与者范围和实例身份。

<a id="states"></a>

## 状态与恢复

- [确认观测时资源缺失](../../conformance/absencefinalization/README.zh-CN.md) — 控制器根据当前请求、目标和有效期重新核验选中的缺失证据。终结记录将尝试与该证据绑定。
- [从 PostgreSQL 读取尝试历史](../../conformance/attemptpg/README.zh-CN.md) — 读取器按工作标识重放已保存的事件。查询服务返回效果版本和指定尝试的状态。
- [尝试存储契约](../../conformance/attemptstore/README.zh-CN.md) — 测试套件取得独立存储的工厂，通过同一接口提议新尝试、读取状态，并检查响应不确定后的恢复。
- [创建首次执行尝试](../../conformance/initialattempt/README.zh-CN.md) — 事务持有者提供复合工作键和预期版本。SQL 函数仅为历史为空的效果创建 Proposed 记录。
- [首条记录的 PostgreSQL 适配器](../../conformance/initialpg/README.zh-CN.md) — Go 适配器通过 database/sql 将首次尝试提案传给 PostgreSQL。测试使用专门的写入角色核对结果。
- [依据 Pod 证据结束尝试](../../conformance/podfinalization/README.zh-CN.md) — 终结器读取已选中的 Pod 存在证据，针对 Create 再次核验。合格匹配才可记录 verifying → succeeded。
- [记录不确定的派发结果](../../conformance/uncertainattempt/README.zh-CN.md) — 外部效果尚无法确定时，SQL 函数将首次尝试从 Executing 转为 Indeterminate 并记入日志。
- [经 PostgreSQL 写入不确定状态](../../conformance/uncertainpg/README.zh-CN.md) — 适配器把预期版本与未完成工作的范围传入 SQL，调用方得到写入指定尝试转换的结果。
- [从结果不明的写操作中恢复](../../conformance/uncertaintyflowpg/README.zh-CN.md) — 应用流程将读取、条件写入和 PostgreSQL 复读结合起来，同时核对操作与尝试版本。
- [写入尝试的上下文和权限](../../conformance/writecontext/README.zh-CN.md) — 函数锁定复合键上下文，核验登录权限、当前租约与操作的活动状态，之后才能依据已确认上下文写入。
- [PostgreSQL 审计日志与外部检查点](../../sql/argoverify-audit/README.zh-CN.md)
- [NeGNU SHUE 面板与操作员权限](../../scripts/negnu-panel/README.zh-CN.md)
- [OperationStore 迁移链](../../sql/operationstore/README.zh-CN.md) — OperationStore 保存操作、尝试版本、证据、任务和 SecureWorkload 登记。编号迁移规定写入方和允许的转换。

<a id="proof"></a>

## 观测与证据

- [验证 DSSE 字节](../../conformance/dsse/README.zh-CN.md) — 验证器从可信来源取得 Ed25519 公钥、预期类型和摘要，核验 DSSE 预认证编码上的签名并返回刚验证的原始字节。
- [核验 PostgreSQL 终结记录](../../conformance/finalizationpg/README.zh-CN.md) — 工厂向契约测试提供真实 PostgreSQL 连接，读取器从一致快照恢复终结记录及见证信息。
- [终结读取契约](../../conformance/finalizationstore/README.zh-CN.md) — 同一场景套件通过应用接口读取终结记录，不同工厂让内存模型与 PostgreSQL 接受相同预期的检查。
- [PostgreSQL 读取一致性](../../conformance/finalizationstore/postgresql/README.zh-CN.md) — 这个简化实验分离读写事务，检查在所选隔离级别下可见的版本组合。
- [独立观测 Deployment](../../conformance/observation/README.zh-CN.md) — 见证方收到挑战值，经 mTLS 读取 Deployment 并签署快照。另一进程使用自己的数据库身份验证已存字节。
- [将观测与请求匹配](../../conformance/observationmatch/README.zh-CN.md) — 检查器读取已签名的观测与独立保留的请求，核对范围、目标与时限后才分类结果。
- [选择见证证据](../../conformance/observationselection/README.zh-CN.md) — 服务从已检查的候选观测中选出合格证据，为一次尝试保存提案，供后续读取者引用。
- [冻结结果字节](../../conformance/outcomefreeze/README.zh-CN.md) — 控制器验证观测缺失证据及密钥授权后，保存 Statement 原始字节和签名输入摘要，供签名方稍后读取。
- [准备未签名的声明](../../conformance/outcomepreparation/README.zh-CN.md) — 服务读取合格终态并复核见证和原始 CI 上下文。输出含谓词类型及待签 Statement 的字节。
- [为观测缺失结果签名](../../conformance/outcomesign/README.zh-CN.md) — 签名方读取本次尝试已冻结的 Statement，调用登记的 OpenBao 密钥版本，并在持久化前验证返回的 ECDSA 签名。
- [Pod 见证方观测了什么](../../conformance/podobservation/README.zh-CN.md) — 见证方沿 Deployment → ReplicaSet → Pod 核对归属并读取容器和镜像标识。验证方将观测与挑战值和 CI 请求绑定。
- [特定镜像的 Pod 结果](../../conformance/podoutcome/README.zh-CN.md) — 检查读取 Create 的完成记录并复核 Pod 证据和平台资格，将精确目标、镜像与观测绑定到预期发布。
- [为冻结的 Pod 结果签名](../../conformance/podoutcomesign/README.zh-CN.md) — v2 签名方核验独立保存的上下文和 027 中结果的原始字节。028 保存已验证信封和回执，供再次读取。
- [带版本的 Pod 证据选择](../../conformance/podselection/README.zh-CN.md) — 选择器将合格观测与尝试及选择版本绑定。后续阶段可按已存引用重读精确证据。
- [从 SQL 构建读取投影](../../conformance/readprojection/README.zh-CN.md) — 一次查询从一致的 PostgreSQL 快照获取文档，Go 解码器从中重建目标、计划及尝试。
- [解码终结快照](../../internal/adapters/postgresql/finalizationcodec/README.zh-CN.md) — 解码器读取完整存储 JSON 文档，并通过构造函数重建目标、计划和尝试。调用方得到完整快照。
- [PostgreSQL 终结读取器](../../internal/adapters/postgresql/finalizationreader/README.zh-CN.md) — 组合入口向读取器提供连接池和预期存储身份。一次查询按工作键载入完整文档，再交由解码器。

<a id="trust"></a>

## 信任判定

- [独立检查点下限](../../conformance/checkpointfloor/README.zh-CN.md) — 消费方将本地检查点的序号和摘要与独立 PostgreSQL 主库核对，在发出结果前确认两份副本均已推进。
- [恢复检查点服务](../../conformance/floorrecovery/README.zh-CN.md) — 切换前，运维方暂停写入，将登记清单与独立保存的头部和下限核对，并为新实例配置专属身份。
- [撤销后的当前信任](../../conformance/outcomecurrent/README.zh-CN.md) — 消费方验证撤销发布并保存已接受的检查点。随后查询时，在评估时刻核对证据年龄与密钥状态。
- [验证已签名的缺失报告](../../conformance/outcomeverify/README.zh-CN.md) — 读取方提供独立信任根、预期请求及评估时刻。验证将外层信封与内部见证和作用范围绑定。
- [独立验证 Pod 报告](../../conformance/podoutcomeverify/README.zh-CN.md) — 读取方预先提供信任根、预期任务和 AsOf。混合模式要求同一 Statement 具备 P‑256 和 ML‑DSA‑44 签名，并有独立根签署的委托。
- [为两种角色发布禁用事件](../../conformance/podtruststate/README.zh-CN.md) — 结果签名授权事件与见证密钥撤销事件进入独立流。发布内容绑定用途、版本及密钥身份。

<a id="delivery"></a>

## 状态传输

- [服务器密钥固定实验室归档](archive-guides/spki-bundle.zh-CN.md) — 实验使用同一可信 CA 为同一名称签发的两份证书，仅改变服务器密钥；处理程序记录实际解密的 HTTP 字节。
- [传输实验的归档证据](archive-guides/bundle-verification.zh-CN.md) — 这些记录保存针对 d15004d3 快照的本地测试参与方、工具版本及观测结果，每条 JSONL 对应一种场景。
- [撤销信息传递队列](../../conformance/deliveryjob/README.zh-CN.md) — 中继将指定修订加入某一消费方的队列。工作进程选择仍有效的任务，领取成功后才获得提交报告的令牌。
- [跟踪已签名信任状态](../../conformance/truststatecycle/README.zh-CN.md) — 工作进程在时间预算内尝试发布或读取。消费方将响应绑定到登记流并检查版本推进。
- [传输单个已签名的信任状态](../../conformance/truststatedelivery/README.zh-CN.md) — 配置固定 HTTPS 服务、服务器密钥和读取方凭据。Open 成功后，Fetch 经选定路由获取并提交发布内容验证。
- [信任状态发布任务](../../conformance/truststatejob/README.zh-CN.md) — outbox 事件在同一事务中为登记流创建任务。工作进程读取标识和版本以准备发布。
- [签发禁用事件](../../conformance/truststatepublish/README.zh-CN.md) — 发布方读取 SecurityOperator 事件并核对数据流用途，将签名状态与事件绑定供登记的读取方访问。
- [隔离传输实验室设计](../../handoff/TRANSPORT-LAB-2026-11-12/README.zh-CN.md) — 方案规定虚拟机角色、Tor/I2P 路由及观测点。验收计划说明如何分别记录客户端、网关和 HTTPS 服务的行为。
- [本地调度器和读取器容器](../../scripts/docker-delivery/README.zh-CN.md) — 调度器与工作进程分别获取配置和明确的端点。前者安排传输任务，后者处理登记的数据流与接收方。
- [本地 mTLS 与 SPKI 固定实验室](../../scripts/security/testdata/spki-lab/README.zh-CN.md) — 驱动选择客户端和服务器，在保留名称和 CA 时更换服务器密钥，并收集代理和 HTTPS 观测。NeGNU SHUE客户端还会记录固定密钥不符。

<a id="publication"></a>

## GitOps 状态

- [Argo CD 如何读取发布健康状态](../../conformance/gitopshealth/README.zh-CN.md) — SecureWorkload 保存请求代数、已观测代数和证明引用。健康规则先对照对象和条件的代数，再显示状态。

<a id="retain"></a>

## 删除与 Retain

- [Retain 构建溯源](../../handoff/retain-2026-11-27/README.zh-CN.md) — 清单将 Git 快照、模块版本、迁移文件及实测 Retain 包关联起来，验证记录对应特定摘要。
- [两份 Retain 控制器副本](../../k8s/argocd/retain-pair/README.zh-CN.md) — 两个 Deployment 使用不同证书处理同一登记对象与计划。控制器关闭准入并仅移除自身的终结器。

<a id="layers"></a>

## 架构与原始资料

- [CI 观察者的权限](../../conformance/ciscope/README.zh-CN.md) — 独立角色可读取 Deployment `ci-demo/app`。测试将该 GET 的成功结果与越出权限范围的拒绝进行对照。
- [架构决策时间线](../coordination/README.zh-CN.md) — 早期计划记录文档当时的阶段、验收条件与待决事项。每项主张可追溯到对应协议与代码变更。
- [初始架构的重建](../../handoff/README-HANDOFF.zh-CN.md) — 该历史指南串联了留存的 CLI 快照、数据库重建与 GitOps 决策。命令是否适用取决于其日期和修订版。
- [决策与历史验证记录目录](../../handoff/README.zh-CN.md) — 目录按日期及问题关联决策、报告和 Git 快照，帮助区分设计要求和实测结果。

<a id="commands"></a>

## 运维工具

- [终端结果查看器](../../aprime-tui-cicada/README.zh-CN.md) — 操作者选择一条 JSONL 事件。界面显示来源、类别及原始信任、传输或 Retain 字段。未提供输入时会打开演示。
