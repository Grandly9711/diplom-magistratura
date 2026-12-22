# 解码终结快照

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../../../README.zh-CN.md) · [模块目录](../../../../docs/wiki/modules.zh-CN.md)

解码器读取完整存储 JSON 文档，并通过构造函数重建目标、计划和尝试。调用方得到完整快照。

**如何解读结果**

前置条件缺失或不一致时文档无效。数据库访问由独立读取适配器提供。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [document.go · Encode](document.go#L90)

检查或样例 · [document_test.go · TestDocumentRoundTrip](document_test.go#L173)

[术语定义](../../../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
```

<a id="record"></a>

<a id="материализация-read-документа-v1"></a>

## 已读文档v1的实物化

**AS-IS:**是纯的Go编码器`Encode` / `Decode`。 **TESTED:** 16 测试夹具文件，所有13都规定为Attempt，14/14变种，PostgreSQL 18.6 JSONB 轮回赛和总的Go赛车。 SQL driver/reader工厂和生产编剧在此不提供。

`Decode`从一个完整的文档中回收`WitnessFinalizationSnapshot`。 目标通过`target.New`； Plan – `NewCreate` / `NewUpdate`，然后比较全部先决条件(构造者无法隐藏额外的UID/binding)。 Effect从**什么都行，你这帮混蛋**日记中复制，带有准确的Input/Basis/reservation和已承诺的计数器。 单独的尝试投影必须匹配重播。 错误返回`ErrDocument`和0快照，而不是合适的前缀。

`aprime.witness-finalization-read/v1`格式包含强制字段：

| 字段 | 目录 |
|---|---|
| `format` | 文档窗体版本；与存储 schema/canonicalization 分离 |
| `key`, `placement`, `gate` | 完全应用 DTO，未经新许可 |
| `operation` | ID/version/state/flags 和独立存储的意向 |
| `plan` | 身份、意图、Kind和全面先决条件 |
| `effect` | 身份、承诺版本、单独尝试投影 |
| `journal` | 所有尝试中所有命令的JournalEntry；空白列表 - `[]` |
| `record` | 引用 WitnessFinalizationRecord 或 `null` |

在DTO范围内，保留**带有大写字母的 Go 字段名称**，包括`effect.Binding.Identity`的平地。 所有密钥即使在零值下也是需要的。 未知/重复/重新注册的密钥，无效的scalars/arrays，非集成/流量计数器和跟踪的JSON被否决。 金质[v1-update-multi.json](testdata/v1-update-multi.json)捕捉全线形状：向公众添加一个字段DTO不能偷偷地改变v1。

Refs仍然不透明字符串：`operation/α`，UID，和`resourceVersion`不转换为UUID或正常化。 Int64不经过浮点64。 Unicode在不使用NFC的情况下被保存；U+FFFD，代理**双对**和逃脱的slash/backslash. NUL和无效的UTF-8是允许的。 在初始字符串之前检查`json.Marshal`，否则它将会替换无效的UTF-8。 CommittedAt - JSON是RFC3339Nano线，而不是SQL列。 实验没有验证纳米秒精度与微秒精度PostgreSQL倍制式的配合；它是未来关系适配器的单独选择。

Codec不认证来源，也不核实接受的文本，当前的主张或proof/check语义。 解码后，调用者将现有的`WitnessFinalizationQueryService`与外部的针头和原始请求应用。 测试测试此路径，包括不正确的store/intent/gate/digest 和 演员纪年。 结果为元数据，没有签名验证 /nonce/trust或retry/dispatch.右侧，Codec执行0个DB/network呼叫，不记录任何东西。

这是**新的适配器本地格式**，不是前`read_api.inspect_effect`的JSON：它尚未由它的SQL加盟建造。 JSONB工厂将整个运营商测试夹具文件存放在一个表格中，而不是实施权威商店。 JSONB 已经按下复进键：解码无法检测先前丢失的重复。 核查所签bytes/ingress至JSONB的确切数据不为这种格式所取代；它不是一个规范签名有效载荷。 更古老的Go 测试夹具没有UUID的别名。

```sh
go test -buildvcs=false -race -count=1 ./internal/adapters/postgresql/finalizationcodec
python3 -I -B conformance/finalizationstore/postgresql/materialization.py --output /tmp/aprime-codec-new
python3 -I -B scripts/check-historical-evidence.py --original-audit MATERIALIZATION
```

最新的跑步需要新输出和安装一个绑定的Docker图像，在没有/ports/mounts.网络的情况下只创建/移动自己的容器 默认情况下，Go测试没有PostgreSQL；跑步明确传输export/import 测试夹具目录，同样的Go测试将SQL输出与独立构建的域提案进行比较。 没有变量被宣布为SQL PASS。

一个单独的[SQL 投影实验](../../../../conformance/readprojection/README.zh-CN.md)已经正在构建这个格式，脱离了范围记录，将其转移到codec/query：7 GREEN组，14/14变异体。 续集是真实的[Go DB 阅读器](../finalizationreader/README.zh-CN.md)，经过pgx的变换的`conformance/finalizationstore.Run`：10组/57PASS事件。 完整 FZ/C5，注册和加密未验证。
