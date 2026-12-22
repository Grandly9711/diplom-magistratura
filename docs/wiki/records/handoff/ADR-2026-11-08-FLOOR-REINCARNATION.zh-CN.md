# Quiescent 楼层授权恢复和化身切割

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-FLOOR-REINCARNATION.ru.md) · [English](ADR-2026-11-08-FLOOR-REINCARNATION.en.md) · **简体中文**

</details>

<a id="quiescent-floor-authority-restore-and-incarnation-cutover"></a>

这一限量续作是从旧楼的DB 备份 进行业主协助回收的。 在恢复运营商对源头的围护之前，保留完整的固定的注册集在DB和消费者回滚域外的精确的当前公共头和地板，并给一个新鲜的化身和运输权威钉上针。 保留下来的楼层是准确的预期头，而不是下限。 外部回收投入、操作员、钟表和运输钥匙保管仍然可信。

具有只读地板证书的专用工具导出，利用独立的根和精确的外部底来编制完整的计划，然后通过单独的service/LOGIN/OID-scoped恢复能力和所有者提供的精确计划-摘要许可，将所有头安装在一次READ COMMITTED交易中。 失窃的还原证书无法选择另一个种子。 没有候选人身份旗替代 root 加密。 过期的已知拒绝可以恢复为拒绝；不批准outcome/freshness/CI许可。

新的SQL 002为每个现存的网关增加了一个流化指针和锁。 Cutover专占这行；正常的操作将它共享到COMMIT。 它检查了预期的旧化身，完整的固定的注册套，向前的sequence/time/state，精确的等序字节，新鲜的writer/recovery LOGIN，以及不重复使用的化身。 它以精确的保留字节和新鲜的LOGIN/OID赠款为新范围的种子，记录了不可改变的切换，并在解剖上切换指针。 旧范围，回执和运行时的证书无法推进新范围。 旧史保留下来。 运行时不能引用恢复的API或重设身份。

丢失的切换COMMIT不释放回执，不会自动重试。 单独的确认操作需要同样的精确的准备计划，承诺切换摘要和当前化身。 它不能重放或修改剪切。

恢复操作员必须阻止旧主访问，并在备份之外旋转server/client运输凭证，然后才能使客户机启用。 直播剖面图恢复了实际逻辑的pg_dump，设置了源数据库的栅栏，使用了新的CA/server SPKI和新的LOGIN，并独立地标定这些。 它不声称自动检测任意物理回滚，不安全的dual-primary/HA，备份新鲜度发现，root/key旋转或连续网络分布。 恢复DB AND 独立恢复anchors/transport keys/config 仍然可以重现旧世界；这个协议不能推断它失去了撤销。 历史的SQL 001 和以前的包不变。 一个开发者执行修改并进行自我审查。 业主推迟了总审计。

[原始文档](../../../../handoff/ADR-2026-11-08-FLOOR-REINCARNATION.md)
