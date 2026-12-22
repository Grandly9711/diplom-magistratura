# ASTRA WORKING TOOL DELTA V3

<details>
<summary>其他语言</summary>

[Русский](ASTRA_WORKING_TOOL_DELTA_V3.md) · [English](ASTRA_WORKING_TOOL_DELTA_V3.en.md) · **简体中文**

</details>

<a id="astra-working-tool-delta-v3"></a>
<a id="override-к-уже-переданным-astra-mastercompact-prompt"></a>

## 覆盖到 Astra master/compact 提示

将此文件作为 **添加和优先权** 使用，而不是作为新的全主提示。 别再重复旧的提示了 继续目前的里程碑，但考虑以下变化。

<a id="1-целевая-форма-продукта"></a>

## 1. 产品的目标形式

目标系统不仅应作为研究原型开发，还应作为**自备工具**开发。

> 自主安全基础设施操作仪

性能属性：
- 自行托管；
- 2。早期的CLI-first UX；
- 意图驱动的部署；
- (a) 可再生产寿命周期；
- 已核实的OCI交付；
- Kubernetes处决；
- Tor/I2P提供和服务出版物；
- 观察性；
- 确定自我康复；
- TTL/automatic拆解；
- production/research/blue-team/sanctioned red-team/cyber-range简介。

如果里程碑可以设计为可重复使用的模块，请不要做一次性研究。

<a id="2-рабочий-инструмент-не-отменяет-m0m6"></a>

## 2. 工作工具不取消M0 M6

保持`master-architecture-plan.md`的秩序：

```text
M0 correctness/security/measurement
M1 planning/rendering split
M2 closed verified deployment path
M3 durable deterministic recovery
M4 transport overlays
M5 experimental protocol
M6 ML usefulness
```

不跳转到 Tor/I2P/AI 可见的功能。

<a id="3-сохранять-существующий-jenkins-cli"></a>

## 3. 保留现有的Jenkins CLI

学士的功能仍然是兼容性路径：

```text
existing CLI -> PipelinePlan -> JenkinsRenderer
```

同时，运行时路径出现：

```text
Signed DeploymentIntent -> Verified Artifact -> KubernetesExecutor
```

Jenkins是一个适配器，但是一个工作进程。

<a id="4-ux-должен-стать-lifecycle-oriented"></a>

## 4. UX应面向生命周期

目标UX在概念上是：

```text
inspect
plan
release
deploy
status
recover
destroy
```

各小组的确切名称可能各有不同。 在稳定的内部合同之前不要添加CLI命令。

<a id="5-buildplan--artifactdescriptor--deploymentintent"></a>

## 5. BuildPlan / ArtifactDescriptor / DeploymentIntent

强制分离：

```text
Project -> Discover -> BuildPlan -> Builder/CI
        -> ArtifactDescriptor(digest)
        -> Release Authorization
        -> Signed DeploymentIntent
```

`DeploymentIntent`不是构建的食谱，也不使用`latest`作为身份。

<a id="6-verified-deployment-path-должен-быть-реальным"></a>

## 6. 验证的部署路径应该是真实的

1。M2应实际提供：

```text
untrusted source
  -> bounded quarantine
  -> verify
  -> approved OCI registry
  -> digest confirmation
  -> Kubernetes image@sha256:<verified-digest>
```

如果运行时间拉动另一个对象，则不考虑检查本地归档是否足够。

<a id="7-approved-registry--practical-bridge"></a>

## 7. 核准的登记册——实际桥梁

别写你自己的registry/CRI. 使用已有的私人的OCI注册作为可信任的桥梁。

需求：
- import/push经核实的内容；
- 登记册摘要确认；
- 范围限定的全权证书；
- 明确的登记册信任；
- 故障处理；
- 清理政策。

<a id="8-bootstrap--отдельная-процедура"></a>

## 8. Fotstrap - 一个单独的程序

单独描述靴子夹：
- 控制器；
- 政策储备；
- 操作存储；
- 释放信任根；
- 核准的登记册；
- 执行者身份；
- 目标cluster/context；
- 初始系统图像。

