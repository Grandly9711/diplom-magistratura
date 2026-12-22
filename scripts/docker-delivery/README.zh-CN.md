# 本地调度器和读取器容器

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

调度器与工作进程分别获取配置和明确的端点。前者安排传输任务，后者处理登记的数据流与接收方。

源端和接收方检查点应分别登记。调度器读取指定发布流，工作进程使用接收方用途和凭据。恢复时应核对实例标识、源版本及持久化回执。仅有已构建镜像或 Docker 网络，无法证明撤销已被接收。

**如何解读结果**

此 Linux Compose 配置使用主机网络。启动前应核对端点、角色划分和每份证书的权限。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [compose.yaml](compose.yaml)

检查或样例 · [build-images.sh](build-images.sh)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

测试经调度器代码载入项目附带的 Tor 和 I2P 配置，验证路由参数。线上传输效果需另行观测。

```sh
go test -count=1 -v -run '^Test(I2P|Tor)ScheduleProfile$' ./internal/aprime/bootstrap/deliverydispatch
```

<a id="record"></a>

<a id="расписание-доставки-v2-в-docker-compose"></a>

## 交付时间表v2至Docker Compose

通过[交货指令 v2](../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md) 应用迁移并注册一个流和接收器。 剖面图为Linux Docker设计，配有 Compose。 两种容器都使用主机联网连接到明确规定的地址。 与OperationStore的连接，地板和种子使用已有的mTLS设置。

[本地工作线路](WORK-LOCAL.zh-CN.md)载有登记、发射和核查的现成顺序。

<a id="сборка"></a>

### 大会

传送本地的Go - 图像，准备了 Go - 模块和标记的缓存目录。 集合命令随网络禁用而进入Docker。 最终图像包含一个调度器和一个相应的工作进程。

~~~sh
scripts/docker-delivery/build-images.sh \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  "$PWD/tmp/security-tools/modcache" local
~~~

必要时，设置`APRIME_GO_CACHE`，并设置已有的构建缓存路径。 剧本创建了`aprime-v2-delivery-relay:<tag>`和`aprime-v2-delivery-consumer:<tag>`。

<a id="конфигурация-пары"></a>

### 夫妇配置

为每个目的地和收件人创建单独的嵌入文件。 以下是Docker主机上的字段和绝对路径示例。

~~~dotenv
APRIME_DELIVERY_TAG=local
APRIME_DELIVERY_PURPOSE=outcome_attestation
APRIME_DELIVERY_UID=1000
APRIME_DELIVERY_GID=1000
APRIME_RELAY_INTERVAL=2s
APRIME_RUN_NEXT_INTERVAL=2s
APRIME_RELAY_CONFIG=/srv/aprime/outcome/relay.json
APRIME_RELAY_SOURCE_TLS=/srv/aprime/outcome/relay-source-tls
APRIME_RELAY_FLOOR_TLS=/srv/aprime/outcome/relay-queue-tls
APRIME_CONSUMER_CONFIG=/srv/aprime/outcome/follow.json
APRIME_CONSUMER_FLOOR_TLS=/srv/aprime/outcome/consumer-floor-tls
APRIME_CONSUMER_FEED_TLS=/srv/aprime/outcome/consumer-feed-tls
APRIME_CONSUMER_PUBLIC=/srv/aprime/outcome/public
APRIME_CONSUMER_CHECKPOINT=/srv/aprime/outcome/checkpoint
~~~

向无法访问其配置和密钥的无特权用户指定 UID/GID。 消费者必须拥有自己的检查点目录，并有权写作。 TLS目录中包含证书，客户端密钥和对应连接的CA。 在JSON配置中，使用容器内部的路径。

| 容器 | 路经。 |
|---|---|
| 中继 | `/config.json`，`/source`为OperationStore阅读器，`/queue`为地板排队器。 |
| 使用方 | `/config.json`，`/floor-client`为地板的工作进程，`/feed`为mTLS饲料，`/public`为公共根和可信赖的投入，`/checkpoint`为本地的检查点 |

编译需要已有的文件和目录。 在所有装置中，只有消费者有权记录在`/checkpoint`上。 对于Witness，使用`APRIME_DELIVERY_PURPOSE=observation_witness`及其自己的配置。

<a id="пара-для-i2p-lab"></a>

### I2P 实验室的夫妇

在目标主机上准备[一般出版目录和只读饲料](profiles/i2p/PUBLICATION.zh-CN.md)。

`outcome_attestation`流量的模板位于[profiles/i2p](profiles/i2p)。 它们包含合成注册和针头。 对于I2P实验室内Docker主机的未来运行，将`delivery.env.example`，`relay.json.example`和`follow.json.example`复制到自己的目录中，如`/srv/aprime/i2p-outcome`，删除`.example`后缀。

