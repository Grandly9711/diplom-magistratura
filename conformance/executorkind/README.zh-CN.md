# 在一次性 Kubernetes 中执行 Create

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

此配置对独立 Kubernetes API 和 OperationStore 运行准入与执行器，观测将一次执行请求与 API 的实际响应关联。

**如何解读结果**

记录响应来自哪个集群及随后读取的资源。该结果适用于实际测试的 kind 配置。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [create.go · New](../../internal/aprime/adapters/kubemutate/create.go#L54)

检查或样例 · [check.py · main](check.py#L144)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/executorkind/check.py --help
```

<a id="record"></a>

<a id="joined-executor-pep-on-owned-kind"></a>

## 在自有类型上加入执行者PEP

这个选择入围配置运行了现有的真实的Go Authorizer/intake/Guard/Executor，并运行了001 – 015 + 调度门 001/003 对抗真实的Kubernetes API。 不替换运行时间Go或SQL。 [合并协议](../executorjoin/README.zh-CN.md)的回转Python API在任何工作量流出前停止；注册的服务端点，CA，叶子SPKI，客户端证书摘要和kube-system UID随后来自这个运行拥有的类集群。

可伪造的标准为一个实际的Deployment 在确认的写-头标记和新鲜消耗后创建，在重播时没有第二次请求，409后没有SSA倒置，在403或TLS拒绝后保留charges/uncertainty。 Apiserver 审计必须识别不同的 mTLS 运行时主机，以及确切的3 运行时请求：创建 201，创建 409 和 创建 403。 单独的Overy Option Creditification读取了实际的UID/owner/image. 此选项没有签名的Witness证据，一个ResourceBinding，一个推出测试或终端部署判断。

<a id="authority-and-profile"></a>

### 权力和概况

受信任的站台操作员创建了一个新的内部Docker桥和类型的集群，带有被绑定的节点图像，明确的私有/24和只读主机映射。 一个已知的外部kubeconfig-export失败只在明确的内部-IP配置图中被接受；真正的节点image/label/network/state，CA/name，准备状态和Kubernetes版本必须独立通过。 Ambient kubeconfigs，外部集群URL，自动图像牵引和高山不使用。

CA型私钥型机车留在控制飞机上。 经营者批准两个寿命短的客户公司社会责任，其中有独特的氯化萘，没有特权群体：

- `aprime-create-observer`：只精确命名为Deployment GET，没有宽的read/write.
- `aprime-create-executor`：命名空间 - 范围为Deployment 仅创建，不创建GET，更新，补丁，删除，Pod或秘密访问。 执行器过程中没有安装 operator/Observe 密钥。 DB证书再次分开。

RBAC 无法通过资源名称限制顶级创建。 因此，这个合格的实验室配置文件也安装了故障闭合的ValidatingAdmissionPolicy和Deny绑定专用变异器。 它要求注册的目标，注册所有人注释，准确的不可变的image/container和复制品=0。 它是一个**静态实验室范围政策**，而不是生产发布 核实的输入控制器 或一个完整的吊舱安全政策。 目前release/artifact验证并加入PG/PEP门仍然强制在Go路径中。 见官方[RBAC 创建限制](https://kubernetes.io/docs/reference/access-authn-authz/rbac/#referring-to-resources)和[ValidatingAdmissionPolicy](https://kubernetes.io/docs/reference/access-authn-authz/validating-admission-policy/)。

在安装范围政策之前，外国名的干线程序 Create 必须返回 201 并且失败 **同一名称的拒绝先知** 后用于强制配置文件。 捕获的`ScopeViolation`被记录为语义RED；没有物体持续存在。 安装后，target/owner/image/replica的替换必须每次返回403并带有预期的政策名称和具体原因。 有效的干运行 Creative 仍然必须返回 201。 15个额外的实际RBAC探测器出于正确的授权原因，必须返回403，而准确的Odvision GET则返回404。

零复制阻止Pod执行和工作量图像下载。 图像 digest/permission 是现有的合成文物 测试夹具；没有真正的注册来源或可运行的签名图像。 新鲜真实的Option 404为测试制作人的SQL飞行前断言提供了素材；这仍然不是生产ObservationWitness/challenge的集成。 对象默认是指审计requestObject是decoded/defaulted对象，而不是原来的HTTP字节流。 精确的线字节行为仍然被现有的codec/transport测试所覆盖；类型验证method/URI/principal，预测内容，实际对象和反应。

<a id="reproduce"></a>

### 重现

Prepare类v0.33.0和kubectl类v1.37.0从其正式发行的版本中，并验证已公布的SHA-256校验和。 工具下载与跑者是分开的。 跑者从不安装工具或拉图像。 被封的节点是`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`。 还需要在`/tmp/aprime-pg-modcache`中缓存普通Debian golang/postgres图像和精确的go.mod/go.sum模块。 输出必须缺席；私人/24s必须被明确选择和未使用。

```sh
python3 -I -B conformance/executorkind/check.py \
  --output /tmp/executor-kind-new \
  --kind /tmp/aprime-tools/kind --kubectl /tmp/aprime-tools/kubectl \
  --kind-subnet 172.30.226.0/24 --postgres-subnet 172.30.223.0/24
```

展台在独立的内部网络上，对Kube API和PostgreSQL都使用一个明确的私有的Docker IP，在自有主机-网络测试剖面中采用PEP进程。 它记录了实际的网络Internal/IPAM，server/node/tool版本，服务器审核，公众请求，PG state/receipts和准确的源头哈希值。 钥匙、操作员 kubeconfig 和临时卷被删除。 公开报告从不归档可包含kubeconfig 私钥的任意命令 stdout。

9次直播检查覆盖CSR/RBAC/admission范围；1次实际创建+精确观测GET；历史marker/consume重播；一次真正的缺席阅读 ~ 竞争的外国Create 并发竞争产生409并保留UID/owner/image；删除变异者RoleBinding不重复生成403；伪造ControllerDB `valid`；外国保留命令；故意错误操作员叶针；以及准确服务器audit/no Pods。 HTTP响应 元数据没有最终确定Operation：`indeterminate`，消耗的reservations/use和持有。 从这个开发程序退出0意味着它返回运输元数据，包括409/403；这并不意味着部署成功。

<a id="remaining-work"></a>

### 剩余工作

生产signed/current政策装载，enrollment/qualification/clock健康，Controller/CRD/Argo摄入，完成budgets/recovery/classification并签字的Witnessmatching/selection仍开放。 完整的JSON字节-hash实验室简介不是SecureWorkload/JCS. 拥有的Update/adoption，UID/resourceVersion SSA大门和FW-03/FW-04仍然被拒绝。 没有完全一次性的保证或服务器侧的撤销围栏。 作者之一implements/self-reviews此片段；独立接受和一般审计由所有者推迟。
