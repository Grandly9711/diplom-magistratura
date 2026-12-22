# 选择见证证据

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

服务从已检查的候选观测中选出合格证据，为一次尝试保存提案，供后续读取者引用。

**如何解读结果**

再次读取时要核对选择版本。终结器须独立复核后才能决定终态。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Details](../../internal/aprime/application/observationselection/service.go#L71)

检查或样例 · [check.py · main](check.py#L207)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/observationselection/check.py --help
```

<a id="record"></a>

<a id="typed-observed-absence-selection-and-cas"></a>

## 输入的已观测缺失选择和CAS

作者 implementation/self-review；(中文(简体) )。 general/independent的审计仍然推迟。 [执行情况简介](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVATION-SELECTION.zh-CN.md)延长检查范围，并有耐久的非永久性建议记录。 现存的藏品终结处理禁止保存。

```sh
go build ./cmd/aprime-observation-select
aprime-observation-select /explicit/controller-config.json /explicit/selection.json
```

Controller靴子是现存的严格观测方案：它自己的DB mTLS证书和外部钉住的Witness信任，没有Witness 私钥或Kube证书。 单独的闭合选择请求计划是`application/observationselection.Expected`：稳定的SelectionID，从观测比对中独立保留Work，以及条件(Attempt state/version，Operation版本，当前FenceEpoch和之前的SelectionVersion)。

Prepare认证实际的signature/body/context/freshness，并返回只为`observed_current_absence/v1`的不透明内置建议。 包括fields_match/unbound在内的现有事实不能薄荷。 调用器突变不能更改保留模板，一个公共细节值不是一个记录能力。

记录开始新的READ COMMITTED交易，加载锁定的当前证据并重复相同的signature/body评估。 其确切约束力必须等同于被冻结的提案；即使新的有效缺席也不能无声地取代该提案。 SQL重复了元数据 CAS，准确的最新IDs/digests，新鲜度和活性键，trust/fence/lease在写作前立即检查。 DB 有效标签绝不取代实际应用的验证；无效的检查拒绝。 SQL网关也拒绝REPEATABLE READ/SERIALIZABLE，而不是选择较旧的交易 快照； READ COMMITTED是一个明确的协议要求。

在明确拥有的016后安装`017_observation_selection.sql`，在quiescent商店上安装。 父母锁使用现有的被录取头 {} Operation 计划顺序，然后 Attempt NO KEY UPDATE □ 证据 UPDATE → key/trust/store/fence/epoch SHARE。 新的挑战发行等待在同一个Attempt锁上；它与INSERT的FK的KEY的SHARE兼容。 交易记录了不可改变的选择事件，并在解剖学上将每Attempt头一个推进。 在同一选择版本中拟定的两项提案都无法记录在案。 目前的FenceEpoch不同于历史上的Attempt在签注挑战中的时代。

没有Attempt /Operation判决，ResourceBinding，搁置释放，预算借记，Kube突变，重试或证明。 这是选择 元数据：未来的终端消费者必须重新验证字节并重复 selection/currentness/CAS. 013 仅收集的 终结处理 屏障即使选择 元数据 和真实有效的签名检查都存在，仍然完好无损。

Failed/lost COMMIT 認證返回一个错误，而不包含回执；适配器从不重试。 `pipeline_api.read_observation_selection(stable_id)`和Story。ReadSelection提供范围化的历史元数据恢复。 缺少读数并不能证明飞行中的承诺失败。 成功恢复不会使旧的选题当前可用；以后的rounds/epochs/trust 更改可能会取代它。

Run 缓存普通 Debian Docker 配置文件，不包含 Alpine/downloads：

```sh
python3 -I -B conformance/observationselection/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/observationselection/mutate.py --output /new/evidence/mutations
```

直播配置文件使用真实签名的执行器 Create and Witness GET，将Controller生产流程分开，在只兼容的驱动程序中明确 stdin暂停保留不透明的建议。 它检查较新的pending/invalid/valid弹，伪造有效，同时的CAS，epoch/state更改，迟写回滚，排队发行，实际丢失的COMMIT完成和范围为元数据恢复。 它还将同一个SQL CAS拒绝甲骨文称为一个删除的条款，然后将交易卷回并恢复函数。 Build/setup 错误从不计为RED。

Global fence/lease仍然是现有的历史剖面，而不是范围为HA或数据库恢复保护。 时钟health/current根分布，观测预算时间安排和终端验证消费者仍然开放。 当前缺失仍然意味着未知的历史影响；没有从匹配中产生因果关系。
