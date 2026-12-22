# 撤销信任和NeGNU SHUE报告隶属关系

<details>
<summary>其他语言</summary>

[Русский](trust-revocation.md) · [English](trust-revocation.en.md) · **简体中文**

</details>

<a id="отзыв-доверия-и-принадлежность-отчёта-a"></a>

在一次局部实验中，第一次在新鲜度期失败的测试是**15 发布后秒撤销**。 撤销 **18 秒数**收到了明确的测试环境时间表请求。 同一延迟的队列行为通过正则 `RunNext` 单独检查。 以往运作的培训组的两份报告都用其本身的关键和目的进行了测试。 两次交叉演示都以拒绝告终。

<a id="когда-прекращается-текущее-доверие"></a>

## 当当前信任终止时

测试环境手表开始9 11月2026倒计时 21:00:00 UTC。 客户端收到了积极签署的结果状态和Witness。 经验集`MaxSnapshotAgeMilliseconds=20000`。 他们自己签署的最后期限是30秒。 试者定新觉之限。 在单项控制中，以30的秒限，原始证据仍以+20秒验证。

| 活动。 | 迟交 | 及时交付 |
|---|---:|---:|
| 源头记录的撤销事件 | + 4 组合键 | + 4 组合键 |
| 出版商在出版文件中签名并录制了撤销 | + 5 组合键 | + 5 组合键 |
| 最后核实的`CurrentTrust=true`确认 | + 19，999999999 带 | + 8 s 在获得撤销前 |
| 当前模式下的第一次拒绝 | + 20 c，新鲜度边界 | + 8 s 取下撤销后 |
| 控制GET收到撤销，然后消费者通过`AdoptDelivery`将其保存下来。 | + 23 组合键 | + 8 组合键 |
| 从出版到首次拒绝 | **15 为** | **3 为** |
| 从公布到收到撤销 | **18 为** | **3 为** |

在晚期的经历中，在拒绝和收到消息之间经过了三秒钟。 在此期间，客户无法再确认新鲜度，也不知道撤销。 此窗口的长度取决于信任状态的发布时间，新鲜度政策和剩余证据的时间安排。

取了`revoked`的准确摘要修订后，独立控制状态(地板)从4序列切换到5。 新的审判驳回了报告。 在下一个过程中，老的 `head.json` 带有活动状态和序列的文件 4 外部层时也失败 5 被保存下来。 这在 + 8 s 测试时，旧的状态仍然新鲜。 与此同时，另一个进程，一个商定的活动文件和一个外部层4成功确认了信任。

