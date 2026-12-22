# 传输单个已签名的信任状态

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

配置固定 HTTPS 服务、服务器密钥和读取方凭据。Open 成功后，Fetch 经选定路由获取并提交发布内容验证。

直连客户端握手完成事件包含协商组标识。使用 SOCKS 时应分别记录向数字代理地址的拨号、直接拨号、DNSStart 及服务收到的 GET。读取方证书已过期或尚未生效时应本地核验。每份样例证书均从自身 DER 重新计算 `CredentialDigest`，以区分有效期问题和指纹不匹配。

**如何解读结果**

强制混合密钥交换时，仅支持经典组的对端在 GET 前即握手失败。连接尝试、HTTP 请求与已采纳状态应分别计数。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [pod.go · Valid](../../internal/aprime/bootstrap/truststatedelivery/pod.go#L44)

检查或样例 · [handshake_test.go · TestFeedKeyExchange](handshake_test.go#L24)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 -v -run '^TestFeedKeyExchange$' ./conformance/truststatedelivery
```

<a id="record"></a>

<a id="one-shot-signed-trust-state-delivery"></a>

## 一发签名的信任状态交付

这个切片通过一个孤立的只读 mTLS饲料服务于一个公共出版商流，然后将一个目的带入现有的地板消费者。 它不发布新的活跃状态，不反复进行民意调查，也不声称拥有全球最新知识。

```sh
aprime-trust-state-serve <serve-config>
aprime-trust-state-fetch <fetch-config> observation_witness
aprime-trust-state-fetch <fetch-config> outcome_attestation
```

Fetch出口0仅是行政持久的接收。 以空 stdout退出1出错；使用退出2。 没有获取结果是 outcome/CI 清除。 普通的栅栏式验证器保留了有效的缺出3 / CISUCCE=假。 监听种子和HTTP 200不能证明根信任，新鲜度或没有更新的撤销。

<a id="separate-provisioning"></a>

### 单独提供

`bootstrap/truststatedelivery.ServeConfig` 包含混凝土 IP `Address`，`Port`，注册小写 DNS `ServerName`已注册 `StreamID`，`Directory`，以及 `TLS` 与 `CAFile`，`CertificateFile`，`KeyFile`，`ClientSPKIDigest`。 饲料只获得公共出版商head/lock目录只读，专用运输服务器证书/key和明确读者CA/pin. 它获得的不是根私钥，publisher/producerDB，地板DB，KMS或Kubernetes证书。 运营商拥有directory/path祖先，0700目录和0600正规的head/lock在过程UID下；叶symlink/hard-link/unknownJSON拒绝。 缺失的流没有初始化。 只有Linux文件安全是合格的。

服务器需要TLS 1.3，实际客户端CA/time/clientAuth验证和注册客户端叶 SPKI。 它与注册的`Host: <ServerName>:<Port>`完全相同地暴露了`GET /v1/trust-state/<StreamID>`。 非GET，错误的主机，编码的别名，绝对形式目标，query/empty-query目标在读取文件前拒绝。 不提供目录列表，重定向，conditional/active-refresh 服务端点或 cookie。 门票失效。 备妥的JSON `Stage="listening"`表示只装订听众；每个请求单独读取受约束的公文。 读取一个完整的原子出版者版本而不修改修订，签名时间，状态，TTL或交付权限。 它不验证根密码。

`bootstrap/truststatedelivery.FetchConfig`包含`Consumer`，即现有的严格[栅栏配置](../checkpointfloor/README.zh-CN.md)，以及`Feed`：显式IP `Address`，`Port`和普通的`securetls.Options`(`CAFile`，`CertificateFile`，`KeyFile`，`ServerName`，`LeafSPKIDigest`)。 采集器会挂载其公开的roots/baselines，一个缓存，范围化的地板写入证书和一个单独的只读 feed mTLS证书。 服务器和阅读器的运输密钥独立于目的签名根和地面运输证书。

目的参数选择`Consumer.Consumer.Outcome.State.SnapshotID`或`Consumer.Consumer.Witness.State.SnapshotID`。 没有响应 body/header 或 feed 配置字段可以选择 purpose/root/stream.。没有输入 URL，查询，头部 覆盖，DNS resolver/failover，环境 proxy/credential，纯文本，重定向，解压缩，连接再利用 或 自动重试。 新连接必须验证正常的CA/name/time和准确的注册服务器叶SPKI。 信任和证书轮换需要新的明确的provisioning/processes.

<a id="transfer-and-adoption"></a>

### 转让和接收

一个新连接执行固定的路由HTTPS GET。 只有完整状态的200 `application/json`身份字节，1。65536 字节，才能被采纳。 204/304，重定向，错误的type/encoding，oversized/truncated机体，TLS/network/timeout不确定性拒绝，没有部分交付，文件倒置或隐含恢复。 未署名的出版商State/Anchor/Source和HTTP Date/ETag不授予权限。

当前的核心在过程时钟和本地锁定下进行实际的root signature/identity/stream/key/bundle/scope和epoch/revision/status检查。 未知的拒绝必须是新鲜的；活动更新，旧的state/forks和弱化的拒绝。 已知过期的拒绝重播保留了已签名的SAME bytes/window； HTTP不续写。 独立精确的楼层read/CAS在本地fsync/rename / 目录-fsync 和新鲜的远程重新确认前承诺，并进行post-I/O核心时钟检查。 只有经确认的行政回执被打印出来。

在HTTP成功后丢失的地板COMMIT可能会留下权威前方和缓存旧。 Fetch给出的不是回执，也不返回retry/roll。 进一步的普通呼叫拒绝；明确恢复使用单独注册的只读楼层身份。 已经存在的否定永远不会消失，因为后来的I/O或响应发送失败。

<a id="qualification"></a>

### 资格

```sh
go test -buildvcs=false -count=1 -run '^TestDelivery' ./conformance/observationmatch
python3 -I -B conformance/truststatedelivery/mutate.py --output <new-directory>
python3 -I -B conformance/truststatedelivery/check.py --output <new-directory> \
  --kind /absolute/kind --kubectl /absolute/kubectl \
  --build-cache /tmp/diplom-go-cache
python3 -I -B scripts/check-delivery-evidence.py
python3 -I -B scripts/test-delivery-evidence.py
```

对于保存的8 November送货包，请使用上面的当前`scripts/check-delivery-evidence.py`。 该包的原始验证器是历史的，省略了明示的失败拒绝。 目前的检查器将验证器标注在Git上，保留其最初的说法，并检查每条声称的绿色Go流的故障，并完成package/test生命周期。 命名的 RED 流必须用预期的诊断关闭选中的失败测试和软件包；构建失败不能满足该甲骨文。 可处理复制回归重置修改后的日志，以确保哈希值和记录的退出代码不能单独给予接受。 这种检查节省了一致性，而不是日志的真实性、新运行时间或独立覆盖。 历史文件包和清单保持不变。

Go测试使用实际的本地主机TLS/X.509，生产HTTP适配器，实际的根签名和真实的文件持久性。 Authority/transfer-error/cancellation包装器是明显的模型。 阴性病例既包括SPKI披针，name/route，HTTP status/redirect/type/encoding/size/truncation/timeout，实际错误的根，代用环境和一个叶节联结。 原始认证的HTTP回归在规范-目标修复前具有语义学的RED，之后具有GREEN。 7个警卫控制需要命名故障，baseline/restored PASS；2。 setup/build 失败不是检测。

拥有的现场剖面图再利用实际PostgreSQL/kind/OpenBao结果制作，SecurityOperator事件和目的根基出版社。 feed 进程只挂载公共输出，外加单独的运输凭证，没有可写源挂载。 实际的mTLS GET/root/floor/local 接收和粘滞拒绝都是为了这两个目的，有糟糕的CA/name/server SPKI/unenrolled客户端SPKI，malformed/bad-root文件以及未签名的误导提示。 已注册的TLS断层端点(说明为测试夹具响应器，而非生产服务器行为)发送202/304/type/gzip/size/truncated/slow响应。 编译的重定向变异体跟随第二个GET，并实际采用有效的已知否定，触发了命名的语义论；原客户端再次拒绝。 在直接的阳性对照下忽略了安培代理。 真实的饲料stop/restart和丢失的地板CAS COMMIT要求不回落，明确只读恢复。 生产者关闭后，实际过期拒绝一个未见的否认，而已知的重播则保留其原始的签名窗口。

复制=0 /no工作量波兹；图像execution/rollout不合格。 外部运营商身份发放，反复出现的polling/refresh/availability政策，活动issuer/restoration/new-root旋转，全球看不见的吊销，HA/load，物理storage/power损失和全世界的回滚不在此描述范围。 一个compromised/restored种子可以拒绝更新。 初始根，运输注册，独立地板权威，filesystem/owner和时钟仍然是信任假设。 Work /self-review是按一个执行； general/independent的审计仍然推迟。
