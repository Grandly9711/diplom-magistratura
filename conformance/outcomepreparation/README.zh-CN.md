# 准备未签名的声明

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

服务读取合格终态并复核见证和原始 CI 上下文。输出含谓词类型及待签 Statement 的字节。

**如何解读结果**

unsigned 字段指出当前处理阶段。独立验收还需要签名及单独信任的参数。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · New](../../internal/aprime/application/outcomepreparation/service.go#L113)

检查或样例 · [check.py · main](check.py#L108)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/outcomepreparation
```

<a id="record"></a>

<a id="unsigned-observed-absence-outcome-preparation"></a>

## 未签名的无成果准备

生产`aprime-outcome-prepare <controller-config.json> <retained-request.json>`通过新的操作Tore 019读取一个合格的终端证明，重新验证实际的Witness字节并保留CI/work上下文，并发出一个捆绑的包装：

```json
{"unsigned":true,"payloadType":"application/vnd.in-toto+json","predicateType":"https://example.invalid/aprime/outcome-preparation/observed-absence/v1","digest":"sha256:…","statement":{"_type":"https://in-toto.io/Statement/v1","subject":[{"name":"oci-artifact","digest":{"sha256":"…"}}],"predicateType":"https://example.invalid/aprime/outcome-preparation/observed-absence/v1","predicate":{}}}
```

上文简称的上游是说明性的。 准确的剖面在[`statement.schema.json`](statement.schema.json)中；定型金字节为[`../observationmatch/testdata/absence-statement.json`](../observationmatch/testdata/absence-statement.json)。 包装器摘要覆盖了精确的内语句字节，没有跟随LF。 编码器使用定界型号为JSON，规范基座64和UTC RFC3339Nano时间。 这是此配置的定型序列化，而不是通用的JCS编码器。 声明中没有核查时间栏。

保留的请求为`outcomepreparation.Expected`：`FinalizationID`，`PlanID`，`PlanDigest`，`AttemptVersion`，`OperationVersion`，完全认证的收录量为`Context`，以及观测匹配的`Work`。 在评价候选人证明之前，必须独立保留背景和IDs/digests。 Bootstrap从`Work.Template`(base64)恢复JSON-omitted `Context.Intent.Template`。 DB 读作不能确定从同一DB 复制的请求的权威。

单独使用明确的Controller mTLS配置和外部的摘要 - 绑定，根签的Witness信任，如同观察比对一样。 Kube/Witness证书被拒绝。 请求解析拒绝未知字段，大小写别名，重复，在打开DB连接前无效的Unicode。 没有标志或自动网络fetch/fallback的存在。 错误产生无语句。 一个成功的包装器是未签名的准备数据，从未成功过CI。

新的019是读作API，现有范围为LOGIN/OID授权和RC锁。 它不会放松013/016中的非定时相守护者或者写入终端状态。 它需要精确的qualified/legacy/journal/selected-head/latest-round链接，活动当前信任 /check和新鲜的选定证明。 实际的signature/body/context核查由Go单独进行，包括当valid/terminal 元数据是通过其他允许的DB API编造时。

带有缓存的普通Debian Docker的Run，而不是高山：

```sh
python3 -I -B conformance/outcomepreparation/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomepreparation/mutate.py --output /new/evidence/mutations
```

输出目录必须不存在。 直播配置文件拥有可支配的PG/kind和每流程的keys/certificates. 它实际练习的是实际签名的执行器 创建，独立精确的Witness 404，selection/qualified 终结处理，生产preparation/repeat，错误的CI/plan/Attempt/target/versions，不支持的隔离，运行时间role/scope/OID拒绝，写入有效检查，实际键撤销和伪造的终端元数据，由不相关的发行者实际签名。 它保存了公共字节，SQL/runtime记录，集群审计和清理；没有私钥或kubeconfig是证据。 变异体必须不满足Go的断言； build/setup 失败不计数。

仅支持目前存在的缺勤情况。 不使用UID，历史NO_EFFECT，success/causality，ResourceBinding，同- Effect 重试，预算退款或持有解禁权是衍生出来的。 工作负荷有复制品=0，没有Pods。 KMS/DSSE结果出版物，单独的结果权威，持续冻结的字节，最终证明计划以及离线验证器仍然是单独的门。 未来的签名消费者必须重新验证proof/context，在签名前冻结确切的字节，并限定其信封；它决不能相信这个包装器，它的摘要或者一个历史的快照作为许可。

[作者简介和限制](../../docs/wiki/records/handoff/ADR-2026-11-08-OUTCOME-PREPARATION.zh-CN.md).
