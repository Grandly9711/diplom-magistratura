# A′. 来源、威胁建模和审查任务

<details>
<summary>其他语言</summary>

[Русский](original-handoff.ru.md) · [English](original-handoff.en.md) · **简体中文**

</details>

<a id="a-исходники-моделирование-угроз-и-задание-на-ревью"></a>



快照 由19 11月 2026 发布。 方案审计-`d15004d3c2e0077ca194351bf67e151c239f0911`。 接收者的任务是检查监督员对网络中介、签名数据和日记的评论如何得到考虑，并用俄文写一封信。 每项产出都需要一个版本、核查条件和可观察到的结果。



<a id="как-передать-и-открыть-проект"></a>

## 如何传输和打开项目



只需附上一个文件`aprime-d15004d3.zip`即可。 一旦解开，代理的工作目录应为`aprime-d15004d3/`。 它包含此文档，所有来自指定修订版的Git树的1 108文件，审查材料，测试节录和6个Go模块进行组装，没有网络。 存档的校验和位于其旁边的`SHA256SUMS`。 如果两个文件都被转移，收件人可以在存档目录中执行`sha256sum -c SHA256SUMS`。



关于原工作目录的10 GB 掉落在`tmp/`上。 具体报告和记录的依赖性从中选定。 `.git`历史，备份 - 完整的工作基地，收集的程序和容器图像不包括在内。 当地原始副本中的参考`origin/main`指向`a0083166`，在转发版本前有5项承诺。



业主只允许在项目目录内进行工作。 当这个边界被传送时，被解开的根会变成。 旧报告中的历史路径显示以前发射的地点。 对于当前的任务，使用下面的相对链接，并在根内创建工作文件。



此信件可随存档一同传送。



> 只在无包装的工程内工作。 阅读`handoff/HANDOFF-AGENT-2026-11-19.md`，用代码检查复核的三项结论，并拟写给主管的信。 对于每项评论，请说明已发生什么变化，经过何种审判，已经得到证实，还有哪些有待核实。 对于每项结果，请注明审计和测试环境的类型。



<a id="что-проверяет-a"></a>

## A′测试是什么？



A′是DSTU大师在Kubernetes中核查部署的原型。 对于授权的操作，一个集群，命名空间，Deployment，容器和摘要的图像是固定的。 API `201 Created`响应请求。 为了确认观测到的状态，单独的一个组件读作Kubernetes，并带有其权威，并签名结果。 当答复丢失时，系统会保留不确定性，在决定重复之前需要调节。 [审查](../../../../../README.zh-CN.md) · [建筑解决方案](../../../../../handoff/ADR.zh-CN.md) · [A。背景和定义](../../handoff/AGENT-CONTEXT.zh-CN.md)



| 铺设。 | 程序做什么 在哪里检查 |

|---|---|

| 录取 | `aprime-release-check`核实签署的释放许可证。 承认将其链接到查询和目的。 卫队决定一个精确的计划和有限的时间范围。 [核证释放](../../../../../conformance/releaseauth) · [录取](../../../../../conformance/releaseadmission/README.zh-CN.md) |

| 送来。 | `Operation`代表逻辑查询，`Effect`代表计划更改，`Attempt`代表个人尝试。 执行者v2在访问Kubernetes前修正标记并消耗分辨率。 对于保护，Create `aprime-dispatch-proxy`也会在一个独立的日记中注册分辨率，在恢复主数据库时存储。 [执行者](../../../../../cmd/aprime-executor-v2/main.go) · [许可日记](../../../../../sql/dispatchfence/README.zh-CN.md) |

| 独立监测 | `aprime-pod-witness`使用自己的证书来读取。 证人将结果与请求联系起来，并尝试并签名，Ed25519。 阅读的真实性取决于来源的真实性和证人密钥的保存。 [Witness](../../../../../cmd/aprime-pod-witness/main.go) · [监测议定书](../../../../../conformance/podobservation/README.zh-CN.md) |

| 签署结果 | 在检查证书后，程序会记录最终消息的精确字节。 单独通过KMS签字者产生ECDSA P-256的签名。 消费者将签名数据与独立设定的预期进行比较。 对于所研究的运行Pod剖面图，结果意味着观测时的字段匹配。 变化历史仍为`unknown`，对象的隶属关系为`unbound`。 [Pod结果](../../../../../conformance/podoutcome/README.zh-CN.md) · [签字合同](../../handoff/ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md) |

| 信任检查和撤销 | 离线消费者在`AsOf`中明确预定的点评价证据。 为了评价当前信任，一个个体消费者检查了该版本的密钥和独立存储的下限的当前状态。 出版商发布撤销，中继队列发送，`run-next`处理器更新收件人的检查点。 [核查制度](../../../../../conformance/podoutcomeverify/README.zh-CN.md) · [交付撤销](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md) |



