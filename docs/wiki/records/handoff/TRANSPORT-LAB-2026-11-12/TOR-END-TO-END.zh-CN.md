# 通过Tor出口接收A′

<details>
<summary>其他语言</summary>

[Русский](TOR-END-TO-END.ru.md) · [English](TOR-END-TO-END.en.md) · **简体中文**

</details>

<a id="сквозная-приёмка-a-через-tor-exit"></a>

重新安装后单独培训线路的设想。 `e9c4a172`实施基本审计。 生活阶段的状态为`NOT RUN`。 校验的配置文件为`tor_exit_tls`。 一个通过代理v3创建，与独立的Witness和v2结果进行通信。 撤销 键后，同一结果再次与新信任的 检查点 检查。

<a id="подготовка-после-переустановки"></a>

## 重新安装后的准备

1. 从[转移包](MIGRATION.zh-CN.md)恢复Git。 比较`SHA256SUMS`，`HEAD.txt`和参考文献。 在工作[007 迁移](../../../../../sql/operationstore/007_plan_admission.sql)时，条件将JSON型比作`'object'`型。 具有受损状态的存档控制diff仍然是单独的复制机。
2. 准备[Whonix-Gateway和工作站](DEPLOY.zh-CN.md#tor-на-whonix) 实验室使用单一的内部NIC。 在Gateway上，选择SOCKS5收听器`10.152.152.10:9153`用于实验室。 适配器发送`05 01 00`并期望`05 00`。 请检查access-date=中的日期值 (帮助) ACL查询准确的实验室地址，并在发放许可前关闭透明的TCP/DNS. Performation [T0 和 ISO 键](ACCEPTANCE.zh-CN.md)。 在主机上，屏蔽一条通往公共源头和IPv4/IPv6. 控制地址的直接路径
3. 在测试环境所有者控制下注册两个不同的HTTPS起源。 第一条引出一个狭义的mTLS输入真实的一次性Kubernetes，与集群的注册身份命名空间，ServiceAccount，以及准确的许可路线相关。 创建和央视有不同的客户端证书和资质。 第二个来源导致只读 mTLS饲料。 使用单独的名称，TLS 针和读取方证书。 原始API Kubernetes，DB，KMS 和控制仍然关闭。 HTTPS控制服务上的TLS样本和对真实的Kubernetes的请求单独记录。
4. 在实验室内部明确指定的私人地址或回路上放置权威端点，并分别设置LOGIN和被绑定的mTLS。 出版商和转发商必须在其范围连接上达到相同的OperationStore。 对于饲料节点上的出版商，在现有的隔离范围内预先确认这个私人路线。 在 测试环境 计划中写入，并在 Create 之前与其它链接一起检查。 如果没有路线，请离开`NOT RUN`直播链。 允许访问数据库，头部，地板和KMS，从SOCKS流到两个源头被分别考虑。 为[矩阵](ACCEPTANCE.zh-CN.md#kubernetes-registry-и-результаты)保留单独的Kubelet和注册记录。
5. 在新的测试数据库中，按[OperationStore 001–035](../../../../../sql/operationstore)的顺序应用。 在015之前，从[Dispatch Gate](../../../../../sql/dispatchgate)准备001/003的角色和计划。 提高个人的[政策主管](../../../../../sql/policyhead/001_current_capsule.sql)，[Dispatch管理局](../../../../../sql/dispatchfence)，[锁定](../../../../../sql/dispatchanchor/README.zh-CN.md)，[连续性登记册](../../../../../sql/dispatchcontinuity/README.zh-CN.md)和[一层 001 - 004](../../../../../sql/checkpointfloor)。 为了恢复现有的电路，遵循[转移](MIGRATION.zh-CN.md)。 发射前验证回执的连续性，化身，源底和准确的检查点字节。 使用单独的学习范围，键和注册，包括活动结果和Witness基线，`outcome_attestation`流，出版商工作和交付注册。 输入结构目录为[测试夹具 执行器 v2](../../../../../conformance/executorv2kind/check.py)，[出版社的注册](../../../../../conformance/truststatejob/README.zh-CN.md)和[中继和消费者登记](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md)。
6. 在控制节点，准备[Tor - 出版概况](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.zh-CN.md)。 出版商挂载一个用于记录的通用目录，feed通过只读绑定读取。 比较`StreamID`，精确的HTTPS权威和SPKI专用读取器。 请检查date=中的日期值 (帮助) [TCP - 分布式443 → 8444和TLS - 平板](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.zh-CN.md#tcp-проброс-и-сверка-пинов)。 发出短权限前，先增加进取和进取。 `PUBLICATION_ENV`表示目标节点的嵌入。
7. 在[Tor - 时间表](../../../../../scripts/docker-delivery/README.zh-CN.md#пара-для-tor-lab)实验室准备和运行。 `DELIVERY_ENV`表示一个已完成的env文件，图像按照调度指令编写。 比较service/incarnation/checkpoint/enrollment和SnapshotID。 初始空转周期不推进地板和检查点。 对所有球队保持足够的初始注册和有效期限，包括在撤销之后进行重新检查。

~~~sh
delivery_compose=scripts/docker-delivery/compose.yaml
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" config
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" up -d --no-build --pull never
~~~

<a id="1-авторизация-и-create-через-proxy-v3"></a>

## 1. 通过代理 v3 授权和创建

1. 保留准确的CI上下文，意图修订，名称，图像摘要，并签名授权`tor_exit_tls`发布。 所签名的`aprime-platform-qualification/v1`将目标与UID集群，命名空间和ServiceAccount，CA/SPKI和`spec.target.endpointDigest`联系起来。 计划使用`aprime/deployment-template-bytes/v2`。 确认通过一个固定的SOCKS单独访问一个仅限观察器时没有Deployment。 在release/admission之后，创建计划，发布会话，封存计划，并将404监控与准确的计划和Attempt联系起来。 获得确认的卫兵许可。 使用范围化角色和当前政策头针。
2. 对于工作进程，通过将工作量路线转移至`config_digest` 摘要来发行`issue_admitted_session`。 这是UTF-8字符串`"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress`的`sha256:<hex>`。 协调员从[032](../../../../../sql/operationstore/032_tor_exit_dispatch.sql)呼叫`pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)`。 摘要证书从DER创建工作表证书中考虑。 在可信任的`aprime-dispatch-proxy/v3`中，检查`Executor.Session.Profile`，`Executor.Session.EndpointDigest`，`Executor.Kubernetes.Endpoint`，`SOCKSAddress`，TLS CA / 名称为/SPKI，独立头部和连续性为注册。
3. 选择`fund_dispatch_budget`，在工作进程下执行`reserve_admitted_dispatch`，并准备来自确认结果的准确请求和保留输入。 如果标记尚未写入，则`MarkerVersion`被设定在当前版本中，以在代理中执行。 如果您已经记录了标记，请使用确认的MarkerID和`MarkerVersion=0`。 与 Dispatch 管理局就独立拒绝的请求注册Work，并在调用前在代理 v3 中验证 `Work`，锚和注册。 `describe-work`命令输出注册材料。 条目表和标记固定值以[测试夹具 代理服务器](../../../../../conformance/dispatchrestore/check.py)表示。
4. 在代理角色下执行一次呼叫。 将OperationStore中的标记与网络I/O与Dispatch管理局中的使用匹配，在TLS之后录入，在POST之前重新检查权限。

~~~sh
aprime-dispatch-proxy run proxy.json dispatch-request.json
~~~

标准是代码0，`UseCommitted=true`，`Response.StatusCode=201`，一个独立使用和一个精确的目标日志中的POST。 由Deployment创建的UID记录，客户身份和准确的摘要 Work/团队。 Lab预计一个SOCKS CONNECT带有域名和一个源端口，然后是同一线程上的TLS 1.3。 外部目标看到Tor退出。 如果答案不确定，则保存标记，使用和日志，移动到对齐，并消除旧Work的重复。

<a id="2-независимый-witness-и-terminal"></a>

## 2. 独立Witness和终端

1. 等待在合格的节点上准备，并与当前版本一起通过`pipeline_api.step_admitted_attempt`将Attempt转移至`verifying`。 注册范围为LOGIN Witness，用于`observer`和`pod_principals`，并有单独的签名密钥。 为此，LOGIN会发布一个单独的`issue_admitted_session`，其意图和修改相同。 `config_digest`等于`"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`的`sha256:<hex>`。 `credentialDigest`由DER叶只读客户端计算。
2. 控制器通过`pipeline_api.issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`发出挑战。 [033](../../../../../sql/operationstore/033_tor_pod_observation.sql)进入路线，[035](../../../../../sql/operationstore/035_i2p_pod_observation.sql)省下Tor准入点。 会话窗口覆盖从TTL到60秒的挑战。 在`aprime-pod-process/v1`中，Pin发行了`Kubernetes.ObserveSession.ID`，`Digest`和`CredentialDigest`，工作量不变的origin/SOCKS，另外发行了央视mTLS。 在`pod-retained.json`中，保存Work，节点，头和资格。 在下一轮之前收集并独立核实回复。 `POD_REQUEST_ID` — UUID挑战。

~~~sh
aprime-pod-witness witness.json pod-retained.json "$POD_REQUEST_ID"
aprime-pod-inspect inspector.json pod-retained.json
~~~

3. 将精确的DSSE字节与`read_current_pod_observation(AttemptID)`比较。 在范围选择器下，从`load_pod_selection(AttemptID)`组装具有稳定`SelectionID`和`Conditions`的`selection-request.json`。 终结器使用相同的SelectionID，稳定的`CommandID`，保留`Context, PlanID, PlanDigest`以及来自`load_pod_finalization(AttemptID, SelectionID).Live.Conditions`的条件。

~~~sh
aprime-pod-select selector.json pod-retained.json selection-request.json
aprime-pod-selection-read selector.json "$SELECTION_ID"
aprime-pod-finalize finalizer.json pod-retained.json finalization-request.json
~~~

标准为1个答题，8个GET通过8个新鲜的SOCKS/TLS-连接和一个单独的客户端计算，1个接受DSSE签名。 请检查access-date=中的日期值 (帮助) UID链 Deployment → ReplicaSet → Pod 重读相同的Deployment，图像为摘要和`DesiredState=fields_match`。 终结器确认了`State=succeeded`和Attempt版本的/Operation，效果历史仍然为`unknown`，资源为`unbound`。 保存 `VerificationID`，`SelectionID`，终结处理 `CommandID` 页：1 `Record.Binding.ValidUntil` 截止日期。

<a id="3-фиксация-payload-kms-и-независимый-v2-consumer"></a>

## 3. 固定有效载荷、KMS和独立v2 消费者

按住 `aprime-outcome-authority/v2` 精确范围突出显示 root，P- 256 SPKI 和 不可变的 KMS 密钥版本。 单独使用范围化的证书冻结和签名符，并且只使用KMS令牌。 SecurityOperator通过`pipeline_api.fund_pod_outcome_signing(AttemptID, rounds)`分配预算。 冻结和签名查询使用一个`Outcome`和不同的稳定`CommandID`。 `Outcome.FinalizationID`是`CommandID` 终结处理，`AttemptVersion`是它的`Version`，而`OperationVersion`是它的同名领域。 `Context, PlanID, PlanDigest`取自保留的CI/plan.

~~~sh
aprime-pod-outcome-freeze freeze.json pod-retained.json freeze-request.json
aprime-pod-outcome-read outcome-reader.json "$ATTEMPT_ID"
aprime-pod-outcome-sign sign.json pod-retained.json sign-request.json > sign-result.json
python3 -c 'import base64,json,sys; sys.stdout.buffer.write(base64.b64decode(json.load(sys.stdin)["Envelope"], validate=True))' \
  < sign-result.json > outcome-envelope.json
aprime-pod-outcome-verify offline-consumer.json expected.json outcome-envelope.json
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

用解码的DSSE `payload`来验证`Frozen.Payload`，保存`PayloadDigest`，`SigningInputDigest`和`EnvelopeDigest`。 对于新的签名，一个GET 元数据不可变的密钥和一个POST标志在确认的标记后预计。 将KMS审计与Attempt比较。 如果结果不确定，在作出进一步决定前，请检查`aprime-pod-attestation-read`和KMS的审计。

在签署的v2有效载荷检查中，从Witness开始的`tor_exit_tls`和`target.endpointDigest`的Kubernetes和资格。 消费者从CI/plan，Pod和终端版本中独立收集`expected.json`。 `current-consumer.json`和`Fetch.Consumer`在`follow.json`中表示一层的单一化身，相同的注册，基线，头，以及带有其环境路径的检查点物理目录。 离线代码预计为0，`CISuccess=true`和`CurrentTrust=false`，并有明确规定的`Trust.AsOf`。 当前检查返回代码为0，`Outcome.CISuccess=true`，`Outcome.CurrentTrust=true`，确认为检查点。 写下`Outcome.ValidUntil`和原版的floor/checkpoint **后继**对成功流试。 所有角色根据[消费者合同](../../../../../conformance/podoutcomeverify/README.zh-CN.md)使用不同的身份。

<a id="4-отзыв-подтверждённая-публикация-и-доставка"></a>

## 4. 撤销，确认的出版和交付

1. 在作出积极的当前决定后，SecurityOperator立即通过`pipeline_api.set_pod_outcome_authority(expected_revision, doc, envelope, root_digest)`捕获了已签名的`revoked`。 对CAS使用之前的权威修订，范围相同，密钥和根，新修订和更大的时代。 发件箱和任务必须具有相同的源码修订和单独的流码修订。 `EVENT_REVISION`从`Event.Revision`岗位状态中取出准备的SnapshotID。 比较`Event.Source.Revision`与回执 撤销。 以这个主锚，根，基线，授权和`OutputDirectory`共享目录编写`publish-until.json`。 发布器运行在原30 - 第二窗口`Event.IssuedAt ≤ время < Event.NotAfter`中的种子节点上。

~~~sh
publication_compose=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  status /publisher/publish-until.json
docker compose --env-file "$PUBLICATION_ENV" -f "$publication_compose" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

2. 在Lab中，按期观看`aprime-pod-trust-state-delivery-relay relay.json`和`aprime-pod-trust-state-delivery-job run-next follow.json outcome_attestation`的定期发射。 中继只发布经确认的`completed`出版商报告。 与 SnapshotID 相对应的`Pin`，修订版，时代，信封 摘要 和源窗口。 `run-next`确认索赔，将SOCKS打开至固定的**种子**源头，并制造一个`GET /v1/trust-state/<SnapshotID>`。 将原摘要 **工作量**保存在已签范围。 饲料路线摘要和TLS披针保护收件，并保持与工作量分开。 `completed`报告必须在原始窗口中出现，并匹配一层CAS记录和当地的检查点。 将`Result.Sequence`与之前的序列+1比较，`Result.Digest`与地板比较，精确字节拒绝与出版商的封装，Witness 快照与前头比较。 窗口时间不通过重新启动来延长。

~~~sh
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" logs --no-color relay consumer
docker compose --env-file "$DELIVERY_ENV" -f "$delivery_compose" \
  exec -T consumer /worker status /config.json outcome_attestation "$EVENT_REVISION"
~~~

3. 使用相同的`expected.json`，`outcome-envelope.json`和`current-consumer.json`重复`verify`。 使用服务于`run-next`的相同的检查点。 该调用应以1代码结束，并空转至先前存储的`Outcome.ValidUntil`，具有有效的基线，相同的可用头和地板。 验证磁盘上真实的`revoked` 快照，并确保失败保存新的floor/checkpoint.对 如果原始的证明窗口已经过期，则单独记录交付结果，并留下撤销否认的因果关系验证未确认。 为了新的经验，准备新的学习范围和新的关键。 必要时，历史线下核查使用原`AsOf`和保留原快照。

~~~sh
aprime-pod-outcome-current verify current-consumer.json expected.json outcome-envelope.json
~~~

<a id="отрицательные-контроли-и-журнал"></a>

## 阴性对照 和杂志

控制以专有目的进行，单独的Work，挑战或流过[观测矩阵](ACCEPTANCE.zh-CN.md)。

| 监测 | 拒绝的标准 |
| --- | --- |
| Guard，其他人的profile/session/target 或没有连续性 | 零未经授权的POST s。 当在独立使用前选择退出时，使用日志会被保存。 比较存储的本地标记和失败阶段。 |
| SOCKS 拒绝，TLS CA 是不正确的 / 名称 /SPKI 或来源给方向 | 进程轨道只包含允许的尝试 SOCKS。 零直接TCP，DNS和重定向目标地址 在步骤TLS中，零收到的HTTP请求被拒绝。 一个已经发送的POST仍然数着。 |
| 异形观察会话或TLS Witness | 零接受Witness签名参加这项挑战。 核销与实际阶段相对应。 |
| 替换预期的 profile/target 或信封字节 | 一个独立的验证员给出了1代码和一个空的stdout。 将原有的阳性对照保存为相同的保留输入。 |
| 缺少发布者报告或窗口已过期 | 此次修改和地板升迁没有制作。 分别检查文件，确认报告和队列。 |
| SOCKS 种子被拒绝，切换了针路由或 TLS 种子 | 对于单独的一份新出版物，工作进程拒绝，提供饲料和接收读数不可用。 0直线TCP/DNS.楼sequence/digest和字节检查点在尝试前恰好与状态相匹配。 |
| 重复完成旧检查点的交付或归还 | 重复没有收到新的索赔要求。 在单独的拷贝中，旧的检查点不会通过与外部保存的地板的当前检查。 显式的`recover`在单独的角色中返回准确的头部，并保持撤销的失败。 |

每一次体验都省`run_id`，修订版，组件版本，UTC，退出代码，消毒的stdout/stderr，ID，摘要和回执。 匹配 Lab 的拨号/ 解号轨迹，Gateway 外部捕获，Tor 退出和 HTTPS 来源的日志。 将DNS放在一个新名称的当局点、预期的内部当局的插座和节点的交通分开。 附上检查点前后准确的签名结果和快照，底部和校验和，然后组成`SHA256SUMS`。 私人密钥和原始敏感音轨分别存储。 [删除 测试环境](DEPLOY.zh-CN.md)并记录清扫结果。 Living PASS要求所有四个阶段，观测到的撤销故障和强制的阴性对照。

<a id="офлайн-проверка-перед-запуском"></a>

## 发射前的离线检查

从寄存器的根部开始，已经准备了Go，缓存模块，Python和Compose，运行测试和静态渲染。

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestV2TransportBootstrap|TestTorCaptureRejectsForeignRouteAndCredentials|TestTorExitTransportThroughPEP|TestTorPodReaderFixedChargedGETs|TestPodOutcomeExactFrozenBytesAndReplay|TestPodConsumerIndependentExpectedRefusals|TestTorOutcomePublicationRelayAndRunNext|TestTorScheduleProfile|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow)$' \
  ./internal/aprime/bootstrap/executor ./internal/aprime/adapters/kubemutate \
  ./internal/aprime/adapters/kubeobserve ./conformance/podobservation \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish &&
python3 -I -B conformance/deliveryschedule/check-config.py
~~~

创建和观测检查在连接到数据库之前使用合成的SOCKS/mTLS. Bootstrap来单独检查配置。 单独进行Tor送货测试检查结果为正v2，与本地SOCKS签署发布，中继和`run-next`，常规mTLS饲料，队列和地板模型，文件检查点以及撤销之后同一结果的失败。 在SOCKS，SPKI和路由针控制中，检查点被存储，没有直接连接，DNS也没有。 出版简介检查RO挂载feed，原子头变化和在最初的30秒边界上的失败。 编曲与引擎套接字缺失。 [离线的 TCP 检查 - 丢弃](../../../../../scripts/docker-delivery/profiles/tor/PUBLICATION.zh-CN.md#офлайн-проверка)使用临时回转端口。 通过Tor出口进行现场访问，实际PostgreSQL/Kubernetes/KMS和负载下的时间表时间仍为`NOT RUN`。

[原始文档](../../../../../handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md)
