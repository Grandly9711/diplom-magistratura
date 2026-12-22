# 在 kind 中验证具备资格的 Create

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

本地集群、PostgreSQL OperationStore 与独立有效策略源共同参与一次 v2 执行。物理平台与组件版本应以报告为准。

**如何解读结果**

API 请求观测与独立读取资源的结果属于不同验收阶段。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [service.go · Valid](../../internal/aprime/application/platformqualification/service.go#L179)

检查或样例 · [check.py · main](check.py#L397)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/executorv2kind/check.py --help
```

<a id="record"></a>

<a id="qualified-executor-v2-on-an-owned-running-kubernetes-profile"></a>

## 在自有运行的 Kubernetes 配置文件上的合格执行器 v2

这种选入式集成组成了明显的双根`aprime-executor-v2`，不变的OperationStore001 – 023 producer/Guard/marker/consume，分离的只读政策头PostgreSQL和实际的kind1.37/Cilium1.20.4. 制备的公映，kind/kubectl，Cilium 的表单和OCI 的档案必须与其现存的锁匹配。 不接受拉力，阿尔卑斯山，外部服务端点或用户kubeconfig。

新的独立的`aprime-observation-inspect-v2`消耗了最后一轮发行的实际签注的Witness GET，精确保留了v2的车体。 所有受保护的Deployment/模板字段必须匹配。 只有`internal/aprime/adapters/observationprojection/v2.go` 中列出的封闭默认可以扩展光谱；未列出的扩展，缺失的字段和不同的默认无法匹配。 v1编码器，入口，签名的观测字节，所有终端配置都保持不变。 v2检查产出为事实性，无署名，非定点性，无约束性。

测试夹具创造了一个新鲜的内部Docker network/cluster和两个独立的PG/PKI/storage例。 运行时执行器获得命名空间 Create- only mTLS，它自己的DB/client挂载，既包括公共根，也包括只读头部访问。 Witness获得另一个mTLS主机，仅精确命名为Deployment GET，它自己的DB身份和独立的私钥。 Controller检查既没有Kubernetes也没有Witness签名证书。 Admin/CA/signing 密钥从不输入执行器挂载。 RBAC范围和单独命名的严格招生政策直接实施：相同的外名干流甲骨文在捆绑前失败，在捆绑后拒绝；不安全的API体和无支持的RBAC操作必须收到命名403。

资格认证仍然是明确的特权测试发行商。 它在捕获的直播namespace/SA UID，API CA/SPKI中签下记录，在独立平台根下承认image/config/runtime/CNI/policy Tuple并探测摘要。 这不是生产资格discovery/revocation服务。 Artifact/release许可签章是实际预装图像摘要的测试机构，而不是已公布的登记出处债权。 租约仍为90张，每张胶囊最多30张；旧的actor/TTL/budget检查不削弱。

一个实际的201 创建，保护的运行 Pod 和没有重复播放被检查与服务器审计。 单独的操作者探测器记录了Pod /ReplicaSet/Deployment UID的血统，有效的UID/GID/capabilities和credential/socket的缺失。 这些Pod/运行时间探测器是**未签名的Witness证据**。 Witness v1只标出准确的Deployment GET字节。 新配对者将重新验证该签名，然后报告fields_match/differs/currently_absent，其实际历史不详。 等待更新的回合，用伪造的真Controller有效标签正确存储错误的密钥签名，而当前密钥撤销拒绝。 控制下的实际默认漂移必须不同；恢复必须匹配。

既不是HTTP201，运行 Pod，匹配字段 也不是404 授予 ResourceBinding，成功，无效果，重试，退款，终端证明或 KMS 许可。 现有v1 selection/finalization/outcome拒绝v2。 没有v2结果被刻制或含蓄地重新标注为v1.。 一个单独版本的签有当前qualification/freshness支票的Pod observation/terminal/outcome合同仍然是下一个大门。

包含新输出目录和未使用的/24:的寄存器根的 Run

```sh
python3 -I -B conformance/executorv2kind/check.py \
  --output handoff/new-v2-kind-live \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.104.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/executorv2kind/mutate.py \
  --output handoff/new-v2-kind-mutations
```

突变运行于源复制件中，带有完整的GREEN/named语义RED/full恢复GREEN。 这五个控件涵盖了受保护的字段，未知的扩展，准确的默认值，v2正体验证和被旧的结果剖面所拒绝。 他们证明了这些发现，而不是全部要求覆盖。 这两辆跑车都需要清理，出口0。需要源清单不变。 一般审计被推迟。
