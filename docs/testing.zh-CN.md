# 管道工具测试

<details>
<summary>其他语言</summary>

[Русский](testing.md) · [English](testing.en.md) · **简体中文**

</details>

<a id="тестирование-pipeline-tool"></a>

关于程序如何测试的工作说明，以及现场运行时发现的缺陷。 在文凭的章节下用你自己的话写——这里有原始材料和事实。

<a id="1-уровни-тестирования"></a>

## 1. 测试水平

1. **模块包测试。** 包含有`analyzer`，`generator`，`projectfs`，`dora`，`k8sruntime`，`cli`，`integration`。 总13测试文件，132测试功能，~3200线测试~4900线代码。

2. **发电机测试确定性和兼容性。** 詹金斯文件的文本被比作字符串。 检查的是，没有新的旗帜(安全扫描等)，输出不会改变 – 向后兼容。

3. **`integration`包的集成测试没有集群。** 集群状态的快照的集合是作为收集器函数进行的，静态的JSON - 测试夹具在测试中被替换。 因此解析kubectl - 输出的逻辑会被选中，而不需要真实的Kubernetes。

4. **现场直播在迷你库布上进行。**真实测试：构建，生成，`test-pipeline --run-kubernetes-checks`对工作集群。 正是这一水平发现一个缺陷，模块测试没有看到。

<a id="2-найденный-дефект-разбор-json-ломался-из-за-warning-в-stderr"></a>

## 2. 发现缺陷：JSON 解析因警告在 stderr 中中断

<a id="симптом"></a>

### 脉沉。
在一个健康的集群上，Kubernetes服务端点检查下降。 在快照中是：`endpoints: unable to parse kubectl JSON`。 因此节目认为组团虽然很好，但还是被打破了。

<a id="причина"></a>

### 原因
`runOutput`函数(在`internal/integration/kubernetes.go`中)通过`cmd.CombinedOutput()`运行kubectl，它粘合了stdout和stderr。 在Kubernetes1.33+上，`kubectl get endpoints -o json`团队在**标准**上写下警告：

```
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
```

涂抹后，这条线路为**首个**，在`{`之前。 JSON变为无效，`json.Unmarshal`坠落，端点测试给出了假故障。

<a id="почему-модульные-тесты-не-поймали"></a>

### 为什么模式测试还没有被发现
在测试中，队伍湿和测试夹具返回一个纯的JSON而无需刻度。 新版集群上真正的kubectl用stderr写出警告 - 这不是在模拟数据中。 缺陷仅表现在所期望版本的活集。

<a id="исправление"></a>

### 更正
`runOutput` 现在分割线程：parsite stdout，Stderr 仅用于错误文本。

```go
var stdout, stderr bytes.Buffer
cmd.Stdout = &stdout
cmd.Stderr = &stderr
if err := cmd.Run(); err != nil {
    message := strings.TrimSpace(stderr.String())
    if message == "" {
        message = strings.TrimSpace(stdout.String())
    }
    return nil, fmt.Errorf("%s %s failed: %w: %s", name, strings.Join(args, " "), err, message)
}
return stdout.Bytes(), nil
```

邻接`run`被故意留在`CombinedOutput`上：它的输出不解析，你只需要成功/错误和错误文本，那里的标点文字只是有用的。 也就是说，这一职能在重要之处得到纠正。

<a id="проверка-исправления-живой-кластер-kubernetes-v1351"></a>

### 校正检查(生活类群，Kubernetes v1.35.1)

问题的根源在集群上是显而易见的——警告在标尺中进行，粘合后，它就站在JSON之前：

```
# старый путь (CombinedOutput, stderr+stdout):
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
{
    "apiVersion": "v1",

# после фикса (только stdout):
{
    "apiVersion": "v1",
    "items": [
```

固定后运行程序本身与活的集群对齐：

```
[OK] Kubernetes API - kubectl can reach the Kubernetes API
[OK] Kubernetes nodes ready - Ready nodes: 1/1
[OK] Kubernetes pods ready - Ready pods: 7/7, restarts: 9
[OK] Kubernetes deployments available - Available deployments: 1/1
[OK] Kubernetes service endpoints - Services with endpoints: 1/1
Pipeline integration checks passed.
```

