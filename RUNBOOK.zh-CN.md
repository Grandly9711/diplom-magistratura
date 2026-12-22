# NeGNU SHUE – 本地 测试环境 命令和协议

<details>
<summary>其他语言</summary>

[Русский](RUNBOOK.ru.md) · [English](RUNBOOK.en.md) · **简体中文**

</details>

<a id="a--команды-и-протоколы-локальных-стендов"></a>

[系统审查](README.zh-CN.md) · [爱森思手册](docs/wiki/entities.zh-CN.md) · [图表和算法](docs/wiki/workflows.zh-CN.md)

以下是前README实验的详细指令和描述。 要复制，检查概况，审计和投入与相应的测试环境报告。 您可以开始熟悉使用 [绘图](README.zh-CN.md#modules) 的当前模块。

**SHUE** 全称为 Service Hosting and Unified Execution（服务托管与统一执行）。

**主配置使用 Kubernetes 和 Argo CD。** Argo CD 从 Git 应用 Deployment 和 `DeploymentVerification` 请求。NeGNU SHUE 独立核验发布授权签名、副本状态和每个 Pod 中目标容器的实际镜像，仅写入请求的状态。

[俄文操作指南](cmd/negnu/OPERATIONS.md) · [Argo CD 清单](k8s/argocd/negnu) · [报告核验](internal/aprime/application/argoverify/report.go)

**正在开发** Podman、FreeBSD Jails 与 BastilleBSD 配置以及 P2P 网络服务可用性检查。

该项目是DSTU根据各州独立证人对Kubernetes应用部署结果进行核查的大师工作。

**独立模式。** `SecureWorkload`、Guard 和 Executor 采用独立部署流程。每个 Deployment 只指定一个管理方。 [SecureWorkload 接收控制器俄文指南](cmd/aprime-secureworkload-intake/OPERATIONS.md)介绍了如何生成 Git 请求、监听 Kubernetes 资源、通过网关 041 使用 `plan` 准备草案、配置 Argo CD 示例、运行 Podman 测试及编译 FreeBSD 程序。

准备两份SecureWorkload Retain，运行一个本地图像，配置和在Docker中的表单检查。

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

[两个复制包和目标测试环境输入](k8s/argocd/retain-pair/README.zh-CN.md) · [证明来源和Retain的4次运行](handoff/retain-2026-11-27/README.zh-CN.md)

当您的 测试环境 配置文件准备好时，请使用 独立 注册。 指定注册文件和三个带有公开文件的目录，用于API两个复制件和一个共同数据库。 在创建秘密前可以检查。 [目录的组成和结果的含义](k8s/argocd/retain-pair/README.zh-CN.md#сверка-профилей-с-регистрацией)

```sh
python3 -I -B k8s/argocd/retain-pair/check-profiles.py "$ENROLLMENT" "$PUBLIC_API_A" "$PUBLIC_API_B" "$PUBLIC_DB"
```

<a id="терминальный-журнал-a"></a>

## NeGNU SHUE终端日志

打开工程根的演示文稿。 带有标准库的Python 3.12 + 足以运行。

```sh
python3 -I -B scripts/negnu.py
```

要在纯文本中读取保存的 curl/Python 日记，请读

```sh
python3 -I -B scripts/negnu.py --plain --input aprime-tui-cicada/transport.jsonl
```

NeGNU SHUE命令组装完毕后，可以将历史检查stdout传递到日记。 这里，`config`，`expected`和`envelope`是审计师的三个输入文件的路径。 在巴什语中，`pipefail`省去了传送器状态中核查组的错误。

```bash
set -o pipefail
tmp/bin/aprime-pod-outcome-verify "$config" "$expected" "$envelope" | python3 -I -B scripts/negnu.py --input -
```

您可以通过相同的输入读取JSONL解决方案Retain。 信托卡显示初始检查的方式和时间。 观众完成代码是指阅读报告。 [报告格式、管理和专题](aprime-tui-cicada/README.zh-CN.md)

<a id="текущая-реализация"></a>

## 正在执行

| 组件 | 准入点和边界点 |
|---|---|
| Release 授权和Guard | `aprime-release-check`检查发布信封。 通过在[释放](conformance/releaseadmission/README.zh-CN.md)中单独进行规模呼叫，实施招生和Guard |
| 执行者v2 | `aprime-executor-v2`，更改Kubernetes 之前的单个准入 |
| 保护恢复 | `aprime-dispatch-proxy` 和保护创建的独立权限日志。 [部署和复原](sql/dispatchfence/README.zh-CN.md) |
| ObservationWitness | `aprime-pod-witness`，独立读取和签名观察，由 Running Pod 操作 |
| 结果 | `aprime-pod-outcome-freeze`和`aprime-pod-outcome-sign`，精确字节固定和通过KMS签名 |
| 使用方 | `aprime-pod-outcome-verify` 用于离线测试，`aprime-pod-outcome-current` 具有独立的地板 |
| 信任状态 | `aprime-pod-trust-state-job`，`aprime-trust-state-serve`，`aprime-pod-trust-state-delivery-relay`和`aprime-pod-trust-state-delivery-job run-next`等 互联网档案馆的存檔，存档日期2014-09-02。 [v2 自动发送](handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md) 和 [时间表Docker Compose](scripts/docker-delivery/README.zh-CN.md) 键 |

独立模式下，OperationStore 036 将意图关联到 `SecureWorkload` 的 UID 和代数。迁移 037 提供尝试信息，网关 041 准备计划草案。主配置使用 `DeploymentVerification`，尚需使用实际运行的 Argo CD 和 Kubernetes 控制器开展端到端测试。 [移徙](sql/operationstore/README.zh-CN.md) · [SQL和CR接受权](sql/operationstore/036_secureworkload_intake.sql) · [合并](docs/wiki/records/handoff/PROJECT-STATUS-2026-11-11.zh-CN.md)

`SecureWorkload`状态的公布及其在Argo CD中的显示，在部署前可以核实。 在一次性Docker容器中，NeGNU SHUE检查存档的DSSE，回执记录和生成资源绑定。 测试环境验证对`spec`和`/status`的单独权利，并将9个快照从Kubernetes API转让给CLI Argo CD。

```sh
sh conformance/gitopshealth/run-docker.sh
```

载有结果的目录在发射时显示。 用于签名结果的`Healthy`信息表示历史验证的时间。 当前信任评价`aprime-pod-outcome-current`团队。 [脚本、日记和校验边界](conformance/gitopshealth/README.zh-CN.md)

测试环境还检查重启后恢复后的情况。 出版商将保存的注册与单独获得的校验和SHA-256进行比较，检查报告的签名，UID和资源生成。 在实验中，出版商在录制状态前发现回执时间变化1微秒。 [更正前后的计量](docs/publication-recovery.zh-CN.md) · [CLI 注册和命令格式](conformance/podoutcomeverify/README.zh-CN.md#сохранение-и-восстановление-публикации)

`aprime-secureworkload-status run-once API_PROFILE PUBLICATION_DIR`团队公布经核实的`/status`历史结果，其中有一个预先注册的资源。 测试环境在单独的进程中运行，并拥有对单一名称的权利，并保存Kubernetes API查询日志。 团队集合在自己的Go模块中。 [API 配置文件，构建和重新启动](conformance/gitopshealth/README.zh-CN.md#разовая-публикация-из-командной-строки) · [经验的结果](docs/secureworkload-status-command.zh-CN.md)

第一次录制和重复可以下线检查。 在`replay`变量中，从完整的测试环境报告中指定`gate/status-replay`目录。

```sh
python3 -I -B conformance/gitopshealth/check-status-replay.py "$replay/capture" --verified "$replay/verified.json" --api-group aprime.example.test --writer aprime-publish-one
```

结果显示每一次回执运行，对象版本以及API审计中确认的条目数量。 [观察和退出代码](conformance/gitopshealth/README.zh-CN.md#сверка-первой-записи-и-повтора)

书记官长接受`aprime-pod-attestation-read`工作人员小组在`receipt.json`中的整体结构。 运营方将UID的捆绑与资源生成分别转移。 OperationStore计划中的读者权利可以从项目根部一次性的PostgreSQL上检查。

```sh
sh conformance/gitopshealth/check-store-access.sh
```

[出口格式和登记程序](conformance/podoutcomeverify/README.zh-CN.md#экспорт-квитанции-из-operationstore) · [关于PostgreSQL作用的意见](conformance/gitopshealth/README.zh-CN.md#права-на-чтение-квитанции)

CR的首次测量可以在Kubernetes API的同一组观测上重复进行。 在`gate`变量中，指定从上述推导的`Reports`路径中得出的`gate`子目录。 团队发射一次性PostgreSQL，同时提交两份单项应用程序副本，并追踪每个接收的一代与调度员操作的关系。

```sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

[条件和观察到的失败](conformance/releaseadmission/README.zh-CN.md#первая-приёмка-secureworkload)

为验证操作尝试的身份，请在 测试环境 中指定一个新的结果目录。 测试从两代的CR一直到PostgreSQL的两次尝试，并在回执被提交另一次操作时检查故障。 `$gate/store-publication/capture`目录中包含一个单独的经验，在本地的Kubernetes API中发布一个之前已经签名的结果。

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

[PostgreSQL 装订尝试](conformance/releaseadmission/README.zh-CN.md#попытка-принятой-операции) · [两个来源的登记小组](conformance/podoutcomeverify/README.zh-CN.md#регистрация-по-попытке-operationstore)

要检查用已打开的容积去除`SecureWorkload`，在根部运行两个一次性的测试环境 s，并有一个命令。 每次发射都需要一个新的目录。

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

测试环境在本地的Kubernetes API中持有CR，同时指代PostgreSQL 037。 出版商在删除时终止状态记录。 经验显示，工作进程能够进行第一次尝试，直到单独要求授权角色明确结束行动。 结果见于`store.jsonl`、`api/store-publication/capture/`和`api/health.jsonl`。 [Retain核查程序](conformance/releaseadmission/README.zh-CN.md#удаление-cr-при-открытом-допуске) · [计量和产出限制](docs/secureworkload-retain-2026-11-26.json)

单独地，可以在保留区或写下发送标记后关闭准入。 每一次发射都会创建一个新的私人API和一个新的数据库。

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

第一种情况下，取消会阻止一个标记的创建。 第二，标记被存储，已经开始的操作仍然是`indeterminate`。 试用和使用符号的状态，可以对照单独的Deployment审计来检查。 [文稿、角色和期刊](conformance/releaseadmission/README.zh-CN.md#закрытие-допуска-до-и-после-маркера) · [三次发射的结果](docs/secureworkload-dispatch-2026-11-26.json)

对于PostgreSQL已经发放一次性许可的情况，运行测试环境，对照对私人Kubernetes API的审计，检查其日志。

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
```

虽然CR有`deletionTimestamp`，但Go适配器仍在读取许可。 在PostgreSQL招生明显关闭后，阅读以拒绝告终。 [条件和经验范围](conformance/releaseadmission/README.zh-CN.md#удаление-после-выдачи-разрешения-в-postgresql)

为检查发送过程中的取消，运行一个配有PostgreSQL的标准Go表演机，以及一个私人的Kubernetes API在Docker中运行。 为每次运行选择新目录。

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

在安装TLS后，明确取消导致无法重新读取准入和0POST。 在开放耐受性下，同一API以零复制品取了一个Deployment。 [脚本和杂志](docs/security-local.zh-CN.md#отмена-между-tls-и-записью-http)

本地的Kubernetes API 和 PostgreSQL 检查了删除 SecureWorkload 时关闭准入。 一个单独的Retain处理器读取一个注册的UID。 PostgreSQL将其与之前通过的计划连接起来。 每次运行时，请指定新的目录。

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
```

在测试环境上，第一次删除处理关闭了耐受性。 重启后，第二个进程收到回执初始关闭。 在单一的publishher控制配置中，录取一直开放，直到手动取消。 对于这两个剖面图，终结器 测试环境在API中持有此天体。 [条件和结果](docs/security-local.zh-CN.md#закрытие-допуска-при-удалении-secureworkload) · [履约小组](conformance/releaseadmission/README.zh-CN.md#автоматическое-закрытие-допуска-retain)

在Retain v2配置中，过程本身将终结器设置为尝试保留。 Linux上使用Docker，以下是删除最后一个终结器的经验检查，关闭主数据库上的容量，以及随后的API `404`响应。 每次发射时使用新的报告目录。

```sh
run=$(mktemp -d "$PWD/tmp/secureworkload-XXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case sole --output "$run/sole"
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/sole"
```

[成果和经验范围](docs/security-local.zh-CN.md#финализатор-secureworkload) · [重复所有设想和登记条件](conformance/releaseadmission/README.zh-CN.md#финализатор-retain-v2)

可在一个UID和一个计划上检查两个Retain复制品。 测试环境在重启后检查了PostgreSQL中的收尾记录和Kubernetes中响应的终结器列表。 每次发射，请指定新的目录。

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --output tmp/retain-pair
```

[两个复制品的结果](docs/security-local.zh-CN.md#две-реплики-retain) · [复原核查小组](conformance/releaseadmission/README.zh-CN.md#проверки-восстановления-retain)

要检查申请请求，请运行本地的HTTP控制。 举例来说，一个客户端在9个GET的其中一个上收到超时。 第一个命令检查测试环境本身，第二个返回1代码，以表示一个测量失败。

```sh
mkdir -p "$PWD/tmp"
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case failover --application-control one-timeout --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
```

[集群测试的观测窗口、返回代码和日志格式](conformance/releaseadmission/README.zh-CN.md#запросы-приложения-во-время-восстановления)

Python 3.11 或以后足以检查Retain的恢复时间。 第一个归档包含有5个带有API和DB标记的运行。 第二个也是在测试环境从返回的复制品中收到`released`第一行时测量的。

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
```

[API 和 DB 间隔](docs/security-local.zh-CN.md#время-закрытия-плана-и-возврата-реплики) · [从返回的行收到回复](docs/security-local.zh-CN.md#когда-вернувшаяся-реплика-сообщила-released)

要计算Retain与PostgreSQL的连接数量，以及使用4个本地运行的每次会话的准备时间，请运行以下命令。 [经验和成果的条件](docs/security-local.zh-CN.md#соединения-retain-с-postgresql)

```sh
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
```

总的PostgreSQL中1个和2个Retain对象的比较可以从存储的观测中重新计算。

```sh
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py conformance/releaseadmission/testdata/retain-queues-2026-11-27.zip
```

[SQL 队列和时间测量](docs/security-local.zh-CN.md#очередь-retain-и-общая-база) · [重复当地经验](conformance/releaseadmission/README.zh-CN.md#нагрузка-на-несколько-объектов-retain)

完整的GitOps - 测试环境在移除和重制CR时，也检查了预生成的Deployment的命运。 在`gate`变量中，从打印的报告目录中指定`gate`子目录。 团队将UID，规格和对读者的5个回复与Kubernetes API审计进行比较。

```sh
python3 -I -B conformance/gitopshealth/check-retained-deployment.py "$gate/existing-deployment/capture"
```

[Retain 现有Deployment的条件和标准。](conformance/gitopshealth/README.zh-CN.md#сохранение-существующего-deployment-при-удалении-cr)

为了准备第一组经验，单独检查了宣言。 在一次性的Docker容器中，Kustomize收集出版商权益和`test-ns/release`资源，而CLI Argo CD则读取由此形成的配置。 该团队在没有集群的情况下运作。

```sh
sh conformance/gitopshealth/run-docker.sh --manifests-only
```

[分组经验宣言和投入的构成](conformance/gitopshealth/README.zh-CN.md#подготовка-манифестов-без-кластера) · [构建 OCI - 出版者图像和 证明的 SHA-256](docs/secureworkload-status-command.zh-CN.md#воспроизводимая-сборка-для-испытания-издателя)

对于文章和辩护，收集了实验方法，初步测量，呈报计划以及报告文字。 [NeGNU SHUE的实验结果](docs/experiments-for-publication.zh-CN.md)

<a id="сборка-и-проверки"></a>

## 装配和检查

日常依赖性检查和申报的网络点组成Markdown和JSON，将结果与CISA KEV匹配，并显示对Kubernetes的表单和交付剖面图的修改。 [发射、覆盖界限和完成代码](docs/security-monitoring.zh-CN.md)

在构建环境中，使用根宣言中的Go版本。 第二通呼叫由一个单独的出版商模块组装。 [开始。mod](go.mod)

```sh
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/ ./cmd/...
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o ../../tmp/bin/aprime-secureworkload-status .
tmp/bin/aprime-verify --help
```

`aprime-verify`检查了DSSE的Ed25519签名和预期的摘要有效载荷。 为核实全部署结果，使用具有自身公共根基和预期环境的v2消费者。 [消费者模式](conformance/podoutcomeverify/README.zh-CN.md)

要读取Pod结果，请比较`EvidenceReceivedAt`(证书注册时间)，`ImageID`，`AsOf`和`CurrentTrust`。 历史的CLI可以用`CISuccess=true, CurrentTrust=false`成功完成。 当前模式仅在确认新鲜度和控制条件得到维护时返回`Outcome.CurrentTrust=true`。 当CLI失败时，它最终会出现一个错误和一个空 stdout。

```sh
go test -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
```

在20第二次新鲜度窗口实验中，当前测试在撤销发布之后的15秒后首次失败。 在18秒后，显式控制GET收到了一个签名的4修订。 工作进程在复制更新前承担了任务，获得了3的审计，并录制了`attention_required`。 重复 `RunNext` 更新后未新建 GET。 工作进程在更新后首次推出，以一个GET完成任务。 [二组的时间表、恢复和核查](docs/trust-revocation.zh-CN.md)

Gate用数据竞争检测器来验证构建，格式化，Go测试，证据核实政策和固定`45512a8`修订的历史协议。 指定新的报告目录。 对于活的PostgreSQL检查，有一个单独的`--live-postgres`参数，并使用一次性的Docker - 测试环境。 在这个模式下测试了五个新的PostgreSQL协议。 检查Go完成代码、命名测试、最后数据包事件和每个模块的强制性观察。 该团队保留了一次性标记变量的名称。 对于已经收到的目录的单独检查，请运行 `python3 -I -B conformance/operationstore/postgresql/check-receipts.py <каталог>`。

```sh
python3 -I -B scripts/check-aprime.py --output tmp/aprime-security-01
python3 -I -B scripts/check-aprime.py --live-postgres --output tmp/aprime-pg-01
```

一个单独的跑步出版物v2推出自己的PostgreSQL，种类，KMS和消费者都有独立的地板。 它需要准备的缓存图像和工具。 [启动和预期成果](conformance/truststatejob/README.zh-CN.md)

<a id="локальные-проверки-безопасности"></a>

## 地方安全检查

| 验证 | 命令 | 结果 |
|---|---|---|
| 通过SOCKS提供签署地位 | `go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation` | 客户端事件(DNS和连接尝试)，代理事件(TCP和CONNECT)和服务器事件(在GET上读)。 |
| 任务执行前的路线 Tor | `go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation` | 如果路由错误，`status`会读取所选的修订版。 查看收件人的`run-next`，Claim号码，队列状态和检查点。 |
| Tor 队列、 交付和在 撤销 之后恢复 | `bash conformance/deliveryjob/run-tor-postgres.sh` | 工作人员`run-next`，`verify`和`recover`，观察SOCKS和HTTPS，PostgreSQL日志和文件字节。 [空到 Claim 的路径](docs/security-local.zh-CN.md#r1-на-postgresql) · [审计的交付](docs/security-local.zh-CN.md#доставка-подписанного-отзыва-на-postgresql) · [追偿后客户的决定](docs/security-local.zh-CN.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла) · [停止 BD 策略](docs/security-local.zh-CN.md#остановка-бд-политики-при-доступном-https) |
| 直接和 I2P 路线，读取方证书 I2P | `go test -count=1 -v -run Before ./conformance/podobservation` | `run-next`前后的队列状态，证书名词的边界和连接尝试到SAM的编号。 |
| mTLS 和服务器密钥 | `python3 -I -B scripts/security/testdata/spki-lab/run.py` | 用Python服务器和卷曲进行了5次实验。 TCP，SOCKS CONNECT和HTTP计数器在协议没有证书或不兼容版本时补充了TLS失败的原因。 |
| NeGNU SHUE读取方证书的有效期 | `python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .` | 当前证书允许 GET。 对于未来和过期的证书，Open预计在第一次连接之前会被废弃。 |
| 观察员和共识文档 | `python3 -I -B scripts/security/test_security_tools.py` | 零连接，徘徊，排队后一个客户端离开，SPKI控制的一个路径，以及两个相同文件在特定时间的新鲜度。 |
| 共识文档 Tor的比较 | `python3 -I -B scripts/security/tor_consensus_diff.py --demo` | 以每小时时间的不同为例。 为您提供数据，请通过 `--at` 传输两个保存的文件和观察时刻。 |
| 查明已知的弱点并检查宣言 | `python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01` | 检查Go模块，包括两个SecureWorkload命令，Rust锁文件以及收集的运单。 1代码表示扫描仪的发现或带有报告的非零结果，2代码表示不完全核实。 |

`same_signed_content`和0在`valid-until`之后也是可能的。 每个副本分别指定新鲜度，`authority_signatures_verified=false`字段表示没有验证权威的Tor服务器的签名。 `python3 -I -B scripts/security/scan_local.py all --plan`命令显示扫描目标。 [启动条件、结果表和日志](docs/security-local.zh-CN.md)

<a id="структура-и-документация"></a>

## 结构和文件

| 路径 | 目录 |
|---|---|
| `cmd/` | 带有明确选择的配置文件的可执行的NeGNU SHUE命令 |
| `internal/aprime/` | 域、 应用程序脚本、 适配器和依赖性组装 |
| `internal/adapters/postgresql/` | 狭义合同的适应者OperationStore |
| `internal/architecture/` | 检查包和导入边框 |
| `sql/` | OperationStore、调度门、独立楼层和政策主管 |
| `conformance/` | 合同测试和隔离运行 |
| `k8s/jenkins/`, `k8s/ci/` | 权力有限的孤立集会和单独观察员 |
| `formal/` | 模型和规格 |
| `handoff/` | ADR、报告和保存的审计记录 |

[包边框](docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md) · [威胁模式](docs/wiki/records/handoff/THREAT-MODEL-2026-10-22.zh-CN.md) · [GitOps 和 Argo CD 键](docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md) · [证明合同](docs/wiki/records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)

原`main`的历史和所转移证据包的修改，可在Git中查阅。 旧报告的指示是指这些报告所记录的审计。
