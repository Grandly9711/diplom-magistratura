# K3S 测试的背景(供报告)

<details>
<summary>其他语言</summary>

[Русский](k3s-report-context.md) · [English](k3s-report-context.en.md) · **简体中文**

</details>

<a id="контекст-тестирования-на-k3s-для-отчёта"></a>

日期：2026-06-09。 工具测试章节关于k3s的原材料报告：在真实集群上测试的是什么以及结果是什么。 在文凭的文本下用你自己的话写。

<a id="1-зачем"></a>

## 1. 为什么？
`pipeline-tool`支持Kubernetes - 运行时间`k3s`(用于edge/IoT)。 目标是显示该工具在真实的k3s上工作，而不只是迷你库贝：项目分析，生成面向k3s的Jenkinsfile，现场集群检查，安全扫描。

<a id="2-окружения"></a>

## 2. 实体
- **工作分组(VPS)：** Debian 12，4 CPU / 6 GB，KVM虚拟化；k3s，Kubernetes **v1.35.5+k3s1**，`Ready`节点。 光线工程**例投票-应用程序**(5服务于现成的公映：投票，结果，工作进程，redis，db)已经部署。 皆是圆融。
- **本地 k3s( 平顶)：**主机`honor`，k3s安装了**正式指示**(`get.k3s.io`)，Kubernetes v1.35.5+k3s1。 用于轻量级**脚本信息**应用(官方Helm图)。

<a id="3-что-работает-с-результатами"></a>

## 3. 哪些是可行的(有结果)
<a id="31-анализ-проекта"></a>

### 3.1 项目分析
podinfo上的`analyze`：**离开**语言，后端类型，嵌合；拆解**依赖性**(74包)，`testing=true`，build_tools `[docker, make]`，部署`[helm, docker]`。 在表决-应用上，分析也是正确的(java等)。

<a id="32-генерация-k3s-пайплайна"></a>

### 3.2 生成 k3s- 管道
`generate ... --kubernetes-runtime k3s --deploy --image registry.local/...`:
- **构建/ 测试/ 确保 Kubernetes 集群**级(k3s，而非迷你库贝) **/部署**(`docker build`+`docker push`在`KUBERNETES_IMAGE_PUSH`，kube-hunter) 下有条件的**/ 安全扫描/ 发布管道报告**；2。
- observability/DORA旗另有用Prometheus/Grafana资产和DORA报告阶段书写。

<a id="33-живые-проверки-кластера--главный-результат-vps-voting-app"></a>

### 3.3 Live 分组检查 — 主要结果(VPS，投票- app)
`test-pipeline --run-kubernetes --kubernetes-runtime k3s --namespace vote`:
```
nodes 1/1 | pods 5/5 | deployments 5/5 | endpoints 4/4 | metrics nodes=1 pods=5
Pipeline integration checks passed.
```
该工具使用当前kubectl - 折叠式 k3s，到达API，收集的度量衡。 负载下的节点：cpu ~ 14%，内存~ 16% (大股)。

<a id="34-сценарий-деградации--диагностика-локальный-k3s-podinfo"></a>

### 3.4 降解情景+诊断(当地k3s，podinfo)
运行 Pods，但服务没有现成的 服务端点：
```
pods 4/4 | deployments 1/1 | endpoints 0/1
degraded: service/podinfo has no ready endpoints
```
工具在警告事件中输出根因：frannel `subnet.env`，错误readiness/liveness执行样本(`context canceled`)，HPA没有收到度量衡。 这直接证明了现场检查的价值：工具抓住失败并显示原因。

<a id="4-находки-и-честные-ограничения"></a>

## 4. 调查结果和诚实的限制
- **本地的podinfo由于环境的原因，而不是工具，不能进入绿色。**Exec podinfo样本被笔记本电脑上的容器(`context canceled`)取消，因此这些吊舱不会掉入EndpointSlice(当Running-pods - 确认时是空的：遗留的端点和EndpointSlice都是空的)。 VPS没有这样的问题。
- **Frannel `subnet.env` (英语)。**在重启/睡眠机 → 临时`FailedCreatePodSandBox` 后瞬间丢失；用`sudo systemctl restart k3s`处理。
- **k3s + 组装 Docker**通过设计需要经过注册资格认证的`--image`：在非minikube集群上，图像必须放置在集群可访问的注册中。
- 对于保证绿色的**当地**截图，一个没有Exec样本(例如`nginx`)的应用程序就足够了。

<a id="5-цифры-для-отчёта-рабочий-k3s-vps"></a>

## 5. 报告的数字(工作单位k3s，VPS)
- 节点`Ready`，Kubernetes **v1.35.5+k3s1**。
- 健康堆栈：**座舱5/5，部署5/5，端点4/4 →通过。**。
- 降解(局部)：**结束点0/1**，根因揭示的仪器。
- 负载下的节点资源：cpu~14%，内存~16%。

<a id="6-воспроизводимость"></a>

## 6. 可复制性
- `scripts/k3s-test-server-setup.sh` – 提升k3s + 工具组装 + 部署投票-应用 + 基本直播检查。
- `scripts/k3s-demo-tests.sh` – 完整运行于1 – 8 路段(自动测试，分析，生成，静态检查，集群状态，活化，恢复力+烟雾，kubescape/kube-bench)。
- 显示 piplins 的精确命令 - 参见下面的 / 报告中的章节。
