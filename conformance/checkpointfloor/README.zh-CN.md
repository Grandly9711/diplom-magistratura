# 独立检查点下限

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

消费方将本地检查点的序号和摘要与独立 PostgreSQL 主库核对，在发出结果前确认两份副本均已推进。

**如何解读结果**

本地文件回滚或同一序号的摘要不同，都需要从已确认记录恢复。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [fence.go · New](../../internal/aprime/application/checkpointfence/fence.go#L76)

检查或样例 · [check.py · main](check.py#L142)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -buildvcs=false -count=1 -run '^TestFloor' ./conformance/observationmatch
```

<a id="record"></a>

<a id="independent-consumer-floor-authority"></a>

## 独立的消费者层层管理机构

在线的`aprime-checkpoint-fenced`剖面图需要从独立提供的PostgreSQL主机中获取新鲜的准确的检查点。 该局与消费者cache/config和生产者经营商店分别拥有存储，service/incarnation身份，CA和范围化客户资格。 恢复缓存及其旧的配置无法恢复这个独立的头。 更古老的配置地板只是最低的；与刚读到的头部平等是强制性的。

```sh
aprime-checkpoint-fenced verify <config> <expected> <outcome>
aprime-checkpoint-fenced adopt <config> <purpose> <publication>
aprime-checkpoint-fenced recover <config>
```

`verify`保留了现有的完整的root/outcome/Witness/independent预期上下文验证。 a。有效缺勤出口**3**与`Outcome.CISuccess=false`； 仅限行政持久性的`adopt`和`recover`退出0。 以空 stdout退出1出错；使用退出2。 目的明确为`outcome_attestation`或`observation_witness`。 没有新的权威或没有确切的匹配，就意味着拒绝。

<a id="operator-provisioning"></a>

### 运算器提供

使用 `bootstrap/checkpointfence.Config`：`Consumer` 是现有的严格 [结果当前配置](../outcomecurrent/README.zh-CN.md)，以及 `Authority` 包含 UUID `ServiceID`，UUID `IncarnationID` 和 `Database` 明确 IP `Address`，`Port`，`Name`，`User`，以及 `TLS` (`CAFile`，`CertificateFile`，`KeyFile`，`ServerName`，`LeafSPKIDigest`)。 不接受DSN，密码，PG环境设置，service/passfile，DNS故障或不安全的倒置。 TLS客户端私钥只授权其楼层能力；它不是一个签名根，KMS，Kubernetes或生产者数据库证书。

在自有的 quiescent 独立初级上安装 `sql/checkpointfloor/001_independent_floor.sql`。 它不是运行的迁移023。 运营商提供service/incarnation，不可变的checkpoint/enrollment，初始精确的Canonic head/history/pointer，以及独立的编剧和回收LOGINs。 捆绑实际LOGIN名称**和角色 OID**，service/incarnation和注册在`floor_core.principals`中；给予相应的`aprime_floor_writer`或`aprime_floor_recovery`组。 测试夹具的`stand.py`显示完整的自有设置。 运行时间没有注册，重置，删除或直接表写API。

初始公共头部必须在独立嵌入根基、流特性和主动基线下有效。 使用`trustcheckpointfile.Codec.EncodeHead`来表示精确的字节(用UTC CheckedAt来表示的Go JSON)和SHA-256，而不是JSONB输出，JCS或格式化的文件散列。 现有的Linux缓存要求仍然适用：0700目录和0600普通head/lock由进程UID拥有。 失踪状态从未初始化。 注册，根，时钟，路径祖先和所有者都是信任的。

<a id="commit-and-recovery-protocol"></a>

### Commit和回收协议

正常操作会持有本地的羊群，读取READ COMMITTED中可被绑定的可写原生物，需要精确的缓存sequence/digest平等，运行实际的核心验证，并进行远程的CAS与之前的序列**和 摘要 数据**相对。 然后它用 fsync，重命名和目录 fsync 坚持本地头。 准确的CAS响应，保存的字节和一个新的后持久性权威读取，必须在结果之前达成一致。 在I/O.之后再次进行核心检查，每次确认的评估预付款为检查点序列；签注的revision/epoch仍单独存在。

远程COMMIT先于局部持久性。 丢失的回复、处理崩溃或本地写作失败，可能会使权威处于领先地位，但不会产生结果。 正常的使用拒绝这一差距。 `recover`需要独立注册的恢复LOGIN；它读取公共字节，通过现有核心验证实际的根signatures/identity和时钟，并将当前头向前安装到现有的缓存中。 它再次确认了其后的权威。 等序叉，地方头，外国注册和无效签名拒绝。 恢复不能推进或重设权力，不能恢复积极信任，也不能批准任何结果。

SQL还额外强制实施不可变历史，CAS，溪流身份，不降time/epoch/revision并否认严重性，精确的等重修正信封和没有主动刷新。 SQL结构检查不是签名验证。 失窃的作家证书可能会用无效的签名数据毒害可用性；每个实际的use/recovery仍然需要加密。 它不能通过提交一个更古老的有效活动状态来澄清保留的否认。 当局是一个新的时点围栏，而不是保证在最后阅读后没有其他消费者推进。

<a id="qualification-and-limits"></a>

### 资格和限制

```sh
go test -buildvcs=false -count=1 -run '^TestFloor' ./conformance/observationmatch
python3 -I -B conformance/checkpointfloor/mutate.py --output <new-directory>
python3 -I -B conformance/checkpointfloor/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

拥有的Docker剖面资料使用Debian Go/PostgreSQL和UBI OpenBao，实际PG/kind/KMS结果制作，实际SecurityOperator事件和根文件出版商。 运行时地板客户端上载公共投入，外加其范围为mTLS证书。 一个单独的primary/CA/network/data体积在生产商停产后存活下来。 复制品=0 /no工作量Pods；图像推出不合格。

检查覆盖活动阳性对照和坏TLS/enrollment，缓存回滚高于旧最小值，缓存加配置回滚在拒绝后，单独恢复权限，在本地持续前在远程COMMIT后实际SIGKILL，通过TLS代理所有三个COMMIT响应都丢失，SQL晚期失败回滚，重新创建LOGIN/OID拒绝，退出无倒计时和主重启。 一个活的SQL CAS的护卫清除必须触发一个命名的语义故障，然后恢复的SQL必须再次拒绝。 6个Go控制器分别去除service/incarnation披针，精确的缓存平等，确认CAS响应，最终平等或实际恢复根验证。 Build/setup错误不是语义检测。

Go测试使用真实的signatures/files并明确模拟权威时间；本地写失败测试在模拟远程COMMIT后删除目录写入权限。 这不是一个磁盘或失去动力的实验。 实际SQL/driver/TLS和处理损失属性属于直播配置。

当局主要、储存、操作员和身份独立于消费者回滚。 该当局本身的Rollback/cloning不属于这一范畴； 备份修复需要单独锚定的化身协议。 不提供多主机HA，经常性网络publication/refresh工作进程，new-root/key旋转，主动恢复或全球看不见的撤销保证。 历史上只有公共的指挥部保持其单独的合同。 Work和自我审查由一个执行单位进行； general/independent的审计仍然推迟。
