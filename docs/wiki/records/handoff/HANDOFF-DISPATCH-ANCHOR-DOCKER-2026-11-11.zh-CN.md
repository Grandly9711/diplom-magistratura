# 工作 Docker 中具有独立锚的代理 v2

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.en.md) · **简体中文**

</details>

<a id="proxy-v2-с-независимым-якорем-в-рабочем-docker"></a>

对`891c2c588f8bb1dba55732133cfe91edabd6f03e`的审计。 部署、核查和自我审查由一个开发商进行。

在`aprime-delivery-work`电路中，单独推出PostgreSQL锚。 它拥有自己的永久PGDATA，内部网络，CA和mTLS LOGIN。 代理v2任务共收到5个内部网络和5个只读文件连接。 图像和路线固定在运营商的记录中。 主机将随Docker一同重启。

原Dispatch管理局日志保留。 旧的瞄准镜被锚定并停止用于1修订。 旧政策头已被撤销，之前的Kubernetes证书已经收到HTTP 403干运行 Create。 对于新任务，增加了`test-ns/test-app-anchor`的准确目的，在原OperationStore中单独设置了范围和车道，并重新启用了新变异器。type被重新启动，下载新证书的审计规则。 原Deployment保留了UID和现有的复制品。

签名的释放通过授权者，摄入和卫兵。 代理接收HTTP 201，API审计记录1 从`aprime-dispatch-proxy-v2`创建。 独立央视获得HTTP200和同名UID。 主播从1修订后推进到2，当前标记与Dispatch Authority吻合。 原版使用保存，新版记录在同一日记的单独范围。 重播以1代码结束，没有新的使用和没有第二的创建。

在最后任务开始前消除准备错误。 OperationStore保留了具有`unused`状态的1草案修订标记。 收受人员已接受CAS工作人员签署的2审计。 草案的尝试状态可以节省下来进行和解。 诊断性准备已包括在包件中。

工作层状态，SHA-256和inode 检查点，5源修订，标识和六个运输集装箱的发射时间相匹配。 楼层顺序仍为3。 `dispatch-local.py verify`命令读取当前范围和锚。 `verify --legacy`检查之前的Deployment及其原始使用记录。

在最终审计中，13源检查和与2433 PASS测试事件进行比对的Go并发竞争均通过，没有FAIL。 720输入用Git进行验证。 对回滚剧本的一次单独重播，通过了六次检查和一次清理。 上一个源门在纠正制备时记录了源的改变。

[工作安排](../../../../scripts/docker-delivery/WORK-LOCAL.zh-CN.md#переход-действующего-create-на-v2) · [正在记录一个工作 创建](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/rollout.json) · [平面和检查点调节](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/working-verification.json) · [递归回滚](../../../../handoff/DISPATCH-ANCHOR-DOCKER-2026-11-11-evidence/regression-report.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-DOCKER-2026-11-11.md)
