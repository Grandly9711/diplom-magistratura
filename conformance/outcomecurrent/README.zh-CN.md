# 撤销后的当前信任

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

消费方验证撤销发布并保存已接受的检查点。随后查询时，在评估时刻核对证据年龄与密钥状态。

**如何解读结果**

重启后核对已保存的版本与决定。防止旧文件恢复造成回滚需要独立保存的下限。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [service.go · InspectCheckpoint](../../internal/aprime/application/outcomecurrent/service.go#L27)

检查或样例 · [check.py · main](check.py#L128)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -buildvcs=false -count=1 -run '^TestCurrent' ./conformance/observationmatch
```

<a id="record"></a>

<a id="persistent-public-consumer-checkpoint"></a>

## 持久性公共消费者检查点

此切片采用已签名的拒绝出版物，并阻止正常的 restart/old 调用程序配置丢弃已经接受的 撤销。 它只使用公共文件，可写检查点和处理墙钟。 没有 DB/KMS/Kubernetes 证书，root 私钥 或网络获取。

`aprime-trust-state-adopt <config.json> <purpose> <publication.json>`明确选择`outcome_attestation`或`observation_witness`。 Root/scope/key/bundle来自独立的注册。 该出版物未署名的State/Anchor/Source从不选择信任。 只有一个新实际签名的拒绝可以推进一个流；活动refresh/restoration和new-key/root 注册是单独的协议。 同样的修订需要同样的准确信封； epoch/revision不能减少，撤销也不能削弱为疑似。 过期后已知的拒绝重播确认耐久性，保留已签名的SAME IssuedAt/NotAfter/envelope. 它从未恢复活动信任。 成功退出0仅供行政通过。

`aprime-outcome-verify-current <config.json> <expected.json> <envelope.json>`在检查点锁下使用壁时标本，实际使用root/outcome/Witness加密和现有的完全独立CI/subject/target/proof验证。 它坚持sequence/time，并在产出前再次确认准确的准备头。 耐久的I/O.有效缺位后再次检查时间，给予包含`Outcome.CISuccess=false`的JSON，`Outcome.AsOf`，`Outcome.ValidUntil`，加`Checkpoint`，出口为**3**。 出错 1 带有空 stdout；使用 2 退出。 没有支持的验证输入给CI成功退出0。 这是记录的time/checkpoint的知识，而不是全球最新信托或Kubernetes的断言。

<a id="provisioning-and-restore-boundary"></a>

### 提供和恢复边界

运营商首先提供两个独立的根，原始的签名活动状态和authority/Witness捆绑在候选数据之外。 使用严格的 `bootstrap/outcomecurrent.Config` 方案：

- `CheckpointDirectory`，`Floor`，准确的`Scope`，独立的最高快照年龄(1.30000 ms)和证据年龄政策；4。
- `Outcome`：`AuthorityFile`，`BaselineFile`，`RootPublicKey`路径，独立的`Authority`和`State`锚地；3。
- `Witness`：`TrustFile`，`TrustDigest`，`BaselineFile`，`RootPublicKey`路径，独立`State`主播。

有**无 AsOf 字段**或credential/endpoint的发现。 未知的字段，aliases/nulls 和内置的公根字节拒绝。 明确的历史`aprime-outcome-verify`指令保留其单独的点时合同。

预设一个可信任的0700目录，包含0600常规的`lock`和`head.json`，由进程UID拥有，没有叶symlinks/hard链接。 v1头有球场`Version="aprime-consumer-checkpoint/v1"`，UUID `CheckpointID`，UUID `EnrollmentID`，正数`Sequence`，UTC `CheckedAt`，标准基数64 `OutcomeEnvelope` / `WitnessEnvelope`。 初始信封是独立固定的活性基线。 Missing/corrupt状态从不初始化或自行修复。 初始供给，路径祖先，文件系统和所有者都是信任的；只有Linux是合格的。

`Floor`包含相同的checkpoint/enrollmentID，最小`Sequence`和精确的规范`Digest`在该序列中。 使用`trustcheckpointfile.Codec.HeadDigest`：Go v1 键入结构的JSON 与CheckedAt 正常化为UTC，而非JCS 或原始格式化文件散列。 实际供给的例子在`check.py`中。

Retain 一个返回的接收 `Floor` 或独立于 检查点 目录的验证 `Checkpoint.Floor`，然后将其放入可信任的靴子圈，用于以后的引用。 低于最低值的恢复头部或等序不同的摘要拒绝。 每一次确认的评估都会推进本地序列；这个计数器与已签名的快照修订和域时段是分开的。 旧的靴子底部仍然下限，无法清除当前目录中的否定。

恢复 BOTH 目录及其外部层无法被本地文件检测到。 在旧楼层上方恢复无影修订也不属于保障范围。 直播剖面明确显示双恢复的边界，而原有的活跃快照仍然新鲜。 将地板保留在不同的回滚域中；这个切片提供回执，而不是remote/TPM单调服务。 新的enrollment/root旋转，外部的地板分布和反复刷新都需要自己的协议。 根持有者妥协不在这种保护范围之内。

<a id="persistence-and-failures"></a>

### 持久性和失败

实际 `flock` 通过加密和 fsync/rename/directory-fsync. 序列化进程 准备的下一个头必须匹配商店回复的 摘要。 在陈旧的答复、不确定性、落后的时钟或持久性期间的过期后，不发布结果。 由于输出或后来的核查失败，已经存在的否认从未被撤销。 接收独立于结果有效性和伴生状态新鲜度；加密无效存储的检查点数据拒绝隐含修复。

所签名的状态窗口通过重播或检查点 CheckedAt来维持不变。 每次使用都实际认证存储的信封；缓存的旗帜不是加密保证。 已知的过期拒绝申请仍被拒绝，而未知的过期候选人则不能被采纳。 超过保存的高水印的时钟完整性是一个假设。

<a id="qualification"></a>

### 资格

```sh
go test -buildvcs=false -count=1 -run '^TestCurrent' ./conformance/observationmatch
python3 -I -B conformance/outcomecurrent/mutate.py --output <new-directory>
python3 -I -B conformance/outcomecurrent/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

单元测试实际的root/Witness/ECDSA签名和真实文件适配器的再利用。 Clock/reply-loss包装纸是标签型号。 自评的滞答回归在修正前具有实际的语义RED，后有GREEN。 十种可支配规则控制需要命名语义故障，基准PASS并恢复PASS。

拥有的Docker剖面图产生一个实际的PG/kind/OpenBao结果，驱动实际的SecurityOperator事件和现有的特定目的出版商流程，然后以`--network none` 运行只公有的当前消费者。 它测试实际的流程重启，OS群介于两个消费流程之间，SIGKILL **在确认文件后+指令 fsync**，独立保留恢复地板，严格配置，实际30-second过期，已知过期的拒绝重播，以及一个编译的CLI退出政策变异。 生产者服务在最后消费者检查前停止。 源操作员呼叫是拥有的 psql LOGIN 测试夹具；外部操作员身份发放不合格。 复制=0，无工作量Pods：图像execution/rollout不合格。

没有索赔涉及重命名或Fsync期间的crash/power损失、实际注入磁盘故障、网络分配、当前未见的撤销、主机钟折中或whole-state/floor 回滚。 general/independent审计仍被推迟。
