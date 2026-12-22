# 跟踪已签名信任状态

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

工作进程在时间预算内尝试发布或读取。消费方将响应绑定到登记流并检查版本推进。

**如何解读结果**

HTTP 完成、采纳发布状态及给出当前信任结论是三个独立观测。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [service.go · Valid](../../internal/aprime/application/truststatecycle/service.go#L34)

检查或样例 · [check.py · main](check.py#L157)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatecycle
```

<a id="record"></a>

<a id="bounded-v2-deny-convergence-workers"></a>

## 边界v2 否认趋同 工作进程

两个明确选定的有限行政工作进程监督现有的v2协议。 它们是单独的程序，有单独的全权证书：

```sh
aprime-pod-trust-state-publish-until <publish-cycle-config>
aprime-pod-trust-state-follow <follow-cycle-config> <purpose>
```

`PublishConfig`：版本为`aprime-pod-trust-state-publish-until/v2`，`Policy`和`Publisher`(现存`truststatepublish.PodConfig`)。 `FollowConfig`：版本为`aprime-pod-trust-state-follow/v2`，`Policy`和`Fetch`(现存`truststatedelivery.PodFetchConfig`)。 Nested profile 保留明确的 v2；未知的 fields/implicit profile 切换拒绝。 政策领域 `MaxAttempts`1..16，`DelayMilliseconds`1..5000，`MaxElapsedMilliseconds`1..30000 和 `AttemptMilliseconds`1..15000，不大于总窗口。

出版商每次尝试重开一个范围化的mTLS连接，并重新输入原准确的freeze/confirmed COMMIT/sign/accept/install协议。 只有在援引的有限政策范围内才能重新审理待决、被封锁或无法进入的状态。 每一次重试都会重新确认source/root/delegation/current锁。 丢失的COMMIT回复可以通过相同的不可移动字节汇合，没有新的源事件或更新的TTL。 第一次确认的拒绝 结束了引用。 出版商不能授予效果，read/write为消费层或发行活跃状态。 root 私密文件保留其现有的单独的操作员保管。

追随者只进行完全身体的获取。 HTTP仍然每通呼叫一次新鲜的绑定的mTLS GET，没有隐藏的回转，重定向，解压，连接再利用或环境权威。 传输重试时没有打开地板连接。 一旦一个完整的体到达实际的v2接收，每个拒绝，取消，late/uncertain结果或丢失的COMMIT都是终端。 即使其余的attempts/time.明确单独认证的只读回收仍然是操作者的行动，在援引中也没有第二次fetch/adoption或自动回收。 有效基线不是静默的refreshed/waited通过；采用后拒绝。 第一个未见过期的拒绝拒绝；确切的已知拒绝在过期后保留其原始签名窗口。 随后的源事件需要一个新的工作。

对时钟样本、每笔剩余预算和诊断后完成时间进行专门检查。 取消会中断等待和孩子网络上下文。 端口依然合作；这并非一个被屏蔽的filesystem/output写手或外部过程的硬性实时保证。 completion/failure. SIGTERM/interrupt 退出后，没有完成结果，任何背景任务或持续调度器都会继续。 Supervision/restart/availability政策在一次有限引用之外，仍然是部署工作。

命令的JSON 进度是咨询 stderr；如果后期安全重试成功，失败的尝试仍然可见。 Stdout只包含一个最后确认的行政结果。 出错 1 没有最终结果；使用退出 2。 exit0绝不意味着工作量准备，全球最新信任或CI成功。 根签名，底片，最初预期的CI上下文和当前头头检查仍然是独立的消费者的责任。 诊断失败停止工作；如果以后报告失败，则不回滚存储的否认。 活的原生层和独立层使用单独拥有的Docker tmpfs数据挂载(4GiB /1GiB限制)；在/tmp.下私有的运行时间抓取为0700 实际COMMIT/re-read在回复损失中进行测试，功率损失耐久性不发生。 没有签名的配置文件，SQL001 – 029，历史包或一发默认更改。

Go测试是明确的clock/capability/uncertain-write模型，而不是crypto/PG/TLS证明。 5个控件需要复制源GREEN → 命名RED → 恢复的GREEN。 直播简介由1个真实的Executor/Witness/KMS制作人和实际的出版商，feed和独立楼层组成，仅使用缓存的Debian/UBI Docker资产。 它检查待办事项的汇合，在通过前提供回馈，实际一次性COMMIT回复亏损，并有新的出版商连接，终端跟踪器不确定性，明确地板恢复，cancellation/exhaustion和实际过期。 一般性和独立审计仍被推迟； work/self-review是独奏。

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatecycle
python3 -I -B conformance/truststatecycle/mutate.py --output <new-directory>
python3 -I -B conformance/truststatecycle/mutate_cli.py --output <new-directory>
python3 -I -B conformance/truststatecycle/check.py --output <new-directory> \
  --kind <cached-kind> --kubectl <cached-kubectl> \
  --kind-subnet <owned-subnet> --cilium-manifest <cached-manifest> \
  --oci-directory <cached-oci>
```
