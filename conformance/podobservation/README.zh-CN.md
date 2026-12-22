# Pod 见证方观测了什么

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

见证方沿 Deployment → ReplicaSet → Pod 核对归属并读取容器和镜像标识。验证方将观测与挑战值和 CI 请求绑定。

**如何解读结果**

传输路由与 TLS 独立核验。GET 说明读取了指定服务，独立 P2P 邻居的状态需要其他观测。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Valid](../../internal/aprime/application/podobservation/service.go#L84)

检查或样例 · [check.py · main](check.py#L295)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
```

<a id="record"></a>

<a id="signed-present-pod-observation"></a>

## 兹签署 -- -- Pod号意见

此选择引用切片会加入合格的执行器v2 使用单独的 Witness /inspector. 创建 它执行收集和事实检查；它无法启用终端 v2 终结处理，ResourceBinding，结果或 KMS。 旧的Deployment - 仅限帧，v1结果编码器和SQL001 – 023保持关闭。

`aprime-pod-observation/v1`使用DSSE有效载荷类型`application/vnd.aprime.pod-observation.v1+json`，结果剖面图`aprime/deployment-pod-owned-fields/v1`。 `podobservation.Message`是封闭式舟山型JSON型电线合同。 8字节字符串保留了准确成功的JSON API响应；对已签框的规范重编码必须与其字节匹配。 重复的，未知的，别名的或无效的字段不能默默地正常化。 任何呼叫者都无法提供URL或选择器。

Controller通过迁移024明确发出新请求。 现有的nonce/round发行商用品承认了发送后的身份，栅栏，信任纪元和时间，然后新协议登记了这轮。 老的答案和老的收藏家无法满足它。 1WitnessLOGIN/OID索赔一次。 八个GET中的每一个都需要一个单独的确认的准确的下一个正弦充电：

1. 注册的命名空间；
2. `app-runtime` ServiceAccount;
3. 准确的Deployment；
4. 带有`app=<deployment>`的命名空间 ReplicaSet列表；3。
5. 使用同一固定选择器的命名空间 Pod列表；2。
6. 选定链接的ReplicaSet；
7. 选定链接的Pod；
8. 又是Deployment号

这两张名单是捆绑的，没有铺设。 完全是一个活跃的ReplicaSet和一个Pod必须用控制器所有者UID连接到他们的父母。 列表项目可能像实际的Kubernetes 类型列表一样省略两个TypeMeta字段；只有此对从选中列表类型中继承。 明确foreign/partial/null类型拒绝。 选定的List/GET对象必须同意包括UID/resourceVersion和解析内容。 Deployment的读数必须具有相同的UID/resourceVersion，生成和光谱。 这些检查绑定了一个读间隔；它们不会产生原子Kubernetes 快照，也不会确定是谁造成物体。

独立保留的工作将精确的v2体，节点，当前政策头，资格和Witness根点钉上。 每个charge/admission/inspection续订主范围上下文，当前信任，准确的主动外部头部以及实际的平台signature/time检查。 头读括号 资格验证。 读取授权不会续签前一个发送租约或重新验证其外太空舱；它使用一个可信任的保留精确的头部承诺。 更改头部需要新的信任配置。 没有发送端口。

投影检查合格的Namespace/SA UID，PSA，令牌设置，关闭的security/resource/image字段，具体观测到的API默认值，已注册的节点和API-reported Running/Ready/container user/image状态。 支持的参考推文：Kubernetes1。37.0，容器，Cilium1。20.4，限制-v1.37。 其他的platforms/default扩展需要另一个剖面。 报告的状况不是hardware/runtime的衡量标准。 正确签名的不安全配置返回`differs`；外国、 呆滞、 模棱两可或未经认证的证据不会产生可信赖的结果。 每个结果都有`EffectHistory=unknown`。

`aprime-pod-witness <config> <retained> <request-uuid>`具有单独的范围Kubernetes mTLS身份，私钥，主机LOGIN和头读LOGIN。 `aprime-pod-inspect <config> <retained>`没有获得Kube/signing证书。 两者都使用明文文件，并分别使用只读头证书。 运行时间角色只有EXECUTE，没有原始证据表或所有者权限。 Controller的发行额外要求现有的Controller enrollment/capability. SQL承认byte/metadata对；只有过程验证密码。 没有创建SQL `valid`标签或新的终端证据。 过期、不确定的COMMIT、撤销和没有先决条件的拒绝。 失败的收集从不恢复或退款；回收使用明确的新回合。

`testdata/bundle.json`中的单元测试夹具将公有-实验室对象与合成列表wrappers/Namespace/SA 元数据。 记忆商店和真正的Ed25519练习application/projection规则；它们不能证明是活的财产。

Run 对缓存，封存，拥有的Docker/kind/Cilium 资产进行现场选择：

```sh
python3 -I -B conformance/podobservation/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.105.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podobservation/mutate.py --output <new-controls>
```

活跑者在一次性PostgreSQL上安装所有迁移，创建自己的PKI/cluster，运行有单独挂载的真二进制，记录实际API响应，需要清理和源目录不变。 它探测到SQL scope/OID/claim/CAS，并用恢复的拒绝去除那片拥有的DB中的两个上游。 复制源跑者需要全GREEN → 命名语义学 RED → 恢复全GREEN，用于五个特定的断层。 两者都无法证明完全覆盖或独立接受。 本工作流程中没有下载或用户集群证书。
