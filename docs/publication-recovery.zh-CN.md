# 重新启动后恢复NeGNU SHUE出版物

<details>
<summary>其他语言</summary>

[Русский](publication-recovery.md) · [English](publication-recovery.en.md) · **简体中文**

</details>

<a id="восстановление-публикации-a-после-перезапуска"></a>

25 11月 2026号。 分公司`main`，基地HEAD `947e2c3bed07708831ad17369fe62114135812e1`。 在工作树上的经历之前，出版社和测试环境已经进行了编辑。 Diff覆盖了与原始工作树相关的这一经验变化。 抖动 (本地运行记录 `tmp/gitops-registration-562v78n8/registration.patch`) · 工作前状况 (本地运行记录 `tmp/gitops-registration-562v78n8/status-before.txt`) · 源文件和最终文件的校验和 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/patch-check.json`)

<a id="исследовательский-вопрос"></a>

## 研究问题

在进程内存丢失后，能否为相同的`SecureWorkload`一代发布同样的签名结果，并找到一个回执写入时间替代？ DSSE签名确认了信封的内容。 `StoredAt`时间从回执的公开出口中分开。 它将`lastTransitionTime`设定为Kubernetes状态。 在这个实验中，时间在允许的间隔内被改变，保存了信封的每个字节。

<a id="что-изменилось"></a>

## 什么变了？

`aprime-pod-outcome-verify`团队增加了1次注册准备和阅读。 在准备中，操作员指定集群，命名空间，名称，UID，生成和预期的摘要信封。 客户端验证`AsOf`期间的签名和预期工作，然后以SHA-256精确的配置字节，预期工作，和回执发布一份清单。 读者通过独立配置接收宣言本身的SHA-256。 它在解析其内容之前检查这个金额和所有三个文件，然后重复加密验证。 出版商每次阅读注册结果时都会使用相同的校验码。 [登记的实施情况](../internal/aprime/bootstrap/podoutcomeverify/registration.go) · [核查已签署的出版物](../internal/aprime/application/podoutcomeverify/publication.go) · [出版商](../internal/aprime/adapters/secureworkload/pod_outcome.go)

阳性对照来源于初始数据A。 在当地历史中，Git是`696d5ad5f30539437c14255937643cf5e77e45bb`树，目录为`live-01`。 信封的单独副本是历史消费者的，回执取自`signed[].result`报告。 SHA-256 信封 - `499291f72297d8df4c9a9a2e0d862397d8cb9bb1a28d81ccdf6c118aa46c5e29`。 具有自己签名和根的档案也用于一个外星集群B。 CLI在不同的过程中工作。 在测试环境 API上，在一个测试过程中创建了新版的出版商。 每次修复后，他们都重新进行了注册。 [编写公开档案A和B](../conformance/podoutcomeverify/check-cluster-reports.py) · [测试 CLI](../conformance/podoutcomeverify/test-registration.py) · [测试 API](../internal/aprime/adapters/secureworkload/issued_envtest_test.go)

<a id="измерения"></a>

## 计量

所有时间都低于 - UTC。 两个回执时间变体都位于`AsOf = 2026-11-10T13:32:08.320576Z`前。

| 场景 | 预期结果 | 活动和观察员 | 成果和主要来源 |
|---|---|---|---|
| 没有保存注册的原始出版商 | 重启应显示`StoredAt` 由1 μs 转换 | 在状态源级别上，最初的构造器采用了`13:32:07.537937Z`而不是`13:32:07.537936Z`。 摘要信封匹配。 在这个维度中没有Kubernetes API呼叫。 | 原始回归被复制，测试完成时编码为1。 日刊 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/baseline.log`) · 控制测试 (本地运行记录 `tmp/gitops-registration-562v78n8/receipt_baseline_test.go.txt`) |
| 两个CLI进程，一个登记 | 保持宗旨和成果 | 两者都以代码0结尾。 所有2216字节的stdout匹配，包括原`StoredAt`和`CurrentTrust=false`。 | 过无网。 日记CLI (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| 在回执中，仅更改最后一个微秒。 | 发布前拒绝恢复 | CLI以代码1结尾，stdout - 0字节。 通常在同一信封字节上的历史CLI以代码0结束。 出版商收到下载错误，注册时间为0 PUT。 管理员无状态读取CR | 传之。 CLI (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) · API (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/secureworkload-envtest.stdout.txt`) |
| 以宣言、UID、估计时间或预期工作的字节取代回执 | 拒绝对独立圆针的每次更改 | 每个单个进程都用1代码和一个空 stdout完成。 | 传之。 日刊 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| 为损坏的签名信封重新计算的 Pin 和全部 哈希值 | 甚至拒绝 哈希值 - 符合要求的文件 | 回收和新准备返回的密码校验错误，带有 1 代码和空 Stdout | 传之。 日刊 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| 登记不完整或模棱两可，文件太大，为FIFO而不是回执 | 以拒绝结束，不挂断或做出判决 | 空针，缺少宣言，未知，重复或重新命名字段，额外JSON，缺失摘要，超限和FIFO给出代码1。 在恢复原始文件后，获得了先前的结果。 | 传之。 日刊 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cli-recovery.log`) |
| API 保留状态，但客户失去反应 | 重新加载后，注册记录不重复。 | 测试在服务器成功响应后返回了`unexpected EOF`客户端。 新出版商读出相同的`resourceVersion`。 只有一个PUT和一个HTTP 200 | 传之。 出版商的期刊 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/secureworkload-envtest.stdout.txt`) |
| 一代人改变了，然后用它以前的名字重新创建了这个对象。 | 保持登记界限 | 2一代仍然拥有`observedGeneration=1`。 新的UID一代1没有地位。 客户名仍为HTTP 200。 | 传之。 4个快照 S和CLI Argo CD分数 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/argocd-issued-health.stdout.txt`) |

