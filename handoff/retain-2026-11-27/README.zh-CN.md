# Retain 构建溯源

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

清单将 Git 快照、模块版本、迁移文件及实测 Retain 包关联起来，验证记录对应特定摘要。

**如何解读结果**

新构建有自己的标识。部署时须核对登记的 imageID 及两份副本配置。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 对象与计划 | 名称和命名空间定位资源。实际 UID 与计划 ID 将关闭操作绑定到正确发布。 |
| 终结器与关闭记录 | 须分别核对计划关闭记录与 Kubernetes 中剩余的终结器。可用性需要应用观测数据。 |

实现 · [provenance.json](provenance.json)

检查或样例 · [package-check.json](package-check.json)

[术语定义](../../docs/wiki/entities.zh-CN.md#gitops) · [流程](../../docs/wiki/workflows.zh-CN.md#retain) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

<a id="record"></a>

<a id="проверенная-версия-secureworkload-retain-v2"></a>

## SecureWorkload的验证版本 Retain v2

Git - committee `0439934f93fa271a8ea5f04eefbc679d52280574`为Linux/amd64保存包含在Retain构建中的69项目文件，以及39迁移的OperationStore。 对于每个文件，SHA-256会与上一个接收的源列表进行核对。 三个Go模块的版本由它们的`go.mod`和`go.sum`文件设置。 项目最初的HEAD为`947e2c3b`。 具有局部变化的测量工作树有单独的标识符。 [Git 标识符和归档校验和](provenance.json)

您可以从此集获取项目根的源代码。

```sh
mkdir -p "$PWD/tmp"
out=$(mktemp -d "$PWD/tmp/retain-source.XXXXXXXX")
git bundle verify handoff/retain-2026-11-27/source.bundle
git clone -q -b retain-linux-amd64 handoff/retain-2026-11-27/source.bundle "$out/source"
git -C "$out/source" rev-parse HEAD
```

在当地的4次运行中，每个计划都关闭过一次。 在Kubernetes的响应中，其他组件的终结器被保留用于之前的UID。 观察者从开始返回过程时获得了第一个全串`released`通过220，773通过223，以及329 ms。 归档包含源日志，表，计数脚本和已校验的diff 测试环境。 [计量材料](timing.zip)

Python 3.11或较新，足以独立计数。 团队使用上述目录。

```sh
python3 -I -B -m zipfile -e handoff/retain-2026-11-27/timing.zip "$out/timing"
(cd "$out/timing" && python3 -I -B conformance/releaseadmission/test-retain-times.py -v)
```

完成的两本包包含一个剖面图模板，一个标点角色和带有固定图像的宣言。 构建协议指定图像摘要，接收器mTLS观测，Docker完成代码，以及源核实结果。 [软件包和播放命令](../../k8s/argocd/retain-pair/README.zh-CN.md) · [分组经验准备议定书](package-check.json)
