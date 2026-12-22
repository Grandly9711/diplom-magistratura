# Argo CD 如何读取发布健康状态

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

SecureWorkload 保存请求代数、已观测代数和证明引用。健康规则先对照对象和条件的代数，再显示状态。

先读取对象的 UID 和 `metadata.generation`，与已观测代数和条件核对，然后使用独立取得的证明字节验证 `status.attestation.digest`。重放旧 JSON 可重现历史显示。运行中应用的可用性要用独立请求验证。

**如何解读结果**

新一代请求不能继承上一代的成功结论；引用的内容及其签名由独立消费方验证。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 对象代数 | UID 区分同名重建对象。Generation 标识发布状态应描述的请求版本。 |
| 证明引用 | 摘要定位精确报告。消费方独立于 Argo CD 的显示核验其签名、预期目标及评估时刻。 |

实现 · [check-status-replay.py · main](check-status-replay.py#L173)

检查或样例 · [check.py · main](check.py#L73)

[术语定义](../../docs/wiki/entities.zh-CN.md#gitops) · [流程](../../docs/wiki/workflows.zh-CN.md#publication)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/gitopshealth/check.py --help
```

<a id="record"></a>

<a id="состояние-secureworkload-перед-испытаниями-на-кластере"></a>

## SecureWorkload 在集群测试前的状态

Argo CD读取一个`SecureWorkload`的快照，并显示当前一代的状态。 该规则处理`metadata.generation`，`status.observedGeneration`，生成条件和通过`status.attestation.digest`对结果的引用。 签名验证 DSSE 和确切目的由NeGNU SHUE消费者以其注册的根进行。 [地位合同，§2.2](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md) · [核查已签署的结果](../podoutcomeverify/README.zh-CN.md)

| 快照观测数据 | 显示 |
|---|---|
| 世代匹配，一个活动 `Verified=True`，填充的行 摘要 | `Healthy` |
| 当前`AttentionRequired=True`或`Rejected=True`，包括同时的`Verified=True` | `Degraded` |
| 没有状态、生成过时、结果不明、运行中或摘要缺失 | `Progressing` |
| 复制 `Verified` 或删除先前确认的资源 | `Progressing` |

核查触发每个快照的常规`argocd admin settings resource-overrides health`。 CLI得到本地的`argocd-cm`，空的`argocd-secret`和Kubeconfig没有集群。 退出代码和打印状态都经过检查。 `aprime.example.test`域名由测试夹具所有。 命令从工程根部执行，在`PATH`中为CLI。 [帮助 Argo CD](https://argo-cd.readthedocs.io/en/stable/user-guide/commands/argocd_admin_settings_resource-overrides_health/)

```sh
argocd version --client --short
python3 -I -B conformance/gitopshealth/check.py --argocd argocd
python3 -I -B scripts/check-aprime.py --argocd argocd --output tmp/predeploy-source-01
```

为了安装，Lua碎片是为现有的`argocd-cm`中的`data["resource.customizations.health.<группа>_SecureWorkload"]`键设计的。 该组由商定的CRD定义。 规则不需要`useOpenLibs`字段。 [卢亚规则](../../k8s/argocd/secureworkload-health.lua) · [在Argo CD区建立保健机构](https://argo-cd.readthedocs.io/en/stable/operator-manual/health/)

<a id="подготовка-манифестов-без-кластера"></a>

### 编制无组别的宣言

从工程的根部可以收集第一次测试的材料，并验证其内容。 配置文件使用`kubectl kustomize`和`argocd admin settings resource-overrides health`客户端命令。 Go附件和附属物装在一个一次性的Docker容器内。 在报告的印刷目录中仍保留`versions.txt`，`manifests.log`和`manifests/`目录，并附有最终的YAML和校验和SHA-256。

```sh
sh conformance/gitopshealth/run-docker.sh --manifests-only
```

要使用本地文件运行，请在工程内设置绝对路径。 `APRIME_GITOPS_ARGOCD_FILE`接收CLI Argo CD 3.6.4，`APRIME_GITOPS_KUBECTL_FILE`接收kubectl 1.37.3。 对于带有API的剖面图，设置`APRIME_GITOPS_APISERVER_FILE`为kube-apiserver 1.37.3，而正式的`etcd-v3.7.4-linux-amd64.tar.gz`为`APRIME_GITOPS_ETCD_ARCHIVE`。 与其分别的Kubernetes文件，不如用`controller-tools/envtest/kube-apiserver`和`controller-tools/envtest/kubectl`元素传输`APRIME_GITOPS_ENVTEST_ARCHIVE`。 当与著名的1.37.0版本匹配时，容器会得到固定的1.37.3。 Linux/amd64.集装箱在使用前检查每批货物的SHA-256。 [固定版本和哈希值](prepare-tool.sh)

| 入口 | 谁在用它？ | 本地检查什么 |
|---|---|---|
| [平台](../../k8s/argocd/status-rehearsal/platform) | 专门测试组管理员 | 四谛物。 来自envtest的CRD在`v1alpha1`版本中宣布了`/status`子资源。 在命名空间中，`test-ns`角色和RoleBinding赋予mTLS用户`aprime-publish-one`读取`release`的权利，并用`/status`进行更新。 |
| [工作量](../../k8s/argocd/status-rehearsal/workload) | Argo CD 应用程序的 Git 路径 | 完全是一个`SecureWorkload`，名称是`test-ns/release`和球场`spec.revision: one`。 UID和一代人以后会指定API。 |
| [配置组件 Argo CD](../../k8s/argocd/Kustomization) | 署长Argo CD | 通过`components`将包含在现有的Kustomize与`argocd/argocd-cm`的重叠中。 在测试环境组的键下增加了一个Lua规则。 名称ConfigMap，标记和其他设置被保存。 [连接示例](testdata/argocd-settings/kustomization.yaml) |
| [审计政策](../../k8s/argocd/status-rehearsal/publisher-audit.yaml) | 署长kube-apiserver | 对于出版商的查询，设定了`Metadata`级别，包括最终响应阶段。 这是针对单个 测试环境 的本地 API 配置文件。 |

在`kubectl`准备后，最终的YAML可以在三个指令的构建环境中输出。

```sh
kubectl kustomize k8s/argocd/status-rehearsal/platform
kubectl kustomize k8s/argocd/status-rehearsal/workload
kubectl kustomize conformance/gitopshealth/testdata/argocd-settings
```

`manifests/argocd-cm.yaml`以测试ConfigMap显示结果。 对于它的设置，管理员会将组件连接到其安装的原ConfigMap。 `aprime.example.test`组和一个`spec.revision`场作为状态出版测试。 集群运行需要激活API审核，向出版商发出带有指定用户名的证书，注册一个物理集群，并将签名结果与API UID和发布的生成联系起来。 然后，权利可以用API的回复来衡量，再投递可以用成功审计条目的数量来衡量。 [签字结果的登记](../podoutcomeverify/README.zh-CN.md#сохранение-и-восстановление-публикации)

<a id="проверка-через-kubernetes-api"></a>

### 通过Kubernetes API核查

从 Linux 工程的根部与 Docker 一起运行一个命令。 它创建了一个单独的`tmp/gitops-check-*`目录。 下载、缓存和组装都在一次性容器内。 工程目录已连接用于读取。 为报告分配了一个新的有记录权的目录。 Docker 退出后移除容器。

```sh
sh conformance/gitopshealth/run-docker.sh
```

测试环境 用途 `controller-runtime` v0.25.3，API Kubernetes v1.37.3，etcd 3.7.4，kubectl 1.37.3 和 CLI Argo CD v3.6.4。 两个客户端在命名空间测试中得到了不同的认证和角色。 控制器通过API读取对象，检查存储记录与集群，命名空间的绑定，名称，UID和生成。 当用`/status`写时，它会传送读数的`resourceVersion`。 通过定期调查，您可以在不改变CR的情况下看到操作的完成情况。 过渡时间取自交易记录。 [出版守则](../../internal/aprime/adapters/secureworkload/status.go) · [装入文档](https://pkg.go.dev/sigs.k8s.io/controller-runtime@v0.25.3/pkg/envtest)

| 场景 | 测试环境 正在观看什么 |
|---|---|
| GitOps客户端在`/status`中写，状态客户端更改`spec`或者在另一个命名空间中写。 | API返回三个HTTP 403 s。 两位客户对Deployment和`dryRun`的要求又产生两个HTTP 403 s。 在允许的请求中，Kubernetes只存储相应的子资源字段。 |
| 一项成果面临的两个挑战 | 客户端有一个成功的记录。 读取的对象在重复后具有相同的`resourceVersion`。 |
| 读写之间的`spec` 变化 | API响应HTTP 409。 该天体具有一代2，前身为1。 在读取了2世代的条目后，`AttentionRequired`即发布。 |
| 删除和创建同名资源 | API给出了新的UID和1的一代。 试图重排前一个UID的记录，在联系`/status`之前以错误告终。 |
| 成功录制后，客户端失去了回应。 | 测试夹具返回`unexpected EOF`客户端。 新副本读取了记录状态。 客户已经注册了1个PUT。 |
| Kubernetes 来源和活动调查 | 只有测试记录才有变化。 以下调查公布的是同代人的结果。 然后，通过手表，来到第一个列表之后创建的UID对象。 处理一个前对象的元数据在`/status`中保存一个记录。 |
| CLI Argo CD 读取 API 的五个对象 | 发布前`Progressing` 发布后`Verified` 发布后`Healthy` 发布后`Progressing` 发布后`AttentionRequired` 发布后`Degraded` 发布后`Progressing`。 |
| 已签署结果和回执 A | 消费者重新检查结果，Witness和Operation /Effect/Attempt和两个摘要 回执所期望的资格。 `/status`的初始条目给出了HTTP 200。 重复时，会保存对象的版本。 |
| 异形结果、损坏的签名、与登记或回执不符 | 阳性对照 A和B都有各自的根。 对于配置文件 A 中的失败，客户端返回一个错误，在客户端注册为0 PUT 的proxing观察者HTTP，管理员读取对象时没有状态。 |
| CLI 读取四个签名体验对象 | 出版前，在世代变化期间和再创作后 – `Progressing`。 对于接受的结果——`Healthy`，从条件开始的历史评估时刻。 |

版本以`versions.txt`记录。 `gate/`目录包含`checks.json`概要，`secureworkload-envtest.stdout.txt`日记，9个`gitops-snapshots/*.json`对象，以及CLI `argocd-envtest-health.stdout.txt`和`argocd-issued-health.stdout.txt`结果。 一组17固定示例被存储在`argocd-health.stdout.txt`中。 随着容器内部已经准备了环境，`scripts/check-aprime.py --envtest-assets DIR --argocd CLI --output NEW_DIR`参数也选择了同样的步骤。 [信封测试二进制文件](https://github.com/kubernetes-sigs/controller-tools/releases/tag/envtest-v1.37.0) · [Argo CD的释放](https://github.com/argoproj/argo-cd/releases/tag/v3.6.2)

<a id="источник-подписанного-результата"></a>

### 签名结果的来源

`NewPodOutcomeSource`接收UID注册，并使用摘要发布的信封，预期的交易上下文，公共验证器和输出签名结果的CR生成。 在每次绑定匹配时，它都会检查`AsOf`模式的DSSE字节。 身份识别器来自经核实的签名。 摘要必须与回执相同，并单独注册。 回执的进入时间必须在收到证书和历史核查时间之间。 数据库标签。 `boundTarget.uid`字段与`Ownership=unbound`没有结果。 [出版物](../../internal/aprime/adapters/secureworkload/pod_outcome.go) · [公共消费者](../podoutcomeverify/README.zh-CN.md)

经验使用两对档案文件。 配对A取自`696d5ad5f30539437c14255937643cf5e77e45bb:live-01`树，对B取自`b4c531179a8c83cb4f537a1cecea9f1cdc1d2861:live-03`。 预期的摘要信封从消费者的存储副本中计算出来。 回执及其信封副本取自一份单独报告的`signed[].result`记录。 UID与生成生成可一次性的API。 测试环境曾经在出版商第一次打电话之前将他们与预期的交易联系起来。 在Git的地方历史中，两棵树都是需要的。 [正在提取公共文件](../podoutcomeverify/check-cluster-reports.py)

<a id="перезапуск-издателя-с-сохранённой-регистрацией"></a>

### 以已保存的注册恢复出版者

注册后，出版商通过独立传输的SHA-256下载精确的字节配置，预期的工作和回执。 这使得您可以重新连接到之前的UID和内存丢失过程后的生成。 测试环境 记录了已经发布的归档结果。 进入状态的时间来源于回执出口。 每份出版物都再次检查签名信封的真实性。 [CLI 模式和文件格式](../podoutcomeverify/README.zh-CN.md#сохранение-и-восстановление-публикации)

| 经验的条件 | 何处看。 | 判定条件 |
|---|---|---|
| 原简介A的两次独立发射 | 静态 CLI | 与`StoredAt`，`AsOf`和`CurrentTrust=false`的结果相同 |
| 仅在有效窗口内将 `StoredAt` 更改为 1 μs | CLI，由出版商下载的源代码，当前 API 对象 | 注册配置文件失败，`/status` 中为零，没有状态字段。 同一个信封通过一个普通的签名验证。 |
| API保留了签约地位，客户端获得了`unexpected EOF`。 | HTTP 出版者代码，独立阅读 API | 新副本重新加载注册。 在答题列表中，一个HTTP 200，`resourceVersion`被保存。 |
| 重启后，他们更改了生成方式，或以同名重造CR。 | UID，代数，`status`在API中 | 2一代仍然拥有相同的`observedGeneration=1`。 新UID没有地位。 没有额外的`PUT` s |

过程代码和 stdout 大小用`gate/pod-publication-registration.stdout.txt`写成，出版商在`gate/secureworkload-envtest.stdout.txt`的观察。 对于这种经验，公共出口和一次性kube-apiserver和etcd就足够了。 [API 回归检查](../../internal/aprime/adapters/secureworkload/issued_envtest_test.go)

<a id="разовая-публикация-из-командной-строки"></a>

### 从命令行一次性发布

`aprime-secureworkload-status`命令接受保存的Pod v2注册，并接受操作员指定的单独的API配置。 她为历史时间`AsOf`验证署名出版物，然后用确切名称读出一个`SecureWorkload`。 当UID和生成重合时，它会比较预期状态和由此而来的状况。 如果您需要记录，请发送到`/status` UID，只需读取`resourceVersion`和新状态。 对于记录后的成功，客户端会检查返回的API对象，状态和新版本。 [团队代码](../../cmd/aprime-secureworkload-status/main.go) · [API读写](../../internal/aprime/adapters/secureworkload/publish.go)

为了重复项目根部的经验，发射`sh conformance/gitopshealth/run-docker.sh`。 指令和kube-apiserver在一个一次性容器内运行。 当为单独的装配和调用容器准备操作员配置时，执行以下命令。

```sh
go -C cmd/aprime-secureworkload-status build -buildvcs=false -mod=readonly -o /tmp/aprime-secureworkload-status .
/tmp/aprime-secureworkload-status run-once "$api_profile" "$publication_dir"
```

出版目录包括`registration.json`，`config.json`，`expected.json`和`receipt.json`。 `config.json`中提到的公共文件必须通过注册路径访问。 API 剖面图存储了在可信注册期间获得的列表的校验和以及物理集群与数字地址TLS的绑定。 以下为测试环境的数值图。 每个摘要字段需要前缀`sha256:`和64小写十六进制数字。 [登记的筹备工作](../podoutcomeverify/README.zh-CN.md#сохранение-и-восстановление-публикации)

```json
{
  "Version": "aprime-secureworkload-status/v1",
  "ClusterIdentity": "sha256:<зарегистрированный кластер>",
  "APIGroup": "aprime.example.test",
  "APIAddress": "127.0.0.1:6443",
  "RegistrationDigest": "sha256:<точные байты registration.json>",
  "CADigest": "sha256:<точные байты файла CA>",
  "CredentialDigest": "sha256:<DER клиентского сертификата издателя>",
  "TLS": {
    "CAFile": "/profile/api-ca.pem",
    "CertificateFile": "/profile/status.pem",
    "KeyFile": "/profile/status.key",
    "ServerName": "api.fixture.test",
    "LeafSPKIDigest": "sha256:<SPKI сертификата сервера>"
  }
}
```

| 条件 | 行为 |
|---|---|
| 注册对象，状态不同 | `GET`，然后为`PUT /status`。 确认API后，stdout以`Action=updated` 出现回执。 |
| 状态已经匹配。 | 1`GET`，回执带`Action=unchanged`并读作`ResourceVersion` |
| 不匹配标点，UID 或生成，API 拒绝访问或返回冲突 | 代码为1，空转号为stdout。 在消除了这个原因后，新的发射再次读取了这个物体。 |
| 录音过程中通信中断。 | 代码为1，空转号为stdout。 录音本可以幸存下来 通过 `GET` 新建发射验证状态和版本 |

对于命名的角色，在选定的组中`get`代表`secureworkloads`，`update`代表`secureworkloads/status`，而命名空间则已经足够，两种规则都给出了`resourceNames: ["release"]`。 工作角色中的名称由经营者决定。 在测试环境中，API为出版商单独写出`Metadata`级别审核，并带有阅读权的审查角色。 在`gate/secureworkload-command-audit.jsonl`中，可以看到路径，角色，动作和响应代码。 TLS失败即使在TCP连接后也能使此日志空出。 [检查团队和两个流程](../../internal/aprime/adapters/secureworkload/command_envtest_test.go) · [核实答复损失](../../internal/aprime/adapters/secureworkload/command_reply_envtest_test.go)

<a id="сверка-первой-записи-и-повтора"></a>

### 核对第一次记录和重复

`sh conformance/gitopshealth/run-docker.sh`全面启动后，在`gate/status-replay/`同一本地APIenvtest设施上连续两次向员工团队发出呼叫。 在出版商推出之前，测试环境注册了UID，与存档信封A的摘要一起生成资源。 核查人从已登记的公共材料中核实签名的字节，并将历史结果存储在`verified.json`中。 API客户端的私钥只在过程时间目录中使用。

| 来源 | 档案。 | 意 见 |
|---|---|---|
| 出版商 | `capture/{first,replay}.exit`, `*.stdout.json`, `*.stderr.txt` | 这两个过程都以0代码结束。 第一回执包含`updated`，第二`unchanged`。 |
| 拥有阅读权的独立客户端API | 同一目录中的`capture/before.json`，`after-first.json`，和`after-replay.json` | 1 UID，生成与内容 `spec`。 首张唱片更改`resourceVersion`。 重播后，版本和状态得以保留。 |
| 审计 API | `capture/first.audit.jsonl`, `capture/replay.audit.jsonl` | 在第一个窗口中，GET和PUT在`/status`中可见，第二个窗口是GET。 所有答案都编码为200。 在PUT中，`objectRef.uid`和`objectRef.resourceVersion`在录制前匹配对象。 |
| 注册的核查人 | `verified.json`, `public/A/`, `registration.sha256` | 状态与操作，效果和尝试，摘要信封，评估时间和条件的过渡时间的识别特征匹配。 `CurrentTrust=false`代表历史政权。 |

调节码接受`resourceVersion`为不透明字符串。 输出代码**0**(`consistent`)，是指列出的所有观测结果都一致。 **1**(`mismatch`)表示第一个差异或格式错误。 **2**(`insufficient_evidence`)是指没有强制监控，如PUT审计中的对象版本。 `reason`字段表示测试停止的地点。

要播放回放，请设置`replay`作为保存目录的等效路径。 抓取检查与Python 3和标准库合作。

```sh
python3 -I -B conformance/gitopshealth/check-status-replay.py "$replay/capture" \
  --verified "$replay/verified.json" --api-group aprime.example.test --writer aprime-publish-one
python3 -I -B conformance/gitopshealth/test-status-replay.py -v
```

和解的证据力量取决于其投入的来源。 对于一个独立的签名验证，用预接收的可信任的针头运行`aprime-pod-outcome-verify --registered "$replay/public/A" --pin "$registration_digest"`，并通过`--verified`传递成功的stdout。 `config.json`方法包括在登记中。 在传送工具箱时，沿着最初的绝对路径搭载公共材料。 在旁边保存的针头复制了教育经验的注册。 对于工作资源注册和PIN，由运营商提供。

在这个经验中，在`127.0.0.1`上可单独获得一个API，发布地址到Kubernetes服务的终点则被禁用。 这足以使用一个单一的回转接口运行。 API为专用出版商写下`Metadata`级屏蔽审计，与`ResponseComplete`事件。 发射边界之间连续两段源日志被保存。 当收集到另一个API时，您需要全覆盖这个角色，约定的边界和一个完整的旋转日志。 如果在转移前从副本中删除一个字符串，那么一个文件核对以检测遗漏可能是不够的。 结果涉及记录历史观察和两次出版商通话。 [正在检查抓取](check-status-replay.py) · [收集主要意见](../../internal/aprime/adapters/secureworkload/command_evidence_envtest_test.go)

<a id="права-на-чтение-квитанции"></a>

### 阅读权 回执

`sh conformance/gitopshealth/check-store-access.sh`团队在Docker中创建了本地Unix套接字的一次性PostgreSQL。 它使用历史基础，OperationStore迁移和调度门依赖，然后打开两个学习用户之间的单独连接。 stdout中的JSON包含实际权利，字段名称，以及服务器响应。 在stderr中，可以看到应用的文件和预期的SQL失败。 0代码要求两种故障的状态和原因相同。

| 边界 | 可观察财产 |
|---|---|
| SQL API 签名 | `pipeline_pod_outcome_signer`获得读取回执的权利，开始一个签名回合并接受一个信封。 在一个空域上，注册的签名者去寻找尝试并获得`23514`。 |
| 出版商教育LOGIN | 如果API电路有`USAGE`，则读取的调用得到`42501`。 在标准方案中，出版商使用公共文件导出。 |
| 与CR的通信 | 签名表存储尝试，命令，摘要，信封和接收时间。 035电路存储目标Deployment的身份。 在036计划中，一个单独的条目将UID和生成CR与被接受的意向连接起来，然后与计划和操作连接起来。 |

对于阳性对照，则使用前两次成功从PostgreSQL读取的stdout字节。 `pod-publication-registration`阶段对照独立的预期行动对其进行测试。 在`secureworkload-envtest`中，出版商使用读-A stdout来进行第一次写作和重复。 测试环境从当地API接收UID和生成，并履行这种体验本身的束缚。 [出口和团队](../podoutcomeverify/README.zh-CN.md#экспорт-квитанции-из-operationstore) · [目标接受协议，§4.1](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md) · [SQL检查](testdata/store-access.sql)

<a id="границы-результата"></a>

### 成果的界限

CRD描述`spec.revision`和可选`spec.clientRequestID`。 合成录音用于检查冲突，重复和失去反应。 对于DSSE体验，则使用之前接受的结果的导出。 状态显示在指定时间最后一次公布的目视，以历史`CurrentTrust=false`模式出现。 读取下一张记录的错误留下了先前的状态。 电话 SQL 读取函数为 回执 输入 028 迁移是一个签名函数。 [移徙 028](../../sql/operationstore/028_pod_outcome_signing.sql)

`TestIntakeObservationsEnvtest`测试在创建，规格修改和再造后通过Kubernetes API读取一个CR。 完全发射时，三个答案位于`gate/intake-observations`。 与PostgreSQL 036的单独体验将它们用于第一次接待。 要公布新业务结果，仍须公布已签名的Pod结果，以便其尝试，并将经核实的出口转让给出版商。 [经验和全权证书](../releaseadmission/README.zh-CN.md#первая-приёмка-secureworkload)

为进行部署测试，仍就API域名，Pod模板字段，发布权限和删除CR 达成协议。 端到端测试应当将CR与OperationStore，Guard，Executor，ObservationWitness以及有效发放的认证链接起来。 带有两个复制品的HA和回收Advisor实验有单独的标准。 [打开合同事项，§9](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md) · [标准GitOps和HA](../../docs/wiki/records/handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md)

<a id="публикация-с-регистрацией-по-попытке"></a>

### 附有登记意图的出版物

`sh conformance/gitopshealth/run-docker.sh`全面推出 省下公众出入口 以及`gate/store-publication`历史验证结果。 `capture/`包含Stdout，stderr，返回代码，快照对象和Kubernetes对每次发射的审计记录。 核查员读取了已存档的标志A的回执和预期的工作。 对于阳性对照，测试环境从存档的SQL中恢复调度数据，并在目前的本地API中获得UID和目标生成。

| 场景 | 工作人员出版商和当地的API审计 |
|---|---|
| 第一个进程，商定数据 | `updated`，GET 200和200状态的一个PUT子资源。 |
| 新程序，同样的登记 | `unchanged`，一个GET 200。 该天体的版本已幸存下来。 |
| 注册后，尝试文件中的Operation ID被更改。 | 代码 1，是0审计中一个空的 stdout，出版商事件。 管理员在调用前后确认对象身份。 |
| 资源重现为同名，再次生成 1 | 代码 1，1 GET 200，状态记录 0。 新UID仍然有其原始版本和空状态。 |

`CurrentTrust=false`在指定时间`AsOf`的正结果。 单独的经验在PostgreSQL中创造了新的尝试，并需要回执的检查来注册。 新尝试的全周期需要她自己观察Pod和签名。 [PostgreSQL测试](../releaseadmission/README.zh-CN.md#попытка-принятой-операции) · [Kubernetes API 上的经验代码](../../internal/aprime/adapters/secureworkload/command_evidence_envtest_test.go)

<a id="издатель-и-argo-cd-во-время-удаления"></a>

### 删除时的出版商和Argo CD

管理员将DELETE与UID一起发送，`resourceVersion`读作CR。 局部的API显示为`deletionTimestamp`，并在测试的终结器上持有此天体。 发送之前读作`/status`的个人客户端接收HTTP 409。 独立的GET确认，这次故障后该设施将予维护。

最初注册v2的工作人员出版商以代码1结束。 他的账户审计有1个GET 200和零状态记录。 移除后，生成量从1增加到2。 因此，测试环境对同一UID的v1注册失败和实际的2生成分别进行检查。 存档签名在此控制中检查，出版商在 GET 之后再次停止。 在移除终结器测试后，出版商收到GET的404。 如果创建一个同名的CR，旧出版商会看到新的UID，并留下状态空白。

用于活动CR的CLI Argo CD 3.6.2 返回`Healthy` 具有历史验证时间。 在DELETE之后，它返回`Progressing`和`Pending deletion`，名称为终结器。 返回`Healthy`的Lua规则在删除时给出了同样的结果。 在单独的测试夹具中，带条件的`AttentionRequired`被移除的CR也收到`Progressing`。 诊断时，将CR本身和PostgreSQL操作状态改为。 [同步验收](../releaseadmission/README.zh-CN.md#удаление-cr-при-открытом-допуске) · [API、CLI和OBD观测结果](../../docs/secureworkload-retain-2026-11-26.json)

<a id="сохранение-существующего-deployment-при-удалении-cr"></a>

### 删除 CR 时保留已有的 Deployment

完整的Docker运行包括`TestRetainExistingDeploymentEnvtest`。 在`gate`变量中，从输出报告目录中记录`gate`子目录的路径。 要重复对账，已足够保存 JSON 文件 和 Python。

```sh
python3 -I -B conformance/gitopshealth/check-retained-deployment.py "$gate/existing-deployment/capture"
```

在私人的Kubernetes API中，预备角色创建了零复制的`Deployment test-ns/application`。 此时，GET `SecureWorkload test-ns/release`返回404。 CR随后被创建，出版商公布其历史地位。 在清除过程中，CR保留了测试终结器。 测试环境拍摄，等待404响应GETCR，并创建同名的CR。 新创建的CR还有另一个UID。

| 发生什么事？ | 判定条件 |
|---|---|
| 在删除前、删除期间、删除终结器之前、消失后和重现CR之后的物体 | 5个200回复来自1个Deployment。 与 UID，生成，`resourceVersion` 和所有 `spec` 配合，API 在以默认值创建时返回。 |
| 权利和对API的修正 | 筹备角色有1个POST201。 GET给个人读者一个不同的名字，403。 在对部署及其次资源的全面审计中，经过准备后，`test-ns`中只有6个GET s。 5个成功的答复中每个都与API事件比对`Audit-ID`和查询间隔。 |
| 拥有 | Deployment缺乏`ownerReferences`，`argocd.argoproj.io/tracking-id`抽象和`app.kubernetes.io/instance`标签。 从测试夹具的主人注释保存下来。 |

`capture`目录包含原始答案，完整的`deployments.audit.jsonl`和`retained-deployment.json`的结果。 一个`test-retained-deployment.py`全程检查会更改记录的单个副本，并预期失败，包括另一个UID，图像变化和超额拒绝的PATCH。 Envtest在这里运行着kube-apiserver和etcd。 Kubernetes垃圾收集器的动作，真实的Argo CD的prune和自动决定去除终结器需要单独测试。 [经验的结果](../../docs/secureworkload-existing-deployment-2026-11-26.json)
