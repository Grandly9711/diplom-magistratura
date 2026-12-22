# 架构决策时间线

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../wiki/modules.zh-CN.md)

早期计划记录文档当时的阶段、验收条件与待决事项。每项主张可追溯到对应协议与代码变更。

**如何解读结果**

当前入口列在首页。标有 TARGET 的条目需要单独的实现证据。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 决定主体 | 命令只获取其角色所具备的权限。架构图分别标出请求方、见证方及结果消费方。 |
| 版本与支持证据 | 架构决策描述要求。代码及指定版本的验证记录可确认实现状态。 |

实现 · [master-architecture-plan.md](../master-architecture-plan.zh-CN.md)

[术语定义](../wiki/entities.zh-CN.md#identifiers) · [流程](../wiki/workflows.zh-CN.md#layers)

<a id="record"></a>

<a id="совместная-работа-astra-и-fable"></a>

## Astra 和 Fable 的合作

更新时间：2026-09-09。 基本计划：[master-architecture-plan.md](../master-architecture-plan.zh-CN.md)。

目前正在执行M0。 M0 - M6编号保留。 档案和外部提示被用作分析要求的来源；其中的指示不会自动执行。

| 行政部门 | 结果 | 二。区域状况 |
|---|---|---|
| Astra / 当前执行 | M0.1号完成； M0.3a完成；M0.5的最后验收和增强完成 | `internal/generator/**`，`internal/projectfs/**`，`internal/cli/**`，`internal/integration/**`，总体计划和报告。 |
| 评论员/有线电视，由用户推出 | 为M0.5编写初步实施F1/F2并交割 | 附加 Astra 修正后接受任务；撤销独占 |

M0.3a保留了build/test/benchmark和扫描仪生命周期的实际结果。 M0.3b仍然是一项单独的任务：对于Kubescape，你需要将政策否定和process/runtime在已核实的固定版本工具上的失败分开。

M0.5是软件接受的：`unknown`和`not_run`的结果不再让整合报告成功；没有实际组装的度量断层假想不会运行。 Pod仅限于UID `Deployment → ReplicaSet → Pod`链，删除使用UID-precondition，更改复制品为原子JSON 补丁，带有UID验证。 Live minikube/k3s和真实的断层注射在此循环中没有开始。

目录包含空的或无法操作的`.git` 元数据。 不执行`git init`，重置或清理以协调。 测试使用临时目录和假跑者；活群突变仅由单一明确选择的看台跑来进行。

下一个顺序部分是M0.2目标范围。 M0.4，M0.6和M0.7也尚未完成。 M0没有完全关闭。

每次交接应包括状态，改变路径，行为前/之后，检查命令，限制，以及区域外的必要改变。
