# 矩阵 AS-IS / TARGET / FUTURE-OUT

<details>
<summary>其他语言</summary>

[Русский](AS-IS-TARGET-MATRIX-2026-09-29.md) · [English](AS-IS-TARGET-MATRIX-2026-09-29.en.md) · **简体中文**

</details>

<a id="матрица-as-is--target--future-out"></a>

将旧的`docs/master-architecture-plan.md`与29.09.2026上接受的A′要求调和。 下面的AS-IS由`internal/`和`scripts/`搜索设定；目标文档描述要求，而不是执行的特性。

| # | 主题 | 旧计划(文件：行，引用15单词) | 当前源( 文件：行) | 状态：AS-IS/TARGET/FUTURE-OUT/旧。 | 编码中的AS-IS(路径或否) |
|---:|---|---|---|---|---|
| 1 | 值得信赖的金库 | `docs/master-architecture-plan.md:26`：关于持续存储的交易性SQLite日记；以及 `:41–43` | `handoff/AGENT-CONTEXT.md:77–80`; `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14,18–19` | SQLite 计划被 PostgreSQL 操作商店所取代 | SQLite/PostgreSQL在`internal/`或`scripts/`中未执行 |
| 2 | TTL 和自动删除时间 | `docs/master-architecture-plan.md:9,28,318,334`："TTL；手动销毁和耐久自动拆解" | `handoff/AGENT-CONTEXT.md:86–89`明确将自动删除分类为FUTURE/OUT。 `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9`规定了单独的CR移除政策。 | FUTURE-OUT 在当前论文范围内的 TTL 拆解 | 未执行TTL/deadline/lifecycle；`internal/integration/kubernetes_resilience.go:583–614`中Pod的清除有限，扫描仪Pod在`internal/generator/scanner.go:119–124`中，演示资源在`scripts/`中。 |
| 3 | 删除 `SecureWorkload` CR 及其工作量 | `docs/master-architecture-plan.md:28`：部分清理后的清除、核查和回收包括在M3中 | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:9`：默认`retain`； `decommission`是一个单独的授权Effect。 `:36` 保留特定设计模式 | TARGET | 在`internal/`和`scripts/`中没有CRD/controller或CR移除政策。 |
| 4 | 运输 | `docs/master-architecture-plan.md:9,24`：“Tor/I2P交付”； OCI通过直接TLS，然后一个覆盖 | `handoff/AGENT-CONTEXT.md:82–89`：`direct_mtls` 和选中的 Tor 配置文件 `i2p_destination_tls` - 广泛性示范，而不是生产运输 | TARGET；生产 I2P - FUTURE-OUT | 在`internal/`和`scripts/`中没有运输适配器或运输配置标识符 |
| 5 | Onion/I2P服务出版物 | `docs/master-architecture-plan.md:29,260,333`："为Onion/I2P分离ServicePublisher" | `handoff/AGENT-CONTEXT.md:86–89`限制I2P运输；2。 `handoff/ADR-2026-09-29-GITOPS-SCALE.md:14`指作为适配器的出版状况，但不固定合同Onion/I2P出版商。 | FUTURE-OUT用于说明的旧计划 I2P生产；范围 Tor 出版商未安装 | 在`internal/`和`scripts/`中没有出版商，网关或publish/unpublish执行。 |
| 6 | ML / 回收 Advisor | `docs/master-architecture-plan.md:11,32,310`："可选的ML顾问"。 | `handoff/AGENT-CONTEXT.md:82,214–225`：作为论文结果需要经过训练的Advisor；运行时间使用RulesPolicy倒置，Advisor没有权限。 | TARGET; 作为文凭结果目标的可选顾问已经过时 | 无回收Advisor，`RulesPolicy`或ML运行时间在`internal/`和`scripts/`中 |
| 7 | Argo CD 和 `SecureWorkload` CRD | `docs/master-architecture-plan.md:33`："CRD 需要的话 Kubernetes - 内在的 API/lifecycle" | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:3,7–8,14,28–30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET产品，已接受；未执行 | `internal/` 和 `scripts/` 中没有Argo 适配器、 `SecureWorkload` CRD 或控制器 |
| 8 | 缩放和HA | `docs/master-architecture-plan.md:26–27`：没有HA的第一个操作配置 与一般存储器分离阶段，CAS/fencing | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:17–21,30`; `handoff/AGENT-CONTEXT.md:12–15` | TARGET产品：数个Controller /worker，PostgreSQL lease/epoch/CAS；单-工作进程作为测试剖面可以接受，而不是作为模型限制。 | 无Controller /worker复制品或lease/epoch协调在`internal/`和`scripts/` |
| 9 | 赫尔姆、斯卡福尔、科姆波斯 | 在旧计划中，这些票据没有单独的合同。 | `handoff/AGENT-CONTEXT.md:86–89` 将赫尔姆，斯卡福尔和科姆波斯列为FUTURE/OUT A′ | FUTURE-OUT 用于 A′；当前调用 - 遗留生成器 | 遗留命令在 `internal/generator/generator.go:534,536,782–801` 中生成；范围检查在包装中不会将命令变成可信任的 A′ |
| 10 | 已签考绩书 | 在旧计划中，没有找到单独的证明合同。 | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:3,5–11`；在`handoff/ADR.md:3,7–11`中澄清 | TARGET；已接受格式，未执行运行时间 | 无`VerifiedOutcomeAttestation`，DSSE在`internal/`和`scripts/`中的释放或核查。 |
| 11 | 独立观察员的姓名 | 在旧计划中，`ObservationWitness`没有被发现。 | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md:17`; `handoff/AGENT-CONTEXT.md:16,227–232` | TARGET词汇：新API/docs使用`ObservationWitness`；旧的SQL/`Witness`图表为兼容链接。 | 无Witness /ObservationWitness工艺或API在`internal/`和`scripts/`中 |
| 12 | 确切目的：集群/命名空间/Deployment/容器 | `docs/master-architecture-plan.md:19`："一个无国籍的Deployment在一个专用的命名空间中"。 | `handoff/ADR-2026-09-29-GITOPS-SCALE.md:7`; `handoff/README.md:146–153` (I01–I08) | TARGET；确切目的和所有权 - A′要求 | 现场检查需要context/namespace/workload/container并检查容器：`internal/integration/integration.go:116–133,271–280`。 Jenkins部署包装直接标记了制约：`internal/generator/generator.go:647–666,669–706`；生成的`apply`保留了广泛的遗留范围。 |
| 13 | Kubernetes 组的特性 | 旧计划中找不到的集群身份合同 | `handoff/README.md:151–152` (I06–I07); `handoff/AGENT-CONTEXT.md:77–78` | TARGET：Kubeconfig中比context/cluster更强的特性 | `internal/integration/kubernetes.go:408–424,435–457`主锚库贝config 快照并比较集群名称；没有以这种方式对endpoint/CA/incarnation进行加密验证。 |
| 14 | 上下文和`update-context` | 在旧计划`update-context`/上下文隔离规则中找不到 | `handoff/IMPLEMENTATION-STATUS-2026-09-29.md:7–10`; `handoff/README.md:151–153` (I06–I08) | AS-IS 由于缺乏可执行的 `update-context` 和 snapshot/scoping；这不是集群身份证明或 namespace/workload 授权 | Snapshot/context pinning：`internal/integration/kubernetes.go:408–434`；部署 快照：`internal/generator/generator.go:669–704`；在生产代码中搜索 `update-context` 没有匹配，只禁止测试 |

