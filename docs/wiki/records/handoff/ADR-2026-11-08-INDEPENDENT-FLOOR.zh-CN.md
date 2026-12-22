# 独立楼层管理机构和地方检查点恢复

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-INDEPENDENT-FLOOR.ru.md) · [English](ADR-2026-11-08-INDEPENDENT-FLOOR.en.md) · **简体中文**

</details>

<a id="independent-floor-authority-and-local-checkpoint-restore"></a>

这个切片增加了一个单独的提供PostgreSQL楼层权限，通过明确的封装mTLS达到。 它与消费者directory/config和运营商店是不同的instance/storage/credential边界。 恢复消费目录AND的旧配置无法恢复权威头像。 当局本身、其主要storage/identity及其运营商都受到信任；滚动back/cloning，当局不在此限。

当局保留了准确的公用检查点头，而不仅仅是下限。 每个正常操作锁定本地文件，新读权威，要求EXACT local/remote序列+摘要平等，利用现有应用程序认证state/outcome，执行远程CAS(seq+1，前作摘要，下作字节)，然后fsyncs本地头。 只有得到确认的准确答复才能产生结果。 如果权限访问失败，offline/static-floor 将不会出现退缩。 这是一个在线的有栅栏的消费者简介，与现有的只有公共的命令是分开的。

远程犯罪是故意的 COMMIT 回复失败、坠毁或本地写作失败，可能会使当局处于领先地位；这不会产生结果。 正常用途则拒绝。 明确的只读恢复将远程信封和身份验证与原始的外部根相对，并将现有的本地头向前滚动(从不包含resets/initializes的状态)。 它重申了在当地坚持不懈之后的权威。 等序叉与地方头州拒绝。

范围化写作和康复LOGIN/OID的入学人数是不同的。 运行时间不能enroll/reset/delete/replace历史或改变service/incarnation/enrollment. Prime READ COMMITTED SQL网关执行CAS，不可改变的精确字节历史，单音节检查时间，stream/epoch/revision/status和粘度拒绝；没有活跃的refresh/restoration. SQL检查元数据，不是根密码：消费者在use/recovery. A失窃的DB 编剧中验证实际签名可以毒化可用性，但不能使用有效的旧的有效信封来削弱保留的否定性。

当局只储存公共负责人；消费者证书只授权地板操作，而不是DB/KMS/Kubernetes效果或签名。 没有引入新的根 私钥。 成功验证仍为缺失退出3 /CISuccess = 虚假；3。 adopt/recover退出0是行政持久性结果。 多主机HA，权威backup/restore的栅栏，key/root旋转，网络分布和全局看不见的撤销是未来的协议。 General/independent的审计仍然推迟。 一个开发者执行修改并进行自我审查。

[原始文档](../../../../handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.md)
