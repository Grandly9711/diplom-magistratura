# 恢复独立锚地Dispatch管理局

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.ru.md) · [English](HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.en.md) · **简体中文**

</details>

<a id="восстановление-независимого-якоря-dispatch-authority"></a>

对`126516ad2c3586caaab5b86219e2fdb2b380809a`的审计。 实施和自我审查由一个开发商进行。

<a id="операторский-контур"></a>

## 运算器电路

`aprime-dispatch-proxy/v3`剖面图采用单独的PostgreSQL连续性。 其操作员通过`freeze`关闭Creates，并通过`confirm`确认准确的新化身。 运行时间在主播和Dispatch管理局录制期间以及直到HTTP呼叫完成之前，都持有共享的注册锁。 候选基地检查其PostgreSQL系统标识符和OID数据库。 每个操作范围都得到单独的新鲜LOGIN/OID.。

完整，当前标记被提交修复，无论档案保存情况如何。 操作员对照候选人进行检查，检查保存的Dispatch管理局的所有标记，并保护旧渠道。 如果完整标记或围栏的可靠性没有得到确认，则登记处将关闭。 脚本使用`pg_dump -Fc`和`pg_restore --exit-on-error`逻辑档案作为单独的数据库。 在将同一身份的物理副本中的数据转移之前，您需要设置栅栏和逻辑卸载到一个新的数据库中。 新的组别从001迁移和`EXECUTE`所有者在恢复的数据库中拥有的`pg_catalog.pg_control_system()`权利中分别准备所有者角色。

[重建安排](../../../../sql/dispatchcontinuity/README.zh-CN.md)

<a id="отдельный-docker-стенд"></a>

## 分离的Docker - 测试环境

剧本使用了6个孤立的PostgreSQL和带有Cilium的类群。 运营商禁用原主播服务端点网络，恢复了两个真实世界的档案，并核查了日志，恢复记录，以及Kubernetes的审计。 八次测试环境检查和清理工作全部完成。

- 最初的化身是由一个经批准的Create与HTTP 201进行。
- 冻结后，新的请求被拒绝，直到修复，在准备准确的档案后，以及在确认后处理旧的针头时为止。 这些电话都没有给Dispatch管理局添加使用，也没有发送POST。 独立的GET返回了HTTP的404。
- 旧档案有同样的日记标记，但失去了一个范围晚停。 满标被档案拒绝。 不完整的LOGIN集和对两个瞄准镜的LOGIN的再利用也被否决。
- 以不正确的标记确认保存了冻结。 在确认实际回收记录后，新获批的Creat收到了HTTP 201和新的UID。 原使用，停放范围及相邻的运行范围保存完好。

[场景](../../../../conformance/dispatchanchorrestore/check.py) · [报告测试环境](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/docker-report.json)

<a id="рабочий-контур-и-проверки-исходников"></a>

## 运行线路和源头检查

v3配置文件在单独的测试环境上限定。 在工作v2中，通过阅读检查两个Deployment的活锚和可用的复制品。 楼面符合3，SHA-256和inode消费者的检查点序列，5源修订，Deployment两种的UID以及所有6个货运集装箱的状况。

Docker源门通过13检查。 所有726核实输入的SHA-256都与指定的Git修订核对。 Go赛车记录了2440的PASS测试事件，在166包中没有FAIL。 包括检查在运输完成前是否保留准入，答复损失和在运输召回前是否关闭登记。

[工作线路](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/working-preservation.json) · [原始资料核对](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/qualification.json)

原代理v2配置文件通过7次检查，在单独的Docker - 测试环境上通过审核，并带有初始迁移。 由于主播无法进入，旧杂志的修复工作依然存在。

[代理机的退缩 v2](../../../../handoff/DISPATCH-ANCHOR-RESTORE-2026-11-12-evidence/proxy-v2-report.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-RESTORE-2026-11-12.md)
