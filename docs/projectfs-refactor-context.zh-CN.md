# 共享项目 - FS 助手重构上下文

<details>
<summary>其他语言</summary>

[Русский](projectfs-refactor-context.ru.md) · [English](projectfs-refactor-context.md) · **简体中文**

</details>

<a id="shared-project-fs-helpers-refactor-context"></a>

此文件抓取了删除当前同时生活在`internal/analyzer`和`internal/generator`的重复的只读项目检查帮助器的计划。

这与最新代码分析的"Point 1"相对应：将共享的filesystem/automation-detection帮助器提取到一个内部的叶包中。

未经特定批次用户明确批准，不得对本计划进行源码修改。 这个文件只是计划

<a id="goal"></a>

## 目标

- 给只读的帮手一个家 来调查一个项目目录
- 保持`analyzer`和`generator`行为字节相同。
- 避免将来在两本之间漂移。

<a id="hard-constraints-from-agentsmd--do-not-violate"></a>

## (来自AGENTS.md——不违反)

- `internal/domain/AGENTS.md`：域名必须保留**行为和无依赖性**。 共享的帮助者MUST NOT进入`internal/domain`。
- `internal/AGENTS.md`："避免依赖周期" 新包必须是**叶子**包：它可能只导入标准库，从不导入`analyzer`，`generator`，`cli`，或`integration`。 遵循现有的`internal/k8sruntime`先例(一个小的共享叶包，常数停留在`domain`)。
- `internal/AGENTS.md`："保持帮助者名称混凝土，因为分析器和生成器包含类似的自动化-目标帮助器" – 维护者都知道这种重复。 保留导出的名称混凝土( 如 )。 `HasMakeTarget`，`DetectAutomationTool`)，不要将其折叠成模糊的通用名称。
- `internal/generator/AGENTS.md`："保留生成的输出确定性；测试时常断言字符串碎片" – 生成的Jenkinsfile绝不能改变。
- `internal/analyzer/AGENTS.md`："Treat missing or film formed file as 'n defense'；分析器不应硬性失败" – 保存错误吞咽行为(帮助者在read/parse错误上返回false/empty，从不返回panic/error)。

<a id="verified-inventory-byte-compared-between-analyzergo-and-generatorgo"></a>

## 核实的清单(与analyzer.go和generator.go的字节比较)

两个文件中的IDENTICAL——安全机械移动：

- `pathExists(projectPath, name string) bool`
- `hasNamedTarget(path, target string) bool`
- `hasMakeTarget(projectPath, target string) bool`
- `hasTaskfileTask(projectPath, target string) bool`
- `hasJustTarget(projectPath, target string) bool`
- `hasPackageScript(projectPath, script string) bool`
- `detectAutomationTool(projectPath, target string) string`
- `hasKustomize(projectPath string) bool`

DIVERGENT——同样有效的行为，不同的执行。 需要审慎地选择哪些执行能够持续(见下文)。 Do NOT 假设它们完全相同：

- `getPackageScripts(projectPath string) map[string]string`
- `hasHelmChart(projectPath string) bool`

<a id="divergence-details-the-easy-to-break-part"></a>

## 差异细节(容易破解的部分)

<a id="getpackagescripts"></a>

### `getPackageScripts`

- 分析器版本：通过分析器只读 `readPackageJSON()` 返回 `interface{}`，然后键入。
- 生成器版本：自成一体的——`os.ReadFile(package.json)` + `json.Unmarshal`直接。
- 两者都返回脚本名称的地图 ~ 非空命令字符串。
- 决定：共享包应当使用**自定义生成器的安装**(不依赖分析器的`readPackageJSON`)。
- 注：`readPackageJSON`停留在`analyzer`中——它也用于语言检测(analyzer.go：34)和`hasJavaScriptWorkspaces`(analyzer.go：423)，所以不移动。

<a id="hashelmchart"></a>

### `hasHelmChart`

