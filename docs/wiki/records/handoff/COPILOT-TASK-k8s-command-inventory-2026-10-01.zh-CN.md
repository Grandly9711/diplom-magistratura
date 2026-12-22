# 副驾驶任务：盘点Kubernetes发电机指令(G02，01.10.2026)。

<details>
<summary>其他语言</summary>

[Русский](COPILOT-TASK-k8s-command-inventory-2026-10-01.ru.md) · [English](COPILOT-TASK-k8s-command-inventory-2026-10-01.en.md) · **简体中文**

</details>

<a id="задание-copilot-инвентаризация-kubernetes-команд-генератора-g02-01102026"></a>

编写：东道主。 这是一份只读 遗留的CLI清单。 副驾驶不就目标所有权，授权，信任的A′或生成器修正做出决定。 在下一次切开之前，由线索检查结果。

```text
目标与状态：一个表格AS-IS - 所有Kubernetes - 相关命令的清单，
internal/generator/. 可以生成，请检查哪些参数是目标
它实际上达到了每一个命令；代码没有改变。 这是遗产AS-IS，不是
可信 A′ 属性证明

读( 按此顺序)：
  - handoff/START-HERE.md
  - AGENTS.md
  handoff/POTENTIAL-BUGS-AND-GATES.md，字符串 G02 和相关 G01/G07/G08
  - internal/generator/generator.go
  - internal/generator/command.go
  - internal/generator/security.go
  - internal/generator/scanner.go
  - internal/generator/observability.go
  - internal/generator/*_test.go
  - internal/domain / *(仅包含deployment/target配置的定义)
    引用生成器
  internal/cli/run.go( 只用于生成的目标配置组装站点)

允许的路径：
  - handoff/COPILOT-K8S-COMMAND-INVENTORY-2026-10-01.md(新文件)，
    唯一允许的可变路径)

Forbidden 编辑：
  任何现有文件和任何代码；
  - internal/generator/generator.go, internal/generator/command.go,
    internal/generator/security.go, internal/generator/scanner.go,
    internal/integration/*, internal/cli/*;
  测试夹具 测试，新文件外的文档
  批准目标所有权、授权的任何决定或措辞，
    未关闭或production/trusted A′担保。

输入：
  基本修订：f43938b(完整的SHA可以通过git rev-parse获得)。
  G02 从handoff/POTENTIAL-BUGS-AND-GATES.md：CLI将精确目标传送到
    配置，但是遗留生成器命令可能不会使用它。
  - 清单应涵盖kubectl apply/create/delete/rollout/exec和
    其他kubectl挑战，赫尔姆，斯卡福尔德，科姆斯，库斯托米兹，库贝猎人，
    Kube- bench，Kubescape 和其他扫描仪命令，如果它们是真实的
    由代码生成；
  - 只考虑生成器或其辅助器功能产生的指示，
    在评论和测试假工具时不要任意排行。

格式：
  标题、日期和基本审计。
  带有列的主表格：
  # 命令/战略 # 生成路径和字符串 # 生成条件 # #
  QQ 实际使用的目标参数 QQ 未使用/不明确参数 QQ
  覆盖测试(路径、功能/行) ++ 状态 AS-IS |

  在“实际使用的目标参数”栏中，分别列出：
  context/cluster、Kubeconfig、命名空间、workload/Deployment和集装箱，
  如果参数存在。 不考虑仅仅因为，
  配置中的内容：显示生成命令的特定片段
  或明确表示"没有使用。"

  对于每行，给出精确的命令或稳定的命令模板。
  包括环境变量和参数。 对于动态命令，请指定，
  图像、工作量、容器、命名空间和文件/操作名称来自何处？
  如果单个帮助器生成多个选项，则另作一行。
  或以一行列出各选项，并明确区分。

  在表后增加"方法与限制"一节：使用只读。
  搜索命令(例如带路径的rg)，没有活集/现实世界
  Helm/Skaffold/scanner 发射，以及“团队生成”和“团队生成”之间的区别。
  "经考证的队伍"。 不要对团队是否安全作出任何结论。

接受情况：
  该表涵盖了每个实际生成的Kubernetes - 相关的命令和
    internal/generator/战略，包括scanner/security分支；
  每条线路都有路径和编号 生成线、条件、实际
    目标字段和具体试验或“无单独试验”
  G02 由可核实的事实反映：目标字段只标有使用
    如果在最后命令string/script中可用；
  (a) AS-IS事实、TARGET索赔和关于更正的建议并非混杂在一起；
  新建 UTF-8 文件，现有文件不更改。
  执行 git diff --check 和 git 状态 --short；交付指定退出代码
    并确认只更改了允许的文件；
  代码、测试和产生的管道产出不改变。

交付：
  仅查找新交接文件；
  - 附有出口代码的简短搜索命令清单；
  git diff --check 和 git 状态 --short 带有退出代码
  如果生成或覆盖的道路模糊不清，则问题和限制。

停止并询问线索何时：
  发现代码和接受的ADR/context之间的不一致。
  为了对团队进行分类，必须解决目标的所有权问题，
    授权、 发布权限、 信任的 A′ 或失败关闭行为
  如果没有建筑解决方案，就不可能区分生产道路和示范道路。
  要继续，需要编辑代码、测试或已有文档。
```

<a id="примечание-ведущему"></a>

## 主持人的说明

返回结果后，请检查所有 diff，路径和 `git diff --check`。 该表仅是单独G02解决方案的输入，不允许Copilot更改生成器或者在他人的Deployment，侧车，重制或不正确的cluster/context.中加入负测试。

[原始文档](../../../../handoff/COPILOT-TASK-k8s-command-inventory-2026-10-01.md)