<a id="проверка-as-is"></a>

## AS-IS的核查

令从树根而成。 结果仅适用于当前`internal/`和`scripts/`；字符串匹配/缺位不能确认发现代码之外的行为。

| 命令 | 结果摘要 |
|---|---|
| `rg -n 'SQLite\|PostgreSQL\|database/sql\|sqlite\|postgres' internal scripts` | 无匹配：在当前 Go/shell- 代码中找不到连接的操作商店 |
| `rg -n 'TTL\|destroy_after\|acceptedAt\|expiresAt' internal scripts` | 无对。 |
| `rg -n 'Tor\|I2P\|i2p_\|tor_\|onion\|Argo CD\|SecureWorkload\|Recovery Advisor\|ObservationWitness\|VerifiedOutcomeAttestation\|DSSE' internal scripts` | 无对。 |
| `rg -n 'scale down\|replica patch\|rollout restart\|delete --raw' internal/integration scripts` | Opt- in 恢复力断层测试和有限的Pod清理发现；而非TTL/controller拆解 |
| `rg -n 'skaffold run\|helm upgrade\|kompose convert\|kubectl apply' internal/generator/generator.go` | 找到 Skaffold，Helm，Kompose 发电机和宽 manifest/kustomize 应用命令 |
| `rg -n 'update-context' internal scripts` | 只发现禁行测试检查；没有找到可执行的呼叫 |
| `rg -n 'pinKubernetesContext\|verifyKubernetesClusterBinding\|--kubeconfig\|--context' internal/integration internal/generator scripts` | 找到 snapshot/context 绑定和范围化的部署助手；将 `--kube-cluster` 的名称与 kubeconfig 进行比较 |

<a id="неясно"></a>

## 说不清

- ADR 29.09并不确定Tor洋葱服务出版物是否与Tor运输分开列入目标产品；后来的文件澄清了I2P demo/out-of-scope，但并没有给Tor出版商以完整的合同。
- ADR GITOPS-SCALE默认接受`retain`，并单独授权的`decommission`，但`decommission`，CRD/status schema和战地所有者表的右模型留待单独设计(`handoff/ADR-2026-09-29-GITOPS-SCALE.md:9,36`)。
- 多集群仍为FUTURE/OUT，作为运行时间论文范围(`handoff/AGENT-CONTEXT.md:87–89` )。 ADR GITOPS-SCALE允许这样的架构，但禁止宣布它没有单独的双聚体e2e(`handoff/ADR-2026-09-29-GITOPS-SCALE.md:20,36` )而工作。
- 29.09的两个ADR s之间没有矛盾：后面的ADR在不削弱安全要求的情况下，完善了Argo/CRD/HA状态和证明格式。
