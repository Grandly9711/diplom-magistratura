# K3s 运行时校正上下文

<details>
<summary>其他语言</summary>

[Русский](k3s-runtime-fix-context.ru.md) · [English](k3s-runtime-fix-context.md) · **简体中文**

</details>

<a id="k3s-runtime-fix-context"></a>

此文件在添加 `--kubernetes-runtime minikube|k3s|external` 后会捕捉到 Kubernetes 运行时支持的下一个阶段修正。

不应在未明确批准具体批次的情况下，根据上下文对Go/Bash源进行修改。

<a id="current-goal"></a>

## 目前的目标

使`k3s`支持对IoT和单板设备的部署是可靠的，而不重写程序。

意图行为：

- `minikube`仍然是默认的local/demo运行时间。
- `k3s`使用已有的`kubectl`上下文，不安装或启动主机服务。
- `external`对于任何非minikube集群都使用现有的`kubectl`上下文。
- 为`k3s`生成的Jenkinsfile不应包含`minikube docker-env`。
- `k3s`的图像投送必须足够明确，使产生的管道不会因意外`docker push myapp:latest`而失败。

<a id="current-implementation-summary"></a>

## 当前执行情况摘要

迄今增加：

- `domain.KubernetesOptions.Runtime`
- `domain.KubernetesReport.Runtime`
- `domain.Config.Deployment.KubernetesRuntime`
- `internal/domain/kubernetes.go` 运行时常数
- CLI 旗号 `--kubernetes-runtime`
- 脚本旗帜 `--kubernetes-runtime`
- `minikube` vs `k3s` / `external` 生成分支
- `minikube` 启动的集成分支对当前 `kubectl` 上下文

<a id="problems-found-during-review"></a>

## 审查期间发现的问题

<a id="1-cli-default-blocks-kubernetes_runtime"></a>

### 1. CLI 默认块 `KUBERNETES_RUNTIME`

文件：

- `internal/cli/run.go`

当前代码：

- `--kubernetes-runtime`以默认值`minikube`注册。
- `buildGeneratorConfig` 和 `buildIntegrationOptions` 总是将该值传递到域名 config/options.

风险：

- `KUBERNETES_RUNTIME=k3s pipeline-tool ...`仍然表现为`minikube`，除非用户也通过`--kubernetes-runtime k3s`。

计划修补：

- 将 CLI 旗默认从 `minikube` 改为空字符串。
- 保留帮助文本，表示有效默认值为`minikube`。
- 让运行时分辨率跟随：明确的旗帜 - > `KUBERNETES_RUNTIME` env - > `minikube`。

add/update 测试：

- CLI 旗默认为空运行时间。
- `KUBERNETES_RUNTIME=k3s`在省略国旗时会影响generated/integration的行为。

<a id="2-runtime-validation-duplicates-string-literals"></a>

### 2. 运行时验证重复字符串字元

文件数：

- `internal/cli/run.go`
- `internal/generator/generator.go`
- `scripts/check-pipeline-on-project.sh`

当前代码：

- 运行时值通过重复的字符串字元验证。

风险：

- 以后添加另一个运行时间，如 `microk8s`，可以更新一个地方，并错过另一个地方。

计划修补：

- 在Go验证中使用`domain.KubernetesRuntimeMinikube`，`domain.KubernetesRuntimeK3s`，以及`domain.KubernetesRuntimeExternal`。
- 保留巴什脚本作为现在的明晰字符串，但将验证块紧贴命令建设。

add/update 测试：

- 不支持的运行时间在 CLI 和生成器中仍然失败。
- 现有的运行时间测试继续通过。

<a id="3-k3s-image-push-is-too-optimistic"></a>

### 3. K3s 图像推力太乐观了

文件：

- `internal/generator/generator.go`

当前代码：

- 对于`k3s` / `external`，生成的Docker命令为：
  - `docker build -t <image>:latest .`
  - 除非`KUBERNETES_IMAGE_PUSH=false`，否则`docker push <image>:latest`

风险：

- 如果没有通过`--image`，默认图像为`myapp`。
- `docker push myapp:latest`通常是无效的或无意的。
- 即使Kubernetes运行时支持本身在起作用，生成的管道也可能失败。

