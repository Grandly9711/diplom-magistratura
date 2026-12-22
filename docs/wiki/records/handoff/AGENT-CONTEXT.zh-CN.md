# 罐装剂上下文——管道工具TARGET A′

<details>
<summary>其他语言</summary>

[Русский](AGENT-CONTEXT.ru.md) · [English](AGENT-CONTEXT.en.md) · **简体中文**

</details>

<a id="canonical-agent-context--pipeline-tool-target-a"></a>

更新2026-09-29：所有者确认`diplom.zip`是最后一个幸存的代码档案；工作过的13 Sep PostgreSQL v1和之前的Git历史都无可挽回地丢失了。 任何将迁移合并到v1的旧指令都被目前的[`AGENT-KICKOFF.md`](../../../../handoff/ARCHIVE.zh-CN.md#agent-kickoff.md)(`03-AGENT-KICKOFF.md`在组合包中)所取代：固定已报告的失败测试，完成M0.2，建立新的绿色Git基线，后来从幸存的12 Sep 快照重建一个新的SQL基地并接受合同。 不要求与损失的v1等值。

产品要求增加了2026-09-29：在设计重建后的SQL schema或Kubernetes 适配器之前读作`ADR-2026-09-29-GITOPS-SCALE.md`。 生产A′必须通过版本定制资源与Argo CD整合，规模跨越多个Controller/worker复制品和独立的工作量。 单-工作进程，单组THESIS运行只是test/deployment配置图；在域合同或数据库表格中，它决不能有硬码单顿状态。 Argo/CRD和HA是产品使用的TARGET，没有被这个档案所执行。 首先完成M0.2和绿色基线。 生产GitOps还需要发布授权，限定于修订，摘要，主，精确目标，`client_request_id`和运输简介；这扩展了，但并不追溯性改变，THESISCLI个人签名规则。

结果格式和术语决定2026-09-29：在执行证明文件Go/SQL. 外部`VerifiedOutcomeAttestation`之前，还读作`ADR-2026-09-29-ATTESTATION-INTEROP.md`，在DSSE信封中输入Statement/v1，并带有项目控制的版本的上游，不可改变的主题，准确预期的request/target，以及判决的具体证据。 坚持精确的语句字节横跨KMS重试，并使用DSSE PAE签名；数据库中的一行不是外部验证的签名。 在新的Go/API/docs中调用独立的Kubernetes观察者`ObservationWitness`；遗留的SQL和表示`Witness`的图表参考了相同的组件。 内到Witness工具不同。 由Archivista或Chainloop进行现成的ingestion/semantic验证是一个测试目标，而不是一个已执行的兼容性保证。

使用此文件作为 implementation/review 代理的第一个上下文块。

库集成修订：2026-09-28。 此文件是2026-09-22存档副本的拟议更新；它没有声称存储器或运行时间已经更新。 所提供的28 Sep SQL测试与12 Sep 快照在PostgreSQL 16.13上运行，而不是与工作13 Sep v1对运行。 他们的计数涉及数据库元数据规则，而不是实际的Ed25519核查员或执行官的用地检查。

<a id="objective"></a>

## 目标

在选择性网络故障下，针对一个完全拥有的，命名空间的Kubernetes Deployment /container的已签名的OCI文物，实施并验证一个Guard-control delivery/recovery工作流程。

这是TARGET-A '，不是当前执行的证据。

<a id="mandatory-vocabulary"></a>

## 强制性词汇

| 任期 | 含义 |
|---|---|
| TargetSpec | 用户要求的确切目标；而不是所有权证据 |
| KubeSession | 固定在一个经核实的集群特性下，用于独特的Observe/MutateOwned/Bootstrap手柄的密封基座 |
| TargetResolution | AbsentTarget、OwnedTargetSnapshot、 外国、 含糊或不支持 |
| OwnedTargetSnapshot | 预效新读值，同时匹配先前信任的 ResourceBinding |
| BoundTarget | 活动 ResourceBinding 的验证后域投影 |
| ActionPlan | 对一项拟采取的行动的描述是不可改变的 |
| GuardDecision | 无国籍的PDP结果绑定在 摘要、 日期和有效性间隔 |
| AuthorizedCommand | 仅由允许决定创建的不透明能力 |
| Operation | 逻辑解码请求 |
| Effect | 与一个完全不可变的ActionPlan相连的带子预期外部副作用 |
| EffectAttempt | Effect的一次实际发送 |
| Receipt | 观察到API/reconciliation 结果；本身不是证据 |
| VerificationEvidence | 新的期望effect/absence/conflict权威证明 |
| ArtifactAuthorization | 无法更改的digest/signature/identity/trust-policy 1 个信任纪元判决 |

永远不要互换使用operation_id，idempotency_key和attempt_id。 复试保持相同的Effect和Plan。 重排在相同的逻辑Operation下创建新的Effect。

<a id="fixed-thesis-scope"></a>

## 固定论文范围

- 精确目标的一个逻辑所有者(产品可能运行多个Controller复制品)；2。
- a。一个经核实的Kubernetes集群身份，一次为**每个部署概况**，并有单独的能力范围会议；
- 仅命名为apps/v1 Deployment；
- 一个准确的容器；
- 仅限纯Kubernetes；
- 1。由摘要系结的文物；
- 创建并拥有SSA更新；
- 稳定所有者标记；
- 孤立 PostgreSQL 权威操作商店；
- 版本化的文物信托、折中事件和单音信任纪元；
- a。训练有素的回收Advisor作为强制性论文结果，以规则为基础的运行时间倒计时；
- `direct_mtls`和一个用户选择的第二个配置文件，`tor_exit_tls`或`tor_onion_mtls`；
- Guard，坚持预算与和解。

`i2p_destination_tls`是I2P-native 服务端点的接口扩展性演示，而不是生产论文传输。 自动删除，Helm，Skaffold，Kompose，多集群运行时间，共享所有权，生产I2P运输，PQ和匿名出处为FUTURE/OUT，除非后来接受的ADR另有说法。 配置文件由用户选择，并受授权约束。 Advisor不能选择或更改它；任何运输适配器都不得静悄悄地掉回另一条路线。 用户意图未签名于 THESIS (ADR-2026-09-28-outcome-trust，决定 3：输入 API 认证并授权发送人和记录主要、确切意图 revision/digest，运输简介和目标范围；签名的个人用户意图是 FUTURE/OUT 联 合 国 CLI。 后期的GitOps ADR需要生产放行授权验证，在Argo CD路径可以称为生产准备之前，需要安全删除政策。 它取代了这里的任何暗示，即Argo CD /CRD或水平尺度永远脱离了范围。

<a id="dependency-rule"></a>

## 扶养规则

    驱动适配器
        − 申请服务
            → 纯域核心+由使用方定义的端口
                QQ 驱动适配器

Core/application不得直接读取环境变量，文件系统，系统时钟或适配器包。 时间来自时钟。 依附线在依赖组装入口中。

<a id="safety-critical-protocol"></a>

## 安全关键协议

1. 验证并接受准确的意向修改。
2. 验证预期的存储 UUID/schema 和信任的时钟。
3. 抓取 kubeconfig 快照；获取集群身份并打开只读的会话。
4. 获取当前 ArtifactAuthorization：文物 摘要，签名人身份，signature/transparency 证据，信托政策版本和 信任纪元。 任何外出获取或信任查询都是单独的守护Effect，在网络I/O.前进行写前尝试和联系预算预留。
5. 精确的预读目标，并从可信任的商店中装入任何先前活跃的ResourceBinding。
6. 分类目标：
   - 缺席 + CreatePlan(MustBeAbsent)；
   - OwnedTargetSnapshot → UpdatePlan 只当新鲜的cluster/resource/UID/owner/container数据时
     匹配先前的主动绑定；
   - Foreign/Ambiguous/Unsupported → 在突变前否认。
7. Open为同一经验证的集群特性的单独MutateOwned会话；将精确的计划进行细细化，并计算其plan/session/precondition 摘要。
8. Guard决定使用计划，政策，预算，时钟和现状。
9. 原子持续operation/effect/attempt/decision和储备预算。
10. Revalidate executor lease/epoch，信任纪元，决定过期，时钟，能力和集群身份。
11. 在外部 I/O. 之前坚持保守的 `may_have_been_sent` 调度标记
12. 执行一个完全授权的效果。 更新必须携带UID和resourceVersion作为
    服务器强制请求先决条件；仅客户端重读是不够的。
13. 坚持回执。
14. 进行新的精确核查。
15. Create/update BoundTarget/ResourceBinding 仅来自匹配的 VerificationEvidence，从未来自
    a 单是回执。

创建使用 Kubernetes 创建。 AlreadyExists表示re-read/re-plan，决不能掉到SSA上。 更新在有条件的服务器请求中使用专用的字段管理器`force=false`，精确的突变范围以及UID加resourceVersion。 支持的Kubernetes版本必须经过符合性测试，证明 stale UID/RV 被拒绝；否则更新失败关闭。

<a id="effectattempt-rules"></a>

## EffectAttempt规则

- timeout/disconnect在可能发送后 + 不确定；
- 不确定允许Controller观察、等待和确定对所接受证据的调和； Reconcile不是Advisor动作；2。
- 目前的NotFound只证明`currently_absent`，而不是证明没有发生历史影响；
- 禁止对同一Effect进行重试，直至权威协议证据证明无效；
- 在`reconciled_absent`之后，继续需要一个新的plan/effect和Guard周期；
- (a) 允许的同一-Effect重试在相同的operation/effect下产生新的尝试；
- 每一次尝试都需要警备队作出新的决定和预算预留；
- 终端状态从不恢复到执行。

冠状FSM型：[09-effect-attempt-state.mmd](../../../../handoff/diagrams/09-effect-attempt-state.mmd)型。

<a id="capabilities"></a>

## 能力

- 观测：只读 Kubernetes访问；
- MutateOwned：create/update只精确的经授权的管理对象；
- Bootstrap：单独的显式使用大小写和RBAC。

观察永远不能引用靴子。 一个没有credential/RBAC分离的CLI旗不是能力边界。 ObserveSession和MutateOwnedSession是不同的具有证书的手柄，尽管两者都必须与相同的集群特性结合。

<a id="cluster-identity"></a>

## 集群身份

上下文名称仅为诊断性。 至少捆绑：

- 规范 API 服务端点 摘要；
- CA证书或SPKI 摘要；2。
- 可选的 kube- system UID/incarnation 信号。

在每个变异阶段前进行更新。 第一注册是明确的；突变可能不会默默地相信它所看到的第一组。

<a id="store-guarantees"></a>

## 库存担保

- 预期储存的UUID由外部提供；
- PostgreSQL被隔离在一个没有公共服务端点的管理安全区；
- mTLS带有`verify-full`，精确的`pg_hba.conf`规则和短寿命证书所标记的本金；4。
- 运行时间角色不是owner/superuser，没有DDL，DELETE或TRUNCATE权利；4。
- 存储 UUID/schema/canonicalization 版本被检查失败关闭；
- 有争议的行使用`SELECT ... FOR UPDATE`，版本CAS和部分独特的索引；
- 编译协调使用PostgreSQL lease/epoch，但只保护可访问的商店；2。
- 私钥、密码和Kubernetes证书从未存储在数据库中；
- 数据量，WAL和备份被加密；审计链导出到一个独立的WORM汇；
- `dispatch_status=may_have_been_sent`是在I/O之前实施的，并故意过度估计请求是否到达网络；
- 不得声称有确切的一次性效果或Kubernetes API围栏。

参考DDL：[操作存储目标。postgresql.sql](../../../../handoff/schema/operation-store-target.postgresql.sql)。 安全简介：[POSTGRES-SECURITY.md](../../../../handoff/POSTGRES-SECURITY.zh-CN.md)。

<a id="key-compromise"></a>

## 密钥泄露

- 怀疑和确认的妥协都因新的部署而关闭；
- 每个信任变化递增单调信任纪元；
- 停止GuardDecision/AuthorizedCommand在发送前被PEP拒绝；2。
- 受影响的活性装订物经signer/artifact授权隔离并重新验证；
- 回滚是一个新的有戒备的计划，需要独立授权的已知的摘要；2。
- 恢复信任需要independent/threshold批准；
- 使用复制的私钥签名，无法识别所有者或攻击者是否在签名。

犬械协议：[CRYPTOGRAPHY-KEY-COMPROMISE.md](../../../../handoff/CRYPTOGRAPHY-KEY-COMPROMISE.zh-CN.md)。

<a id="recovery-planning"></a>

## 恢复规划

RecoveryPolicy是一个提出行动的战略。 它从来不执行行动。 Guard队需要替候选人蒙上面具，并再次要求精确选择的计划。 执行器只接受AuthorizedCommand。

运输完成一次尝试。 禁止在适配器或装饰器内自动重试、路由开关和拖带，因为它们消耗预算并产生可观察到的效果。

训练有素的ML Advisor及其H2实验是必修论文的可交付品。 运行时间没有Advisor的安全：在`ABSTAIN`上，误差或无法使用，确定型RulesPolicy从同一套有护卫假面罩的候选人中选择，准确选择再次通过Guard。 Advisor是一个没有Kubernetes证书或DB角色的无特权的单独过程。 其行动空间仅包含`ObserveAfter(delta, observationProfile)`和`ABSTAIN`； `ESCALATE`和`ABORT`属于决定性Controller政策。 Reconcile，重试，重新计划，突变和路由选择不是Advisor动作。 记录每个候选人，Guard面具，完整的后面具行为政策分布，最终确定候选人设置的摘要，选择动作，seed/RNG，schema/policy/model版本，倒置理由和观察结果。 IPS/DR索赔还需要勘探或其他重叠；确定性0/1概率不会产生反事实支持。

Controller，执行器，Witness和Advisor是独立的过程。 具有证书的Controller、执行人和Witness有不同的证书； Advisor没有。 Witness拥有自己的私钥，只读 Kubernetes证书和`pipeline_witness` DB角色仅限于`pipeline_api.submit_evidence`；它证明了一种观察，而不是因果关系。 执行器不得创建GuardDecision，ArtifactAuthorization或自己的VerificationEvidence。 核对员对接受的证据进行分类； Witness没有设置终端状态。

<a id="witness-signature-assurance-accepted-target-not-yet-runtime"></a>

## Witness 签名保证：接受目标，尚未运行时间

- 公用Witness密钥来自在PostgreSQL(配置或KMS)外嵌入的签名信任捆绑；DB存储其被绑的摘要和密钥IDs/status的镜像，而不是信任根。
- Witness提交挑战性签名的观察。 成功的`submit_evidence`是DB对元数据和nonce的录取；2。 **这不是Ed25519核查**.
- Controller对绑定的捆绑进行精确的规范签名字节验证，并通过`pipeline_api.record_evidence_signature_check`记录结果。 DB只有在匹配的当前`valid`记录存在时，才允许活动ResourceBinding；目标DDL v2 `finalize_attempt(attempt_id, proof_ref)`必须应用该门进行基于Witness的判决(`succeeded`，观察`reconciled_absent`)；其他终端判决使用以下所列打字证明，从不使用调用器提供状态。 `proof_ref`识别出一个不可变的打字证明；对于Witness-基于它的判决解决为`verification_id`，而协议拒绝和发送前的决定则使用他们自己的证明记录。 这是一款TARGET DDL v2 API，不是目前的SQL。
- 执行者PEP独立验证签名和当前密钥status/epoch在每一次依赖于ResourceBinding的变异前，与它的外部绑定捆绑相对应。 错报拒绝发送，并造成安全事件。 即使Controller DB证书可以伪造`valid`行，也需要这种独立的使用站点检查。
- Witness密钥 撤销(`pipeline_security.revoke_witness_key`，仅限SecurityOperator) 主动隔离 其证据由该密钥签名。 计划中的捆绑旋转(`rotate_witness_trust_bundle`)取消了没有隔离的旧检查；受影响的捆绑在`pipeline_api.bindings_pending_signature_reverification`和PEP中出现，在Controller记录了当前捆绑下的新`valid`检查之前，决不能通过它们突变。
- `unverifiable`可重试； `valid` / `invalid` 每捆是最后的； `invalid`永远是决赛。
- DB中一个`SUCCEEDED`行从来就不是自己可以信赖的结果。 外部信任的文物是`VerifiedOutcomeAttestation`(而非`ExecutionReceipt`，只记录API回复)：Controller重建了判决特定证据的结果，并在证明为Witness证据时重新验证Witness签名。 它用TrustDomain `outcome_attestation`的KMS键来标注规范字节。 它约束主，意向revision/digest，运输概况，CI `client_request_id`(或预期的Operation ID)，Operation /Effect/Attempt，计划与文物摘要，cluster/resource身份，理想状态，证明类型+参考，证明信任纪元和判决。 Witness - 基于结果的附加约束 证据 摘要 + 签名 + 密钥 id，Witness 捆绑 摘要，DB `received_at` /challenge 过期。 CI和审计师核实证明书签名，预期的CI请求身份，以及证明；只有在Witness证据为证明时，他们才核查Witness签名。 每Attempt存储一份证明；如果其规范内容摘要匹配，则重试返回准确证明。 证明政策针对具体判决：成功和观察到的缺席需要有效的Witness证据；最终的预效应拒绝或Guard拒绝使用其自身的可审计证据； `attention_required`只证明升级，不能声称没有效果。 对所有最终结果采用一揽子`evidence_signature_valid`大门将拒绝合法的拒绝和升级途径。
- 边界：仅盗窃Controller DB证书不得提交可信证明或通过执行者PEP。 包括`kms:Sign`在内的全Controller妥协方案已超出范围。
- 授权器是THESIS中的`pipeline_controller`内部的一个逻辑组件；接口必须允许它以后移动到单独的进程。 同一地点没有为完全Controller捕获提供边界。
- 一个IndependentAuditor验证了规范字节和签名离线。 Witness，Controller，执行人和审计师共享金质测试矢量进行规范化。

22 Sep的迁移和修订 28 Sep的迁移 2通过 11/11 和 22/22 在`run-all-strict.sh` 下，加上三个目标变异体，在PostgreSQL 16.13 上对 **12 九月 快照 时间轴：**；他们没有被合并或运行在工作 13 Sep v1 下。 没有提供Go执行外部信任捆绑、加密验证或执行者PEP的重新检查。 变异的I31被接受(ADR-2026-09-28-outcome-trust)：只有使用时有有效签名的证据才能确立主动约束，将尝试最终确定为`succeeded`或通过该约束授权后续突变。 其他终端州使用判决特定证明。 I25 – I27仍未分配。

<a id="required-invariants"></a>

## 必要的变化因素

应用I01 – I24 和 I28 – 从 [README.md](../../../../handoff/README.zh-CN.md) 应用I31。 数字I25 – I27被故意使用，不得重新分配。 I23和I24由DDL设计，但尚未执行——参见README§4。 具体判决的`finalize_attempt(attempt_id, proof_ref)`合同同样是TARGET。 每一个代码更改，请注明：

- 受影响的不变化的身份证；
- 使用的端口；
- 状态过渡added/changed；
- 交易边界；
- unit/fake/lab证据；
- 更改为TARGET-A 或 FUTURE/OUT.

<a id="expected-response-format-for-an-implementation-agent"></a>

## 执行机构的预期反应格式

    Scope:
    Invariants:
    Current evidence:
    Proposed change:
    Ports/interfaces:
    State transitions:
    Persistence transaction:
    Tests:
    Remaining limitations:

不要推断旧的Proposed ADR文本已经执行。 在报告AS-IS前先检查code/tests。

[原始文档](../../../../handoff/AGENT-CONTEXT.md)
