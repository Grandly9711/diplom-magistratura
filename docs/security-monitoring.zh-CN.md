# NeGNU SHUE关于依赖性和网络声明的定期报告

<details>
<summary>其他语言</summary>

[Русский](security-monitoring.md) · [English](security-monitoring.en.md) · **简体中文**

</details>

<a id="регулярный-отчёт-a-о-зависимостях-и-сетевых-декларациях"></a>

校验是给Linux的。 在GitHub Actions中，它每天在使用Actions启用后，将工作流程添加到寄存器主分支后运行在04:17 UTC中。 手动发布。 在一次性艺人上，需要`go.mod`的Go，govulncheck的1.9.0，货物审计的0.23.0和Python配有PyYAML。 x86-64的版本和轮检和设置在寄存器中。 [工作流程](../.github/workflows/security-report.yml) · [Python的依赖性](../scripts/security/review-requirements.txt)

对于本地重复，将官方的KEV目录放入JSON文件中，指定其通往`kev`的路径，并在`tmp/`内部选择一个新的输出目录。 命令是为准备的一次性容器设计的。

```sh
python3 -I -B scripts/security/test_review_posture.py
python3 -I -B scripts/security/review_posture.py --kev "$kev" --output tmp/review-01
```

要使用保存的数据库，请传送 `--go-db DIR` 和 `--rust-db DIR`。 对于Rust，您需要一个本地的Git目录，名为RustSec。 Markdown发布总数，`report.json` - 修订，日期和指纹 KEV，目标，来源，优先级，声明和错误的变化。 扫描仪的原始报告保存在附近。 在当地变化时，修订时会显示工作树的基数承诺。 [目录 KEV](https://github.com/cisagov/kev-data) · [基数 Go](https://go.dev/doc/security/vuln/database) · [RustSec](https://rustsec.org/advisory-database/)

| 意 见 | 如何读取结果 |
|---|---|
| Go | 检查`cmd`，`internal`，`conformance`下的根模块和模块。 程序考虑到发现事件。 溪流中一个OSV参考对象是不够的。 对于每个匹配，请说明是否检测到模块、数据包导入或函数调用。 |
| Rust | 版本在`scripts` 下的Cargo.lock文件中检查。 对于目前的实验室来说，这些是测试环境依赖。 最初的JSON货物审计中也包含警告。 |
| 优先权 | 与KEV匹配以呼叫Go，或在 Cargo.lock 中依赖性获得`urgent`。 对于剩余的Rust相关挑战和固定的`patch-review`状态。 要在模块或导入级别上与KEV匹配，需要进行可实现性测试。 |
| Kubernetes | 报告从原来的`k8s/`文件中读取了Service声明，路线，网关和Pod网络参考。 一个新的潜在切入点或取消先前商定的切入点不同于基线。 商定后，通过定期审查更新基准。 [基线](../scripts/security/expected-exposure.json) |
| 交付概况 | 此外，还考虑到主机联网模式和Compose中的端口发布，以及系统套接字中的ListenStream/ListenDatagram广告。 在基线中，有6个Confose测试服务，拥有主机联网和192.0.2.44:443文件示例地址。 连接到主机的网络空间本身并不能证明服务是从外部听来的。 |
| 外部无障碍 | `external_reachability`字段的值为`unmeasured`。 确认需要部署的系统数据，包括DNS、平衡器、访问规则、云数据库和存储。 报告阅读了原始宣言。 外部覆盖和录用后的有效设置会单独检查。 |

0是指无需匹配和改变网络申报即可完成的核查。 1代码表示已经找到或更改了基线。 2代码表示数据不完整。 表演者准备的错误可见于期刊Actions。 检查的文物存放时间为30天。 这种定期检查包括Go/Rust依赖性、运算表和交货概况的网络申报。 当前Jenkins插件的图像和版本的包组组成有一个单独的校验周期。
