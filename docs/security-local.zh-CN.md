# NeGNU SHUE的当地安全检查

<details>
<summary>其他语言</summary>

[Русский](security-local.md) · [English](security-local.en.md) · **简体中文**

</details>

<a id="локальные-проверки-безопасности-a"></a>

使用单独的测量来检查信道隐私，报告签名和OCI清除。 文章介绍了公共审计员的TLS、16决定的六项结果，以及接受目标集群图像的标准。 [密码学和图像接受度](wiki/cryptography.zh-CN.md)

选择要回答的问题的检查。 以下指令从根NeGNU SHUE执行。 Python 3.9 + 足够套装脚本，Python 3.12 + 需要定期校验寄存器。

| 问题 | 验证 | 何以观此故。 |
|---|---|---|
| HTTP 客户端是否用不同的密钥向服务器发送请求？ | 当地 测试环境 SOCKS5，TLS 1.3，mTLS 和 SPKI | `client`，`server`，`http_bytes`和`gets` 服务器侧对每种体验 |
| 我的节点当时看到什么版本的目录？ | 两个保存的共识文档 Tor的比较 | 文档类型，`valid-after`，观察时新鲜度和签名字节的散列 |
| Go的建筑是否包含受已知脆弱性影响的代码？ | 从对应的Go模块目录中的`govulncheck` | 原始报告中的脆弱性识别器、呼叫链和构建条件 |
| Rust - 测试环境的已知弱点是什么？ | `cargo audit`在他的`Cargo.lock`上 | 包装版本，RustSec记录和如果出版的更正版本 |
| 宣言中需要分析哪些设置？ | Kubescape，剖面图 `nsa`，目录 `k8s/` | 文件中数据不足的规则、特定资源和规则列表 |

<a id="очередь-и-маршрут-tor"></a>

## Tor 投递队列与路由

`status` 通过 mTLS 从已注册的存储库读取所选版本。`run` 和 `run-next` 都会校验投递配置。配对测试让 `status` 和 `run-next` 使用同一份配置及同一条队列记录。`status_reads` 统计显式指定版本时的数据库读取次数，`worker_reads` 统计工作进程读取队列的次数。SOCKS 地址为空时，结果为 `status_reads=1`、`worker_reads=0`、`claims=0`，任务状态为 `queued → queued`。

~~~sh
go test -count=1 ./internal/aprime/bootstrap/truststatedelivery ./internal/aprime/bootstrap/truststatecycle ./internal/aprime/bootstrap/deliveryjob ./internal/aprime/application/deliveryjob
go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation
go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
go test -race -count=5 -v -run '^TestTorObserverDrainsQueuedConnections$' ./conformance/podobservation
~~~

R1 通过正常入口 `deliveryjob.Run("run-next")` 运行，输入为配置文件、已签名的接收方状态和版本 7 的任务。每组配置另行执行 `ReadFollowConfig`。主要反例使用空 `SOCKSAddress`，并按此空地址重新计算路由摘要。另两个反例分别使用空地址配上旧摘要，以及已注册地址配上空路由摘要。三个反例的读取和 Claim 调用均为零，任务保持 `queued`。使用已注册地址及匹配摘要时，`Open` 成功，一次读取和一次 Claim 使任务进入 `claimed`。四个场景中，接收方检查点的字节均保持一致。

队列保存在测试进程的内存中。工作进程通过实际的 pgx 适配器及本地 mTLS 连接访问实现 PostgreSQL 协议的测试服务器，执行读取和领取。服务器校验任务筛选参数，并统计真正执行的读取与 Claim 查询。阳性对照在 COMMIT 时写入 `claimed`，随后在返回提交确认前关闭连接，因此该对照只覆盖到 Claim。运行前后从接收方的检查点文件读取序列号，并对完整文件计算 SHA-256。[工作进程测试](../conformance/podobservation/tor_worker_test.go)

另一项投递测试覆盖正常的本地交换、网关拒绝、服务端密钥不同、读取方密钥不同、读取方指纹不匹配和发布内容过期。在受测工作树中，六个子测试全部通过。[投递测试](../conformance/podobservation/tor_delivery_test.go)

Go 观测器在 `Open`/`Fetch` 返回后，接收 Linux 内核队列中仍在等待的所有 TCP 连接，然后结束计数。对照预先放入两个连接，其中只有一个含完整的 SOCKS CONNECT。五次启用竞争检测的运行都记录到两个 TCP 连接、一个 CONNECT，并确认下一次测量开始时队列为空。

快照 `d15004d3`与原ZIP对应字节中的文件。 作者的`947e2c3b`承诺将不正确的摘要路由转移至配置读取测试，一般经验为`RunNext`检查一个不匹配的摘要 读取方证书。 `TestTorReaderCertificateWindow`单独控制同时通过期限限制，`Fetch`在到期日后重新运行。

<a id="r1-на-postgresql"></a>

### R1在PostgreSQL上显示

在PostgreSQL的18.6上，用两个版本的标准CLI进行同样的测试。 对于每次运行，都创建了一个单独的数据库，其中楼层为001 – 004迁移。 `status`团队在一个注册的mTLS登录下，阅读了著名的4修订任务以及摘要签名的信封和到期日。 `run-next`随后以空的SOCKS地址和为其重新计算的路线摘要获得了一个配置。 在工作树中，阳性对照接收了相同的UUID任务和同一本地代理的有效地址。

| CLI 和条件 | SQL 读取/Claim报告 | 状态前后 | 代理服务器的TCP / CONNECT |
|---|---|---|---|
| `d15004d3`，空地址 | 1 / 1 / 1 | `queued → attention_required`，一个固定的Claim 字符串 | 0 / 0 |
| 工作树，空位。 | 0 / 0 / 0 | `queued → queued`，无 Claim 字符串 | 0 / 0 |
| 工作树，只有路径修正 | 1 / 1 / 1 | `queued → attention_required`，为Claim的一行。 代理返回测试环境 - 提供放弃。 | 1 / 1 |
| `attention_required` 后的新进程 | 1 / 0 / 0 | `attention_required → attention_required`，仅一行的Claim | 0 / 0 |

PostgreSQL 日志包含每个运行的全部间隔，以及其初始抵消的字节。 服务器记录了工作进程角色的可执行命令，禁用参数值。 单独登录下的操作员读取固定行。 在所有情况下，接收器都保留了1序列，单一历史记录，以及数据库文件和头部记录的原SHA-256。 经验过程在容器内使用单一OS用户。

