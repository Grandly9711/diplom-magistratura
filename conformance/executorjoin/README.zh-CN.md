# 关联准入与执行

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

实验将已准入工作从授权和 Guard 推进到 SQL 准备、预留、标记及消耗许可。被测试的 Create 使用原计划和会话配置。

**如何解读结果**

操作、尝试和预留 ID 必须属于同一份工作。各次已提交写入和 API 响应应分别核对。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [015_executor_dispatch.sql · aprime_gate.lock_admission_bridge](../../sql/operationstore/015_executor_dispatch.sql#L22)

检查或样例 · [check.py · main](check.py#L337)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/executorjoin/check.py --help
```

<a id="record"></a>

<a id="admissionguard--executor-pep"></a>

## Admission/Guard — 执行者 PEP

在`sql/operationstore/015_executor_dispatch.sql` 中创建唯一符合的桥。 它与实际被承认的001 – 014工作一起发送001 + 003，而不是运营商创建的合成preparations/reservations. 这是一个自有的可支配配置，而不是每个NeGNU SHUE的变体的生产升级或接受。 一名作者执行并进行自我审查；所有者推迟general/independent审计。

之后的[创建配置文件](../executorkind/README.zh-CN.md)对实际的Kubernetes运行相同的运行时间和SQL，分别拥有客户资格，RBAC和静态实验室的录用范围政策。 该跑者保留其回转API目的；它不通过关联获取Kubernetes证据。

<a id="authority-and-lifecycle"></a>

### 权威和生命周期

运算符 注册 仍然清晰：匹配存储 UUID，有条件的操作台图绘制 `canon-v1` 转到闸门整数版本 1、已登记的有形组群、目标成员、 Open/profile 资格认证，生产者 LOGIN/OID 备注a **单独** 执行器 LOGIN/OID. `dispatch_lanes` 安装时为空。 没有旧的准备是合格的，也没有运行时间API创建注册，成员或Open。

1. 现有真实的Go Authorizer/intake/Guard对照当前外部政策验证冻结释放的DSSE和独立保留上下文。 现有的SQL API创建了不可改变的计划，效果，每Attempt会话和Guard。
2. 一名范围协调员为会议印发的证书摘要作标注，并为每次承认的意向修改一次限定attempts/contact插曲提供资金。 确切的供资重新尝试无法补充或延长其最后期限。 会话捕捉仍然是PEP政策和实际TLS独立检查的断言；生产注册既不是DB摘要，也不是协调电话。
3. `reserve_admitted_dispatch`认证了制片人LOGIN/OID，并从实际被录入的行获得完整的命令。 呼叫者提供参考文献，从不替换Context/template/plan/digests/Guard/target/owner/session. 1尝试和1个Kubernetes接触器，在解剖学上保留了真正的`proposed → reserved`步骤，闸门准备和执行器针。
4. 一个明显的执行器使用带有外部的store/cluster披针的`CommitAdmittedMarker`。 在一个确认的初级交易中，它重复直播检查，保守地使用两种保留，承诺真正的`reserved → executing`/`may_have_been_sent`，以及记录门标记/未使用/持有/关联。 Raw Gate 标记是除可信任的桥梁定义器外的仅所有者。 Marker replay return 元数据，并且从未授予一个发送。
5. 现有的PEP在另一个主要交易下消耗一次。 结合的门快照验证了实际被承认的Attempt，当前head/Operation，不可变装，Guard/observation/session/lease/epoch/release披针和完整的reservation/counter套。 强制真正的release/artifact签名和精确身体检查再次运行。 后-COMMIT和后-TLS重新检查使用这个相同的加入的快照，而不是仅冷冻的门投影。
6. 运输完成现有的一个精确的mTLS Deployment POST。 复制，重播，重定向，重试和倒置不能获得第二次调用。 答复元数据没有最后确定结果或创建ResourceBinding。

预算配置文件为这个 Create 收取了一次尝试和一个**Kubernetes** 联系人的费用。 DB的电话是控制飞机检查，而不是这些联系费。 衡算台必须等于规定的完全保留，限额必须与不可改变的协调员赠款一致。 不允许运行时间直接DML。 在写头标记上花费时，故意高估了HTTP之前拒绝的引用；此片没有release/refund API。 Elapsed/cost/route预算，冷却和全面回收政策仍然开放。

SQL锁定单是门store/parent/claims → 意向头 → Operation → 计划 / Attempt → binding/trust/session → 预算，通过自有交易持有。 私人的门主锁助手在`pipeline_owner`中保留了UPDATE对门identity/parent的权利。 此桥延伸了信任的NOLOGIN定义器的交叉schema权限；它不授予executor/producer LOGINs。

写-头标记后，010正确投影Operation到`indeterminate`。 新的私人发送尝试检查重复了当前执行Attempt的权限；旧的API仍然需要主动录用。 它从不重开Operation，创造新的Effect或者将不确定性作为NO_EFFECT处理。 现有取消的保守主义拒绝门协宿遗迹；合并取消，分类和放行是分开的工作。

<a id="reproduce"></a>

### 重现

需要缓存普通Debian `golang:latest`和`postgres:latest`图像以及`/tmp/aprime-pg-modcache`中的go.mod/go.sum的精确模块。 不接受拉力，高山，外部的DB 服务端点或kubeconfig。 标记被解析成图像 ID。 每个输出目录必须是新的。 明确选择已知未使用的私人 /24。

```sh
python3 -I -B conformance/executorjoin/check.py \
  --output /tmp/joined-pep-evidence --subnet 172.30.223.0/24
```

该立面在拥有的PostgreSQL 18 Docker实例上有两个内核。 单独的非根式只读 Go流程使用授权程序，摄取，守护和执行器客户端证书。 Producer/coordinator的调用通过拥有的容器的本地测试牵引装置使用真实的LOGIN-scoped SQL API；而本地路径不是mTLS的证据。 DB留在内部的Docker网络上，没有公布的端口。 PEP使用其显式的私家DB IP，以及主机网络中自有的回转Python mTLS API。 API为**不为Kubernetes**。 实际客户端证书与OpenSSL release/artifact 签名密钥不同，该密钥从未输入运行时间 mounts/evidence.

后-TLS 撤销 甲骨文需要完成验证的mTLS接受，在拥有的PG语句日志中的新的客户端快照查询**之后** SNI钩，一个消耗的用途，零HTTP。 因此，不相关的TLS握手失败不能构成最后的PEP拒绝。 拥有的测试 - PKI断层代理在标记时分别将后端的COMMIT完成并消耗阶段；它不是MITM的证明。

两种可选语义控制在经过一个完整的正路径后，故意返回带有命名为`AssertionError`的1出口：

```sh
python3 -I -B conformance/executorjoin/check.py --output /tmp/join-link-red \
  --mutant link --case attempt --subnet 172.30.224.0/24
python3 -I -B conformance/executorjoin/check.py --output /tmp/join-budget-red \
  --mutant budget --case budget --subnet 172.30.225.0/24
```

这些更改只安装在新拥有的看台上的SQL字符串。 预期诊断为`actual-attempt-bypassed-PEP`和`actual-budget-bypassed-PEP`，禁止向拥有的API请求。 设置，编译，超时或无关的失败从不计为检测。 寄存器中的源 SQL 不变。

<a id="boundaries"></a>

### 边界

这只取代了明确015配置图中的preparation/reservation代位。 隔离门跑者保留了最初的目的。 历史SQL 001 – 014，调度门 001 – 003 和以前的证据保存完好。

运算器当前政策文件，物理enrollment/qualification，时钟健康以及缺席目标飞行前是测试夹具。 已签署的信托捆绑装载、生产Controller /CRD/Argo摄入量、实际Kubernetes/RBAC变异量和全额预算仍然开放。 准确完整的JSON体貌图案和自定义文物许可保留了[第一个PEP 切片的极限](../executor/README.zh-CN.md)；在核实的Witness /binding和FW-03/FW-04.之前，它们不执行JCS或OCI provenance/transparency. 拥有的SSA/adoption 中止；没有声称完整的服务器侧栅栏或精确的即时效果；晚期的撤销仍然需要独立调节。
