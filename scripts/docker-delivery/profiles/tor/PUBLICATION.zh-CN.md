# 一般目录出版商和 Tor feed

<details>
<summary>其他语言</summary>

[Русский](PUBLICATION.md) · [English](PUBLICATION.en.md) · **简体中文**

</details>

<a id="общий-каталог-publisher-и-tor-feed"></a>

将出版商和饲料放置在HTTPS - 控制Tor - 测试环境节点上。 出版商对同一OperationStore使用单独的mTLS LOGIN，从中继读取确认的出版物。 在发射前选择一条通往 DB 的私人路线。 feed服务于`Fetch.Feed.Tor.Endpoint`中指定的来自`run-next`的一个公共HTTPS来源。

[编曲](publication-compose.yaml) · [信封](publication.env.example) · [出版商](publish-until.json.example) · [种子](feed.json.example) · [从Tor实验室交付](follow.json.example)

| 作用 | 正在挂载 | 进入。 |
| --- | --- | --- |
| 出版商 | `/state` | 普通公共目录，RW |
| 种子 | `/state` | 相同的目录，RO |
| 出版商 | `/publisher` | 配置、根、基线、授权和mTLS到数据库、RO |
| 种子 | `/feed` | 配置、 mTLS 服务器和 CA 读取器，RO |

这两个过程都由无特权的UID/GID目录所有者操作。 文件适配器需要`0700`到目录，`0600`到`lock`和`head.json`。 在env中，指定三个单独的绝对目录，没有巢穴和共享链接。 在`/state`中，只放公共捆绑和锁。 Feed对整个目录有1个RO绑定。 它为每个读数打开`head.json`，并在安装出版商后看到一个新的inode。

<a id="подготовка-каталога"></a>

## 编制目录

对于新线程，取原记录头`outcome_attestation`的精确字节，包含`State`，`Anchor`和Base64 `Envelope`。 请检查access-date=中的日期值 (帮助) 已签名的基准，SnapshotID，范围，根和源 floor/checkpoint. 初始捆绑结构的一个示例见[测试夹具出版物](../../../../conformance/podtruststate/check.py)。 传输已有流量时，使用已保存的头和[恢复原职](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.zh-CN.md)。

从所有者的 UID 运行到一个新的目录。 `PUBLICATION_DIR`和`ENROLLED_HEAD`是绝对路径。 父目录已经存在。 有了已有的目录，`mkdir`会以错误完成准备。

~~~sh
(
  set -eu
  umask 077
  test -s "$ENROLLED_HEAD"
  mkdir -m 0700 -- "$PUBLICATION_DIR"
  install -m 0600 -- /dev/null "$PUBLICATION_DIR/lock"
  install -m 0600 -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/.head-seed"
  mv -T -- "$PUBLICATION_DIR/.head-seed" "$PUBLICATION_DIR/head.json"
  cmp -- "$ENROLLED_HEAD" "$PUBLICATION_DIR/head.json"
  sync -f "$PUBLICATION_DIR"
)
~~~

