# 缺陷和未经核实的保证书候选人 -- -- 管道工具A′

<details>
<summary>其他语言</summary>

[Русский](POTENTIAL-BUGS-AND-GATES.md) · [English](POTENTIAL-BUGS-AND-GATES.en.md) · **简体中文**

</details>

<a id="кандидаты-на-баги-и-непроверенные-гарантии--pipeline-tool-a"></a>

日期：28.09.2026；所有者规格：29.09.2026。 `diplom.zip`是最后一个幸存的代码档案；SQL工作从13.09和Git的v1失传。 B01 - B16 指的是**快照 12.09上单独的SQL/Witness-工具包**，它没有在Go档案中找到；它们没有在这个CLI中找到。 `Подтверждённый пробел`是指包件中没有执行或核查，而不是操作的证明。 `Гипотеза`要求复制；不只根据核查者进行更正。 关于档案现状，参见`DIPLOM-ZIP-STATUS-2026-09-28.md`。

29.09改进：新的`ADR-2026-09-29-GITOPS-SCALE.md`使Argo CD /CRD和水平尺度成为强制性的**产品**。 P01 – 以下的P05检查是新的项目门，没有发现遗留CLI的运行时间弱点。

格式规格：`ADR-2026-09-29-ATTESTATION-INTEROP.md`将内置到Statement/v1+DSSE，并命名为`ObservationWitness`。 P06 – 下面的P09是指新的执行，而不是所进行的测试。

<a id="находки-по-присланному-go-архиву-diplomzip"></a>

## Go档案(`diplom.zip`)的调查结果。

| ID | 状态 | 更正前的理由和核实 |
|---|---|---|
| G01 | **与TARGET-A确认的差异**, P0 | 生成产生`validateKubernetesTargetOptions(options, false)`(`internal/cli/run.go:179,403–424`)，因此对于`--deploy`来说，缺失的精确目标不会阻断生成。 `--namespace`是默认的`default`(`:271` )。 在固定的测试夹具项目上重现：生成詹金斯文件，其中`--deploy`没有`--kube-context/--workload/--container`；结果必须明确归结为遗留的演示或被A′路径拒绝后才能录制/行动。 不要打破 `analyze` 安全模式。 |
| G02 | **与TARGET-A确认的差异**, P0 | `internal/cli/run.go:450–455`将精确的目标传输到配置中，但`internal/generator/generator.go:615–616,673–714,761–767`不使用这些字段生成命令。 负测试夹具：在命名空间中有两个Deployment s，是一个相邻的侧车，在重制后是同名异物，错误的context/cluster. 保存公开故障为`ImageInjectionWorkloads`(`generator.go:148–152`)关闭；在有单独的所有权证据和狭义突变之前，不要包括它。 |
| G03 | **经确认的合同差异**, P0 | `docs/master-architecture-plan.md:9–32,294–310`描述了SQLite，TTL/delete，Onion/I2P的发布和ML的可选性；后期的`handoff/AGENT-CONTEXT.md`定义了PostgreSQL，狭义的A′，I2P演示和强制的ML结果。 在编码新函数之前，先制作一个`AS-IS/TARGET/FUTURE-OUT`矩阵，修正适用的ADR，并取消旧计划自动A′规格的作用。 |
| G04 | **确认历史和v1损失**, P0 | 最后一个幸存的`diplom.zip`代码档案中并不包含`.git`，`.sql`，Witness /Controller/Executor，Advisor，以及TLA +。 车主确认13.09损失v1及其前身历史。 另外，SQL - 基数将是对其余要求、12.09 快照和迁移进行新的重建，并核实每个修改的变异性，第一个Git承诺将是一个新的基准。 |
| G05 | **已知的限制，未证实的缺陷**, P1 | M0.5是`internal/integration/kubernetes_resilience*.go`的选入断层测试；Astra/Fable报告不包含直播运行。 仅检查一个孤立的集群，且有故障资质；不将delete/scale/restart转移至A′回收。 编码确认的有用模板是UID-linked观察和JSON Patch UID测试测试测试突变，而不是通用的Kubernetes交易。 |
| G06 | **报告中的公开挑战**, P1 | `docs/coordination/ASTRA_STATUS.md`：M0.3b Kubescape出口左转为`failed_or_denied`。 在固定版本和真正的CLI测试之前，不要将此归类为已完成的安全政策检查。 |
| G07 | **上下文边框的假设**, P1 | 集成器使用`scopedKubernetesRunner`和`scopedKubectlArgs`(`internal/integration/kubernetes_resilience.go:173–177`，`kubernetes.go:378–389`)，部署生成器不使用。 检查一个假跑者，然后是孤立的集群，没有选定的 context/cluster，没有活路径是完整的，而 `--cluster` 与上下文并不冲突。 您不能根据内部`runner(..., "kubectl", ...)` 来宣布恢复功能本身“没有范围化 ”：包装器会增加范围。 |
| G08 | **已确认的上下文切换**，P0为M0.2 | 两个可执行呼叫是`internal/generator/generator.go:610`和`scripts/check-pipeline-on-project.sh:301`。 也有未使用的`minikubeStartConfig.updateContextArgs`(`internal/integration/integration.go:448–450`)和旧行为测试(`integration_test.go:136,156`，`generator_test.go:524`)。 修复后，请与假人 `minikube` / `kubectl` 检查该生成、 shell 帮助器和 observe/Bootstrap 不更改全局库贝配置并使用明确选择的目标。 档案中没有报告红色测试的日志；其名称和原因尚不得而知。 |

