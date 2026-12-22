# 一般目录出版商和 I2P feed

<details>
<summary>其他语言</summary>

[Русский](PUBLICATION.md) · [English](PUBLICATION.en.md) · **简体中文**

</details>

<a id="общий-каталог-publisher-и-i2p-feed"></a>

在目标I2P路由器的控制主机上，放置一次性的出版商和HTTPS-feed。 出版商使用范围为mTLS的功能访问相同的OperationStore，从中继读取已完成的工作。 该剖面图是针对已有的私有途径到此数据库而设计的。 填入每个进程可用的数字终点，并验证OperationStore和SnapshotID的身份。 饲料监听`127.0.0.1:8444`。 同一主机上的[i2pd 服务器隧道](../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf)会导出饲料。 Kubernetes API在`127.0.0.1:8443`上保持其隧道。

[编写配置文件](publication-compose.yaml) · [信封模板](publication.env.example) · [出版商](publish-until.json.example) · [种子](feed.json.example)

| 作用 | 挂载点 | 进入。 |
| --- | --- | --- |
| 出版商 | `/state` | 一般出版目录，RW |
| 种子 | `/state` | 同一出版物目录，RO |
| 出版商 | `/publisher` | 自己的配置，root，baseline/delegation，mTLS 到数据库，RO |
| 种子 | `/feed` | 自有配置和TLS服务器，RO |

这两个过程都与一个无特权的UID/GID目录所有者合作。 文件适配器验证`0700`对目录的拥有者和权利，以及`0600`对`lock`和`head.json`的权利。 编曲会挂载整个目录。 将一个单一的`head.json`文件合并，在被替换后会保留旧的inode。 饲喂权仅限于只读绑定。 私人目录只挂载到相关进程。

<a id="подготовка-каталога"></a>

## 编制目录

对于新流，使用经核实的原`outcome_attestation`注册中操作员准备的公制`head.json`的精确字节。 它是一个包含`State`，`Anchor`和Base64 `Envelope`的全公开捆绑，并带有原始的签名状态。 初始捆绑组装的例子见[测试夹具出版物](../../../../conformance/podtruststate/check.py)。 SnapshotID与配置和原地板同时检查。 在恢复时，在打开投递前检查已经保存的头部和初始注册。

完成绝对路径`PUBLICATION_DIR`和`ENROLLED_HEAD`。 下一个块在进程开始前从所有者的UID执行到**新设**目录。 母目录应该已经存在。 如果目录已经编制，请检查并保存其内容。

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

在`publication.env`中，指定与此目录等值的`APRIME_I2P_PUBLICATION`，并设置真实的私密路径，UID/GID和图像标记。 在出版商目录中准备`publish-until.json`，并配有OperationStore注册和访问证书。 对于`feed.json`和`follow.json`，请使用下面的填充。 工作运行时，出版商、 信息发布、 中继和运行后使用一个真实的SnapshotID。

<a id="сверка-туннеля-и-tls-пинов"></a>

## 隧道和TLS - 平板对账

在目标路由器上，连接`aprime-i2p-outcome-feed`路段作为单独的服务器隧道。 确保你有你自己的`aprime-i2p-feed-destination.dat`。 Kubernetes API使用`aprime-lab-destination.dat` i2pd将TCP流传到`127.0.0.1:8444`，mTLS以`aprime-trust-state-serve`结尾。 逻辑端口HTTPS - 种子配置中的权威 - `443`。

从每个实际的i2pd身份中，导出公共目标到一个带有完整舟形I2P Base64的单行文件。 请检查access-date=中的日期值 (帮助) 路由器运营商的隧道路段密钥连接出口。 `.dat`和TLS私人密钥文件与这些出口和核查材料分开储存。 从目标种子中传来它的名称`.b32.i2p`，它必须是准确的DNS SAN服务器证书，`feed.json`中的`ServerName`和`follow.json`中的`Fetch.Feed.I2P.TLS.ServerName`。

安装的Python和OpenSSL的3用于生成和调节。 `FEED_DESTINATION`和`WORKLOAD_DESTINATION`指饲料和Kubernetes的公共出口。 在`FEED_PUBLIC_TLS`和`READER_PUBLIC_TLS`中，将公证书和CA置于`/feed`的相关文件名下。 默认情况下，这是`server.pem`，在feed侧设有CA读取器，而`reader.pem`则在运行-next侧设有CA服务器。 如果与模板不同，则通过`--tunnel`和`--workload-tunnel`通过实际的i2pd配置。

<a id="заполнение-feedjson-и-followjson"></a>

