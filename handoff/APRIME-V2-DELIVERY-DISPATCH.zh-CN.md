# v2 确认公布后自动交付

<details>
<summary>其他语言</summary>

[Русский](APRIME-V2-DELIVERY-DISPATCH.md) · [English](APRIME-V2-DELIVERY-DISPATCH.en.md) · **简体中文**

</details>

<a id="автоматическая-доставка-v2-после-подтверждённой-публикации"></a>

应用 [031](../sql/operationstore/031_pod_trust_state_dispatch.sql) 之后 [030](../sql/operationstore/030_pod_trust_state_jobs.sql) 输入 OperationStore 和 [004](../sql/checkpointfloor/004_v2_delivery_dispatch.sql) 之后 [003](../sql/checkpointfloor/003_v2_delivery_jobs.sql) 在一个独立的楼层。 配置 [出版物v2](../conformance/truststatejob/README.zh-CN.md) 和 [交付](../conformance/deliveryjob/README.zh-CN.md) 与 原 快照 的 ID。

<a id="полномочия"></a>

## 全权证书

OperationStore的拥有者指定一个单独的mTLS LOGIN客户端来读取已经注册的任务流的确认出版物。

~~~sql
GRANT pipeline_pod_trust_state_relay_reader TO relay_reader;
INSERT INTO pipeline_admission.pod_trust_state_relay_readers (snapshot_id, login, role_oid)
SELECT :'snapshot_id', rolname, oid FROM pg_roles WHERE rolname = 'relay_reader';
~~~

楼层业主为已经注册的检查点，注册，化身和用途的制作再分配一个LOGIN。 消费者使用现有的LOGIN与`aprime_floor_delivery_worker`和`aprime_floor_writer`。

~~~sql
GRANT aprime_floor_delivery_enqueuer TO relay_enqueuer;
INSERT INTO floor_core.delivery_enqueuers
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose, login, role_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose', rolname, oid
FROM pg_roles WHERE rolname = 'relay_enqueuer';
~~~

中继只收到两个专用证书和一个连接配置。 消费者可以进入独立楼层，HTTPS-feed，公共根部及其当地检查点。 出版商将它的OperationStore证书和私家根分开存储。 由地板修复所创造的化身需要单独的流量记录和LOGIN/OID.。

<a id="запуск"></a>

## 运行

[配置文件 Docker Compose](../scripts/docker-delivery/README.zh-CN.md)可供定期发射。

监理人员在发布前可以并行运行中继和消费。 每个流和接收器使用自己的配置。

~~~sh
aprime-pod-trust-state-delivery-relay RELAY_CONFIG
aprime-pod-trust-state-delivery-job run-next FOLLOW_CONFIG outcome_attestation
~~~

对于Witness，传输`observation_witness`及其流量配置。 在中继配置中，指定以下有确切名称的字段。

