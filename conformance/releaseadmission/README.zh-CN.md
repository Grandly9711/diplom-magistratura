# 从发布授权到准入和 Guard

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

授权器核验签名发布许可并保存上下文。接收方将其与自身请求核对，Guard 在签发许可前再次检查计划和尝试。

Authorize 首先核验签名字节和独立保留的上下文。Admit 接受登记的意图。Allow 在 Guard 放行前检查尝试和当前策略。三个阶段均需保留目标、意图与尝试标识。OCI 发布者核验应另行关联针对精确摘要的 Kubernetes 准入事件。

**如何解读结果**

授权仅覆盖本次发布。要确认 OCI 镜像来源，还需登记发布者并取得独立的准入决定。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [service.go · New](../../internal/aprime/application/releaseadmission/service.go#L161)

检查或样例 · [check.py · main](check.py#L371)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/releaseadmission/check.py --help
```

<a id="record"></a>

<a id="release-authorization--admission--guard"></a>

## 发布授权、准入与 Guard 检查

`internal/aprime/application/releaseadmission`应用程序脚本和驱动适配器`internal/aprime/adapters/releasestore`在新的SQL配置文件`014_release_context.sql`之上执行。 它是与现有的可支配录用内核`001–013`，非生产升级，Controller或SecureWorkloadCRD的集成。 旧的SQL文件和历史证据没有改变。

<a id="три-действия"></a>

### 三种操作

| Go API / 分离的LOGIN | 动作和SQL网关 |
|---|---|
| `Service.Authorize` / 授权器 | 检查已冻结的 DSSE 字节和独立的上下文 `record_contextual_release`保留了解剖完整的文件、预期文件、政策来源文件和准确的envelope/payload |
| `Service.Admit`/摄入量 | 以独立保留的原件验证已保存的上下文，并重新验证/current政策的签名； `admit_released_intent` 接受 **保留** 文档，不替换文档选项 |
| `Service.Allow`/Guard | 以完全接受的语境验证Attempt，重新验证/current政策的签署；4。 `record_released_guard` 重放 Plan /session/observation/binding 门和记录 允许 |

`Store.Transact`在单独的mTLS连接上，在READ COMMITTED中执行每次呼叫一次。 验证器接收DB时钟，并在加密后重新读取`clock_timestamp`。 SQL重试store/domain/scope，放出Pin，签注material/status/validity，划时代和签注过期，包括sure-ID重播。 更改密码和写作之间的针头会将整个交易卷回。 失去COMMIT响应返回错误和零Receipt，没有自动重传。 打电话者必须在明确重复之前通过稳定的身份证核实状况。

`Context`包含所有原始的收录意向，包括精确的模板字节，主，请求，stream/revision，目标，摘要和Guard政策，以及所有`releaseauth.Expected`字段。 这个**独立**是经过认证的录入的结果：它不能从刚读到的DB记录或语句中重建。 `SpecDigest`和相应的版本必须已经通过上游编码器计算/验证；没有SecureWorkload的规范化算法。 卫视再次接收原始上下文，不接受DB 快照作为等待。

`Policies.Current`是一个外部的，经过认证的最新政策来源。 每一次行动都叫它"好" DB 只返回镜像，没有密钥字节。 Go将其比作一个外部的针头，并检查外部的Ed25519密钥的签名。 新的适配器不下载签名的信任包，也不自行提供在线撤销。 Authenticity/currentness由配方负责。 商店UUID的比较并不能证明同时工作恢复的复制品的完整性或缺失。

<a id="sql-и-полномочия"></a>

### SQL 与权限

`release_domains`只登记操作者 store/domain/spec 范围政策。 `release_contexts` — 仅附件来源授权器。 注册不是从CR，信封或空数据库自动创建的。 `014` 不需要被承认的意图；现有的字符串不会被追溯到新的限定。

较老的原Authorizer/intake执行被转移到只拥有者帮助者。 ACL清理也拍摄直射LOGIN和DEFAULT的PRIVILEGES。 旧`record_admitted_guard`只留下打字的Deny/NoOp：授权到期不应妨碍你诚实地维持拒绝。 允许想要一个新的网关。 请检查完整接受的上下文，当前标注在SQL reserve/marker.上重复阅读 Guard 投影检查结构，而不预先抓取trust/key锁；最终允许保留之前的绑定 ~ trust/key命令。

SQL **没有**检查Ed25519。 被盗的授权者DB证书仍然可以记录一个虚假的断言。 Go intake/Guard 在它的字节检查后拒绝它。 调用新SQL网关的能力并不能直接取代Go验证或未来的执行者PEP。 存储的Allow/Receipt不是AuthorizedCommand，并不能证明Kubernetes突变的结果。

保留对象的通过(`expectedDeploymentUID`)在交易前被此配置文件拒绝：没有单独的具有约束力的协议，它不会变成Creat。 ArtifactAuthorization/provenance，完整的CR编码器，签名的政策加载器，执行器PEP/dispatch，FW-03/FW-04 matching/selection仍是一个单独的工作。 现有的全球SQL trust/worker围栏没有标定范围租约。

<a id="воспроизведение"></a>

### 复现步骤

您需要 Python 3，Docker，缓存常规 Debian `golang:latest` 和 `postgres:latest`，并且已经为模块缓存 `/tmp/aprime-pg-modcache` 设置了固定根依赖性。 拉，模块获取，高山，现有数据库或集群不使用。

```bash
python3 -I -B conformance/releaseadmission/check.py \
  --process-image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.222.0/24 --output /tmp/release-admission-new-run
python3 -I -B conformance/releaseadmission/mutate.py \
  --image golang:latest --postgres-image postgres:latest \
  --subnet 172.30.223.0/24 --output /tmp/release-admission-new-mutants
```

输出应该缺失。 Subnet是一个运营商所选择的免费私人Docker /24；在一次冲突中，跑者拒绝，而不在主机网络上回落。 图像在使用前允许在本地图像ID中显示。 Runner创建了内部的Docker网络和专有的PostgreSQL。 Go可执行器在单独的non-root/read-only容器中运行每个角色，其中有一个单独的mTLS挂载；释放私钥仍留在另一个没有网络的OpenSSL挂载中。

`fixture/main.go`是可执行的测试成分，带有生成的配置，而不是生产剖析器。 签名是真实的：Python独立形成DSSE PAE，OpenSSL标志，Go验证。 Intake/spec/Plan/session/observation输入是合成的。 Kubernetes不启动，部署成功未获批准。 该套件可保存公共requests/key和杂志。 私钥，客户端的TLS证书和二进制与可支配目录/容器一起删除。

18直播情节涵盖三个动作，重播，上下文替换，假DB断言，purpose/scope ACLs，与Deny/NoOp过期，关键材料带有标记，实际被接受模板的更改，三个定型验证–承诺赛以及上下文日记失败时的回滚。 测试夹具中的屏障停止**催眠后状态**，然后操作员改变DB的夹针。 突变跑者需要7 Go和2 SQL突变；编译或安装错误不视为检测。 这个跑者没有进行一般的历史审计。

<a id="первая-приёмка-secureworkload"></a>

### SecureWorkload 首次准入

从项目的根部，发射本地的Kubernetes API，然后单独发射PostgreSQL 18.6。 第一个指令引导着`Reports` 在`gate`变量中，指定其子目录`gate`。 第二命令以 JSONL 格式将结果写成 stdout，当它偏离预期时返回非零 代码。

```sh
sh conformance/gitopshealth/run-docker.sh
python3 -I -B conformance/releaseadmission/check-workload-intake.py --observations "$gate/intake-observations"
```

在洞穴中，拥有GET右向`test-ns/release`的阅读器会保存三个答案。 第一，第二代有1个UID和1和2两代。 重制的CR具有原规格和新的UID。 对于每次发行，测试环境都会用Ed25519键标出DSSE。 该期的出版商从测试任务中获得预期的栏目。 接受从保存的API响应中收到规格。 双方在`fixture/secureworkload-spec/v1`训练简介中用排序键计算压缩JSON的SHA-256。 分组的特性设定在经验设置中。

| 场景 | 在哪里观看 | 判定条件 |
|---|---|---|
| 同时提交两个问题 | 两个进程 Go 和 PostgreSQL | 两人还原了相同的ID。 1个意向、1个CR记录和1个接受事件 在规划0行动之前。 |
| 一UID，两个允许的世代 | 分离 LOGIN 调度器和接受读取 | 两个不同的Operation ID s。 将每个字改为原UID，生成，查询，主和SHA-256释放信封。 |
| 重排CR 或 旧版本的修改生成 | Go，在同一LOGIN下重复SQL，数据库计数器 | 失败`23514`。 维持了第一次装订和操作。 |
| 在新接受时重复域请求的生成或ID | PostgreSQL | `23505`，保留CR的意向和记录数量。 在一代人冲突中，前次行动仍然是`active`。 |
| 试图将一个UID连接到另一个流或添加到先前接受的意图中 | PostgreSQL | `23514`. 在竞争性的情况下，数据库将确定阻止通常接收的预期。 在她的COMMIT之后，CR记录没有出现。 |
| 授权边界 | 分离的 PostgreSQL 化合物 | 另一区域在读取操作时获得`23514`，出版商获得`42501`状态。 专用验收会获得`42501`，用于正常验收功能。 |

`Service.AdmitWorkload`重新验证签名和当前政策。 036迁移在接受交易中保留了CR的起源，并区分了主释放，LOGIN和OID的接受。 `read_secureworkload_operation` 确定计划后返回结果。 他的`ReleaseEnvelopeDigest`指的是释放许可。 Pod结果需要签名的结果，操作的自控，以及回执的接收。 [移徙 036](../../sql/operationstore/036_secureworkload_intake.sql) · [合同CR](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)
<a id="попытка-принятой-операции"></a>

### 已准入操作的执行尝试

从项目的根部，在`gate`中指定`sh conformance/gitopshealth/run-docker.sh`的全发射目录。 `intake-observations/first.json`和`next.json`文件包含一个名为GET的答案，用于同代CR的两代。 产出目录应为新的。 工作人员接受检查每代新签的放行。

```sh
python3 -I -B conformance/releaseadmission/check-workload-attempt.py --observations "$gate/intake-observations" --output "$gate/attempts"
```

| 验证 | 来源 | 意 见 |
|---|---|---|
| 每代人的计划、效果和尝试 | 对列表函数和工作进程，单独LOGIN接受的反应 | 037出口与存储的交易，计划，效果和尝试识别符匹配。 两代人有不同的操作和尝试。 |
| 重复相同的工作进程 命令 | 1个Attempt ID 和第二代前后的1个会话 | 首先，同一ID被退回。 生成改变后，操作收到`superseded`，与`23514`重现。 原尝试保存了`proposed`和`not_committed`，历史链接为： |
| 未签发回执 | 将 LOGIN 签名符读取和数据库行计数分开 | 阅读028带回`23514`，回执，尝试0。 交叉读037关于修订返回`23514`，出版商地位获得`42501`。 |
| 另一项行动的已签署报告 | 为同一显示目的对工作人员进行核查和存档回执A | 档案控制通过历史检查。 使用此回执的新尝试和没有回执文件的新尝试返回了1代码和一个空 stdout。 |

测试环境在子目录`first`和`next`中保留了数据库的导出和签名的释放字节。 阳性对照档案使用保存的作品，SQL和之前发布的签名。 存档先于CR的首次接收，因此UID和此控件中要显示的一代都是从本地经验中衍生出来的。 数据库中的新尝试已经达到工作进程的报价。 [037 电路](../../sql/operationstore/037_secureworkload_attempt.sql) · [登记条件](../podoutcomeverify/README.zh-CN.md#регистрация-по-попытке-operationstore)

<a id="удаление-cr-при-открытом-допуске"></a>

### 准入仍有效时删除自定义资源

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --output "$PWD/tmp/retain-check"
```

团队需要Docker和一个新的结果目录。 名称，UID，API版本，交易识别符和尝试被重新分配。 阳性对照出版商使用已签名的档案证书。 对于工作进程体验，测试环境为相同的CR规格单独签名发布，并用001 - 037迁移方式带至PostgreSQL。 一旦准备了依赖关系，就会检查两个执行测试环境的网络的隔离情况。

| 即时。 | 监控来源 | 核实结果 |
|---|---|---|
| 最多为DELETE | GET 管理员和 SQL | UID与第一代CR已经发布，并附有计划，效果和工作进程会话。 `active`行动，0尝试，以及0关闭。 |
| 收到的`deletionTimestamp` | 第二座GET，同座CR和SQL，与终结器举行。 | 规格和以前公布的状况保持不变。 行动仍然是`active`。 第一个 `propose_admitted_attempt` 命令尝试并返回相同的 ID。 |
| 清关关。 | 单独的角色连接 | 对于`fixture_status`和`fixture_intake`，取消使用`42501`拒绝。 `fixture_legacy`的可撤销角色将操作翻译为`cancelled`。 旧句的重复和用新的ID和单独的有效会话请求给出`23514 operation is not active deploy`。 |
| 协调员对尝试进行分类 | 基于DispatchGate的SQL已安装 | 关闭前后，`23514 proposed cancellation requires qualified gate ledger mapping`被退回。 在表格中，一次尝试`proposed`，发送状态`not_committed`，标记时间NULL，效果`not_checked`，完成记录0。 037的历史性出口读取。 |
| 经验的完成 | 独立的GET管理员 | 在移除前，终结器 CR在移除时与快照匹配。 然后GET给404。 新创建的相同名称和规格的对象具有不同的UID和空状态。 |

在`store.jsonl`中，数据库的答案被记录，在`api/store-publication/capture/`中，有快照和对出版商要求的审计，在`api/health.jsonl`中——输出CLI的Argo CD检查。 命令在与表格相差时返回非零代码。 成功完成除其他外，复制了所发现的差距。 自动关闭DELETE的耐受性仍然是Retain的开放部分。 要结束已经发送的更改的命运，需要观察目标Deployment，并与DispatchGate日记进行有保留的比较。 [生命周期和Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md) · [分类先决条件](../../sql/operationstore/012_attempt_sessions.sql)

<a id="закрытие-допуска-до-и-после-маркера"></a>

### 在记录调度标记前后关闭准入

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage reserved --output "$PWD/tmp/retain-reserved"
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage marked --output "$PWD/tmp/retain-marked"
```

每次运行中，测试环境管理员都会预先登记其在037电路中的区域以及与之相关的DispatchGate。 公用指纹 服务端点，API键和测试会话证书均取自此envtest实例。 会话键仍保留在API容器内。 组的身份由操作员测试夹具指定。 历史回执的出版商和新尝试有不同的核查理由。

拥有GET对`test-ns/application`检查权的客户端为Deployment。 在404响应后，测试环境将观测结果传送到SQL。 Guard通过mTLS 重新验证这期的签名。 工作进程呼叫标准`reserve_admitted_dispatch`。 测试环境通过操作、计划和尝试核实对037出口的结果，然后核实目的、效果、Guard决定、会话和指纹。 对于`marked`，一个单独的LOGIN表演者会捕捉`commit_admitted_dispatch`交易并读取符号状态。 在这两种情况下，Kubernetes在DELETE之后保留CR。 关闭录取程序将启动一个单独的接收角色。

| 当DELETE来的时候 | 直到表面的关闭 | 等待结案处理的请求 | BD还剩什么？ |
|---|---|---|---|
| 预备队后。 | 两个表格包含一个ID命令。 重复预备队返回同一个队伍。 使用事件和 0 托肯。 | 凶手试图修补标记。 等待之后，我得到了`23514 operation is not active deploy`。 | `cancelled`行动，尝试`reserved / not_committed`。 两个预算中各预留1单元，注销0单元。 协调员需要与Gate期刊的合格链接才能完成尝试。 |
| 标后。 | 两本日记都有相同的ID标记，`unused`事件和一柄。 表演者仍在阅读这次尝试的商定数据。 | 等待后阅读表演者收到`23514 dispatch sent plan or Operation context rejected`。 重复的标记确认也被拒绝。 | 关闭 `cancelled` 已保存，操作 `indeterminate`，尝试 `executing / may_have_been_sent`。 两个预算都由1股负责。 标记、`unused`和保留。 |

在`store.jsonl`中，`executor_waited_for_closure`字符串将两个PID角色和等待事件连接在`pg_blocking_pids`之上。 测试环境只允许在观察此锁后取消COMMIT。 `api/store-publication/capture/deployments.audit.jsonl`在命名空间测试中将所有已完成的部署请求及其子资源保存下来。 另外一个名字的单独的GET给出了403。 3个GET目标名称在删除期间和删除测试终结器之前，将404赋予DELETE。 对于每个响应，检查API事件时间，以在客户端查询范围内。

删除CR会留下一个窗口，直到准入被明确关闭。 在这两个实验中，表演者只遇到SQL的挑战。 通过Kubernetes进行运输的经验如下。 需要单独观察才能在OperationStore中对效果进行分类。 [型号Retain](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md) · [与DispatchGate的通信迁移](../../sql/operationstore/015_executor_dispatch.sql) · [衡量和经验的界限](../../docs/secureworkload-dispatch-2026-11-26.json)

<a id="удаление-после-выдачи-разрешения-в-postgresql"></a>

#### PostgreSQL 授权后删除资源

`authorized`剖面图模拟了确认的COMMIT问题与第一个Deployment更改请求之间的站点。 发射会创建一个带有etcd的私人Kubernetes API，以及一个单独的PostgreSQL，其迁移量超过037的包含范围。 对于新的体验，请输入免费目录名称。

```sh
python3 -I -B conformance/releaseadmission/check-workload-retain.py --stage authorized --output "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/check-authorized-use.py "$PWD/tmp/retain-authorized"
python3 -I -B conformance/releaseadmission/test-authorized-use.py "$PWD/tmp/retain-authorized"
```

| 即时。 | 被观察的地方 | 判定条件 |
|---|---|---|
| 引渡前后。 | PostgreSQL 和与 Go 适配器的分离进程 `executorstore.Store.Recheck` | `fixture_executor`超过mTLS接收回执 `consume_dispatch_use`。 另一会场阅读`unused`事件，`use_authorized`带有顺序版本。 Go看到相同的ID呼叫，指挥，尝试和守卫。 `PGA01`拒绝重复发放。 |
| CR有了新的`deletionTimestamp`。 | GET Kubernetes PostgreSQL Go  ⁇   ⁇。 | 在终结器测试下，原UID被存储。 DB还没有关闭 SQL和Go读作原来的`invocationID`。 |
| 清空关闭 | `pg_blocking_pids`、SQL和Go | `fixture_legacy`交易持锁。 在她的COMMIT之后，等待读数得到`23514`。 新的Go进程连接到数据库，在步骤`Recheck`中被拒绝。 回执，日志条目和预算注销均保留。 |
| Deployment 在整个经验中提出的要求 | kube-apiserver 审计和个人阅读器测量 | 其他名称的GET给出403，目标名称的3个GET给出404。 在此 命名空间 – 0 中更改请求。 DB中效果的状态为`not_checked`。 |

为了获得回执，测试环境在注册角色下调用公共的SQL功能。 标准Go适配器参与后续读取。 容器在测量时分离。 `TestOneExactCreateAndNoReplay`的单独组件控制使用Go，一个内存日志，以及本地的mTLS服务器。 [主要结果](../../docs/secureworkload-authorized-2026-11-26.json)

<a id="отмена-после-установки-tls-исполнителем"></a>

#### 执行器建立 TLS 连接后取消

下面的团队创建私人 PostgreSQL，kube-apiserver 和 etcd 在同一网络空间中 Docker 与 `--network none`。 一个单独的容器由一个测试客户端组装。 对于本地缓存，您可以在工程中设置路径。 `APRIME_GITOPS_APISERVER_FILE`和`APRIME_GITOPS_KUBECTL_FILE`主机kube-apiserver和kubectl 1.37.3为Linux/amd64，`APRIME_GITOPS_ETCD_ARCHIVE`是官方的etcd 3.7.4档案。 对于Kubernetes客户端和服务器二进制缓存，`APRIME_GITOPS_ENVTEST_ARCHIVE`在一个归档中支持。 已知的1.37.0文件在一个装配容器中更新。 集装箱对每批货物的SHA-256进行核查。 [工具版本](../gitopshealth/prepare-tool.sh) 私钥和可执行文件留在容器内。

```sh
python3 -I -B conformance/releaseadmission/check-inflight.py --output "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/check-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
python3 -I -B conformance/releaseadmission/test-inflight-evidence.py "$PWD/tmp/dispatch-inflight"
```

在同一意向的连续两个操作中，读者从CR接收模板字节。 测试环境 对照单独签署的许可证加以核实。 表演者拨打`Service.Execute`，记录使用PostgreSQL许可的情况。 在测试组装中，观察者在TLS之后，紧接着运输中耐受度的常规读数之前暂停。 在`cancel`中，一个单独的连接在暂停解除前确认COMMIT取消。 在`deliver`中，入场机会仍然开放。 这两种业务都指一个API，并附有单一的客户证书。

| 场景 | 客户端和数据库 | API审计和独立GET审计 |
|---|---|---|
| `cancel` | 表演者确认使用，他自己的服务器会话在最后读取`23514`。 | 在GET 404与GET 404之间，一个0 POST已经注册。 |
| `deliver` 并重复 | 最后的读数带回了相同的`invocationID`。 表演者收到201号。 复用拒绝。 | 从艺术家证书中取出1个POST，然后用相同的UID和规格的GET 200。 |

`postgres-before.log`和`postgres-after.log`包含相同PID的字符串。 `dispatch.json`将其与PostgreSQL，ID操作，尝试和关闭瞬间的mTLS角色联系起来。 `prewrite-read.json`在Go中保存了读取结果。 `deployments.audit.jsonl`涵盖已完成的命名空间部署请求。 API版本的1.37在`requestObject`中增加了默认值。 离线核查检查此视图的所有字段和单个GET的规格。 日记中的SQL时间准确到毫秒。

取消是由`fixture_legacy`在观测到`deletionTimestamp`后完成的。 下面检查控制器对DELETE的反应。 最后读完后，取消仍为单独的边界。 [成果和经验范围](../../docs/secureworkload-inflight-2026-11-26.json)

<a id="реакция-контроллера-на-удаление-cr"></a>

#### 控制器如何处理自定义资源删除

测试环境通过控制器运行时管理器运行`secureworkload.Register`。 在单独的进程中，管理者会收到GET，LIST/WATCH的证书，并带有`metadata.name=release`过滤器和状态更新。 它的显示源从一个已经得到PostgreSQL批准的操作中接收快照。 带有标识符的`Accepted`状态的出现是阳性对照。

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain" --observations-only
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/watched-retain"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/watched-retain"
```

测试环境的角色在UID和resourceVersion上带有先决条件地移除了CR。 终结器测试持有CR。 在API用`deletionTimestamp`对控制器进行审核后，一个独立的PostgreSQL客户端会读取至少两秒钟的同一操作。 然后完成第一个进程。 第二次发射带有空缓存和相同的客户证书。 其GET之后，一个相同时间段的第二个窗口开始。 两位管理人员的预测更新期为一小时。

如果在两个窗口之后打开，单独的mTLS 会话将正常的取消功能称为`fixture_legacy`。 这是阳性对照 DB监视器 其时间，PID和SQL分别储存。 `controller.audit.jsonl`包含Kubernetes事件API，`store-samples.jsonl`包含查询结果到主数据库。 对于每个管理者，其PID，对状态源的呼叫次数和对同一可移动审计的GET审计，均被保存下来。

带有`--observations-only`的命令以一致的主数据和控件返回0。 没有旗帜的团队在第一任经理在被测量的窗口工作时，额外要求关闭许可。 1代码表示该标准未达到。 2代码表示主输出数据不够。 为本地体验选择了2秒。 反应时间的工业标准另行确定。

在接收的实验生成中API 1.37.0是1，在DELETE之后，存储着终结器 - 2。 规格和UID匹配。 校验将前代和resourceVersion与DELETE的验收记录和先决条件进行比较，将删除的对象的版本与API本身的响应以及之后两个过程的GET进行对比。 [监视窗口和准备状态检查结果](../../docs/secureworkload-watched-retain-2026-11-26.json)

<a id="автоматическое-закрытие-допуска-retain"></a>

#### 自动关闭 Retain 准入

`aprime-secureworkload-retain watch PROFILE.json` 命令为一个先前通过的SecureWorkload 运行一个单独的进程。 运营商在`pipeline_admission.secureworkload_retain_principals`表中预先注册LOGIN及其OID，指定了密封的计划标识符和API组。 过程简介指定了UUID存储和计划，集群，命名空间，名称，UID，以及第一代回执的接受。 对于Kubernetes和PostgreSQL，则使用不同的客户端证书和独立指定的地址，名称为TLS，CA和SPKI。 测试环境的剖面图及其填充在命令代码和函数`enroll_retainer`中给出。 [命令](../../cmd/aprime-secureworkload-retain/main.go) · [配置 测试环境](check-watched-retain.py)

在Kubernetes中，一个带有`resourceNames`的`get/list/watch`账户就足够一个CR。 该活动启动了新的命名读物。 要访问SQL，需要存储的UID，一个不低于被接受的一代，并且是现在的`deletionTimestamp`。 038迁移与当前LOGIN的权威，初始接受的约束力和当前流量审计相关。 它将第一个回执存储在关闭交易中。 PostgreSQL信任注册读者对GET内容的讯息。 在实验中，一个单独的API审核允许您验证此消息。 [移徙](../../sql/operationstore/038_secureworkload_retain.sql)

从项目根部进行的两个独立实验需要Docker和Python。 每一条出口通道都必须是新的。

```sh
python3 -I -B conformance/releaseadmission/check-watched-retain.py --with-retainer --output "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/test-watched-retain-evidence.py "$PWD/tmp/retain-enabled"
python3 -I -B conformance/releaseadmission/check-watched-retain.py --output "$PWD/tmp/retain-status-only"
python3 -I -B conformance/releaseadmission/check-watched-retain-evidence.py --observations-only "$PWD/tmp/retain-status-only"
```

在与处理器的模式中，数据库中的所有者和关闭时间，生成和第一个回执中的`resourceVersion`，两个过程的Stdout以及每个过程的GET都会被检查。 在重启和四个平行重播后，保存一个回执。 在具有单一状态发布器的模式中，在人工取消后，单独执行SQL - 控制`closed_elsewhere`。 成绩为`operator-replay/result.json`。 严格检查此配置文件在第一个窗口的开放准入下返回1。 2是一份不完整或矛盾的经验记录。

测试使用终结器 测试环境，它持有CR读取。 对于在GET 之前已消失的对象，处理器会想念404。 终结器产品所有者的选择和退出时间仍然是一项单独的任务。 这是追踪OperationStore安全许可的地方。 Attempt试验位于`proposed/not_committed`。 艺术家在TLS和POST之间的经历另行描述。 [对行为人的核查](check-inflight.py)

<a id="финализатор-retain-v2"></a>

### Retain v2 终结器

测试环境在带有`none`网络的一次性Docker容器中循环运行`aprime-secureworkload-retain watch PROFILE.json`，PostgreSQL，etcd和kube-apiserver。 装配容器可以指：模块登记册。 要重用envtest 归档，将`APRIME_GITOPS_ENVTEST_ARCHIVE`设置为工程内的一个等效路径。 司机将检查SHA-256存档。 每项经验都需要一个新的分目录。

```sh
mkdir -p tmp
run=$(mktemp -d "$PWD/tmp/lifecycle-XXXXXX")
for scenario in baseline sole restart missing recreated marked bound; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$run/$scenario" || exit 1
done
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$run/restart"
python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$run"/*/
```

调节读取本地期刊API，快照主数据库，回执进程和接受发行。 0代码表示录音与剧本一致。 `--require-finalizer` 选项返回测量的v1空间的1。 缺少或相互冲突的条目给出代码2。 在`baseline`方案下，驱动程序选择v1的保存配置。 为进行出版比较，v1二进制也是从上一个源树组装而成。

对于v2，在第一次CR接收前注册一个特定的UID。 一旦计划发布，就在该计划中附加LOGIN。 在剖面图中，指定`Version=aprime-secureworkload-retain/v2`，单个API和数据库身份，CA披针/证书/服务器密钥，以及数字地址。 Kubernetes角色允许`get/list/watch/patch`为单名。 带有`failurePolicy: Fail`的示例策略绑定在`aprime.example.test`组，`test-ns/release`对象，以及经认证的用户名`aprime-lifecycle`上。 对于另一种环境，操作者设定值。 在两个干运行的PATCH请求中，API验证了光谱的保护以及另一个用户更改服务密钥。 [政治](../../k8s/argocd/lifecycle-finalizer/policy.yaml) · [登记计划](../../sql/operationstore/README.zh-CN.md#039-финализатор-для-зарегистрированного-uid)

在`restart`中，测试环境中断了三个现实世界的进程，并暂时取消PATCH右侧。 `marked`使用已签名的`aprime/deployment-template-bytes/v1`配置图和`testdata/dispatch-create.json`的精确字节从API读取。 在外国字段中用真实的哈希值来控制同一数据会以`hold/blocked`结尾，并在进程开始前回滚。 工作路径在安装密钥之前，会得到一个签名的Guard许可，SQLSTATE 23514在安装后，会收到标记。 在`bound`中，之前对同一流的修订会给同一资源留下一个有效的引用。 签名验证对这个装订的历史观察和记录由测试夹具数据库给出。 包括廉正限制。 关闭新计划时检查现有链接的安全性。 为了评价Witness的密码学，Deployment的执行和退出不确定状态，你需要自己的经验。 [意 见](../../docs/security-local.zh-CN.md#финализатор-secureworkload)


<a id="проверки-восстановления-retain"></a>

#### Retain 恢复检查

运行 `python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --help` 可查看支持的场景。`replicas-pin` 验证延迟的观察会保留 `pinned` 阶段。`replicas-release` 暂时拒绝 PATCH，直到终结器移除且新 GET 确认后才结束 `releasing`。检查会核对 `retry` 中的版本、两副本的身份、Kubernetes 审计和唯一的关闭凭据。两项检查使用当前 Retain v2 构建和迁移 040。

在标准的`pair`和`failover`假想中，`phase_evidence.pinned`场将两个完成的GET名称与PostgreSQL的`both_ready`样本联系起来。 此时，操作仍然是`active`，原版，对象同时拥有终结器。 `phase_evidence.released`字段在关闭后将`recovered`样本与GET连接，包括从重启的复制品中连接。 每个GET有一个`auditID`用于`audit.jsonl`。 `closure_rows`和`retain_receipts`的计数器取自数据库的历史。 这些试验中是否有应用，没有加以衡量。

Linux将要求Docker，Python 3.11或以后，以及OpenSSL 3对两个签名进行离线验证。 从项目的根部发射。 每个脚本目录包含结果，快照主数据库和Kubernetes审计。 创建新目录以重新启动。

```bash
out=$(mktemp -d "$PWD/tmp/retain-check.XXXXXXXX")
(
  set -e
  for scenario in pair failover retired witness-present witness-absent; do
    python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case "$scenario" --output "$out/$scenario"
  done
  python3 -I -B conformance/releaseadmission/test-lifecycle-evidence.py "$out"/{pair,failover,retired,witness-present,witness-absent}
)
```

在`pair`中，两个`watch`团队进程以不同的Kubernetes客户端证书和一个注册数据库登录运行。 在`failover`中，一个进程在发出删除请求前被永久停止。 在这两种情况下，第一种复制机都重新运行。 计划中的关闭记录和回执的数量在`closure-history.json`中，操作版本在`primary.jsonl`中，重启后的终结器列表在`final.json`中。 审计程序将这些事件与一个UID联系起来，并考虑到每个参与审计者的证书。

在`retired`中，另一个操作的初始装订由测试夹具给出。 它由一个可支配数据库中的表主角色完成。 在`owner-change.json`中，记录了修改后装订的作用，标识符和版本。 这次测试测试Retain对数据库中确认的变化的反应。

在`witness-present`和`witness-absent`中，表演者一度发出请求，要求创建一个零复制品的Deployment。 安全审核结束后，一个独立的Witness读取命名对象并签名响应。 核查过程收到其数据库证书和一个公信的密钥。 在`current-observation.json`中，对应物的确切字节和签名的观察物被存储，在`observation-match.json`中 - 对当前状态的评估。 离线验证检查操作员和Witness签名，时间，计划和请求识别符，API响应和回执执行器。 必须拒绝提供有遗漏或更改证据的日志副本。

一个保存的经验可以被本地验证，而不使用Kubernetes或PostgreSQL。

```bash
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-finalizer "$out/pair"
```

[衡量和结论的界限](../../docs/security-local.zh-CN.md#две-реплики-retain)

<a id="запросы-приложения-во-время-восстановления"></a>

#### 追回期间的申请请求

在`pair`和`failover`中，`--application-control`选项在可支配测试环境内循环运行一个HTTP服务。 3个窗口中的每个窗口，客户端预先计划3个GET s为1个URL。 您需要预期的HTTP状态，SHA-256响应机体以及在特定时间内完成。 应用程序客户端和HTTP服务分别维持单独的日记。

| 窗户。 | 开始包容性 | 结局很特别。 |
|---|---|---|
| `before` | `side_window_ms`在登记在册的UID上收到DELETE之前 | 在API审计中获取DELETE |
| `during` | 接收DELETE | 观察者阅读了返回线`released`的第一条全线，用于本计划及操作。 |
| `after` | 接收此行 | 通过`side_window_ms`追逐她。 |

测量考虑到了请求，其起始和结束放在一个规划的窗口中，同时考虑到指定的时钟错误。 在`healthy`模式下，预计有9个合适的响应。 在`one-503`，`one-wrong-body`和`one-timeout`模式中，第二个`during`窗口请求分别收到HTTP 503，HTTP 200与另一个机构，或客户端的超时。 使用超时，服务器处理器单独记录GET的接收和请求的取消。 下一个请求是同一个地址。

```sh
out=$(mktemp -d "$PWD/tmp/retain-http.XXXXXXXX")
python3 -I -B conformance/releaseadmission/check-lifecycle-finalizer.py --case pair --application-control healthy --output "$out/run"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/run"
python3 -I -B conformance/releaseadmission/test-application-availability.py
```

测试环境的成功意味着它已经看到了预期的控制行为。 离线团队为客户端单独评价结果。

| 代码 | 离线团队结果的意义 |
|---|---|
| 0 | 所有计划的请求都得到确认并符合条件。 |
| 1 | ⁇ 满。 有一些衡量失败。 窗户上显示理由和收到的状况。 |
| 2 | 对于不完全覆盖，相应的窗口中的比例等于`null`。 给出了未定义窗口中遗漏的请求和条目的数量。 没有应用测量的归档接收`not_measured`。 在一个相互冲突的条目中，原因以 stderr 表示输出。 |

对于已部署应用程序的经验，请将以下数据保存在一个目录中。 离线团队在当地阅读文件，并将每个GET的URL与测量计划联系起来。

| 入口 | 来源和强制字段 |
|---|---|
| `retain-enrollment.json`, `work.json` | `registration`独立注册，用`StoreID`出口`Operation`。 存储，计划和`Target`必须匹配。 |
| `audit.jsonl` | 审计Kubernetes。 你需要一张成功的DELETE的完整记录 上面写着注册名称和乐队 时间邮票和`auditID` UID 确认返回的可移动对象。 `Status/Success`在请求的先决条件中要求UID。 |
| `processes.json`, `restart-stdout.json`, `restarted.jsonl` | 使用`phase=restarted`的例的寿命，它的PID，第一行的读取时间和用行翻译的精确字节的SHA-256。 对于一个持续的例子，而不是`stopped_at`的发布时间，在`last_seen_running_at`中指定其最后一次确认的时间。 对于不同Pod s中的匹配PID s，请指定`pod_uid`过程和观测 stdout。 |
| `application-plan.json` | 在第一次请求之前，记录`version=1`，独有的`run_id`，`plan_id`，`uid`，时间`planned_at`，1个URL在`url`中，预期2xx在`expected_status`中，`body_sha256`中，正数`requests_per_window`，`side_window_ms`和`deadline_ms`中。 在`clock_uncertainty_ms`中，请指定客户端手表与两个标签来源之间差异的上限。 `null` 值使查询与窗口的连接不确定。 |
| `application-requests.jsonl` | 每一次尝试，客户端都会从窗口内的1中保存`run_id`，`window`，`slot`，`method=GET`，实际`url`，`started_at`和`finished_at`。 对于HTTP，则加入`status`和`body_sha256`。 对于未答复的尝试，则注明`error=timeout`或`error=transport_error`。 |

时间用RFC 3339写成，带有时区，指纹 body – 以`sha256:`和64小写十六进制数字的形式出现。 训练测试环境进一步将处理器日志存储在`application-server.json`中。 它检查服务器的请求、路径和观测的识别符。 成功率是指每个窗口中声称的GET。 为了评估在运行负荷下的持续可用性或行为，需要对目标测试环境进行适当的流量描述。

四个测试运行被保存在一个单独的包中。 它包含UTC客户端，服务和标签来源。 SHA-256档案为`011a823d8153be345bc811abcac29b301e48e92ace290e06359d83f52716beff`。 测试比较了检查和，并重新计算了每次运行的结果。 [意见存档](testdata/retain-application-2026-12-04.zip) · [结果表](../../docs/security-local.zh-CN.md#прикладные-get-во-время-восстановления-retain)

```sh
out=$(mktemp -d "$PWD/tmp/retain-http-replay.XXXXXXXX")
python3 -I -B -m zipfile -e conformance/releaseadmission/testdata/retain-application-2026-12-04.zip "$out"
python3 -I -B conformance/releaseadmission/measure-application-availability.py "$out/captures/pair-healthy"
```

<a id="соединения-retain-с-postgresql"></a>

#### Retain 连接到 PostgreSQL

在`pair`和`failover`的假想中，PostgreSQL 18保留了客户证书的验证，授权，后端准备，以及断开等步骤。 `postgres-sessions.log`日志包含两个工作进程 s的初始事件，介于同一计划的服务器标记之间。 两者都使用`fixture_retain`登录。 活动按会话标识符PostgreSQL分类。 每个复制品都有自己的Kubernetes证书，因此其请求可以通过API审核单独核实。

两个`pg_stat_user_functions`读数之间`pipeline_api.manage_secureworkload_finalizer`调用次数的变化，应当与完成的SQL执行次数吻合。 `postgres-function-calls.json`中的快照将读数与主数据库，计划和经验时间联系起来。 在核实日记的完整性时，会考虑Parse和Bind。 执行期限和连接准备的百分位数采用最近的等级法分别计算，并用微秒表示。 会话频率使用标记之间的窗口长度，包括测试环境期望。 [化合物日记PostgreSQL](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-CONNECTIONS) · [函数调用统计](https://www.postgresql.org/docs/18/monitoring-stats.html#MONITORING-PG-STAT-USER-FUNCTIONS-VIEW)

```sh
python3 -I -B conformance/releaseadmission/check-lifecycle-evidence.py --require-sessions "$out/pair"
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-sessions.py
```

如果没有测量或差异，则一个`--require-sessions`检查返回2代码。 以前的档案仍可供重新计算恢复时间。 [实验结果](../../docs/security-local.zh-CN.md#соединения-retain-с-postgresql)

<a id="нагрузка-на-несколько-объектов-retain"></a>

#### 装入若干Retain设施

在重新计算报告时，按每份复制品的笔记顺序检查其决定。 复制品必须在发布开始前确认`pinned`的计划。 重复的`released`确认是允许的。 在第一个`released`之后返回到一个更早的阶段，不兼容的动作和相位或其他的解决方案会给出代码2。

在每次实验中，都会操作一个带etcd的kube-apiserver和一个PostgreSQL。 每个注册的UID和计划，都会推出两个复制品。 每个复制品都有自己的API证书。 配对使用单独绑在一个计划上的DB角色。 对于第二个名称，测试环境在其API中创建了带有明确对象名称的招生政策副本和单独的ValidatingAdmissionPolicyBinding。 在加载前，检查是否禁止外人更改终结器，并拒绝读取每个复制品的邻居名称。

在 Linux 上，从工程根端带Docker，在`tmp/` 下指定一个新的目录。 两个实验都使用单一版本的源代码。 `APRIME_GITOPS_ENVTEST_ARCHIVE` 变量允许您在工程中传输一个已有的 envtest 归档。 收集器检查它SHA-256。 可执行的测试环境文件在容器之间传输。

```sh
out=$(mktemp -d "$PWD/tmp/retain-queue-XXXXXX")
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 1 --output "$out/one"
python3 -I -B conformance/releaseadmission/check-retain-queue.py --objects 2 --output "$out/two"
python3 -I -B conformance/releaseadmission/retain_queue_evidence.py "$out/two/evidence.json"
python3 -I -B conformance/releaseadmission/test-retain-queue.py
```

每个对象都收到8个连续的注解修改，并随原UID和当前resourceVersion 的DELETE请求。 检查会绘制API的响应，每个复制品的 stdout，其队列的直方图，Execute PostgreSQL字符串和终结器函数计数器。 公共`evidence.json`包含初始测量。 `result.json`包含计算出的平均值。 [成果表和计量界限](../../docs/security-local.zh-CN.md#очередь-retain-и-общая-база)

<a id="расчёт-времени-по-сохранённым-журналам"></a>

#### 按保存的日记计算时间

从工程的根部，队伍在现场阅读ZIP，交叉检查校验和，并通过API日志，数据库，过程验证每个计划。 JSON列出了UID，计划，两个审计事件的识别符，初始时间戳，持续时间以微秒计，以及情景范围。

首个档案包含5个运行，并拥有SHA-256 `d3394c35fa4f528110601e2f5e0d04ddee34358370bf74d75e22332cb7e46d1b`。 在第二个档案中，测试环境也注意到从返回的复制品中接收`released`字符串的时间。 在每一个归档中，`sources.json`表示运行的起源。

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-times-2026-11-27.zip
python3 -I -B conformance/releaseadmission/measure-retain-times.py conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip
python3 -I -B conformance/releaseadmission/test-retain-times.py -v
```

同样的计算也适用于上一节中两个自补的计算。

```bash
python3 -I -B conformance/releaseadmission/measure-retain-times.py "$out/pair" "$out/failover"
```

返回度量符需要返回过程中同一最终对象的第一个完成的GET。 审计工作与证书和整个过程的存续时间有关。 重复一个UID和计划，一个自相矛盾的日志或对`recovered`的测量没有这样的响应，产生代码2。 [5 个运行的值](../../docs/secureworkload-retain-times-2026-11-27.json)

在新运行的`pair`和`failover`中，观察者读取返回过程的 stdout。 收到第一行译名后，记录时间为UTC。 在`restart-stdout.json`中，这个瞬间被存储，第一行的PID和SHA-256连同该线的翻译。 校验将字节与`restarted.jsonl`比较，将`released`溶液与计划与操作比较，将命名请求的时间与API进行比较，并随后对主数据库进行测量。 与`timed_restart_stdout=true`运行时，没有记录会给出代码2。 在两个档案的联合计算中，`timed_restart_count`字段显示直接测量接收时间的运行次数。 [与 stdout 测量的间隔](../../docs/secureworkload-retain-stdout-2026-11-27.json)
