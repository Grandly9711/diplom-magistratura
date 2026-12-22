# A′状态，于11 11月 2026

<details>
<summary>其他语言</summary>

[Русский](PROJECT-STATUS-2026-11-11.ru.md) · [English](PROJECT-STATUS-2026-11-11.en.md) · **简体中文**

</details>

<a id="состояние-a-на-11-ноября-2026"></a>

总结点在OperationStore恢复保护前掌握执行情况和结果。 快照的全面实施和初步证据载于`a09d5e1035783722737badddf0015030fe099c98`。 [证据目录](../../../../handoff/ARCHIVE.zh-CN.md)

- Release授权，接纳，和Guard都与行动的确切背景有关。 执行器v2允许您在创建前发送单个文件。
- ObservationWitness使用单独的证书。 选定的观察Pod与结果相关。 KMS标志固定字节，独立消费者重复验证检查。
- 信任状态的发布由撤销处理。 中继和消费者按时间表对Docker作出确认的修订。 外层保护当地检查点与回滚。
- Docker的调度器检查了Witness和TLS的注册截止日期。 在单独的测试环境上，在续约后交付，完成中断的开关，并在两个链子过期后重新发布。 在操作电路中，地板和检查点保留了3序列。

电话 13 源门和 2421 Go 竞争 PASS 测试。 报告说明了发射时间和范围。

[建筑的自我审查](../../../../handoff/ARCHIVE.zh-CN.md#review-implementation-aprime-2026-11-11.md) · [延期设想](../../../../handoff/ARCHIVE.zh-CN.md#v2-delivery-renewal-fix-implementation-2026-11-11-evidence) · [保护计划 OperationStore](PROPOSED-ADR-2026-11-09-OPERATIONSTORE-RESTORE.zh-CN.md)

<a id="защита-восстановления-operationstore"></a>

## OperationStore 恢复保护

在安全配置文件中，代理确认在外部日志中创建。 在一次Docker - 测试环境中，在pg_restore之后，同一同物通过本地消费，Create查询数仍然等于一个。 工作层和检查点保留了3序列。 [报告和期刊](HANDOFF-DISPATCH-RESTORE-2026-11-11.zh-CN.md)

<a id="защищённый-create-в-рабочем-docker"></a>

## 工作 Docker 中受保护创建

代理任务获得HTTP 201的批准，并留给独立的Dispatch管理局一个条目。 重播结束时没有第二个Creat。 Deployment由单独的GET确认。 工作层和检查点保留了3序列。 [部署报告](HANDOFF-DISPATCH-DOCKER-2026-11-11.zh-CN.md)

Creat 容器的正常重新启动保留了符号、外部分辨率、政策头、UID Deployment和工作检查点。 `dispatch-local.py verify`团队通过阅读重复调节。 [重新发射报告](HANDOFF-DISPATCH-RESTART-2026-11-11.zh-CN.md)

<a id="новая-эпоха-после-восстановления-operationstore"></a>

## OperationStore 恢复后的新纪元

在Docker - 测试环境上，检查了代理权限的改变和逻辑恢复后的时代开放，以及断开和停止之前的主机后，Straggler备用器的物理增强。 在这两种情况下，旧的Use幸存下来，一个新的授权查询接收一个HTTP 201。 [逻辑回收](HANDOFF-DISPATCH-RECOVERY-2026-11-11.zh-CN.md) · [物理切换](HANDOFF-DISPATCH-FAILOVER-2026-11-11.zh-CN.md)

<a id="блокировка-при-откате-журнала-dispatch-authority"></a>

## Dispatch杂志的回滚锁

代理 v2 配置文件在单独的 PostgreSQL 中确认日志检查标记。 在Docker - 测试环境 回滚上，造成瞄准镜停止，零新创造。 现时杂志的回归保持了停刊状态。 工作层和检查点与阅读一致。 [执行和成果](HANDOFF-DISPATCH-ANCHOR-2026-11-11.zh-CN.md)

<a id="proxy-v2-в-рабочем-docker"></a>

## 工作 Docker 中的代理 v2

独立锚安装在工作电路中。 新批准的`test-ns/test-app-anchor`的Creative收到了HTTP的201，重播被屏蔽。 原使用，原Deployment，地板和检查点被保存。 [部署和核查](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.zh-CN.md)

[原始文档](../../../../handoff/PROJECT-STATUS-2026-11-11.md)