### 填充feed.json和follow.json

`FEED_BASE`表示一个`feed.json.example`或准备的饲料模式。 在`FOLLOW_BASE`中，从`outcome_attestation`注册中预设`Fetch.Consumer`的独立配置，数字的`Fetch.Feed.I2P.SAMAddress`，以及TLS路径。 `OUTPUT_DIR`是现有培训目录的一个新子目录。

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_BASE" --follow "$FOLLOW_BASE" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS" \
  --output-dir "$OUTPUT_DIR"
~~~

团队向新目录`feed.json`和`follow.json`写作。 它填充目的地，TLS - 名称，既包括SPKI - pin，DER - 阅读器的摘要，摘要文件的CA和摘要路线的SAM。 饲料中的`StreamID`从`Fetch.Consumer.Verification.Trust.Outcome.State.SnapshotID`到`FOLLOW_BASE`。 Floor，检查点 和 Trust Root 设置从同一注册中保存。 检查mTLS链和准确的SAN服务器。 团队阅读公共文件，并保存模板中设置的私钥路径。

在0返回代码后使用来自准备目录的文件。 该命令保护源文件和现有的目录不被覆盖。 要准备新配对，请指定新的`OUTPUT_DIR`。

<a id="проверка-перед-запуском"></a>

### 发射前检查

`FEED_CONFIG`和`FOLLOW_CONFIG`表示生成的对或手动准备的配置。 离线调节可以在转移到目标路由器和实验室之前再次进行。 在目标主机上，将`feed.json`放在服务器TLS文件旁边的`APRIME_I2P_FEED`目录中。 在Lab中，指向`follow.json` = `APRIME_CONSUMER_CONFIG`的路，并检查每个角色的UID的读取权限。

~~~sh
python3 -I -B conformance/i2pacceptance/check-feed-tunnel.py \
  --feed "$FEED_CONFIG" --follow "$FOLLOW_CONFIG" \
  --feed-destination "$FEED_DESTINATION" --workload-destination "$WORKLOAD_DESTINATION" \
  --feed-tls-dir "$FEED_PUBLIC_TLS" --reader-tls-dir "$READER_PUBLIC_TLS"
~~~

校验检查不同的目的地，既包括TLS链条，`run-next`中的Pin服务器SPKI，以及feed中的Pin读取器SPKI。 也比较了 DER 改为：摘要 读取方证书，摘要 字节数 CA 改为：`run-next`，摘要 会 议 日 程 和 议 程 SAM 路线和 SnapshotID。 如果没有匹配，则返回代码为非零。 出口与私人`.dat`的联系由经营者确认。 将隧道下载到i2pd，并通过直播网络请求，具有`NOT RUN`状态。

<a id="будущий-запуск"></a>

## 未来发射

使用来自同一审计的两个本地图像。 现有构建中的可选的`publication`组只选择这些图像。

~~~sh
scripts/docker-delivery/build-images.sh "$CACHED_GO_IMAGE" "$GO_MODULE_CACHE" "$IMAGE_TAG" publication
~~~

在目标主机上，`PUBLICATION_ENV`表示一个填充的内存。 通常的`up`只饲养饲料。 出版商被包含在`publish`配置中，并被明确叫做确认的发箱修订。 在撤销发布前检查您的准备状态

~~~sh
profile=scripts/docker-delivery/profiles/i2p/publication-compose.yaml
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" up -d --no-build --pull never feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" logs --no-color feed
docker compose --env-file "$PUBLICATION_ENV" -f "$profile" run --rm --no-deps publisher \
  run /publisher/publish-until.json "$EVENT_REVISION"
~~~

出版商通过一个临时文件在同一文件系统中安装`head.json`，fsync，重命名和fsync目录。 已经打开的读取接收了旧的整字节，一个新的发现得到全新的版本。 当同一事件重复发生时，会比较准确的字节，并保存原始时间。 中继只允许出版商完成报告。 窗口从原事件的`IssuedAt`计算为例外的`NotAfter = IssuedAt + 30s`。 Feed可以在截止日期后读取历史文件。 `run-next` 和 接收 在写 floor/checkpoint. 之前拒绝过期的 pin

离线测试的模型没有引擎编译，在打开的读取器下替换，在窗口端签名，在过期边界上精确重复和失败。 生成的配对在确认将`run-next`交付至[离线](../../../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.zh-CN.md#офлайн-проверка-перед-запуском)之前，通过本地的SAM和mTLS验证标准Go编码。 Docker图像组装和直播的I2P运行具有`NOT RUN`的地位。
