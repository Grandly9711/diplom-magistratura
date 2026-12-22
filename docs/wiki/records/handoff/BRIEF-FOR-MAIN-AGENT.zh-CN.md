# 主要代理人任务：签名验证证据和剩余工作

<details>
<summary>其他语言</summary>

[Русский](BRIEF-FOR-MAIN-AGENT.ru.md) · [English](BRIEF-FOR-MAIN-AGENT.en.md) · **简体中文**

</details>

<a id="задание-основному-агенту-проверка-подписи-evidence-и-оставшиеся-работы"></a>

来自13.09的**澄清 29.09.2026：**工作v1和前Git的故事都无可挽回地丢失了。 `diplom.zip`是最后一个剩下的代码档案。 以下关于"与v1合并"的3.1起点已经过时：先是执行目前的[`AGENT-KICKOFF.md`](../../../../handoff/ARCHIVE.zh-CN.md#agent-kickoff.md)(一般包件中的`03-AGENT-KICKOFF.md`：红色测试 → M0.2 → 新的绿色Git基线)，然后是保存的快照 12.09上的**创建新的基本计划**和与新测试的合同。 对丢失的v1进行精确检查无法通过比较文件来恢复。 以下建筑解决方案作为目标要求保留，而不是作为已经执行的功能保留。

**29.09所有者关于工业道路的决定：** `ADR-2026-09-29-GITOPS-SCALE.md` 优于Argo CD，CRD和水平尺度的旧`FUTURE/OUT`标记。 在M0.2和基线之后，设计`SecureWorkload` /status，是Deployment领域唯一一个编剧，发布授权，prune/finalizer和范围keys/epoch/CAS **在此之前**的新型基础SQL电路。 单-工作进程配置是部署参数。 对于生产准备的应用程序，请检查两个Controller /worker复制件，多份工作量，在可能发送效果后故障，upgrades/restore和负载。 这是一个新目标，而不是描述完成的Go或SQL。 奢侈品和多组需单独接受。

**澄清结果和术语29.09：**将`ADR-2026-09-29-ATTESTATION-INTEROP.md`应用到10 – 11：内置至Statement/v1 + DSSE进行外部验证；分离`predicateType`和电路，未变换有效载荷进行重试KMS，对subject/target/attempt/request.进行负试验 在新的Go代码中，一个独立观察者称为`ObservationWitness`；历史上的SQL `witness_*`没有机械地更名为。 常规Argo签署或追踪标记都未获得放行许可，即不提供本金。

日期：2026-09-28。 背景：`AGENT-ONBOARDING-PROMPT.md`，`DELTA-BRIEF-FOR-SECOND-AGENT.md`，`pipeline-tool-A-prime-synchronized-2026-09-28.md`(第二次代理报告，更正)。 Markup：`[П]` –通过运行或读取文件检查，`[В]` – 输出，`[О]` – 评估。

<a id="1-решение-владельца-записать-в-adr-и-agent-contextmd"></a>

## 1. 所有人的决定(以ADR和AGENT-CONTEXT.md写)

**签名验证 Witness：多级，使用点，对固定的公钥。**被选为最接近工业实践：这就是Sigstore Policy-controller，Kyverno和TUF客户验证签名的方式。 根据信任根，在作出决定的地方对签名进行核查，该签名与正在核查的数据不在同一存储库内。

1. **信任根关闭DB。** 公钥 Witness 带有一个签名信任包(配置或KMS )。 `store_metadata.witness_trust_bundle_digest`只存储其摘要。 `witness_keys`是链接镜像和撤销，不是关键源。
2. **Controller**通过`pipeline_api.record_evidence_signature_check`验证签名并记录结果。 `valid`只有在检查与固定捆绑相对时才被接受。
3. **BDB 数据库** 不允许活动 `ResourceBinding` (和在 DDL v2 - 还有 Witness - 依赖 `succeeded` 或观察到的 `reconciled_absent`) 不写 `valid` 同一地点 `signed_content_digest` 当前的有效密钥 信任纪元 和当前捆绑。 撤销 键或捆绑更改从旧的检查中去除电源。
4. **执行者PEP**在任何基于约束的突变之前，**刚开始**检查Witness的签名，以从固定捆绑中找到这个绑定密钥的证据。 错配：拒绝调度和安全事件。 因此，即使是通过Controller账户泄漏的伪造的核查线也不会改变别人的目标。
5. **审计师。**检查`signature_ref`的离线签名，并公布了用于加农化的测试矢量。

拒绝：Ed25519在PostgreSQL内部检查。 在pgcrypto Ed25519中，标注为待腐的pgsodium Supabase。 pg_ed25519和plpython3u是攻击表面的特有或无保障延伸。 在受控PostgreSQL中，它们往往不能安装，即这个选项打破了可移植性。

Irrevocable Birginel：完整地捕捉Controller过程及其非模型密钥。 缓解 – 执行人和审计人由固定的公钥独立核查。

效率：Ed25519检查费用微秒。 无法验证只将这一尝试翻译为`INDETERMINATE`或`ATTENTION_REQUIRED`。 主要的操作风险是Witness，Controller与执行者之间的划线差异。 它被一个单一的普通库封存，该库包含在`check`中的光子化和金质测试矢量。

接收的无变体I31(ADR-2026-09-28-outcome-trust)； I25 – I27 不使用：创建主动装订和`SUCCEEDED`需要在此尝试和目标的证据上签名Witness；下一次装订的突变则需要重复装订与实际固定捆绑的签名验证证据。 随着撤销，绑定键会转到隔离，计划中的旋转仍然留在数据库中，但直到重新检查才可供突变使用。

<a id="2-что-уже-сделано-и-проверено"></a>

## 2. 已经做了什么 已经核实了

运行于PostgreSQL 16.13 vs。快照 方案 **从12.09**(不工作v1 from 13.09 )。 复制 – `run-all-strict.sh`(由第二代理商编写：不抑制错误，仅可支配数据库`a_prime_test_*`，变种者仅因预期原因计算)，然后是`run-mutants.sh`。 日志 - `RUN-LOG-strict.txt`，`MUTANT-LOG-strict.txt`，`MUTANTS-LOG.txt` (中文(简体) )。 先前的`run-all.sh`已删除：`grep ... || true`可能已经掩盖了迁移错误。

| 档案。 | 结果 |
|---|---|
| `migration-2026-09-22-witness-freshness` | 应用；首次执行；首次执行 |
| `migration-2026-09-28-witness-roles-signature-check`，审计2 | controller/executor/witness角色为Witness - 连续；`evidence_signature_checks`的历史(`unverifiable`可以重复，`valid` / `invalid`是捆绑的终极，`invalid` - 永远)；固定摘要信任捆绑；上游`evidence_signature_valid`；绑定时触发； `revoke_witness_key`带有原子隔离； `rotate_witness_trust_bundle` 不包含隔离和`bindings_pending_signature_reverification`队列；`witness_trust_events` 日记；赠款 |
| `test-2026-09-22-witness-freshness` | 11/11，添加过期的挑战测试 |
| `test-2026-09-28-signature-check` | 22/22 |
| 变异体 | 三者皆杀：无捆绑门，无隔离在撤销，无`invalid`的终局。 |

在运行过程中发现并更正了：
- `gen_random_bytes`(pgcrypto)在固定的`search_path`函数中不可见 ~ 从`gen_random_uuid()`中不见；pgcrypto 依赖被移除。
- 在22.09测试中，`test_log`日记在`SET ROLE`下不可用；R1测试试图将仅附加的`artifact_authorizations` → 重写为短命的授权。
- 基本方案允许每对`(operation_id, evidence_id)`记录一个`verification_evidence`：每对Witness的观察都需要自己的证据对象。 这是正确的，但应反映在DATA-DICTIONARY中。
- Bootstrap 快照 12.09 落在所有者身份的更改上 - 序列 - 这是第二个代理商关于运行13.09的**确认**信息。 使用校正的靴子夹

<a id="3-что-осталось-сделать-по-порядку"></a>

## 3. 临Τぐ或璶暗m2

1. 来自13.09的**重建Go基线后的基线。**工作进程v1丢失。 使用幸存的快照 12.09和接受的合同作为输入，在`validate_active_binding`中重新确定所有权和新鲜度检查，然后调整22/28.09迁移。 写一个新的全兼容套件，与Witness测试一起运行在一次性的PostgreSQL上，并附加一个日志。 指出这一结果是因为新的重建，而不是损失的v1的同等副本。
2. **Go：检查使用点。** Witness，Controller和执行器的加农化与核查通用图书馆。 下载签名的信任包并检查 摘要 与 `store_metadata`。 在绑定突变前重新测试执行器PEP。 测试：检查线直接在数据库中伪造 ^ 执行者拒绝发送。
3. **DDL v2：`advance_dispatch` 和 `finalize_attempt(attempt_id, proof_ref)` 键。** `proof_ref` 表示一个不可改变的打字证明；对于Witness，它包含`verification_id`。 程序按判决类型(如第2页中的证明)检查依据。 10：用于`succeeded`并观测到的`reconciled_absent`，`pipeline_audit.evidence_signature_valid`；用于`failed_no_effect`，最终协议证明；终端状态从未从调用参数中取出。 在`invalid`中，尝试仍然是`INDETERMINATE`，事件被写成安全事件，新的ObservationRequest通过一个正常的循环被写成。
4. **撤销 键和捆绑的旋转 - SQL 制成(2 修订)，左：** Witness SecurityOperator的关键登记程序； Controller 是 `bindings_pending_signature_reverification` 重新检查任务； 执行器PEP拒绝从队列中绑定；e2e测试"有主动绑定的撤销 → 隔离 → PEP 不发生突变"。
5. 在37表格的控制器和执行器上的**其他权利的分离 `pipeline_writer`**。 28.09迁移只为Witness电路分割权利。
6. **威胁模式，21计划。**账户泄漏`pipeline_witness`：数据库中接受证据，但未经有效核实不提供约束力。 Nonce燃烧：假冒存档废物质疑和联系预算为DoS，而非安全违规。
7. **图：**
   - 05和24 – `submit_evidence`之后：Controller检查签名 → `record_evidence_signature_check` → 调试器 执行器 PEP 在突变前重新测试
   - 17 — ER `EVIDENCE_SIGNATURE_CHECKS`;
   - 15 - I31和试验；
   - 21 - 见第30段。 6;
   - 11 - Witness在单独的区间，如01计划。
8. **文件：**
   - README - I31(通过，ADR-2026-09-28-outcome-trust)和提及ADR；
   - `AGENT-CONTEXT.md` - 地位 Advisor(强制性文凭结果，可选运行时间依赖性)，I2P作为演示简介，不变量范围；
   - DATA-DICTIONARY是一个新的表格和程序。
9. **机器试验文物：** TLA + `NoBlindRedispatch` 带有任意的Advisor + 带有反例的变种体。 `record_planner_decision`；黄金插曲。

<a id="4-решения-владельца--приняты-2809-adr-2026-09-28-outcome-trustmd"></a>

## 4. 所有者的决定 -- -- 由28.09(`ADR-2026-09-28-outcome-trust.md`)通过

- **I31号接受。** 措辞见ADR。
- **`VerifiedOutcomeAttestation`.** 签名 KMS 在TrustDomain `outcome_attestation`中，仅在检查打字底部(包括签名 Witness 用于Witness - 依赖性判决)后才发布，在Attempt上不超过一次认证。 在摘要内容上发布idepoent。
- 需要**用户意向签名 - FUTURE/OUT.**认证、授权和主要记录、审计和摘要。
- **授权器是Controller的逻辑组件。**

添加到任务列表 §3：

10. **表`outcome_attestations`和记录程序。** 保存次数不超过一个
    Attempt认证。 程序检查终端状态和符合性证明类型
    `succeeded`和观测到的`reconciled_absent`需要适当的
    `evidence_signature_valid(verification_id)`; `failed_no_effect`可能需要一个最终
    协议证明，`denied` - GuardDecision，`cancelled` - 发送前的记录注销；2。
    `attention_required`只检测到升级，不批准NO_EFFECT。 当然
    每个终端判决的Witness签名要求是错误的。 测试：不允许
    没有有效证据，没有证明他人的企图，或者没有两个不同的结果。
    Attempt；没有Witness证据的诚实拒绝仍然是可能的。
11. **Go：认证的发放与核查。** ADR中的卡通内装物(包括主，
    摘要 意向，运输，预期CI `client_request_id`或预发
    `operation_id`，`received_at` / `expires_at`为Witness证据，KMS为`Sign`。
    CI 插件和审计员的离线验证器。 在有签名的情况下检查两个签名
    Witness证据；对其他判决，要检查Controller的打字底和签名。
    负测试：一次异形尝试，第二次与摘要相同，但进行外国CI查询。
    假`SUCCEEDED`没有认证，在KMS失败后重复。 仅于
    保存并返回 签名验证；当 摘要 匹配时，返回相同的字节。

[原始文档](../../../../handoff/BRIEF-FOR-MAIN-AGENT.md)