<a id="повторение-и-журналы"></a>

## 重复和日记

从Linux上与Docker的项目根。 第一个命令包括集合，Go竞争，本地kube-apiserver和etcd，历史数据检查，以及CLI Argo CD。 第二段在容器中重复CLI脚本，网络被禁用，`noexec`公开文件卷。 对于第二次运行，您需要在项目目录中有一个先前已下载的Go模块的已填充缓存，与只读连接。

```sh
sh conformance/gitopshealth/run-docker.sh
sh tmp/gitops-registration-562v78n8/repeat-offline.sh
```

要在同一Go图像中重复原回归，将只读工程与`/project`连接，并在可支配容器内执行以下命令。 预计`altered receipt accepted after restart`的批准将失败。

```sh
saved=/project/tmp/gitops-registration-562v78n8
mkdir -p /tmp/original /tmp/profiles
cp -R "$saved/baseline-code/." /tmp/original
cp "$saved/receipt_baseline_test.go.txt" /tmp/original/internal/aprime/adapters/secureworkload/receipt_baseline_test.go
python3 -I -B /project/conformance/podoutcomeverify/check-cluster-reports.py --export-public /tmp/profiles
cd /tmp/original/internal/aprime/adapters/secureworkload
PROFILE_A=/tmp/profiles/A go test -buildvcs=false -mod=readonly -count=1 -v -run '^TestStoredReceiptAfterRestart$' .
```

- 初期总跑从19阶段通过18。 在CLI中，OS在程序启动前返回`EACCES`。 测试环境在测试夹具卷上放置了新的二进制，配有`noexec`。 更正后，二进制会在容器内的`GOTMPDIR`中生成。 主错误 (本地运行记录 `tmp/gitops-check-r1s1Wa/gate/pod-publication-registration.stderr.txt`) · 首轮普通赛跑 (本地运行记录 `tmp/gitops-check-r1s1Wa/gate/checks.json`)
- 为检查已知的弱点，在24上推出`govulncheck v1.9.0`基座 11月2026年，15:56 UTC。 已检查图CLI，发布器模块和发布器带有`-test -tags=envtest`。 每个过程都有0代码，输出`No vulnerabilities found.` 基本版本和退出代码 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/scans.log`) → CLI (本地运行记录 `tmp/gitops-registration-562v78n8/logs/scan-public-cli.txt`) → 出版商 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/scan-publisher.txt`) → 带有嵌入测试的发布器 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/scan-publisher-envtest.txt`)。

最终的总运行以代码0结束。 19从19阶段通过，运行前后对应的825输入文件的校验和。 检查普通运行内部的注册，以及单独检查断开的网络，给出了相同的19行日志。 它有 17 与代码 1 和 0 字节 stdout 的预期失败。 对于语法控制错误，CLI将代码返回2。 根 Go 运行还经历了Tor 路径到 `Claim`，读取方证书 期限，交付和延迟 撤销 的现有回归。 所有阶段和小组的成果 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/checks.json`) · CLI 检查 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/pod-publication-registration.stdout.txt`) · Go 竞争 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/race.stdout.txt`)

在最终经验中，API指定了`resourceVersion=228`的签名状态。 在失去响应并重启后，对象保留了这个版本。 在连续四个快照 s中，Argo CD显示`Progressing → Healthy → Progressing → Progressing`。 这些值对应了发布前状态，接受的结果，生成变化和用新的UID创建CR。 快照 已接受地位 (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/gitops-snapshots/signed_verified.json`) · 结论 Argo CD (本地运行记录 `tmp/gitops-check-u9I9gZ/gate/argocd-issued-health.stdout.txt`)

运行在 Linux/amd64 与 Go 1.26.11，Python 3.13.5，Kubernetes API 1.37.0，etcd 3.7.0 和 CLI Argo CD 3.6.2。 对于govulncheck，`govulncheck ./cmd/aprime-pod-outcome-verify`在root上按顺序执行，在发布器模块中按`govulncheck ./...`和`govulncheck -test -tags=envtest ./...`执行。 这一运行的所有工具下载和组件均在一次性Docker容器内进行。 工具版本 (本地运行记录 `tmp/gitops-check-u9I9gZ/versions.txt`) · [发射队测试环境](../conformance/gitopshealth/run-docker.sh)

容器完成后，将检查两个测试环境标记。 每个容器都剩零个容器。 Go的下载图像从准确的摘要中移除。 本次运行中的运输测试使用了本地的测试夹具 SOCKS和SAM。 清理检查 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/cleanup.json`) · 图像删除日记 (本地运行记录 `tmp/gitops-registration-562v78n8/logs/image-removal.txt`)

<a id="интерпретация-для-статьи-и-защиты"></a>

## 文章和辩护的口译

在源代码上，将回执标记移动1微秒，改变了出版商提供的具有相同签名操作的过渡时间。 在记录了确切的字节后，在记录状态之前就检测到这种替代。 答复损失另行核实。 为了真正的出版，出版商的新副本在失去回应后挽救了1个成功的PUT。 在幻灯片上，这两个维度可以在时间戳和PUT计数器旁边显示。

结论是指一个预先记录的结果，同时保持一个独立的针头。 首次登记时，经营者负责出口的产地和UID及生成与工作的关系。 信封本身并不在`StoredAt`外部字段上签名。 `CISuccess=true`对`CurrentTrust=false`的历史值是指指定的`AsOf`。 OperationStore的整个注册周期，两个复制品以及一个扩大组群的端到端输出都需要单独的测量。 [适用条件](../conformance/gitopshealth/README.zh-CN.md#границы-результата)