端点检查曾经与JSON解析错误相撞，目前正在进行中。 模块测试(132功能)为绿色，`go build`和`go vet`为清洁。

<a id="вывод-для-методики"></a>

### 关于方法的结论
带有完美I/O的混音可以隐藏环境依赖行为(stder，API警告)。 现场整合测试抓住了 哪些模块化测试 本质上是无法抓住的。 这是多层次测试的好论据。

<a id="3-как-воспроизвести"></a>

## 3. 如何繁殖

```bash
go build ./...
go vet ./...
go test ./... -count=1

# живой прогон против текущего kubectl-контекста
./pipeline-tool test-pipeline . --run-kubernetes-checks --namespace kube-system
```

<a id="4-живой-тест-на-реальном-проекте-spring-petclinic-microservices"></a>

## 4. 真实项目现场测试(春-春-微服务)

该工具运行于第三方项目`spring-petclinic-microservices`上(春云，马文，来自8服务的单列波；与zipkin/grafana/prometheus一同运行的`docker-compose.yml` 11服务)。 该集群为迷你库贝，Kubernetes v1.35.1。

<a id="41-проверка-функций-инструмента"></a>

### 4.1. 核实工具功能

| 函数 | 结果 |
|---------|-----------|
| `analyze` | Java，弹簧- 启动框架，后端类型，微服务+ 嵌合结构，测试= true |
| `generate`基线 | Build/Test 级，带`mvn package`和`mvn test` |
| `generate`部署+可观察性+DORA | 确保集群/部署(`kompose convert` - > `kubectl apply` - > kube-hunter)/基准/发布报告； JSON - Grafana 仪表板有效 |
| `generate` + 安全 | 安全扫描：kube-bench(`--benchmark cis-1.9`)和kubescape(`framework nsa,cis --compliance-threshold 75`) |
| `test-pipeline` 静态 | 基数5/5，部署8/8 OK检查 |
| `test-pipeline --check-tools` | 发现系统中没有 kombose，并正确给出失败 |

对Java/Maven的分析器限制(fixed toal)：来自`pom.xml`的依赖性不被理解(`dependencies: null`)，因此，8服务的复杂性被定义为`low`，而马文并不属于`build_tools`。

<a id="42-два-живых-сценария"></a>

### 4.2. 两种情景

部署方式与产生管道的方式相同：`kompose convert` - > `kubectl apply`。 命名空间将`ResourceQuota`挂在记忆中作为节点保险。

**情景A是退化。**在2 GB配额下的所有11服务都适用。 配额允许4(配置，发现，管理，api-gateway)，其余的7拒绝(`exceeded quota` )。 仪器显示：

```
nodes 1/1 | pods 4/4 ready | deployments 4/11 | endpoints 4/11
events: 75 warning (первопричина — exceeded quota: mem-cap)
итог: checks failed
```

即他区分健康舱(4/4)与无法到达的部署和服务，没有终点，并通过事件输出根因。

**设想B是一个健康的堆。**迷你库贝在4 CPU / 6 GB上以公制服务器重现，提升了7服务(配置，发现，api-gateway，客户，兽医，访问，管理员)的工作核心。 所有`Running 1/1`，0重启；服务在Eureka(`API-GATEWAY`，`CUSTOMERS-SERVICE`，`VETS-SERVICE`，`VISITS-SERVICE`，`ADMIN-SERVER`)相互注册。 仪器显示：

```
nodes 1/1 | pods 7/7 | deployments 7/7 | endpoints 7/7
metrics: nodes=1 pods=7
итог: checks passed
```

由于环境原因，所有11服务无法同时提升，而非工具：作曲中的grafana/prometheus是`build:` - 图像(不在注册中，你需要装配)，genai服务需要`OPENAI_API_KEY`，而11 JVM上的主机内存是不够的。

<a id="43-выводы"></a>

### 4.3. 结论

- 该工具正确地区分了同一项目的退化和健康。
- 从2区段(stdout/stderr分区)的固定保存在真实负载下：在v1.35集群上的两个运行中，解析JSON端点时都出现零错误。
- 发现分析器对Java/Maven的限制，诚实地记录为修改方向，而不是作为特性发布。
