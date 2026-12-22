# 传输实验的归档证据

<details>
<summary>其他语言</summary>

[Русский](bundle-verification.md) · [English](bundle-verification.en.md) · **简体中文**

</details>

[概览](../../../README.zh-CN.md) · [模块目录](../modules.zh-CN.md)

这些记录保存针对 d15004d3 快照的本地测试参与方、工具版本及观测结果，每条 JSONL 对应一种场景。

**如何解读结果**

应核对实际客户端、服务器及工具可用性。包装脚本测试与扫描器报告支持不同结论。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [mtls-loopback.jsonl](../../../aprime-agent-handoff/verification/mtls-loopback.jsonl)

检查或样例 · [scanners-availability.json](../../../aprime-agent-handoff/verification/scanners-availability.json)

[术语定义](../entities.zh-CN.md#feed) · [流程](../workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../cryptography.zh-CN.md)

[原始资料](../../../aprime-agent-handoff/verification/README.md)

<a id="record"></a>

<a id="что-проверено-при-сборке-комплекта"></a>

## 装箱时检查了什么

20 11月 2026号。 检查以与`payload/`叠加的快照 `d15004d3c2e0077ca194351bf67e151c239f0911`原件的一次性副本进行，并与`README.patch`一同应用。 环境为Linux，Python 3.12.14，卷曲8.14.1，OpenSSL 3.5.7和Git 2.56.1。

| 验证 | 结果 | 证据 |
|---|---|---|
| Python 回归测试 | 通过了11测试。 Tor合成文件覆盖了改变的旗帜，单独更改签名部分，一个小时的滞后，不兼容的类型，以及一个文件中断。 扫描仪测试使用临时命令 | [测试日记](../../../aprime-agent-handoff/verification/python-tests.txt) |
| mTLS 和 SPKI，卷曲客户端，Python 服务器 | 通过4体验。 编号为GET，顺序为`enrolled`，`other_key`，`other_key_control`，`no_reader`为1，0，1，0。 当SPKI卷曲不匹配返回90时，服务器收到了0字节HTTP。 | [JSONL](../../../aprime-agent-handoff/verification/mtls-loopback.jsonl) |
| Tor 的内建示例 | `different_periods`，客户端的复制件正好落后3600秒。 合成投入 | [JSON](../../../aprime-agent-handoff/verification/tor-demo.json) |
| 根 README | `git apply --check`，应用和逆向检查补丁已经通过。 相对引用 README 根和解开的树中解决的新指导 | [补丁](../../../aprime-agent-handoff/README.patch) |
| 在此环境中开始扫描 | 包装器列出了根模块和5个巢，Rust和Kubernetes。 全部8个目的，`NOT_RUN`被退回，2的通用代码。 这方面的脆弱性和政策没有实际结果 | [包装摘要](../../../aprime-agent-handoff/verification/scanners-availability.json) |
| A′ /Rust 配置和仓库验证 | 延迟到有编译器Go和Rust的介质。 原始档案缺少`Cargo.lock` 测试环境和Git历史来验证`45512a8` | [接待队](../../../aprime-agent-handoff/AGENT_PROMPT.md) |

在包装摘要中，临时副本的绝对路径被`<repo>`所取代。 训练环境没有`govulncheck`，Cargo，`cargo-audit`和Kubescape。 命名为`go`的命令不是Go的编译器。 在开始Rust配置之前，需要获得一个在提示中指定的所附`Cargo.toml`的真`Cargo.lock`。

<a id="происхождение-материалов"></a>

### 材料来源

- `baseline/diplom-magistr-main.zip`是原始的档案，没有重新包装。 它的SHA-256等于`1340104097b12e92c4d8d739af6b9a71e59a4db4729fa643108290855b3cead8`。 此标识符指存档，Git - 校正为以上给出。
- `context/original-spki-lab.zip`包含6个原始的测试环境文件。 在`payload/`中，`run.py`及其`README.md`被修改为用固定锁文件构建。 `reference-output.jsonl` 保存为上一个运行。 装箱组装的结果就在这个文件夹里。
- `tor_consensus_diff.py`和`context/original-handoff.md`以原始内容转发。 所有材料中的单个哈希值 s 都存在于[SHA256SUMS](../../../aprime-agent-handoff/SHA256SUMS)中。
