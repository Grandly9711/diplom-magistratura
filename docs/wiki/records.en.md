# Architecture decisions and test records

<details>
<summary>In other languages</summary>

[Русский](records.ru.md) · **English** · [简体中文](records.zh-CN.md)

</details>

These dated decisions, reports and project handover materials document the work at the stated revision. Each article links to its original for checking the reported results.

<a id="documents"></a>

## Documents

| Documents | Original path |
|---|---|
| [A′. Sources, Threat Modeling and Review Task](records/aprime-agent-handoff/context/original-handoff.en.md) | `aprime-agent-handoff/context/original-handoff.md` |
| [Local security checks for A′](records/aprime-agent-handoff/payload/docs/security-local.en.md) | `aprime-agent-handoff/payload/docs/security-local.md` |
| [ADR - Results format and name of independent observer](records/handoff/ADR-2026-09-29-ATTESTATION-INTEROP.en.md) | `handoff/ADR-2026-09-29-ATTESTATION-INTEROP.md` |
| [ADR – Argo CD, Clean Architecture and A′ Scaling](records/handoff/ADR-2026-09-29-GITOPS-SCALE.en.md) | `handoff/ADR-2026-09-29-GITOPS-SCALE.md` |
| [ADR: PostgreSQL dispatch gate and scheduled admission change](records/handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.en.md) | `handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.md` |
| [ADR – Package boundaries and phased implementation](records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md) | `handoff/ADR-2026-10-22-PACKAGE-LAYOUT.md` |
| [Executor policy source v1 — implementation profile](records/handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.en.md) | `handoff/ADR-2026-11-07-EXECUTOR-POLICY-SOURCE.md` |
| [Persistent consumer revocation checkpoint (8 November 2026)](records/handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.en.md) | `handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.md` |
| [Quiescent floor-authority restore and incarnation cutover](records/handoff/ADR-2026-11-08-FLOOR-REINCARNATION.en.md) | `handoff/ADR-2026-11-08-FLOOR-REINCARNATION.md` |
| [Independent floor authority and local checkpoint restore](records/handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.en.md) | `handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.md` |
| [Observation matching/selection implementation profile](records/handoff/ADR-2026-11-08-OBSERVATION-MATCHING.en.md) | `handoff/ADR-2026-11-08-OBSERVATION-MATCHING.md` |
| [Typed observed-absence proposal and transactional selection profile](records/handoff/ADR-2026-11-08-OBSERVATION-SELECTION.en.md) | `handoff/ADR-2026-11-08-OBSERVATION-SELECTION.md` |
| [Qualified observed-absence terminal consumer](records/handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.en.md) | `handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md` |
| [Offline observed-absence verification at an explicit time](records/handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.en.md) | `handoff/ADR-2026-11-08-OFFLINE-OUTCOME-VERIFY.md` |
| [Outcome authority and exact payload freeze before KMS](records/handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.en.md) | `handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.md` |
| [Outcome signing: explicit OpenBao Transit profile](records/handoff/ADR-2026-11-08-OUTCOME-KMS.en.md) | `handoff/ADR-2026-11-08-OUTCOME-KMS.md` |
| [Observed-absence outcome preparation profile](records/handoff/ADR-2026-11-08-OUTCOME-PREPARATION.en.md) | `handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md` |
| [One-shot pinned HTTPS delivery into a fenced consumer](records/handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.en.md) | `handoff/ADR-2026-11-08-TRUST-STATE-DELIVERY.md` |
| [Revocation event → signed offline trust state (8 November 2026)](records/handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.en.md) | `handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md` |
| [Legacy Jenkins capability separation](records/handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.en.md) | `handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md` |
| [Bounded v2 trust-state convergence](records/handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.en.md) | `handoff/ADR-2026-11-10-BOUNDED-TRUST-STATE-CYCLE.md` |
| [Canonical agent context — pipeline-tool TARGET A′](records/handoff/AGENT-CONTEXT.en.md) | `handoff/AGENT-CONTEXT.md` |
| [Principal agent assignment: signature verification evidence and remaining work](records/handoff/BRIEF-FOR-MAIN-AGENT.en.md) | `handoff/BRIEF-FOR-MAIN-AGENT.md` |
| [Copilot task: inventory of Kubernetes generator commands (G02, 01.10.2026)](records/handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.en.md) | `handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.md` |
| [Owner's decision: Proposed → Cancelled](records/handoff/DECISION-owner-proposed-cancellation-2026-10-26.en.md) | `handoff/DECISION-owner-proposed-cancellation-2026-10-26.md` |
| [Draft contract `SecureWorkload` v1alpha1, field ownership and scope/epoch](records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.en.md) | `handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.md` |
| [A′. Sources, Threat Modeling and Review Task](records/handoff/HANDOFF-AGENT-2026-11-19.en.md) | `handoff/HANDOFF-AGENT-2026-11-19.md` |
| [Block Create with rollback Dispatch Authority](records/handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md` |
| [Inaccessibility and restart of the Dispatch Authority independent anchor](records/handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-AVAILABILITY-2026-11-12.md` |
| [Proxy v2 with independent anchor in working Docker](records/handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.md` |
| [Restoration of the independent anchor Dispatch Authority](records/handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.md` |
| [Create Failure and Restart the Continuity Register](records/handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-AVAILABILITY-2026-11-12.md` |
| [Backup and Restore the Continuity Registry](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-2026-11-12.md` |
| [Planned backup of the working continuity registry](records/handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.md` |
| [Proxy v3 and the Continuity Registry in Docker](records/handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md` |
| [Restart the Work Registry and Create through proxy v3](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTART-2026-11-12.md` |
| [Restoration of the Continuity Work Registry in Docker](records/handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md) | `handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md` |
| [Protected Create in the working Docker loop](records/handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.md` |
| [Physically switching OperationStore to straggled PostgreSQL standby](records/handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md` |
| [Opening of a new era of Dispatch Authority after OperationStore restoration](records/handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-RECOVERY-2026-11-11.md` |
| [Regular restart of the Create scope](records/handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-RESTART-2026-11-11.md` |
| [Create protection during OperationStore recovery](records/handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.en.md) | `handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.md` |
| [State of A′ at 11 November 2026](records/handoff/PROJECT-STATUS-2026-11-11.en.md) | `handoff/PROJECT-STATUS-2026-11-11.md` |
| [OperationStore recovery fence — proposed decision](records/handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.en.md) | `handoff/PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.md` |
| [Offline root and constrained deny publisher — proposed decision](records/handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.en.md) | `handoff/PROPOSED-ADR-2026-11-09-ROOT-CUSTODY.md` |
| [Running Pod profile v2 — proposed decision and contract diff](records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.en.md) | `handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.md` |
| [A′ threat model – adopted protection plan, 22.10.2026](records/handoff/THREAT-MODEL-2026-10-22.en.md) | `handoff/THREAT-MODEL-2026-10-22.md` |
| [A′ transport under audited revision](records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md` |
| [Future acceptance matrix](records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.md` |
| [Deployment on the new Debian 13](records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md` |
| [End-to-end acceptance of A′ via native I2P](records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.md` |
| [Transfer to reinstallation](records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.md` |
| [Receiving A′ via Tor exit](records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.en.md) | `handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.md` |
| [Principal agent assignment: signature verification evidence and remaining work](records/handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.en.md) | `handoff/witness-signature-check-2026-09-28/BRIEF-FOR-MAIN-AGENT.md` |