计划修补：

- 对于带有Docker构建命令的`k3s` / `external`，需要一个看起来符合注册条件的清晰图像。
- 保守检查：
  - 允许第一个路径段包含`.`或`:`的图像，如`registry.local/app`，`localhost:5000/app`，`10.0.0.5:5000/app`；3。
  - 可选择允许像 `org/app` 这样的 明确 Docker 枢纽 命名空间 图像，但更喜欢 IoT/k3s. 的注册资格
- 如果图像缺失或过于模糊，返回一代错误解释`k3s`需要一个注册可访问的图像或`KUBERNETES_IMAGE_PUSH=false`加手动图像可用性。

add/update 测试：

- `GeneratePipeline`在没有注册合格图像的情况下拒绝`--kubernetes-runtime k3s --deploy --deploy-strategy docker`。
- `GeneratePipeline`接受`registry.local/demo/app`。
- 现有的迷你库贝默认图像行为保持不变。

Open 设计选择：

- 现在是支持一流的`--image-delivery registry|skip-push|ctr-import`选项，还是推迟它。
- 建议这批：推迟，保持重点突出的validation/error.

<a id="4-required-tool-metadata-can-over-require-docker"></a>

### 4. 所需工具 元数据 可以过度要求 Docker

文件：

- `internal/generator/generator.go`

当前代码：

- 对于`k3s`/`external`，非`docker-compose`的Kubernetes策略通常会在`RequiredTools`中加入`docker`。
- 实际的 Docker 构建命令只有在 Docker 文件出现时才会生成。

风险：

- `--check-tools`在不构建图像的Helm/Kustomize部署上可能失败。

计划修补：

- 添加`requiresDockerBuild(info, config)`或再利用Dockerfile/structure检查。
- 只有当生成的命令包括Docker build/push.时，才会将`docker`添加到所需的工具中。
- 保留迷你库贝靴夹所需的`docker`，因为目前的迷你库贝默认驱动程序是Docker。

add/update 测试：

- `k3s`上没有Dockerfile的Helm图需要`kubectl`和`helm`，而不是`docker`。
- Docker在`k3s`上的策略需要`kubectl`和`docker`。
- Minikube Kubernetes的部署仍然需要`minikube`，`kubectl`，和`docker`。

<a id="5-runtime-resolution-is-duplicated"></a>

### 5. 运行时间解析被复制

文件数：

- `internal/generator/generator.go`
- `internal/integration/integration.go`

当前代码：

- 两个软件包都包含一个本地的`kubernetesRuntime`帮助器。

风险：

- 倒行逆施可以漂移。
- 重复名称在本地是好的，但逻辑应该保持不变。

计划修补：

- 不要将行为添加到`internal/domain`中，因为`internal/domain/AGENTS.md`说包应该保持行为自由。
- 替换为小的 `internal/k8sruntime` 帮助包。
- 在`domain`中保持运行时间常数。
- `generator`，`integration`，和`cli`使用相同的帮助进行支持检查和运行时间解析。

add/update 测试：

- 辅助包测试，用于支持，空的，嵌入的，以及未知的运行时间正常化。
- Generator/integration测试继续验证行为，而不是重复正常化的内部。

<a id="proposed-staged-fix-plan"></a>

## Proposed 分阶段修复 Plan

<a id="stage-1-runtime-fallback-and-constants"></a>

### 阶段 1：运行时间倒计时和常数

更改：

- CLI 旗的默认变为空字符串。
- Go验证使用域运行时常数。
- 保留有效默认为`minikube`。

状态：

- 说定了
- `--kubernetes-runtime` 现在默认为CLI 解析中的空值。
- 运行时分辨率现在可以使用明显的旗帜 - > `KUBERNETES_RUNTIME` - > `minikube`。
- CLI运行时验证现在使用`internal/domain/kubernetes.go`的Go常数。
- 测试覆盖空的CLI默认和env所选择的`k3s` Jenkins生成。

验证：

- `go test ./internal/cli ./internal/generator ./internal/integration`
- `go test ./...`

<a id="stage-2-k3s-image-validation"></a>

### 阶段 2：K3s 图像验证

更改：

- 添加验证，所以`k3s` / `external` Docker构建部署需要注册合格图像名称。
- 保持小库贝的行为不变。

