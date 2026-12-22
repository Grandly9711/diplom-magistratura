# PostgreSQL 终结读取器

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../../../README.zh-CN.md) · [模块目录](../../../../docs/wiki/modules.zh-CN.md)

组合入口向读取器提供连接池和预期存储身份。一次查询按工作键载入完整文档，再交由解码器。

**如何解读结果**

应核对登录权限范围和实际数据库身份。读取成功不能终结本次尝试。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [reader.go · New](reader.go#L34)

检查或样例 · [reader_test.go · TestReadTransactionAndDetachedMetadata](reader_test.go#L139)

[术语定义](../../../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./internal/adapters/postgresql/finalizationreader
```

<a id="record"></a>

<a id="чтение-witness-финализации-через-databasesql"></a>

## 通过database/sql读取Witness - 终结处理

**AS-IS:** `Reader`只执行`application.WitnessFinalizationReader`。 **TESTED原型车：**不变的`conformance/finalizationstore.Run`经过pgx和真实的PostgreSQL LOGIN：10带，57 PASS事件与`-race`。 工厂和驱动模块为[定稿pg](../../../../conformance/finalizationpg/README.zh-CN.md)。

`New(db, expectedStore)`并不使I/O. 依赖组装入口拥有池，证书，主质服务端点，TLS和关闭。 端口不接受呼叫者的连接或交易。 这个UUID-native SQL配置图需要一个小写规范UUID和正式PostgreSQL整数存储版本。 旧测试夹具的不透明 refs不译为UUID，不接收别名。

每个`LoadWitnessFinalization`开始一个新鲜的只读 READ COMMITTED交易，从`read_api.load_finalization_document`执行一个参数化的SELECT，验证结果的独特性，解码文档，并将现有的`WitnessFinalizationQueryService`应用于实现值。 没有第二个 SQL 读取检查。 只有在成功的COMMIT返回了脱离的快照之后。 观测到的错误，包括Scan/Rows/Decode/context /COMMIT，返回零快照。

适配器中没有重试周期。 `database/sql`可以重复获得与企业SELECT的不良连接。 交易内部查询错误的`driver.ErrBadConn`和COMMIT被分别核实：没有有用的结果，也没有重复的业务SELECT。 注射COMMIT失败是脚本驱动程序测试；失去TCP对COMMIT的响应不由此复制。

SQL独立授权原LOGIN OID，范围授权和标准claim/key. 读取允许过期的租约和关闭的闸门，不更新租约，不给予发送许可。 此 /nonce/trust 签名没有被验证：只有 元数据 已验证的签名被还原。

根 Go 模块中没有外部依赖性；一个特定的 pgx 驱动程序只固定在一个单独的兼容模块中。 这是单独实验性SQL投影的第一个读取适配器。 生产bootstrap/migrations，编剧，`AttemptStore`，闸机适配器，Controller，/Executor/Witness和Argo CD仍为TARGET。 FZ/C5- 完全接受不声明。
