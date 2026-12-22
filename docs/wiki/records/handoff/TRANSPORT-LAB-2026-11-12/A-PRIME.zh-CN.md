# 经审计的A′运输

<details>
<summary>其他语言</summary>

[Русский](A-PRIME.ru.md) · [English](A-PRIME.en.md) · **简体中文**

</details>

<a id="транспорт-a-на-проверенной-ревизии"></a>

下表列出初步清单。 目前的配置在每一运输的章节中给出。

以Git `def539d0e35ec9b869e93cf4eb949cab514df071`制成的存货。 当地的工作和转移材料根据一项单独的指示加以考虑。 这一阶段的网络检查状态为`NOT RUN`。

| 简介 | 索赔的规划和核实 | 实际发送和阅读 | 状况 测试环境 |
| --- | --- | --- | --- |
| `direct_mtls` | SQL入院及放行许可。 | 工作保护 通过代理 v3 创建并单独 observation。 之前的接收发生在另一个Docker电路。 | 基本控制。 新运行`NOT RUN`。 |
| `tor_exit_tls` | 在计划中承认，SQL的准入和释放授权。 | SOCKS - 适配器和保护切片 Executor/Observe `NOT IMPLEMENTED`。 | 为该项目选定。 通过运行的`NOT RUN`。 |
| `tor_onion_mtls` | 在计划中承认，SQL的准入和释放授权。 | 洋葱适配器和保护切片Executor/Observe `NOT IMPLEMENTED`。 | 给主人的备份选项。 通过运行的`NOT RUN`。 |
| `i2p_destination_tls` | 在计划测试中不支持控制。 此配置从当前发布授权和SQL录用设定中缺失。 | SAM - 适配器和版本演示路径 `NOT IMPLEMENTED`。 | 一种本土的扩展性演示。 通过运行的`NOT RUN`。 |

