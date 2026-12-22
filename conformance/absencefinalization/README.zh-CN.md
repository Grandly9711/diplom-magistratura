# 确认观测时资源缺失

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

控制器根据当前请求、目标和有效期重新核验选中的缺失证据。终结记录将尝试与该证据绑定。

**如何解读结果**

`reconciled_absent` 描述读取时的资源状态。若要重试，还须另行证明本次尝试过去产生了什么效果。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [service.go · Details](../../internal/aprime/application/absencefinalization/service.go#L51)

检查或样例 · [check.py · main](check.py#L135)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/absencefinalization/check.py --help
```

<a id="record"></a>

<a id="qualified-observed-absence-finalization"></a>

## 合格观察缺席 终结处理

作者 implementation/self-review；(中文(简体) )。 general/independent的审计仍然推迟。 [配置文件](../../docs/wiki/records/handoff/ADR-2026-11-08-OBSERVED-ABSENCE-FINALIZATION.zh-CN.md)会消耗一个当前`observed_current_absence/v1`的选择，在终端锁内实际的signature/body验证后，才产生`reconciled_absent`。

```sh
go build ./cmd/aprime-observation-finalize
aprime-observation-finalize /explicit/controller-config.json /explicit/request.json
```

Bootstrap是现存的严格的Controller观测计划，具有自己的DB mTLS特性和外部被钉住的Witness信任度。 没有库贝证书，Witness 密钥或结果符号被装入。 已关闭的预期请求包含CommandID，SelectionID，独立保留Work和当前CAS条件。 没有呼叫者选择终审判决。

授权重新验证所选准确的签名回复和工作绑定。 它的不透明授权拥有保留模板字节。 最终化开始新的READ COMMITTED交易，重新装入和锁入parents/Attempt/evidence/trust/current栅栏，重复实际验证，比较冷冻装订。 所录入的选题仍必须是最新的头，绑在同一个圆和原版的Attempt /Operation上。 目前的协调员时代可能与历史的Attempt时代不同，但召唤者必须将当前的时代钉上。

只在 017 之后安装 `018_observed_absence_finalization.sql`，只安装在自有的，quiescent 商店上。 它在整个Attempt上保留了NO的KEY的UPDATE。 在一个队列发行者获得的FK KEY SHARE后升级该锁将重新产生僵局。 READ COMMITTED甚至对直接的SQL通话也是需要的。 应用再核实后，重新使用当前准确有效的签名检查；否则，Controller断言在原子上记录。 SQL 标签不是密码。

终端交易写作Attempt state/version，现有的过渡日记，Operation投影，一个不可改变的合格缺勤记录和选定的遗留证明一起。 迟到的验证失败将一切卷回，包括新的签名检查。 Operation 使用现有预测；缺勤产量的一效应观测 failed/ReconciledAbsent.

013触发器只允许准确的新的合格reconciled_absent证明。 旧的原始收藏定稿仍然拒绝，即使选择 + 真实有效。 目前的fields_match，未知的化身，stale/newer证据和经修改的CAS不能产生这种终端授权。 不采用ResourceBinding/UID，预算退款，持有释放，同- Effect 重试，Kube突变或签名结果如下。 目前的缺勤不能证明没有发生历史影响。

成功打印了确认的数据库回执，而不是可信赖的外部证明。 Failed/lost COMMIT确认字号为回执。 通过 `read_observed_absence_finalization` 范围稳定命令搜索可恢复历史证据 元数据；缺失不能证明飞行中交易失败。 不添加自动COMMIT或Effect重试。 未来的证明书消费者必须重新核实具体判决的具体确切证据；单凭Controller DB证明就不是信任。

拥有的 Run 缓存普通 Debian Docker 配置文件没有 Alpine/downloads：

```sh
python3 -I -B conformance/absencefinalization/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/absencefinalization/mutate.py --output /new/evidence/mutations
```

分离生产工艺和符合性唯不透明授权驱动程序进行真实的Create/GET/signatures，旧的API拒绝，伪造valid/selection，pending/valid圆形更改，epoch/CAS/invalid-check更改，迟验回滚，排队发行者序列化，实际丢失的COMMIT完成和稳定的-ID恢复。 同一个SQL CAS 甲骨文被执行，一个守护符被移除，然后终端交易被回滚，功能被恢复。 Setup/build 错误不计为语义 RED。 对实际审计和保留spend/hold进行核对。

创建 success/causality，拥有 Update/adoption，完整 FW-03/FW-04，外部结果证明，观测预算，当前根分布，时钟健康，范围 HA 和数据库恢复 栅栏 仍然开放。 这一概况增加了一项合格的观察缺席判决，而不是一般的终结处理或生产接受。
