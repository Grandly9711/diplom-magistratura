# 在工作的 Docker 循环中创建保护

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-DOCKER-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-DOCKER-2026-11-11.en.md) · **简体中文**

</details>

<a id="защищённый-create-в-рабочем-docker-контуре"></a>

对**aa4973e2856103a1b5428c11462d24665adec311**的审计。 自我审查是由一位开发者完成的。

Docker Compose `aprime-delivery-work`有一个名为`dispatch-proxy`的一次性服务。 永久的局部范围包含一种带有Kubernetes v1.37.0和Cilium的种类，一个单独的OperationStore，一个政策主管和一个独立的Dispatch管理局。 3个PostgreSQLs有独立的内部网络，TLS和PGDATA。 `/var`中的kind数据从项目段连接。 4个永久集装箱设为`unless-stopped`。

代理机从图像中发射，并带有经过验证的SHA-256二进制。 Docker确认了无特权的UID，只读根f和四个准确的只读挂载。 行政kubeconfig，PGDATA和签名密钥由本地运营商持有。 `test-ns/test-app`发布会通过当前发布许可，录用和守卫等专门范围进行准备。

最终发射以代码0和HTTP的201结束。 Dispatch管理局包含一个与摘要精密指令的分辨率。 Kubernetes审计包含一个为`aprime-v2-executor`创建的物理。 一个单独的央视客户端收到了HTTP 200和相同的UID。 在重新测试时，Deployment有一个可用的复制品。 重复以代码 1 结束的任务，权限数和 Create 仍然等于一个。

第一次部署使用匿名的Docker - 实物并填充系统分区。 第一个范围随着向2时代的过渡而关闭。 它的发送记录和PGDATA被保存，这种冷拷贝由SHA-256验证。 重新调配创造了新的范围，并独立录制了工作。 在系统分区的最终配置中，仍然保持了约2 GB。

工作层保留了3序列和5源修订。 原有的字节和inode 检查点，OID的工作角色和所有6个活跃的运输集装箱的发射时间相匹配。 核查是通过部署前后的阅读进行的。

源门已完成所有13检查。 来源与Git - 审计对象核实。 Go 已处理的竞争 166 包装和 2427 PASS 事件。 严格历史检查对缺失的本地文件保持相同状态。

[启动核定工作](../../../../scripts/docker-delivery/WORK-LOCAL.zh-CN.md#защищённый-create-через-proxy) · [最后发射](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/rollout.json) · [生活电路调节](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/live-recheck.json) · [第一个封闭范围](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/retired-initial-scope.json) · [门户结果](../../../../handoff/DISPATCH-DOCKER-2026-11-11-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-DOCKER-2026-11-11.md)
