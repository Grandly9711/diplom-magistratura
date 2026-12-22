# 接收前验证发布授权

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

验证方读取冻结的 DSSE 信封与预期发布上下文，将目标与镜像绑定到独立登记的密钥。

**如何解读结果**

替换目标或密钥会被拒绝。公共验证器无启动 Pod 的能力。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 预先登记的输入 | 目标、获准镜像摘要、计划和参与者权限共同限定决定范围，应在执行前与请求操作核对。 |
| 准入记录 | 尝试或标记 ID 将决定与派发日志绑定。资源的实际状态需要后续观测确认。 |

实现 · [service.go · Valid](../../internal/aprime/application/releaseauth/service.go#L156)

检查或样例 · [check.py · main](check.py#L235)

[术语定义](../../docs/wiki/entities.zh-CN.md#plan) · [流程](../../docs/wiki/workflows.zh-CN.md#admission) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

此命令列出实验参数。实际运行请准备新的结果目录，并使用协议列出的依赖。

```sh
python3 -I -B conformance/releaseauth/check.py --help
```

<a id="record"></a>

<a id="release-authorization-checker-prototype-profile-v1"></a>

## Release授权检查器：原型配置 v1

`cmd/aprime-release-check`在将其转让给未来的授权者之前，验证了冻结字节的释放授权。 该组件与Jenkins CLI 分离执行，不访问网络，Kubernetes或PostgreSQL。 成功的结果是局部验证，而非录取，GuardDecision，AuthorizedCommand，或部署结果。

这是供进一步执行的狭义的仅限部署简介。 球场以[合同§5](../../docs/wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md)和[绑定](../../handoff/ARCHIVE.zh-CN.md#draft-adr-implementation-secureworkload-2026-10-01.md)为基础。 它并不意味着所有者接受整个K4/K12，CRD或罐头化项目。 预示URI和spec project是外交政策；项目领域不是发明的。 测试中的`example.invalid`和`example-spec/v1`只是测试夹具。

<a id="входы-и-граница-доверия"></a>

### 入口和信任边界

```bash
go build -o /tmp/aprime-release-check ./cmd/aprime-release-check
/tmp/aprime-release-check \
  --envelope /trusted/frozen/envelope.json \
  --payload /trusted/frozen/payload.json \
  --payload-sha256 sha256:PAYLOAD_HEX \
  --expected /trusted/intake/expected.json \
  --authority /trusted/policy/authority.json \
  --public-key /trusted/policy/release-public.pem
```

所有路径都是清晰的，大小有限的正则文件。 信封限于128 KiB，payload/expected 至64 KiB，authority/PEM 至16 KiB。 退出代码：`0` – 已验证(或`--help`)，`1` – 已验证失败，`2` – 参数，文件或操作员配置格式的错误。 如果您在结果输出前拒绝，stdout 将是空的。

`expected.json`来自一个信任的intake/policy提供者，无论签名与否。 一个例子在[测试夹具](../../handoff/ARCHIVE.zh-CN.md#release-verifier-implementation-2026-11-06-evidence)中。 `controlDomainID`取自经核实的ControlDomain/store注册。 `canonicalizationVersion`和`specDigest`来自上游的编码器。 此检查器不计算它们，不检查CR UID/generation，也不认证商店注册。 `artifactDigest`必须已经通过单独的ArtifactAuthorization政策进行验证；发布签名不会取代它。

`authority.json` 是单独的当前外部登记册记录：`controlDomainID`，`keyID`，`principal`，`purpose=release_authority`，`status=active`，`trustEpoch`，`notBefore`，`notAfter`，`publicKeyDigest`。 PEM仅包含PKIX Ed25519 `PUBLIC KEY`。 摘要指的是它的**原始 32 字节**，对于本条目在特定上下文的真实性，相关性和可接受性，并不是PEM/DER.呼叫者负责。 CLI读取了本地的快照；下载者签了信任包，在线的撤销和关联性注册的证明在此没有执行。 信封 `keyid`，CR 的特等，Git 作者和 Argo 状态不选择密钥。

<a id="подписанный-профиль"></a>

### 已签名的配置文件

DSSE由现有的Ed25519后端在准确的源字节上检查，没有JSON的卡通化或有效载荷重新组装。 `payloadType` 等于`application/vnd.in-toto+json`。 需要1个签名和`_type=https://in-toto.io/Statement/v1`。 一个单一主题包含一个小写`sha256` 摘要；其`name`为信息。 允许标准扩展Statement/ResourceDescriptor，包括未解释字段中的`null`。 见。 [插入到语句](https://github.com/in-toto/attestation/blob/main/spec/v1/statement.md)和[DSSE 信封](https://github.com/secure-systems-lab/dsse/blob/master/envelope.md) (中文(简体) )。

| 预选字段 | 核查和等待的独立来源 |
|---|---|
| `controlDomainID`, `canonicalizationVersion` | 与信任的 intake/store 政策完全平等；权限属于同一域 |
| `principal`, `releaseAuthorityKeyID` | 与外部钥匙完全平等__主要登记处 |
| `specDigest`, `clusterIdentity`, `namespace`, `resourceName`, `deploymentName`, `container` | 与预期的 spec/CR/target 完全平等；集群身份 - `sha256:HEX`，而非上下文名称 |
| `clientRequestID`, `sourceRevision`, `authorizationLocator`, `transportProfile` | 与摄入量完全平等；仅支持三个现有迁移图谱 |
| `intentRevision`, `configRepository` | 审计 — 小写 Git hex40/hex64；仓库身份 — 精确的许可列表从政策中 |
| `notAfter` | 未在时钟上过期；不晚于密钥有效性；加密后重读小时 |
| `action` | 仅限`deploy`； `decommission` 被拒绝 |
| `expectedDeploymentUID` | 可选的非空UID；与独立期望完全平等；缺席和意义不同 |

列出的所有字段，除可选的UID外，都是强制性的。 Predicate schema and operator JSON是关闭的：未知字段，无效，重复的成员和case/Unicode别名被拒绝。 UTF-8/UTF-16，JSON 深度 > 64和后缀值被拒绝。 `predicateType` - 完全外部绑定的绝对URI；检查器不下载其内容。 `sourceRevision`和`intentRevision`可以是不同的：配置承诺是在创建后签名的，而不是从Argo抽象中提取。 签名验证 无法证明执行Argo 同步时从哪一个承诺。

`Verified`存储脱离字节和索赔，不出口可变的审批。 每一次通话都会重新检查密码，信任纪元和时间。 CLI使用UTC壁时钟主机，并报告`checkedAt`；这并不能证明一个值得信赖的DB时钟。 该术语不通过人工10分钟截断。 未来admission/PEP在使用点需要一个一致的时钟和新的直接政策。

<a id="воспроизведение"></a>

### 复现

Python 3 和 Docker 需要与通常一样 `golang:latest` (Go + OpenSSL) 已经装入。 图像允许在不可变的图像ID中每次运行一次。 拉，Go模块接取，高山和集装箱进入网络不使用。

```bash
python3 -I -B conformance/releaseauth/check.py \
  --image golang:latest --output /tmp/release-check-new-run
python3 -I -B conformance/releaseauth/mutate.py \
  --image golang:latest --output /tmp/release-check-new-mutants
```

每个输出必须是一个新的目录。 `check.py`在Docker中收集二进制，在Python中独立形成DSSE PAE，并通过OpenSSL进行标记。 Go只接收来自非根基UID的单独只读挂载，无网络和私钥的公众投入。 28命名的病例包括2正，有效外星签名，expiry/revocation/purpose/epoch和模棱两可的JSON。 证据仍为公开测试夹具，哈希值，命令，退出代码以及JSON中的stdout/stderr。 二进制，构建缓存和私钥从可支配目录中删除。 `mutate.py`仅在源代码副本中禁用10规则；一个命名的语义测试必须实际执行和掉落。 编译错误不被视为成功。

<a id="следующий-срез"></a>

### 下一个切片。

链接检查器与上下文保存录入适配器：原子存储已校验字节和所有预期上下文，并从授权者、守护者和 PEP 带有当前 policy/time. SQL `008–009` 接受时 元数据 外部验证；此 CLI 不修改或自动发放补助金。 Fetch仍为单独的守备联系人Effect。 FW-03/FW-04 观测匹配和选择不由本节解决。