G01 – G04和G08是边界标识和M0.2操作的依据；这并非是对损害当前遗留的CLI用户的指控。 G05 – G07 需要在指定位置单独检查。 Go测试在本分析中并未开始：在环境中没有`go`。 SQL测试也在这里没有进行。

<a id="p0--входные-ворота-для-кода"></a>

## P0 - 密码的入口门

| ID | 类型 | 何处寻觅 | 风险与核查 |
|---|---|---|---|
| B01 | 已确认的套件间隙 | 迁移22.09完全取代`validate_active_binding`；报告§10，任务§3.1 | 来自13.09的v1已经丢失，其功能无法比较。 在创建**新设**基计划时，从幸存合同中单独恢复所有权和新鲜度检查；然后调整Witness迁移，并在**一次性** PostgreSQL上运行一个新的完全兼容套件。 在快照 12.09上的测试不能确认丢失的v1的等效性。 |
| B02 | 已确认的套件间隙 | 保留`operation-store-target.postgresql.sql`，I23报告，任务§3.3 | 快照 12.09允许选择终端状态调用；一个目标`finalize_attempt(attempt_id, proof_ref)`具有不可改变的打字证据，目前尚不具备。 检查在没有有效Witness证据的情况下试图通过运行时的DB角色声明`succeeded`失败；对于`failed_no_effect`，检查单独的最终协议证明。 来电者不传达最终状态。 |
| B03 | 已确认的套件间隙 | §3.2/4，报告 §12 | Controller中的Go-签名验证以及执行者PEP不包含在所提供的文件中。 假的`valid`条目，当只有DB账户被泄露时，不得允许突变。 测试：在测试数据库中进行线的替换，然后证明**发送**的失败。 |
| B04 | 已确认的套件间隙 | ADR§2，任务 10 — 11 | `outcome_attestations`，一个单独的信任域和一个离线验证符尚未执行。 CI必须只拒绝数据库中的`SUCCEEDED`，签名他人的尝试，并认证第二个请求与相同的摘要，但不同的预期`client_request_id` / `operation_id`。 不将Controller 时间域视为新鲜度的证据。 |

<a id="p1--проверить-на-рабочем-коде-и-ddl"></a>

## P1 – 检查工作代码和 DDL