入口在`cmd/`中，应用逻辑和适配器在`internal/aprime/`中，SQL在`sql/`中，测试在`conformance/`中。 `k8s/`描述了一个孤立的Jenkins集合和一个单独的观察者。 通过`SecureWorkload`与Argo CD完全融合，两个故障复制试验和一个经恢复训练的Advisor比较试验仍然是文凭的单独阶段。 [包边框](../../handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md) · [GitOps和缩放](../../handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md) · [执行情况](../../handoff/PROJECT-STATUS-2026-11-11.zh-CN.md)



<a id="как-моделировали-атаки-и-отказы"></a>

## 如何模拟攻击和否认



来自22 October的模型描述了入侵者通过他的进入。 例如，一个网络中介可能取代一个节点，而一个受损的数据库角色可能试图记录他人操作的结果。 STRIDE被用于在随后的分析中对威胁进行分类。 在编写报告期间，将调解技术与MITRE ATT和CK T1557进行了比较。 这些材料不转载特定APT-团体的运动。 A1 - A15程序被接受为情景列表，整个列表中单程运行具有`NOT RUN`状态。 [威胁模式](../../handoff/THREAT-MODEL-2026-10-22.zh-CN.md) · A。试验历史和方法 (本地运行记录 `tmp/agent-handoff-2026-11-19/context/supervisor-report-2026-11-11.md`)



测试设置了有效的查询，并单独更改了一个条件。 我们检查了程序的响应，以及检查边界以外的后果 - 是否到达了 HTTP 查询，数据库字符串是否改变，是否有第二个 Creat 出现。 对于单独拷贝中的一部分套件，放松了一次安全检查，并检查测试是否准确检测到这一变化。 以下是各次发射的结果。 日志编号是指具有主要结果的应用程序 (本地运行记录 `tmp/review-supervisor-2026-11-19/aprime-evidence-2026-11-11.zip`)内部的`logs/`目录。



| 场景 | 他们是如何检查和观察的？ |

|---|---|

