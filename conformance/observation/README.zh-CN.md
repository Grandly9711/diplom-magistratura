# 独立观测 Deployment

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

见证方收到挑战值，经 mTLS 读取 Deployment 并签署快照。另一进程使用自己的数据库身份验证已存字节。

**如何解读结果**

使用结果前须核对请求 ID、时间和见证密钥。独立观测记录的是读取时的状态。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 请求与证据 | 目标及挑战值将读取结果绑定到发起快照请求的工作，二者均应与独立保存的预期核对。 |
| 字节与摘要 | 摘要标识精确内容。签名和公钥登记决定谁有权针对该用途证明此内容。 |

实现 · [service.go · NewCollector](../../internal/aprime/application/observation/service.go#L205)

检查或样例 · [check.py · main](check.py#L179)

[术语定义](../../docs/wiki/entities.zh-CN.md#witness) · [流程](../../docs/wiki/workflows.zh-CN.md#proof) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/observation
```

<a id="record"></a>

<a id="observationwitness-профиль-сбора-v1"></a>

## ObservationWitness：v1的收藏简介。

`aprime-witness`处理一个请求：通过mTLS读取准确的Deployment，签下挑战和实际的快照 Ed25519/DSSE，在解剖上将payload/envelope存储在PostgreSQL中。 `aprime-observation-check`是一个单独的Controller进程，具有自己的DB身份；它读取保存的字节，用收到的DSSE后端和外国密钥Witness检查，然后记录结果。 它是Controller的一部分，而不是一个完整的Controller /Executor或部署周期。

简介并不声称与意图相符。 来自Effect的`declaredTargetDigest`不等于SHA-256 HTTP - 答：FW-03是开放的。 存在给`unavailable`，准确的Kubernetes `404 Status/NotFound` - `currently_absent`。 TLS，超时，重定向，`403`或`5xx`错误不给出快照。 UID，creationTimestamp，resourceVersion和管理人员被签为事实；他们不能证明一个对象发送执行者的原因或归属。

FW-04开机。 签字经核实后可明确声明证明；证明不是自动选择的。 `013_observation_bytes.sql`区块终端 终结处理 **配置文件**，包括没有字节字符串的遗迹形状的证明。 公用旧`submit_evidence`不接受新剖面图；历史剖面图保留其API。 特权经营者留在此边界之外。

<a id="запуск-и-конфигурация"></a>

### 发射和配置

```sh
aprime-witness --config /run/witness/config.json --request REQUEST_UUID
aprime-observation-check --config /run/controller/config.json --verification VERIFICATION_UUID
```

所有文件和权限都由操作员设定。 Witness只收到其私钥，Overgy客户端证书和DB证书。 Checker收到公众信任的bundle/root和另一个DB证书。 如果您拥有WitnessPrivateKey或Kubernetes证书，则失败。 KUBECONFIG，SA令牌，系统CA和代理都不使用。 非空的`PG*`变量被**在此之前** parser pgx拒绝，这样libpq service/pass文件就不会成为额外的配置通道。 一个过程是连接一个，请求一个，最后期限30 s，不重试。 失去提交回复需要读取请求；不允许重复Effect。

配置字段名称依赖注册，应该与示例完全匹配。 重复的密钥在任意关卡，Unicode/case别名，`null`和不正确的UTF-8在公钥和连接之前都会被拒绝。 可选字段被跳过；字段顺序，空格，以及JSON的准确名称的逃逸不受限制。 配置仍然是可信任的操作员输入：严格分析不会验证其来源。

配置表单 Witness( 值被运算符替换；这里不给出秘密 )：

```json
{
  "Purpose": "witness",
  "Scope": {
    "StoreID": "00000000-0000-0000-0000-000000000001",
    "ClusterID": "00000000-0000-0000-0000-000000000002",
    "Namespace": "test-ns",
    "Deployment": "test-app",
    "Container": "app",
    "EndpointDigest": "sha256:<SHA256 канонического HTTPS origin без / в конце>",
    "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf API server>"
  },
  "TrustFile": "/run/witness/trust.json",
  "TrustDigest": "sha256:<SHA256 всего DSSE bundle>",
  "RootPublicKey": "/run/witness/operator.pem",
  "WitnessPrivateKey": "/run/witness/signing.key",
  "Database": {
    "Address": "127.0.0.1", "Port": 5432, "Name": "owned", "User": "witness_login",
    "TLS": {
      "CAFile": "/run/witness/db-ca.pem", "CertificateFile": "/run/witness/db.pem",
      "KeyFile": "/run/witness/db.key", "ServerName": "db.example.test",
      "LeafSPKIDigest": "sha256:<SHA256 DER SPKI leaf PostgreSQL>"
    }
  },
  "Kubernetes": {
    "Endpoint": "https://127.0.0.1:6443",
    "TLS": {
      "CAFile": "/run/witness/api-ca.pem", "CertificateFile": "/run/witness/kube.pem",
      "KeyFile": "/run/witness/kube.key", "ServerName": "api.example.test",
      "LeafSPKIDigest": "sha256:<тот же pin, что Scope.LeafSPKIDigest>"
    }
  }
}
```

Checker使用`Purpose: controller`，相同的外部Scope/Trust披针及其数据库，没有Kubernetes/WitnessPrivateKey.字段，服务端点是明确指定的。 数据库返回摘要和标识符，而不是URL或证书。 由1个IP PostgreSQL支持，不带DNS/fallback. 两种连接都需要TLS 1.3，正常的链/名/期检查和额外的叶子SPKI pin。 旋转是一个新的配置。

Trust back - DSSE with `payloadType=application/vnd.aprime.witness-trust.v1+json`，由单独的操作员Ed25519密钥签名。 外部则固定root 公钥和SHA-256 **什么都行，你这帮混蛋**捆绑。 有效载荷 - 舟子结构 - JSON 从`observationcrypto.TrustDocument`：版本`aprime-witness-trust/v1`，UUID KeyID，`purpose=observation_witness`，Base64 原始公钥，Epoch，NotBefore/NotAfter. 它是一个单键的离线剖面； KMS/HSM，在线发行和撤销根没有执行。 密钥文件不能保护根节点。

签字观察使用不同的payloadType：`application/vnd.aprime.observation.v1+json`。 v1的加农编码是一个带有UTC RFC3339Nano，定义的字段顺序和Go逃逸的具体的JSON Message/Challenge/Snapshot；核查需要字节重排。 这不是一个 JCS 摘要 想要的光谱。 通用DSSE规则执行通过的后端。

<a id="повторение-проверок"></a>

### 重复检查

需要吗？**预安排** Go >= 1.26，Docker，OpenSSL，Python，模块缓存，PostgreSQL 18 图像和高朗：1.26。 Runner没有安装任何设备：`GOPROXY=off`，`GOSUMDB=off`，`GOTOOLCHAIN=local`，Docker `--pull=never`已经存在图像的ID。 当前本地缓存：`/tmp/aprime-pg-modcache`，Go：`/usr/local/go/bin/go`。 需要新的输出目录。

```sh
python3 -I -B conformance/observation/check.py --unit --postgres --output /absolute/new-output
```

根据06.11.2026所有者的决定，允许制作实际的普通官方Docker图像；4。 阿尔卑斯山没有被使用。 图像的选择有明确的定义：

```sh
docker pull postgres:latest
docker pull golang:latest
python3 -I -B conformance/observation/check.py --unit --postgres \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-latest-output
```

在创建测试环境之前，跑者先检查**两者**本地图像，在报告里捕获图像ID和RepoDigests，然后用`--pull=never`在ID上空运行容器。 缺少的进程图像无法创建 PostgreSQL。 /pull的制备由操作员单独进行；重新移动标记不会改变已经选中的图像 ID。 PostgreSQL目前仅限于主要18。 旧的`postgres:18` / `golang:1.26` 值仍为默认值，以重复以前的配置。 过程图像必须包含`go`，`sh`和`cat`；经核实的可执行配置文件使用官方的Go图像。 容器内的Go版本与主机编译器分开写。 这是一个新的核查环境；旧的证据没有被改写。

`python3 -I -B conformance/observation/test_images.py`在没有真实的Docker的情况下检查准备：丢失图像时失败，在许可可变标记后启动保存的ID。 这些检查也包括在`--unit`中。

`--unit`运行着race/TLS/parser/crypto/application检查，以及6个Go变种在单个副本上。 `--postgres`创建了拥有的PostgreSQL 18，建立了历史输入和001 – 013，测试SQL的录取和变异资格，然后运行**单独的容器**中真正的Go二进制比mTLS PG，并明确测试HTTPS API。 OpenSSL 检查正签名。 Controller - key，一个异形的payloadType和一个修改过的签名在数据库中给出了`invalid`。 带有故意不正确的字节的SQL-only 测试夹具 `valid`只单独用于SQL 守护甲骨文；不被认为是密码学的结果。

Kind模式为06.11.2026 - 在通常的Docker图像上测试PostgreSQL 18.6和Go 1.27.3，类型为v0.33.0/node v1.37.0和kubectl v1.37.1。 内部IP节点的清晰Linux剖面使用：

```sh
python3 -I -B conformance/observation/check.py --kind \
  --kind-bin /absolute/kind --kubectl-bin /absolute/kubectl \
  --kind-subnet 172.30.221.0/24 --kind-internal-endpoint \
  --postgres-image postgres:latest --process-image golang:latest \
  --output /absolute/new-kind-output
```

飞行前需要一种v0.33.0和现有的`kindest/node:v1.37.0@sha256:a1ed56cfb0e7b93589bdf97c8cd566405a265939e3620fc4f5de89adff580ae5`图像。 如果没有图像可用，则退出2 **提前处理** PG/cluster，不下载。 在可用的情况下，使用局部图像ID和一个单独的内部Docker网络。 `--kind-subnet`是强制性的：操作员选择一个未占用的私人IPv4 /24；这个例子在运行的机器上是免费的。 只有测试环境网络改变。 它的网关通过自己的节点只读 `/etc/hosts`固定：这消除了入口类型中没有内桥默认路线的空DNS IP。 Docker守护进程，主机DNS和现有网络的设置不变。

Docker 26不从这个内部网络发布一个API端口。 在清晰的`--kind-internal-endpoint`配置中，唯一可探测的种类错误是控制飞机准备后最终输出外部的kubeconfig。 她的退出1和原因在报告里保留下来。 其他错误仍然停止运行。 要工作，您要导出您自己的内部 kubeconfig；地址仅取自所需的 image/cluster 标签 / 网络的精确活的 Docker 节点，然后独立检查 TLS，`/readyz`，服务器版本，RBAC 和 apiser 审计。 服务端点在挑战发布前被固定，仍然是Witness配置中唯一的一个。 这是一个单独的审查配置文件；这里没有说明一个成功的股票`kind create`的回转出口。

如果节点图像缺少内置的Kubernetes图像，发射时应当下降，而不是泵出。 Kubeconfig/CSR/namespace / 集群只属于测试环境；所有者的工作进程kubeconfig是不可读的。 真实的5个RBAC 403，精确的GET URI，两个观测结果的签名/核查，以及特定内部剖面中通过的清理。 工作负荷复制品为零；运行Pod/效果并不能证明这一点。 结果和剩余边界为[06.11报告](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-observation-docker-2026-11-06.md)。

运营商证书，私钥和TLS密钥在清理中被移除，二进制文物和私人国家目录不包含在交接中。 报告和核实的确切面积在[发件](../../handoff/ARCHIVE.zh-CN.md#handoff-implementation-witness-runtime-2026-10-28.md)。
