# 遗留的Jenkins能力分离

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-09-JENKINS-CAPABILITIES.ru.md) · [English](ADR-2026-11-09-JENKINS-CAPABILITIES.en.md) · **简体中文**

</details>

<a id="legacy-jenkins-capability-separation"></a>

状态：针对所有者的PLAT-01任务已执行的参考简介。 靴子 实际API/admission 真实的Jenkins 构造和NetworkPolicy removal/restoration控制通过在被钉的拖轮上。 这是一个遗留的CI参考配置，而不是A′签名的工作量配置，发布权限，Witness或Guard绕行。 这里没有更改用户群。

<a id="capabilities-and-placement"></a>

## 能力和安置

| Principal/process | 所需API能力 | 职位安排和全权证书 |
|---|---|---|
| Jenkins 控制器 (`jenkins/jenkins`) | 无 | 0 内置执行器，无预测的 SA 令牌，无 Kubernetes 证书提供者或动态 Kubernetes 云证书 |
| 未信任的工作( `jenkins-build/ci-build` ) | 无 | 每工作一个一次性的非根剂Pod，没有控制器之家，Kubeconfig，符号投影，Secret/PVC/hostPath/CRI套接字 |
| 外部代理发射器(`jenkins-build/ci-launcher`) | 仅在命名空间中创建 Pods； get/delete/log 只读固定的agent/probe 名称；读取公开录取参数 | 在 Jenkins/controller/job 之外信任的操作员进程；简短的证书从未进入任务 |
| Kubernetes 证书提供者 | 已禁用；无 | 无 命名空间 - 宽度 秘密发现；在 Jenkins 中未注册有证书的部署节点 |
| 外部遗留部署器(`ci-target/ci-deployer`) | Get /patch 只预设了`Deployment/app`；获得公开录取参数 | 信任的外部进程；没有 create/list/Secret/exec/RBAC，没有证书存储于 Jenkins |
| 靴子拖曳操作员 | 安装 namespace/RBAC/admission/CNI 和公共图像，登录 Jenkins 节点 | 在CI之外；行政证书仍为私人性质，从未提供工作 |

在一个Pod中分离images/processes或共享证书目录，不是隔离边界。 代理连接秘密只认证他们的麻黄Jenkins节点，并随它退役；他们不是控制员管理员，部署或Kubernetes证书。 主机根，API/admission/CNI 管理员和容器运行时间仍然可信。 Jenkins自己的应用数据没有恶意控制器封隔；那里没有集群突变证书。

<a id="server-policy-and-network-prerequisite"></a>

## 服务器政策和网络先决条件

RBAC创建不是field/name授权。 发射装置命名空间要求限制PSA，并使用故障闭塞的ValidatingAdmissionPolicy/binding，具有公共运营商拥有的图像参数。 它只允许固定agent/probe名称和`ci-build` SA，明确符号选择退出，一个注册的image/container，emptyDir卷，非根基的UID，没有特权的escalation/capabilities，RuntimeDefault seccomption和绑定资源。 Secret/envFrom/valueFrom，projected/PVC/hostPath卷，主机命名空间和候补SA/image/targets拒绝直接的API请求。 部署的命名空间独立地约束了精确的app，图像允许列表，replica/resource界限和硬化模板。 入院后检票。

构建，控制和保护 - 服务端点命名空间使用默认的密度网络策略，只允许DNS，代理对控制器依赖。 这需要执行CNI，而不是光是仁爱网。 测试剖面图将使用带有预装Debian/scratch图像的自有类型桥上的绑定Cilium释放。 Cilium 1.20.4文件通过Kubernetes 1.36支持；准备的节点是1.37，所以前置兼容性是一个明确的资格问题，而不是供应商支持索赔。 不允许对daemon/host网络设置或较弱的CNI回落设置进行更改。 如果所选的Tuple无法通过准备状态和真实的网络控制，这部分仍然为BLOCKED，没有CI/deploy 注册是合格。

所选策略的测试夹具和removal/restoration活化的正可达性必须区分执行和不可用的服务器。 Job/neighbor流量到受保护的端点必须失败，同时允许依赖性工作。 L3/L4政策并不是所有过滤或应用级别攻击的证据。

<a id="functional-and-negative-qualification"></a>

## 职能和负面资格

1. 验证控制器执行器=0，并在一次性代理上进行真实的构建。 检查实际工作Pod /environment/mounts；保留controller/deploy/API证书缺位。
2. 从单独发布的岗位身份中，需要实际的API Forbidden来进行保密，执行，RBAC和own/foreign工作量的突变。 单独检查控制器。
3. 从发射机和部署身份，行使有效的呼叫，然后直接恶意的SA/token，Secret/env，privileged/hostPath/host命名空间，图像，资源，复制和外国目标呼叫。 获取准确的状态反应，不能 -i。
4. 检查已创建的硬化Pod，并单独执行允许的部署；Jenkins 没有添加特权部署节点或admin kubeconfig，以使其工作成功。
5. 记录语义控制(政策取消 ) —— 名称为非法请求被接受；恢复 —— 以阳性对照禁止)，源针，版本和清理。

现有设施需要操作员升级：排水作业，断开旧代理，将控制器执行器设置为零，取消旧的broad/group/cluster授权和证书，安装admission/CNI政策，然后重新录用。 应用狭义的作用不能减去未知的外部赠款或取消出口的管理员证书。 这项工作没有自动生产升级或证书旋转。

<a id="sources"></a>

## 资料来源

- [Jenkins Java 支持](https://www.jenkins.io/doc/book/platform-information/support-policy-java/)：控制器和代理使用目前支持的JVM。
- [Cilium 类安装](https://docs.cilium.io/en/stable/installation/kind/)：禁用默认的CNI，预装图像，然后限定真正的执行。
- [Cilium Kubernetes 兼容性](https://docs.cilium.io/en/stable/network/kubernetes/compatibility/)：已公布的发布矩阵与本地测试的Tuple不同。

botstrap results：Kubernetes v1.37.0/Cilium 1.20.4在33秒内就绪，并有经过验证的OCI本地进口和明确拥有的节点API地址。 内部桥梁没有通往服务VIPs的默认路线；CNI使用注册的API IP，并有正常的CA/name验证。 图片摘要，桥梁隔离和准备预算被保留。 早期的设置失败被单独保存，不是NetworkPolicy检测。 Tools/public OCI缓存现在被忽略的`tmp/security-tools/`下直播；私人临时运行使用`tmp/security-runs/`(0700)。

观测合格：`api-05`返回了32预期Forbidden回复和两个命名的能力控制；2。 `runtime-01`和`network-01`在可支配的UID10001代理上搭建了真正的CLI，其控制器执行器=0，没有安装插件。 `network-01`测量了20的流量：6个allowed/healthy回复，10个被封杀的回复，4个被命名者禁止成功回复，同时单独删除这3个政策。 恢复政策阻止了同样的流动。 这包括只使用其公共CA的API、邻里、邻里控制者及邻里控制者；允许的DNS/controller依赖继续工作。 7个限值Cilium障碍在I/O.前检查了准确的政策名称，实现了服务端点修改。实际应用Pod和单独部署主机也通过了正负的API控制。 所有被接受的运行都去除了他们拥有的cluster/network. 这些结果使这个单节点参照Tuple和这些明确的控制具有资格；它们不主张供应商支持1.37，完整性或生产隔离。

[原始文档](../../../../handoff/ADR-2026-11-09-JENKINS-CAPABILITIES.md)
