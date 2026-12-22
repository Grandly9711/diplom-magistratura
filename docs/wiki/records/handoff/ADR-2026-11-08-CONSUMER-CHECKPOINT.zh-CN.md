# 持久性消费 撤销 检查点(8 11月 2026 )

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-CONSUMER-CHECKPOINT.ru.md) · [English](ADR-2026-11-08-CONSUMER-CHECKPOINT.en.md) · **简体中文**

</details>

<a id="persistent-consumer-revocation-checkpoint-8-november-2026"></a>

接下来的切片会单独消耗现有的公共出版商捆绑在只公开的流程中。 一个预设的检查点包含结果和Witness信封，一个注册 ID，序列和上次检查的墙钟时间。 每次使用都会再次认证精确的根签名；缓存的status/metadata不会替换加密。 根，精确范围，原始活动基线和授权针来自独立的操作员配置，从不捆绑的Anchor。

`aprime-trust-state-adopt`明确选择一个目的，对于注册的stream/key/bundle.活动刷新，恢复，new-key/root 注册和网络获取，只采用新签拒绝的快照是单独的协议。 Revision/epoch不能减少，平等修订需要同一个信封，被撤销不能削弱为疑似。 已知的否认持续到快照过期之后；过期后绝不允许回到旧的有效基线。 同样已知的拒绝重播 重新确认耐久性而不续签时间。

`aprime-outcome-verify-current`使用可信赖的流程墙钟；其严格的配置没有AsOf字段。 两种活动状态，政策，嵌入式Witness和预期的CI数据都必须通过当时现有的离线验证器。 有效缺勤仍为退出3/CISUCE=假。 历史显式-AsOf指令保留其单独的点时合同。 命令都没有赋予效果。

商店通过加密和持久更新，将各个进程锁定。 它使用所有者提供的0700目录，0600 regular/no-link lock/head文件，羊群，文件 fsync，原子重命名和目录 fsync。 失踪状态从未初始化。 在取得任何结果之前，必须先确认其持久性。 丢失的output/persistence 不确定性不会回落一个已经写好的否定。 相对于保存的上次检查时间，时钟减少 拒绝；在输出前的持续时间后再次检查时间。

外部操作员持有的地板针 checkpoint/enrollment ID，最小序列和准确的头 摘要在该序列。 返回的回执包含下一层。 在保留地板的下方恢复目录，或者一个等序叉，拒绝。 地板必须独立于检查点的回滚域而保留。 恢复目录及其外部层的BOTH，恢复到一个在旧楼面上方的无影修订，根持有者妥协和存储的高水印以外的壁时完整性不是由本地文件解决的。

filesystem/owner和初始供货都值得信赖。 这是 Linux 本地配置文件，不是 TUF，HA 存储，是 TPM/remote 单曲权威 或 瞬间 全球 撤销。 出版商捆绑中的源 元数据 仍为未署名的运输语境。 采用经核实的拒绝并不取决于一个结果候选人是否核实了另一个信任领域的状况。 一个malformed/cryptographically无效存储的检查点拒绝而非隐含的修复。 一般和独立审计仍由所有者推迟进行。

[原始文档](../../../../handoff/ADR-2026-11-08-CONSUMER-CHECKPOINT.md)
