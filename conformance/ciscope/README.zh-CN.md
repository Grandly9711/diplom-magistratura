# CI 观察者的权限

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

独立角色可读取 Deployment `ci-demo/app`。测试将该 GET 的成功结果与越出权限范围的拒绝进行对照。

**如何解读结果**

CI 的一次读取不能生成NeGNU SHUE签名见证。应核对名称、命名空间、操作和实际身份。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 决定主体 | 命令只获取其角色所具备的权限。架构图分别标出请求方、见证方及结果消费方。 |
| 版本与支持证据 | 架构决策描述要求。代码及指定版本的验证记录可确认实现状态。 |

实现 · [observer.yaml](../../k8s/ci/observer.yaml)

检查或样例 · [check.py · main](check.py#L137)

[术语定义](../../docs/wiki/entities.zh-CN.md#identifiers) · [流程](../../docs/wiki/workflows.zh-CN.md#layers)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/ciscope/check.py --help
```

<a id="record"></a>

<a id="separate-legacy-ci-observer"></a>

## 单独的遗产CI观察员

运营商的管理员kubeconfig仍然为本地和私人。 信任的CI观察者只能通过明确的[作用](../../k8s/ci/observer.yaml)得到`GET apps/deployments`的`ci-demo/app`。 不信任的构建过程不会获得观察者，控制者或部署证书。 此读作不是NeGNU SHUE证据或释放权限。

```sh
python3 -I -B conformance/ciscope/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl --kind-subnet <owned-private-/24>
```

现有的自有型摊位需要准备的型号v0.33.0，kubectl及其固定的Debian Kubernetes v1.37.0节点图像。 它创造了独特的内部Docker bridge/control平面，私人的operator/CI证书和合成对象，然后删除cluster/network.不发生用户集群，图像拉动或真实旋转。 只有 元数据 - 只有站立命令和安全的 API Status/public-object 元数据 存档；符号，admin 配置和 私钥 留在临时树上。

真正的TokenRequest → 私人的`tokenFile` kubeconfig → 客户端-go GET 和直接认证的HTTPS请求的锻炼许可，而不是`auth can-i`。 准确目标读取成功； 秘诀get/list，Deployment，list/other，name/namespace，own/foreign补丁，RBAC创建，国外执行和薄荷托肯接收Forbidden。 两个临时角色控制器增加了秘密读取或删除目标名称限制；同样的甲骨文检测到对合成禁物的实际访问。 原始规则随后恢复Forbidden，并允许读取。 Unknown/setup/transport 错误无法满足这些命名的控制。 清除失败返回非零，没有 PASS。

这使一个RBAC 参考配置具有限制性。 它不符合Jenkins职位安排、工作量创造录取、CNI NetworkPolicy、k3s安装、运行应用程序Pods或生产赠款的资格。 经营者必须单独检查现有的group/cluster赠款；狭义的作用不能减去这些赠款。