[计划简介](../../../../../internal/aprime/plan/plan.go#L15) · [计划概况测试](../../../../../internal/aprime/plan/plan_test.go#L58) · [在发布授权中进行剖析](../../../../../internal/aprime/application/releaseauth/service.go#L283) · [SQL招生情况](../../../../../sql/operationstore/007_plan_admission.sql) · [direct_mtls工作进程的证据](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md)

<a id="где-закреплён-маршрут"></a>

## 路线固定的地方

- Release授权验证签名并比较`transportProfile`，域，主，`ClientRequestID`，初始修订，摘要图像和规格，集群身份，命名空间，Deployment，容器和预期的UID。 输入意图在经认证的上下文中持有。 签过字的释放要求的比较仍是一个单独的检查。 [债权的核对](../../../../../internal/aprime/application/releaseauth/service.go#L244)
- 发送时，实际能力会话被分配到上下文，政策，lease/epoch，计划，行动，先决条件和捕获夹针。 在SQL和Go中，被保护的创建只接受`direct_mtls`。 会话包括ID，摘要，证书摘要，服务端点 摘要，叶子SPKI，剖面和集群身份。 [SQL 发送](../../../../../sql/operationstore/015_executor_dispatch.sql#L222) · [会话和运输](../../../../../internal/aprime/application/executor/service.go#L51) · [PEP 的背景检查](../../../../../internal/aprime/application/executor/service.go#L328)
- `kubesession.Capture`和`kubemutate.Creator`使用带有IP证书的HTTPS 服务端点。 `kubemutate`在没有环境代理和自动过渡的情况下产生有限的运输。 一个单独的`kubeobserve.Reader`以其Option证书进行准确的新鲜HTTPS GET。 `securetls`需要一个TLS 1.3，检查CA，名称和叶子的SPKI服务器，并用密钥下载单独的客户端证书。 [捕获](../../../../../internal/aprime/adapters/kubesession/session.go#L48) · [创建](../../../../../internal/aprime/adapters/kubemutate/create.go#L144) · [观察](../../../../../internal/aprime/adapters/kubeobserve/reader.go#L41) · [TLS](../../../../../internal/aprime/adapters/securetls/config.go#L78)

<a id="точки-будущего-подключения"></a>

## 未来连接点

引入新路线是单独的垂直路段。 使用由使用方定义的 `executor.Transport.Send`表示MutateOwned，边界`kubeobserve`表示独立观测。 在`bootstrap/executor`中为v2/proxy执行，在`bootstrap/observation`中为相应的央视执行。 SOCKS/SAM，DNS - 选择，拨号，TLS和读取设置仍保留在适配器和依赖组装入口中。 Domain/application 获得打入的配置文件并绑定会话，而不使用网络 I/O. [执行者v2](../../../../../internal/aprime/bootstrap/executor/v2.go#L47) → [代理服务器](../../../../../internal/aprime/bootstrap/executor/proxy.go#L65) → [观察组成](../../../../../internal/aprime/bootstrap/observation/run.go#L31) → [接受的依赖关系](../ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md)

对于Tor，拟议的注册将准确的SOCKS 服务端点与一个单一的FQDN和目标服务端口连接起来。 该名称作为域名传递给`CONNECT`中的代理，而实验室一侧没有系统DNS。 TLS检查确切名称，CA和SPKI。 MutateOwned和Option使用不同的合成客户端ID。 对于I2P，提议的注册标注为SAM 服务端点，版本为STREAM，完整字节的专有目的地，预期为TLS - 名称和SPKI。 在测试中，`STREAM CONNECT`会收到一个注册的目的地。 名字`.b32.i2p`是用于身份，路径是用于目的地。 [工作表 Tor SOCKS](https://spec.torproject.org/socks-extensions.html) · [SAM STREAM CONNECT](https://i2p.net/en/docs/api/samv3/#sam-virtual-streams-connect)

现有的SQL，PEP和捕获检查只能在合同被接受后允许合格的`profile + scope + session + target`捆绑。 适配器拨打`Claim`一次，PEP在TLS之后和写作HTTP之前重新检查权威。 独立期刊《使用》和恢复时的关闭条件仍然是解决方案的一部分。 路由、会话、日期或目的的差异意味着拒绝。 经过可能的装运后，标记和不确定性依然存在，对账经过Witness。 禁止重定向，从环境中代理，重复和切换到另一个配置。 HTTP型电力机车 201型电力机车是一台运输型电力机车 回执型电力机车。 调查结果通过单独观察得到确认，并根据现行合同签署了信封。 [单用途授权](../../../../../internal/aprime/application/executor/service.go#L140) · [证明 ADR](../ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)

将Tor列入允许的索赔要求本身并不会增加一条跑道。 I2P需要单独商定的演示简介。 对于执行，签字和计划规则都以明确版本的议定书为条件。

<a id="реализация-транспорта-tor-после-инвентаризации"></a>

## 清点后Tor运输的实施情况

`kubesession.CaptureTorExit`用准确的DNS名称和数字地址SOCKS来定义规范HTTPS起源。 对于新会话，`EndpointDigest`具有UTF-8字符串`"aprime/tor-exit-route/v1\n" + origin + "\n" + socksAddress`的`sha256:<hex>`形式。 CA和客户证书一览。 客户端证书的名称TLS，SPKI和摘要对照固定会话进行核对。

`kubemutate.NewTorExitTLS` 接受此会话和当前精确创建 v2 的权限。 适配器发送一个带有域名的SOCKS5 CONNECT，并在同一流上执行带有客户端证书的TLS 1.3。 需要一个没有SOCKS认证的专用的SOCKS听器。 PEP和权威在POST之前的TLS之后重新测试。 结果包含HTTP状态和SHA-256响应。

<a id="executor-v2-dispatch-proxy-и-sql"></a>

## v2、调度代理和SQL执行器

对于Tor来说，CLI，`aprime-executor-v2`，和`aprime-dispatch-proxy`都采用了值得信赖的`aprime-dispatch-proxy/v3`的配置。 在它的`Executor.Session`中，`Profile: tor_exit_tls`是固定的。 `Executor.Kubernetes.Endpoint`和`Executor.Kubernetes.SOCKSAddress`字段分别指定了HTTPS起源和SOCKS数字地址。 在Dispatch管理局的登记包括一个完整的小组会议。 创建者有一个独立的围栏、锚和连续性登记簿。 `aprime-executor/v2`和代理v1/v2只允许直接的路线。

1. 在031之后应用[032的迁移](../../../../../sql/operationstore/032_tor_exit_dispatch.sql)。 对于授权意图的`tor_exit_tls`，协调员为工作进程调用`issue_admitted_session`，并将摘要 Tor路线传送至`config_digest`。
2. 拨打`pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)`的同一名协调员。 摘要身份由DER客户端证书计算。 SQL比较了直播范围会话，LOGIN/OID，意向简介和发行的摘要路由。 允许精确重复修复。
3. 使用已获得的`Session.EndpointDigest`在`spec.target.endpointDigest`字段上签名资格，并在可信任的`ExpectedPlatform.Target.EndpointDigest`中使用。 保留注册集群和SPKI的引用，准确的命名空间，Deployment，容器，图像和所有者。 预订时，写一个符号，消耗和检查TLS后，SQL重新组装同一命令。 对于Tor，需要冻结的`aprime/deployment-template-bytes/v2`配置授权。

在连接到数据库之前，将进行两个CLI装载测试。 运输试验在`net.Pipe`上使用SOCKS和TLS，并配有合成的PKI。 032在PostgreSQL和端对端Tor的应用具有`NOT RUN`的地位。

<a id="observationwitness-для-квалифицированного-pod"></a>

## 合格Pod的ObservationWitness

`aprime-pod-witness`使用与Create相同的合格HTTPS源头和数字SOCKS的听器。 在`aprime-pod-process/v1`配置Witness中，指定`Kubernetes.Profile = tor_exit_tls`，`Kubernetes.Endpoint`，`Kubernetes.SOCKSAddress`和`Kubernetes.ObserveSession`的字段为`ID`，`Digest`，`CredentialDigest`。 在`Kubernetes.TLS`中，指定一个单独的Option客户端证书，其中包含只读 Kubernetes RBAC及其密钥。 LOGIN OperationStore和Witness的签名密钥仍然分开。 `Scope.EndpointDigest`和所签名的资格被分配到与Create相同的路由摘要。

1. 在032之后应用[033的迁移](../../../../../sql/operationstore/033_tor_pod_observation.sql)。 在同一范围内，登记 LOGIN Witness 目标 `observer` 入学申请和入学申请 `witness` 带有签名密钥的 `pod_principals`。
2. 协调员通过`issue_admitted_session`为这个LOGIN进行单独会议，目的和修改相同。 `config_digest`从UTF-8字符串 `"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest` 传输`sha256:<hex>`。 `credentialDigest`是从央视客户端的DER证书中计算出来的。
3. 发送后，控制器拨打`issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`。 会议应涵盖挑战窗口，并服务一回合。 信任的Witness配置捕捉返回的`ObserveSession`，并检查其路中的每一步。 新的一轮谈判需要举行新的会议。

计数的8个GET中，每个都使用1个有域名的新鲜SOCKS5 CONNECT和同一连接上的TLS 1.3。 Witness检查CA，名称和SPKI，证书术语和质疑窗口。 路由故障或者别人的TLS导致没有签名的收费拒绝。 修复并签署结果，从同轮重建摘要路线。 已签名的Pod挑战的形式仍然是`aprime-pod-observation/v1`。

使用合成的离线检查 SOCKS/mTLS 打开 `net.Pipe` 并签名 测试夹具 Pod。 033在PostgreSQL中的应用和通过Tor运行的通过具有`NOT RUN`的地位。

通过Tor发送撤销，使用[已绑定种子和运行后端](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md#доставка-снимка-доверия-v2-через-tor)。 饲料路线与Kubernetes原产地分开设置。 复建后的完整顺序在[Tor 接受设想方案](TOR-END-TO-END.zh-CN.md)中描述。

<a id="транспорт-i2p_destination_tls"></a>

## 运输 `i2p_destination_tls`

`i2proute.Capture`锁定数字SAM 服务端点，全公开目的地在舟曲I2P Base64上加挂号，服务器SPKI，CA和DER客户端证书。 名称TLS计算为小写Base32，不从SHA-256二进制目标中添加后缀`.b32.i2p`。 HTTPS目标使用443端口。 TLS后端端口本身由目标路由器的隧道设置。

`RouteDigest`从UTF-8行的字段中以`sha256:<hex>`计算，由LF分隔，没有最后的LF：

~~~text
aprime/i2p-destination-route/v1
3.1
<SAM IP:port>
<полный канонический Destination>
<вычисленное TLS-имя>
<sha256:hex серверного SPKI>
~~~

`Route.DialTLSContext`开启临时STREAM会话 SAM 3.1。 与相同的SAM 服务端点的第二个连接发送一个`STREAM CONNECT`，并带有固定的目标。 在成功响应后，TLS 1.3安装在同一流上，并带有链条，名称，时间和SPKI检查。 关闭控制套接字完成流量。 SAM错误的响应和TLS错误导致连接失败。

SAM和TLS测试使用`net.Pipe`和合成PKI。 与活的`i2pd`兼容具有`NOT RUN`的地位。

<a id="executor-v2-и-dispatch-proxy-для-i2p"></a>

### 执行器 v2 和 I2P 的发送代理

两个CLI都在一个可信赖的`aprime-dispatch-proxy/v3`配置中接收I2P，并有一个独立的连续登记册。 `Executor.Session.Profile`和签名的`transportProfile`必须是`i2p_destination_tls`。 `Executor.Kubernetes.Endpoint`有`https://<вычисленное .b32.i2p-имя>`的形式。 `SAMAddress`和`Destination`设定了SAM 服务端点的数字和完整的公共目的地。

1. 在033之后应用[034的迁移](../../../../../sql/operationstore/034_i2p_dispatch.sql)。 为了与`aprime/deployment-template-bytes/v2`模板的意向，协调员通过`issue_admitted_session`发布工作进程会话，与`config_digest`等于I2P路由的摘要。
2. 拨打`pipeline_api.pin_i2p_dispatch_session(session_id, credential_digest, route_digest)`的同一名协调员。 `credential_digest`是从DER客户端证书中计算出来的。 允许准确的重复，一个相互冲突的针导致失败。
3. 使用在`Session.EndpointDigest`和`spec.target.endpointDigest`签名的合格证中的`route_digest`。 会话，可信赖的配置和资质比较相同的路由和SPKI。 授权将简介与确切的意向和模式联系起来。

执行者将现有的PEP调用，并在一个单的POST 之前在TLS之后检查当前策略。 执行者v2的总限制为30秒，包括SAM，TLS和预写检查。 带有合成SAM的离线测试环境确认一个Create，在改变政策或拒绝连续性门时失败HTTP。 034在PostgreSQL和运行中的应用 - `NOT RUN`。

<a id="независимый-observationwitness-для-i2p"></a>

### I2P 独立ObservationWitness

在`aprime-pod-process/v1`配置中，指定`Kubernetes.Profile = i2p_destination_tls`，`Endpoint`，`SAMAddress`，`Destination`和`ObserveSession`。 TLS设置中包含一个单独的Option客户端证书，其中包含只读 RBAC及其密钥。 名称，CA，服务器侧的SPKI和`Scope.EndpointDigest`都符合与Creatary相同的限定目的。

1. 在034之后应用[035的迁移](../../../../../sql/operationstore/035_i2p_pod_observation.sql)。 注册LOGIN Witness，目的为`observer`在入场，`witness`则在`pod_principals`中另设签名密钥。
2. 为了同样的目的和修改，协调员发布了LOGIN观察会议。 `config_digest`从UTF-8字符串 `"aprime/i2p-observe-session/v1\n" + routeDigest + "\n" + credentialDigest` 传输`sha256:<hex>`。 摘要证书从DER证书Owing计算。
3. 发送后，控制器拨打`issue_i2p_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`。 央视专题会的寿命涵盖挑战窗口。 届会应分配为一轮。 返回的`ObserveSession`被固定在一个可信任的Witness配置中。

Witness在每次联系人被注销之后，在发送签名之前，在索赔时检查标针。 8个GET中的每个在挑战范围内运行在一条新鲜的SAM/TLS-流中。 客户端的证书和经核实的服务器链由初级时段检查。 切换路由或会话会中断收藏。 现有署名的`aprime-pod-observation/v1`水泥了路线和确切目标。 035在PostgreSQL中的应用和通过直播的`i2pd`的通过具有`NOT RUN`的地位。

<a id="выпуск-и-независимая-проверка-v2-outcome-для-i2p"></a>

### v2 结果发布和I2P独立核查

当v2发布时，保留的请求和终端上下文被固定为`i2p_destination_tls`。 读取冻结和签名的证明使用从033/035发出的固定的摘要路由。 此摘要将`target.endpointDigest`与签名的Witness和资格连接起来，以及结果权限的范围。 签名人检查了锁下的证据，并标记了冻结的字节的DSSE PAE。

`aprime-pod-outcome-verify`使用独立存储的请求，精确的目标区和公众根来获取结果，Witness和资格。 校验在两种情况下的配置，签名的路由和SPKI。 离线测试传输CLI 准确的封装，与合成签名P-256。 取代剖面图，路由图或Witness的签名证明导致拒绝。 离线接受在快照时确认信任。 通过与PostgreSQL的运行，KMS和活的`i2pd`具有`NOT RUN`的地位。

将撤销交付给独立消费者，设置[通过SAM/TLS 发布、转发和运行后端](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md#доставка-снимка-доверия-v2-через-i2p)。 饲料路线与Kubernetes路线分开确定。

[原始文档](../../../../../handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md)