Bootstrap可以自动化Ansible/Terraform/OpenTofu/cloud-init/scripts，但不能与运行时恢复Controller混合。

<a id="9-профили--ортогональные-axes"></a>

## 9. 剖面图 - 正交轴

不要使用相互排斥的enum `production/onion/redteam/...`。

使用独立的轴：

```text
environment
delivery_routes
service_publication
execution_restrictions
recovery_authority
lifecycle
```

示例：

```yaml
environment: research
delivery_routes: [tor, i2p]
service_publication: onion
lifecycle:
  mode: ttl
  ttl: 8h
recovery_authority: autonomous
```

这使得您可以结合`redteam-lab + onion + ttl`，`production + tor delivery`，`blueteam + persistent`等。

<a id="10-red-teamcyber-range--first-class-operational-profile"></a>

## 10. Red-team/cyber-range——头等舱业务简介。

平台应方便经授权的实验室：
- 快速护靴；
- 与世隔绝的环境；
- TTL;
- 自动拆解；
- Tor/I2P出版物；
- 扩展遥测；
- 恢复；
- 可复制的情景娱乐。

网络范围中授权的C2/adversary-emulation组件被视为**工作量**，而不是内部协议平台。

别让它成为核心的一部分：
- 感染；
- 植入注册；
- 隐形持久性；
- 盗窃证书；
- 抗法医学；
- 秘密专横的任务。

<a id="11-self-healing-должен-быть-эксплуатационным-контуром"></a>

## 11. 自愈应是一个可操作的线路

在M3之后，正常的生命周期为：

```text
Intent -> Deploy -> Observe -> Detect -> Plan -> Guard
       -> Execute -> Verify -> Continue / SafeMode
```

强制性：
- 持续操作日记；
- 预算；
- cooldown/backoff;
- UNKNOWN/indeterminate状态；
- 调节；
- 新的行动后证据；
- 安全模式。

恢复必须在重新启动控制器中幸存。

<a id="12-не-дублировать-kubernetes-native-healing"></a>

## 12. 不要重复 Kubernetes 本地愈合

不要重复 Kubernetes 正在做的事情：
- 复制调节；
- a。正常的Pod 重新启动；
- 标准Deployment推出。

第一个自定义回收动作集：
- 等一等；等一等；等一等。
- 重试获取；
- 允许改变source/route；
- abort/scoped冻结；
- 由验证驱动的安全模式。

<a id="13-tori2p--рабочие-adapters-после-m3"></a>

## 13. Tor/I2P – M3 之后的工作适配器

每个适配器都通过一个兼容套件：
- 内容身份；
- cancellation/deadlines;
- 部分读作；
- 大小限制；
- 无法使用的路线；
- 来源错误；
- 禁止直接倒计时；
- 健康状况不明；
- 冷靴子；
- 网关断绝。

运输开关不改变文物身份。

<a id="14-service-publication-отделить-от-artifact-delivery"></a>

## 14. 服务出版物与交付文物分开

不要混合`ArtifactTransport`和`ServicePublisher`。

关于Onion/I2P出版物，请分别检查：
- key/destination持久性；
- publish/unpublish;
- 可达到性；
- 生命周期；
- 拆解；
- 意外公众接触；
- 身份范围。

<a id="15-practical-transport-topology-mvp"></a>

## 15. 实际运输地形学 MVP

对于第一个测试环境，选择一个单独的**实验室网关/运输服务**，而不是每个工作进程上强制的Tor/I2P守护进程。

目的：
- 温暖的会议；
- 减少耦合；
- 按安全领域划分身份；
- 简单update/testing.

重新考虑测量结果。

<a id="16-ttl--teardown--обязательная-функция-временных-сред"></a>

## 16. TTL / Teardown – 时间环境的强制函数

支助：

```yaml
lifecycle:
  mode: ttl
  ttl: 8h
  destroy_after: true
```

减产成功需要核查：
- 资源被删除；
- 出版物已删除；
- 吊销临时证书；
- 部分清理报告。

