# 架构决策与测试记录

<details>
<summary>其他语言</summary>

[Русский](records.ru.md) · [English](records.en.md) · **简体中文**

</details>

这里收录了注明日期的架构决策、测试报告和项目交接材料。每篇文章均附有原始文件链接，供读者按当时的版本核实结果。

<a id="documents"></a>

## 文档

| 文档 | 原始路径 |
|---|---|
| [A′. 来源、威胁建模和审查任务](records/aprime-agent-handoff/context/original-handoff.zh-CN.md) | `aprime-agent-handoff/context/original-handoff.md` |
| [A′的当地安全检查](records/aprime-agent-handoff/payload/docs/security-local.zh-CN.md) | `aprime-agent-handoff/payload/docs/security-local.md` |
| [ADR - 独立观察员的成果格式和名称](records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md) | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md` |
| [ADR — Argo CD，清洁建筑和 A′ 缩放](records/handoff/ADR-2026-09-29-GITOPS-SCALE.zh-CN.md) | `handoff/ADR-2026-09-29-GITOPS-SCALE.md` |
| [ADR：PostgreSQL调度闸门及预定录取变更。](records/handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.zh-CN.md) | `handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.md` |
| [ADR – 套件界限和分阶段执行](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md) | `handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` |
| [执行者政策来源 v1——执行概况。](records/handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.zh-CN.md) | `handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md` |
| [持久性消费 撤销 检查点(8 11月 2026 )](records/handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.zh-CN.md) | `handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.md` |
| [Quiescent 楼层授权恢复和化身切割](records/handoff/ADR-2026-11-08-FLOOR-REINCARNATION.zh-CN.md) | `handoff/ADR-2026-11-08-FLOOR-REINCARNATION.md` |
| [独立楼层管理机构和地方检查点恢复](records/handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.zh-CN.md) | `handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.md` |
| [matching/selection执行情况简介](records/handoff/ADR-2026-11-08-OBSERVATION-MATCHING.zh-CN.md) | `handoff/ADR-2026-11-08-OBSERVATION-MATCHING.md` |
| [输入的已观测到的缺失建议书和交易选择配置](records/handoff/ADR-2026-11-08-OBSERVATION-SELECTION.zh-CN.md) | `handoff/ADR-2026-11-08-OBSERVATION-SELECTION.md` |
| [合格观察-缺勤终端消费者](records/handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.zh-CN.md) | `handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md` |
| [在明确时间进行离线观察-缺失核查](records/handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.zh-CN.md) | `handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md` |
| [在KMS之前产生结果授权和确切的有效载荷冻结](records/handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.zh-CN.md) | `handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md` |
| [成果签署：明确OpenBao过境概况](records/handoff/ADR-2026-11-08-OUTCOME-KMS.zh-CN.md) | `handoff/ADR-2026-11-08-OUTCOME-KMS.md` |
| [成果编制概况](records/handoff/ADR-2026-11-08-OUTCOME-PREPARATION.zh-CN.md) | `handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md` |
| [一枪钉住HTTPS送货给有栅栏的消费者](records/handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.zh-CN.md) | `handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.md` |
| [撤销事件 – 签署离线信任状态(8 11月 2026)。](records/handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.zh-CN.md) | `handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md` |
| [遗留的Jenkins能力分离](records/handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.zh-CN.md) | `handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md` |
| [边界v2 信任状态趋同](records/handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.zh-CN.md) | `handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.md` |
| [罐装剂上下文——管道工具TARGET A′](records/handoff/AGENT-CONTEXT.zh-CN.md) | `handoff/AGENT-CONTEXT.md` |
| [主要代理人任务：签名验证证据和剩余工作](records/handoff/BRIEF-FOR-MAIN-AGENT.zh-CN.md) | `handoff/BRIEF-FOR-MAIN-AGENT.md` |
| [副驾驶任务：盘点Kubernetes发电机指令(G02，01.10.2026)。](records/handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.zh-CN.md) | `handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.md` |
| [所有者的决定：Proposed → Cancelled](records/handoff/DECISION-owner-proposed-cancellation-2026-10-26.zh-CN.md) | `handoff/DECISION-owner-proposed-cancellation-2026-10-26.md` |
| [合同草案 `SecureWorkload` v1alpha1，外地所有权和scope/epoch](records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md) | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` |
| [A′. 来源、威胁建模和审查任务](records/handoff/HANDOFF-AGENT-2026-11-19.zh-CN.md) | `handoff/HANDOFF-AGENT-2026-11-19.md` |
| [以 回滚 创建 Dispatch 权限](records/handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md` |
| [Dispatch管理局独立锚点无法进入并重新启动](records/handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.md` |
| [工作 Docker 中具有独立锚的代理 v2](records/handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.md` |
| [恢复独立锚地Dispatch管理局](records/handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.md` |
| [创建失败并重新启动连续性登记册](records/handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.md` |
| [备份和恢复连续性登记册](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.md` |
| [业务连续性登记册计划备份](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.md` |
| [代理v3和持续登记册(Docker)](records/handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md` |
| [重新启动工作注册并通过代理 v3 创建](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.md` |
| [恢复Docker的连续性工作登记册](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md` |
| [在工作的 Docker 循环中创建保护](records/handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.md` |
| [物理切换 OperationStore 至 strogled 的 PostgreSQL 备用](records/handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md` |
| [OperationStore恢复后开启Dispatch管理局新时代。](records/handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.md` |
| [创建范围的正常重新启动](records/handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.md` |
| [OperationStore 恢复期间创建保护](records/handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.zh-CN.md) | `handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.md` |
| [A′状态，于11 11月 2026](records/handoff/PROJECT-STATUS-2026-11-11.zh-CN.md) | `handoff/PROJECT-STATUS-2026-11-11.md` |
| [OperationStore回收围栏——拟议决定](records/handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.zh-CN.md) | `handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md` |
| [离线根和受限制的拒绝出版商——拟议决定](records/handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.zh-CN.md) | `handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md` |
| [运行 Pod 剖面图 v2 – 拟议的决定和合同 diff](records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.zh-CN.md) | `handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md` |
| [A′威胁模型 — 采用保护计划，22.10.2026](records/handoff/THREAT-MODEL-2026-10-22.zh-CN.md) | `handoff/THREAT-MODEL-2026-10-22.md` |
| [经审计的A′运输](records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md` |
| [未来接受矩阵](records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.md` |
| [在新的Debian 13部署](records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md` |
| [通过原生I2P对A′的端到端接受。](records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md` |
| [转至重新安装](records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.md` |
| [通过Tor出口接收A′](records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.zh-CN.md) | `handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md` |
| [主要代理人任务：签名验证证据和剩余工作](records/handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.zh-CN.md) | `handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.md` |