| ID | 类型 | 何处寻觅 | 风险与核查 |
|---|---|---|---|
| B05 | 边界假设 | `migration-2026-09-28-witness-roles-signature-check.postgresql.sql`，函数 `pipeline_audit.evidence_signature_valid` | 上游将`wk.trust_epoch`比作当前，但不代表`c.trust_epoch`；`c.witness_key_id = ve.witness_key_id`与`c.checked_key_material_digest = wk.public_material_digest`的平等性也没有表达出来。 插入程序建立连接，但随后对元数据密钥/年龄的修改可以恢复旧检查。 指定允许的登记/过渡操作，并在改变epoch/key材料后进行负面测试。 评估在使用点检查`not_after`的必要性。 |
| B06 | 已确认的套件间隙 | §3.5；28.09 迁移赠款 | `pipeline_writer`分区仅为Witness电路制造。 整合后，在包括`SECURITY DEFINER`，`search_path`在内的所有表格和程序上检查`GRANT`/`REVOKE`，检查计划权利和直接DML。 标准：Controller DB不会通过旧的共同角色绕过。 |
| B07 | 已确认的套件间隙 | ADR和AGENT-CONTEXT； 旧快照的`accepted_intents` / `operations` | 在快照 DDL中，没有为认证的特等、选定的运输配置和CI `client_request_id`明确指定字段。 前工作v1是没有的；在**新设**基线中识别这些字段，并与准确的意向修订和规范证明字节链接；两个独立的摘要 - 类似查询必须是不同的。 |
| B08 | 已确认的套件间隙 | 报告I05和§12 | 在支持的版本API服务器上不显示UID/resourceVersion先决条件SSA，服务器强制实验室测试。 SSA PATCH 可以创建缺失对象。 请检查archive-date=中的日期值 (帮助) STATALE UID/RV，竞争删除和再创作，他人的所有权和准确的突变范围；如果没有服务器保修更新，应当关闭。 |
| B09 | 已确认的套件间隙 | 报告§5/§12，图解07 | 每种效果都没有完整的允许`NO_EFFECT_PROVEN`表。 `NotFound`，经过可能的装运，只能证明目前的缺勤情况。 对于每个协议证明，要求来源，引用Attempt，以及一个错误解释不允许盲目重试的测试。 |
| B10 | 建筑界承认的竞争风险 | PEP，撤销 Witness 密钥，信任捆绑的旋转 | 在发送前立即验证时代不会撤销已经删除的Kubernetes请求。 单独检查搬迁之间的竞争，并承诺`may_have_been_sent`，隔离的依赖绑定以及响应/超时之后的调节。 不要承诺Kubernetes 围栏或准确的一次。 |
| B11 | 已确认的套件间隙 | 迁移 `rotate_witness_trust_bundle`，视图 `bindings_pending_signature_reverification` | SQL 创建队列/ stop列表，但Controller 重新检查 工作进程 和锁定执行器尚未显示。 预定旋转后，受影响的捆绑物应保持可见，但在进行新的`valid`检查之前，不允许突变。 |

<a id="p2--доступность-эксплуатация-и-исследовательские-ворота"></a>

## P2 - 可用性、操作和研究网关

| ID | 类型 | 何处寻觅 | 风险与核查 |
|---|---|---|---|
| B12 | 已知的可用性风险 | `submit_evidence`，报告§5 | Nonce是在Controller密码验证前花费的。 虚假备案可以用尽联系人预算。 测量故障限值并恢复挑战；不要将这一风险作为违反安全规定的行为转移。 |
| B13 | 时间假设 | `statement_timestamp()`在移徙中，报告§10中的ClockPort | 在PostgreSQL中，`statement_timestamp()`捕捉SQL指令的开始，执行时`clock_timestamp()`会有所改变。 检查 `expires_at` 边框上的长命令、 窗口的服务器政策和与 ClockPort 的不一致之处；记录选定的时间点。 |
| B14 | 已知的可用性风险 | `evidence_signature_checks`历史。 | `invalid`永久禁止`valid`同样的证据。 对于加密验证器错误，恢复需要新的证据和事件程序。 `unverifiable`应可重复使用。 请检查access-date=中的日期值 (帮助) 临时错误分类。 |
| B15 | 测试脚本的操作风险 | `run-all-strict.sh` | 脚本为使用`a_prime_test_*`模板的任何名称制作`dropdb --if-exists`。 仅在孤立的PostgreSQL测试上运行，并有新的独有名称和明确的PGHOST；仅此前缀并不能保证现有的数据库是不必要的。 |
| B16 | 已确认的套件间隙 | I30报告，任务§3.9 | 没有TLA + 型号与变种，`record_planner_decision` 黄金插曲，并完成ML H2测试。 与 SQL 安全性分开检查；不将这些结果调用为图的存在。 |

