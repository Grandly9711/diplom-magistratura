# ADR：PostgreSQL调度闸门及预定录取变更。

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-10-15-ADMISSION-CHANGE-GATE.ru.md) · [English](ADR-2026-10-15-ADMISSION-CHANGE-GATE.en.md) · **简体中文**

</details>

<a id="adr-postgresql-dispatch-gate-и-плановая-смена-admission"></a>

日期：15.10.2026。 现状：**由所有者为 TARGET A′ 采用；未执行**。 `333f2d4`数据库和记录合同协议。 5.7. 业主在讨论了各种备选办法、暂停限制和UNKNOWN的可用性限制之后接受了拟议的程序。

<a id="принятое-решение"></a>

## 通过的决定

第一个剖面图使用**向权威的 PostgreSQL 商店发送消息门**来阻止新的安全货运。 对于预定的更改，由[协议 编。 5](../../../../handoff/ARCHIVE.zh-CN.md#b3-admission-change-protocol-implementation-2026-10-15.md)接收：关上大门，获得足够完成P0整个后期设置和连续性基础，更改和合格P1，然后单独允许续订。

这是通过一个目标机制和程序，包括描述的可用性损失。 它为**不接受稳定的实际基础。**表示B3，不创建issuer/verifier，也不表示通过大门。

<a id="механизм-паузы"></a>

### 暂停机制

- Gate 以可持续方式储存在PostgreSQL中，有一个版本/时代和一个经过验证的区域。 所有Controller /Executor复制品都使用一个权威的协调程序。 本地的 工作进程 设置不会取代此状态。
- 新的marker/dispatch记录的解析情况在与记录相同的交易中进行核查，加上目前的scope/claim/epoch/CAS.闭门禁止这种记录；较早开始的B3释放时也会在承诺时检查闸门。 执行器重复在I/O. 之前使用- 插入测试
- 关闭正经历重新开始，工作进程变化。 旧的命令/版本在重新开放后没有获得新的发送权限；新允许的周期需要它的Plan /Effect/Guard，并按照现行规则进行标记。
- 第一个程序的区域是**一个经核实的集群A′的所有区域**。 它是其ControlDomain/Placement上的一个协调障碍，而不是适用于所有集群的全球单吨线。 关闭大门后，可以继续进行监测和收集证据。

<a id="порядок-смены-admission"></a>

### 变更录取程序

1. 关闭所有受影响地区新的marker/dispatch和B3释放。
2. 安装完整的后置，包括后-PEP查询，没有足够完成证明的/released终端Attempt，以及其他存储的旧请求。
3. 请检查access-date=中的日期值 (帮助) **两者**基础：完成每个物理请求，以及有效的P0从早期标记到排水的连续性。 只有一起才能拿到通常的排水证书。
4. 在关闸时，更改剖面图，并为每个有效的backend/route 限定最终P1，并配有AR-02 /K18规则和其他备战门。
5. 根据当前版本进行单独的允许的续展过渡。 证书本身不能免除持有，也不能允许重试。 启用B3需要您亲自通过它的所有门。

PostgreSQL门协调未来A′业务。 它不撤销已经通过PEP的请求，也不保护Kubernetes API不被逾期适用。 这种请求在较晚阶段保留，直到完成有充分的理由为止。

<a id="принятая-цена-доступности-и-границы"></a>

## 接受的提供价格和边界

如果至少有一项可能迟交的请求没有完成证明，则对A′集群的所有地区，通过这一程序更改接纳的预定时间都被禁止。 在第一个简介中 **无** 自动释放 超时，过期 租约停止(停止) 工作进程，撤销 RBAC 或当前 快照 Witness。 如果无法取得证据，锁可以无限。

该平台可以以其权利紧急改变配置；这是在被接受的K19上的事件：SuspendedUntrusted，关闭dispatch/B3，持有保留且没有自动打开。 对于受到影响的间隔，前次安全性不予批准。 回收C5/Q6仍然是单独的协议。

允许作为大门以外的一种操作措施关闭执行者。 单独的写网关，停止缩小区域，后期设置的互操作性改变和独立的stop/fencing证明是未来的解决方案。 K17仍然被拖延。 K15 /AR-02，K16，K18和K19没有削弱。

<a id="основание-и-незакрытая-приёмка"></a>

## 接受的根据和非公开

解决方案符合[ADR 缩放](ADR-2026-09-29-GITOPS-SCALE.zh-CN.md)：权威的PostgreSQL，范围密钥，多个工作进程，epoch/CAS和标注I/O.，澄清了[合同编辑。 5.7](DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)的公认要求和双方考虑的候选人程序。 本节的合同和审查员的要求仍然有效。

打开：具体 port/SQL 计划和赠款，真正的障碍系列化，独立 B09 proofs/verifiers，profile/route 信托、钟表合同 B13，platform/runtime 执行和恢复。 既不接受DB - field `valid`，也不接受匹配指纹，而不接受自足基数。

AC-01...15，CT-01...07 和 B3-01...14 – **NOT RUN** 执行《公约》。 B3关机。 接下来的安全切换是范围化的gate/store边界规格和负近标，定时和重启的例；然后模型检查与实际的PostgreSQL/PEP/API门分开核算。

准确确定解决方案和文件检查 - [发件](../../../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-postgresql-dispatch-gate-2026-10-15.md)。

[原始文档](../../../../handoff/ADR-2026-10-15-ADMISSION-CHANGE-GATE.md)