- 分析器版本：探测器为`Chart.yaml`，`chart/Chart.yaml`，`helm/Chart.yaml`，然后是`globExists(projectPath, "charts/*/Chart.yaml")`。
- 生成器版本：探测器为`Chart.yaml`，`helm/Chart.yaml`，`chart/Chart.yaml`，然后是`filepath.Glob(.../charts/*/Chart.yaml)`。
- 相同的有效位置集；只有探针顺序和光滑帮助器不同。
- 决定：共享版本应直接调用`filepath.Glob`(自装)，匹配生成器的实现，因为`globExists`是分析器唯一的。
- 注：`globExists`留在`analyzer`——用于C/C #/Java检测(analyzer.go：183，187，590)，发电机不需要。

<a id="functions-that-must-not-move-stay-package-local"></a>

## 必须移动 NOT 函数( 停留套件- 本地)

- 分析器-仅限：`globExists`，`readPackageJSON`，`hasJavaScriptWorkspaces`，`hasMultipleServiceDirectories`，`hasAutomationTarget`，`read*`显示阅读器，以及`detect*Framework`帮助器。
- 仅限生成器：`getAutomationCommand`(包装`detectAutomationTool`，并将其一个工具映射到其混凝土运行指令上——生成器的关心，保存在生成器中)。

<a id="call-sites-to-update-every-reference-must-switch-to-the-new-package"></a>

## 调用站点更新( 每个引用必须切换到新软件包)

消费者为ONLY `analyzer`和`generator`(确认：`cli`和`integration`不使用任何这些助手)。

- `pathExists`：分析器~22呼叫站点，生成器~13呼叫站点。
- `hasNamedTarget`：分析器3，生成器3(称为通过make/task/just帮助器)。
- `hasMakeTarget`：分析器1，生成器2。
- `hasTaskfileTask`：分析器1，生成器1。
- `hasJustTarget`：分析器1，生成器1。
- `hasPackageScript`：分析器2，生成器2。
- `detectAutomationTool`：分析器1(`hasAutomationTarget`)，生成器1(`getAutomationCommand`)。
- `getPackageScripts`：分析器1(`hasPackageScript`)，生成器1。
- `hasHelmChart`：分析器1(`detectDeployment`)，生成器1(`validateExplicitDeploymentStrategy`)。
- `hasKustomize`：分析器1(`detectDeployment`)，生成器1(`validateExplicitDeploymentStrategy`)。

<a id="package-decided"></a>

## 套件( 决定)

- 名称：`internal/projectfs`(只读项目filesystem/automation探测器)。 选择最安全的选择：Go `fs`- 后继公约(参见第12条) `io/fs`，`testing/fstest`)，范围精确到只读检查，并且保持此 doc + 其文件名在内部的一致性( 没有重命名风险)。 被拒绝的替代品：`projectscan`(包含活动目录行走，这些帮助者大多不这样做)和`detectfs`(包含检测逻辑，它停留在`analyzer`)。
- 出口(具体名称，按AGENTS.md指导)：`PathExists`，`HasNamedTarget`，`HasMakeTarget`，`HasTaskfileTask`，`HasJustTarget`，`HasPackageScript`，`DetectAutomationTool`，`GetPackageScripts`，`HasHelmChart`，`HasKustomize`。
- 导入：仅限标准库。

<a id="staged-plan"></a>

## 分阶段Plan

<a id="stage-1-move-the-dependency-free-identical-helpers-mechanical-lowest-risk"></a>

### 阶段 1：移动无依赖的相同助手( 机械，最低风险)

范围校正(执行期间发现)：在8字节-同义助推器中，两个(`hasPackageScript`，`detectAutomationTool`)在转动上依赖于DIVERGENT的`getPackageScripts`(Stage 2)，所以它们尚不能干净移动。 阶段 1 因此，移动 6 两者相同的助手 AND 没有任何阶段 -2 依赖性：`PathExists`，`HasNamedTarget`，`HasMakeTarget`，`HasTaskfileTask`，`HasJustTarget`，`HasKustomize`。

