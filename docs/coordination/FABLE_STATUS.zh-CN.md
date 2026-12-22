# 有事实根据的报告

<details>
<summary>其他语言</summary>

[Русский](FABLE_STATUS.md) · [English](FABLE_STATUS.en.md) · **简体中文**

</details>

<a id="отчёт-fable"></a>

更新时间：2026-09-09。 面积：M0.5，现有的选入Kubernetes弹性测试工具。 所有权限制：[README 协调](README.zh-CN.md)。

<a id="статус"></a>

## 状态

| 挑战 | 状态 |
|---|---|
| F1. 正确修复复制品 | 由Fable公司执行，由Astra公司加强和接受 |
| F2. 确认各种设想的结果 | 由Fable公司执行，由Astra公司加强和接受 |

M0.5在进一步核实和纠正边界案件后，在软件部分采用。 直播集群未启动，断层注入未进行，因此在真实minikube/k3s上操作接受仍然是单独的允许运行。 `internal/integration/**`地区已经撤离，进行联合M0.2检查和准备。

<a id="изменённые-файлы"></a>

## 修改的文件

- `internal/integration/kubernetes_resilience.go`：目标身份，复制品保存，与上下文进行清理，验证机，三种情况有先决条件。
- `internal/integration/kubernetes_resilience_observe.go`是一个新的文件：目标范围监视工作量，它的吊舱和相关服务。
- `internal/integration/kubernetes_resilience_test.go`：情景和保护条件的重点回归。
- `internal/integration/kubernetes_fake_cluster_test.go`是一个新文件：一个假集群，它释放kubectl JSON，并将突变应用到合作集群。
- `internal/integration/integration.go`是一个没有快照收藏器设置的`collectKubernetesResilience`呼叫。
- `internal/integration/kubernetes_test.go` – 测试夹具 `healthyDeploymentsJSON`增加了`namespace`和`uid`。
- `internal/domain/kubernetes.go`是对`ResilienceTest`的兼容添加：`Evidence`和`EvidenceLimits`，两者都是`omitempty`。

在选定的区域之外，没有什么变化。

<a id="f1-восстановление-replicas"></a>

## F1. 修复复制品

| 情况 | 没错。 | 积分 |
|---|---|---|
| `spec.replicas: 0` | 恢复到 1 复制，初始状态无声改变 | 剧本获得`not_run`，无变异。 |
| `spec.replicas` 失踪 | 1被用作"原始"值。 | 设想方案未开始：该数值没有被观察到 |
| `spec.replicas: 3` | 通过 `replicas < 1 → 1` 夹击保留 | 保存精确的观测值，切除 |
| 选择器与几次部署同时进行。 | `items[0]`曾发生变异，后发生变异。 | 拒绝列入候选人，`not_run`，无变异 |
| 缩放后取消上下文 | `restore`在被取消的上下文上，并且总是下降。 | 清理获得独立的30 限制；尝试及其结果得到报告 |
| `kubectl scale --replicas=0` 返回错误 | 未清理返回失败 | 结果标识不明，进行清理。 |
| 在缩小和恢复之间交换对象 | 适用于同名物体的还原 | UID在同一JSON补丁中进行解剖测试，对象不变。 |
| 还原错误 | 部分上下文丢失。 | 消息包含一个初始错误，一个还原错误，以及一个可能为零状态的警告。 |
| 目标无UID | 该变异被进行。 | 脚本不会运行 |

<a id="f2-подтверждение-результата"></a>

## F2. 确认结果

| 情况 | 没错。 | 积分 |
|---|---|---|
| 动作后立即 快照 | 旧健康舱在毫秒内成功 | 观察只有在行动之后才能被接受，而且只能与行动本身的证据一起接受。 |
| 重新启动( O) | 任何健康的快照 | 需要一个新的行动后`restartedAt`，然后确认生成和准备状态 |
| 无法生成 | 未考虑。 | 退缩需要新的非空Pod UID和动作后`creationTimestamp`；限制记录在`EvidenceLimits`中。 |
| 删除显示器 | 任何健康的快照 | UID-conditioned 删除；原 Pod 已消失，已出现相同拥有的 ReplicaSet 的新准备的 Pod。 |
| 邻国Pod的幸存者 | 可以考虑确认。 | 在删除前使用的UID中必须没有替换 |
| 缩放还原 | 任何健康的快照 | `spec.replicas`返回同一UID上的记录值，同一目标再次准备就绪。 |
| 外国人或同标签pods/services | Namespace-wide/label-only 快照 扭曲恢复 | Pod允许在UID链上使用Deployment → ReplicaSet → Pod；服务 – 在 pock模板标签上使用。 |
| 超时，取消，未知结果 | 可能看起来是正常的失败 | 单独措辞：`recovery was not confirmed`，`unknown result` |
| 未执行的场景 | 报告没有发表，或看起来无害。 | 机器状态 `not_run`；一般整合报告失败 |
| 第一次失败后的第二次失败 | 注射是毫无疑问的。 | 在重新解读每个错误先决条件之前：目标相同、期望积极、工作量健康 |
| `RecoverySeconds` | 失败时填满。 | 仅在确认后完成 |