在每次体验中，NeGNU SHUE客户端都会访问一个本地的SOCKS代理，获得一个普通mTLS服务的单一实例。 在切换复制之前，服务返回了已签名状态的`active`修订版3的保存字节。 切换后，它读取了出版商已经将`revoked`写入4修订版的文件。 测试环境将客户端收到的信封与固定的摘要和根进行比较。 在与客户的边界+20上，此前收到了对HTTPS的审计，本次检查拒绝了。 在晚期经验中，有5个连接SOCKS，5个CONNECT和5个读数在GET上注册，以便及时——3个。 直接连接和本地DNS事件在两种情况下都是零。 [客户端、代理端和服务器的观察](security-local.zh-CN.md#доступность-https-при-задержке-отзыва)

出版商在撤销上签名，消费者将检查点写成一个文件，并重新检查新的Linux进程。 信任时间是可以管理的。 政策的主要源日志，独立层和当前版本均由存储器中的模型代表。 TLS使用真实的手表和有效测试证书。 [回归测试](../conformance/podobservation/trust_timeline_test.go)

<a id="что-происходит-с-заданием-при-отставании-реплики"></a>

## 当复制品落后时，任务会怎样？

两次体验使用一个NeGNU SHUE简介，一个本地的SOCKS和一个标准的HTTPS处理器。 在每个+5 s中，将一个经签名的4修订版放入测试队列。 复制品开始给予+23 s。 在接受任务之前，外部的检查点数字等于2。

| 工作进程首次发射 | 第一GET和任务状况 | 复制更新后 |
|---|---|---|
| B + 5 s (单位：千兆赫) | 该服务对3进行了签名审计。 随着4审计的准确摘要任务，验收尝试以失败告终，任务进入`attention_required`。 | 重复的`RunNext`到+23 c并没有使GET成为。 同一任务行，本地文件的前一个字节和外部层的2被保存。 单独的GET收到并核实了签署的4审计。 |
| B + 23 s (单位：千兆赫) | 首张GET收到4修订版。 一次验收尝试后，该转让从`queued`转移到`completed`。 | 在本地文件中保存了确切的信封撤销。 外部的检查点数量从2增长到3，摘要与标准编码器上的摘要文件匹配。 |

对于`attention_required`，操作员比较接收方的`status`和检查点。 GET测试的时间取决于经验时间表。 [核查这两次发射](../conformance/podobservation/tor_worker_lag_test.go) · [和解程序](../conformance/deliveryjob/README.zh-CN.md)

<a id="что-видит-получатель-отчёта"></a>

## 报告的接收者所看到的

以下各行显示的是同一份署名的字节晚期经验。 `EvidenceReceivedAt`显示Witness证书的注册时间，`AsOf`显示检查有效性的时间。 存储的证据描述了`fields_match`对`docker.io/library/aprime-running-pod-candidate@sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323`图像的观察。

| 政权。 | UTC作证时间 | UTC评价时间 | 所给出结果中的图像 | 信得过。 |
|---|---|---|---|---|
| 历史学，在夺取撤销后引起 | 21:00:00 | `AsOf`存储的21:00:00 | `sha256:aaaf606c…7c323` | `CISuccess=true`, `CurrentTrust=false` |
| 目前，在任期届满前 | 21:00:00 | 21:00:19.999999999 | 同样的影像。 | `Outcome.CurrentTrust=true` |
| 1。撤销的当前、到期和接受之后 | — | 21:00:20 和 21:00:23 键 | 无果。 | 拒绝 |

历史上的CLI直接在JSON中打印字段，即`Outcome`下的当前字段。 成功的历史性反应可以被证明是当时的证据。 如果当前的CLI失败，则完成代码为非零，stdout为空。 [历史消费者界面](../internal/aprime/bootstrap/podoutcomeverify/run.go) · [目前的消费者界面](../internal/aprime/bootstrap/podoutcomecurrent/run.go)

<a id="может-ли-другой-кластер-подписать-от-имени-владельца"></a>

## 能代表主人签名吗？

核查人从预先录制的登记中获得信任、签字授权和预期实际目的的根源。 从当地Git档案中只取了两个成功运行的公开档案。 对于A，则使用`696d5ad5f30539437c14255937643cf5e77e45bb`树(`live-01`)，用于B，`b4c531179a8c83cb4f537a1cecea9f1cdc1d2861`(`live-03`)。 结果报告和摘要报告的组别标识符、根和签名键各不相同。 在反复的经历中，每位考生都留有其最初的历史考核时间。

| 书记官处 | 报曰。 | 预期成果 | CLI号观测站 |
|---|---|---|---|
| A/B，每个都有自己的输入数据 | 是你的，你喜欢吗？ | 拥有。 | 两个代码都是0，`CISuccess=true`，和`CurrentTrust=false`。 |
| A | B | A | 代码 1，stdout 空 |
| B | A | B | 代码 1，stdout 空 |
| A/B，每个都有自己的钥匙 | 是你的，你喜欢吗？ | 只有`clusterIdentity`被改为另一个训练集群。 | 两种代码均为 1，stdout 空 |

单独的OpenSSL检查使得DSSE有效载荷类型和字节不变，签名和P-256/SHA-256.算法每份报告都会随其注册的密钥通过，在只更换密钥时就被拒绝。 这种控制消除了不同报告时间对签名验证结果的影响。 结论假定私钥所有人登记和保全的独立收据。 [核查两套公共设备](../conformance/podoutcomeverify/check-cluster-reports.py)

<a id="контроли-tor"></a>

## 控制 Tor

使用空的SOCKS地址，正则的`run-next`返回了配置错误。 在pgwire测试金库中，7修订任务仍为`queued`，0队列读数，`Claim`0呼叫，接收器的检查点仍然保留。 当地址被填充时，同一任务会在一个`Claim` 之后转移至`claimed`。 在NeGNU SHUE / Rust剖面图中，未来和过期的读取方证书被单独选择退出`Open`，代码为2，零TCP，SOCKS CONNECT，直接连接，DNS和GET。 目前的阅读器完成了一个GET。 在回转上使用了本地的mTLS和SOCKS模拟器。 [测试环境的柜台和组成](security-local.zh-CN.md)

<a id="основания-для-модели-угроз-вкр"></a>

## WRC威胁模型的基础

| 威胁。 | 物体和可能的损坏 | 侵权者的可能性和损害条件 | 可检验财产 |
|---|---|---|---|
| 先前公布的撤销延迟 | 客户关于当前信任的决定。 消费者可以接受该结果，但有权撤回来源。 | 入侵者能够拖延交货。 客户端之前仍然收到活动状态，有效的密钥和新版本的政策。 延迟不需要持有出版商密钥 | 在恢复旧文件时限制确认窗口并保存 撤销 |
| 代表所有人介绍另一装置的报告 | 证据的起源和目的的提及。 CI 可以将他人的部署归为主人 | 对方拥有自己的集群和密钥，可以将报告传递给接受方。 成功的替换还需要违反可信的登记，获得业主的权力，或绕过关键的核查和目的。 | 你的报告被接受，别人的报告被否决。 |

俄罗斯FSTEC方法中的2.2从05.02.2021中界定了评估任务，包括后果、影响对象和违反者的可能性。 3应用提供了推荐的威胁模型结构。 对世界技术研究中心来说，“利用评估俄罗斯FSTEC信息安全威胁的方法分析情景”一语是合理的。 [方法，2.2段](https://www.consultant.ru/document/cons_doc_LAW_378330/832040d166664bd05e1aac8b3e29dccb27819d26/) · [附件 3 数据](https://www.consultant.ru/document/cons_doc_LAW_378330/6ea473693b5956f078dbf2572e4ca6636430b24e/)

俄罗斯FSTEC从11.04.2025第117号命令中规定了国家机构、国家统一企业和国家机构对GIS和其他IP的要求。 根据第36段，已开发的威胁模型是采取措施和选择保护手段的初步数据。 为了决定对执行的适用性，需要关于运营商和相关实施伙伴界限的信息。 在测试环境的文件中，这种IP的成员身份没有确定。 [要求案文，1和36段](https://bazanpa.ru/fstek-rossii-prikaz-n117-ot11042025-h6774765/)

在NIST SP 800-53 Rev。中译为" ⁇ "。 5措施SI-17将失败与预先确定的安全反应联系起来。 AC-5适用于发行与核查权的分离，AU-9适用于保护日记和审计工具不受修改和删除，SA-11适用于开发者检查。 收集的日记可以让你重复经验。 对于AU-9 输出，访问，存储和删除保护单独检查。 20秒的值被选定为测试环境。 TUF为两个独立的检查提供了技术指南，即元数据和回滚版本。 [NIST型电力机车 SP型电力机车 800-53 Rev。 5](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-53r5.pdf) · [TUF，时间戳更新](https://theupdateframework.github.io/specification/latest/#update-the-timestamp-role)

<a id="повтор-из-корня-на-linux"></a>

## 从 Linux 上的根重复

```sh
go test -mod=readonly -count=1 -v -run '^Test(PodRevocationTimeline|TorWorkerDuringReplicaLag)$' ./conformance/podobservation
python3 -I -B conformance/podoutcomeverify/check-cluster-reports.py
go test -mod=readonly -count=1 -v -run '^TestTorWorkerBeforeClaim$' ./conformance/podobservation
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
```

交叉检查需要Go，OpenSSL以及Git本地历史上的两种证据树。 脚本打印了完整的集群标识符，指纹根和密钥，摘要报告，两个成功检查的字段和所有控件的代码。 对于Tor，你还需要货物和实验室的依赖性附着在Cargo.lock。 [组合测试环境和团队](security-local.zh-CN.md)
