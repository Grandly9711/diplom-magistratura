# 恢复Docker的连续性工作登记册

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.ru.md) · [English](HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md) · **简体中文**

</details>

<a id="восстановление-рабочего-реестра-непрерывности-в-docker"></a>

对`25b32752beda3b45685ffbd9fca842260fc57eb2`的审计。 一个开发商进行了回收和自我审查。

<a id="архив-и-подтверждение"></a>

## 存档和确认

两个分别经批准的Work s，范围精确，目标不同，用于验证故障并成功创建。 工作登记册的最后逻辑档案包括其装订内容。 它的SHA-256和完整的注册地位与独立的回执 Dispatch管理机构编号2正好吻合。 档案恢复为新的PostgreSQL，并配有独立的PGDATA和新鲜的测距TLS客户端。 在确认之前，旧基地的实物身份固定在恢复的复制品中。

源容器下线。 在停止前，栅栏的最后标记会记录在Dispatch管理局。 停止后，确认检查了标记，存档，候选和现场主播和日志。 原装箱在自动启动关机时左转停止。 他的PGDATA `continuity-data`被保存下来。

[复原报告](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-restore.json) · [过渡日志](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/cutover.stdout.txt) · [确认程序](../../../../sql/dispatchcontinuity/README.zh-CN.md#бэкап-и-восстановление-самого-реестра)

<a id="create-до-и-после-подтверждения"></a>

## 确认前后创建

在确认前，相同的代理图像v3被PostgreSQL `registry database instance requires independent confirmation`拒绝。 任务以代码 1 结束，本地消费被保留下来。 在一份独立的日记和审计中，Kubernetes出现了0新使用和0新创建。 一个单独的观测器已经返回HTTP 404。

经确认后，通过代理v3的新鲜Work为`test-ns/test-app-continuity-recovered`接收了HTTP的201。 独立央视回归HTTP200 配音UID`3029592c-99dc-4f66-8d0c-4ee46665c0ec`。 该杂志保留了之前的4种用途，并新增了1种。 重复该任务以1代码结束，没有新的使用或创建。

[拒绝确认](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/before-confirmation.json) · [成功的任务](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/positive-job.json) · [会话日志 PostgreSQL](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/registry-session.log)

<a id="состояние-после-перехода"></a>

## 过渡后地位

标准代理v3使用恢复的登记册，其前核心范围为`coordination-continuity`。 原署名的Work文件和历史的回执 Create文件被保存。 两次试验瞄准镜都停止了。 新增LOGIN音译为NOLOGIN。 "创建条件"和前作的央视权限已经返回。 对于新的Deployment，保留对UPDATE的访问。 `test-ns`配额从4增加到5舱。 所有5个Deployment s都有1个可用的复制品，而之前的4个UID s是相同的。

外层保留了3序列。 SHA-256和inode消费者检查点，5源修订及身份和6个货运集装箱的起步时间与原来的快照正好吻合。 标准团队从独立的回执第3号机上取走了活动注册的备份。 使用回执 No 2和No 3的工作档案在私人目录中为`tmp/dispatch-continuity-backups/2026-11-12-cutover-467bfcdf`和`tmp/dispatch-continuity-backups/2026-11-12-restored-467bfcdf`。

Docker的员工源门通过13检查。 732输入用Git验证。 Go赛车记录了2440的PASS测试事件，在166包中没有FAIL。

[参考 快照](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-before.json) · [最终对账和回执 No 3](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/working-verification.json) · [源码核查](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/source-gate.json) · [日志 Go 竞争](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/go-race.jsonl.gz) · [视察摘要](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/qualification.json) · [校验和](../../../../handoff/DISPATCH-CONTINUITY-RESTORE-2026-11-12-evidence/SHA256SUMS)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.md)
