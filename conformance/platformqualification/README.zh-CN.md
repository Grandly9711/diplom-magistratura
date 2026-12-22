# 平台资格核验

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

操作者按预先登记的身份及有效期核对平台声明。核验后的绑定供后续合格执行使用。

**如何解读结果**

声明核验成功不会签发 Guard 许可。集群动作还需要有效计划。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [service.go · Valid](../../internal/aprime/application/platformqualification/service.go#L179)

检查或样例 · [check.py · main](check.py#L113)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/platformqualification
```

<a id="record"></a>

<a id="signed-platform-assertion-verifier"></a>

## 已签名的平台断言验证人

`aprime-platform-verify <trusted-config.json> <envelope.json>`是新型闭合的`aprime-platform-qualification/v1` DSSE剖面图中仅限公用操作员的诊断。 exit0表示一个断言与本地操作钟的独立针匹配。 它不是卫士的赠款，录取，部署成功或取代目前的平台出版商。 该命令没有Kubernetes，DB，网络，签名或发送端口。 生产v2的调度仍然关闭。

应用程序验证器需要一个明确的时钟和真正的加密端口。 准确的文档ID/revision/payload散列和满列注册来自单独的可信任的政策，从没有被检查的断言。 独立的平台根必须不同于配置的5个release/artifact/executor-policy/Witness/outcome根。 密码适配器在严格DTO解码之前，会精确地验证字节和新的固定有效载荷类型；键ID从不选择根。 活性=假，坏purpose/epoch/scope，stale/future/overlong 租约，时钟回归，缺针，unknown/null/duplicate字段和跨protocol字节返回无可验证值。 每一次检查都会在密码后重复验证和样本。

新文档的图案为[`protocol.schema.json`](protocol.schema.json)。 每个对象都是关闭的；需要所有字段。 捆绑体轮廓仍为`aprime/deployment-template-bytes/v2`，其冻结的轮廓未变。 校验者比较了整个可比的注册，包括精确的图像存储器AND 摘要，namespace/ServiceAccount UID，endpoint/CA/SPKI，两者均是收录捆绑，network/RBAC/quota/runtime预测和证据摘要。 更改承认、约束或参数需要一个新的资格标码。

这里的参考楼是**准确独立保留的revision/hash**。 核查员从不降低或自动发现。 这不是一个独立存储的动态高水标记：restoring/replaying，整个信任的配置和时钟都在这个切片之外。 未来的 publisher/capsule 提供商必须 authenticate/fence，在 Plan /Guard/capsule. 中声明和坚持 版本的 资格约束。检查结果不能作为许可缓存。 不可见的撤销可以被扣留，直到签注的租约过期(最多120s)。

`fixture/`中的发行商仅测试：内存中的ephemeral Ed25519密钥，单独的公信测试夹具，没有私钥文件或生产注册权威。 每个语义阴性都有一个独立核实的真实签名。 原生的Go测试覆盖了每个签注的注册标尺和准确的old/forked标针。 突变控制需要命名语义RED，并在孤立的拷贝中恢复完整的GREEN。

使用新输出目录和未使用的自有子网，并按现有的 Jenkins/Pod-v2 数据包编制 tools/images/modules：

```sh
python3 -I -B conformance/platformqualification/mutate.py \
  --output handoff/new-platform-mutations

python3 -I -B conformance/platformqualification/check.py \
  --output handoff/new-platform-live \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.105.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
```

活跑者根据不同的资质重新使用被冻结的候选人，记录公共有效的政策预测和实际的namespace/SA UID，并在钉上SPKI前检查真正的API TLS证书。 集群测试身份是紧凑排序的JSON `[endpoint, ca-PEM-digest, kube-system-UID]`的SHA256；没有改变或自动注册现有的生产集群身份。 接纳摘要包括政策+约束+参数+命名空间投影；网络摘要承诺命名空间政策； SA政策 摘要 承诺SA + RBAC 快照；运行时间 摘要 承诺nodeInfo + 实际 containerd/kubelet 配置。 挥发性resourceVersion/status/creation 元数据不包括在内。 这些是明确的测试夹具投影规则，而不是通用的Kubernetes罐头或完全的录用证明。

CLI进程然后使用公共的只读挂载运行网络-none。 每个正确签名的外国注册必须因其命名的语义原因和空 studout而失败。 最后，操作员实际上deletes/recreates是SA；新鲜的独立UID的针头必须拒绝旧的签名断言而无需重新——注册。 候选人运行 Pod /API 检查 仅符合其观察到的Tuple。 这一实验不执行生产发行商，即时撤销，物理隔离，动态回滚 - 强制发布或默认意识到v2 Witness /outcome合同。 Cleanup/source漂移是强制性的；没有使用高山图像或用户集群。
