# 为两种角色发布禁用事件

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

结果签名授权事件与见证密钥撤销事件进入独立流。发布内容绑定用途、版本及密钥身份。

**如何解读结果**

消费方仅接受自身登记的数据流。超过新鲜度边界时需重新决定信任。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 评估时刻与用途 | 评估时刻、密钥用途及状态流限定结论范围。同一报告在不同时刻可产生不同结论。 |
| 版本与检查点 | 版本号与摘要共同标识已接受的状态。当前信任结论还取决于新鲜度和撤销状态。 |

实现 · [029_pod_trust_state_publication.sql · pipeline_admission.capture_pod_outcome_trust_state](../../sql/operationstore/029_pod_trust_state_publication.sql#L65)

检查或样例 · [check.py · main](check.py#L258)

[术语定义](../../docs/wiki/entities.zh-CN.md#checkpoint) · [流程](../../docs/wiki/workflows.zh-CN.md#trust) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatepublish
```

<a id="record"></a>

<a id="v2-securityoperator--signed-state--fenced-consumer"></a>

## v2 SecurityOperator + 签字国 = 栅栏消费者

这种只拒绝的切片连接了实际的`027` v2结果权威事件和Witness suspect/revoke事件，以分离`029`流。 它使用现有的根符号的`aprime-offline-trust-state/v1`数据协议和通用的检查点格式。 它没有添加活动发行器，恢复，刷新，新的签名配置或隐含的v1/v2解释。 现有的迁移s001 — 028 和包保持完整。

图标：

```sh
aprime-pod-trust-state-publish <publisher-config>
aprime-trust-state-serve <serve-config>
aprime-pod-trust-state-fetch <fetch-config> outcome_attestation
aprime-pod-trust-state-fetch <fetch-config> observation_witness
aprime-pod-outcome-current verify <consumer-config> <expected> <envelope>
```

Publication/fetch出口0确认一项行政业务；它从未给予CI成功。 出错 1 带有空 stdout；使用退出 2。 独立的当前v2验证器单独可以返回`CISuccess=true, CurrentTrust=true`，在原CI/Pod/Witness/qualification检查，当前头，签名状态和楼层检查之后。 Unknown/missing/expired 状态或模糊的持久性不表示fallback/retry.

<a id="provisioning-and-authority"></a>

### 规定和授权

通过029使用自有的，quescent 数据库迁移安装。 操作员录制了不可改变的原始活动状态，精确的v2 authority/Witness 代表团，`pod_trust_state_streams`中的root/scope/key/bundle pins；初步的修改为`pod_trust_state_heads`；实际的出版商LOGIN/OID/stream 行的`pod_trust_state_publishers`。 只给`pipeline_pod_trust_state_publisher` Witness SecurityOperator在`pod_witness_state_operators`和现有的`pipeline_incident_responder`中还需要实际的LOGIN/OID/key 注册。 范围化的结果操作员使用027现有的LOGIN/OID/scope协议。 运行时出版商无法注册，撤销来源，重置头目，变异原始表格，调用遗留出版商API，签名结果或联系Kubernetes。

`bootstrap/truststatepublish.PodConfig`有精确的版本`aprime-pod-trust-state-publish/v2`和`Publisher`，使用现有的显式出版商配置字段(Anchor，AuthorityID，root public/private文件路径，BaselineFile，DelegationFile，OutputDirectory，数据库mTLS)。 root私有的PKCS8文件为流程所有，常规0600，无叶symlink/hard链接，匹配公用的root/digest. 仍然具有明确的操作员文件能力；生产根custody/KMS/HSM，发行者身份生命周期和备份仍然是单独的工作。

公共输出为备注0700流目录，常规0600 head/lock.源代码在源代码交易中使用实际的LOGIN/OID 捕获；调用者actor_ref不能选择。 只有 KeyState 是 root 签名。 未签名的 State/Anchor/Source 显示字段不是离线签名的事件证明或信任。

饲料再利用`truststatedelivery.ServeConfig`：公用head/lock 只读和单独的饲料server/client-CA/SPKI证书，没有根键或数据库键。 `truststatedelivery.PodFetchConfig`包含版本`aprime-pod-trust-state-fetch/v2`，消费者(说明版`podoutcomecurrent.Config`，版本`aprime-pod-outcome-current/v2`)和Feed(说明版IP/port/server-name/CA/client-cert/key/server-SPKI)。 参数选择了原本信任的purpose/stream. 无响应字段，重定向或URL选择roots/profiles/credentials. 获取过程需要公开输入，一个本地的检查点，范围化的独立楼层编译器和只使用feed-reader证书；没有使用头，publisher/producer，Kubernetes或结果的KMS证书。

<a id="failure-semantics"></a>

### 失败的语义

源头-流前锁和READ COMMITTED序列化的capture/load/freeze / accept/delivery. 精确的规范有效载荷在根签名前进行；实际的根子验证和当前源头检查在接收和局部安装前进行。 不可改变的发件箱修正了 a30秒事件时间窗口；重播不能更新它。 源 target/root 变化和不支持的旋转会阻断已注册流。 旧的分布字节仍然可以保留；全球瞬间撤销不主张。 没有主动更新、投票或恢复协议。

Fetch认证了根签名的否定和原注册，然后在回执之前确认远程地板CAS和当地的fsync/rename/directory-fsync。 丢失的COMMIT答复可能会离开前方的独立楼层。 正常的呼叫拒绝；明示的`aprime-pod-outcome-current recover`使用单独注册的只读恢复身份。 恢复恢复了签名的否认。 旧的 cache/config/feed 活动字节无法删除它。 已知的拒绝在到期后可以使用相同的精确签名窗口重新播放；第一个未见的过期拒绝。 全世界回滚，物理crash/HA，独立的feed/floor管理和时钟信任仍然留在合格实验室之外。

<a id="reproduction"></a>

### 复现

只使用缓存的Debian Go/PostgreSQL/kind/UBI OpenBao；这些脚本从不下载图像或依赖性。 Go兼容性测试是实际的加密，外加明确标注的分类账模型。 直播简介使用一个真实的Creative201，八个独立见证方读取，一个真实的KMS信封，实际的SecurityOperator源交易，分别使用mTLS证书，制作publisher/feed/floor消费者，实际回复损失和SQL锁赛。 这对生产部署或全面架构审计没有保留意见。 Author/self-review为独任；一般审计推迟。

```sh
go test -race -buildvcs=false -count=1 ./conformance/truststatepublish
python3 -I -B conformance/podtruststate/mutate.py --output <new-directory>
python3 -I -B conformance/podtruststate/mutate_cli.py --output <new-directory>
python3 -I -B conformance/podtruststate/check.py --output <new-directory> \
  --kind <cached-kind> --kubectl <cached-kubectl> \
  --kind-subnet <owned-subnet> --cilium-manifest <cached-manifest> \
  --oci-directory <cached-oci>
```

现场的吊带在为制作人和029提供食物后，由`podoutcomeverify.Lab.enroll`组成。 最初的消费者`setup`仍然运行着其最初的完整的current/offline矩阵；没有继承的生产者方法被推翻。 失败的setup/oracle草稿仍然是失败的证据，从不进行语义安全检测。
