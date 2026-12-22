# 撤销事件 – 签署离线信任状态(8 11月 2026)。

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-TRUST-STATE-PUBLICATION.ru.md) · [English](ADR-2026-11-08-TRUST-STATE-PUBLICATION.en.md) · **简体中文**

</details>

<a id="revocation-event--signed-offline-trust-state-8-november-2026"></a>

Accepted执行片段：一发**仅拒绝**发布，用于录制结果和Witness密钥。 初始活跃的state/delegation 注册仍为运营者仪式。 此出版商无法发布活动状态，恢复密钥，旋转一个root/bundle，或授予CI成功。 Independent/general审计应所有者要求延期进行；此片接受自我审查和重点检查。

022在实际的SecurityOperator事件交易中增加了一个原子输出箱。 结果事件已经绑定了实际LOGIN/OID/scope；注册的Witness流额外需要实际的LOGIN/OID/key 注册，忽略了呼叫者控制的actor_ref。 退位 suspected/active 降级因注册Witness键而被拒绝。 不支持的旋转屏蔽当前出版物。 历史字节仍然是历史。 出版商LOGIN/OID/stream 注册与所有现有的运行时间和SecurityOperator角色是分开的；4。 SQL曝光无表写。

源锁先于流锁：结果权威头，或Witness密钥和bundle/trust 元数据，然后是流头。 这是源交易令。 新承诺的事件立即使当前交付无效。 以前准备的事件在流进后不能为accepted/delivered。 冻结的罐装有效载荷及其来源是不可改变的；确认的冻结COMMIT在签署、接受COMMIT之前交货。 丢失的回复没有成功；重放使用相同的存储的payload/envelope，而不刷新其寿命。

带有域名明确操作员Ed25519 PKCS8根文件的边框配置标志在单独的一发式出版过程中，使用自己的DB mTLS证书。 实际的公钥必须匹配外部根针。 Controller，Witness，结果 KMS 签名器和离线消费者没有收到此文件或角色。 **这是由可信任的操作员进行的文件保管，而不是对根的KMS/HSM保护。** 根持有者可以在此程序之外签署任意状态；该折中不包含。 结果和Witness使用独立的roots/process配置。

签名状态保留了已注册的代表团捆绑摘要，并精确的target/key. 唯一状态，源时代，单调流修订和事件时间有效性变化。 Witness的遗产撤销并没有推进其时代；快照修订确实如此。 每个事件最多有30秒的有效性；过期的事件不能通过重播来更新。 更新协议就是未来的工作。 使用时检查delegation/root的原始签名； SQL镜像和被接受的标签从未取代密码学。

交付在一个预设的唯所有者目录中安装一个公共信封加它的pins/provenance。glass，fsync，原子重命名和目录 fsync 以单调推进同一流；等修正叉和 回滚 拒绝。 交付通过安装持有当前源锁。 Filesystem/owner和初始供货都可信。 恢复整个目录不是围起来的。

离线消费者必须采用新的外部信封摘要和修订层。 旧的带旧针的分布字节可以一直使用到其现有的过期；没有声称瞬间全球撤销或远程分布。 最初活跃的出版，反复刷新，根旋转，网络发行以及消费者耐用的抗回滚 检查点都在本片之外。

安装的捆绑中的源代码被PostgreSQL捕获，但位于已签名的v1 KeyState 之外；它不是离线签名的事件证明。 SQL接收只验证元数据。 无根出版社DB认证可以毒害当前行并导致拒绝服务，但不能让真正的出版社提供加密无效状态。 恢复使用新的源事件；接受的历史字节不编辑。

[原始文档](../../../../handoff/ADR-2026-11-08-TRUST-STATE-PUBLICATION.md)
