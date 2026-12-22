# 成果编制概况

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OUTCOME-PREPARATION.ru.md) · [English](ADR-2026-11-08-OUTCOME-PREPARATION.en.md) · **简体中文**

</details>

<a id="observed-absence-outcome-preparation-profile"></a>

作者implementation/self-review在主人公续训下。 General/independent的审计仍然推迟。 这是已接受[证明 ADR](ADR-2026-09-29-ATTESTATION-INTEROP.zh-CN.md)的定界前体，而不是完成。

<a id="implemented-boundary"></a>

## 已执行边界

- Prepare只从018获得合格`reconciled_absent`判决。 调用器供应独立保留了经认证的CI/intake上下文，精确的Creative模板，work/plan IDs/digests，终结处理命令ID和终端版本。 从候选 DB 的证明复制这些字段并不是一个值得信赖的拖曳程序。
- 新019是一个范围化的Controller RC读取器。 解析不可改变的合格行，匹配终端journal/selected遗存证明，当前选择的head/latest回合，准确保留正文和被接受的请求。 父 - > Attempt - > 证据 - > key/trust/store 锁遵循已有的顺序。 所有锁定都以读数结尾；返回的快照不会给予未来的签名或突变许可。
- 终端 DB 行及其记录的有效检查从不取代实际的加密。 应用程序重新验证准确的Witness DSSE字节，完整的挑战和当前外部的固定的公钥 /bundle/epoch，DB receipt/challenge新鲜度，响应body/digest，完整选择的绑定和终端时间。 后来无效的检查，无法信任，过期，不同的 CI context/plan/target 或实际的签名失败返回不准备。
- 编码器在将摘要放入`subject`之前，对保留的不可变的文物摘要验证精确的Creat模板。 资源存在显然不存在，没有发明UID。 `effectHistory`仍然是`unknown`。
- 输出在Statement/v1中未签名，带有**仅限编制**的上游：`https://example.invalid/aprime/outcome-preparation/observed-absence/v1`。 此本地标识符是版本的；它不是一个registered/published外部的VerifiedOutcomeAttestation词汇。 它的JSON Schema和金字节舰艇带有这个简介。 上游嵌入了准确的公用Witness payload/envelope，响应，receipt/window和对下一个消费者的合格证明引用。
- 有效载荷中包含固定的terminal/receipt/challenge倍，而不是核查墙壁时间。 重复成功读取了这个相同的证明产生相同的字节和SHA-256 摘要，而证明则保持了时空和新鲜。

<a id="deliberately-separate-gates"></a>

## 故意分开的大门

没有KMS，`outcome_attestation` key/bundle/epoch，DSSE结果信封，publish/CI-success API，持续声明冻结或每-Attempt表一次验证。 生产命令给它的包装器贴上`unsigned: true`标签。 请不要在准备上方签名，并称之为VerifiedOutcomeAttestation。

下一个签名切片必须重新验证判决特定证据，并在其使用网站保留CI上下文，定义单独的结果权威和完全的上游，在KMS标志前坚持一次准确接受的语句字节，在KMS errors/uncertain回复中保留相同的字节，并接受每Attempt一个经核实的信封。 保存的draft/digest或旧读不是签名能力。 离线verification/publication/revocation分布需要自己的验收测试。

新鲜性是保守的：只有在选定证据仍然是新鲜的**改为：**时才允许准备，而不只是因为一旦定稿。 一旦过期，历史的完成仍然可以通过它现有的元数据 API 读取；这个新的剖面图没有发出任何语句。 过期后的历史证明在此没有定义。

不进行终端过渡，新观察，ownership/adoption，重试，持有放行，预算退款或Kubernetes调用是通过准备完成的。 历史SQL来源 001 – 018和证据包保存完好。 读取不依赖于终端完成后现场协调员租约，并且引入了不HA/restore或时钟健康保障。

格式引用：[Statement/v1](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)和[信封层](https://github.com/in-toto/attestation/blob/main/spec/v1/envelope.md)。 使用它们的容器格式并不是Archivista/Chainloop兼容性的证据。

[原始文档](../../../../handoff/ADR-2026-11-08-OUTCOME-PREPARATION.md)