在完成的`publication.env`中，指定与本目录等值的`APRIME_TOR_PUBLICATION`。 从JSON模板，准备`publish-until.json`和`feed.json`。 将合成登记和针换为真针。 `StreamID`，出版商主播，中继，消费者使用1个SnapshotID。 feed在目标主机上听`127.0.0.1:8444`。 `AuthorityPort=443`和`ServerName`定义了公共的HTTPS权限。 在`TLS.ClientSPKIDigest`中保证SPKI分离的阅读叶，在`follow.json`中填写[标点Tor feed](../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md#доставка-снимка-доверия-v2-через-tor)。

<a id="tcp-проброс-и-сверка-пинов"></a>

## TCP - 线条滚动和匹配

[套装](aprime-tor-feed.socket)在专用IPv4和端口443上接收TCP。 [服务](aprime-tor-feed.service)向`127.0.0.1:8444`传输字节。 TLS 1.3和客户证书验证在feed中进行。 代理接收到一个套接字和回路地址，与动态UID合作，不接收TLS密钥。 Feed 可以看到一个回转代理地址。 Tor出口地址固定在443边境。

在443上使用单独的DNS种子名称和专用的IPv4收听器。 只留下此输入以获取可用信息。 如果外部的IPv4位于NAT后面，则将套接字链接到目标主机的相应地址。 以套接字副本取代实际地址，而不是`192.0.2.44`。 请检查date=中的日期值 (帮助) 与Kubernetes源头，有效的IPv6出版物不冲突，外部访问8444。

在发射前检查公开的TLS文件。 `FEED_PUBLIC_TLS`包含读者的服务器证书和CA。 `READER_PUBLIC_TLS`包含读取方证书和CA服务器。 文件名取自相应的JSON。 `WORKLOAD_ORIGIN`由独立保留的Kubernetes资格来定义。 校验只打开公共文件，并使用feed/run-next.标准下载器。

~~~sh
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go run -mod=readonly -buildvcs=false ./conformance/toracceptance \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --workload-origin "$WORKLOAD_ORIGIN" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

核查检查个人名称，端口443，回转后端和SnapshotID。 它用明确的CA，计时，EKU，精确的DNS SAN，两个SPKI -pin，摘要 DER读数，字节为CA和RouteDigest来检查链。 钥匙对在发射时由装船员检查。 在新的测试环境上检查实际的DNS和外部可用性。

<a id="запуск-после-переустановки"></a>

## 重新安装后发射

提前从同一版本中收集本地的`publisher`和`feed`图像。 `IMAGE_TAG`与`APRIME_TOR_PUBLICATION_TAG`相同。 `PUBLICATION_ENV`表示一个填充的内存。 只将种子提升到撤销测试中，并通过计划中的mTLS路线检查准确公布的头部。

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
profile=scripts/docker-delivery/profiles/tor/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" config
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
~~~

在目标Debian上，在检查地址后，用原名编写`UNIT_DIR`中的两个单位文件。 检查并在种子准备好后连接套接字。 停止是通过`systemctl disable --now aprime-tor-feed.socket`和`systemctl stop aprime-tor-feed.service`完成的。

~~~sh
systemd-analyze --recursive-errors=no verify \
  "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service"
sudo install -m 0644 -- "$UNIT_DIR/aprime-tor-feed.socket" "$UNIT_DIR/aprime-tor-feed.service" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now aprime-tor-feed.socket
~~~

在撤销测试后，使用原来的`Event.Revision`作为`EVENT_REVISION`。 出版商在此次修订上推出，必须有时间进入原窗口。 详细顺序为[假设情况Tor](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.zh-CN.md#4-отзыв-подтверждённая-публикация-и-доставка)。

~~~sh
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

出版商在同一目录中撰写临时文件，同步，重命名，同步目录。 描述符已经打开了，保留了整个旧头。 新的发现看到了一个全新的发现。 窗口与原事件的`IssuedAt`绑定，`NotAfter = IssuedAt + 30s`被排除在外。 文件级别上的确切重复会保存字节，inode和原创时间。 中继转接针 一个确认的报告。 feed可以在窗口过期后给出历史字节。 `run-next` 和接收 验证原标，包括写入 floor/checkpoint. 之前的时间

<a id="офлайн-проверка"></a>

## 离线检查

从根处运行，安装了Go，Python，编译和系统在Debian上，并有现成的模块缓存。 在没有引擎套接字的情况下进行检查。 测试通过套接字激活机制向现有的`systemd-socket-proxyd`传送一个临时回路套接字。

~~~sh
python3 -I -B conformance/deliveryschedule/check-config.py &&
systemd-analyze --recursive-errors=no verify \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.socket \
  scripts/docker-delivery/profiles/tor/aprime-tor-feed.service &&
APRIME_TOR_TEST_SOCKET_PROXY=/usr/lib/systemd/systemd-socket-proxyd \
GOPROXY=off GOSUMDB=off GOTOOLCHAIN=local \
  go test -mod=readonly -buildvcs=false -race -count=1 \
  -run '^(TestTorFeedPublicPins|TestTorPublicationProfile|TestPodPublicationSharedHeadAndWindow|TestTorOutcomePublicationRelayAndRunNext)$' \
  ./internal/aprime/bootstrap/deliverydispatch ./conformance/truststatepublish \
  ./conformance/toracceptance ./conformance/podobservation
~~~

检查使用普通的Go下载器，一个真实的签名和一个文件适配器。 读取测试通过重命名使描述符保持开放，在最后期限边界检查确切的重复和失败。 Tor测试在29秒中发布模型时钟，通过本地的SOCKS/mTLS阅读，并在通过前将时间带给`NotAfter`。 检查与其它SPKI服务器和读取器的正确mTLS对和故障。 预期交付失败，一个完成的GET和不变的floor/checkpoint.公共听器443，发射Docker和直播Tor具有`NOT RUN`状态。
