# 依据 Pod 证据结束尝试

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

终结器读取已选中的 Pod 存在证据，针对 Create 再次核验。合格匹配才可记录 verifying → succeeded。

**如何解读结果**

终态记录表明观察到的状态。资源所有权与动作的因果归属需要另外的证据。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 身份与版本 | 操作 ID 归集同一工作，尝试 ID 区分单次执行。版本用于区分重复读取与新转换。 |
| 效果日志 | 转换记录表明数据库提交了什么。外部效果不确定时须先核对状态，再作下一步决定。 |

实现 · [service.go · Details](../../internal/aprime/application/podfinalization/service.go#L59)

检查或样例 · [check.py · main](check.py#L251)

[术语定义](../../docs/wiki/entities.zh-CN.md#attempt) · [流程](../../docs/wiki/workflows.zh-CN.md#states)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/podfinalization/check.py --help
```

<a id="record"></a>

<a id="qualified-present-pod-terminal-consumer"></a>

## 合格现货-Pod终端消费者

此选择进入阶段从 025 中消耗 `qualified_present_pod/v1` 选择，并且只生成 Create- only `verifying -> succeeded`。 这里的成功记录了独立观察的预期状态。 已签名的Pod证据仍具有未知的历史effect/causal著作权。 没有启用活动 ResourceBinding，拥有 hold/budget 发布 重试该操作，KMS，CI 成功或外部结果。

新026资格是单独的证明类型，从不重新解释遗留的Deployment帧或有效标签。 004的遗产裁决的上游部分被字面复制，并带有一个明确的前置选项，用于完成这一交易的精确的限定Pod。 History001–025来源和冻结格式保持不变。 旧的FSM，终端不可变，日记和Operation投影仍然运行。 没有旧的通用收藏终结器接受新的证明。

授权验证实际的Witness DSSE，完整的选取的binding/current头和最新的答题圆，封闭本地的v2 Pod投影，资质，当前key/epoch/deadline和独立的保留CI/intake/plan/body. 资格的实际物理集群和控制域必须匹配保留的CI披针；匹配攻击者提供的CI和DB的拷贝不足。 只创建之前没有 UID/binding 的选项；匹配说明不作为所有。 一个单独的 终结器 除了024以外，还需要能力 Controller LOGIN/OID/purpose/scope 注册。 选择器，Witness和旧读角色没有终结处理的赠款；终结器没有选择器编剧的赠款。

最终完成重新装入被接纳的父母，NO KEY UPDATE Attempt，当前request/trust，store/fence/lease 和在新的初级RC交易中选择的头部。 它重复了真正的crypto/current权威和准确的留存文本检查。 相同的稳定command/selection/proof和所有呼叫者CAS的针头仍必须同意。 限定行记录当前交易 ID；历史行不能允许再次过渡。 资格，状态，journal/projection和不可改变的回执共同承诺。 被推迟的journal/receipt FK防止孤儿资格认证；迟到的失败将所有东西都卷回。 在FK KEY SHARE之后，没有引入对UPDATE的行锁升级。

SQL 检查 元数据，当前性，拖曳引用和权限。 它没有证实Ed25519。 授权的DB证书可以在不使用Go调用的情况下调用其API，并主张虚假的DB `succeeded`；这仍然不可信元数据。 现场对抗案明确表明了这一界限。 只有合法申请才进行实际核查。 每个未来的外部证明人必须独立核查准确的生质proof/retained context/current权威；它不能信任此行或DB状态。 现有的v1结果拒绝v2。

主要和独立首脑PostgreSQL当局没有共同的原子交易。 实际的head/qualification检查在使用中新鲜；完成后这些外部当局不会对后来的变化进行租约检查。 以后没有签名许可。 即将到来的v2 freeze/sign/verification配置文件必须在自己的使用站点重新解决所有权威和判决特定证据。

```sh
aprime-pod-finalize <config.json> <retained.json> <request.json>
aprime-pod-finalization-read <config.json> <command-uuid>
```

严格的现有的Controller - 只有Pod配置提供了明确的初级和独立头像证书； Kube/signing 字段拒绝。 实际检查使用与终端交易分开的主时钟连接。 请求持有独立的CI/context，计划与command/selection/version披针；保留了精确的work/head/qualification.模板字节从保留输入中恢复，然后与不可改变的被承认的体相比。 从不信任候选人DB行的输入。 只有确认的回执被打印出来。

丢失的COMMIT 确认返回为零，即使终端交易持续。 单独的范围稳定命令读取器标记其响应历史，并返回原不可变的回执，包括在证明/head/key过期或撤销 之后。 它没有执行当前加密批准。 缺失的查找不能证明回滚；没有自动重新提交或重新开放。

单位测试使用真实的DSSE /qualification来代替明确的内存分类账和合成的公用测试夹具；它们证明没有活财产。 拥有的活跑者组成了真正的执行者v2，kind/Cilium，Pod Witness，选择器和独特的finalizer/head LOGINs。 它检查context/CAS超级会话，后写回滚，实际丢失的COMMIT，排队的issuer/competing授权，scope/OID/RC/ACL，key/head 撤销和通过实际的元数据 API错误的键字节。 一个单独的OpenSSL负检查错误的签名。 暂停钩只在`fixture/main.go`中存在。

```sh
python3 -I -B conformance/podfinalization/check.py --output <new-evidence> \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.109.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci
python3 -I -B conformance/podfinalization/mutate.py --output <new-controls>
```

来源清单和清理是强制性的。 复制源控制需要完整的GREEN - > 命名的语义RED - > 恢复完整的GREEN。 作者证据和特定检测不构成独立的acceptance/completeness.，只使用缓存的被绑定的Docker资产；不使用高山，用户集群，下载或KMS。
