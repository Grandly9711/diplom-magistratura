# 合格观察-缺勤终端消费者

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.ru.md) · [English](ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.en.md) · **简体中文**

</details>

<a id="qualified-observed-absence-terminal-consumer"></a>

作者implementation/self-review根据业主的继续指示；2。 general/independent的审计仍然推迟。 这只允许接受的reconciled_absent判决，而不是创建成功或历史性的failed_no_effect。

- 当前选中的observed_current_absence/v1记录是一种参考，从来不是权威本身。 消费者在授权和终端锁内重新验证准确的Witness字节，保留work/body/context，最新一轮，当前选择头，trust/freshness和Attempt /Operation/current-fence CAS。
- 仅允许核查 - > reconciled_absent。 记录，状态版本，现有过渡日记，合格证明和选定的遗留证明一起承诺。 现有的Operation预测来源于自己的verdict/code.
- Attempt全程使用NO KEY UPDATE。 在发行商收购FK KEY SHARE后，不允许升级到UPDATE；这种倒置导致之前的僵局。
- 新的018资格行只在此控制终端路径中创建。 旧的收集终结器继续拒绝不合格的v1证据；收集触发器只承认确切的新reconciled_absent证据。 历史迁移sources/packets不变。
- SQL检查元数据和当前录制的签名检查。 实际的外部加密在应用程序召回中是强制性的。 a。损坏的Controller DB证书不产生可信赖的外部结果； attestation/other消费者必须独立核实其判决的具体证据。
- 目前不在场并不否认历史影响。 Budgets/uses/holds保持保守保留；没有发布同-Effect重试，所有权，UID接收，Kube变异或签名结果。 外部证明仍然是后来的片段。
- 稳定的命令查询在不确定的COMMIT后恢复了历史的元数据；没有receipt/replay/missing读取给予新的许可。 不自动重试。

[原始文档](../../../../handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.md)
