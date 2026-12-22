# 启动A′本地开发。

<details>
<summary>其他语言</summary>

[Русский](START-HERE.md) · [English](START-HERE.en.md) · **简体中文**

</details>

<a id="начало-локальной-разработки-a"></a>

快照: 29.09.2026. 这是最后幸存的`diplom.zip`中的**全文**，开始M0.2编辑，项目技能和A′材料保存。 这不是完成的文凭，Git的恢复历史，也不是A′的执行(绿色的遗产基线，见下文)。 来自13.09的SQL型v1型机车已经无可挽回地丢失了；巢式SQL型机车套装仅在快照型12.09型机车上进行了测试。

<a id="куда-смотреть"></a>

## 何处看。

1. 参阅 [README](../README.zh-CN.md) 了解当前代码，并参阅[项目技能](../.agents/skills/)了解代理的工作流程。
2. [首发](ARCHIVE.zh-CN.md#agent-kickoff.md)和[角色扮演游戏](ARCHIVE.zh-CN.md#agent-skills-roles-2026-09-29.md)在档案中可供使用。
3. `ADR.md`，`ADR-2026-09-29-GITOPS-SCALE.md`，`ADR-2026-09-29-ATTESTATION-INTEROP.md`，则 `AGENT-CONTEXT.md`，`BRIEF-FOR-MAIN-AGENT.md`，`ARCHITECTURE-REPORT.md`。 这些文件指定了**TARGET**，而不是描述已经执行的代码。 `README.md`，`schema/operation-store-target.postgresql.sql`，`diagrams/09-effect-attempt-state.mmd`和两个协议关系密切 — 历史参考12/22.09模式解决上下文链接并不是新接受的迁移。
4. `witness-signature-check-2026-09-28/`是保存的严格SQL套装，包括`run-all-strict.sh`，测试和日志。 他的**无泄漏**进入了新的基线电路。 在工作数据库中不要运行脚本：它的设计是针对明确选择的可支配PostgreSQL。
5. [`IMPLEMENTATION-STATUS-2026-09-29.md`](ARCHIVE.zh-CN.md#implementation-status-2026-09-29.md) - M0.2的具体结果。 `POTENTIAL-BUGS-AND-GATES.md`：假设和测试，而不是错误的证据 `M0.2-initial-code-2026-09-29.patch`是相对于原ZIP的历史diff。

<a id="ближайший-обязательный-gate"></a>

## 最近的强制门

在带有Go 1.22 +的机器上，以通常的方式设定依赖性，并从根处执行：

```sh
go test -buildvcs=false -count=1 ./...
go vet -buildvcs=false ./...
gofmt -l .
for script in minikube.sh scripts/*.sh
do
  bash -n "$script" || exit "$?"
done
bash scripts/test-minikube-context-isolation.sh
bash scripts/test-check-pipeline-context-isolation.sh
bash scripts/test-b08-disposable-stand.sh
bash scripts/test-b08-kind-stand.sh
```

更正前/ 更正后保存退出代码和红色测试日志。 包装环境中没有Go。 30.09.2026在Go的本地拷贝上——检查(go 1.26.8)，外壳测试以代码0结束。 `bash -n minikube.sh scripts/*.sh`战队随后只进行了`minikube.sh`测试，其余的赛道都作为辩证而传给他。 每个文件的01.10.2026语法由上面的循环单独检查；所有检查都用0代码完成。 壳体测试使用假的`kubectl` / `minikube`，一种非活体集群。 M0.2的修饰尚未证明在生效前的确切目标授权；广义的遗留路径必须保持**演示**。 新建Git点创建：`65469e4 first commit`(29.09.2026)；档案的历史尚未恢复。 `.git`档案被故意缺席。

<a id="live-пробы-b08-опционально"></a>

## B08 活样本( 可选)

样本是可选的：它们需要单独下载的etcd /kube-apiserver/kubectl二进制(`setup-envtest use -p path 1.37.0 --bin-dir <dir>`从用法脚本中下载)；普通的`go test ./...`不运行它们(built tag `b08`)，没有`APRIME_B08_ENDPOINT`测试给出SKIP，而SKIP不是证据。

```sh
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true APRIME_B08_NO_CONTROLLERS=true go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-disposable-stand.sh down --purge
```

保存测试环境目录中的证据**外部**，以便后续的清洗不会破坏它；命令的完整顺序在`conformance/kubernetes/README.md`中给出。

赤色-测试环境边界：所列限制适用于这个没有控制器的裸体服务员；它们没有描述下面运行的单独种类。 类型，webhooks，其他版本和B09需要单独检查。

<a id="live-пробы-b08-на-kind-опционально"></a>

## Kind 上的 B08 现场样本( 可选)

**AS-IS:**是一次性的种类——测试环境，带有控制器；您需要工作Docker和在`B08_BIN_DIR`中预安装的kind/kubectl；脚本工具不安装，类型可以下载固定的摘要节点图像。 `B08_STAND_DIR`是新的绝对路径；代理听回环回，环境kubeconfig不使用。 这是测试环境测试运营商的权限，而不是已执行的A′授权。

**TESTED:**型的v0.33.0和Kubernetes/kubectl型的v1.37.0，并固定了摘要的图像；其他版本没有覆盖。 普通`go test ./...`不会运行`b08`；下面所有三个选入都是需要的，而SKIP也没有证明有通行证。 重新检查：7个顶级PASS，200 创建和200 K13 更新回合 `-race` 下，清理成功 KST-01/KST-02关闭。 HPA在没有度量衡服务器的情况下验证minReplicas，GC使用ConfigMap作为所有者；它既不是基于度量衡的缩放，也不是基于真实的CRD。 这些测试不足以证明生产环境的 Guard/PEP、Webhook 行为或完整的 B08/B3； B08和B3仍然开放。

```sh
B08_KIND_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-kind-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/kind-and-kubectl
export B08_STAND_DIR="$B08_KIND_EVIDENCE_DIR/stand"
export B08_PROXY_PORT=18002
bash scripts/b08-kind-stand.sh up
bash scripts/b08-kind-stand.sh status
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true \
  APRIME_B08_CONTROLLERS=true APRIME_B08_RACE_ROUNDS=200 \
  GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-kind-stand.sh down --purge
```

当测试下降时，首先保存状态目录以外的表单和日志，不复制kubeconfig/ keys，然后运行`down --purge`。 如果发生清理错误，请保存状态并告诉主机。 详细信息：[重新检查](ARCHIVE.zh-CN.md#review-implementation-b08-kind-recheck-2026-10-02.md)和[证据](ARCHIVE.zh-CN.md#b08-kind-recheck-evidence-implementation-2026-10-02)。 **TARGET:** Guard/PEP仍未实现；这种类切片不包括全部B08/B3.

<a id="важно-при-переносе"></a>

## 传送时很重要

`.gitignore`存储源代码，`go.mod`，宣言的例子，迁移，和项目技能；它隐藏了本地的二进制，报告，IDE - 状态，kubeconfig，和秘密。 归档中不包含本地命令权限设置和IDE。 在第一次承诺之前，请检查`git status --ignored`，并确保新寄存器没有密钥，kubeconfig，或个人配置。