| 字段 | 谓曰。 |
|---|---|
| `Version` | `aprime-pod-trust-state-delivery-relay/v2` |
| `Scope` | `ServiceID`, `IncarnationID`, `CheckpointID`, `EnrollmentID`, `Purpose`, `SnapshotID` |
| `Source`, `Floor` | 1 `Address`(IP)，`Port`，`Name`(BD)，`User`和`TLS`配有`CAFile`，`CertificateFile`，`KeyFile`，`ServerName`和`LeafSPKIDigest`。 |
| `Policy` | `MaxAttempts` (1 – 16)，`DelayMilliseconds` (1 – 5000)，`MaxElapsedMilliseconds` (1 – 30000)，`AttemptMilliseconds` (1 – 15000(在总预算范围内)。 |

`run-next`使用了现有的`aprime-pod-trust-state-follow/v2`配置。 它的`Policy`设置了等待的队列和现有的信封接收限制。 工艺有时间限制，在一次生产或交付后完成，并由主管按时间表运行。 每个事件不需要审计编号和手动INSERT。

<a id="подтверждение-и-отказ"></a>

## 肯定和拒绝

- 中继读取经确认的COMMIT读取后，即可读取当前未锁定的修订版。 所接受的出版物的摘要必须与完成的报告中的摘要重合。 在预算或SQL错误的情况下，等待终止。 未确认或过期的出版物给出了阅读的空结果。
- Enqueue保留了原针，包括30窗口。 平行的相同制作还原了一个记录。 相互矛盾的针被偏转了。 失去对COMMIT的响应会终止当前继电器，没有结果。 接下来的运行可以验证原始窗口内准确的重复。
- `run-next`等待最终任务，选择直播`queued`，并确认单项索赔。 消费者在写出地板和本地检查点前，先验证有效签名，源根，摘要和签名的元数据。 声称、接受或报告错误即完成发射。 使用`status`和提供的[只读 回收](../conformance/deliveryjob/README.zh-CN.md)进行调节。
- 不同数据库中都出现源读和序。 源头可以在它们之间移动。 如果饲料已经发布另一修订版，消费者将拒绝其说明的针头。 制作和交付报告作为行政记录。 目前CI的解决方案给出了单独的结果验证符。

<a id="доставка-снимка-доверия-v2-через-i2p"></a>

## 通过I2P向v2交付快照信任

对于I2P结果，登记`outcome_attestation`的常规v2流。 在基线和v2权限中，使用来自合格执行方目标的`Scope.EndpointDigest`和Witness。 出版商在相同范围内的撤销标识。 `relay`使用这个`SnapshotID`，并排出精确的修订版，快照签名的摘要和原始窗口。 对于中继，现有两个独立的mTLS数据库连接。

要通过SAM接收种子，请在`run-next`配置中指定`Fetch.Feed`中的以下字段。 同一套接受一次性v2获取。

| 字段 | 谓曰。 |
| --- | --- |
| `Profile` | `i2p_destination_tls` |
| `I2P.SAMAddress` | 固定数字 IP 和 SAM 端口 |
| `I2P.Destination` | I2P Base64 中全公开目标种子 |
| `I2P.RouteDigest` | 目标**种子**的[摘要 SAM/TLS路线](../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md#транспорт-i2p_destination_tls) |
| `I2P.CADigest`, `I2P.CredentialDigest` | SHA-256 精确字节的 CA 文件和 DER 种子客户端证书 |
| `I2P.TLS` | `CAFile`，`CertificateFile`，`KeyFile`，`ServerName`(计算名称饲料`.b32.i2p`)，`LeafSPKIDigest` |

放下笔直的球场 `Address`，`Port` 和 `TLS` 内部 `Fetch.Feed`。 种子客户端证书与执行器和Witness 分别签发。 在HTTPS-feed配置中使用`AuthorityPort = 443`。 `Address`和`Port`定义了实际的隧道监听器，如`127.0.0.1:8444`。 `ServerName`与TLS饲料同名。 `StreamID`和mTLS的固定阅读器对应的是最初的消费者注册。

在读取队列前，`run-next`检查数字地址和直接剖面端口或选定运输的固定路线。 对于I2P，检查范围包括该路线的SAM地址，目的地，名称为TLS和摘要。 声明后，客户端在打开配置文件时，并在每次尝试时首次连接到SAM之前，下载密钥并检查被转移的读取方证书链的时间。 然后它打开SAM STREAM到完整的目标种子，检查TLS 1.3，并读取快照的确切路径。 SAM/TLS 错误或别人的路径会导致失败而不切换到直接连接。 摘要的饲料路线保护收据。 V2结果捕捉到**工作量**路线的剖面和摘要。 签署的信托范围保证了同样的摘要工作量。 消费者在撰写独立楼层和本地检查点之前确认签名，源流和范围。 成功交付报告与快照信任有关。 对于CI，将结果信封单独转入当前验证器。

离线测试了回路和链发布器上的SAM/TLS → 中继 → `run-next`，并配有合成键，数据库模型和文件检查点。 已签名的路由更改被拒绝，直至下限提前。 与PostgreSQL，KMS和`i2pd`的直播运行具有`NOT RUN`的地位。

<a id="доставка-снимка-доверия-v2-через-tor"></a>

## 通过Tor向v2交付快照信任

使用 [Tor 实验室的 Docker Compose 配置](../scripts/docker-delivery/README.zh-CN.md#пара-для-tor-lab) 为您的日程安排。

对于`run-next`和可支配的v2获取，在`Fetch.Feed` `Profile: tor_exit_tls`和嵌入对象`Tor`中指定。

| 字段 | 谓曰。 |
| --- | --- |
| `Tor.Endpoint` | 精确的HTTPS源饲料，如`https://feed.example.test`。 如果需要443以外的端口，则使用 DNS 名称和明确端口。 |
| `Tor.SOCKSAddress` | IP 数字端口和专用的SOCKS5 听器 |
| `Tor.RouteDigest` | 来自UTF-8字符串的SHA-256 `"aprime/tor-exit-route/v1\n" + Endpoint + "\n" + SOCKSAddress` |
| `Tor.CADigest`, `Tor.CredentialDigest` | SHA-256 精确字节的 CA 文件与 DER 工作表 读取方证书 |
| `Tor.TLS` | `CAFile`，`CertificateFile`，`KeyFile`，`ServerName`饲料和`LeafSPKIDigest`等。 |

摘要以`sha256:<hex>`格式设定。 使用单独的mTLS - 读取方证书饲料与`clientAuth`。 在`Fetch.Feed`中，省略`Address`，`Port`，`TLS`和`I2P`。 在HTTPS feed上，从来源指定公共名称和`AuthorityPort`，听众的地址和端口由实际的地形指定。 `StreamID`与消费者注册相同。 摘要型Tor型支线在已签结果和快照信托中与摘要型Kubernetes型支线分开固定。

在从队列中接下任务之前，处理器会检查HTTPS的种子地址，TLS服务器的名称，这个路线的SOCKS和摘要的数字地址。 路由错误将任务留在队列中。 接受任务后，读者下载证书并检查其有效性。 它在每次连接SOCKS之前重复这个测试，包括它试图再次交付时。 然后将确切的饲料名称发送到SOCKS5 CONNECT，并在同一个线程上检查TLS 1.3。 SOCKS或TLS的失败在没有直接连接的情况下完成尝试。 独立消费者应用了签名的快照披针任务，并修正了新的头层和检查点。

~~~sh
GOPROXY=off GOSUMDB=off go test -mod=readonly -race \
  -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
~~~

测试使用合成SOCKS进行回转，常规mTLS饲料，队列模型和地板以及文件检查点。 通过Tor的直播运行具有`NOT RUN`的地位。
