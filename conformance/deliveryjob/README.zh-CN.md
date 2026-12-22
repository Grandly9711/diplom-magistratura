# 撤销信息传递队列

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

中继将指定修订加入某一消费方的队列。工作进程选择仍有效的任务，领取成功后才获得提交报告的令牌。

经工作进程的 `run-next` 入口验证路由。记录调用前后同一任务的 ID、状态、`Claim` 次数和接收方状态。SOCKS 地址为空时任务应保持 `queued` 且 `Claim` 次数为零。地址有效的对照组应进入领取步骤。证书有效期测试则分别记录 `Open`、连接尝试计数和服务读取。

**如何解读结果**

比较运行前后的任务状态、流 ID、修订号和检查点回执。确认响应丢失后，可通过已保存历史核对进度。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [next.go · RunNext](../../internal/aprime/application/deliveryjob/next.go#L22)

检查或样例 · [check.py · main](check.py#L289)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/deliveryjob
```

<a id="record"></a>

<a id="scoped-v2-delivery-jobs"></a>

## 范围为v2 交付工作

在独立的楼层数据库中，在[002](../../sql/checkpointfloor/002_incarnation_cutover.sql)后安装地板迁移 [003](../../sql/checkpointfloor/003_v2_delivery_jobs.sql)。 对于每一种消费目的，地板所有人选择准确的现成化身检查点和注册。 使用其现有的楼层编剧LOGIN和原消费者快照 ID。

~~~sql
INSERT INTO floor_core.delivery_streams
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     snapshot_id, worker_login, worker_oid)
SELECT :'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
       :'snapshot_id', rolname, oid
FROM pg_roles WHERE rolname = 'consumer_login';
GRANT aprime_floor_delivery_worker TO consumer_login;
~~~

楼层所有者排队一个特定的签名拒绝发布，并带有其原始范围和独占事件窗口。 描述符可以来自所选出版物回执及其公开签名状态。 消费者在推进地板前检查实际签名，根注册和准确的标针。

~~~sql
INSERT INTO floor_core.delivery_jobs
    (service_id, incarnation_id, checkpoint_id, enrollment_id, purpose,
     revision, epoch, deny_status, envelope_digest, issued_at, not_after)
VALUES (:'service_id', :'incarnation_id', :'checkpoint_id', :'enrollment_id', :'purpose',
        :revision, :epoch, :'status', :'envelope_digest', :'issued_at', :'not_after');
~~~

使用已注册的楼层写手的mTLS连接的已有的限值v2后续配置。 命令选择为此而配置的流。

~~~sh
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation
aprime-pod-trust-state-delivery-job status CONFIG outcome_attestation 4
aprime-pod-trust-state-delivery-job run CONFIG outcome_attestation 4
~~~

状态只使用范围化的工作连接。 Run确认一项持久的索赔，然后开启封存的HTTPS转移。 追随者在原署名窗口内重新进行收购。 完整的答复达到一个通过尝试。 一个不同的摘要，经认证的修订版或时间窗口在楼层CAS之前拒绝。 已知或被取代的修订不能再次通过这项工作。

完成记录了经过确认的楼层序列和准确签名的信封的摘要，在独立楼层COMMIT和本地检查点的持久性之后。 这是行政结果。 CI信任来自单独的当前结果验证器。 交付注册是地板化身特有的。

在对损失的索赔作出答复之后，检查可以显示一项永久索赔。 过期的索赔项目注意其原先的索赔时间。 工作进程在不确定的一层CAS之后，在可以确认报告时会停止并记录注意。 操作员可以单独运行现有的只读回收命令，以调节一个滞后的检查点。 在报告答复失败后，情况可以显示承诺的完成情况。 重复一次声称的工作被拒绝。 [自动送货设置](../../handoff/APRIME-V2-DELIVERY-DISPATCH.zh-CN.md)增加了一个范围化的中继器和`run-next`，用于确认的未来出版物。

<a id="checks"></a>

### 检查

为进行索赔前的Tor路由检查，独立跑车在回路启动一个私有的PostgreSQL主机，并使用地板迁移001 – 004。 本地的`status`指令在第一个`run-next`之前确认了在mTLS之上的活针。 一个操作员连接到一个私有的 Unix 套接字上，读取任务、 承诺的索赔和报告、 检查点 历史和 摘要 头。 PostgreSQL 日志已执行对实际的工作进程 登录的语句，并压缩绑定值。

```sh
bash conformance/deliveryjob/run-tor-postgres.sh
bash conformance/deliveryjob/run-tor-postgres.sh --review-baseline
```

第一个命令期望一个队列任务和零Claim执行，并有一个空的SOCKS地址。 有了注册地址，它期望一个承诺的Claim从事同一工作。 循环对等器然后拒绝CONNECT，工作进程记录`attention_required`，一个新的引用让权利主张和接收者未受影响。 两次引用返回工作进程错误时都使用它们的SQL，状态和代理观察来评价。 基线命令对`d15004d3c2e0077ca194351bf67e151c239f0911`的CLI进行同样的测试；当CLI用空地址声称工作时，它返回退出1。

运行者在 `tmp/` 下打印一个新目录，其中包含检查退出和 工作进程 源信息，可执行的 SHA-256，测试输出和组件退出代码。 Docker管道编译二进制到运行时容器中。 将`APRIME_GO_DOWNLOAD_CACHE`设定为一个人口稠密的Go模块下载目录，以便同时与网络一起构建，从而禁用。 随着缓存未设置，Go下载在构建器内部的依赖性。 PostgreSQL容器总是使用`--network none`。 跑者取出容器和任何新提取的图像。 [录音意见](../../docs/security-local.zh-CN.md#r1-на-postgresql)

默认命令还运行了`TestTorWorkerPostgresSignedDelivery`。 两个私人的PostgreSQL初选从相同的检查点字节开始。 他们队列中的任务 被同样的签名标出 撤销。 两个客户端都使用相同的SOCKS收听器和mTLS处理器。 第一个接收器得到的是前一个，仍然有效的签名的主动修订。 精确校正控制得到被钉住的撤销 每个接收器通过单独的`run-next`，当前修改后的另一个`run-next`，以及只读的`status`过程来观测。

`test.log`包含处理器服务的签名字节，每个过程的SQL日志间隔，以及检查点字节与PostgreSQL和第一次引用后本地文件分别读取。 完成 回执 必须确定准确的地板顺序和摘要。 历史开关仅运行原始的索偿前检查。 [已签名的递送观察](../../docs/security-local.zh-CN.md#доставка-подписанного-отзыва-на-postgresql)

`TestTorWorkerPostgresCheckpointRecovery`运行原生电流验证器并交付工作进程。 一个新的政策头级、接收层和控制层各有一个单独的数据目录和CA。 核查人首先接受签名的结果。 一个经认证的GET传送了被钉住的撤销。 测试使用其现有的数据目录重新启动地板邮递师，然后用其原始的活动字节替换仅仅是接收器的文件。

编剧拒绝的恢复请求出现在PostgreSQL中，作为许可错误和失败的语句。 范围回收登录使得两个成功的`recover_head`读取，将保留的确切字节复制到文件，并让地板序列完好无损。 一个新的核查者拒绝回收的撤销。 与原始楼层匹配的单独接收器仍在其有效性窗口内验证同样的签名报告。 日志记录进程退出，每个主机的SQL，认证的GET，文件的摘要 以及整个重启的邮政主机身份。 [计量结果](../../docs/security-local.zh-CN.md#отзыв-после-перезапуска-postgresql-и-восстановления-файла)

同一命令运行`TestTorWorkerPostgresPolicyOutage`。 两个独立的接收者从同一个签名报告、现行政策和积极状态开始。 摊位停止了他们共享政策的首要。 它将命令与已注册回路地址的`pg_ctl status`和TCP探测器加括号。 在这个间隔期间，只有一个接收器运行其发送工作进程对HTTPS的种子。 在重新启动同一主机后，单独的本土验证员检查每个接收器。 日志列出待处理的工作、采用的撤销、每次拒绝的来源以及报告原有效性窗口内的最后一项积极决定。 [政策中断观察](../../docs/security-local.zh-CN.md#остановка-бд-политики-при-доступном-https)

用缓存的Go Docker图像进行应用和消费者测试的Run。 现场跑者练习实际的v2生产商，在自有的Docker PostgreSQL，型和OpenBao中，固定的饲料和单独配置的地板。 它对 COMMIT 进行资格审查，并在运行 primary/floor tmpfs 卷时进行重读。

~~~sh
python3 -I -B conformance/deliveryjob/check.py --output tmp/delivery-job-live-new \
  --scratch tmp --kind <cached-kind> --kubectl <cached-kubectl> \
  --cilium-manifest <cached-manifest> --oci-directory <cached-oci> \
  --kind-subnet <owned-subnet>
~~~