地址为空时，两个版本的 CLI 都返回退出码 1，标准输出均为空。SQL 日志与同一任务的状态揭示了两个版本的差异。阳性对照执行到了 Claim 和 SOCKS CONNECT。2026 年 11 月 26 日的日志为表中四个场景分别记录了路由、进程输出、队列快照和对应的 PostgreSQL 记录。[工作进程测试与旧版本复测](../conformance/deliveryjob/README.zh-CN.md#checks) · [原始 JSONL 观测记录](tor-worker-postgres-2026-11-26.jsonl)

<a id="доставка-подписанного-отзыва-на-postgresql"></a>

### 通过 PostgreSQL 投递已签名的撤销状态

2026 年 11 月 26 日，两个标准NeGNU SHUE CLI 实例通过同一 SOCKS 地址读取同一 mTLS 服务。两个接收方各有独立的 PostgreSQL 18.6 实例，初始检查点逐字节相同。两个队列中都存放了等待同一份版本 4 签名撤销状态的任务。服务器收到 GET 时，上一个版本 3 和撤销状态均处于有效期内。OpenSSL 使用测试发布方的公钥验证了两个签名。表中结果对应基于 `947e2c3b` 的工作树，直接使用该提交构建工作进程时三项检查也均通过。

| 场景 | 代码 CLI | 代理服务器的TCP / CONNECT / GET | Claim / advance_head / 报告在SQL中 | 任务和检查点 |
|---|---:|---|---|---|
| 首个收到签名的`active`，3修订版 | 1 | 1 / 1 / 1 | 1 / 0 / 1 | `queued → attention_required`. 文件与数据库头记录保存了原字节，1序列。 |
| 第二位收件者收到了固定的`revoked`，4修订版 | 0 | 1 / 1 / 1 | 1 / 1 / 1 | `queued → completed`. 数据库的文件和头部记录吻合，序列为2。 他们有一个精确的签名信封，而回执 工作进程包含该记录的SHA-256。 |
| 同一服务的4修订后新建`run-next` | 每个人的1 | 0 / 0 / 0 | 0 / 0 / 0 | 一读列。 前者有`attention_required`，后者有`completed`。 从两个返回的0中分别有一个`status`，并证实了保存的状态。 |

在试运行中，服务继续交接两例中签好的3审计。 阳性测试以1代码结束，并表明了由此而来的3修订和预期的4。 消息来源在出版物上签名，并将其保存在一个档案中。 出版商的日记在测试环境的记忆中。 运算符通过SQL预先将已知任务放置在每个数据库中。 与 `reader` 角色证书连接的 工作进程，操作员通过单独的角色和一个 Unix 套接字读取状态。 这些流程在集装箱内由单一的操作系统用户操作。

观察涵盖访问本地代理，读取HTTPS服务，并更改给收件人。 公共网络延迟，DNS呼叫和直接连接尝试，都没有在此经历中衡量。 `completed`结果证实撤销保存。 部署结果的当前信任另行检查。 [数据库和文件的主要观测、签名的答案和字节](tor-postgres-signed-delivery-2026-11-26.jsonl) · [经验来源](../conformance/podobservation/tor_transfer_postgres_test.go) · [运行](../conformance/deliveryjob/README.zh-CN.md#checks)

<a id="отзыв-после-перезапуска-postgresql-и-восстановления-файла"></a>

### 重新启动 PostgreSQL 并恢复文件后 撤销

26 11月 2026 两年的CLI NeGNU SHUE已经走过确认的方式 当前信任 恢复撤销。 三个单独的PostgreSQL 18.6 s，具有不同的系统识别器，证书颁发机构 s在容器中工作。 第一个存储了接收者的检查点队列，第二个存储了控制接收者的参考点，第三个存储了当前版本的策略。 测试环境发布了一份署名的报告和关于DB表的状况。 每个团队由单独的流程管理。

| 场景 | 代码 CLI | 意 见 |
|---|---:|---|
| 交货前的当前`verify` | 0 | `CISuccess=true, CurrentTrust=true`. 三读诸政。 数据库和文件从1序列移动到2。 |
| `run-next`收到撤销 4修订版 | 0 | 代理机拥有1个TCP和1个CONNECT，服务机拥有1个GET。 任务成为`completed`。 回执中的摘要与检查点的3字节吻合。 |
| PostgreSQL 重新启动和新建 `verify` | 1 | 系统标识符被保留，PID服务器由34替换为138。 核查员读出3点，最后以空白的stdout结束。 |
| 旧的本地文件，有 1 排序，外部最小的 3 恢复 | 1 | 从数据库读出一点，零呼吁政策，零点晋级。 文件保存了原始字节，撤销仍然保存在数据库中。 |
| 从录制角色的`recover` | 1 | PostgreSQL记录了`permission denied for function recover_head`。 一次被拒绝的尝试，零完成恢复读数。 |
| 带有单独注册证书的`recover` | 0 | 2读`recover_head`，0 DB推进。 在字节文件中，恢复了`revoked`状态的3点。 接下来的`verify`带回了1。 |
| 同一报告和商定的最小1的同一来源字节 | 0 | 经验结束时，另一名接受者确认了`CurrentTrust=true`。 三读政论，一提拔其本部BD。 |

最后一个阳性对照的时间为09:41:45.435124278 UTC，结果有效至09:42:13.804300 UTC。 现任视察员的三次失败都发生在这个窗口内。 `recover`指令的0代码之后，回执在文件恢复上被沿用。 当前信任的决定是由`verify`团队作出的。 在同一数据目录上使用了一个PostgreSQL的标准控制重启。 磁盘故障，数据库本身从旧副本中恢复，以及公共网络的延迟需要其他实验。 [主要活动、签名和SQL](tor-checkpoint-recovery-2026-11-26.jsonl) · [经验来源](../conformance/podobservation/tor_checkpoint_recovery_test.go)

<a id="остановка-бд-политики-при-доступном-https"></a>

### 以可用的 HTTPS 停止 DB 策略

26 11月 2026 两个独立注册的收信人检查了一份签名的报告。 每一个都有自己的队列，本地文件，以及一个单独的PostgreSQL的检查点。 两者都涉及现行政策中的同样的BD问题。 每一次`verify`和`run-next`呼叫都由新程序运行。 DB停运前，均收到`CISuccess=true`和`CurrentTrust=true`。

| 条件和等待 | 监测客户、代理、服务和数据库 | 结果 |
|---|---|---|
| 政策不到位，分配与每个接受者仍然一致。 双方都必须在报告期限内拒绝。 | 两种`verify`代码都是1，空 stdout和`executor policy capsule rejected or unavailable`。 检查点读数，晋级，CONNECT和GET – 0。 这两个任务都仍然是`queued`，两个点都留在2序列上。 | 传之。 |
| 在停止时向第一个发送的 DB 策略应当保留 撤销 | `run-next` 返回( E) 0。 代理人取了1个TCP并拆解了1个CONNECT。 在10:06:42.147210154 UTC HTTPS中，服务给出了一个3682字节大小的答案。 在第一个收件人的Claim和报表的数据库中，任务`completed`，点2 → 3。 对已签字的4和回执审计的审计 | 传之。 |
| 在数据库启动之前，第一收件人的重复必须表明一项无法执行的政策。 | 1代码的源错误相同，点读数为零。 撤销 已保存在文件和数据库中 | 传之。 |
| 在启动数据库之后，第一个必须保留失败，第二个必须确认仍然新鲜的报告。 | 第一个代码是读完3点后的1。 第二座`CurrentTrust=true`，代码0，三次政策解读，宣传自己的点2 → 3。 他的任务仍然是`queued`。 直至10:07:10.539031 UTC 中的总期限仍为28，056409029 | 传之。 |

运营商在数据库策略的固定地址上两次以代码3和`connection refused`的方式录制了`pg_ctl status`，分别是10:06:42.058564827和10:06:42.232270983 UTC。 在这些观测之间，三个`verify`故障和整个交付周期都过去了。 发射后保留了PostgreSQL系统标识符，PID由272改为348。 上一次成功决定的时间由客户端计量。 这次正是在这种经验点上 展现出一股新鲜的气息 对系列中公共网络随后的接受和延迟窗口没有进行测量。

结尾的两个检查点 s有编号3。 第一个受试者有撤销的条件，第二个受试者有与前一个活动状态重试的结果。 要解释，需要签名状态和检查点字节。 [双方的初级活动、签名和SQL](tor-policy-outage-2026-11-26.jsonl) · [经验来源](../conformance/podobservation/tor_policy_outage_test.go)

<a id="доступность-https-при-задержке-отзыва"></a>

## HTTPS 的可用性与撤销 延迟

~~~sh
go test -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
~~~

出版商在第五秒录制了一张签名的撤销。 NeGNU SHUE客户端在切换他的复制品前后通过SOCKS读取同一本地的HTTPS服务。 在日记中`client_socks_dials`将ConnectStart事件算作代理，`proxy_tcp_accepted`算作接受套接字，`proxy_connect`算作拆解CONNECT。 工作人员服务器允许在解析GET到固定路径并检查mTLS后读取。 `server_get_reads`计算这种读数，`response_bytes`是客户端收到的体长。 对于每个回复，测试环境检查了状态签名和摘要-固定信封。

| 场景 | 预期结果 | 客户端、代理端和服务器事件 | 结果 |
|---|---|---|---|
| 晚交付，+5 与和+19，+999999999 与 | 仍在审计中 | 在这两点上，服务都对3进行了审计，目前的消费者证实了他们的信心。 | 传之。 |
| + 20 c和+ 20，000000001 c | 已过期的新鲜度限制20 c | 每一点，CONNECT和GET都通过了之前的3修订。 现消费者拒绝，检查点被保留。 与 30 窗口在 + 20 上具有相同证据仍在使用 | 传之。 |
| + 23 中的明确GET 与 | 获得一个签名的撤销 | 该服务对4进行了审计，其状态为`revoked`。 `AdoptDelivery`消费者的直接通话保持了它，独立的地板从4增长到5。 共计 5 企图 SOCKS A。接受调查者 TCP，CONNECT 和服务器读数、 DNSStart 和直接 0 尝试 | 传之。 |
| 向 + 8 s 发送，重新启动并恢复旧文件 | 撤销在旧州尚在时时生效。 | 在撤销通过之前，本次审计通过。 接受后，两个新进程失败，包括旧文件和外部地板5。 先前商定的4控制层已经通过。 3 尝试SOCKS，TCP，CONNECT和GET共计。 | 传之。 |

Trust Clock Managed，开始日期为9 November 2026，21:00:00 UTC。 主要期刊、当前政策来源和独立楼层可使用测试环境内存。 首次拒绝新鲜性是在发表后通过15。 通过18与测试环境，他计划了控制GET，并夺取了撤销。 同一报告与保存的`AsOf`的历史核实结果为`CISuccess=true, CurrentTrust=false`。 [全面规模和制度](trust-revocation.zh-CN.md) · [运行的记录](../scripts/security/testdata/tor-resilience-2026-11-23.jsonl)

| 同一撤销的`RunNext`时间表 | 工作进程NeGNU SHUE事件和当地的HTTPS服务 | 结果 |
|---|---|---|
| 第一次运行在 + 5 s，重复在 + 23 s | 首张GET收到署名的3修订版，并附有固定的4修订版。 一次验收尝试，`attention_required`。 在复制更新后重复，零新GET。 任务线，外部楼层2和当地检查点的字节得以保留。 +23 c中的一个单独的控制GET收到并验证了4修订签名。 | 两个工作进程的电话都带回了`ErrJob`。 要求核查经营者的地位。 |
| 第一次运行在 + 23 s | 工作进程收到了4的审计，进行了一次GET和一次接收。 文件包含一个固定的信封，其摘要由外部的一层3确认。 | `completed`，外层为2~3。 |

排队和外层在这两种经历中都是记忆。 客户端签名验证，mTLS服务和当地的检查点记录使用标准代码。 [双排期试验](../conformance/podobservation/tor_worker_lag_test.go) · [运营商对任务现状的操作](../conformance/deliveryjob/README.zh-CN.md)

<a id="очередь-direct-и-i2p-и-срок-сертификата-читателя-i2p"></a>

## 直接和I2P队列和读取方证书 I2P术语

~~~sh
go test -count=1 -v -run '^Test(DirectAndI2PWorkerBeforeClaim|I2PReaderValidityBeforeSAM)$' ./conformance/podobservation
go test -count=1 -v -run '^TestI2PFeedFetchPinsSAMTLSAndStream$' ./conformance/observationmatch
~~~

工作人员`run-next`检查数字地址和直接服务端口，包括当配置名称为空时。 对于I2P，它用固定的SPKI验证路线的SAM地址，完全目的地，名称为TLS和摘要。 如果发生错误，测试预计0队列读数和0`Claim`呼叫数。 相同的字符串仍然为`queued`，接收器的检查点字节被保存。 对于正确的地址，用PostgreSQL接口在内存中进行测试存储可捕捉到一个`Claim`。

术语测试在`NotBefore`前，在`NotBefore`和`NotAfter`时验证相同的DER证书和相同的密钥。 允许的间隔I2P是`[NotBefore, NotAfter)`。 如果读者已设法打开一个配置文件，到`Fetch`过期时，客户端追踪会考虑SAM的尝试，直接连接和本地的DNS。 SAM测试单独计算收到的TCP化合物。 在阳性对照中，目前的阅读器用固定的mTLS服务进行交换，以进行回转。

观测 20 11月 2026 年数在工作树上取得，上方为 `947e2c3b` 年数。 最后一栏包含`go test -v`中的实验名称。

| 场景 | 客户端和服务器 | 预期结果 | 意 见 | 结果 | 日刊 |
|---|---|---|---|---|---|
| 空直接地址，0 端口或空地址带有隐含的配置 | NeGNU SHUE / pgwire 测试存储 | 从线上撤出 | 每种情况下，`queued → queued`，读数为0，Claim，0，检查点收件人字节匹配。 | 传之。 | `direct_empty_address`, `direct_zero_port`, `implicit_empty_address` |
| 没有 SAM 地址，路线 摘要 更改或 SPKI 格式不正确 | NeGNU SHUE / pgwire 测试存储 | 从线上撤出 | 在所有三个读数中，0，Claim，0的任务仍然是`queued`。 | 传之。 | `i2p_empty_sam`, `i2p_wrong_route_digest`, `i2p_malformed_spki` |
| 正确路线 | NeGNU SHUE / pgwire 测试存储 | 一个任务。 | 在三个剖面图中，每个剖面图为`queued → claimed`，读作1，Claim，1 | 传之。 | `direct_control`, `implicit_control`, `i2p_control` |
| 读者名词 I2P | NeGNU SHUE / 本地听众 SAM | 学期前后，Open被拒绝，学期开始时，Open成功。 | 在到期时间之后的Fetch——收到TCP 0，尝试SAM 0，直接0，DNS 0，字节0 | 传之。 | `TestI2PReaderValidityBeforeSAM` |
| 当前阅读器 I2P | NeGNU SHUE / SAM 模拟器和 mTLS 常规服务 | 读取预期的 快照 | 一次读取服务，响应字节匹配控制 | 传之。 | `TestI2PFeedFetchPinsSAMTLSAndStream/exact` |

<a id="локальные-соединения-mtls-и-spki"></a>

## 本地连接，mTLS 和 SPKI

~~~sh
python3 -I -B scripts/security/test_security_tools.py
python3 -I -B scripts/security/testdata/spki-lab/run.py
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
~~~

要运行NeGNU SHUE从Rust服务器到Linux/amd64，Docker就足够了。 从工程的根运行命令。 源头被插入用于读取。 装配，实验室钥匙，货物和OpenSSL头全部在一次性容器文件系统中。 带计数器的JSON以stdout显示。

~~~sh
docker run --rm --init -i --platform linux/amd64 --security-opt no-new-privileges \
  --mount "type=bind,src=$PWD,dst=/src,readonly" --env GOTOOLCHAIN=local --env GOTELEMETRY=off \
  golang@sha256:5b84eb2e384a72edcde80ff00651b4236c44313cee5df7246c53d0d030aa8f5e sh -eu <<'LAB'
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -yq --no-install-recommends cargo pkg-config libssl-dev >&2
mkdir /tmp/client
cp /src/go.mod /src/go.sum /tmp/client/
cp -R /src/internal /tmp/client/
cd /tmp/client
python3 -I -B /src/scripts/security/testdata/spki-lab/run.py --server rust --aprime .
LAB
~~~

单次发射，实验室将一个TCP端口分配给`127.0.0.1`。 在所有此配置文件中，SOCKS地址，HTTPS服务的名称和路径都会被存储。 JSON记录了`socks_address`，`endpoint`，配置的`server_spki`服务器密钥和预期的`pinned_spki`密钥。 Rust 服务器在单独的进程中处理每个接收流。 在`other_key` / `other_key_control`对中，服务器具有相同的证书B，客户端只更改预期的密钥。

观察者等待客户端完成并处理内核队列的连接。 10秒的单调限制限制交换。 徘徊时，观察者会完成过程，考虑到剩余的TCP连接并关闭。 当命令完全解体时，CONNECT米会增加。 当启动错误发布`launch_error`时，当徘徊 - `timeout`时，有多余的连接 - `unexpected_connection_count`。 对于网络的成功失败，同时检查2代码，`Open`配置错误，证书窗口和网络计数器。 在回归测试中，客户端打开了两个TCP s，而下一个过程没有打开任何。 当进程未建立连接便退出时，原来的 测试环境 在 `accept()` 中抛出 `TimeoutError`。 [观察员自查](../scripts/security/test_security_tools.py) · [初次失败的记录](../scripts/security/testdata/spki-lab/reference-output.jsonl#L24)

| 字段 | 计量 | 可用性 |
|---|---|---|
| `tcp_accepted`, `socks_connect` | 呼叫接受并完全拆解SOCKS5 CONNECT 到预期名称和端口 | 卷曲和NeGNU SHUE |
| `gets`, `http_bytes` | 解密后由TLS服务器读取的预期 GET 和字节头完成。 如果丢失运行中的 Rust 服务器的报表，则数值等于 `null`。 | Python 和 Rust 键 |
| `tls_reason` | 根据服务器上的OpenSSL数据，握手错误的原因。 `null`表示拒绝握手的原因没有记录。 | Python 和 Rust 键 |
| `client_trace.server_pin_refusals` | SPKI 检查错误的 `TLSHandshakeDone` 事件数 已经由 服务器证书 验证。 `other_key`需要一个事件。 TLS 早期失败输出为零，`missing_server_pin_refusal` 结果 | NeGNU SHUE诊断原因 |
| `client_tls_min` | 客户端配置中TLS的最低版本。 如果拒绝握手，此字段也可以使用。 | 卷曲和NeGNU SHUE |
| `socks_dials`, `direct_dials`, `dns_start` | ConnectStart 代理地址和其他地址的事件，DNSSStart 事件，在工作人员 Fetch 背景下 | 仅限NeGNU SHUE。 |
| `net_dial_calls`, `net_lookup_calls` | 用于工艺寿命的`net.(*Dialer).DialContext`和`net.(*Resolver).lookupIPAddr`输入涂层计数器，包括Open。 没有 DNS 数据包的数值地址可以查询 | 仅限NeGNU SHUE。 |
| `phase`, `checked_at`, `open_finished_at`, `delivery_error` | Open /Fetch，UTC中Open前后的时间和与`ErrDelivery`的归属错误 | 仅限NeGNU SHUE。 |

对于卷曲配置文件，可以提供本地代理和TLS服务器读取。 直接连接或DNS需要客户端追踪。 在TLS错误的情况下，代理机可以注册一个TCP连接和一个CONNECT，而HTTP服务器可以注册零字节。 [Rust 的工具和建设要求，并固定货物.lock](../scripts/security/testdata/spki-lab/README.zh-CN.md)

两个服务器将每个完整的GET拆解到登录路径。 TLS读取边界可以在信头中间运行或覆盖多个查询。 第一次响应后，服务器在客户端或250 ms关闭前收集其余请求，没有新的数据。 未完成的标题使得经验不成功。 在控制中，一个请求给出了1 GET和94字节，两个相同的关联请求给出了2 GET和188字节。 在第二种情况下，“确切的说，一个GET”测试将`unexpected_http_result`还给两个服务器。

| 场景 | 客户端和服务器 | 预期结果 | 意 见 | 结果 |
|---|---|---|---|---|
| `no_reader`, TLS 1.3 | 卷曲/Python和卷曲/Rust | 服务器请求丢失 读取方证书。 | 两个服务器都录制了`client_certificate_missing`。 在每次经历中，代码是卷曲的56，TCP/CONNECT的1/1，GET/字节的0/0。 | 传之。 |
| `tls_version_control`，有效证书，TLS 1.2客户端 | 卷曲/Python和卷曲/Rust，TLS 1.3服务器 | 服务器拒绝了协议版本。 | 两个服务器都录制了`protocol_version`。 代码卷曲 35，TCP/CONNECT 1/1，GET/字节 0/0。 当评价此记录为`no_reader`时，结果为`unexpected_tls_reason`。 | 传之。 |

这些飞机均在发射时 `enrolled` 和 `other_key_control` 每人各生一个 GET，`other_key` 0 个 GET 和 0 字节 HTTP。 当前的命令用Python服务器进行5次实验，用Rust参数和`--aprime .`参数进行7次实验。 [重新核对的记录](tor-stand-regressions-2026-11-24.jsonl)

<a id="повтор-на-одном-маршруте-23-ноября-2026-года"></a>

### 重复一条路线，23 11月2026

在卷曲/Python中，所有4个病例均使用SOCKS `127.0.0.1:49261`。 在NeGNU SHUE/Rust中，所有6个病例都使用`127.0.0.1:45053`。 在两次发射中，`enrolled`和`other_key_control`各给出了一个GET，`other_key`和`no_reader`——一个TCP和CONNECT，0个GET和0字节的HTTP。 在这两种情况下，`no_reader`客户端都是卷曲。 积极的查询从卷曲中取出132字节，从服务器侧的NeGNU SHUE中取出237。

| 读取方证书NeGNU SHUE / Rust | 有效性，UTC | 从Open开始 23 11月，UTC | 尝试SOCKS / 直接/ DNSStart | 接受TCP/CONNECT/GET/HTTP字节 | 结果 |
|---|---|---|---|---|---|
| 演员 | 22 十一月 16:31:11 - 十一月 24 十一月 16:31:11 | 16:31:11.580712 | 1 / 0 / 0 | 1 / 1 / 1 / 237 | 收到答复，代码0 |
| 未来。 | 24 十一月 16:31:11 - 十一月 25 十一月 16:31:11 | 16:31:11.974328 | 0 / 0 / 0 | 0 / 0 / 0 / 0 | 拒绝Open，代码为2 |
| 逾期未交 | 21 十一月 16:31:11 - 十一月 22 十一月 16:31:11 | 16:31:12.074610 | 0 / 0 / 0 | 0 / 0 / 0 / 0 | 拒绝Open，代码为2 |

每个证书都以 ClientAuth 的读取键发给同一个读取键。 剖面图中的摘要是从提交的DER证书中计算出来的。 间隔，共计 摘要 和完成时间 Open 每个案件都有记录。 在两个失败中，DialContext和lookupIPAddr的输入计数器为全过程的零。 在队列实验中，相同的7修订线在空址(读作0，Claim，0)仍为`queued`，填充后移到`claimed`(读作1，Claim，1)。 在这两种情况下，接收器的检查点字节匹配。 [队列、 音轨和证书间隔](../scripts/security/testdata/tor-resilience-2026-11-23.jsonl)

<a id="архив-первоначальной-проверки-на-двух-ревизиях"></a>

### 两次审计的初步审计档案

`main`工作树为`947e2c3bed07708831ad17369fe62114135812e1`(以下简称"当前")进行测试。 这两项产品变化都包括在这项佣金中。 为比较起见，采用Git `d15004d3c2e0077ca194351bf67e151c239f0911`出口(以下简称"原")。 在表格"TCP/SOCKS"中 - 收到连接并拆解CONNECT，"GET /字节" - 服务器计数器。 一个GET涉及由客户端检查整个响应控制机构。

| 场景 | 客户端和服务器 | 预期结果 | 意 见 | 结果 | 日刊 |
|---|---|---|---|---|---|
| R1，一个与前 摘要 的空地址 | 工作进程NeGNU SHUE / 测试存储 | 拒绝读取前往Claim的路由 | 读取0，Claim 0，排队 ~ 排队，接收 1 → 1 | 传之。 | [当前](../scripts/security/testdata/spki-lab/reference-output.jsonl#L1) |
| R1，已完成地址 | 工作进程NeGNU SHUE / 测试存储 | 到达Claim | 读数 1，Claim 1，队列 → 索赔，接收 1 → 1 | 传之。 | [当前](../scripts/security/testdata/spki-lab/reference-output.jsonl#L2) |
| R1，空地址，原址 | 工作进程NeGNU SHUE / 测试存储 | 同样的拒绝。 | 已接受路线，读取1，Claim 1，排队 ~ 索赔 | 已查明的缺陷 | [参考](../scripts/security/testdata/spki-lab/reference-output.jsonl#L3) |
| R1，填充地址，源地址 | 工作进程NeGNU SHUE / 测试存储 | 到达Claim | 读数 1，Claim 1，排队 = 索赔 | 控制器不见了 | [参考](../scripts/security/testdata/spki-lab/reference-output.jsonl#L4) |
| 注册，关键A | 卷曲 / Python，NeGNU SHUE / Rust | 一个GET。 | 两者中的TCP/SOCKS 1/1，GET /字节 1/132和1/237，代码为0 | 传之。 | [卷曲](../scripts/security/testdata/spki-lab/reference-output.jsonl#L5) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L9) |
| other_key，服务器 B 位於 Pin A | 卷曲 / Python，NeGNU SHUE / Rust | 键 B 失败，0 HTTP | 两者中的TCP/SOCKS 1/1，GET /字节 0/0，代码为90和3 | 传之。 | [卷曲](../scripts/security/testdata/spki-lab/reference-output.jsonl#L6) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L10) |
| other_key_control，服务器 B 位於 pin B | 卷曲 / Python，NeGNU SHUE / Rust | 一个GET。 | 两者中的TCP/SOCKS 1/1，GET /字节 1/132和1/237，代码为0 | 传之。 | [卷曲](../scripts/security/testdata/spki-lab/reference-output.jsonl#L7) · [NeGNU SHUE](../scripts/security/testdata/spki-lab/reference-output.jsonl#L11) |
| no_reader | **卷曲** / Python, **卷曲** / Rust | 服务器拒绝mTLS | 二者中的TCP/SOCKS 1/1，GET /字节 0/0，代码为56。 | 确认放弃HTTP。 存档只包含一般的TLS步骤。 | [Python](../scripts/security/testdata/spki-lab/reference-output.jsonl#L8) · [Rust](../scripts/security/testdata/spki-lab/reference-output.jsonl#L12) |
| R2，最后期限还没有开始 | NeGNU SHUE / Rust | Open 拒绝给净额 | 代码为2，TCP/SOCKS 0/0，直接编号为0，GET/字节编号为0/0。 | 传之。 | [当前](../scripts/security/testdata/spki-lab/reference-output.jsonl#L13) |
| R2，终止日期 | NeGNU SHUE / Rust | Open 拒绝给净额 | 代码为2，TCP/SOCKS 0/0，直接编号为0，GET/字节编号为0/0。 | 传之。 | [当前](../scripts/security/testdata/spki-lab/reference-output.jsonl#L14) |
| R2，未来和过期，初始 | NeGNU SHUE / Rust | 在每次经历中拒绝Open | 每通过Open，Fetch失败TLS，代码为3，TCP/SOCKS 1/1，GET/字节为0/0。 | 查明了两个有缺陷的结果 | [未来。](../scripts/security/testdata/spki-lab/reference-output.jsonl#L19) · [逾期未交](../scripts/security/testdata/spki-lab/reference-output.jsonl#L20) |
| 共识文档，在新鲜度窗口中 | 本地工具 / 2 文件 | 两本都是新鲜的。 | same_signed_content，两者均为新鲜的，代码为0 | 传之。 | [12:10:00 UTC](../scripts/security/testdata/spki-lab/reference-output.jsonl#L21) |
| 有效后相同副本 | 本地工具 / 2 文件 | 两份副本都过期了。 | same_signed_content，两者均使用at_or_after_valid_until，代码为0 | 传之。 | [15:00:01 UTC](../scripts/security/testdata/spki-lab/reference-output.jsonl#L22) |
| 不同时期的民主 | 本地工具 / 内存中的两个文件 | 客户一个小时前的拷贝 | different_periods，— 3600 c，代码为0 | 传之。 | [演示](../scripts/security/testdata/spki-lab/reference-output.jsonl#L23) |

在R2中，一个CA测试密钥和一个读取密钥对用于三个证书，目的为ClientAuth。 窗口是相对于经验的开始发放的，每个证书的链条都检查在窗口内部。 `CredentialDigest`从每个证书的完整DER中重新计算。 Open中的General `ErrDelivery`不包含单独的过期错误代码。 理由基于与同一密钥上的有效证书的比较，并与每个案例正确的指纹比较。

| 证书 | UTC 间隔 | 开始和结束 Open 20 十一月(半天) 2026 UTC | DialContext / lookupIPAddr | SOCKS / 直接 / DNS 启动 | 结果 |
|---|---|---|---|---|---|
| 演员 | 19 十一月 19:26:31 - 十一月 21 十一月 19:26:31 | 19:26:32.017983 — 19:26:32.018118 | 1 / 1 | 1 / 0 / 0 | 1GET，237字节。 [DER 和音轨](../scripts/security/testdata/spki-lab/reference-output.jsonl#L9) |
| 未来。 | 21 十一月 19:26:31 - 十一月 22 十一月 19:26:31 | 19:26:32.391009 — 19:26:32.391139 | 0 / 0 | 0 / 0 / 0 | 拒绝Open。 [DER 和音轨](../scripts/security/testdata/spki-lab/reference-output.jsonl#L13) |
| 逾期未交 | 18 十一月 19:26:31 - 十一月 19 十一月 19:26:31 | 19:26:32.491223 — 19:26:32.491445 | 0 / 0 | 0 / 0 / 0 | 拒绝Open。 [DER 和音轨](../scripts/security/testdata/spki-lab/reference-output.jsonl#L14) |

重复更改临时端口，密钥，指纹，绝对时间，并视客户端版本，更改GET的页眉大小。 请求的数量，失败阶段和任务状态会自动检查。 要在 Linux 上播放原始版本，请从 root 运行以下命令。 两次针对这次修订结果的发射 1。

~~~sh
mkdir -p tmp
base=$(mktemp -d "$PWD/tmp/tor-baseline.XXXXXX")
git archive d15004d3c2e0077ca194351bf67e151c239f0911 | tar -x -C "$base"
cp conformance/podobservation/tor_worker_test.go conformance/podobservation/i2p_reader_validity_test.go "$base/conformance/podobservation/"
(cd "$base" && go test -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation)
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime "$base"
~~~

<a id="контрольный-повтор-26-ноября"></a>

### 控制重播 26 11月

在与外部断开的容器中 Docker 网络，常规 工作进程 带空 SOCKS 地址左边 7 修订任务 `queued` 状态。 测试存储器，使用注册为0的pgwire协议调用Claim。 收款人的状况和控制金额保持不变。 阳性对照产生了一个Claim，一个状态为`claimed`。 工作人员准入点登记册 (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/tor-go-evidence.jsonl`)

在NeGNU SHUE /Python配置中，一个SOCKS CONNECT和一个GET 给出了有效的证书，服务器读取237 HTTP - 字节。 当服务器密钥被另一个客户端所取代时，它达到了SOCKS CONNECT，服务器收到了0 GET和0 HTTP字节。 未来和过期的读取方证书给予`open_refused`，零SOCKS尝试和客户端的直接连接，零接受代理端的TCP连接。 在同一剖面图中，对缺失的证书的控制由卷曲进行。 每个证书，绝对的核查时间，最后期限和摘要都会被保存。 客户端、代理端和服务器计数器 (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/spki-aprime.jsonl`) · 控制 curl/Python (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/spki-curl.jsonl`)

同样的七种情景也重复了，Rust服务器从`cargo build --locked`组装在一个单独的容器中。 在带有效证书的NeGNU SHUE中，服务器读取一个GET和237字节，另一个键 — 0 GET和0字节，一个CONNECT。 由于这两个证书都无效，NeGNU SHUE最终以零SOCKS尝试和直接连接在`Open`中。 带有 Rust 服务器的主质NeGNU SHUE和卷曲观测 (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/spki-aprime-rust.jsonl`) · 版本和SHA-256 Cargo.lock (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/rust-versions.txt`)

随着已经发布的撤销的延迟，当前信任中的第一个故障再次发生在测试夹具时钟上的15秒后，即实际收到——在18秒后。 在重启和恢复旧文件后，5序列的外下限继续出现故障。 在新鲜度边界的观察 (本地运行记录 `tmp/status-replay-k4xqtbp7/logs/tor-go-evidence.jsonl`)

<a id="повтор-на-рабочей-версии-с-operationstore-037"></a>

### 用 OperationStore 重复工作版本 037

在单独的可支配PostgreSQL中，18.6 工作进程读取一个带有空的SOCKS地址的配置文件。 同样的4修订任务保留了`queued`，SQL期刊有0 Claim的通话。 接收机保留了1，摘要和一行历史序列。 有了注册地址，工作进程执行了1 Claim，并在本地代理失败后记录了`attention_required`。 在撤销延迟实验中，第一次拒绝确认当前信任发生在发布后的15秒内，第一次拒绝确认发布后的18秒内。 时间设定为测试夹具。

对于每个mTLS案件，参与者，客户端代码，代理计数器和服务器都被保存。 NeGNU SHUE配置文件还记录了校验时间，本地证书的时间和客户端的连接计数器。 [队列前后，R2 时间和观察](secureworkload-attempt-publication-2026-11-26.json)

<a id="сравнение-каталогов-tor"></a>

## Tor目录比较。

~~~sh
python3 -I -B scripts/security/tor_consensus_diff.py --demo
python3 -I -B scripts/security/tor_consensus_diff.py reference.consensus client.consensus --at 2025-01-01T12:15:00Z
~~~

在第二命令中，将名字替换为两个已验证在您的Tor客户端上的已解开的文件，以及实际观察时间。 第一本作为控制文件。 时间差`-3600`秒，意味着客户的拷贝在一小时前就有`valid-after`。 `0`代码允许不同的时期。 `1`代码表示文档类型和`valid-after`相同，但签名内容不同。 `2`代码表示不兼容类型或登录错误。 对于不同的类型，该工具会给出JSON，用于读取错误或解析 - stderr 中的一个消息。

`same_signed_content`是指要签名的文档部分的哈希值匹配。 `window_at_observation`每份按时间分别计算`--at`。 相同拷贝的两个字节的值在它们的期间为`fresh`到`fresh-until`，在新鲜度结束后为`valid_but_not_fresh`到`valid-until`，从到期日算起为`at_or_after_valid_until`。 在这两种情况下，0代码都意味着要进行比较。 `authority_signatures_verified=false`字段表示，对权威服务器的签名没有加密验证。 以上例子为合成。 [共识文档 Tor 格式](https://spec.torproject.org/dir-spec/consensus-formats.html)

<a id="достаточность-данных-для-оценки-sybil-и-eclipse"></a>

## 足够的数据来评价Sybil和Eclipse

超时描述了对具体响应的期望。 0GET表示服务器没有看到请求。 对保存的共识文档的匹配，可以描述两个文件的内容。 这些观察本身都没有证实P2P客户端的孤立性或同行的共同身份。

在这个剖面图中，NeGNU SHUE读取了一个固定的HTTPS服务。 现有的项目材料包括测量这一路线和测试环境运输指示。 比较P2P客户端的正常运行，一般网络故障，部分连接丢失，与工作**数据集**客户端的所有独立连接丢失。 没有关于进出境应用程序复合体、培训同行的隶属关系、收到的实际信息和独立控制节点的迹象的合并时间日记。 在所有四种情况中，结果仍然不确定。 独立小组在追回资产后提交第一次实际报告的时间无法确定。 [运输材料测试环境](wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.zh-CN.md)

当解析discv5日志时，一个NODES响应的部分被分组成一对“feast，查询标识符”。 已建立的记录 检测会话。 活动请求的错误可以传输到此对等方在行中等待的请求。 为了计算实际发送的请求，需要发送事件，为了评价独立通信，需要观察应用数据交换。 [工作表 discv5](https://github.com/ethereum/devp2p/blob/master/discv5/discv5-wire.md) · [discv5 查询处理器](https://github.com/sigp/discv5/blob/master/src/handler/mod.rs)

<a id="сканирование-исходников-зависимостей-и-манифестов"></a>

## 扫描源、依赖和表征

新的地方 测试环境 GitOps 和 Retain 锁定在 Linux/amd64 kube-apiserver 和 kubectl 1.37.3，etcd 3.7.4 健康检查，CLI Argo CD 3.6.4。 装配容器在安装前由SHA-256验证。 11月实验的原始协议表明这些发射的实际版本。 [工具的准备](../conformance/gitopshealth/prepare-tool.sh) · [现金和测试环境小组](../conformance/gitopshealth/README.zh-CN.md)

比较官员时 `govulncheck -mode=binary` 二进制为 快照 Go DB 从 24 十一月(半天) 2026，etcd条目减少自 40 改为：4，kube-apiserver来源于 29 改为：20，以及 kubectl来源于 19 改为：10。 CLI的Argo CD两个版本的录音都与3相同。 这四种乐器的组合从不同的Go ID的44下降到23。 `GO-2026-6114`已经从etcd中消失。 kube-apiserver 1.37.3为`go.etcd.io/etcd/client/pkg/v3@v3.7.0`图书馆保存了`GO-2026-6107`。 适用于工作组群要求与其听众的实际形象和配置具有约束力。 [GO-2026-6114](https://pkg.go.dev/vuln/GO-2026-6114) · [GO-2026-6107](https://pkg.go.dev/vuln/GO-2026-6107)

~~~sh
python3 -I -B scripts/security/scan_local.py all --plan
python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01
~~~

代替`all`，可以选择`go`，`rust`或`k8s`。 对于每次发射，请在`tmp/`或外部检出下输入新的目录。 `--plan`打印命令和缺失的房舍。 包装器使用已经安装的工具。 更新Go和RustSec数据库并获取Kubescape政策可能需要网络。 对于孤立的测试环境，提前准备附属物和基地，并记下日期。

| 简介 | 发生什么了？ | 档案。 |
|---|---|---|
| `go` | `cmd`，`internal`和`conformance`下各模块中的`govulncheck ./...`在根部和`govulncheck -test ./...`。 `vendor`和`testdata`目录不包括在内。 地方报告和定期报告使用共同的单元清单。 每一次发射都给出`GOWORK=off`。 | `go-root.txt`和模块报告，包括两个SecureWorkload小组 |
| `rust` | `cargo audit --file <путь-к-Cargo.lock> --json` 用于`scripts/security/testdata/spki-lab/` | `rust.json` |
| `k8s` | `kubectl kustomize` 收集了 Argo CD 的设置，并配有 `argocd-cm`，2 个状态排练包和 一对 Retain。 Kubescape从`k8s/`验证它们和自控站，并配有本地的`nsa`配置图。 | `manifest-inputs.json`，`manifests/` 的确切输入，建立日志和源 `kubescape.json` |

对于Go，使用从`go.mod`和`govulncheck@v1.9.0`的版本，固定到[CI](../.github/workflows/ci.yml)。 Rust需要货物，一个货物审计子命令和[锁定文件 测试环境](../scripts/security/testdata/spki-lab/Cargo.lock)。 Kubescape在报表中获得一条清晰的路径，一个空的kubeconfig和它自己的缓存目录。 [govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck) · [货物审计](https://github.com/rustsec/rustsec/tree/main/cargo-audit) · [Kubescape CLI](https://github.com/kubescape/kubescape/blob/master/docs/cli-reference.md)

离线运行时，请指定三个已准备的目录。 `--go-db`接收了无包装的Go基座与`index/db.json`。 `--rust-db`接收出账RustSec并发送`--no-fetch`。 `--kubescape-artifacts`接受`kubescape download artifacts`团队编制的政策目录。 相同的路径可以通过`APRIME_GO_VULN_DB`，`APRIME_RUSTSEC_DB`，以及`APRIME_KUBESCAPE_ARTIFACTS`设置，运行通常的`all`指令。 在准备依赖缓存时，请同时指定`GOPROXY=off`和`CARGO_NET_OFFLINE=true`。 保存Go数据库更新时间，Git RustSec修订时间以及所使用的Kubescape配置文件的校验和。

`summary.json`保存命令，工作目录，扫描仪代码和日志名称。 `complete=true`表示包装器已经处理过所有目标。 当所有目标具有`REPORTED`状态时，包装器返回`0`。 `1`代码对应`FINDINGS`，用于在Kubescape或`NONZERO`报告中的违反，其非零Go/Rust结果带有适当的报告。 `2`代码在`NOT_RUN`或`ERROR`中优先。 如果Kubescape宣言的集合被错过。 误差也被认为是资源缺口，计数器的差异以及原JSON结果中与组合`argocd-cm`，两个DeploymentRetain或其基数NetworkPolicy的缺位。 [核实地方宣言](https://kubescape.io/docs/scanning/)

Retain套件设定了CPU和内存的界限，基本政策在`test-ns`中选择两个提示。 要访问API和数据库，请从复制配置中添加两个名称政策。 离线核查确认所收集对象中的选择器、地址和端口。 对目标组群的网络可用性和资源限制的充分性进行了检查。 [Retain的政策和参数](../k8s/argocd/retain-pair/README.zh-CN.md#входы-целевого-стенда)

<a id="удаление-secureworkload-при-разрешённой-работе"></a>

## 在核准工作期间拆除SecureWorkload

测试环境将状态出版商对工作进程的响应比一个UID映射，而本地的Kubernetes API则在DELETE之后持有对象。 出版商不再录制状态。 工作进程设法在PostgreSQL 037明显关闭前创造了第一次尝试。 关闭后，与新ID的重播和请求被拒绝。 在数据库中观察到的影响仍然是`not_checked`。 [团队、作用和标准](../conformance/releaseadmission/README.zh-CN.md#удаление-cr-при-открытом-допуске) · [计量](secureworkload-retain-2026-11-26.json)

Retain测试有两组事件可供使用。 当对标记的准入被关闭时，PostgreSQL拒绝了它的固定。 当标记结束后关闭时，操作保留了`indeterminate`和一个`unused`。 在两次实验中，服务器审计都登记了三个GET目标Deployment，具有404状态，零请求更改部署。 [日刊小组和状态](../conformance/releaseadmission/README.zh-CN.md#закрытие-допуска-до-и-после-маркера) · [参考测量](secureworkload-dispatch-2026-11-26.json)

在另外的经历中，读者收到了5张200对预创Deployment的GET的回复，包括CR消失后，以及CR与新UID出现后。 所有五个答案都包含一个UID Deployment和一个规格。 在POST之后，服务器审计只有读数。 这些测量是指带有etcd和零复制品的私人kube-apiserver。 [方法和局限性](../conformance/gitopshealth/README.zh-CN.md#сохранение-существующего-deployment-при-удалении-cr) · [参考测量](secureworkload-existing-deployment-2026-11-26.json)

<a id="если-разрешение-исполнителю-уже-выдано"></a>

### 如果已经获得授权

在`--stage authorized`实验中，数据库中首次出现带有`unused`事件标记。 之后 COMMIT 公职 `consume_dispatch_use`，单独的读数显示秒 `use_authorized` 带有特定条目的条目 `invocation_id`。 在同一证书下重复收到`PGA01`。 当`deletionTimestamp`出现时，Go适配器仍在读取相同的ID。 准入明确关闭后，第二个过程在步骤`Recheck`中收到错误。 SQL – 等待结束交易完成的客户端收到`23514`。 [经验议定书](../conformance/releaseadmission/README.zh-CN.md#удаление-после-выдачи-разрешения-в-postgresql) · [日记和识别资料](secureworkload-authorized-2026-11-26.json)

在API中，命名空间测试中记录了4个GET部署。 一个呼叫另一个名称收到403，三个呼叫目标名称收到404。 此时，网络联系预算已经考虑到一个单位，结果领域仍然是`not_checked`。 该简介衡量许可证发放后停止行动的状况。 [对客户和运输进行组件检查](../conformance/executor/runtime_test.go)

<a id="отмена-между-tls-и-записью-http"></a>

### TLS 和 HTTP 记录之间的取消

承包商安装了与私人kube-apiserver的mTLS连接。 PostgreSQL已经确认使用许可证。 在运输等待清关检查时，测试环境在一次行动中明确取消了清关，并将清关保留在控制室。 一名读者在GET上承认了特定名称，在两次操作前后检查了条件。 [每个观察员的团队和档案](../conformance/releaseadmission/README.zh-CN.md#отмена-после-установки-tls-исполнителем)

| 脚本和等待 | 表演者的PostgreSQL课 | 客户和API | 结果 |
|---|---|---|---|
| 收录截止HTTP录制。 创造必须停止。 | 在确认取消后，最后读取的请求收到`23514`。 使用事件已经幸存下来。 | 客户端以代码1结束。 API 0 POST 和 GET 404 前后分别。 | 拒绝确认 |
| 清关完毕 完全是一个创造。 | 最新的读物使`use_authorized`和ID重新回到了这一挑战。 | 顾客收到了一张201 审计发现一个POST。 名称读取器得到了200，由Deployment创建的UID。 | 创建已确认 |
| 从同一个回执重复。 预期拒绝 | 没有新的使用事件。 | 顾客还了`command already used or absent` 新增POST为0。 | 重复拒绝 |

这里，Deployment有零行。 证实在私人API中创建了设施。 需要其他的观察来推断开始Pod，工作控制器对DELETE的反应，或者在最后读完后取消。 [时间、识别符和哈希值期刊](secureworkload-inflight-2026-11-26.json)

<a id="закрывает-ли-контроллер-статуса-допуск-после-delete"></a>

### 状态控制器是否在 DELETE 后关闭了承认

在当地数据库中，已经有一个经批准的操作，一个密封的计划和在`proposed`州的尝试。 测试环境将这项业务交给了出版商快照。 `secureworkload.Register`工作人员在单独的进程中推出，命名为CR访问。 首个GET和`/status`中成功的PUT证实控制器在工作，并看到了所期望的操作。 在这个简介中，出版商拥有Kubernetes的资质和地位来源。 在PostgreSQL中取消的权利具有单独的作用。 [重复命令](../conformance/releaseadmission/README.zh-CN.md#реакция-контроллера-на-удаление-cr)

| 场景 | 判定条件 | 意 见 |
|---|---|---|
| 接受情况 | 出版商出版该业务。 | API保留了`Accepted`与ID的操作和尝试。 UID和1的代号与DB绑定号同时发生。 |
| 带操作控制器的DELETE | 在测量窗口中关闭操作 | API型机车在先决条件下夺取了DELETE型机车，然后将相同的UID型机车与`deletionTimestamp`型机车一起归还给控制器。 在接下来的两秒内连续的PostgreSQL读数中，操作仍为`active`，没有收尾记录。 |
| 与 终结器 重开 | 新启动的进程检查当前状态 | 第二流程打开了自己的WATCH，并读取了同一可撤回的修订。 在第二个窗口外，行动仍然开放。 |
| 计量后明确取消 | 独立向开发银行提出的请求必须关闭 | mTLS - 会话`fixture_legacy`为同一计划触发了取消功能。 次读看到`cancelled`和角色的名字。 |

在首轮中，每2，061在GET运行过程后进行7次读取，而2，062在GET重启过程后进行7次读取，显示开放录取。 第二次运行时，每2，069和2共读6个，015随读。 两次运行中均严格准备状态检查返回1。

随着DELETE的出现，当地API的1.37.0带回了2的一代，用UID的保存和规格。 `observedGeneration=1`被保留了地位。 调节还使用先决条件DELETE和后来的两个GET的准确`resourceVersion`。 数据为本剖面图中状态控制器的特征，观测时间有限。 下文介绍单独一个生命周期处理器的随后经验。 [时间间隔、 UID 和每次运行的结果](secureworkload-watched-retain-2026-11-26.json)

<a id="закрытие-допуска-при-удалении-secureworkload"></a>

## 取消对SecureWorkload的准入

26 11月 2026 2 运行 独立 PostgreSQL 18.6，kube-apiserver 1.37.0 和 etcd 3.7.0 从 DELETE 测试了本地路径，以关闭准入。 测试环境运行了一个状态发布器，一个独立的`aprime-secureworkload-retain`命令，以及带有先决条件的UID和resourceVersion的删除。 每个进程都涉及相同的CR。 Kubernetes的读者拥有`get/list/watch`一个名字的权利。 其独立的SQL LOGIN被绑在一个单一的计划上。 工作集装箱使用`none`网络。 [配置和团队](../conformance/releaseadmission/README.zh-CN.md#автоматическое-закрытие-допуска-retain)

| 场景 | 预期结果 | 登记了什么？ | 结果 |
|---|---|---|---|
| 活动CR | 最多至DELETE 清除打开 | 出版社录制了`Accepted`。 读者收到活跃的UID。 PostgreSQL 显示 `active`，0 版本，空关闭 | 都过去了 |
| 移除 | 已通过的UID的运营结束 | API带回了UID的阅读器与`deletionTimestamp`和2的一代。 在数据库中出现了回执 `fixture_retain`，其resourceVersion相同。 从GET响应到关闭时间，9，920和9，326 ms通过。 | 在两个运行中严格检查 0 |
| 重新开始和平行重播 | 保存第一张唱片及其作者身份 | 第二个过程再次读取了 UID。 他的Studout和4个平行的SQL响应在每次运行中都包含`already_closed`。 1操作版本，DB中一个回执 | 都过去了 |
| 其他计划、储存或设施 | BD 拒绝请求 | 异形计划与存储给SQLSTATE 42501。 另一个UID，API组，一个较小的一代和缺失的去除标记给出了23514。 DELETE 之前的一次阅读显示开放准入 | 六张支票都通过了 |
| 仅发布者状态，然后手动取消 | 最初的结案保留了提交人。 | 两个窗口共进行了7次`active`读数。 从`fixture_legacy`取消后，打出的SQL呼叫返回了`closed_elsewhere`，原作者和时间。 表中的回执处理器 038 - 0 | 0 观测收藏，1 严格期望准备状态 |

在两次最终的发射中，从API服务器的DELETE注册到主数据库第一次关闭记录的间隔是13，140和13，091 ms。 两个小时都在同一个Linux主机上工作。 这些是两次具体发射的测量结果。 对于数字9，920和9的起点，326 ms，则取GET过程的结束Retain。 11个腐败的唱片控制拷贝每份都用2代码在每次运行中拒绝。 [UID，时间，角色，代码和SHA-256主文件](secureworkload-lifecycle-retain-2026-11-26.json)

终结器测试保持了CR可供重播的GET。 如果CR已消失，处理器会在404中完成读取。 以下经验显示，终结器产品的所有者及其退出条件经核实后为单独注册的UID。 在这些实验中，Attempt保留了`proposed/not_committed`。 HTTP的调度，Pod的操作，prune Argo CD和Kubernetes的垃圾收集超出了测量范围。 [发送HTTP的经验](#отмена-между-tls-и-записью-http)

<a id="воспроизводимость"></a>

## 可复制性

~~~sh
python3 -I -B scripts/security/test_security_tools.py
~~~

测试运行观察者与局部过程，并在两个固定时间比较合成共识文档。 假的可执行文件用于检查扫描包。 他们确认选择目标，处理退出代码和记录报告。 项目调查结果的来源是自己安装的扫描仪的报告。

[w1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L1
[w2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L2
[w3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L3
[w4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L4
[c1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L5
[c2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L6
[c3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L7
[c4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L8
[a1]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L9
[a2]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L10
[a3]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L11
[a4]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L12
[a5]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L13
[a6]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L14
[b5]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L19
[b6]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L20
[fresh]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L21
[expired]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L22
[demo]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L23
[oldlab]: ../scripts/security/testdata/spki-lab/reference-output.jsonl#L24

<a id="финализатор-secureworkload"></a>

## 终结器 SecureWorkload

27 11月 2026 莫斯科时间简介检查 Linux上的`aprime-secureworkload-retain/v2`。 每条线都是用单行的 Kubernetes API 1.37.0，etcd 3.7.0 和 PostgreSQL 18.6。 客户端与本地服务有两条mTLS连接，并拥有不同的资质。 组装使用Go 1.26.11。 以下PATCH计数器是指Retain过程。 每次经验中，来自验证用户的两次单独的干线运行都从外地所有权政策中获得422。 [UID、UTC和SHA-256时间表](secureworkload-finalizer-2026-11-27.json)

| 场景 | 预期结果 | Kubernetes API事件 | 关于初级OBD的意见 | 结果 |
|---|---|---|---|---|
| v1，保留前删除 | 重写递解通行证 | 已命名为GET 200，DELETE，GET 404。 0 进程产生的PATCH记录 | 删除 `active` 前后，回执 关闭操作缺失 | 复制的原始缺陷 |
| v2，唯一的终结器 | 安全完成Retain，然后确认CR失踪 | 3型电力机车 GET型电力机车 200型电力机车 1型电力机车 GET型电力机车 404型电力机车 2型电力机车 PATCH型电力机车成功通车。 首先安装，然后移除自己的密钥。 | `pinned → releasing → released`，`cancelled`行动。 从DELETE开始到数据库中的确认32，806 mss | 传之。 |
| v2，三个进程停止 | 在 PATCH 边界和数据库记录中恢复 | 4不同PID，21，GET，200，1成功加入，5响应403，右方取消PATCH，1成功退出。 独立的终结器幸存下来。 | 在添加 `pinning` 后保存，在删除密钥 - `releasing` 后保存。 第四个过程得到了`released`的确认。 第一次关闭的时间和作者 连续三次快照相同 | 传之。 |
| v2，UID 在发射前消失 | 关闭实际缺勤的初始计划 | 2 GET 404, 0 PATCH | `not_found`，然后是`released`的原因 | 传之。 |
| v2，一个名字，另一个UID | 保护新设施 | 2 GET 200 带回了新的 UID，0 PATCH | 原计划`other_uid`，然后`released` | 传之。 |
| v2，装运标记 | 拒绝在密钥安装前保留，并将CR保存在结果未确定上 | 3型电力机车 GET型电力机车 200型电力机车 1型电力机车 PATCH型电力机车 加装，0型电力机车退出。 在 DELETE 返回其密钥后 GET | 签名涵盖了`deploymentTemplate`的确切字节。 在`pinned`之前，预备队收到`23514`，安装了密钥后，预备队和标记通过。 `executing/may_have_been_sent`，`indeterminate`，和`blocked`仍然保留。 | 传之。 |
| v2，连接上一个操作 | 即使你尝试了零新计划，仍要按住 CR | 3型电力机车 GET型电力机车 200型电力机车 1型电力机车 PATCH型电力机车 加装式电力机车 0型电力机车牵引式电力机车 | 同一资源仍然有约束力 `active` 与上一个 UUID。 目前计划已结束，第`blocked`阶段 | 传之。 |

在每次经历中，Deployment独立读者两次获得404，API杂志在Deployment中录制了0条目。 对于装订案，已事先准备了PostgreSQL上一次行动的历史。 它的测试夹具 回执大约为签名验证，是对现有数据库限制的一种输入。 这一经验衡量了Retain对这种记录的反应。 在六次v2mTLS发射中，每次发射中，一个与另一个存储，计划或API组的呼叫都得到了SQLSTATE42501，一个注册的UID的替换被给予了23514。 审计师还发现记录的控制副本有31的改变。 [脚本和播放命令](../conformance/releaseadmission/README.zh-CN.md#финализатор-retain-v2)

数据库决定单独撤回最多为PATCH的交易。 控制器将PATCH应用到其新鲜的GET的UID和resourceVersion条件中。 在服务器响应后，它再次读取对象。 当最后一个终结器被移除时，Kubernetes可以在PATCH的响应中返回之前的resourceVersion。 在这种情况下，对删除的确认是以下GET 404。 在持有他人钥匙的实验中，确认是 GET 成员名单 UID 与 其他组件的终结器 存储。 [算法和权威](../sql/operationstore/README.zh-CN.md#039-финализатор-для-зарегистрированного-uid)

在这个系列中，每次运行覆盖一个注册的UID和一个计划。 两本复制品的行为，独立的发售后观察，以及对装订结束的反应，在接下来的本地系列中进行测试。

<a id="две-реплики-retain"></a>

## 两份Retain复制件

两个Retain v2进程与一个UID和一个计划一起在本地的Kubernetes API 1.37.0，etcd 3.7.0和PostgreSQL 18.6上合作。 API审计通过客户端证书区分流程。 对于DB来说，两个复制品都有一个注册登录。 业务状况在主数据库中进行了测量。 设施创建时安装了其他组件的终结器 `fixture.example.test/independent`。

| 属性 | 设想和标准 | 意 见 |
|---|---|---|
| 处理的可用性 | 第一批复制品正常停运后，其余的必须完成计划处理。 | 在第二次复制时，主数据库记录了关闭情况。 到了第一部复制品回归时，阶段已经是`released`。 |
| 国家的廉政 | 预计在数据库中不会有一个以上的关闭。 必须维持其他组件的终结器。 | 在`pair`和`failover`的实验中，每个实验中，都发现了一个闭合线和一个回执 Retain，用于计划。 Kubernetes用其他组件的终结器返回了之前的UID。 |
| 恢复 | 重新启动的进程必须确认保存的解决方案。 | 在两种情景中，新过程读取同一个对象，并向`released`报告。 重启前后的操作版本为`1`。 |

结果与经核实的发射有关。 它们证实，在观察到的正常停机复制品中，计划可以得到处理。 应用程序的可用性和回收时间的上限需要单独的测量。 [标识符、 UTC 时间和日记校验和](secureworkload-retain-recovery-2026-11-27.json)

<a id="время-закрытия-плана-и-возврата-реплики"></a>

### 是时候结束计划，把线路还回去了

27 11月，有5个保存的运行被重新分解，使用不同的UID和计划。 上面出版的系列有两部，另外三部在筹备期间幸存下来。 在每次运行中，主数据库包含一个关闭记录和一个回执，返回的复制件读取一个与UID和其他组件的终结器相同的对象。 运行中的所有参与者都使用了当地一个Linux主机的时钟。

| 驱逐的条件 | 运行。 | DELETE号接收器 – 以 MS 的 DB 记录关闭 | DELETE `released`在数据库中标记，MS | 复制发射 → 首次完成GET最终对象，MS | 复制发射 `recovered` 控制测量，MS |
|---|---:|---:|---:|---:|---:|
| 两条线都行。 | 3 | 12,6–19,1 | 28,2–43,5 | 213,9–220,4 | 340,9–434,0 |
| 一线正常停运。 | 2 | 12,9–15,3 | 29,0–34,1 | 213,7–217,3 | 363,5–379,5 |

该表显示四舍五入至0，1ms的最小和最大观测值。 在减去之前，时间通过丢弃一个较小的分数而缩短为整个微秒。 Kubernetes审计中的`requestReceivedTimestamp` DELETE查询标记被取为开始处理。 在PostgreSQL中，`requested_at`字段和Retain的`released_at`状态字符串在内部交易中填充。 在两次运行中，从第一个过程的注册完成到`requested_at`通过18，2和21，3 ms。 此间隔包括DELETE收到前的时间。

测试环境在进程开始前立即标志着发射。 GET的结尾是API审计中针对最终UID和对象版本的`ResponseComplete`事件。 在这5个运行中，`released`过程记录包含了解和识别符。 随后在主数据库上对`recovered`进行控制测量，对其生产时间给出了上限。 这一测量之前的时间包括等待测试环境。 为了评估应用程序故障时间，节点损失和有保障的数据恢复时间是不够的。 [每个运行的UTC 参考标记和间隔](secureworkload-retain-times-2026-11-27.json) · [重新计算日记](../conformance/releaseadmission/testdata/retain-times-2026-11-27.zip)

<a id="когда-вернувшаяся-реплика-сообщила-released"></a>

### 当返回的行报告`released`时

在4条新的本地运行中，测试环境通过220获得首条全线`released`，773通过223，在发射返回的复制品后获得329 ms。 在后续的初等数据库测试读取前，104，091 – 187，140 ms。 每一次运行都呈现出一个新的UID SecureWorkload和一个新的计划。 在两次`pair`运行中，两款复制品在清除过程中都有效，两次`failover`的处理由剩余的复制品完成。

| 场景 | 从发射到完成GET，MS | 从发射到`released`，MS | 从获得`released`到测量OBD，毫秒 | 关闭线 / 回执 Retain |
|---|---:|---:|---:|---:|
| `pair-1` | 214,011 | 223,062 | 187,140 | 1 / 1 |
| `failover-1` | 213,413 | 222,591 | 137,753 | 1 / 1 |
| `pair-2` | 212,100 | 220,773 | 104,091 | 1 / 1 |
| `failover-2` | 214,646 | 223,329 | 109,230 | 1 / 1 |

Kubernetes审计记录完成GET名称。 观察者stdout则注意第一线的接收时间与该线的翻译，比较PID，计划，运行和SHA-256线。 在主数据库中，每个计划测量一个关闭线和一个存储的回执。 在复制品被归还后，操作版本仍然与`1`相等。 API带回了相同的UID，与终结器的`fixture.example.test/independent`。 所有标记都来自同一个系统时钟，微秒存储在报表中。 为了评估应用程序的可用性以及群组中的恢复时限，数据是不够的。 [UTC、UID 和计划标识](secureworkload-retain-stdout-2026-11-27.json) · [来源日记](../conformance/releaseadmission/testdata/retain-stdout-2026-11-27.zip)

SHA-256 Magazine Archives – `0e3608cfd645e2763fd83ce61aa053e26287e3b6672a27c3428189869fc264cc` (英语)。

<a id="соединения-retain-с-postgresql"></a>

### Retain 连接到 PostgreSQL

27 11月 2026 连续4次本地运行 PostgreSQL 18.6 → kube-apiserver 1.37.0。 每支队伍都包括两个专职的`watch`小组，一个设施和一个计划。 在`failover`中，第一个复制品停止，直到该天体被移除。 在计划结束后，该计划被重启。 这两个过程都使用了单一的DB登录。 Kubernetes的独立审计计数使用了每个过程的证书和寿命。 [条件和团队](../conformance/releaseadmission/README.zh-CN.md#соединения-retain-с-postgresql)

| 一场逃亡 A run。 | 会话 mTLS | SQL 执行/增加柜台功能 | 解决方案在 stdout 中 | OBD 窗口中的会话 | p50/p95届会的筹备工作，MS | 执行SQL p50/p95，毫秒 |
|---|---:|---:|---:|---:|---:|---:|
| `pair-a` | 8 | 8 / 8 | 7 | 2,623 | 5,916 / 7,154 | 7,864 / 19,862 |
| `pair-b` | 8 | 8 / 8 | 7 | 2,784 | 3,674 / 4,505 | 4,111 / 10,014 |
| `failover-a` | 6 | 6 / 6 | 6 | 2,161 | 3,806 / 4,441 | 4,052 / 8,703 |
| `failover-b` | 6 | 6 / 6 | 6 | 2,121 | 3,693 / 4,136 | 3,738 / 8,980 |

在所记录的所有28会话中，服务器执行了一个终结器呼叫每个会场。 在每次运行中，PostgreSQL记录了1次接近和1次回执 Retain，而Kubernetes则将原来的UID与另一个组件的终结器返回。 重启后，首条`released`全线通过221，571 – 223，138 ms。 当整场会话从日记副本中删除时，与`pg_stat_user_functions`的比较显示，即使stdout中的决定足够多，还是有遗漏。

准备的服务器度量标准涵盖从接受连接到第一个请求的后端准备的间隔。 频率从数据库标签之间的窗口计算，并包括测试环境预期值。 由于样本的大小，每个运行的p95和p99等于其最大值。 标准调和，队列深度，PostgreSQL饱和度和载荷下的应用程序可用性保持不变。 SHA-256档案为`f6e0baf50c8eb7e4d5bee760f78b35b7b87035f596ea295b7d2164c8d05419e1`。 [初步意见存档](../conformance/releaseadmission/testdata/retain-sessions-2026-11-27.zip) · [PostgreSQL计量标准的定义](https://www.postgresql.org/docs/18/runtime-config-logging.html#GUC-LOG-CONNECTIONS)

<a id="очередь-retain-и-общая-база"></a>

### Retain 队列和共同基础

27 11月 2026在Linux/amd64上连续进行了四次Docker体验，分别是Go 1.26.11，控制器运行时间0.25.3，kube-apiserver 1.37.0，etcd 3.7.0和PostgreSQL 18.6。 每一次运行都收到了自己的API和DB。 在运行中，所有复制品都解决了相同的API和DB。 每个UID和计划，都有两个Retain过程。 每个过程都观察到一个名称，并处理过该对象的队列。 测试组装调用v2剖面图的`watch`标准输入，并在停止后，从过程度量衡登记册中存储观测的总量和数量。 [客户端的测量点](../cmd/aprime-secureworkload-retain/queue_envtest_test.go)

| 一场逃亡 A run。 | 对象/进程 | 通过对说明的修订 | 查询选择 / SQL 执行 | 平均在准备线上，MS。 | 和解平均数(MS) | 函数平均值 PostgreSQL，ms | 关闭 / 回执 / 保存 其他组件的终结器 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `one-a` | 1 / 2 | 8 | 12 / 12 | 36,584 | 12,484 | 4,860 | 1 / 1 / 1 |
| `one-b` | 1 / 2 | 8 | 12 / 12 | 37,213 | 14,748 | 5,579 | 1 / 1 / 1 |
| `two-a` | 2 / 4 | 16 | 40 / 40 | 22,252 | 12,295 | 4,836 | 2 / 2 / 2 |
| `two-b` | 2 / 4 | 16 | 40 / 40 | 22,218 | 12,010 | 4,677 | 2 / 2 / 2 |

**客户端。** 队列时间从密钥准备好处理之时算起，直到被移除为止。 调和时间包括处理者的呼叫。 对于两个平均值中的每个，所有复制品的续作时间总和除以相应的观测次数。 窗口包括启动，注释更改，删除和处理以停止。 对单一密钥的更改可以合并。 在包含两个对象的系列中，说明在它们之间交替。 对这些平均值的比较并不能确定等待时间对对象数的依赖性。

**PostgreSQL.** 对于每个计划，初始状态为零闭塞的`active`和回执，最终状态为`cancelled`，其阶段为`released`，一个接近，一个回执。 服务器录制的104完成了执行功能终结器。 在每个窗口中，执行行数与`pg_stat_user_functions.calls`的独立递增数相吻合。 函数时间由`total_time`的增量计算。 连接，TLS和SQL的准备都在这个范围之外。 stdout客户端注册了92解决方案。 [参照表的核查](../conformance/releaseadmission/retain_queue_evidence.py)

**Kubernetes API.** 对于在DELETE返回终结器之前的每个命名为GET的UID，是注释和`generation=1`的最后一个值。 在`released`解决了两个复制品后，最终的GET还原了原来的UID和规格，`deletionTimestamp`，`generation=2`和唯一的终结器 `fixture.example.test/independent`。 在第一次试运行中，测试环境错误地要求`generation=1`在DELETE之后。 该表包括四个新的运行，在DELETE两侧有观测。 [假想和读点API](../internal/aprime/adapters/secureworkload/retain_queue_envtest_test.go)

数据不足以估计带宽限制，峰值队列深度，连接池大小或目标集群上应用程序的可用性。 重新计算公布的事件、标识符和每份复制品的直方图数额。 SHA-256档案为`3d83fcb944f78af5b2e33fb0890f62526e3e5d7a7132ff509cc2a58c8a8242c7`。 [参考测量](../conformance/releaseadmission/testdata/retain-queues-2026-11-27.zip) · [本地 测试环境 命令](../conformance/releaseadmission/README.zh-CN.md#нагрузка-на-несколько-объектов-retain)

<a id="прикладные-get-во-время-восстановления-retain"></a>

### Retain回收过程中的应用程序 GET

当地经验 4 12月，一个客户端在接收DELETE之前单手发送了3个GET的HTTP - 服务，在DELETE之间注册了UID，首先是回执 `released`的回话，然后是收到这个回执后。 客户端需要HTTP 200，这是先人所知的机体，一秒内完成。 服务处理器独立记录了查询标识符和结果。 时间邮票在单个Linux内核上获得。

| 监测 | GET 成功时间在/ 期间/ 之后 | 回收期间对第二个GET的观察 |
|---|---|---|
| `healthy` | 3/3 · 3/3 · 3/3 | 客户收到了预期尸体。 |
| `one-503` | 3/3 · 2/3 · 3/3 | 双方录制HTTP503。 |
| `one-wrong-body` | 3/3 · 2/3 · 3/3 | 双方录制HTTP200。 由此产生的身体的指纹与给定的身体不同。 |
| `one-timeout` | 3/3 · 2/3 · 3/3 | 处理者带走了GET，看到了取消。 客户已经注册了超时。 |

接下来的GET也去了同一个地址。 从客户端日志副本中删除一行，使得相应的窗口成功率不确定。 这些结果在一次性测试环境中测试计数方法。 装载下部署的应用程序的可用性需要自己的流量和日志。 [测量命令和格式](../conformance/releaseadmission/README.zh-CN.md#запросы-приложения-во-время-восстановления) · [四个运行日志](../conformance/releaseadmission/testdata/retain-application-2026-12-04.zip)

<a id="восстановление-с-привязкой-и-наблюдение-witness"></a>

### Witness的退休和观察

| 场景 | 监控来源 | 计量结果 |
|---|---|---|
| 另一行动的现有约束力 | 主要数据库，Retain和GET审计 | 在`active`，Retain持有此天体。 将这个装订改为`retired`后，他搬到了`released`，并保留了其他组件的终结器。 该变更作为测试环境 `postgres`会话中的`pipeline_owner`表的拥有者。 |
| API接受了录音 | 执行者，单独登记的Witness和审查程序 | 一个POST收到一个`201`。 Witness进行了一次GET，得到`200`响应。 UID和Deployment版本对应了POST的响应。 签名验证通过，实地评估 – `fields_match`，实例状态 – `unbound`。 |
| API 拒绝录制 | 相同的参与者和命名路线 | 唯一的POST收到`403`号。 Witness进行了一次GET，得到`404`响应。 签名验证通过，评价 - `currently_absent`。 |

在Witness实验中，最初的Deployment在模板中有零要求的复制品。 保存的API响应的字节，Witness密钥，查询标识符，观察区和绑定在原计划上被检查。 在两次实验中，对影响历史的评估仍然为`unknown`，操作——`indeterminate`，终结器 Retain和第二所有者幸存下来。 从结果中可以确定该物体在GET时的存在和内容。 外部约束所有人的授权、对Pod企图和执行历史的最后决定仍然不属于这些范畴。 [复制命令](../conformance/releaseadmission/README.zh-CN.md#проверки-восстановления-retain)
