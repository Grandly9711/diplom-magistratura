# 将观测与请求匹配

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

检查器读取已签名的观测与独立保留的请求，核对范围、目标与时限后才分类结果。

**如何解读结果**

输入不一致时，后续决策不能获得合格证据。仅完成检查不能终结尝试。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · New](../../internal/aprime/application/observationmatch/service.go#L79)

检查或样例 · [check.py · main](check.py#L170)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/observationmatch
```

<a id="record"></a>

<a id="captured-observation-matching-and-latest-round-inspection"></a>

## 采集的观察比对和最新一轮检查

作者implementation/self-review；独立接受和一般审计仍予推迟。 [执行情况简介](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVATION-MATCHING.zh-CN.md)定义了故意的非定型FW-03/FW-04的先决条件。

建立单独的生产切入点：

```sh
go build ./cmd/aprime-witness-capture ./cmd/aprime-observation-inspect
aprime-witness-capture /explicit/witness-config.json REQUEST_UUID
aprime-observation-inspect /explicit/controller-config.json /explicit/expected.json
```

配置是现有的严格的 ObservationWitness 靴子陷阱计划。 Witness只收到Odvision的证书，它自己的私钥和Witness的DB证书。 Controller接收了自己的DB证书和外部封存，操作员签名的Witness信任；它没有获得Kube证书或Witness密钥。 没有引入environment/kubeconfig/route倒计时。 没有自动重试。 普通的v1 collection/check切入点保留了它们现有的API。

期望是`internal/aprime/application/observationmatch/service.go`中的闭合计划：独立保留的Store/Operation/Effect/Attempt/resource ID，不透明的Effect TargetDigest，准确的TemplateDigest + 碱基64模板，OwnerAnnotation/OwnerRef和可选的ExpectedUID。 所配置的范围修正集群、目标和 endpoint/pin. 期望是上游认证的 intent/plan 上下文；从不信任的响应中重建它将会抹去这个边界。 TargetDigest不是原始模板或响应散列。

在013 – 015之后，仅在一个明确拥有的，没有存在v1收藏挑战的quiescent商店上安装`sql/operationstore/016_observation_matching.sql`。 它从不回填旧顺序或身体字节。 新的收集挑战必须来自verifying/indeterminate阶段的登记范围Controller。 触发器在NO KEY UPDATE 下指定一个每-Attempt正弦，与INSERT的FK KEY SHARE锁兼容。 目前改为持有SHARE，不包括该快照的新发行。 运行时间没有直接的表格ACLs。 Round/body行是不可改变的。

捕获的Witness在不变的v1 payload/envelope/answer.的同一交易中保存了准确的1 MiB API响应。v1 签名的ResponseDigest 绑定了这些字节。 后方插入错误 整个录制回。 缺少计划、身体或确认 永远不要选择老的无体网关为倒置。 检查重新验证实际签名，所有challenge/context/receipt字段，当前被封存的信任和正体散列；一个DB有效标签无关紧要。 新检查员既需要未到期的挑战，也需要DB 回执新鲜度。

最新的**已印发**挑战是唯一的候选人。 未答，无体，无效或僵化的最新证据阻碍进步；一个更古老的有利配对永远不会被取代。 常规命令弹； Witness时间，回执时间和不透明的resourceVersion时间不。 结果。AsOf是商店快照的DB时间。 后一轮可以立即取代结果，因此它不是一个便携式选择符。

`aprime/deployment-owned-fields/v1`对照已验证的保留的Creat模板检查目标，明确所有者注释，复制品(默认为1)，准确的selector/template标签和一个准确的容器name/image。 API-added字段位于此上游之外。 额外的容器失败匹配。 它不验证所有的API-added env/volume/security字段，Pod内含，imageID或推出。 任何地方的模糊的JSON，更改字节或不一致的签名的元数据拒绝。

结果为`fields_match`、`differs`或`currently_absent`； EffectHistory仍然是`unknown`。 一个没有独立预期的 UID 匹配的当前对象是 `unbound`，包括一个真实的 delete/recreate 匹配字段。 外国UID不能匹配预期的化身。 管理者、 创建时间和创建 回执 从未确定因果关系或所有权。 没有结果授权ResourceBinding，终端终结处理，重试，Update/adoption或结果证明。 013收藏的终结处理禁令保存下来，即使在经过了真正的有效签名检查之后。

拥有的 Run 缓存普通 Debian Docker 配置文件，没有 Alpine：

```sh
python3 -I -B conformance/observationmatch/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/observationmatch/mutate.py --output /new/evidence/mutations
```

产出决不能存在。 直播简介采用实际联合签名的执行员创建，单独签名的Witness GET和Controller检查，PostgreSQL录用和种类审计。 它检查较新的pending/invalid弹，伪造的Controller有效，图像漂移，缺失，delete/recreate，同时发行，正体写回滚，ACLs和没有Pods。 只翻转正文选择必须失败相同的命名拒绝预告符；运行符记录此语义RED并恢复函数。 突变跑者需要命名为Go的断言失败；构建错误不计数。

FW-03/FW-04一般不关闭：这个上游是定义的场投影，检查不会在解剖上最终确定一个结果。 创建化身机构，终结器 selection/CAS，ResourceBinding，结果签名，时钟健康以及完整数据库恢复围栏仍然开放。
