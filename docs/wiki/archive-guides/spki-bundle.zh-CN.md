# 服务器密钥固定实验室归档

<details>
<summary>其他语言</summary>

[Русский](spki-bundle.md) · [English](spki-bundle.en.md) · **简体中文**

</details>

[概览](../../../README.zh-CN.md) · [模块目录](../modules.zh-CN.md)

实验使用同一可信 CA 为同一名称签发的两份证书，仅改变服务器密钥；处理程序记录实际解密的 HTTP 字节。

**如何解读结果**

归档记录了早期 SOCKS 计数器。检查连接前拒绝请使用当前实验室，并读取客户端退出状态。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [run.py · main](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/run.py#L248)

检查或样例 · [aprime_client.go](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/aprime_client.go)

[术语定义](../entities.zh-CN.md#feed) · [流程](../workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../cryptography.zh-CN.md)

[原始资料](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/README.md)

<a id="record"></a>

<a id="локальный-тест-mtls-и-spki-для-a"></a>

## mTLS 和 SPKI 本地测试 A′

测试环境检查如果服务器从信任的CA中向正确的名称提交有效的证书，但使用不同的公钥，HTTP客户端是否会发送请求。 客户端响应和服务器侧解密的HTTP字节数单独检查。

<a id="контрольный-прогон"></a>

### 控制运行

Linux需要Python 3.9或以后，OpenSSL 3和卷曲，支持TLS 1.3，SOCKS5和SPKI验证。 解开归档，使用此 README 到目录并执行

~~~sh
python3 run.py
~~~

此模式使用来自标准Python库的卷曲和TLS测试服务器。 每条输出线都是JSON，其结果是一次经验。 0完成码意味着所有四个条件都得到满足。 reference-output.jsonl文件包含这样的运行结果。

| 经历 | 服务器证书 | 预期客户端的密钥 | 预期结果 |
|---|---|---|---|
| 注册人数 | A | A | 1个GET和控制机构反应 |
| other_key | B | A | 客户失败，0 字节HTTP |
| other_key_control | B | B | 一个GET。 这证实了B的性能。 |
| no_reader | A | A | 客户端没有读取方证书，服务器拒绝mTLS到HTTP |

<a id="клиент-a-и-сервер-на-rust"></a>

### Rust 上的 A′ 客户端和服务器

下一个命令运行同样的经验 一个来自A′的标准客户端。 您需要当前Rust和Cargo，pkg配置，OpenSSL头，以及Go 1.26或以后的d15004d3项目版本。 应在缓存中或通过配置的包登记册提供依赖。 将路径移动到已解开的 project with go.mod。

~~~sh
python3 run.py --server rust --aprime /path/to/diplom-magistr-main
~~~

参数是独立的。 一个`--server rust`使用一个Rust服务器和一个卷曲。 一个`--aprime /path/to/diplom-magistr-main`客户端使用一个A′客户端和一个Python服务器。 在A′模式中，前三段经历引用了`PodFeedConfig.Open`和`Client.Fetch` profile `tor_exit_tls`。 最近的经验总是由卷卷来完成，卷卷可能不会出示客户证书。 每行包含实际客户端和服务器的名称。

Rust剖面图在`Cargo.toml`旁边使用`Cargo.lock`。 如果您首次整合此套件，文件尚未可用，请在 测试环境 目录中运行 `cargo generate-lockfile`，并在更改中包含结果。 测试环境 将此文件复制到临时目录，并呼叫 `cargo build --locked`。 依赖性审计读取了相同的文件。

<a id="как-устроен-опыт"></a>

### 经验如何运作

* 证书和密钥在临时目录中新建。 OpenSSL 分别检查两个服务器证书的链条，目的和名称。 A和B有不同的密钥，与`feed.fixture.test`和一个CA同名。 指纹从DER代表SPKI计算。
* 所有四个连接都到一个自动选择的`127.0.0.1`端口。 SOCKS5模拟器只接受`feed.fixture.test`名称和443端口。 TLS 在同一套接字上开始。 外部DNS和公共网络Tor在路线上不可用。
* 在Rust模式中，接收的套接字进入了标准输入的过程。 TLS 1.3和读取方证书链核查由OpenSSL进行。 服务器观测被记录在标准输出的单独通道中。 `http_bytes`字段包含解密的查询字节数。 `gets`计数器在收到预期的GET头后进行扩建。 在任何其他要求下，经验都以错误告终。
* 对于首对A/A和B/A，地址，SPKI预期的路由，读者ID和查询路径没有变化。 在第三次实验中，一个针B被明确选择。 每一次经历都开启了新的连接。 A′有一个共同的断层码，Fetch，因此通过比较三个实验，原因被隔离。 卷曲代码90会被进一步检查SPKI不匹配。
* 要在提供的Go模块内组装驱动程序，临时创建一个单独的目录，退出时删除。 驱动源位于`aprime_client.go`，Rust服务器位于`src/main.rs`。 服务器的成功反应是合成JSON。 体验以读取HTTP结束，不影响队列，接受已签名的出版物，PostgreSQL或Kubernetes。

<a id="статус-проверки-при-подготовке"></a>

### A。准备中的核查情况

在所附的控制日志中，实际参与者为卷曲式和Python。 如果SPKI是不正确的，则卷曲以90代码结束，服务器读取HTTP的0字节。 有了SPKI，两个证书中每个都产生了成功的GET。 测试环境的灵敏度被单独测试：当一个负场景被故意替换成匹配的指纹时，服务器看到了GET，脚本以错误结束。 构建Rust并运行A′客户端需要单独运行在一台带有适当编译器的机器上。
