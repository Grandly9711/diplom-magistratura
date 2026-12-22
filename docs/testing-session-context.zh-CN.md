# 背景和历史：在石棺上进行完整的管道工具测试

<details>
<summary>其他语言</summary>

[Русский](testing-session-context.md) · [English](testing-session-context.en.md) · **简体中文**

</details>

<a id="контекст-и-история-полное-тестирование-pipeline-tool-на-petclinic"></a>

日期：2026-06-03。 该文件记录了会议就一个真正的项目测试文凭工具所做的一切工作，并记录了结果和环境的现状。 草稿(未跟踪) - 如果您愿意，请在证书文本下重写。

<a id="1-контекст"></a>

## 1. 上下文性

- **管道工具** – Go CLI(diploma)：分析项目，生成Jenkins - 管道，部署到Kubernetes，检查集群，相信DORA，增加了可观察性和安全扫描。 目录：`/home/artem/Documents/diplom-main`。
- **测试项目**：`spring-petclinic-microservices`(春云，马文，单列波，8服务；在docker-composed 11服务中)。 路径：`/home/artem/Documents/diplom-test/...`。
- **会议目的**：在实时集群上测试所有功能的工具，并为报告收集材料/屏幕截图(测试、度量、仪表板、性能、安全)。

<a id="2-история-работы-хронология"></a>

## 2. 工作历史(纪事)。

1. `internal/integration/kubernetes.go`中的**固定错误**：使用`cmd.CombinedOutput()`(stdout+stderr胶水)的`runOutput`函数。 打开 Kubernetes ≥ 1.33，`kubectl get endpoints -o json` 在 stderr 警告中写入 `Warning: v1 Endpoints is deprecated...`，它击中 JSON → `json.Unmarshal` - 端点检查失败了 修补：单独捕获stdout/stderr. 提交`1248d92`。 邻居`run`被故意留在`CombinedOutput`上(只需要成功/错误)。
2. **创建文档**：`docs/architecture.md`(Architecture + protection)，`docs/testing.md`(测试方法+bug解析)。
3. **分组**：迷你库贝重制成**4 CPU / 6 GIB**(kvm2，k8s v1.35.1)，包含`metrics-server`。 (旧的4 GB没有持有堆栈)。
4. **部署宠物**：kombose被下载到`/tmp/kompose`(在系统中没有安装)，`docker-compose.yml`被转换为`/tmp/petclinic-k8s`(管道也是如此)。
   - 降解情景：2 GB配额下的所有11 + 允许4，其余被封禁
     (诊断测试)。
   - 健康堆栈：7服务的核心(配置，发现，api-gateway，客户，兽医等)。
     访问，管理员)，图像预装到VM，配额提升到5 GB。
5. **监测**(命名空间 `monitoring`)：部署的普罗米修斯 + Grafana + kube-state-度量衡(`/tmp/monitoring.yaml` )。 Exporter DORA – `serve-dora`在主机(：9091)上，普罗米修斯通过`host.minikube.internal`进行拼接。 在Grafana - 3仪表板。
6. **负载。**：在命名空间的`loadgen`(busybox)下，`default`点击宠物服务(~440 req/s)。 应用度量衡(`/actuator/prometheus`)设置在普罗米修斯。
7. **警卫**：kube-bench(含hostPath，`/tmp/kube-bench-job.yaml`)，库贝scape(`/tmp/kubescape`，v4.0.9) 根据petclinic 宣言。

<a id="3-результаты-тестирования"></a>

## 3. 测试结果

| 测试 | 结果 |
|------|-----------|
| 单位测试(`go test ./...`) | 132测试，全部为`ok`；2。 build/vet是干净的。 |
| `analyze` 宠物 | java / 弹簧启动 / 微服务 / 测试=真 |
| 生成(basic/deploy/security) | 正确 Jenkins 文件、可观察文件、安全扫描阶段 |
| 静态检查 | 基座5/5，部署8/8 `[OK]` |
| `--check-tools` | 我发现，没有孔波斯失败了。 |
| 生活：健康的堆栈 | 舱位 7/7，部署 7/7，端点 7/7，度量衡 – `passed` |
| 生活：退化 | 部署4/11，终点4/11，75警告事件(quota) - `failed` |
| 在v1.35 上固定端点 | 0 解析错误 JSON 在两个运行中 |
| 欧雷卡 | 已注册的API-GATEWAY，CUSTOMERS/VETS/VISITS-SERVICE，ADMIN – 该应用程序是可操作的 |
| App 打开( 烟雾) | `passed 200`(~15 ms)； UI在`http://localhost:18080/`上显示 |
| 生产力 | ~440 req/s；平均耐用性0.7为1.8 ms。 JVM 堆积 48–60 MiB |
| 复原力(`--failure-tests`) | 重新启动 ~ 5.5 c，取消 ~ 5.4 c 恢复 |
| Kube-bench(CIS) (中文(简体) )。 | 56 PASS / 14 FAIL / 56 WARN |
| 库贝scape | NSA 70.00，cis- v1.10.0 78.79；2。 39 通过 / 8 失败控制 |
| DORA (`report-dora`) | 频率 1.96/天，CFR 0.40，准备时间 330 c，MTTR 1200 c |