<a id="17-status-и-audit--часть-ux"></a>

## 17. 状况和审计 -- -- UX的一部分

该仪器必须能够显示：
- 接受的意向修改；
- 文物摘要；
- 当前目标；
- 当前delivery/publication路线；
- 恢复状态；
- 最后一个已核实状态；
- 操作历史；
- 终极原因。

用户不应手动读取SQLite，以进行例行诊断。

<a id="18-operation-journal--часть-operational-model"></a>

## 18. Operation期刊是业务模式的一部分

保持最低限度：
- episodeID / operationID;
- 意图修订；
- 目标UID；
- 动作；
- 状态；
- 时间戳；
- 参考证据；
- 结果。

重新启动后：
- 恢复日记；
- 检查所有权；
- 对齐UNKNOWN；
- 不得重置 budgets/cooldowns.

<a id="19-single-active-execution-authority"></a>

## 19. 单一积极执行当局

MVP:
- a。一个活动controller/executor；
- 持续本地 SQLite 日记；
- 明确所有权locking/fencing；
- 没有HA索赔。

`replicas:1`不足以作为保证。

<a id="20-telemetry-единая-для-operations-и-research"></a>

## 20. 操作和研究遥测

不创建单独的 ML-only 遥测。

一种正常的观察模式应有助于：

```text
status
recovery
audit
dataset
ML
```

观测包括源，接收时间，目标UID/version，新鲜度，单位，missing/unknown和有效性窗口。

<a id="21-система-должна-работать-без-ml"></a>

## 21. 该系统应不使用ML。

在M6之前，该系统必须是一个成熟的工作确定工具。

如果该模型不可用 /timeout/incompatible:

```text
rules + guard
```

他们仍然是工作进程。

ML是顾问，而不是强制性的运行时间依赖。

<a id="22-первый-practical-vertical-slice"></a>

## 22. 第一个实用的垂直切片

M2 – M3 获得后：

```text
signed stateless OCI workload
  -> direct TLS/OCI fetch
  -> quarantine
  -> verify
  -> approved registry
  -> Kubernetes by digest
  -> observe
  -> source failure
  -> bounded retry / permitted source switch
  -> fresh verification
```

先安全地行动 接下来是Tor。 接下来是I2P。

<a id="23-red-team-like-operational-qualities-которые-переносим"></a>

## 23. 类似红小组的操作质量

作为普遍基础设施的素质：
- 快速护靴；
- 自行托管的运营；
- e。电平基础设施；
- TTL;
- 自动拆解；
- 路由抽象；
- 快速娱乐；
- 短期证书；
- 尽量减少人工回收；
- 孤立的环境；
- 可重复的情景部署。

不将恶意软件特定行为转移至核心。

<a id="24-критерий-рабочего-milestone"></a>

## 24. 工作里程碑标准

每个里程碑不仅应提供界面，还应提供脚本：

```text
command/config
  -> observable effect
  -> status
  -> testable failure
  -> recover/abort
  -> auditable result
```

没有第一个用户的界面是修改范围的理由。

<a id="25-operational-goal-после-m4"></a>

## 25. M4之后的业务目标

没有ML的系统必须能够：
1. 接受该意向；
2. 检查授权；
3. (a) 将文物运入授权路线；
4. 检查文物；
5. (a) 置于经核准的登记处；
6. 部署到摘要；
7. 检查状态；
8. 日记；
9. 幸存重新启动控制器；
10. 政策范围内的retry/failover；
11. 进入安全模式；
12. 通过单独能力的Tor/I2P发布工作量。
13. 从 TTL 中移除麻黄环境。
14. 向操作员显示状态。

这是**自驾工具**的最小说服力版本。

<a id="26-что-делать-astra-сейчас"></a>

## 26. 现在该怎么处理阿斯特拉

别同时做所有这些三角洲。

跟随`master-architecture-plan.md`和当前里程碑。 这个三角洲改变了目标UX，剖面模型，生命周期，出版和业务要求，但**M0 - M6 不需要大规模重写**。
