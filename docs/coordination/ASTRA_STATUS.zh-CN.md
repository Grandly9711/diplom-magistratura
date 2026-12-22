# Astra - 进展

<details>
<summary>其他语言</summary>

[Русский](ASTRA_STATUS.md) · [English](ASTRA_STATUS.en.md) · **简体中文**

</details>

<a id="astra--ход-работы"></a>

更新时间：2026-09-09。 M0.1和M0.3a是完整的软件。 Fable的M0.5执行被进一步采纳和补丁；软件回归正在进行中。 M0 尚未完成。

<a id="m01--аргументы-команд"></a>

## M0.1 - 团队参数

- 图像引用在文件写入前被验证；现有的tag/digest被保存，而`:latest`只有在文件没有被添加时才会被添加。
- 动态值是独立的POSIX shell和Groovy编码器。 Scanner/framework/Helm参数维持边界，不改变团队的结构。
- 无法允许的图像引用，NUL，无效的UTF-8和类似选项的位置值在Jenkinsfile发布前被否决。
- Helm图的发现通过`ReadDir`读取字面路径，所以工程名称中的空格和glob元符号不会影响搜索。

关键路径：`internal/generator/{command,image,generator,security}.go`，他们的焦点测试，`internal/projectfs/projectfs.go`和`internal/cli/command_safety_test.go`。

<a id="m03a--честные-исходы-buildtestbenchmarkscanner"></a>

## M0.3a - 公平build/test/benchmark/scanner结果

- Python测试阶段区分成功pytest，没有带有退出代码5的测试，以及真实的失败；错误不再变为成功。
- C建设和基准保留了原来的退出代码。 基准首先清理旧文物，记录结果为Jenkins错误，并发布文本报告。
- 扫描机生命周期清理旧的文物，创建服务器生成的Pod，检查UID，等待特定容器的终止，保存logs/status/report，通过原始的DeleteOptions只去除相同的UID。
- 超时，launcher/process故障，政策结论，报告不全和覆盖范围不明，分别报告。 一台扫描仪的故障不会隐藏，也不会妨碍收集第二台设备的证据。
- Kube-bench对发现使用专用退出代码42。 成功扫描仪的覆盖范围不明，使`UNSTABLE`，发现kube-bench - `FAILURE`

M0.3b仍然：目前的Kubescape退出无法可靠地区分政策拒绝与runtime/process失败，没有固定和可核实的CLI版本。 这在报告里显然是`failed_or_denied`，所以M0.3还没有完全关闭。

关键路径：`internal/generator/{outcome,scanner}.go`，`generator.go`，`security.go`和聚焦测试；`internal/integration/integration.go`中的工具探测器考虑到GNU的`timeout`。

<a id="приёмка-m05--resilience-correctness"></a>

## M0.5 - 复原力正确性

原交售的Fable增加了准确的复制品保存，单独的清理上下文和行动后的证据。 在一次独立审查中，发现并纠正了错失情景可能使总体报告成功，具有相同标签的外国人Pod可以进入证据，并且与突变分开进行UID测试。

- `unknown`和`not_run`是`ResilienceTest`的机器状态；汇总后，两者都使整合报告不成功。
- `--failure-tests`包括Kubernetes检查。 如果不能成功组装`--metrics`，故障情况就不会发生，报告显然没有成功。
- Pod s是通过UID `Deployment → ReplicaSet → Pod`链选择的，而不只是通过标签；这支持了带有`matchExpressions`的部署选择器，排除了其他人的同标签Pod。
- 推出重启需要修改动作后注释`kubectl.kubernetes.io/restartedAt`。 在无法使用时，倒置生成方只接受用新的非空UID和动作后`creationTimestamp`准备的Pod。
- Pod删除从UID-precondition发送原始的`DeleteOptions`；重制的同名Pod不删除。
- 在`replicas replace` 之前，缩放并恢复使用一个带有UID `test`操作的单个JSON补丁。 调用者上下文取消后进行清理，并限制在30秒内。
- 在每一次故障前，UID，对所选工作量的正面期望状态和健康状况进行重新检查。

主要路径：`internal/integration/{integration,kubernetes_resilience,kubernetes_resilience_observe}.go`，假组和重点测试，兼容`Evidence`/`EvidenceLimits`场在`internal/domain/kubernetes.go`中。 `internal/cli/run.go` 文档强制标记，并拒绝没有一般失败测试选择的缩放方案。

<a id="проверка"></a>

## 验证

| 命令/检查/检查/检查/检查/检查/检查 | 结果 |
|---|---|
| `go test -buildvcs=false -count=1 ./...` | PASS |
| `go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration` | PASS |
| `go vet -buildvcs=false ./...` | PASS |
| `go build -buildvcs=false -o /tmp/pipeline-tool-m05 .` | PASS |
| `gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs` | 空 |
| 真实的 Groovy/Jenkins 运行时间 | 它没有开始； `groovy` 失踪 |
| 现场minikube/k3s 和错误注射 | 从未开始 |

由于工作目录中存在空的或无法操作的`.git` 元数据，所以需要`-buildvcs=false`；Git代码没有初始化或恢复。

<a id="следующий-шаг-и-ограничения"></a>

## 下一步和限制

接下来的顺序子步骤是M0.2：显式cluster/context/namespace/workload/container和去除命名空间 - 宽图像重写。 随后是M0.4生命周期事件，M0.6安全文件发布和M0.7演示硬化。

M0.1中支持的图像参考描述文件已有意成为完整的Docker语法。 战术上正确的摘要还没有测试内容的可信度 – 它是M2。 M0.3a不能证明扫描仪是在真实的Jenkins中进行。 M0.5在程序上被一个假集群验证，但操作接受需要单独进行隔离直播，同时选择目标并观察清理。

<a id="источники-синтаксиса"></a>

## 语法来源

Groovy编码与[单行](https://docs.groovy-lang.org/latest/html/documentation/core-syntax.html#_single_quoted_string)协调，pytest no-tests with [官方退出代码](https://docs.pytest.org/en/stable/reference/exit-codes.html)，kube-bench的发现与[旗帜`--exit-code`](https://github.com/aquasecurity/kube-bench/blob/main/docs/flags-and-commands.md)协调。 UID原始删除器在[执行kubectl](https://github.com/kubernetes/kubectl/blob/master/pkg/cmd/delete/delete.go)上进行测试，资源链依赖于[Kubernetes ownerReferences](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)。
