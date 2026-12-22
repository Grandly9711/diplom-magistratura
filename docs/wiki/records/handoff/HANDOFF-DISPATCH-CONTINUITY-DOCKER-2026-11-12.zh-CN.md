# 代理v3和持续登记册(Docker)

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.ru.md) · [English](HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.en.md) · **简体中文**

</details>

<a id="proxy-v3-и-реестр-непрерывности-в-рабочем-docker"></a>

对`441491f0d56ff4b94eb4b307eea632de393bbbb5`的审计。 部署、核查和自我审查由一个开发商进行。

<a id="рабочий-профиль"></a>

## 工作概况

在`aprime-delivery-work`电路中，`aprime-delivery-work-dispatch-continuity`与PostgreSQL 18.6(Debian)合作。 登记册拥有自己的PGDATA，PostgreSQL系统标识符，CA和范围为mTLS的LOGIN。 网络是内部的，主机上的端口不发布。 容器配置为从Docker重启，服务器 TLS 文件存储在PGDATA 中。 运行时间可以通过`require_active`获得承认，恢复的确认属于登记操作员。 之前的SQL代理和主播呼叫被召回运行时间。

在单独的范围和航道中，Creat为`test-ns/test-app-continuity`批准。 目前的Kubernetes变异器及其审计得以保留，该型机在未重启的情况下继续工作。 录用只允许为新的目的创建，并保留原有的UPDATE规则。 旧的锚定瞄准镜停止使用，其历史和Deployment保存完好。

新数据库的首次启动在编制绑定目录时停止。 使用`umask 077`，PostgreSQL无法以`0700`模式通过PGDATA目录。 现在的准备在操作员的私人目录中明确在绑定根上建立`0755`。 第一个开始在工作锚，Dispatch管理局和Kubernetes的迁移变化前结束。 复安置已灭。

[安装和检查指挥](../../../../scripts/docker-delivery/WORK-LOCAL.zh-CN.md#переход-действующего-create-на-v3)

<a id="подтверждённый-create"></a>

## 已确认创建

授权者、摄入者和卫兵准备了新作品。 一次性编译工作使用了固定的v3图像，6个内部网络和6个只读连接，包括`/continuity`。 一个后端登记册记录了`require_active`和在COMMIT锚定和日志之后的会话验证。 API返回HTTP 201。 独立观察收到了HTTP 200和UID `eb8d250a-0a7d-4506-ad79-c064deb16095`，与唯一Create的审计一致。 新的使用记录了一次。 重播后返回1代码，没有新的使用和POST条目。 操作员的主动记录被固定为v3。

[部署记录](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/rollout.json) · [书记官处日刊](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/registry-session.log)

<a id="сохранность-и-проверка-исходников"></a>

## 源材料的安全和核查

`dispatch-local.py verify`确认有效v3。 `--anchor-v2`和`--legacy`的变体证实了之前的UID，可用的复制品，以及之前的User 记录。 所有6个运输集装箱的状态，地板上有3序列，SHA-256和inode消费者检查点，以及5源修订相匹配。

在最终审计时，13源检查已经完成，包括Go赛车。 源码校对和原始事件摘要保存在日记旁边。 第一个闸门记录了在修复PGDATA后剧本的变化。

[工作线路的调节](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/working-verification.json) · [原大门简况](../../../../handoff/DISPATCH-CONTINUITY-DOCKER-2026-11-12-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-CONTINUITY-DOCKER-2026-11-12.md)