<a id="4-ключевые-находки"></a>

## 4. 主要调查结果

- **主错误**(JSON因stderr-warning而解析)——通过现场整合测试发现，单元测试中带有模拟器的测试没有抓住它。 校正后确认为现场直播。 试验方法一章中的有力材料。
- **Java/Maven 分析器限制**：来自`pom.xml`的依赖没有被分类(`dependencies: null`)，因为这样，8服务的复杂性=`low`，马文不归为`build_tools`。 老实说，它是一个改进的方向。
- **库贝scape v4**：简称`cis`不起作用，您需要完整的`cis-v1.10.0`(通过`--kubescape-framework` 传送)。
- **库比歇斯底线** `--compliance-threshold 75`：NSA 70% ( < 75 → 组装会下降)，CIS 78.79% (通过) - 闸门真的有用。

<a id="5-созданные-файлы-и-артефакты"></a>

## 5. 创建的文件和文物

在仓库(未跟踪的草稿，除固定的誓词外)：
- `docs/architecture.md`，`docs/testing.md`，`docs/testing-session-context.md`( 此文件)
- `demo-tests.sh` - 按区域演示(`bash demo-tests.sh 1..7`)
- `TESTING-GUIDE.md` - 所有测试的全程方案

在`/tmp`中( ephemeral，在重启前)：
- `kompose` 和 `kubescape` – 工具二进制
- `petclinic-k8s/` – 来自 kompose 的宣言 `monitoring.yaml`; `kube-bench-job.yaml`
- `dora-reports/` - DORA的集会报告实例
- 报告：`kube-bench-report.txt`、`kubescape-out.txt`、`*-report.json`、仪表板`pt-gen-deploy/observability/grafana/dashboards/petclinic-performance.json`

Git：唯一的会话承诺是`1248d92`(fix `runOutput` )。 文档和脚本不通信。

<a id="6-текущее-состояние-окружения-живое"></a>

## 6. 环境现状(生活)

- midkube 6 GB/4 CPU，k8s v1.35.1，度量衡-服务器。
- 命名空间 `petclinic`：7 运行服务 `mem-cap` 5 GB配额。
- 命名空间 `monitoring`：grafana，propetheus，kube - state - 度量衡。
- 命名空间 `default`：在`loadgen`(载荷)下，Job `kube-bench`(完成)。
- 在主机上：`serve-dora`：9091；端口前方：3000(Grafana)，：9090(Prometheus)，：18080(api-gateway)。
- Grafana仪表板：`petclinic-perf`，`dfnzhchyxab5sc`(DORA/CI-CD)，`ffnzhchv6fshsf`(K8s)。

<a id="7-запуск-восстановление-очистка"></a>

## 7. 开始、恢复、清理

所有测试的全场场景都在`TESTING-GUIDE.md`中。 恢复前端口/负载：

```bash
pkill -f '[k]ubectl port-forward'
kubectl port-forward -n monitoring svc/grafana 3000:3000 --address 127.0.0.1 &
kubectl port-forward -n monitoring svc/prometheus 9090:9090 --address 127.0.0.1 &
kubectl port-forward -n petclinic svc/api-gateway 18080:8080 --address 127.0.0.1 &
/home/artem/Documents/diplom-main/pipeline-tool serve-dora --input /tmp/dora-reports --listen :9091 &
```

报告后清理：

```bash
kubectl delete namespace petclinic monitoring
kubectl delete job kube-bench -n default
kubectl delete pod loadgen -n default
pkill -f '[k]ubectl port-forward'; pkill -f 'serve-dora'
```