| 服务器的替换，包括信任的 证书颁发机构 | Go测试提升了带有测试证书的本地HTTPS服务器。 另外，还给出了其公钥(SPKI)的不正确的证书颁发机构，服务器名称和指纹。 在所有三种情况下，客户端都返回了一个错误，即计数器。HTTP 服务器上的请求保持为零。 在Docker中单独旋转证书，四个数据库客户端连接到TLS 1.3上的新数据，HTTPS服务以代码200响应，之前的五个客户都被拒绝。 日志 01 - 02 (中文(简体) )。 [HTTP 测试失败](../../../../../conformance/observation/runtime_test.go#L127) |

| 替换已签名的字节、消息类型或目的 | Python独立形成的字节用于DSSE的签名，OpenSSL创建了参考Ed25519的签名，组装了Go的CLI验证了签名，并期望摘要。 四个积极的例子和八个预期的失败都过去了。 发现有五处故意放松保护的情况。 对于剖析器，15 - 第二位的Go模糊运行会被单独保存。 在检验释放许可时，还检查了带有他人目的或要求的加密正确文件。 日志 03，03a，04 [DSSE 方法](../../../../../conformance/dsse/README.zh-CN.md) · [许可核查](../../../../../conformance/releaseauth/check.py) |

| B。新出现的BD权力作用 | 在一次PostgreSQL中，两个独立的登录器在不同的区域工作。 在更正之前，允许在另一地区记录检查结果。 在023的迁移后，6允许动作，而35的预期失败被记录下来。 对于一个选定的呼叫到另一个区域，服务器返回了SQLSTATE `42501`。 日志05和05a。 [权利的转移](../../../../../sql/operationstore/023_scoped_signature_checks.sql) |

| 假证书和重发 | 在本地的Kubernetes - 测试环境 类型与Cilium 上，签名被别人的密钥检查，重复一次请求和撤销 密钥。 在kube-apiserver审计中，2成功的Creative和40的GET/List从一个单独的Witness主题上可以在整个观测情景中看到。 在"执行者重播"的独立经验中，重播并没有给API添加请求，也没有再次花费预算。 日志 06 - 07 (中文(简体) )。 [观察员测试](../../../../../conformance/podobservation/README.zh-CN.md) · [执行测试](../../../../../conformance/executorkind/README.zh-CN.md) |

| 确认损失、伐木故障和回收 | Python脚本管理一次性PostgreSQL和独立的SQL会话。 当日志输入错误时，尝试仍然停留在`proposed`，即0的版本中，日记中还保留了一条原线。 在另一个实验中，代理记录了两个COMMIT服务器丢失的答案，结果通过独立阅读设定。 在`pg_restore`之后的单独的Docker体验中，一个独立的日记屏蔽了重播，用于此查询的Creative计数器保留了1的值。 日志 08 - 10 (中文(简体) )。 [日记Attempt](../../../../../sql/operationstore/README.zh-CN.md) · [复原经验](../../handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.zh-CN.md) |

| 在 Tor 或 I2P 路由上的网关失败和密钥交换 | Go测试使用了本地模拟器SOCKS5和I2P SAM，`net.Pipe`或回路连接，以及测试证书。 在Tor送出测试中，当一个网关失败或SPKI不匹配时，没有直接连接或本地的DNS请求绕过网关。 `systemd-socket-proxyd`被用于一些TCP重定向测试。 对于公共路线，两个通过接收记录都具有`NOT RUN`状态。 无法从这些数据中获取真实网络上的匿名和泄露的测量数据。 [交货测试Tor](../../../../../conformance/podobservation/tor_delivery_test.go) · [I2P 适配测试](../../../../../internal/aprime/adapters/i2proute/route_test.go) · [状况 Tor](../../handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.zh-CN.md) · [状况 I2P](../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.zh-CN.md) |



另外，作者使用TLA+和TLC型号测试器。 在8个最终配置中，测试了27对发送的准入的偏差。 对于23，被削弱的变体正在寻找一个对应一个前名的无变体的反例。 输出领域受模型状态的限制。 Go和SQL的整个实施是否符合正式模式，仍未得到证实。 [核查的模型、工具和边界](../../../../../formal/dispatchgate/README.zh-CN.md)



<a id="что-изменилось-по-замечаниям-руководителя"></a>

## 对主管的评论有何改变？



比较一下，11月1日的11报告，审计`cc1d549a67e7dbf949b877d28f76555caeb90d15`。 在目前的快照之前，88的承付款已交存。 其中包括11月10的所需经费和11月11的报告副本，并提到这套文件。 现有材料中，没有来自头部的逐字记录。 B。索赔分析 (本地运行记录 `tmp/agent-handoff-2026-11-19/context/requirements-2026-11-10.md`) · 11月1日的11报告 (本地运行记录 `tmp/agent-handoff-2026-11-19/context/supervisor-report-2026-11-11.md`) · 88 请求 (本地运行记录 `tmp/agent-handoff-2026-11-19/context/commits-since-report.txt`) · 后五个委员会的变动 (本地运行记录 `tmp/agent-handoff-2026-11-19/context/recent.diff`)



| 意 见 | 11月的11已经起作用了 | 后来有什么，还有什么有待检查 |

|---|---|---|

| 网络调解人和Witness独立 | 直接配置文件检查了TLS服务器的链条，名称和密钥。 执行器和Witness使用了单独的身份。 | 添加了用于创建，读取Witness和发送撤销信息的Tor路径，以及I2P演示适配器。 032 - 035迁移补充了这些路径的登记。 真正的端对端接受，TLS与后续K24操作的持续中止的失败链接和SCRAM-SHA-256-PLUS对PostgreSQL的要求是开放的。 当前 DB 配置文件使用证书。 [运输执行情况](../../handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md) · [暂停执行的权力](../../../../../sql/dispatchgate/README-SUSPENDER.zh-CN.md) |

| 有效载荷替代和HMAC的作用 | Witness与Ed25519。签下了DSSE型号，长度和准确的字节。 核查者处理了相同的字节，并检查了尝试的背景。 核查不需要一般秘密。 | 本地线路交付测试在接收撤销密钥之前和之后检查相同的签名结果。 撤销之后，结果被拒绝。 通用JSON光圈超过RFC8785，全模糊剖面覆盖仍然开放。 [交货检查和撤销](../../../../../conformance/podobservation/tor_delivery_test.go) · [一般核查设想](../../../../../conformance/podobservation/i2p_delivery_test.go) |

| 日记的完整性 | Attempt的过渡和记录是在单笔PostgreSQL交易中完成的。 这被用回滚进行测试，并出现了人工录制错误。 | 对于受保护的 Creat，添加了一个独立的许可日志，在恢复时会考虑这个日志。 总体审计中，应用事件端对端关联性，PostgreSQL和Kubernetes，外部检查点历史及行政行动核算仍然存在。 [保护恢复](../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md) · [一般性审计的界限](../../handoff/THREAT-MODEL-2026-10-22.zh-CN.md) |



<a id="что-поручить-следующему-агенту"></a>

## 给下一个特工分配什么



1\. 请检查access-date=中的日期值 (帮助) 提交审计复核的三项结论。 对于每一个，在代码中给出空间，对用户的影响，检查结果和校正标准。 对于评论本身来说，阅读和当地测试就足够了。 详细报告 (本地运行记录 `tmp/review-supervisor-2026-11-19/review.md`) · 撤销其他试验 (本地运行记录 `tmp/review-supervisor-2026-11-19/review-tests.log`)

2\. 对于这三条评论中的每一个，分别指明前一条辩护词，后续修改，确认经验以及一段开放。 在测试表中，标出活性组件的发射地点，模拟使用地点，以及只有规格可用的地方。

3\. 在第一人称中准备一封短信。 将修改、两三个观察到的结果和其余阶段转交管理人员。 包含一个带有日志的应用程序链接。 信的原稿 (本地运行记录 `tmp/review-supervisor-2026-11-19/letter.txt`)



| 在 `d15004d3` 查找 | 核查标准 |

|---|---|

| R1，优先级P2。 上传Tor配置文件时接受空址SOCKS。 处理者设法接下任务，之后需要人工注意。 | 在接受任务之前必须拒绝错误的路径。 任务仍然在队列中，接收器的版本被保存。 [配置检查](../../../../../internal/aprime/bootstrap/truststatedelivery/pod.go#L50) · [业务程序](../../../../../internal/aprime/application/deliveryjob/service.go#L107) |

| R2, P3. 下载器创建过期或尚未有效的读取方证书 的 Tor 客户端 | 持有有效证书后，客户端的创建必须通过。 在连接到网关之前，必须检测到两个截止时间错误。 mTLS 服务器检查已经到位。 其实际后果是客户诊断迟缓。 [正在下载证书](../../../../../internal/aprime/bootstrap/truststatedelivery/tor.go#L41) |

| R3, P3. 主README表示031的最后一次迁移。 | 该树包含001 – 035。 说明书应注明目前的范围。 在工作数据库中使用链条需要对索赔的版本进行单独确认。 [主要README区](../../../../../README.zh-CN.md#L24) · [移徙](../../../../../sql/operationstore) |



<a id="локальная-проверка-из-архива"></a>

## 档案部门提供的地方背景调查



从 Linux 上的已拆卸工程的根部 Go 已安装的版本不低于 1.26 和 Python 3，可以收集命令并检查签名包。 以下设置直接依赖，临时文件，以及项目内部的结果。 `.agent-offline/proxy/`包含组装所需的6个模块的原件，以及Go需要验证依赖图的另外7个`go.mod`文件。 内容与`go.sum`核对。



```sh

root=$(pwd -P)

mkdir -p "$root/.agent-work/tmp" "$root/.agent-work/bin"

export TMPDIR="$root/.agent-work/tmp" GOTMPDIR="$root/.agent-work/tmp"

export GOPATH="$root/.agent-work/gopath" GOMODCACHE="$root/.agent-work/mod"

export GOCACHE="$root/.agent-work/build" XDG_CONFIG_HOME="$root/.agent-work/config"

export XDG_CACHE_HOME="$root/.agent-work/cache" GOTELEMETRY=off

export GOENV=off GOTOOLCHAIN=local GOWORK=off GOFLAGS=

export GOSUMDB=off GONOPROXY=none GOPRIVATE= GOAUTH=off GOVCS='\*:off'

GOPROXY=$(python3 -I -B -c 'from pathlib import Path; print((Path.cwd() / ".agent-offline/proxy").as_uri())')

export GOPROXY

go build -buildvcs=false -mod=readonly -o "$root/.agent-work/bin/" ./cmd/...

go mod verify

go test -buildvcs=false -mod=readonly -count=1 ./internal/aprime/adapters/dsse

```



之前对`d15004d3`的审查记录了13定期验证阶段的成功和2的597 PASS事件，用于50的Go包件中的测试和子测试。 在原版上又进行了两次修订测试，以1结束，并证实了R1和R2。 R2测试使用了临时证书，测试了没有连接的客户端的设计。 上表的Kubernetes和SQL审计是指在`ORIGINS.json`应用软件修改后的历史发射。 状况检查报告 (本地运行记录 `tmp/review-supervisor-2026-11-19/checks.json`) · 审计检查及其条件 (本地运行记录 `tmp/review-supervisor-2026-11-19/review.md`)



Full `scripts/check-aprime.py`是指对`45512a8`的历史修订，并在`/tmp`系统中指定绝对缓存目录。 在已转移的归档和所有者限制内，上面的命令是适合检查当前源的。 初步测试的历史可以通过包括的节选，审计和目录报告来研究。 [状态检查代码](../../../../../scripts/check-aprime.py#L69) · [历史证据目录](../../../../../handoff/ARCHIVE.zh-CN.md)

[原始文档](../../../../../aprime-agent-handoff/context/original-handoff.md)
