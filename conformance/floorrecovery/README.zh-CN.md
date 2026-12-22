# 恢复检查点服务

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

切换前，运维方暂停写入，将登记清单与独立保存的头部和下限核对，并为新实例配置专属身份。

**如何解读结果**

须核对完整清单、实例身份及精确摘要。恢复回执只说明管理操作，不能证明对报告的当前信任。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [service.go · Prepare](../../internal/aprime/application/floorrecovery/service.go#L85)

检查或样例 · [check.py · main](check.py#L201)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -buildvcs=false -count=1 -run '^TestReincarnation' ./conformance/observationmatch
```

<a id="record"></a>

<a id="quiescent-floor-authority-backup-recovery"></a>

## Quiescent 楼层授权 备份 回收

这个切片将一个固定的完整的消费者名册从一个更古老的逻辑层DB 备份恢复，使用独立保留的确切公用heads/floors，新的化身和新鲜的transport/runtime身份。 这是业主协助的切换方式。 备份 不确定哪个头是最新的。

```sh
aprime-floor-recovery export <read-only-floor-config>
aprime-floor-recovery prepare <restore-config> <retained-records>
aprime-floor-recovery install <restore-config> <retained-records>
aprime-floor-recovery confirm <restore-config> <retained-records>
```

退出0仅是行政性的export/plan/persistence，从不进行结果核查或CI成功。 验证，权威和COMMIT不确定性错误以空 stdout退出1；使用退出2。 正常的栅栏核查仍然使用现有的`aprime-checkpoint-fenced`命令和有效缺出3 /CISuccess=假。

<a id="external-recovery-inputs-and-operator-sequence"></a>

### 外部恢复投入和运营商序列

1. 查问一切作家。 使用每个注册的只读地板证书，导出其当前头部，实际验证根并重新确认精确的远程平等。 独立保留完整的固定名册和准确最新的每头`Floor`，在权威和消费回滚领域之外。 出口记录中包含公共数据，本身没有签名回执或全球最新状态的证明。 建立backup/anchor完整性和操作员监管是一种信任假设。
2. 把原有的小学和现有课程设为栅栏。 只恢复一个owned/quiescent目标。 安装地板 SQL 001 然后安装002，或恢复一个已经位于002的垃圾堆。 最初的当前指针必须毫不含糊。 对于迁移后新提供的服务，所有人还提供`service_heads`；运行时间从未提供过。 目前的切片需要注册集在备份间隔处保持固定；2。 changed/missing名册需要另一个协议。
3. 提供一种新鲜的，不重复使用的化身，CA/server SPKI和单独的运行时间 writer/recovery LOGIN，并带有新鲜的names/OIDs和客户端密钥。 在DB 备份之外保持运输密钥保管。 在启用客户端前删除旧的运输权限。 薄荷没有新的 outcome/Witness 签名根，并且没有进行活动信任恢复。 拥有的配置文件使用新的CA和server/client密钥。
4. 独立提供严格`bootstrap/floorrecovery.Config`：`ServiceID`，`PreviousIncarnationID`，`NextIncarnationID`，`Enrollments`和`Database`。 每个注册都有`Consumer`，原有公用roots/baselines，EXACT保留了`Floor`，空的`CheckpointDirectory`，以及新鲜的`Writer`和`Recovery`名称。 `Database`提供明确的IP `Address`，`Port`，`Name`，`User`和绑定的`TLS`选项。 不接受DSN，密码，PG环境设置，service/passfile，DNS故障或纯文本。
5. 提供严格对象`{"Version":"aprime-floor-retained/v1","Records":[...]}`，其中含有导出`checkpointfence.Record`作为`retained-records`。 `prepare`只需要公开的config/roots/records；它不会打开网络，缓存或私人证书。 它检查了完整的独有的集，准确的外部楼层，实际的根签名，身份和时钟，并发出`{PlanDigest, Plan}`。 条目进行分类，每个机体为标准基质64精确的舟形Go头型JSON。 摘要 哈希值 规范键入Plan字节，不漂亮输出JSON 或整个包装文件。
6. 受信任的拥有者将单独恢复LOGIN/OID和在`floor_core.restore_principals`中的服务，授予`aprime_floor_restore`，并将准备的准确的digest/old/new身份插入不可变的`floor_core.restore_permits`。 运行时间writer/recovery并恢复证书不能自行注册，薄荷许可，编辑历史或重设身份。 这个独立授权的摘要防止了被窃取的恢复证书取代一个更古老的有效活动种子。 这不是一个候选的旗帜。
7. `install`重复了actual-root/exact-floor的制备，然后只使用范围恢复mTLS证书。 SQL在独锁，精确许可，完整固定套装，前置sequence/time/state，精确等序字节和新鲜最不优惠的运行时间LOGIN/OIDs. 下比较当前化身 其种子为所有新镜heads/grants，不可变切的回执和当前指针在一次主质READ COMMITTED交易中。 旧的scope/history仍然保留，在指针开关后旧的运行时间呼叫拒绝。
8. 将新的incarnation/transport按当前消费者配置来固定，并保留地板。 如果本地缓存落后，正常使用会拒绝，直到明确的只读缓存回收认证并向前安装保留头。 Recovery/adoption不给予结果新鲜度或CI许可。

失落的`install` COMMIT不给出回执，也不自动重试。 一旦旧的化身退役，重复安装就拒绝。 明确`confirm`从外部输入编写SAME精确计划，并在确认为COMMIT后，只返回其与匹配的摘要和当前指针的不可变切。 错误的、未承诺的或被取代的计划拒绝；确认不写字。

每个正常的read/CAS/cache-recovery API 都持有一个共享的当前化身行锁到COMMIT。 切换在孩子头锁之前完全取下这行，所以它不能超过旧的SQL交易。 这是DB交易障碍；消费者产出仍为即时，可在稍后切换后交付。 旧的primary/network/session围栏是操作员的责任。

<a id="qualification"></a>

### 资格

```sh
go test -buildvcs=false -count=1 -run '^TestReincarnation' ./conformance/observationmatch
python3 -I -B conformance/floorrecovery/mutate.py --output <new-directory>
python3 -I -B conformance/floorrecovery/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
```

拥有的Docker剖面可重新使用实际的PG/kind/OpenBao结果生产和SecurityOperator events/publishers. 它将一个活跃的五-注册权限与实际的`pg_dump -Fc`一起丢弃，保留后来签名的否定头，禁用源DB connections/terminates的会话，使用实际的`pg_restore`两次恢复旧的倾覆，并旋转运输到一个新的CA/server SPKI。 仅公用计划准备运行，网络已禁用，没有客户端key/cache挂载。 安装和确认使用单独的范围mTLS操作员证书。

负面案例包括missing/stale出口，无确切许可，名册不全，旧LOGIN再利用，backward/equal-sequence叉，普通编剧恢复拒绝，许可表访问，实际晚期SQL故障回滚和LOGIN/OID娱乐。 实际的`pg_stat_activity` / `pg_blocking_pids` 证明切换等待旧的共享化身交易，直到COMMIT。 安装的 Live SQL 清除必须触发命名的断言，以获得准确的许可和当前化身，然后恢复原功能，并再次拒绝。 一个真实的TLS代理丢失了切换的COMMIT响应；没有receipt/retry发生，并且明确准确的确认可以调和。

Go测试使用实际的根签名和文件持久性；安装器回复丢失，stale 回执，取消和时钟是明确模式。 6个可支配的Go控制器去除service/incarnation绑定，新化身，准确的回执，安装后取消或实际的根密码；每个必须失败其命名的语义论，其中baseline/restored PASS。 Build/setup 失败不计为检测。 没有使用第二次agent/general审计。

<a id="limits"></a>

### 限制

外部精确的floors/roster，恢复许可，新的incarnation/transport pins，operator/key保管，处理时钟和文件系统仍然可信。 恢复所有那些拥有DB的人可以重建旧的信任；自动全世界的回滚识别在这里是不可能的。 目前带有旧的私钥 /old配置的旧授权克隆在担保之外，除非操作员将其栅栏围起来。 此切片提供有条件的控制回收协议，而非自动的备份新鲜度发现，physical/PITR恢复，multi-primary/HA失效，注册改变，root/key旋转，活动refresh/restoration或全局无源的撤销保护。 运行时间SQL 元数据从未取代实际的签名检查。
