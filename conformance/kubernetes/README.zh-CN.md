# Kubernetes 更新和字段所有权

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

初次 Create 后，套件检查转为服务端应用更新的前置条件。对象身份和字段管理者共同约束允许的变更。

**如何解读结果**

核对 UID、资源版本和 API 响应。适配器测试结论适用于登记的配置及其 Kubernetes 版本。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [ownership_migration_test.go](ownership_migration_test.go)

检查或样例 · [conditional_ssa_test.go · TestB08ConditionalSSA](conditional_ssa_test.go#L48)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

三个本地测试核对所有权补丁、完整更新请求体及冲突原因的解析。要确认 API 是否接受请求，需另行开展集群实验。

```sh
go test -count=1 -v -tags b08 -run '^(TestOwnershipMigrationBody|TestFullTemplateUpdateBody|TestConflictCauseOracle)$' ./conformance/kubernetes
```

<a id="record"></a>

<a id="кандидат-conformance-b08-conditional-ssa"></a>

## 符合要求的候选人B08：有条件的SSA

执行片段，01.10.2026 **K13型机车由车主接收。 POST 创建 → 有条件所有权迁移 → 完整 SSA 更新 v1.37.0 上验证的执行：21 实案和33 下线 PASS 检查，退出 0；完整 B08 闸门未通过。** [报告和准确的文物](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-b08-k13-2026-10-01.md)包含匹配的源 哈希值 在测试环境目录前后并显示在目录之外。 之前的9直播PASS评论员来自之前的全版-SSA测试夹具。 来自审查员的最初候选人的首场直播获得了FAIL `fresh` / D1在apiserver v1.37.0上获得：[报告](../../handoff/ARCHIVE.zh-CN.md#b08-live-reviewer-2026-10-01.md)。 执行工作没有重复这一次。 这是Go标准库上的测试客户端，而不是一个可信赖的Kubernetes适配器。 它不执行Guard，注册，ResourceBinding，PEP或ObservationWitness。 依据：`handoff/POTENTIAL-BUGS-AND-GATES.md` B08/I05和[D1 选择 / D5 响应](../../handoff/ARCHIVE.zh-CN.md#review-response-implementation-b08-d1-d5-2026-10-01.md)。

<a id="точный-кандидат-запроса"></a>

### 精确查询候选人

```http
PATCH /apis/apps/v1/namespaces/<fixture-ns>/deployments/<exact-name>?fieldManager=a-prime-executor&force=false
Content-Type: application/apply-patch+yaml
```

使用**POST 收藏库**与`fieldManager=a-prime-executor`创建，不使用UID/RV，不应用逆变。 被占用的名称需要`409 AlreadyExists`。 一个单独的JSON补丁与同一管理器翻译其managedFields `Update → Apply`记录并占有复制品。 它验证了UID/RV，整个选中的录音及其操作。 选择了主资源执行器`apps/v1`，`FieldsV1`的单一记录；索引不固定，子资源记录不迁移。 `remove f:spec/f:replicas`只有在拥有自己的所有权时才被激活：在POST和迁移之间的比例表可以已经将这个字段转移给另一个管理器。 其他田地和所有者保留下来。 模棱两可的快照没有给出请求体。

更新使用上述路由，复制完整的原版测试夹具 **无副本**，更改`app`的图像，并从观测中加入UID/RV。 从GET中，仅采取先决条件：状态，managedFields，默认和其他字段不会成为意向。 测试夹具在本测试中替换了未来的授权模板；签名未被验证。

更新机构的一个例子是JSON(允许这种媒体类型的代理)：

```json
{
  "apiVersion": "apps/v1",
  "kind": "Deployment",
  "metadata": {
    "name": "<exact-name>",
    "namespace": "<fixture-ns>",
    "labels": {"b08": "<exact-name>"},
    "annotations": {"b08.example.test/purpose": "conditional-ssa"},
    "uid": "<observed-uid>",
    "resourceVersion": "<observed-rv>"
  },
  "spec": {
    "selector": {"matchLabels": {"b08": "<exact-name>"}},
    "template": {
      "metadata": {"labels": {"b08": "<exact-name>"}},
      "spec": {
        "containers": [
          {"name": "app", "image": "example.invalid/b08@sha256:<digest>",
           "env": [{"name": "SCOPE_SENTINEL", "value": "keep"}]},
          {"name": "sidecar", "image": "example.invalid/b08@sha256:<sidecar-digest>"}
        ]
      }
    }
  }
}
```

UID/RV s 发送到机体，没有通过客户端的GET进行验证。 这是未来的请求的**候选人**；与真实适配器的匹配值出现时需要检查。 [Kubernetes API 概念](https://kubernetes.io/docs/reference/using-api/api-concepts/#patch-and-apply) 描述 Apple 的创建语义，用于缺失对象。 客户端连载UID/RV. 的事实不能关闭B08。

<a id="запуск-на-явно-выбранном-одноразовом-стенде"></a>

### 运行在明确选择的可支配测试环境上

常规的`go test ./...`不包括这些直播测试：需要构建标记`b08`。 标记也运行离线 `TestConflictCauseOracle` (11 状态 测试夹具)，`TestOwnershipMigrationBody` (21 snapshot/patch 测试夹具和(或) `TestFullTemplateUpdateBody` (完整的模板没有复制品，不包括其他人的田园)。 他们不需要服务端点 PASS不覆盖直播B08。 Harness不运行集群或代理，也不读取kubeconfig，.env，或密钥文件。 准备赤腹服务机+etcd，使用[`scripts/b08-disposable-stand.sh`](../../scripts/b08-disposable-stand.sh)：`up`，`status`，`down [--purge]`。 它需要一个全新`B08_STAND_DIR`和`B08_BIN_DIR`，配有已经安装的etcd /kube-apiserver/ **真实的kubectl**。 重写 argv 的 k3s 多位元不适合校验进程所有权。 剧本以表征方式抓取/SHA-256/argv/admission/authorization版本，直接通过回转代理比较UID kube-系统。 它是测试夹具操作器，而不是生产注册。 被占领港口的故障和UID的不一致之处没有被绕过。

从寄存器的根中运行，而不同时编辑软件包。 Evidence被存储在测试环境目录的**外部**上，这样之后的清洗就不会破坏它：

```sh
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
bash scripts/b08-disposable-stand.sh status
cp "$B08_STAND_DIR/manifest.txt" "$B08_EVIDENCE_DIR/manifest.txt"
go version > "$B08_EVIDENCE_DIR/go-version.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-before.sha256"
probe_exit=0
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true \
  APRIME_B08_NO_CONTROLLERS=true GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes \
  > "$B08_EVIDENCE_DIR/probe.log" 2>&1 || probe_exit=$?
printf '%s\n' "$probe_exit" > "$B08_EVIDENCE_DIR/test-exit.txt"
sha256sum go.mod conformance/kubernetes/*.go scripts/b08-disposable-stand.sh \
  scripts/test-b08-disposable-stand.sh > "$B08_EVIDENCE_DIR/source-after.sha256"
bash scripts/b08-disposable-stand.sh down
diff -u "$B08_EVIDENCE_DIR/source-before.sha256" "$B08_EVIDENCE_DIR/source-after.sha256"
```

接收需要匹配源 哈希值，退出 0 和所有活的病例 PASS。 中间版，单独的PASS和SKIP不关闭大门。 审阅员固定[S1：停止的虚假成功](../../handoff/ARCHIVE.zh-CN.md#review-response-reviewer-b08-stand-s1-2026-10-01.md)。 实施中测试了新的散列，离线断层注入和下线：流程完成，4个端口免费。 如果信号错误或未完成的进程现在向下返回错误，则在清理时单独保存PID/state. Evidence。

离线脚本验证：`bash scripts/test-b08-disposable-stand.sh`。 它使用假的二进制和不考虑的专有程序 TERM，不听端口，也不证明是活的 B08。 您可以使用一个单独准备的带有明确kubeconfig/context的代理；其回路地址本身并不能证明后端身份或可支配状态。 合理性仍需要单独的可支配性明确批准。

没有服务端点，测试写作`B08 NOT RUN`和**SKIP**，不符合规定。 服务端点只允许字面回转IP，明确端口和HTTP，没有证书，参数，路径前缀和重定向。 运输不使用环境代理；保持-静态关闭，每一次呼叫都仅限于超时，PATCH候选者不重复。 HTTP只被选用于本地的测试夹具代用，而不是作为产品运输的NeGNU SHUE。

每一次发射都会产生一个新的命名空间 `aprime-b08-<random>`和它自己的Deployment。 驱逐仅限于：UID 创建 测试夹具 对象；无法通过标签、 强制或行动来删除已存在的 命名空间。 请求进行命名空间清理，附带UID先决条件。 在没有控制器的嵌入试验上，命名空间可能仍然终止；摧毁一次性控制平面完成它的生命周期。 如果测试中断，则创建的命名空间的名称在日志中，删除它仍然是操作员测试环境的任务。

基本测试夹具 s有复制品=0。 5个`replicas_*`控件使用2/3或默认的1；缺失的创建-验证也用默认的1创建，因为完整的更新机体不包含复制件。 这六起案件需要额外的`APRIME_B08_NO_CONTROLLERS=true`：运营商声称它是赤裸裸的一次性活鱼，没有controllers/scheduler.，没有这面旗帜它们就是**SKIP**。 在这样的测试环境 Pods上，不创建，也不运行图像。 这是一个特殊的测试Deployment，而不是生产许可列表Q3，也不是PSA录入/启动图像的证据。 命名空间 POST/fixture 删除 - 测试环境的编写权限，不添加到NeGNU SHUE中。 Deployment由POST在新的测试夹具 命名空间中创建，然后在`a-prime-executor`下迁移自己的所有权。 只有缺失控件故意使用SSA Create without UID/RV，证明了更新机构创建的有效性。 未执行Guard/Attempt，Witness和捆绑；POST不关闭I04的全部生产。

<a id="проверки-и-oracle"></a>

### 检查和甲骨文

| 机会。 | 预期结果 |
|---|---|
| 新鲜UID/RV | HTTP 200；只更改了图像 `app`，RV 已经更改；所有其他的谱，sidecar/env，UID和保护的元数据都被保存下来。 |
| 定点UID | 最终400/404/409/422；对象和RV不变。 |
| 定点RV | HTTP 409，状态理由=冲突，无原因 FieldManagerConflict；对象和RV不变。 RV由单独的UID有条件的测试夹具突变预先扩大。 |
| 失踪 | 相同的没有UID/RV的完整更新机构首先成功创建对象(201)。 控制被UID移除；与之前的UID/RV对应的原体被拒绝，下一个GET对应的404。 这将先决条件与验证错误区分开来；不再需要单独的重复missing_create_valid。 |
| `recreated` | 新的UID得到确认，替换者已迁移；旧的UID + RV给予409而不包含FieldManagerConflict，而replacement/RV被保留。 |
| `recreated_current_rv` | 旧的UID + **迁移后目前的RV替换** 给予422，原因为`FieldValueInvalid` 在`metadata.uid`上。 replacement/RV 已保存。 这是UID验证，而不是B09验证。 |
| 其他外地管理员 | 最小测试夹具 - 只应用`b08-other-manager` 共享上一个图像。 全模板更新执行器接收409，Status reason=coolity and FieldManagerConflict **图片应用，包含 b08- 其他管理器**，没有自冲突执行器；对象/RV被保存。 |
| `same_snapshot_updates` | 两种变化的更新在一个UID/RV上被冻结；第一个将图像修改为b，第二个与图像c得到的409没有FieldManagerConflict；第一个状态和RV保留。 |
| `applied_then_fresh_then_replay` | A 与以前的RV将图像修改为b； GET将图像修改为c。 两者均修改RV并保持范围。 重复被冻结的A接收409而不使用FieldManagerConflict；状态B和RV保留。 |
| `template_omission` | POST/迁移后，故意最小的应用执行器收到422。 spec/metadata/RV 已保存。 这是一个阴性对照 遗漏，未经更新机构授权。 |
| `create_already_exists` | 在占领名称上具有不同图像的第二个POST给出409 AlreadyExists。 spec/metadata/managedFields/RV 已保存。 |
| `migration_stale_rv` | 冻结补丁，然后推进RV；迁移给422，spec/metadata/managedFields/RV保存 最新消息不会传出去的 |
| `migration_stale_uid` | 在目前的RV中，不正确的UID给出了422和相同的无写甲骨文。 最新消息不会传出去的 |
| `migration_replay` | 成功迁移，然后与之前的RV 输出 422 重复原补丁；应用所有权和 /RV 对象被保留。 |
| `migration_other_manager` | 在迁移之前，另一个管理器会记录注释；迁移会保存他的字段/占有，然后更新只更改应用图像。 |
| `replicas_unscaled` | POST复制品=2 → 移转并撤销所有权 → 更新不复制品；3。 2 保存时没有缩放。 |
| `replicas_scaled` | 迁移后，测试夹具在hpa控制器下写上`/scale`：复制品=3。 更新保存3，只更改应用程序图像。 这是一个比例查询，而不是真正的HPA的工作。 |
| `replicas_scaled_before_migration` | 2 3规模在迁移前已经取消了其复制品所有权。 从字面上说，无条件从编辑中除名。 5给予422，没有记录；正确的迁移而不删除，更新保留3。 |
| `replicas_create_omitted` | 未复制的POST – 默认的1；迁移和更新保留1。 |
| `replicas_owned_omission` | **故意不安全控制：**迁移时没有复制件去除，然后更新时没有复制件给予HTTP 200，并重置2 → 1。 PASS 证明了缺陷检测，此路径被禁止。 |
| `foreign_sidecar` | 另一管理者更改侧车图像；全更新在侧车上获得409 FieldManagerConflict，配有b08-其他管理者，没有自冲突；另一人的更改和RV被保存。 |

对于每个非-2xx，客户端都会写一个原始的响应机构`reason`，`message`，和`details.causes`(如果没有字段-无效)。 [`FieldManagerConflict`](https://pkg.go.dev/k8s.io/apimachinery/pkg/apis/meta/v1#CauseType)的原因与HTTP 409分别核实：拒绝所有权不被视为 stale - RV执行。 甲骨文审视所有原因：至少一个应该给`.spec.template.spec.containers[name="app"].image`中的`b08-other-manager`打电话，任何带有`"a-prime-executor"`的FieldManagerConflict原因都会被拒绝。 对于manager/field控制，使用诊断消息和固定版本的准确的字段路径；消息文本不稳定API。 修改格式在审查甲骨文和活检前给出FAIL。 这不是一个生产分类器B09。

`fresh`是整个集的强制阳性对照。 子测试独立进行：FAIL `fresh`中单个故障的PASS不能证明先决条件。 根据第一现场报道，审查员 POST 有管理员 `a-prime-executor` — 只应用同一管理器的图像。FieldManagerConflict 应付 managedFields 所有权(D1)。 目前的候选方使用POST，单独有条件的迁移，然后完全不复制的SSA。 v1.37.0型阳性对照型机车运行时没有自冲突。 Force/fallback不包含，新的Effect不以结果未确定为模型。

403/5xx，超时，重定向，非有效响应和未经证实的控制不被接受为成功的负试验。 失败后，对spec/metadata和不可变的RV进行检查，因此检测到的竞争控制器记录也使得该案例不适合纯无写证书。 首选的是没有控制器的受控apiserver/etcd，然后是单独的类型运行。

客户在观察前后进行比较；这不是对整个历史的审计，也不是一份签名证明。 样本不将回复归类为生产NO_EFFECT，也不关闭B09。 API服务器版本由`/version`打印；admission/proxy配置和二进制版本由运营商单独固定。 ""Kubernetes"一词在报道中不能被替换。

<a id="граница-результата"></a>

### 结果的边界

甚至活的PASS也指这个机构，管理器，POST / /Update迁移历史和服务器配置。 您需要单独检查所支持的版本，真正的适配器及其范围验证器。 假的API不关闭B08；干跑不等于录音请求。

`protected`检查所有谱/保护的元数据，包括sidecar/env. `assertMigrationOnly`分别检查整个managedFields投影，只排除记录和时间的顺序：如果有的话，预计只有它自己的更新版_apply和复制版去除。 迁移失败后，managedFields被全面比较。 成功的HTTP和GET牵引装置都不是独立的Witness证据和打出的证据C5的替代品。 在核实成功迁移之前，没有计划更新生产。 未来的适配器应该检查完整的模板，默认，webhooks和录用。

带有中间删除的Create/Create，Update/Create，SQL竞争的release/dispatch，几个旧的Attempt，取消的授权，I31/DSSE和终结器在此不检查。 此切不自动包括B3，也不冻结CRD/SQL.。

投降期间出现了一个单独的[B08-ext 审查器套件](../../handoff/ARCHIVE.zh-CN.md#b08-ext-reviewer-2026-10-01.md)带有Create/Create，同时更新和真实的PSA Pod。 我们的21直播案例没有包含结果。 [独立审查](../../handoff/ARCHIVE.zh-CN.md#review-implementation-b08ext-2026-10-01.md)重现基线与-race和3个FAIL变种。 在[审阅员](../../handoff/ARCHIVE.zh-CN.md#review-response-reviewer-b08ext-2026-10-01.md)之后，[交叉核对](../../handoff/ARCHIVE.zh-CN.md#review-implementation-b08ext-recheck-2026-10-01.md)关闭了EXT-01范围甲骨文和EXT-02精确的后移体：200 Create and 200 Update rounds with -race PASS，所有4个变种的FAIL，原始和后期的K13体匹配。 B08/B3仍然开放。