状态：

- 说定了
- `GeneratePipeline`现在在写入詹金斯文件前验证图像传送。
- 验证只有在启用部署时才有效，运行时间为`k3s` / `external`，生成的部署命令将构建一个Docker图像。
- 当第一个图像路径段包含`.`或`:`时，例如`registry.local/myapp`，`localhost:5000/myapp`，或`10.0.0.5:5000/myapp`时，注册合格的图像目前被确认。
- Minikube 保持已有的默认图像行为。

验证：

- 重点发电机测试
- `go test ./internal/generator`
- `go test ./...`

<a id="stage-3-required-tools-cleanup"></a>

### 阶段 3：必要工具清理

更改：

- 只有当生成的命令需要Docker时，才会在所需的工具中添加Docker，但迷你库贝靴子陷阱除外。

状态：

- 说定了
- 对于`k3s` / `external`，现在只有生成的部署命令会build/push一个图像时，`docker`才会被列入`RequiredTools`。
- Minikube仍然需要`docker`用于当前靴子夹路径。
- 测试覆盖一个没有Dockerfile的`k3s` Helm图表，因此它需要`kubectl`和`helm`，但不需要`docker`。

验证：

- 发电机所需工具测试
- 元数据 偏好测试
- `go test ./...`

<a id="stage-4-runtime-resolver-dedup"></a>

### 阶段 4：运行时解析器解析

更改：

- 将共享运行时间正常化到 `internal/k8sruntime`。
- 实用时删除本地重复的切换逻辑。

状态：

- 说定了
- 加入`internal/k8sruntime.Resolve`，`IsSupported`，和`SupportedDescription`。
- CLI运行时验证现在使用`internal/k8sruntime`。
- 发电机运行时间验证和env/default分辨率现在使用`internal/k8sruntime`。
- 集成运行时间env/default分辨率现在使用`internal/k8sruntime`。
- `domain`仍为constants/DTO-only.型。

验证：

- `internal/k8sruntime`测试
- `go test ./...`

<a id="recommended-first-batch"></a>

## 建议的第一批

只从阶段1开始。

原因：

- 它用 `KUBERNETES_RUNTIME` 修正一个真正的行为错误。
- 这是小的。
- 它尚未更改生成的 Jenkins 命令。
- 这使得后期更容易解释。

<a id="follow-up-materials"></a>

## 后续材料

状态：

- 与edge/IoT k3s工作流程一起添加了`K3S_IOT_SETUP.md`。
- 加入`Jenkinsfile.k3s.example`作为单独的k3s导向的Jenkins管道实例。
- k3s的例子使用`--kubernetes-runtime k3s`，一个注册合格的`APP_IMAGE`，活的`test-pipeline`检查，可选的工作量选择器检查，以及服务级实时快照。
- 小型Kube的例子在目的上仍然是单独的，没有改变。

<a id="review-follow-up-fixes"></a>

## 审查后续行动

状态：

- 完成立即审查并不需要显示图像重写的结果。
- `Jenkinsfile.k3s.example` 现在贝壳引号为命名空间，选择器，烟雾URL，服务值在附在贝壳命令之前。
- k3s 示例不再试图在格鲁维三单引字符串内插入`${namespace}`。
- 当`--kubernetes-runtime`是`k3s`或`external`时，`scripts/check-pipeline-on-project.sh`现在拒绝`--minikube-check`和`--start-minikube`。
- `internal/k8sruntime.ResolveStrict`现在拒绝不支持的显式或环境运行时间，而不是默默地回归到迷你库贝。
- CLI，生成器，集成流现在在运行工作前使用严格的运行时间验证。
- `K3S_IOT_SETUP.md`现在警告说，现有的运单必须参考经过`--image`的同一图像。
- `--image-injection workloads`现在可以使用`kubectl set image`进行部署后图像注射，用于部署、状态集和守护进程。
- `Jenkinsfile.k3s.example`和`K3S_IOT_SETUP.md`现在显示为k3s流量的`--image-injection workloads`。

其余后续行动：

- 必要时加入更具针对性的图像注射模式，如Helm值，Kustomize图像变压器编辑，或选择对象范围的工作量更新。
