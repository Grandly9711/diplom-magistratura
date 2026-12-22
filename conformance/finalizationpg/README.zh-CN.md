# 核验 PostgreSQL 终结记录

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

工厂向契约测试提供真实 PostgreSQL 连接，读取器从一致快照恢复终结记录及见证信息。

**如何解读结果**

将精确字段和版本与预期记录核对。读取失败时不能向 CI 提供部分结果。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [reader.go · New](../../internal/adapters/postgresql/finalizationreader/reader.go#L34)

检查或样例 · [run.py · main](run.py#L59)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/finalizationpg/run.py --help
```

<a id="record"></a>

<a id="реальная-postgresql-factory-для-read-conformance"></a>

## 真正的 PostgreSQL 厂房读取符合性

**TESTED原型，17.10.2026：** Go 1.27.1, PostgreSQL 18.6, pgx v5.11.0. 运行4：未变的`finalizationstore.Run`，**10组/57 PASS事件**与`-race`，无SKIP；容器被移除。 父母和子案件都包含在57中，而不是57独立变量中。 两个活的剖面变种给出了预期的`PRA02`；检测到四个单位的变种。 目前还没有独立的审查员。

这是一个单独的Go模块，带有`replace pipeline-tool => ../..`：根模块保留了标准库，没有pgx的依赖性。 正常的根 `go test ./...` 不运行此目录。 [pgx stdlib 数据](https://pkg.go.dev/github.com/jackc/pgx/v5@v5.11.0/stdlib)通过一个真实的连接器使用；运行时读取器中没有包线可以解析WorkerID而不是数据库。

```sh
python3 -I -B conformance/finalizationpg/run.py --output /tmp/aprime-fz-new
python3 -I -B conformance/finalizationpg/run.py --variant without_read_only --output /tmp/aprime-fz-rw-new
python3 -I -B conformance/finalizationpg/run.py --variant repeatable_read --output /tmp/aprime-fz-rr-new
python3 -I -B conformance/finalizationpg/review.py --output /tmp/aprime-fz-unit-new
python3 -I -B scripts/check-historical-evidence.py --original-audit GO-PG-READER
```

您需要 Python 3，Go 配有 race/cgo，Docker 和已经安装的 `postgres@sha256:afc7e2d441324c0388fa80c3d24f733b4194a4eb7f47dd8ee2b08eb1a24a647c` 图像。 Runner不下载图像，也不接受用户的服务端点。 输出应该缺失。 `go test -c -race`二进制在主机上组装，并复制到自己的容器中，没有网络，端口或主机挂载。 ABI主机libc应该符合图像。 发射错误不计为通过测试。

在空模板DB中，原authority.sql，projection.sql和本地schema.sql按顺序加载。 后一股坚持日记正则和原EffectVersion：损坏悬钩节省通量，不修计数器，不改变单独的尝试投影。 电线格式v1是相同的。 历史生产SQL/002/003 /K24不装载或更改。

工厂为每个案例复制一个新的数据库，在工作进程上创建真正的LOGIN，注册OID，并由操作员提供赠款。 默认LOGIN是故意不正确的：读写+SERIALIZABLE。 只有明确的适配器配置允许您阅读。 pgx池在容器内使用Unix套接字，局部信任。 TLS，密码和远程认证不测试。 可处理的令牌被验证为DDL。

运营商钩是测试夹具唯一写和注射错误的地方。 套接字运输错误在驱动程序BeginTx级别上输入一次，而不是通过替换查询，结果或SQL授权来输入。 这不是网络故障测试 Claims/lease/Operation/gate/journal由SQL录音改变；新的工作进程通过另一个真实的LOGIN读取。 对于相同的工作进程，同样的LOGIN仍然保留。

`Inspect`读取所有15表格的所有行，而不论运行时间为API，包括租约到期，范围赠款和proof/check 元数据。 在每个允许的钩子和检查之前，完整的原始清单与之前的基准比较：运行时写，加和删除的行不隐藏。 私人Plan和Effect取自于键入设置主锚**后继**对原始Plan内容和scalar Trys投影的精确比较；未输入Replay的原始行的日记返回。 无法说明/不预期的数据是一个错误，没有漏掉。

已检查重开的pending/recorded，过期不续，更改 holder/epoch，假满密钥在外星 LOGIN 下，closed/cancelled/superseded 工作，精确范围密钥，fault/cancellation，完整日记，其变质，脱落 快照，12 同时读取和多次尝试。 与原子测试夹具完成的快照竞争在[SQL 预测](../readprojection/README.zh-CN.md)中单独核实；这家工厂没有同时生产编剧。

单位自评：通过元数据验证，忽略COMMIT错误，上次取消和基本性应打破具体断言。 `runner_review.py`单独检查这些存储的文字记录的分类：错误的SQLSTATE，panic/race/setup/timeout/SKIP/missing测试不被认为是变种杀。 此笔录检查不是一个新的SQL运行。

没有生产schema/writer，C5/release，密码，注册生命周期或运行时间依赖组装入口。 UUID-native配置文件并不保证与所有旧的AttemptStore不透明测试夹具兼容。 JSONB 不存储签名的字节。 由于模块盘点不全，run1被偏转至Docker；由于跑步计数器不正确，run2/第一个负输出。 二者分别藏。

[报告、自我审查和界限](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-go-pg-reader-2026-10-17.md).