<a id="ключевые-решения"></a>

## 主要决定

1. **拒绝而不是猜测。** Preflight 除非有UID，精确的初始复制数字，单个目标，活的拥有者链，或者健康的工作量，否则不会触发突变。
2. **清理不继承取消。** `restoreDeploymentReplicas`使用`context.WithTimeout(context.WithoutCancel(ctx), 30s)`  ⁇。 这使恢复的努力有限；其错误仍然出现在报告中，没有被宣布为成功。
3. **核查和效果是合并的。** Scale-down/restore使用JSON 补丁：`test /metadata/uid`操作先于`replace /spec/replicas`在单个API请求中。
4. **证据是行动**推出需要新的`restartedAt`；倒置和吊舱替换需要新的UID和动作后创建时间。
5. **健康是工作量本身。** Pod通过ownerReferences Deployment → ReplicaSet → Pod 解决，包括`matchExpressions`；服务通过poot模板标签选择。
6. **正在记录各种限制。** 无法获取的生成，吊舱，服务或时间戳都包含在`EvidenceLimits`中。 `unknown` / `not_run` 不成功。

<a id="проверка"></a>

## 验证

对2026-09-09的最后联合审计：

```text
go test -buildvcs=false -count=1 ./...                                  PASS
go test -buildvcs=false -race -count=1 ./internal/generator ./internal/integration  PASS
go vet -buildvcs=false ./...                                            PASS
go build -buildvcs=false -o /tmp/pipeline-tool-m05 .                    PASS
gofmt -l internal/cli internal/domain internal/generator internal/integration internal/projectfs  пусто
```

`-buildvcs=false`是因空或无法操作的`.git` 元数据而使用。

<a id="покрытие-тестами"></a>

### 检测范围

所有测试都使用假命令跑步和假集群，直播Kubernetes不运行。

目的和复制品：对缺失的字段明确为零，在解析级别和报告级别上模糊的选择器，没有UID的目标，恢复3复制品的确切价值。

推出重启：新动作注释，stale/concurrent生成，不完全推出，不生成后退，空UID，缺失创建时间戳，同标签异形Pod，替换目标并取消监控。

Pod删除：确认为自有替换，原Pod未消失，其他ReplicaSet 丢失ownerReferences并用另一个UID重新使用名称。

健康：其他人的不健康资源不会失败恢复，健康的同名标签Pod不会掩盖一个被选择的目标的失败，`matchExpressions`通过所有者链支持，没有端点的连接服务失败验证。

序列：每例确认后连续三种情况；第一种情况后取消或退化，防止下一次失败发生。

缩放：错过零和未知的复制品，错过目标没有UID，取消后清理，原子UID - 测试，未知的缩放结果，用原错误还原错误，替换对象，绑定的清理上下文和无法恢复的工作量而不出现假成功。

<a id="ограничения"></a>

## 局限性

- 崩溃恢复没有保障。 如果在缩小规模与恢复之间终止了这一进程，工作量仍为零。 持久性生命周期为M3，但在此没有实施。
- 清理仅限于30 c。 使用较慢的API，服务器恢复可能无法跟上；这被报告，但状态没有被纠正。
- 身份验证依赖于`kubectl`输出的`metadata.uid`。 如果RBAC隐藏了字段，脚本完全不会运行。 这是有利于安全的有意识的选择。
- Pod所有权需要可读的ownerReferences和单独的ReplicaSet列表。 RBAC的不足导致飞行前未能成功。
- 仅支持Deployment。 StatefulSet，DaemonSet和"推出"不承认。
- 度量衡是飞行前的强制性测量。 如果它们被禁用或未实际组装，断层假想不会执行。
- 所有检查都是在假集群上进行的 真实`kubectl`在确认的集群上的行为没有经过测试。
- 断层注射器仍为选入测试工具。 没有创建自主恢复控制器、SQLite杂志和ML。

<a id="следующая-интеграция"></a>

## 下一个整合

1. **在CLI中注明证据。** `Evidence`和`EvidenceLimits`在JSON中可用；人读的CLI仍然在打印一个缩写的结果。
2. **M0.2目标范围。** 明确cluster/context/workload/container应取代基于实际选择器的输入，保留UID所有者链。
3. **现场接受。**需要单独一个孤立的minikube/k3s运行，由Deployment选择一个公尺服务器并进行清理检查。

<a id="удалённый-код"></a>

## 删除代码。

- `firstDeploymentName` - 无电话；返回列表的第一项目，与拒绝模糊的目标相矛盾。
- `firstPodName`，`selectResiliencePod`，和`selectResilienceDeployment`通过工作量观察被目标选择所取代。
- `waitForKubernetesRecovery`、`kubernetesSnapshotHealthy`和`TestKubernetesSnapshotHealthyRejectsDegradedSnapshot`是必须从M0.5中移除的命名空间宽度测试。 快照本身(`collectKubernetesSnapshot`，`buildKubernetesSnapshot`)是未受污染的，仍用`--watch`模式进行测试。
