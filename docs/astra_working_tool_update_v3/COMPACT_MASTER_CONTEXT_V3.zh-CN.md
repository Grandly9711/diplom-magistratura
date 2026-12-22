# COMPACT MASTER CONTEXT V3

<details>
<summary>其他语言</summary>

[Русский](COMPACT_MASTER_CONTEXT_V3.ru.md) · [English](COMPACT_MASTER_CONTEXT_V3.md) · **简体中文**

</details>

<a id="compact-master-context-v3"></a>

<a id="product"></a>

## 产品

自行主持开发`pipeline-tool`：

> 自主安全基础设施操作仪

同时应：
- 硕士研究平台；
- production/research/blue-team/sanctioned red-team/cyber-range. 实用工作工具

<a id="milestone-order"></a>

## 里程碑顺序

```text
M0 Correctness/Security/Measurement
M1 Pure Planning/Rendering
M2 Closed Verified Deployment
M3 Durable Deterministic Recovery
M4 Tor/I2P Adapters
M5 Experimental Protocol
M6 ML Evaluation
```

<a id="compatibility"></a>

## 兼容性

保留现有的CLI/Jenkins能力。

```text
ProjectSnapshot -> PipelinePlan -> JenkinsRenderer
```

<a id="buildreleasedeploy-split"></a>

## Build/release/deploy 拆分

```text
Project -> BuildPlan -> Builder -> ArtifactDescriptor(digest)
        -> Release Authorization -> Signed DeploymentIntent
```

`DeploymentIntent`并不是一种构建的食谱。

<a id="trust-model-mvp"></a>

## 信任模式MVP

信任对象：
- 释放信任根；
- 政策储备；
- 操作存储；
- 控制器；
- 执行者身份；
- 1。Kubernetes控制飞机；
- 执行节点；
- 已核准的内部登记册。

无信任：
- 文物来源；
- 网络；
- 遥测输入。

签名！ Pod迁移！=主机信任恢复。

<a id="revision-semantics"></a>

## 修订语义

范围：`cluster / namespace / workload`。

```text
lower -> reject
same + same payload -> reconcile
same + different payload -> reject
higher -> validate/accept
```

艺术版独立于意向修订。 根据当前 policy/revocation. 重新检查了 回滚 目标

<a id="verified-deployment-path"></a>

## 已验证的部署路径

```text
untrusted source
 -> bounded quarantine
 -> verify
 -> approved OCI registry
 -> digest confirmation
 -> Kubernetes image@sha256:<verified-digest>
```

靴子圈信托是分开的。

<a id="working-tool-ux-direction"></a>

## 工作工具UX方向

概念上：

```text
inspect
plan
release
deploy
status
recover
destroy
```

确切的命令名称可能有所不同。

<a id="profiles-are-orthogonal"></a>

## 配置文件为正交形

轴数：

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

`redteam-lab + onion + ttl`是一个有效的组合。

<a id="red-teamcyber-range"></a>

## Red-team/cyber-range

一等授权简介。

有用属性：
- 快速护靴；
- 孤立的环境；
- TTL;
- 自动拆解；
- Tor/I2P出版物；
- 可复制的情景；
- 自我康复；
- 短命的证书。

授权的C2/adversary-emulation组件不是内部协议。

<a id="recovery"></a>

## 恢复

持久协议：
- RecoveryEpisode;
- OperationRecord;
- 持续 SQLite 日记；
- operation/episode IDs;
- 预算；
- cooldown/backoff;
- UNKNOWN;
- 调节；
- 新的证据；
- 安全模式。

没有关于SQLite + Kubernetes API两层的完全一次性索赔。

单一的主动执行权限要求拥有locking/fencing。 `replicas:1`是不够的。

<a id="recovery-metrics"></a>

## 回收指标

```text
t_fault
t_detect
t_action_start
t_action_end
t_verified
```

未知的未知数。

主终点：
- 以固定视野核实的回收概率；
- 总故障时间；
- policy/integrity违规率；
- 动作成本。

<a id="kubernetes-native-vs-custom-recovery"></a>

## Kubernetes 本地对自定义恢复

不要重复通常的Pod restart/reconciliation.

第一个自定义动作集：
- 等一等；等一等；等一等。
- 重试获取；
- 允许的source/route开关；
- abort/scoped冻结；
- 安全模式。

<a id="transport-layer"></a>

## 运输层

M4:

```text
direct TLS/OCI -> Tor -> I2P
```

每个适配器都经过一个共同的适配套件。 路由变更不改变文物身份。

<a id="service-publication"></a>

## 服务出版物

与文物交付分开的能力：
- 公开；
- 洋葱服务；
- I2P出版物。

检查生命周期，身份持久性，可达性，破损和意外公众接触。

<a id="transport-topology-mvp"></a>

## 运输地形学 MVP

优先为首个Tor/I2P实验提供专用实验室gateway/transport服务；通过测量再进行重访。

<a id="lifecycle--ttl"></a>

## 生命周期/TTL

支持持久和TTL环境。

减产成功需要核查资源、出版和临时证明。

<a id="status--audit"></a>

## 现况/审计

显示：
- 接受的意向修改；
- 文物摘要；
- 目标；
- route/publication;
- 恢复状态；
- 最后一个已核实状态；
- 操作历史；
- 终极原因。

<a id="telemetry"></a>

## 遥测

一种正常的观察模式，用于：

```text
operations
recovery
audit
dataset
ML
```

<a id="ml"></a>

## ML

系统必须工作而不使用ML。

```text
Observation -> rules baseline / ML proposal -> Guard -> Durable Recovery Protocol
```

模式失败返回控制到rules/guard.

<a id="first-practical-vertical-slice"></a>

## 第一个实用的垂直切片

```text
signed stateless OCI workload
 -> direct TLS fetch
 -> quarantine
 -> verify
 -> approved registry
 -> K8s by digest
 -> observe
 -> source failure
 -> bounded deterministic recovery
 -> fresh verification
```

然后是Tor，然后是I2P。

<a id="invariants"></a>

## 变化因素

```text
Transport != Trust
Signed Artifact != Benign Artifact
BuildPlan != DeploymentIntent
Intent Revision != Artifact Version
Anti-Replay != Disable Reconciliation
Recovery Success != Action Sent
Healthy Snapshot != Fresh Evidence
Pod Migration != Host Trust Restoration
SQLite Transaction != Distributed Transaction
AI != Root of Trust
Self-Healing != Continue at Any Cost
Working Tool != Skip Architecture Milestones
```
