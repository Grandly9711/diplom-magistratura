# NeGNU SHUE终端查看器

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../README.zh-CN.md) · [模块目录](../docs/wiki/modules.zh-CN.md)

操作者选择一条 JSONL 事件。界面显示来源、类别及原始信任、传输或 Retain 字段。未提供输入时会打开演示。

用 `--input 路径` 选择来源。文件支持单个 JSON 对象或 JSONL。若从标准输入读取，请使用 `--input -`，每行提供一个对象。上下键选择事件，Tab 切换分类，D 翻阅字段，End 跟随最新记录。用 `--plain` 可与原始日志核对。

**如何解读结果**

演示标记表示合成数据。应将卡片与原始日志核对，区分历史验证与当前信任结论。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 记录来源 | 每条日志包含生产方填写的字段。诊断时应区分客户端、服务器及合成样例。 |
| 结果卡片 | 卡片用于定位原始记录。状态与时间应依产生该结果的命令契约解读。 |

实现 · [命令入口](../scripts/negnu.py) · [aprime_tui.py · main](aprime_tui.py#L953)

[术语定义](../docs/wiki/entities.zh-CN.md#viewer) · [流程](../docs/wiki/workflows.zh-CN.md#commands)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B scripts/negnu.py --help
```

<a id="record"></a>

<a id="a--консоль-проверок"></a>

## NeGNU SHUE检查控制台

终端日志收到NeGNU SHUE信任检查，测试环境 SOCKS/TLS本地事件和SecureWorkload Retain决定的结果。 在左栏中，您可以选择一个记录，在右栏 - 参见原始报表的观察和字段。 在狭小的窗口中，所选条目的卡片仍然保留。

<a id="запуск"></a>

### 运行

对于全屏模式，需要使用UTF-8的POSIX终端。 在 Linux 上以 Python 3.12 验证。 标准Python库已经足够了。 运行一个演示 从无包装的工具包目录。

```sh
python3 aprime_tui.py
```

在仓库根目录运行 `python3 -I -B scripts/negnu.py`。所有语言环境都显示 **NeGNU SHUE**。原命令 `scripts/firefly.py` 和 `scripts/aprime_tui.py` 仍然可用。

演示会依次显示六条标有“ДЕМО”的模拟记录，日志下方的进度条指示播放位置。使用 `--no-motion` 可立即显示全部六条记录。流式输入的记录随到随显，输入流关闭后等待指示器停止。

| 键盘 | 行动 |
|---|---|
| ^/ ⁇ 或K/J | 本节的上一个或下一个条目 |
| 标签，QQ / 或 1 – 4 | 更改"万物"，"运输"，"信任"，"Retain"部分。 |
| D | 当卡片没有完整放置时，下一页的字段 |
| 结束 | 转到最后一个条目，查看新条目 |
| 空间/R | 暂停和继续/重复演示 |
| T | 下一个颜色方案 |
| L | 复说手电。 |
| Q或 Ctrl+C 键 | 以终端修复退出 |

<a id="цикада-и-цветовые-схемы"></a>

### 锡卡达和彩色方案

在控制台的顶部有一块西卡达的纹章。 当开始和改变主题时，一个闪光点会沿着它的翅膀通过1，4秒。 在带有窄窗的终端中，出现了紧凑版的标志。 L键重复了运动。 带有`--no-motion`旗或`NO_COLOR=1`模式，cicada为固定型。

| 主题 | `--theme` 值 | 屏幕背景 | 锡卡达涂料 | 灯光 |
|---|---|---|---|---|
| 森林琥珀 | `forest` | `#111B17` | `#C19B5E` | `#FFF0BD` |
| 蓝钢。 | `steel` | `#111D2A` | `#7EA9BC` | `#E8FAFF` |
| 铜印 | `copper` | `#231916` | `#CF906D` | `#FFE3B0` |
| ⁇。 | `dusk` | `#201A2C` | `#AE94C9` | `#F9E9FF` |
| 实地笔记本 | `paper` | `#EEE7D5` | `#AAB594` | `#FFF0C6` |

在第一次发布会上，选择了“森林琥珀”为主题。 为了亮亮的主题，发射`python3 aprime_tui.py --theme paper`。 它有一个卡达 在黑暗的牌匾上。

[更名前录制的配色演示](aprime-cicada-themes.gif)

<a id="свои-результаты"></a>

### 他们的结果

该套包括`transport.jsonl`，由当地卷曲和Python运行的4个病例。 相反，您可以指定您的文件。

```sh
python3 aprime_tui.py --input result.json
python3 aprime_tui.py --input transport.jsonl
python3 aprime_tui.py --plain --input result.json
```

从工程的根部可以观察本地的测试环境事件到达后。 在Bash中，`pipefail`保留了制造商在传送器状态上的误差。

```sh
set -o pipefail
python3 -I -B -u scripts/security/testdata/spki-lab/run.py | python3 -I -B scripts/negnu.py --input -
```

文件可能包含一个JSON - 格式化对象或一个对象数。 stdin流期望每行有一个对象。 全屏日志保存最新的500条目。 对于一个文件，限制16 MB适用于流线 - 1 MB。

| 来源 | 你从卡片上看到的东西 |
|---|---|
| `aprime-pod-outcome-verify` | `AsOf`的历史评估，证书的收到时间，名词和图像。 `CISuccess=true`与`CurrentTrust=false`兼容。 |
| `aprime-pod-outcome-verify --registered` | 同历史分数以及`StoredAt`和注册目标包括UID和Generation。 |
| `aprime-pod-outcome-current verify` | 检查员指定时间当前信任检查结果。 显示为`AsOf`，`ValidUntil`和`Checkpoint.CheckedAt`。 打开保存的文件不会更新此估计。 |
| 当地测试环境 `spki-lab` | 代理计算收到的TCP连接，并拆解SOCKS CONNECT。 服务器计算GET和HTTP字节。 当`client_trace`出现时，客户端阶段，连接尝试和DNSStart可见。 对于读取方证书，则显示时间线和指纹。 |
| `aprime-secureworkload-retain watch`，剖面图 终结器 v2 | 每行一个解。 卡片显示的是计划和业务的动作，阶段，识别符。 为了检查计划的关闭次数，您需要回执存储，以获取应用程序——对应用程序本身的测量。 |

所有显示的时间都给UTC。 试验取自`pass`的测试环境场。 在有别人的密钥的情况下，可以同时进行3个观察 — — 测试通过，代理接收到1个CONNECT，服务器接收到0个GET。 Curl没有客户追踪器 在旧的`transport.jsonl`中，`socks_connect`值是由常数设定的，因此控制台只显示HTTP米。 用于不可用计数器或处理码的明示`null`是输出为"没有数据"。

控制台显示来自报告的信息。 签字和全权证书由原NeGNU SHUE命令核实。 对于CI中的解决方案，使用其源完成代码和机器可读结果。 对于查看器，`0`表示读取成功，`2`表示登录错误。 如果stdout被重定向或全屏模式不可用，则自动选择文本输出。 对于单色终端，则提供`NO_COLOR=1`。
