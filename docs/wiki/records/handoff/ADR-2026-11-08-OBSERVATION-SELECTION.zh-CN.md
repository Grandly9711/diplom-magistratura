# 输入的已观测到的缺失建议书和交易选择配置

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OBSERVATION-SELECTION.ru.md) · [English](ADR-2026-11-08-OBSERVATION-SELECTION.en.md) · **简体中文**

</details>

<a id="typed-observed-absence-proposal-and-transactional-selection-profile"></a>

作者implementation/self-review根据业主的继续指示；2。 general/independent的审计仍然推迟。 在不削弱现有收藏标注终端禁令的情况下，延长匹配前提。

- Prepare认证了独立保留的target/template，实际签名的回复和最新发布的质疑。 只有当前缺失产生不透明的`observed_current_absence/v1`建议；目前的fields_match从未产生过。
- 记录重复了同一数据库交易下的验证，该交易锁定了承认的父母，Attempt，选定证据，当前fence/epoch和信任。 预期Attempt /Operation版本，当前协调器时代，最新回合和选择版本是CAS pins。 更新的pending/invalid数据块记录。
- SQL记录了不可改变的选择 元数据，在解剖学上推进了一个单独的每Attempt选择头。 它不改变Attempt /Operation状态，消耗预算，发布搁置，约束UID或发布外部结果。 它的断言不是密码学；未来的消费者必须重新验证准确的Witness字节。
- 目前的协调员时代不同于历史上的Attempt时代。 保留现有的单层全球fence/lease语义；范围调节ownership/HA和数据库恢复的栅栏仍然开放。
- 稳定选择 ID 允许在不确定的COMMIT 后恢复 只读。 元数据 读作仅是历史；既无缺失结果，也无重放授与权限。 不添加自动COMMIT或Effect重试。
- 下一个终端编剧必须重复currentness/selection/CAS，并使用特定的判决证明。 013收集的终结处理屏障保持不变；2。 创建 causality/success/ResourceBinding 不遵循此记录。

[原始文档](../../../../handoff/ADR-2026-11-08-OBSERVATION-SELECTION.md)
