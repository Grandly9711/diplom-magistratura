# NeGNU SHUE的传输机密性、镜像发布者与结果签名

<details>
<summary>其他语言</summary>

[Русский](cryptography.ru.md) · [English](cryptography.en.md) · **简体中文**

</details>

[首页](../../README.zh-CN.md) · [实体](entities.zh-CN.md) · [模块](modules.zh-CN.md)

一次发布涉及三个问题。有人可能保存今天的流量，镜像仓库可能提供其他发布者的镜像，读取方也可能收到未经授权的签名方出具的报告。每个判断都有独立的信任输入和观测结果。

| 问题 | 决策方 | 可观测结果 |
|---|---|---|
| 今天的会话记录将来能否被解密？ | TLS 1.3 客户端和服务器协商密钥交换组 | 两端完成握手后的协商组和服务器 GET 次数 |
| 即将运行的镜像由谁发布？ | 目标 Kubernetes 准入策略核验仓库证据和发布者身份 | 分别提交受信签名、未签名及其他发布者签名的镜像所得的三个 API 决定 |
| 谁证明了观测结果？ | NeGNU SHUE公共验证器将签名 Statement 与独立保存的请求核对 | 退出码、信封及有效载荷摘要、`AsOf`、`CISuccess` 和 `CurrentTrust` |