- 使用 6 帮助创建 `internal/projectfs`，导出。
- 将分析器 + 生成器复制件替换为调用`projectfs.*`。
- 删除当前未使用的本地副本。
- 增加`internal/projectfs/projectfs_test.go`，以临时底盘覆盖每个助手。

现况：完成。

- 用6导出帮助器(Stdlib-只叶包)创建的`internal/projectfs/projectfs.go`加`projectfs_test.go`。
- `analyzer.go`和`generator.go`现在呼叫`projectfs.*`(29和17站点)，他们的本地版本的6助手被删除。
- 净变化：48插入 / 190 在整个两个文件中删除。
- 验证绿色：`go build ./...`型，`go vet ./...`型，`go test ./...`型，`gofmt -l .`型。 发电机字符串断裂测试仍然通过(输出不变)。

<a id="stage-2-reconcile-the-divergent--dependent-helpers-deliberate"></a>

### 阶段 2：Reconcile 差异的+依赖性帮助者(精心设计)

- 使用自定义的文件读执行移动`GetPackageScripts`(生成器变体；分析器的`readPackageJSON`路由在此投放)。
- 使用直接的`filepath.Glob`执行移动`HasHelmChart`。
- 移动`HasPackageScript`和`DetectAutomationTool`(从阶段1中推迟，因为它们依赖于`getPackageScripts`)。
- 更新分析器+生成器呼叫站点；删除本地副本。
- 保持`readPackageJSON`和`globExists`在分析器中。

现况：完成。

- `internal/projectfs`现在出口所有10助手； `GetPackageScripts`使用自成一体的`os.ReadFile`+`json.Unmarshal`变体，`HasHelmChart`使用直接的`filepath.Glob`变体。
- 分析器和生成器本地复制的`getPackageScripts`，`hasPackageScript`，`detectAutomationTool`，和`hasHelmChart`被删除；呼叫站点现在使用`projectfs.*`。 `hasAutomationTarget` 留在分析器中； `getAutomationCommand`留在生成器中；两者都呼叫`projectfs.DetectAutomationTool`。
- 现在未使用的`encoding/json`导入从`generator.go`中移除。
- `readPackageJSON`和`globExists`仍按原计划为分析器本地化。
- 4新增助手的测试附在`projectfs_test.go`之后。
- 验证绿色：`go build ./...`型，`go vet ./...`型，`go test ./...`型，`gofmt -l .`型。 组合阶段1+2减值：46插入/309删除跨analyzer.go+generator.go。

<a id="refactor-complete"></a>

## 重构完成

两个阶段都已完成。 所有重复的只读项目检查帮助者现在都住在`internal/projectfs`叶套件中，并经过自己的测试，而这个计划所选择的analyzer/generator重复被取消。

<a id="validation-must-stay-green-at-every-stage"></a>

## 验证( 必须保持绿色 )

- `go build ./...`
- `go vet ./...`
- `go test ./...`( 目前所有包都通过)
- `gofmt -l .`( 目前干净)
- 点检生成的詹金斯文件相关测试的`git diff`：生成器输出断言必须保持不变(没有行为漂移)。

<a id="baseline-captured-before-any-change"></a>

## 基线(在任何变化之前捕获)

- Go工具链：go1。26.0； `go.mod`声明`go 1.25.0`(有效，照原样离开)。
- `go build`，`go vet`，`go test ./...`，`gofmt -l .`自本计划起全部干净。
- 非试验LOC~4801，试验LOC~2746。

<a id="out-of-scope-for-this-refactor"></a>

## 超出本要素的范围

- 死码清理(`firstDeploymentName`，`appendShellCommands`，`getJenkinsScript`中无法到达的`case "deploy"`)——单独批次。
- `hasReadyCondition`匿名-结构参数清理——单独批次。
- 冗余的`time.RFC3339` - 重复版式在`dora.go`中——单独批次。

<a id="approval-rule"></a>

## 核准规则

在用户批准特定阶段之前，不得从上下文中修改代码。 只从阶段1开始。
