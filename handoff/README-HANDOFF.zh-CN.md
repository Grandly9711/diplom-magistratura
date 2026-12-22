# 初始架构的重建

<details>
<summary>其他语言</summary>

[Русский](README-HANDOFF.md) · [English](README-HANDOFF.en.md) · **简体中文**

</details>

[概览](../README.zh-CN.md) · [模块目录](../docs/wiki/modules.zh-CN.md)

该历史指南串联了留存的 CLI 快照、数据库重建与 GitOps 决策。命令是否适用取决于其日期和修订版。

**如何解读结果**

复现历史实验应使用记录的提交。新开发应查阅当前包目录和迁移目录。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 决定主体 | 命令只获取其角色所具备的权限。架构图分别标出请求方、见证方及结果消费方。 |
| 版本与支持证据 | 架构决策描述要求。代码及指定版本的验证记录可确认实现状态。 |

实现 · [ADR-2026-10-22-PACKAGE-LAYOUT.md](../docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.zh-CN.md)

检查或样例 · [ARCHIVE.md](ARCHIVE.zh-CN.md)

[术语定义](../docs/wiki/entities.zh-CN.md#identifiers) · [流程](../docs/wiki/workflows.zh-CN.md#layers)

<a id="record"></a>

<a id="передача-основному-агенту--28092026"></a>

## 转让给主要代理人 - 28.09.2026

29.09.2026最新消息：13.09工作v1和之前的Git故事失传。 新的[`AGENT-KICKOFF.md`](ARCHIVE.zh-CN.md#agent-kickoff.md)(`03-AGENT-KICKOFF.md`在整体包件中)列出了目前的顺序：红色测试 → M0.2没有两个`update-context` → 新绿色Git基线 → 单独的重建SQL。 如果旧任务与当前顺序有矛盾，则适用此顺序。 `diplom.zip` Archive是该代码的最后一张快照。

从共享软件包(或本文件夹旁边的[`AGENT-KICKOFF.md`](ARCHIVE.zh-CN.md#agent-kickoff.md))的`ADR-2026-09-29-GITOPS-SCALE.md`，`ADR-2026-09-29-ATTESTATION-INTEROP.md`，和`03-AGENT-KICKOFF.md`开始，然后是`ADR.md`，`AGENT-CONTEXT.md`，`BRIEF-FOR-MAIN-AGENT.md`，和`ARCHITECTURE-REPORT.md`。 新的ADR将Argo CD /CRD和水平缩放从旧的`FUTURE/OUT`翻译为强制的**文凭之后的产品目的**，同时也定义了垂直的GitOps文凭。 一体化和HA尚未实施。 单节点的THESIS运行只允许作为剖面图；新的SQL电路不能成为全局单子。 新的ADR验证方式采用内到Statement/v1+DSSE并命名为`ObservationWitness`；旧的SQL`witness_*`和历史图表保存完好，与Archivista/Chainloop的现成兼容性尚未测试。 `witness-signature-check-2026-09-28/`文件夹包含SQL迁移，测试和严格的脚本。 它的`BRIEF-FOR-MAIN-AGENT.md`是历史复制品；在此README旁边应用更新的文件。

被测试者的边界：PostgreSQL 16.13，11/11 和22/22 三个变种——在快照计划上。12.09。 本套装中没有13.09的v1。 Go - 签名验证，执行者PEP，`finalize_attempt(attempt_id, proof_ref)`和`VerifiedOutcomeAttestation`仍为TARGET。 不要认为SQL集是现成的向工作v1迁移。