<a id="продуктовые-ворота-gitops-и-масштабирования-пока-не-реализованы"></a>

## GitOps产品闸门和缩放(尚未实施)

| ID | 状态 | 负试验 |
|---|---|---|
| P01 | 拥有要求 | Argo应用`SecureWorkload` CR，A′ 1写作属于Deployment字段；启用Argo自愈，确保不会回滚A′或产生二效。 CRD以下的字段的矩阵写法。 |
| P02 | 接受意图的要求 | 2。以相同的Git修订方式取代CR，但以他人的主体`client_request_id`、目标或运输方式取代； Guard拒绝派遣。 Argo SA/签署未经释放许可即作出承诺，并不赋予他人目的的权利。 |
| P03 | 竞争力要求 | 两张Controller复制版获得一张手表事件；旧主人在失去租约和新主人同时试图发送效果后。 查查epoch/CAS，耐用`may_have_been_sent`，缺少盲目重试和诚实的UNKNOWN。 |
| P04 | 生命周期的要求 | 从 Git 中删去 CR 和 prune：在 `retain` 剖面图中，工作量是节省的；在 `decommission` 中，没有权威/防守的不删除。 终结器不会永远没有经过有文件证明的操作程序。 |
| P05 | 业务费用 | 两项工作量没有交叉影响； CRD/DB升级和回滚，backup/restore，丢失状态更新，排队超载和测量SLO。 在有希望的多组之前，分别检查两个组。 |
| P06 | 互操作性要求 | 带有自定义上游的有效DSSE信封由选定的档案库存储/检索。 链路公司单独检查其公布的外部摄入量API，而无需推定支持。 本地离线验证人拒绝在另一个payloadType，`subject`，Attempt上签名，拒绝目标，请求并撤销密钥。 |
| P07 | 一专有权要求 | KMS在签名后或回复前返回超时：重复使用相同的保存的Statement/digest字节，不会为Attempt创建第二个被接受的结果。 数据库中的字符串或Argo Halth，没有经过验证的信封，不是CI的成功。 |
| P08 | 血统要求 | 一个Git - 署名的commit/Argo跟踪标记或假修订注释不允许别人的目标。 校验放行授权 c 主，精确校正，摘要 spec，CR UID/generation，目标，运输和 `client_request_id` 发送。 |
| P09 | 地位/审计要求 | 过时的`observedGeneration`并没有为新CR赋予Argo Halth；第三方演员的Deployment变化通过单独的audit/sensor和绑定比较来跟踪。 漂流/抽象不宣布为自动证明的`Foreign`或因果作者。 |

<a id="правило-проверки-сообщений-об-ошибках"></a>

## 错误消息的校验规则

每份核查报告应包含ID、路径/线或承诺、前提、最小复制量、预期和实际结果、影响变化和拟议更正检查。 第二剂独立地复制了严肃的推论；有争议的假说在测试之前是开放的。 一次运行没有出错并不能证明所有互换的安全性。

参考主要来源：PostgreSQL 16 `CREATE FUNCTION`(安全`SECURITY DEFINER`)：https://www.postgresql.org/docs/16/sql-createfunction.html； PostgreSQL date/time 函数：https://www.postgresql.org/docs/16/functions-datetime.html； Kubernetes API概念(resourceVersion和在没有对象的情况下应用行为)：https://kubernetes.io/docs/reference/using-api/api-concepts/。
