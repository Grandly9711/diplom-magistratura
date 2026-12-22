# matching/selection执行情况简介

<details>
<summary>其他语言</summary>

[Русский](ADR-2026-11-08-OBSERVATION-MATCHING.ru.md) · [English](ADR-2026-11-08-OBSERVATION-MATCHING.en.md) · **简体中文**

</details>

<a id="observation-matchingselection-implementation-profile"></a>

根据业主的继续指示，作者执行；独立接受和一般审计仍然推迟。 这是一个保守的FW-03 / FW-04 先决条件，不能允许最终确定现有的收藏配置。

1. 将精确的定界Kubernetes响应与不变的观测v1DSSE有效载荷分开保存。 它的签名responseDigest认证了这些字节。 SQL在解剖上承认身体+已有的签名观测；消费者验证真实的签名，摘要，元数据以及独立保留的目标。
2. 期望输入是独立保留的创建模板及其精确的模板SHA-256，而不是完整的API响应散列或不透明target_digest。 后者仍是一个单独的准确的Effect范围，具有约束力。 版本的`aprime/deployment-owned-fields/v1` 上游比较了每个明确支持的创建字段：目标，所有者注释，复制品(默认为1)，selector/template 标签和单一准确的容器name/image. API-added字段均位于此上游之外；其后没有完整规格，Pod或推出索赔。
3. 没有UID是作为所有权从回执，管理器或时间戳学习的。 独立预期的UID如果供应，必须同意。 否则匹配字段会被以化身`unbound`报告；这不能建立ResourceBinding，也不能证明这个Attempt创造了对象。 缺勤仅指目前缺勤。
4. 每一次新的收集挑战都会在Attempt锁下获得一个不可改变的每-Attempt轨道。 选择只考虑上次发布的质疑，即使它没有得到答复，无效，过期或缺少体字节。 不得退缩于更古老的有利证据； observed_at，回执订购和不透明RV不订购弹。
5. 范围为Controller的读法是一致的当前轮式快照。 签名和DB 回执新鲜度在使用时检查。 结果是诊断性快照，而不是持久的许可：后期的挑战可以立即取代它。 未来的终结器必须在自己的transaction/epoch锁下重复选择。
6. 迁移016在013 – 015之后添加了身体保留和订购，而不编辑历史迁移。 安装不需要现有的 v1 收藏挑战；它不会为历史证明指派新的顺序或缺失的字节。 013禁止所有收藏性标注终端证明的禁令依然完整无缺。

初期trust/enrollment，信任的时钟健康，创建incarnation/causality，全谱卡通化，终结处理和判决特定证明仍然开放。 新读者没有Kube突变或结果标志权威。

[原始文档](../../../../handoff/ADR-2026-11-08-OBSERVATION-MATCHING.md)
