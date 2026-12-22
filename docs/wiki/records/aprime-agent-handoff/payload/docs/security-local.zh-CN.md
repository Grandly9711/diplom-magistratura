# A′的当地安全检查

<details>
<summary>其他语言</summary>

[Русский](security-local.ru.md) · [English](security-local.en.md) · **简体中文**

</details>

<a id="локальные-проверки-безопасности-a"></a>

选择要回答的问题的检查。 以下指令从根 A′ 执行。 Python 3.9 + 足够套装脚本，Python 3.12 + 需要定期校验寄存器。

| 问题 | 验证 | 何以观此故。 |
|---|---|---|
| HTTP 客户端是否用不同的密钥向服务器发送请求？ | 当地 测试环境 SOCKS5，TLS 1.3，mTLS 和 SPKI | `client`，`server`，`http_bytes`和`gets` 服务器侧对每种体验 |
| 我的节点当时看到什么版本的目录？ | 两个保存的共识文档 Tor的比较 | 文档类型，`valid-after`，观察时新鲜度和签名字节的散列 |
| Go的建筑是否包含受已知脆弱性影响的代码？ | 从对应的Go模块目录中的`govulncheck` | 原始报告中的脆弱性识别器、呼叫链和构建条件 |
| Rust - 测试环境的已知弱点是什么？ | `cargo audit`在他的`Cargo.lock`上 | 包装版本，RustSec记录和如果出版的更正版本 |
| 宣言中需要分析哪些设置？ | Kubescape，剖面图 `nsa`，目录 `k8s/` | 文件中数据不足的规则、特定资源和规则列表 |

<a id="идентификация-tls-сервера"></a>

## TLS 服务器的识别

~~~sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
~~~

您需要一个 OpenSSL 3 和一个卷曲 TLS 1.3，SOCKS5 和 SPKI 披针形。 证书正在重新创建中。 客户端在一个临时端口上连接到`127.0.0.1`。 在`enrolled`和`other_key_control`中，服务器每个接收一个GET。 在`other_key`中，它以同名的CA提出有效的证书，但用不同的密钥。 与预期失败的`http_bytes=0`和`gets=0`。 在没有客户端证书的情况下，`no_reader`体验检查服务器故障。

要用真实的发射。Go - 客户端。A′ 添加`--aprime .`。 对于Rust服务器，请添加`--server rust`。 这些参数可以合并。 您需要`go.mod`的Go、Cargo、Rust编译器、pkg配置和OpenSSL头条来进行相关的配置。 Rust大楼使用固定的`Cargo.lock`。 在组合A′ /Rust中，前三个请求由A′客户端执行，缺乏证书可以模拟卷曲。 [测试环境的细节](../../../../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/README.md)

<a id="отказ-локального-шлюза"></a>

### 本地网关失败

~~~sh
go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
~~~

这个来自寄存器的测试除其他外模拟了SOCKS网关故障。 它计算网关连接，直接连接和DNS事件。 从特定子测试的日志中，您可以检查尝试是否以预期的失败结束而不绕过路径。 估计服务恢复时间需要单独的测量。 [通过Tor的交付测试](../../../../../../conformance/podobservation/tor_delivery_test.go)

<a id="сравнение-каталогов-tor"></a>

## Tor目录比较。

~~~sh
python3 -I -B scripts/security/tor_consensus_diff.py --demo
python3 -I -B scripts/security/tor_consensus_diff.py reference.consensus client.consensus --at 2025-01-01T12:15:00Z
~~~

在第二命令中，将名字替换为两个已验证在您的Tor客户端上的已解开的文件，以及实际观察时间。 第一本作为控制文件。 时间差`-3600`秒，意味着客户的拷贝在一小时前就有`valid-after`。 `0`代码允许不同的时期。 `1`代码表示文档类型和`valid-after`相同，但签名内容不同。 `2`代码表示不兼容类型或登录错误。 对于不同的类型，该工具会给出JSON，用于读取错误或解析 - stderr 中的一个消息。

该工具与`ns`和`microdesc`文件一起工作，并离开`authority_signatures_verified=false`。 需要独立观察来确定客户是否被隔离，路线控制或延误的原因。 既不能说明一个时期的滞后情况，也不能说明两个拷贝的巧合，这种结论是站不住脚的。 [共识文档 Tor 格式](https://spec.torproject.org/dir-spec/consensus-formats.html)

<a id="сканирование-исходников-зависимостей-и-манифестов"></a>

## 扫描源、依赖和表征

~~~sh
python3 -I -B scripts/security/scan_local.py all --plan
python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01
~~~

代替`all`，可以选择`go`，`rust`或`k8s`。 对于每次发射，请在`tmp/`或外部检出下输入新的目录。 `--plan`打印命令和缺失的房舍。 包装器使用已经安装的工具。 更新Go和RustSec数据库并获取Kubescape政策可能需要网络。 对于孤立的测试环境，提前准备附属物和基地，并记下日期。

| 简介 | 发生什么了？ | 档案。 |
|---|---|---|
| `go` | 根部为`govulncheck ./...`，然后在每个`conformance/*/go.mod`中分别为`govulncheck -test ./...`。 这些团队的Go工作空间已禁用 | `go-root.txt` 和 `go-<модуль>.txt` 键 |
| `rust` | `cargo audit --file <путь-к-Cargo.lock> --json` 用于`scripts/security/testdata/spki-lab/` | `rust.json` |
| `k8s` | `kubescape scan framework nsa <путь-к-k8s> --keep-local --format json --output <файл>`为当地宣言。 表示清晰路径和空的 kubeconfig。 | `kubescape.json` |

对于`go`，安装工程的Go版本和当前`.github/workflows/ci.yml`中固定的`govulncheck`版本。 对于`rust`，您需要一个`cargo-audit`子命令的Cargo，以及您正在检查的建筑的锁文件。 `k8s`需要从表格中加挂旗帜的Kubescape CLI。 官方目录描述所选版本的设置和设置。 [govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck) · [货物审计](https://github.com/rustsec/rustsec/tree/main/cargo-audit) · [Kubescape CLI](https://github.com/kubescape/kubescape/blob/master/docs/cli-reference.md)

`summary.json` 保存命令，工作目录，完成代码和日志名称。 `complete=true` 表示包装器已经处理了所有选定的配置文件。 `REPORTED`需要一个0代码和一个非空报告，而语法也被检查为JSON。 `NONZERO` 保存扫描仪的源代码。 查看报告与Stderr，以区分发现与发射错误。 `NOT_RUN`列出了缺失的前提，`ERROR`修正了执行或报告错误。 包装器在`NOT_RUN`或`ERROR`返回`2`，否则在`NONZERO`返回`1`，否则则返回`0`。 当解析Kubernetes时，注意适用的规则，调剂，以及遗漏，即使与0。 关于工作分组的模板和信息可能需要单独检查。 [核实地方宣言](https://kubescape.io/docs/scanning/)

<a id="воспроизводимость"></a>

## 可复制性

~~~sh
python3 -I -B scripts/security/test_security_tools.py
~~~

测试以合成的Tor文档运行公共入口，并临时替换扫描器可执行文件。 他们检查目标的选择，使用退出代码并保存报告。 对于真实世界的项目报告，写下Git修订稿，真实客户端和扫描仪的版本，规则数据库的日期，以及原始日志的链接。 分别注意回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回回

[原始文档](../../../../../../aprime-agent-handoff/payload/docs/security-local.md)
