# 本地 mTLS 与 SPKI 固定实验室

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../../../README.zh-CN.md) · [模块目录](../../../../docs/wiki/modules.zh-CN.md)

驱动选择客户端和服务器，在保留名称和 CA 时更换服务器密钥，并收集代理和 HTTPS 观测。NeGNU SHUE客户端还会记录固定密钥不符。

使用相同的测试服务、名称和 CA。`enrolled` 与 `other_key_control` 均应收到一个 GET。`other_key` 保持其他条件，仅改变固定密钥匹配关系。`no_reader` 不提供读取凭据。后两例均应有零 GET、零 HTTP 字节。逐例记录已接受的 TCP、已解析的 CONNECT 和客户端失败原因。即使选择NeGNU SHUE配置，`no_reader` 也使用 curl。

**如何解读结果**

即使 TCP 已接受且 SOCKS CONNECT 已完成，GET 仍可为零。须逐例核对实际计数、客户端和拒绝原因。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [run.py · main](run.py#L542)

检查或样例 · [aprime_client.go](aprime_client.go)

[术语定义](../../../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此模式需要 Linux、Python、curl 和 OpenSSL。请逐条读取所用客户端、退出码和服务器 GET 计数。

```sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
```

<a id="record"></a>

<a id="локальная-проверка-mtls-и-spki"></a>

## 当地mTLS和SPKI核查

在`other_key`体验中，NeGNU SHUE驱动程序在`client_trace.server_pin_refusals`中记录了固定的公钥客户端的验证呼叫。 完全需要一次SPKI失败才能成功。 没有这个诊断的快照客户端可以以空的HTTP显示`Fetch`失败，并获得`missing_server_pin_refusal`。 Curl 报告90 代码的固定错误。 两台服务器都通过一流的解密字节计算出完整的GET，包括单张TLS记录中的两个头。

从NeGNU SHUE根，运行两个剖面图中的一个。

~~~sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
~~~

第一个剖面图使用Python服务器和卷曲。 其二是NeGNU SHUE客户端和Rust服务器。 在这两个配置图中，`no_reader`在没有证书的情况下运行卷曲，而`tls_version_control`则以有效的证书运行卷曲，而TLS 1.2则针对TLS 1.3服务器运行。 又有两张NeGNU SHUE体验测试未来，并通过标准`PodFeedConfig.Open`测试过期的本地证书。 `--server`和`--aprime`可以分别设置。

对于第一个剖面图，您需要Python 3.9 +，OpenSSL 3和卷曲与TLS 1.2和1.3，SOCKS5和SPKI的校验。 第二条，您还需要Go，兼容根的`go.mod`，货物，生锈和系统头的OpenSSL。 货物使用`build --locked`。 为离线建设，提前准备`Cargo.lock`的附属物。 系统OpenSSL可以通过pkg配置或`OPENSSL_INCLUDE_DIR`和`OPENSSL_LIB_DIR`指定。 Go驱动程序在所选模块内临时编译，并带有`-mod=readonly`。

单次发射的所有试验都使用一个SOCKS端口到`127.0.0.1`，一个目的地地址到`feed.fixture.test:443`，和一个路径。 代理拆解CONNECT，并将收到的套接字传送到本地的TLS服务器。 在JSON中，代理地址URL在SPKI服务器上被固定和配置。 A和B证书为一个名字签发了共同的CA。 带Pin A的客户端接受A并拒绝B。 当一个客户端切换到Pin B时，同一服务器B接收一个GET。 在阳性对照中，客户端检查整个响应体。

每行JSON表示客户端，服务器，台阶，客户端代码，完成SOCKS CONNECT，接收TCP连接和HTTP服务器读取。 `tls_reason`字段包含了服务器在握手时收到的失败原因。 `no_reader`需要`client_certificate_missing`，而`tls_version_control`则需要`protocol_version`。 另一个或未知的原因甚至以0HTTP字节给出`unexpected_tls_reason`。 如果至少有一次经历偏离预期，测试环境返回1。 在NeGNU SHUE模式中，Go追踪覆盖了`Open`和`Fetch`网络呼叫。 在卷曲模式下，`client_trace`字段等于`null`。 [初审时的计数器、排队和重复](../../../../docs/security-local.zh-CN.md) · [添加原因 TLS 之前的历史记录](reference-output.jsonl)