[传输](#tls) · [OCI 准入](#image) · [密钥与报告](#signature) · [复现](#reproduce)

<a id="tls"></a>

## 会话机密性

ML‑KEM 用于建立会话密钥。混合组将它与经典密钥交换结合。在端点可信的前提下，这一机制用于抵御记录今日流量、日后尝试解密的威胁。证书用于认证通信方。证书链、主机名、有效期和固定公钥的核验与协商组选择同时生效。[客户端选项](../../internal/aprime/adapters/securetls/config.go#L95) · [Go TLS 协商组](https://go.dev/src/crypto/tls/common.go)

在指定服务的客户端 TLS 配置中设置 `"RequireHybridKeyExchange": true`。省略此字段会使用 Go 默认的协商组策略。在 Linux 环回 mTLS HTTPS 服务上，测试经实际的 `PodFeedConfig.Open → Fetch` 入口和直连配置发起请求。用例之间调整服务端提供的组与客户端开关。客户端记录握手结果，服务器在 HTTP 处理程序读取协商组。成功响应的两字节正文为 `{}`。[传输测试](../../conformance/truststatedelivery/handshake_test.go)

| 读取方策略 | 服务器提供的组 | 客户端与服务器记录 | GET 次数 | 客户端正文字节 |
|---|---|---|---:|---:|
| 默认 | X25519MLKEM768 | X25519MLKEM768 | 1 | 2 |
| 默认 | X25519 | X25519 | 1 | 2 |
| 强制混合 | X25519MLKEM768 | X25519MLKEM768 | 1 | 2 |
| 强制混合 | SecP256r1MLKEM768 | SecP256r1MLKEM768 | 1 | 2 |
| 强制混合 | SecP384r1MLKEM1024 | SecP384r1MLKEM1024 | 1 | 2 |
| 强制混合 | X25519 | 客户端记录握手失败 | 0 | 0 |

最后一组中客户端已进入 TLS。日志中的组值为零，表示没有记录到成功握手。生产服务器实际选择什么组，需要在目标连接上取得同样的跟踪记录。

<a id="image"></a>

## 按发布者身份进行镜像准入

NeGNU SHUE的发布授权将 CI 请求、目标与镜像摘要绑定。项目中的 Jenkins 规则要求容器镜像引用位于操作者的许可名单中，Retain 清单也固定了镜像摘要。这些检查确认哪些字节被批准用于该任务。验证这些字节的发布者还需独立登记的仓库策略及可信身份，例如 OIDC 签发者和主体的组合，或一把受信公钥。[Jenkins 准入规则](../../k8s/jenkins/admission.json#L83) · [初始登记参数](../../k8s/jenkins/policy-parameters.yaml) · [Retain 清单](../../k8s/argocd/retain-pair/kustomization.yaml) · [Sigstore 策略](https://docs.sigstore.dev/policy-controller/overview/)

1. 测试前记录命名空间、有效策略、受信发布者、仓库及测试应用的三个镜像摘要。一份由获准发布者签名，一份无签名，一份由其他发布者签名。若另有摘要许可名单，应在测试范围内将三者均登记。其余 Pod 模板字段保持一致。
2. 对每份 Pod 请求运行 `kubectl create --dry-run=server -f CASE.yaml -o json`。保存集群上下文、API 结果、镜像摘要及对应审计事件的 `auditID`。确认准入服务覆盖该命名空间且支持试运行。服务器端 dry-run 会调用支持此模式的准入检查，Pod 不会被持久化。[Kubernetes dry-run 语义](https://kubernetes.io/docs/reference/using-api/api-concepts/#dry-run)
3. 预期第一份获准，第二份因缺少签名被拒，第三份因发布者身份不符被拒。若失败源自 RBAC、仓库不可用、不支持 dry-run 或策略未命中，则仍无法判定发布者检查的效果。若要证明应用确实运行，还需观察其实际 imageID 和 Pod 状态。已检查的材料中尚无目标集群这三个决定。

<a id="signature"></a>

## 授权密钥与签名字节

原始签名方从 KMS 取得 ECDSA P‑256 签名。构建信封时只接受长度为 8 至 80 字节的 ASN.1 DER 签名。旧版验证器会在 DSSE 签名数组中查找有效的 P‑256 签名，所以即使旁边的新签名已损坏，经典签名仍可能通过。验证方须独立于候选信封、预先选择严格配置 `aprime-pod-outcome-consumer/p256-mldsa44/v1`。[经典签名方](../../internal/aprime/adapters/outcomecrypto/envelope.go) · [授权核验](../../internal/aprime/adapters/outcomecrypto/authority.go#L45) · [严格验证器](../../internal/aprime/adapters/outcomehybrid/verify.go#L113)

| 对象 | 配置方与绑定关系 |
|---|---|
| 经典策略 | 操作者固定原始授权信封及 Ed25519 根。已签名的文档限制用途、范围、有效期和 P‑256 签名密钥。 |
| 独立 ML‑DSA‑44 根 | 操作者经可信渠道获取根公钥。根签署独立委托，将精确经典授权文档的 SHA‑256 与第二签名方公钥的 SHA‑256 绑定。 |
| 配置字段 `MLDSA44` | 严格配置要求数组恰含一个条目。`RootSPKI` 和 `SignerSPKI` 是不同的 DER SubjectPublicKeyInfo 公钥，`Delegation` 是根的原始签名。JSON 中三者均使用标准 base64。 |
| Statement 与 DSSE PAE | 两份签名验证同一编码的类型和有效载荷。ML‑DSA‑44 使用空上下文和 2420 字节的原始签名。`keyid` 提示不能选择可信密钥。 |
| 回执与新信封 | 原数据库回执标识原始经典信封。附签保留 Statement 的字节，并改变外层信封的摘要。第二份信封单独签发。 |

严格验证器要求两份签名同时有效，并继续核对预期镜像、真实见证证据、平台资格和密钥状态。历史 CLI 验证成功时，在独立指定的 `AsOf` 时刻返回 `CISuccess=true`、`CurrentTrust=false`。若将可信配置替换为经典模式，信任策略本身随之改变。须保护登记数据，并在第二把密钥被撤销时更新登记。见证、平台资格及状态发布仍各自使用已登记的算法。[FIPS 204 表 2 中的密钥及签名大小](https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.204.pdf#page=26) · [RFC 9881 公钥编码](https://www.rfc-editor.org/rfc/rfc9881.html)

```mermaid
flowchart TD
    O["操作者提供的可信配置"] --> C["核验 Ed25519 授权策略"]
    O --> R["ML-DSA 根核验签名方委托"]
    C --> P["对精确 DSSE PAE 验证 P-256"]
    R --> M["对同一 PAE 验证 ML-DSA-44"]
    P --> A{"两份签名与预期发布均通过核验？"}
    M --> A
    A -->|是| V["输出 AsOf 时刻的历史结论"]
    A -->|否| E["拒绝，不输出结果 JSON"]
```

<a id="reproduce"></a>

## 本地复现

需要 Linux、`go.mod` 指定的 Go 版本、已准备的固定依赖、含公开样例的 Git 历史、Python 以及支持 ML‑DSA‑44 的 OpenSSL。在准备好的容器中从仓库根目录运行。实验每次在临时目录生成新密钥，使用真实归档 P‑256 报告，并由独立 OpenSSL 生成第二份签名。[CLI 互操作验证](../../conformance/podoutcomeverify/check-mldsa44.py) · [适配器回归测试](../../internal/aprime/adapters/outcomehybrid/verify_test.go)

```sh
go test -count=1 -v -run '^TestFeedKeyExchange$' ./conformance/truststatedelivery
go test -count=1 ./internal/aprime/adapters/outcomehybrid
mkdir -p tmp/bin
go build -buildvcs=false -mod=readonly -o tmp/bin/aprime-pod-outcome-verify ./cmd/aprime-pod-outcome-verify
python3 -I -B conformance/podoutcomeverify/check-mldsa44.py --verifier tmp/bin/aprime-pod-outcome-verify
```

本地共核对 16 项 CLI 判定，包括经典对照、双签成功、签名顺序互换、缺签、签名损坏、其他签名方以及委托无效。三个主要反例中，严格 CLI 均以 1 退出，标准输出为空。单独移除第二签名要求后，对应的三个回归用例全部失败。

处理自己的信封时，可用下列命令取得委托与消息的原始字节。根持有者先核对授权文档及签名方公钥，再签署 `delegation.pae`。登记的签名方签署 `outcome.pae`。两步均使用空上下文的纯 ML‑DSA‑44。`strict.json` 应指定严格版本并仅包含一条登记。私钥保留在各自持有方处。[CLI 入口](../../cmd/aprime-pod-outcome-verify/main.go) · [组装信封](../../internal/aprime/bootstrap/podoutcomeverify/cosign.go)

请使用新的工作目录，并将已构建 CLI 所在目录加入 `PATH`。`root.der` 和 `signer.der` 为已独立核对的公钥。两条 OpenSSL 签名命令分别由对应测试密钥的持有者执行。角色之间仅传递公开输入和签名。

```sh
aprime-pod-outcome-verify --mldsa44-delegation-input authority.json signer.der > delegation.pae
openssl pkeyutl -sign -rawin -inkey "$ROOT_KEY" -in delegation.pae -out delegation.sig
aprime-pod-outcome-verify --mldsa44-signing-input classical.json expected.json original.json > outcome.pae
openssl pkeyutl -sign -rawin -inkey "$SIGNER_KEY" -in outcome.pae -out outcome.sig
python3 -I -B - <<'PY'
import base64
import json
from pathlib import Path

def public_bytes(name):
    return base64.b64encode(Path(name).read_bytes()).decode("ascii")

config = json.loads(Path("classical.json").read_text())
config["Version"] = "aprime-pod-outcome-consumer/p256-mldsa44/v1"
config["MLDSA44"] = [{
    "RootSPKI": public_bytes("root.der"),
    "SignerSPKI": public_bytes("signer.der"),
    "Delegation": public_bytes("delegation.sig"),
}]
with Path("strict.json").open("x") as target:
    json.dump(config, target)
PY
aprime-pod-outcome-verify --mldsa44-assemble strict.json expected.json original.json outcome.sig > hybrid.json
aprime-pod-outcome-verify strict.json expected.json hybrid.json
```
