# Running Pod v2 配置提案

<details>
<summary>其他语言</summary>

[Русский](running-pod-proposal.md) · [English](running-pod-proposal.en.md) · **简体中文**

</details>

[概览](../../../README.zh-CN.md) · [模块目录](../modules.zh-CN.md)

提案规定资源模板、容器字段及 ServiceAccount 约束。其模式与示例展示当时讨论中的契约变更。

**如何解读结果**

清单固定了整个归档的哈希。实际实现及当前检查见 conformance/runningpodv2。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [profile.schema.json](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/profile.schema.json)

检查或样例 · [probe.py · main](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/probe.py#L143)

[术语定义](../entities.zh-CN.md#plan) · [流程](../workflows.zh-CN.md#admission) · [密码机制与镜像准入](../cryptography.zh-CN.md)

[原始资料](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/README.md)

<a id="record"></a>

<a id="proposed-running-pod-v2--reviewable-contract-and-probes"></a>

## 运行的Proposed 运行的Pod v2——可审查的合同和探测器

**PROPOSED, NOT ACCEPTED, NOT IMPLEMENTED IN A′.**决定：[运行 - Pod ADR](../records/handoff/PROPOSED-ADR-2026-11-09-RUNNING-POD-v2.zh-CN.md)。 这个捆绑包含一个精确的拟闭合计划，说明性old/new体，它们的[合同 diff](../../../handoff/PROPOSED-RUNNING-POD-v2-2026-11-09/contract.diff)和可运行的孤立实验。 现有的生产v1，金质bytes/hashes和签名的剖面图不变。

选取的政策：1 replica/Recreate，准确录用image/target和专用的应用运行时间SA，没有预测的token/volumes/env/command的超标，UID/GID10001，nonroot/no escalation/dropALL/RuntimeDefault/read-only根；精确的CPU/memory / 存储资源界限在计程中。 运行时间compatibility/prerequisite 注册 完全v2 release/capsule/observer/outcome 集成仍然是未来所有者批准的工程。 这些脚本无法在产品中启用v2。

<a id="actual-candidate-observations"></a>

### 实际候选人意见

- `evidence/contract-01`：允许合同和16正确签署的违禁机构；实际OpenSSL Ed25519/DSSE PAE核查在每次政策拒绝之前。 腐败签名拒绝和删除令牌选择退出是单独的控制。
- `evidence/live-01`：同一客户端签名加16个实际直接API Forbidden 案件在单独的只创建的 Mutate SA 下；恢复的外国-SA 拒绝加1个再403。 绑定除去接受外-SA Deployment 与 201 并被检测；精确还原加允许的创建工程。 一个实际的Pod与UID10001/capabilities0运行，没有检查的token/credential/socket mounts/env.源pins/cleanup真实。 这是一种自有的kind1.37/Cilium1.20.4实验，不是生产支持的Tuple或者被接受的A′路径。
- `evidence/live-02`重复了对**全部( E)**实际Pod实际/container UID/GID/nonroot/seccomp的强制比较实验，对image/pull政策，能力，escalation/root文件系统和资源域进行与所签名的理想体的强制比较。
- `evidence/v1-compat*`：孤立-复制真实的Go测试证明当前不变的v1编码器接受旧例并拒绝提议的v2机体。 在已接受的生产路径中未添加Go测试或v2 parser。

客户端拒绝覆盖令牌挂载，外国SA，root UID，privileged/escalation，hostPath，hostNetwork/PID/IPC，添加能力，秘密volume/env，未经授权的图像，resource/replica超标，外国目标name/namespace. 直接API机构是相同的密码有效测试夹具；无效的签名不替代政策测试。 有限候选的CEL安保政策被复制在有额外v2限制的明显名称下；完整的closed/default-aware服务器计划和独立运行-Pod Witness是未来的验收门。

只保留公钥 /envelopes/desired和实际对象。 私钥，突变令牌和操作员kubeconfig是麻黄的，从未挂入应用程序。 密封的测试夹具图像是公共抓痕探测器configID `sha256:e7d8f92bf1981be8e7affdf3818be610c3cd403819bc4fbacefa0961900758a7`，通过设置其公用的CMD 来衍生自现有的无证书探测器configID817846c2。 其实际进口的表单摘要，图案摘要和确切的署名体摘要，都是在每项请求的上下文中。 无人声称有发明的登记号signature/provenance。

<a id="reproduce-with-prepared-dockertool-cache"></a>

### 以准备的Docker/tool缓存重现

寄存器根的Run；使用新的输出目录和未使用的私人/24. 被绑定的Debian Go图像包括Python/OpenSSL. No Alpine/host安装或用户集群。

```sh
APRIME_PROPOSAL_ROOT="$PWD/handoff/PROPOSED-RUNNING-POD-v2-2026-11-09"
docker run --rm --pull=never --network none --read-only --cap-drop ALL \
  --user 1000:1000 --tmpfs /tmp:rw,mode=1777 \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT,dst=/proposal,readonly" \
  --mount "type=bind,src=$APRIME_PROPOSAL_ROOT/evidence,dst=/output" \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  python3 -I -B /proposal/probe.py --output /output/new-contract

# Require the declared base imageID817846c2 before building this local fixture.
docker build --pull=false --network none \
  -f "$APRIME_PROPOSAL_ROOT/running-probe.Dockerfile" \
  -t aprime-running-pod-candidate:20261109-v2 "$APRIME_PROPOSAL_ROOT"

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_live.py" \
  --output /tmp/new-proposed-pod-v2 \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --kind-subnet 10.239.99.0/24 \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci

python3 -I -B "$APRIME_PROPOSAL_ROOT/probe_v1.py" --output /tmp/new-v1-compat
```

具体体例包含精确的说明字节(没有添加新线)。 `contract.diff` 相当地印出其结构差异以供审查；它不是签名的字节表示。 独立的实验有效载荷类型认证为profile/schema/body 摘要；它不是完整的生产释放授权，也没有v1消费者接受。 一个真正的v2执行需要ADR的独立保留全发布上下文，profile/platform资格和所有者接受后默认意识到的观察门。

声明确立了作者实验的一致性，而不是独立的接受。 Full/general架构审计仍被推迟。