1. 在`relay.json`中，设定真实的`Scope`，`Source`和`Floor`为记录流。 在`follow.json`中，将整个`Fetch.Consumer`替换为这个注册的完全独立的`aprime-pod-outcome-current/v2`配置。 以继电器比较`ServiceID`，`IncarnationID`，`CheckpointID`，`EnrollmentID`和`SnapshotID`。 使用操作层和检查点。 对于PostgreSQL，请指定Docker主机实验室提供的地址。 中继读作OperationStore，并将任务作为单独的LOGIN放在地板上。 消费者在地板上使用他们的LOGIN。
2. 把JSON中的路径带到上面的上升点。 在`Fetch.Feed.I2P`中，指定SAM和读者路径mTLS。 `Fetch.Feed.Profile`仍然是`i2p_destination_tls`。 从准备的`follow.json`，公共目的地和TLS证书 [创建一对种子和运行下个配置](profiles/i2p/PUBLICATION.zh-CN.md#заполнение-feedjson-и-followjson)。 对于DB和SAM，使用I2P实验室网络隔离。
3. 在env中，指定真实路径，UID/GID并标记从修订版中收集的本地图像，并使用I2P feed。 项目名称为`aprime-i2p-outcome-delivery`。 两种服务在每次命令发布后立即运行，然后通过`2s`。 示例中`8s`的读取预算仅限于原30 - 第二出版窗口。

从项目根部对实例的离线验证由安装的Python，Go和Compose进行。 编译只构建一个配置模型，缺少Docker引擎套接字。

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
go test -mod=readonly -buildvcs=false -run '^TestI2PScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

要检查缓存模块，请使用`GOPROXY=off`，`GOSUMDB=off`，`GOTOOLCHAIN=local`并准备`GOMODCACHE`。 与I2P的节目时刻表直播仍为`NOT RUN`。

<a id="пара-для-tor-lab"></a>

### Tor 实验室的夫妇

在目标HTTPS节点，准备[一般目录出版商和 Tor feed](profiles/tor/PUBLICATION.zh-CN.md)。

对于`outcome_attestation`流，使用[Tor 模式](profiles/tor)，总`compose.yaml`。 复制`delivery.env.example`，`relay.json.example`和`follow.json.example`到Tor实验室内部的Docker主机，例如`/srv/aprime/tor-outcome`中，去除`.example`后缀。 例子使用合成针和注册，项目名称为`aprime-tor-outcome-delivery`，图像标记为`tor-lab`。

1. 填写注册流的`relay.json`。 在`follow.json`中，将所有`Fetch.Consumer`替换为独立的消费配置。 以继电器比较`ServiceID`，`IncarnationID`，`CheckpointID`，`EnrollmentID`和`SnapshotID`。 使用当前地板和相应的检查点文件。 指定三个单独的PostgreSQL LOGIN s读取确认的出版物，设置任务，完成任务。 连接到数据库的连接到一个私有的 Lab 环中明确指定的地址 mTLS。
2. 离开`Fetch.Feed.Profile=tor_exit_tls`，填写[标点Tor feed](../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md#доставка-снимка-доверия-v2-через-tor)。 在模板中，`Tor.SOCKSAddress`表示一个专用的Whonix-Gateway `10.152.152.10:9153`收听器。 对于这个适配器，听众必须接受SOCKS5 `NO AUTHENTICATION REQUIRED`，并且只能从Tor实验室获得。 当您改变您的来源或SOCKS地址时，请计数`RouteDigest`。 在`/feed` 的目录中另放一个读取器 ID。 中继不接收此目录。 主机网络使用Tor Lab网络隔离在[测试环境 组合键](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.zh-CN.md)中描述。
3. 设置真实路径，UID/GID 和本地图像标记。 两种服务都立即启动，并在前一种发布后通过`2s`启动下一场通话。 例子中的`8s`等待预算仅限于30签名的事件窗口。 对于启动，日志查看和停止命令，请使用此env文件以及从中获取的项目名称。

从项目根的离线执行静态渲染和JSON兼容性检查，与继电器和`run-next`的启动器。

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -run '^TestTorScheduleProfile$' \
  ./internal/aprime/bootstrap/deliverydispatch
~~~

Go需要准备的`GOMODCACHE`。 运行于Tor的直播时间表具有`NOT RUN`的状态。

<a id="запуск-и-остановка"></a>

### 开始和停止

从项目的根部，运行两种服务，为这对子独有的Compose项目名称。 使用相同的env文件查看日志并停止。

~~~sh
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery \
  up -d --no-build --pull never
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery logs --tail 100
docker compose --env-file /srv/aprime/outcome/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-outcome-delivery down
~~~

每项服务立即开始，并在工作进程发布后算出其间隔。 间隔时间由`1s`，默认为`2s`。 同一服务范围内的发射是连续进行的。 工作进程配置中的`Policy`字段仍然限制等待，而签名的事件窗口仍然是30秒。 在选择间隔和预算时，请考虑此窗口的时间。

在日记`schedule-started`中注意到发射，`schedule-exited`包含输出代码工作进程。 空队列，拒绝或失去响应可以给出一个非零码。 接下来的呼唤开始用现有的主张和重复规则进行新的解读。 当Docker停止时，调度器会将TERM传输给活动工作进程，等待它出来。 Docker将`restart: unless-stopped`应用到规划者身上。
