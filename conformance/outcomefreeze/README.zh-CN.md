# 冻结结果字节

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

控制器验证观测缺失证据及密钥授权后，保存 Statement 原始字节和签名输入摘要，供签名方稍后读取。

**如何解读结果**

回执表明数据已持久化。是否已签名，需要核验已签发的信封。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · Details](../../internal/aprime/application/outcomefreeze/service.go#L92)

检查或样例 · [check.py · main](check.py#L171)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/outcomefreeze/check.py --help
```

<a id="record"></a>

<a id="outcome-authority-and-payload-freeze-before-kms"></a>

## 在KMS之前产生结果授权和有效载荷冻结

`aprime-outcome-freeze <config.json> <request.json>`认证合格观测缺失证明和单独根基的`outcome_attestation`权威，然后在PostgreSQL中冻结精确的语句字节和payload/DSSE-PAE 摘要。 成功 stdout 是确认的存储 回执。 引用KMS不是签名或权限；这个二进制没有KMS能力。

仅在自有的 Quescent 商店上安装 019 后安装新的 `020_outcome_authority_freeze.sql`。 老年迁移sources/evidence不变。 拥有者拖带创建专用LOGIN，授予`pipeline_outcome_security`，并将其实际的OID 和范围注册为只有拥有者使用的`outcome_security_principals`。 Controller，Witness，执行器和历史事件应对器没有获得这种能力。 元数据管理层的API是：

```sql
SELECT pipeline_api.set_outcome_authority(
  expected_revision, policy_json, exact_policy_dsse_envelope, root_public_key_digest);
```

它需要精确注册的LOGIN/OID/scope和下一次修订CAS，强制执行rotation/scope change/revocation的只结果时代的预发，并且永远不恢复被撤销的关键材料。 DB在结构上将策略绑定为封装；它进行**没有**验证根签名。 运行时间在它的外部根下分别检查真实的DSSE。 提供假的主动镜像不能放弃加密。

`observation.FreezeConfig`包含`Observation`(现有的Controller - 只配置，没有Kube/Witness的证书)和`Authority`：

- `File`，`RootPublicKey`：准确的公开签名政策和Ed25519公共根文件；3。
- `Anchor`: AuthorityID, ScopeID, ControlDomainID, BundleDigest, RootKeyDigest, MinimumEpoch, MinimumRevision, RootNotBefore, RootNotAfter. 根公共字节只从被绑定的公根文件中加载；数据库行不选择它。

生产根必须与Witness根和私钥不同。 政策v1包含精确的目标范围，purpose/status，分离的epoch/revision，不可改变的提供商key/version参考和P-256公共SPKI/digest.支持套件是`ecdsa-p256-sha256-asn1-der`。 Public SPKI是独立于其标签进行解析和检查的。 未来提供商GetPublicKey/signature通信在此不测试或执行。 Root/envelope的针头和地板由外部供应，没有自动fetch/rotation回落。

请求为`outcomefreeze.Expected`：稳定CommandID+`Outcome`，独立保留的`outcomepreparation.Expected`。 在检查DB证明之前先进行Retain CI/plan/work。 Bootstrap 恢复其JSON-omitted 意向。Template from Results。Work 跳跃，而不是从候选行跳跃。 在创建连接之前精确的解析拒绝 ambiguous/unknown/null 输入。

飞行前会产生私人不透明的提议。 Commit重新获得RC parent/proof / Witness /authority锁，并重复实际的root/Witness/body/CI验证。 它必须获得相同的字节。 第一次信息issuedAt通过承诺保留；以后处理再利用所节省的时间。 同时进行的飞行前可能选择不同的时间：一个有效载荷获胜，相互冲突的字节拒绝。 Re-read/recheck是明确的，没有自动重试。 平等重播后返回规范第一个CommandID，没有新的payload/audit事件。

`read_frozen_outcome(attempt_id)`在丢失的COMMIT回复后，包括expiry/revocation.之后，恢复了准确的历史字节。它没有给予当前核查或签名许可；缺失并不能证明飞行中的承诺是无效的。 准确的DSSE PAE中的有效载荷，原始载荷SHA-256和SHA-256分别受到SQL的独立限制。 第一个有效载荷和审计事件是原子式的和不可改变的，每Attempt。 1 MiB 签名- profile 绑定是明确的；只准备允许更大的输入。

[`statement.schema.json`](statement.schema.json)定义了有界的全观测缺失的上游。 黄金有效载荷和单独的payload/PAE 摘要在[`../observationmatch/testdata/`](../observationmatch/testdata)中。 结构化schema测试使用现有的本地关键字检查器，而不是完整的第三方JSON Schema引擎。 所有cross-field/crypto/time/currentness规则都需要实际应用和PostgreSQL检查。 仅准备的金字节不变。

Run 带有缓存的普通 Debian Docker，无高山：

```sh
python3 -I -B conformance/outcomefreeze/check.py --output /new/evidence/live \
  --kind /explicit/kind --kubectl /explicit/kubectl
python3 -I -B conformance/outcomefreeze/mutate.py --output /new/evidence/mutations
```

现场跑者拥有一次性PG/kind，不同角色，实际签名的执行者Create/Witness 404和终端证明。 它检查假根活性元数据，SecurityOperator scope/OID/CAS/epoch，飞行前旋转，审计晚期回滚，真实屏蔽同步承诺，精确replay/time，排队权威改变，不再生，SQL语义冲突变异，结果revoke/restore拒绝，正常生产先写，真实后端COMMIT-loss恢复。 运行时表ACLs/isolation，未改变的终端proof/use/hold/budgets和准确的Kube审计被检查。 工作负荷使用复制品=0，无Pod /image pull/rollout证据。 仅保留公开协议bytes/roots/logs；没有私钥或kubeconfig。

未执行KMS呼叫，签名结果，接受信封表，发布或外部CI成功。 未来的签名人必须独立地对当前权威和判决特定的proof/CI上下文进行重核，对照保存的精确字节，在KMS重试时从不信任一个DB row/receipt或再生有效载荷。 根旋转可以留下一个旧的被冻结的Attempt未签名；替换需要单独接受的协议。 历史NO_EFFECT，ownership/Update，retry/refund/hold发布，全FW-03/FW-04，钟健康，根分布和HA/restore保持开放。

[作者决定和下一个边界](../../docs/wiki/records/handoff/ADR-2026-11-08-OUTCOME-AUTHORITY-FREEZE.zh-CN.md).
