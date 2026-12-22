# 允许的 v2 运行 Pod 模板

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

检查解码 Create 请求体，按版本约束核对容器、ServiceAccount 和镜像，供后续观测与该模板比较。

**如何解读结果**

引入不支持的字段需要明确更新配置版本。实际运行还需要相应权限和可用集群。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [check.py · main](check.py#L51)

检查或样例 · [mutate.py · main](mutate.py#L32)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/runningpodv2/check.py --help
```

<a id="record"></a>

<a id="native-running-pod-v2-body-conformance"></a>

## 原生运行- Pod v2 车体符合性

这是一个有界限的先决条件，而不是一个启用的v2执行器或平台权限。 该产品为`aprime/deployment-template-bytes/v2`有一个单独的，字节保存的Go机体验证器。 诱饵 政策和目前的运输仍然拒绝v2的发送。 没有扩展已签名的文档版本。

`fixture/main.go`在调用产品编码器之前，独立验证真实的建议书——仅Ed25519 DSSE请求和准确的body/profile/schema 摘要。 它只有公钥和公用测试夹具，没有私钥，DB或Kubernetes能力。 签名错误或设置错误不能满足机构政策负数。 单独的`conformance/executor/profile_v2_test.go`使用现有的真实释放授权signer/verifier和PEP来证明有效的释放签名和匹配的`QualificationRef`标签仍然不能允许消费。

`check.py`构建了测试夹具并重新使用被冻结的提案拥有的Docker/kind摊位，将候选人录取政策和公共形象分开。 候选人穆塔特信物签发前必须经过原生验证。 同样16被禁尸体在绕过客户时必须接收真正的API403。 Removing/restoring 一个候选的录用约束是一个独特的服务器控制。 恢复的正数创建了运行的Pod，并比较了受保护的Pod /container字段和运行时的UID/GID/capabilities/token/socket缺位。 这种直接的-API候选实验不是生产PEP调度，独立见证方观测或结果成功。

只使用缓存，摘要 - 绑定的公用Docker images/tools。 不使用高山图像或用户集群。 Prepare 公开的Go module/cache，kind/kubectl，Cilium OCI目录和密封的`aprime-running-pod-candidate:20261109-v2`探测图像记录在提案捆绑和Jenkins准备锁中。 不要以被忽略的负面或更广泛的权利来取代缺失的先决条件。 使用新输出路径和未使用的 Docker 子网：

```sh
python3 -I -B conformance/runningpodv2/check.py \
  --output handoff/native-v2-new-run \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.103.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci

python3 -I -B conformance/runningpodv2/mutate.py \
  --output handoff/native-v2-new-mutations
```

突变跑者会改变孤立的流源副本，永不改变工作树。 它需要一个完整的GREEN，一个命名的行为的RED，以及一个完整的恢复的GREEN，针对四个缺陷的每个缺陷：令牌选择退出被移除，靴子配置护卫被移除，没有资格的v2允许消费，运输回落到v1身体剖析器。 Setup/compile/timeout/unrelated 失败被拒绝。 清洁和源漂移是两种跑道的必备条件。

v2发送前仍需要：单独认证当前平台资格，准确的image/SA-UID/admission/CNI/runtime 注册，版本保留资格承诺和下游默认-意识到观察/结果合同。 车体编码器将保留文物摘要绑定；不录入registry/repository，检查平台或发布发送能力。
