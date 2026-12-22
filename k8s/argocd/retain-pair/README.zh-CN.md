# 两份 Retain 控制器副本

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../../README.zh-CN.md) · [模块目录](../../../docs/wiki/modules.zh-CN.md)

两个 Deployment 使用不同证书处理同一登记对象与计划。控制器关闭准入并仅移除自身的终结器。

部署前须将固定镜像摘要与实际 UID、代数、命名空间和计划 ID 分别和两份配置核对。每个副本拥有独立客户端证书。删除登记对象时，应按 UID 与时间关联数据库记录和 Kubernetes 审计。验收要求计划只关闭一次且其他终结器仍存在。应用可用性应独立通过 HTTP 检查评估。

**如何解读结果**

验收时应将单条关闭记录与两份副本的审计事件核对，确认其他终结器仍在。应用可用性需单独测量。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 对象与计划 | 名称和命名空间定位资源。实际 UID 与计划 ID 将关闭操作绑定到正确发布。 |
| 终结器与关闭记录 | 须分别核对计划关闭记录与 Kubernetes 中剩余的终结器。可用性需要应用观测数据。 |

实现 · [kustomization.yaml](kustomization.yaml)

检查或样例 · [check-profiles.py · require](check-profiles.py#L19)

[术语定义](../../../docs/wiki/entities.zh-CN.md#gitops) · [流程](../../../docs/wiki/workflows.zh-CN.md#retain) · [密码机制与镜像准入](../../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
python3 -I -B conformance/retainpackage/test-profile-pair.py
```

<a id="record"></a>

<a id="два-экземпляра-secureworkload-retain"></a>

## SecureWorkload Retain共两册。

该套件为注册的`test-ns/release`运行了两个`aprime-secureworkload-retain watch`例和一个计划。 每个Deployment请求一个Pod，拥有自己的选择器并挂载其复制证书。 单独的证书允许您将Kubernetes审计请求与特定实例链接。 套件中包含了Linux/amd64和摘要的OCI宣言。 [资源构成](kustomization.yaml) · [Retain的来源和测量](../../../handoff/retain-2026-11-27/README.zh-CN.md)

<a id="проверка-до-развёртывания"></a>

### 部署前核查

从工程根部执行一个命令。 您需要 Docker 和 Python 3.11 或 以后。 新的`tmp/`目录将在发射时印刷。

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

装配容器接收Go，umoci 0.5.1和kubectl 1.37.3等模块。 如果正式的kubectl已经保存在工程内部，则要求`APRIME_GITOPS_KUBECTL_FILE`或`--kubectl-file`。 `--envtest-archive` 选项接受 `controller-tools/envtest/kubectl` 的归档。 如果它从11月工具包中拥有一个1.37.0客户端，容器会下载固定的1.37.3发布。 在组装前，容器与网络断开。 团队从Git工具包中收集可执行文件，检查OCI层和Kustomize结果的内容，检查剖面图，并通过Docker运行图像。 主机存储文本日志，JSON和YAML。 在`cleanup.json`中，删除临时资源的结果记录下来。

| 观察员 | 当地检查的是什么？ |
|---|---|
| 构建 Go 1.26.11 和 umoci | 从工作树和源的干净副本获得了与SHA-256 `f9c755ff09ae7f1187c8fbc5ebc070fa02843270bf06d239e2b0a1d6fac830a4` 相同的可执行文件。 摘要 OCI 宣言 - `sha256:e382ae1cd8cd28c922c825e8d25323cce0379dffdaa8738b4a7f10f4cb7a5294`。 |
| Kustomize 5.8.1和YAML核查 | 基本集包括8种资源，包括两种复制品的NetworkPolicy。 与两名即将离任的政治家的重叠包含10项资源。 对于`a`和`b`，选择了不同的机密和选择器，一个共同的秘密数据库和一个摘要图像。 招生政策及其约束性有一个集群领域。 修改后的标记，替换"秘密第二副本"，选择者的交叉点和附加的写权被各自控制时拒绝。 |
| 本地 HTTPS 接收器 | 一个来自已验证层的可执行文件下载了两个包含证书时间路径的已完成模板。 接收者看到两张不同的证书，并从`test-ns/release`区域内的每个实例得到GET。 接收器还原了设想的测试环境 HTTP 403。 带有另一个实例的指纹的配置文件在身份被加载时以1代码结束。 |
| Docker | 来自`65532:65532`用户的切入点在没有参数的情况下返回了2代码。 在没有配置文件且模板未填充的情况下，1代码在stderr中以单独的原因获得。 |

`image.json`包含三个不同的SHA-256 s，用于显示，Docker配置和可执行性。 对于`image`字段Kubernetes，则使用`manifest`的值。 `replicas.json`文件显示组装后挂载的YAML，`profiles.json` - 指纹临时证书和实际请求。 入口控制器存储在`entrypoint.json`中。 目前的接收器观测到HTTPS到API。 PostgreSQL计划处理的结果在之前的4个实验中收集。 为了评估目标数据组节点是否有应用程序，这一经验是不够的。

<a id="входы-целевого-стенда"></a>

### 目标测试环境投入

对于每份复制品，CPU请求为`100m`和内存`64Mi`。 限制为`500m`和`128Mi`。 这些是测试环境的初始值。 必须衡量其负载是否足够。

基本NetworkPolicy从两个Pod s隔离出准入流量，在`test-ns`中加盖`app.kubernetes.io/name=aprime-retain`标记。 工作每个复制需要两个输出的TCP连接 - 与Kubernetes API和PostgreSQL。 在目标Kustomize中增加一个来自填充的剖面图A和B的叠加政策。 在新目录中，下一个命令表单YAML在发布前进行验证。 `APRIME_RETAIN_PROFILE_A`和`APRIME_RETAIN_PROFILE_B`变量包含相应的复制品配置图的路径。

```sh
mkdir tmp/retain-overlay
python3 -I -B k8s/argocd/retain-pair/render-egress.py a "$APRIME_RETAIN_PROFILE_A" > tmp/retain-overlay/egress-a.json
python3 -I -B k8s/argocd/retain-pair/render-egress.py b "$APRIME_RETAIN_PROFILE_B" > tmp/retain-overlay/egress-b.json
cat > tmp/retain-overlay/kustomization.yaml <<'YAML'
resources:
- ../../k8s/argocd/retain-pair
- egress-a.json
- egress-b.json
YAML
kubectl kustomize tmp/retain-overlay
```

生成器从配置版本，目的和地址读取。 策略选择一个特定的复制品，并且只允许每个数字的IP带有它的TCP端口。 对于IPv4，使用前缀`/32`，用于IPv6 - `/128`。 改变地址需要更新相关政策。 在目标测试环境上，检查CNI中的NetworkPolicy支持，Service地址翻译的效果，以及其他允许同一Pod传输的政策。 Kubernetes结合了所有相关政策的许可。 [语义学 NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

管理员指定其登记簿的名称而不是`registry.invalid/aprime/retain`，并将一个图像与指定的摘要放在那里。 在已准备好的容器中创建OCI布局的食谱取自源根快照和一个新的目的地目录。 [大会食谱](../../../conformance/retainpackage/build-oci.sh)

运营商接收注册存储，计划，物理集群，UID以及初始正生成接收对象的标识符。 OperationStore需要一个至 040 的连锁迁移，以及这个计划中预先注册的LOGIN Retain，角色为`pipeline_secureworkload_finalizer`。 集群需要相应的CRD和命名空间的`test-ns`。 该模板是为`aprime.example.test`组，`release`资源以及`aprime-lifecycle-owner`招生政策设计的。 [配置图案](profile.template.json) · [终结器的所有权政策](../lifecycle-finalizer/policy.yaml)

基础清单的摘要指向历史构建。应用迁移 040 后，请使用当前提交构建 Retain，并在部署覆盖层中指定新的摘要。

| `test-ns` 中的秘密 | 目录和领域 |
|---|---|
| `aprime-retain-api-a`, `aprime-retain-api-b` | 每一区都有自己填充的`profile.json`，`ca.crt`，`tls.crt`和`tls.key`。 两张Kubernetes客户端证书以`aprime-lifecycle`的用户名发给不同的密钥。 角色约束限制了SecureWorkload的访问。 |
| `aprime-retain-db` | 常见于注册的LOGIN数据库的两部复制品`ca.crt`，`tls.crt`和`tls.key`。 DB和Kubernetes证书是不同的身份。 |

每份副本，填写一份模板。 从注册中将`Generation: 0`替换为原代。 这两种情况都有相同的登记和数据库参数。 对于API和数据库，请指定与端口，TLS名称和先前已知的SHA-256 SPKI服务器的数字地址。 `CADigest`是从PEM文件的精确字节计算出来的，`CredentialDigest`是从DER客户端证书计算出来的，`LeafSPKIDigest`是从SubjectPublicKeyInfo服务器证书的DER结构计算出来的。 每个秘密都由只读挂载。 证书的送达和登记由有关部门的持有人进行。 [名义作用和参考](access.yaml)

<a id="сверка-профилей-с-регистрацией"></a>

#### 与注册对齐配置文件

在创建Secret之前，可以找到一个混淆的计划，另一个复制品的剖面图，或者在两个API证书中重新使用一个密钥。 球队需要Python3.11+和OpenSSL。 在项目内准备下列公共入口。

| 变量 | 目录 |
|---|---|
| `ENROLLMENT` | 注册所有者提出的文件，其中包含`registration`对象，如`retain-enrollment.json` 本地测试环境。 随便你怎么说吧 |
| `PUBLIC_API_A`, `PUBLIC_API_B` | 二门目录。 每一个都包含一个填充的`profile.json`对应的`ca.crt`和`tls.crt`。 |
| `PUBLIC_DB` | 为PostgreSQL配有常见的`ca.crt`和`tls.crt`目录。 |

```sh
python3 -I -B k8s/argocd/retain-pair/check-profiles.py "$ENROLLMENT" "$PUBLIC_API_A" "$PUBLIC_API_B" "$PUBLIC_DB"
```

团队只阅读列出的文件。 用代码0，它输出对齐的计划，UID，生成和UTC验证点。 复制品必须与数据库的注册和连接相符，两个Kubernetes证书的公钥必须不同。 检查指纹 CA和客户证书，并检查其是否符合包路径。 对于三份客户证书，核查时间必须位于`[NotBefore, NotAfter)`间隔。 `--at`选项需要时区的时间。 当出现差异时，命令返回2，并在 stderr 中表示字段或身份。

检查完成离线。 在发射时，Retain单独验证私钥遵守证书的情况。 在运行的测试环境上观察到服务器密钥，mTLS，LOGIN权利和应用程序可用性。

为了衡量可用性，预选一个具有已知状态和响应机构的GET应用程序。 保存客户端日志，DELETE审核，以及第一次回执返回的时间。 从此数据中，您可以在删除前，恢复窗口中以及之后计算成功请求的比重。 日志格式在本地的HTTP控制上单独检查。 [命令、数据和输出边界](../../../conformance/releaseadmission/README.zh-CN.md#запросы-приложения-во-время-восстановления)
