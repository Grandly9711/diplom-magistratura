# 通过原生I2P对A′的端到端接受。

<details>
<summary>其他语言</summary>

[Русский](I2P-END-TO-END.ru.md) · [English](I2P-END-TO-END.en.md) · **简体中文**

</details>

<a id="сквозная-приёмка-a-через-нативный-i2p"></a>

重新安装后单独培训线路的设想。 `bf27554a`实施基本审计。 以下生活台阶为`NOT RUN`级。 离线飞行前使用[合成同行测试](#офлайн-проверка-перед-запуском)。

可核查的链条从通过代理v3的Creat - 批准到Pod - 签名监控和独立的v2结果验证。 SecurityOperator然后撤销测试结果键。 `relay`搭载了披针确认的快照 撤销，`run-next`通过单独的I2P饲料接收了快照本身，消费者再次检查了同样的结果。

<a id="подготовка-после-переустановки"></a>

## 重新安装后的准备

1. 从[转移包](MIGRATION.zh-CN.md)恢复寄存器，检查`HEAD.txt`，refs，以及`SHA256SUMS`。 `jsonb_typeof(doc)<>'object'`在[007](../../../../../sql/operationstore/007_plan_admission.sql)的工作迁移中预计会出现。 套件中的控制补丁被单独使用一个复制件来复制故障。
2. 单独准备一个[双 Lab/Gateway](DEPLOY.zh-CN.md)和控制目标节点。 比较图像，NIC，路线，IPv4/IPv6-栅栏，时钟和检查点监视[I0、I1和ISO](ACCEPTANCE.zh-CN.md)。 对于每个经验，记录一个独特的`run_id`，准确的修订版，Kubernetes/CNI/runtime，版本的Go，Docker，Compose，PostgreSQL，KMS和i2pd。 合成角色，数据，密钥，和测试命名空间被从恢复的电路中分离出来。
3. 准备两个完全公开的I2P目的地。 最早导致一个窄的mTLS - 点测试Kubernetes，并带有闭合的API和独立的Create/Observe身份。 第二条通向只读 `aprime-trust-state-serve`。 每一个目的地，请检查TLS - 名称为`.b32.i2p`，CA，SPKI和摘要 的完整SAM路线。 TLS入侵目标与实际API，Kubernetes审计和UID集群相关。 在日记中记录客户端身份和允许路径。
4. 在目标主机上准备[目录](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.zh-CN.md)。 出版商写，feed通过只读绑定读取同一个目录。 在30 - 第二窗口开始前，拾取饲料并检查公共头部。 使用从后端独立的目标种子回转
   8444. 出版商通过范围mTLS与原OperationStore连接。
5. 验证本地PostgreSQL和KMS 服务端点从其授权的流程中可到明确指定的mTLS地址。 将这些连接设置在私人线路中。 从Lab到外部网络，只有SAM到Gateway可以看见I2P部分。 控制端口，Docker套接字，DB和直接的Kubernetes服务端点不发布在实验室网络中。 Kubernetes型和饲料路线的针头用途不同。

在新的培训数据库中，应用[OperationStore 001–035](../../../../../sql/operationstore)迁移，以便核实所有者、角色和OID。 对于`aprime_gate`，在应用`OperationStore 015`前先准备[001/003 角色和计划](../../../../../sql/dispatchgate)。 独立数据库需要[政策主管](../../../../../sql/policyhead/001_current_capsule.sql)，[Dispatch管理局](../../../../../sql/dispatchfence)，[锁定](../../../../../sql/dispatchanchor/README.zh-CN.md)，[连续性登记册](../../../../../sql/dispatchcontinuity/README.zh-CN.md)和[一层 001 - 004](../../../../../sql/checkpointfloor)。 为了恢复现有数据库，使用`MIGRATION.md`并带有旧源栅栏，回执 注册检查和当前floor/checkpoint. 化身不匹配，sequence/digest或未经证实的连续性让受影响的进程关闭。 操作员的验收步骤在不同的训练范围进行。 [v2 类型](../../../../../conformance/executorv2kind/check.py)和[交付](../../../../../conformance/deliverydispatch/check.py)的Live 测试夹具作为注册和登录格式的手册。 他们的定期直接发射措施是另一条路线。

<a id="подготовить-до-выдачи-коротких-разрешений"></a>

### 在发放短期许可证前进行准备

| 成员 | 独立准入和当局 |
| --- | --- |
| Release /Intake/Guard 协调员 | 对准确的CI上下文，意向修订，名称，图像，摘要和`i2p_destination_tls`签名发布授权。 已签署 `aprime-platform-qualification/v1` 执行者 v2 真实的 namespace/SA UID，API CA/SPKI 和 I2P 路径 摘要。 编制剖面图，密封计划，预算，分开的LOGIN和头针。 |
| 代理 v3 | 信任`proxy.json`并独立持有`dispatch-request.json`。 单独创建-只创建mTLS客户端，范围为工作进程，政策负责人，Dispatch权威，主播和注册。 所有三项独立检查都在第一个授权创建之前就已准备好。 |
| Witness 和控制器 | 将只读 Kubernetes客户端分别用于8项请求，将LOGIN/OID Witness 和签名密钥分开，只限公用检查员，并将selection/finalization. To Withhold `pod-retained.json`的权力从信任的Work，节点，头和资格中分离出来。 |
| 冻结、签名和SecurityOperator | 代表团`aprime-outcome-authority/v2`，突出显示根，范围以及一个固定的P-256 SPKI/immutable KMS密钥版本。 冻结和签字人使用他们自己的范围SQL/Head证书。 签名者只收到想要的版本的符号。 在经验前，准备一种常规方式来签署和适用测试撤销。 |
| 出版商、中继商、消费者 | 在撤销注册活动结果和Witness基线，`outcome_attestation`流和工作之前，分开的Publisher/relay-reader/enqueuer/worker/recovery LOGIN/OID.消费者获得只公用的根，独立的头和底。 中继和工作进程由相同的SnapshotID和同一层的service/incarnation/checkpoint/enrollment.绑定。 |

[装订I2P](A-PRIME.zh-CN.md#транспорт-i2p_destination_tls) · [出版物的登记](../../../../../conformance/truststatejob/README.zh-CN.md) · [交付和Docker配置](../../../../../scripts/docker-delivery/README.zh-CN.md#пара-для-i2p-lab).

<a id="1-create-через-proxy-v3"></a>

## 1. 通过代理 v3 创建

1. 操作员通过404响应检查单个Odvision没有目标，新Work没有之前的Create/Use，并修正原来的floor/checkpoint. 首先从实验室获得对确切目标的正SAM STREAM/TLS控制。 HELLO SAM是单独的可用性检查。
2. 使用目前的release/qualification，通过录用并准备计划，通过`issue_admitted_session`发布工作进程会话，记录飞行前无目标封号计划，并获得确认的Guard许可，用于Attempt。 协调员通过`pin_i2p_dispatch_session`在[034](A-PRIME.zh-CN.md#executor-v2-и-dispatch-proxy-для-i2p)上锁定会话，并为reserve/commit的发送分配预算。 在可信配置中，`aprime-dispatch-proxy/v3`验证了`Executor.Session.Profile`，`Session.EndpointDigest`，SAM，TLS - 名称，CredentialDigest，准确的Work和范围连续的注册。
3. 在一个孤立电路中的代理角色下，执行一个呼叫。 在此之后，文件名称表示已准备好的特定角色的输入。 输出和退出代码为每次呼叫单独存储。

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

正面体验的标准是代码0，`UseCommitted=true`，HTTP 201，一个独立使用精确的Work /command 摘要，以及一个在目标日志中创建的POST。 将Deployment创建的UID审计，mTLS客户端和确切目标与Work匹配。 将主标记设定为Kubernetes I/O，并在TLS后独立使用，并在POST前验证权威。 单独记录 连接尝试 A′ 和本地路由器的交通。 代理失败可能包含零回执的JSON。 如果答案丢失，则比较分类账和独立使用，然后按规定进行核对。

<a id="2-witness-selection-и-terminal"></a>

## 2. Witness，选择和终端

1. 等待准备 在合格的操作员 监视节点。 经确认答复后，范围工作进程将Attempt译为`verifying`，通过`pipeline_api.step_admitted_attempt`与当前版本。 为同一intent/revision.单独准备一次央视会话，主计长通过`pipeline_api.issue_i2p_pod_observation`向[035](A-PRIME.zh-CN.md#независимый-observationwitness-для-i2p)发布一轮。 来自指定上下文的`ObserveSession`固定在`witness.json`中。 会话覆盖挑战窗口，其035上的TTL不超过60秒。
2. 在发布新一轮之前，收集并核实实际的监视情况。 发行挑战赛的`POD_REQUEST_ID` - UUID。 控制器读取确认的`read_current_pod_observation(AttemptID)`记录，以匹配回执与准确的DSSE字节和主时间。

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. 在范围选择器下，从`load_pod_selection(AttemptID)`中获取当前`Conditions`，并形成稳定`SelectionID`的`selection-request.json`。 终结器使用获得的SelectionID，来自`load_pod_finalization(AttemptID, SelectionID).Live.Conditions`的条件，稳定的`CommandID`和独立的持有的`Context, PlanID, PlanDigest`。

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

标准为1个`answered`回合，8个确认注销，8个GET在新鲜的SAM/TLS-流上单独设有央视客户端，1个DSSEWitness签名和`DesiredState=fields_match`。 请检查access-date=中的日期值 (帮助) Deployment → ReplicaSet → Pod连接在UID上，Deployment在读数之间不可变，预期图像摘要和时间窗口。 终结器返回`State=succeeded`和确认版本的Attempt /Operation. 效果历史仍为`unknown`，资源为`unbound`。 保存`VerificationID`，`SelectionID`和`CommandID` 终结处理。 `Record.Binding.ValidUntil`时间由`aprime-pod-selection-read`计算。 在拒绝或不确定的COMMIT之后，使用相应的历史读数在ID上读取，并记录结果。

<a id="3-freeze-kms-и-независимая-проверка-v2"></a>

## 3. 冻结、KMS和独立的v2核查

用一个`Outcome`和不同的稳定`CommandID`创建冻结并签名查询。 `Outcome.FinalizationID`取自`CommandID` 回执 终结处理，`AttemptVersion`取自`Version`，`OperationVersion`取自同名域。 `Context, PlanID, PlanDigest`取自独立持有的CI/plan. SecurityOperator一次通过`fund_pod_outcome_signing(AttemptID, rounds)`分配一个限制。 在初始选定的证明截止日期之前完成冻结、签名和第一次当前检查，包括过期资格、头、键和基线快照。

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

在Base64解码后，将`Frozen.Payload`字节与DSSE `payload`进行对比。 保存`PayloadDigest`，`SigningInputDigest`和`EnvelopeDigest`，marker/charges记录和KMS审计。 对于新的签名，期望在COMMIT标记后有一个GET 元数据不可变的密钥和一个POST标志。 有效载荷中的上下文和终端捕获`i2p_destination_tls`，而`target.endpointDigest`与Witness的路线和资格一致。 如果标志不确定，在作出进一步决定前先检查`aprime-pod-attestation-read`和KMS。

`expected.json`组装了CI/plan，`Pod`和确认的终端版本的独立消费者。 在信封外选择预期值、根针和离线检查时间。 离线结果必须是`CISuccess=true, CurrentTrust=false`，并持有`Trust.AsOf`。 目前的结果应该是`Outcome.CISuccess=true, CurrentTrust=true`，并有一个确认的检查点和一个新鲜的独立头。 `Outcome.ValidUntil`和floor/checkpoint **后继**目前的成功。 他们的sequence/digest构成了下一阶段的起点。 [独立消费者的准入](../../../../../conformance/podoutcomeverify/README.zh-CN.md).

<a id="4-публикация-и-доставка-отзыва"></a>

## 4. 撤销的出版和交付

1. 在Docker中，I2P Lab主机以真实的注册，本地图像标记和路径填充[时间表](../../../../../scripts/docker-delivery/README.zh-CN.md#пара-для-i2p-lab)。 Feed 预读其目标上的公众头像 `AuthorityPort=443` 和单独的阅读器 mTLS。 在目标主机上，在提供消息发射前用`run-next`验证[服务器隧道和 TLS 针](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.zh-CN.md#сверка-туннеля-и-tls-пинов)。 两位策划者都跑到Creat舞台。 等待空队列不应推进 floor/checkpoint.

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml config
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml up -d --no-build --pull never
~~~

2. SecurityOperator在进行正电流测试后，立即通过`pipeline_api.set_pod_outcome_authority`应用了与前次修订为CAS的已签名的`revoked`版本，范围与密钥相同，新纪元和修订。 从`Event.Revision`到工作状态得到`EVENT_REVISION`。 运行在 ID 上的出版商在它的原始窗口内。 前两个编曲命令在目标主机上与`PUBLICATION_ENV`执行，其余在实验室中与`DELIVERY_ENV`执行。

~~~sh
publication_profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f scripts/docker-delivery/compose.yaml \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

   工作进程战队预定为`aprime-pod-trust-state-delivery-relay relay.json`和`aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation`。 观看一份完成的出版商报告和一份不可改变的制作。 `Pin`继电器，队列和主张在快照，修订版，时代，信封摘要和时间上是相同的。 `run-next` 只执行 GET 到固定的目标种子和这个 快照 的路径。 已交付的署名快照与出版商的摘要匹配。 完成的报告和准确的检查点字节证实，独立楼层距离起点有一步之遥。
3. 重复使用**一样**预期和结果封装的`aprime-pod-outcome-current verify`。 需要1代码和空 stdout。 用于因果核实未拨打先前记录的`Outcome.ValidUntil`电话，该电话使用相同的活动头、可用的地板和操作基础设施。 将失败与已保存的 撤销 匹配，并确认失败没有推进。 如果该窗口过期，应单独记录交货情况，并将因撤销故障的经历留置未证实。 新的经验要求进行新的培训，并给予新的授权和适当的最后期限。

<a id="отрицательные-контроли-и-фиксация-результата"></a>

## 阴性对照 和确定结果

| 监测 | 怎样才能解决问题？ |
| --- | --- |
| 未确认的连续性或无法使用的SAM | 阳性网络校准后为单个目标新鲜Work。 如果您拒绝独立使用的持续性，则需要零新使用和创建。 当SAM失败时，没有POST，直接倒置。 当地标记可以保留。 重复旧的Work不使用。 |
| TLS 披针或央视会话 | 低调的飞行前拨号失败，握手失败到受控目标。 没有未经授权的POST，也没有有效的Witness签名。 已登记的注销反映了实际的退出阶段。 |
| 异形预期profile/target 和修改的信封 | 独立的验证器返回 1 和一个空的 stdout。 已签署的v2结果对于控制而言与预期的不相容情况是一样的。 |
| 出版商报告尚未提供。 | 中继显示待决/待决，没有进行定档和地板升级。 校验已安装的文件、 已确认的报告和队列之间的差异。 |
| 异形针或 `run-next` 重播 | 在单独的学习流中，摘要或签名范围之间的不匹配会让位于楼层CAS。 完成的任务没有收到重复索赔，计数器和摘要 检查点被保存下来。 |
| 恢复旧的本地检查点 | 在停止的测试消费者上，只恢复一个单独的副本中先前保存的文件。 为了维持独立的地板，`verify`拒绝。 单独授权`recover`后，核实准确的新头并撤销结果。 |

所有网络控制只使用他们自己的目标和原[观测矩阵](ACCEPTANCE.zh-CN.md)。 每一步写`run_id`，角色，UTC - 时间，退出代码，标识符，sha256，且只进行静态化的stdout/stderr. 在包中放出和限定标，回执 Use/Create，Witness DSSE，terminal/freeze/KMS 回执，准确结果和快照 撤销，报告relay/worker和下层前后。 请检查access-date=中的日期值 (帮助) ID，时间和摘要的连接，然后编译`SHA256SUMS`。 密钥，私钥，完整访问配置和原始敏感音轨分别存储。 由[删除](DEPLOY.zh-CN.md)完成测试环境移除，记录独立楼层，检查点的清理和保存情况，以及来源档案。 一个正链结果需要确认所有四个活阶段、观察到的撤销故障和强制控制。

<a id="офлайн-проверка-перед-запуском"></a>

## 发射前的离线检查

运行于安装的Go，Python，OpenSSL 3和Compose上的根Git。 这两个缓存必须已经存在。 `--output`提供了一个新的证明目录。

~~~sh
python3 -I -B conformance/i2pacceptance/check-offline.py \
  --output "$OFFLINE_EVIDENCE" --module-cache "$GO_MODULE_CACHE" --build-cache "$GO_BUILD_CACHE"
~~~

报告对选定的包件和测试要求实际PASS。 它链接合成释放，SAM/TLS，创建和观测，准确的v2签名，在数据库模型上发布和交付撤销，真实的检查点文件，静态渲染Compase，以及调和临时证书上单独的目的地和TLS饲料隧道的针头。 对账记录为`feed-tunnel.log`。 然后强制的`generated-config`步骤打开了由同一种Go代码生成的`feed.json`和`follow.json`，由feed和`run-next`使用。 它比较SnapshotID，HTTPS权威和当地听众，从临时PKI收集mTLS和固定路线。 舞台在网络连接前完成。 下载失败使所有飞行前都变得红色。 舞台日志为`generated-config.log`。

强制的Go脚本为已经繁忙的SAM测试回路端口重新生成对子。 路线记录和TLS的针头是从产生的JSON下载的。 SAM检查准确的命令和目的地，然后将mTLS流传输到常规的HTTPS种子。 对于本地饲料，分配一个临时端口，而HTTPS保留了443端口。 `run-next`使用标准的I2P客户端，快照签名验证，以及现实世界的检查点文件。 队列和独立楼层由测试模型代表。

有效快照通向`completed`，先行1层，检查点。 与他人的路线一起签名的快照在读完后被拒绝。 如果 SAM 失败，而 TLS - pin 替换，feed 不读 快照，接收不会开始。 服务器的标点更改为`follow.json`，读者的标点更改为`feed.json`。 要互换服务器SPKI，测试会重新计算摘要路线，使SAM接收流，故障发生于mTLS上。 在`follow.json`中仅替换`Destination`时，路线捕获在SAM之前停止。 在另外的情景中，测试会重新计算路线的`.b32.i2p`和摘要的名称，之后当地SAM会拒绝`STREAM CONNECT`进入他人的目的地。 当在`follow.json`中仅替换`SAMAddress`时，测试取代了另一个监听回路端口，并存储了原来的`RouteDigest`。 `run-next`在连接到两个SAM地址中任何一个之前拒绝配置。

当`TLS.ServerName`被替换为`follow.json`时，测试会取另一个目的地的`.b32.i2p`名称，并用替代名称重新计算`RouteDigest`。 原目的地仍为`follow.json`。 `run-next` 用此目的地的哈希值 检查名称，拒绝前往SAM 的路由。

一个单一的假想以有效的格式将`follow.json`中仅`RouteDigest`替换为另一个SHA-256值。 `run-next`在路径捕获阶段拒绝不匹配。 测试检查与SAM，DNS请求的零连接和直接的TCP连接，以及不读取feed和采纳。 地板模型与原版，检查点重合字节。

两种独立的替换方式在原`follow.json`的阅读器侧面更改了TLS文件。 CA 文件获得一个额外的有效根，保持种子信任。 读取方证书的重新发行改变了DER，并保留了之前的密钥和CA。 `CADigest`或`CredentialDigest`之间的不匹配使得`run-next`无法到达SAM并读取饲料。 另有两部脚本使用原版TLS文件，并替换了`follow.json`中的一个字段。 一个只更改`CADigest`，另一个只更改`CredentialDigest`。 在这两种情况下，`run-next`拒绝将路线捕获到SAM。

读取器密钥互换方案使用原始证书和来自临时PKI的另一个有效的私钥。 `run-next`在SAM前拒绝与证书的密钥不匹配，提供读取和采纳。

读取方证书过期假想保存了原始证书，密钥和针头。 TLS饲料试验钟在NotAfter 读取方证书之后设置一秒，直至其CA有效。 航线捕捉和SAM正在通过 feed 拒绝 mTLS 读取 快照 之前，接收不开始，任务得到 attention_required。

feed 证书过期假想使用同样过期的工作表证书 CA，DNS SAN 和钥匙。 生成对子中的针头保持不变。 OpenSSL 检查证书在上一个有效性窗口内。 在测试中，SAM接受会话和目的地，而TLS客户端在读取快照和通过之前，当前拒绝过期的证书。 任务获得attention_required。

术语到期时，CA饲料呈现出与原SPKI的正常有效叶片。 临时follow.json锚 摘要精确到过期的CA。 当两个证书都有效时，OpenSSL 验证此链。 目前，路由捕捉和SAM通过，TLS客户端在读取快照和通过之前拒绝链条。 任务获得attention_required。

当CA期到期时，只有客户端链中可信赖的根会更改以进行feed。 读者介绍工作表，其DER和SPKI与生成的对子的针头吻合。 OpenSSL检查了之前的CA动作窗口中的链条。 路由捕捉和SAM通过，在读取快照和采纳之前，feed拒绝mTLS上的链条。 任务获得attention_required。

为检查读取方证书的发端，TLS的饲料测试时钟设定为NotBefore，时间为一秒。 CA此时有效，原始的证书，密钥和针头是相同的。 航线捕捉和SAM正在通过 feed 在读取快照并采用前拒绝mTLS上的链条，任务得到attention_required。

为了验证NotBefore证书，feed给出了一张工作表，上面有未来的动作开始，以及原来的CA，DNS SAN和密钥。 披针不动。 OpenSSL检查NotBefore边界的链条。 目前，SAM接受路由，而TLS客户端在读取和通过之前拒绝证书。 任务获得attention_required。

为了验证NotBefore，CA的饲料呈现了原来的工作表。 临时follow.json主播CA字节配未来NotBefore和原SPKI工作表。 OpenSSL在NotBefore CA边界检查链条。 目前SAM接受路由，TLS客户端在读取和通过之前拒绝连锁。 任务获得attention_required。

为了验证NotBefore CA，读者以未来的行动开始为目的，提供下载一个可信任的根。 阅读器将介绍与匹配的DER和SPKI的原始工作表。 OpenSSL在NotBefore CA边界检查链条。 目前，SAM接受路由，在读取和通过之前将链条输入到mTLS。 任务获得attention_required。

为了验证EKU读取器，用原来的CA和密钥签发带有serverAuth的有效证书。 临时follow.json主播本表的DER，读者的标针SPKI匹配。 路由捕捉需要clientAuth并拒绝证书到SAM，读取种子和通过。 任务获得attention_required。

为了核实，EKU种子在源的CA，密钥和DNS SAN上，会提交与clientAuth的有效证书。 OpenSSL确认clientAuth的链条和确切名称。 路线捕捉和SAM发生在匹配的针头上。 TLS客户端要求serverAuth，在读取feed和通过之前拒绝证书。 任务获得attention_required。

跟踪整个呼叫检查没有DNS请求和直接的TCP连接。 在每次失败情况下，都会检查上一层和准确的检查点字节。 结果记录在`go.jsonl`中，运行后删除临时的PKI。

其余的Go测试使用本地的同龄人。 写只处理缺失的套接字。 真实的I2P上行链路，Kubernetes，SQL，KMS和Docker时刻表在单独的未来直播运行中进行测试。

[原始文档](../../../../../handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md)
