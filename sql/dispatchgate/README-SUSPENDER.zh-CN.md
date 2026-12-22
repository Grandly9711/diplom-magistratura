# 派发暂停角色

<details>
<summary>其他语言</summary>

[Русский](README-SUSPENDER.md) · [English](README-SUSPENDER.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

该迁移在基础 gate 上增设独立的暂停角色，其操作只影响指定范围的准入状态。

**如何解读结果**

须按记录的顺序应用迁移。应在一次性数据库中用指定角色登录核验权限。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [002_suspender.sql · aprime_gate.require_suspender](002_suspender.sql#L27)

检查或样例 · [roles.sql](roles.sql)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --help
```

<a id="record"></a>

<a id="к24-отдельная-роль-для-suspend"></a>

## K24：暂停的单独角色

执行切片超过`001_gate.sql`和SR-02...05。 旧的SQL/runner被保留；它是添加剂符合迁移，而不是生产操作-储存的推出。 代表业主进行了作者自评。 共同承诺由所有人授权。

一次性测试环境的操作员将`roles.sql`，`roles_suspender.sql`一次应用到服务器，然后在每个新的数据库中——`001_gate.sql`和`002_suspender.sql`。 重复迁移失败，运行时间失败。 现有的平台证书不再有EXECUTE悬浮；探测器接收单独的LOGIN，目的悬浮器，以及准确的suspender_clusters记录。 API平台的其余部分被保存下来。 没有运行时间注册或发放许可证，这个SQL没有执行。

aprime_gate_suspender只拥有USAGE API schema和EXECUTE suspend_untrusted。 私人tables/helpers，DML/DDL，dispatch/consume/close/refuse/roster/generation和platform/owner角色没有。 SESSION_USER 目的不正确，没有映射或只是另一个集群得到PGA03。 集团成员不取代注册。 平台和执行器在暂停时接收42501。 内核中没有Abort/Resume/requalification；添加这种API应保留EXECUTE悬浮禁用，并单独通过接受。

中止条目仍为`(store UUID/schema/canon, physical UUID, request_id, observation jsonb)`。 观测-v1：

```json
{
  "schema_version": 1,
  "physical_cluster_id": "00000000-0000-4000-8000-000000000002",
  "endpoint": "https://cluster.example:6443",
  "expected": {
    "kube_system_uid": "expected-uid",
    "spki_sha256": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "incarnation": 1
  },
  "observed": {
    "kube_system_uid": "observed-uid",
    "spki_sha256": "sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "incarnation": 1,
    "error": null
  },
  "mismatch": "tls",
  "observed_at": "2026-10-16T00:00:00Z",
  "session_ref": "caller-session-reference"
}
```

该版本为JSON编号1。 UID 是非空的不透明字符串 SPKI是一个下型的病例sha256，带有64六；化身是一个正大字形的JSON数字。 Timestamp – UTC日期/时间配置 RFC3339 精确到6字符，时钟 00..。23和分钟/秒 00..。59；此配置中的跳跃-秒形式不支持([RFC 3339 §5.6–5.7](https://www.rfc-editor.org/rfc/rfc3339.html#section-5.6))。 服务端点 拒绝空格，credentials/query/fragment；它是一个表单检查，不是 URL/roster 验证器。 观察值只有在非空错误的情况下才能无效；例如，TLS不允许读取UID/incarnation. TLS错误，并且使用相同的SPKI(例如，另一个握手失败)。 赤旗，无字段，类型错误，他人的物理UUID或完全匹配的报告没有出错——PGA01没有部分效果。 保留了更多的诊断领域，没有赋予权利； 测试中的gate_version_observed显示的是过时的快照。

大门版本，名册版本或当前化身上没有CAS，也没有年龄截断：旧证书没有丢弃。 期望字段来自认证的呼叫者快照，但registry/verifier缺失。 SQL检查结构与不匹配，而非网络真实性或新鲜性。 K24接收到DoS俘获的探测器。 endpoint/TLS证书和本地的PEP拒绝仍为TARGET。

存储pin/profile和独家门锁被持有给呼叫者COMMIT。 Incident/history/active-ref/request-id，qualification/recheck，hold/use和不可撤销许可保留SR-05/K22规则。 仅更改闸机版本，中止状态不会改变admission/roster/incarnation.，重新检查错误会回滚整个过渡。 新角色不开门。

LOGIN 测试夹具有lock_timeout = 2s  ⁇。 55P03不确认关闭；呼叫者必须安全存储等待的request_id/observation，并重复到确认的COMMIT/receipt. Exact replay不会重复事件。 许可时间过晚；重复中止不会给出新的消费或HTTP重试。 没有持久的queue/adapter。 Commit的剖面护卫仍然是防止诚实适配器错误的防护；而著名的SET CONSTRAINTS绕行没有被取消。

```sh
python3 -I -B conformance/dispatchgate/postgresql/check_suspender.py --output <новый каталог>
```

跑者使用从前一个跑者处固定的PostgreSQL型(英语：18.6 Docker 摘要)，没有/host挂车的网络/端口，并有单独的LOGIN和强制清洗。 13新病例 14语义变种 35在新迁移后之前的兼容情景。 7个旧的平台检测器案例被明确替换：不匹配，打字观察，scope/purpose，承诺剖面，回执和超时通过新角色验证。 旧的跑车42/26被单独存储，并检查原内核。 套件计数器不等于充分登记或B3的证明。

[规格 编。 6](../../handoff/ARCHIVE.zh-CN.md#dispatch-gate-store-boundary-implementation-2026-10-15.md), [报告](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-dispatch-gate-suspender-2026-10-16.md).
