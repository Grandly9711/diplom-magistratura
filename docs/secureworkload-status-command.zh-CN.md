# 通过单独程序公布经签署的NeGNU SHUE结果

<details>
<summary>其他语言</summary>

[Русский](secureworkload-status-command.md) · [English](secureworkload-status-command.en.md) · **简体中文**

</details>

<a id="публикация-подписанного-результата-a-отдельным-процессом"></a>

25 11月 2026号。 分支`main`，原版HEAD型`947e2c3bed07708831ad17369fe62114135812e1`型机车。 工作树已经包含出版商`SecureWorkload`，DSSE检查和保存的注册。 在这个实验中，测试了一个新的可执行文件`aprime-secureworkload-status`。 它为一个UID和一代人发表了一个历史成果。 注册校验和Kubernetes API配置来自运营商。 [以往保留登记的经验](publication-recovery.zh-CN.md) · [团队、简介和权利](../conformance/gitopshealth/README.zh-CN.md#разовая-публикация-из-командной-строки)

<a id="вопрос-и-метод"></a>

## 问题和方法

如果两个进程发布相同的结果，或者一个进程在成功记录后失去响应，那么出版商是如何表现的？ 为核实起见，启动了小组的单独实例，并比较了三个数据来源。 CLI报告退出代码和回执。 Kubernetes API在`Metadata`级审计中记录了动作，路径，角色和HTTP代码。 独立管理员客户端随后读取UID，生成，状态和`resourceVersion`设施。 在反应实验丢失中，一个本地的mTLS中介在API确认HTTP 200记录后关闭了连接。 [流程测试和审计核查](../internal/aprime/adapters/secureworkload/command_envtest_test.go) · [申请和监测拒绝情况](../internal/aprime/adapters/secureworkload/command_reply_envtest_test.go)

数据源是先前由Git `696d5ad5f30539437c14255937643cf5e77e45bb`树的A组，目录`live-01` 所签名的结果。 历史核查时间为`2026-11-10T13:32:08.320576Z`。 当地API给自己的UID给`test-ns/release`。 在准备测试环境时，操作员将这个UID和1的生成与预期的信封连接起来。 访问API测试的证书及其地址另行指定。 [获取公共档案](../conformance/podoutcomeverify/check-cluster-reports.py) · [当地API配置和审计](../internal/aprime/adapters/secureworkload/envtest_fixture_test.go)

<a id="что-наблюдалось"></a>

## 观察到的情况

该表显示在Kubernetes，API，1.37.0和etcd，3.7.0上运行的目标。 资源版本编号是指etcd的这个实例。 对于新的发射，标准是比较平等或变化。

| 场景 | 预期结果 | 意 见 | 结果 |
|---|---|---|---|
| 更改了五个配置参数之一 | 没有一次认证的操作 | 对于注册的校验和，集群身份，CA校验和和客户端证书以及SPKI服务器在审计中收到了代码1，空Stdout和0记录。 CR没有状态。 | 传之。 SPKI被验证后，客户端进入TLS交换机。 审计记录的数量仅适用于HTTP请求。 |
| 阅读权利角色尝试发布真实结果 | API 允许读取并禁止写入 | 审计`get 200 → update 403`。 CLI 返回1，stdout 空。 管理员无状态读取CR | 传之。 |
| 两个程序同时公布原始登记 | 一次救过一次 | 两者均读作CR。 该 API 收到一个 PUT 带一个 HTTP 200，第二个收到一个 HTTP 409。 一个进程输出`updated`，另一个失败。 通过状态 `resourceVersion=229`，预期尝试和摘要，原`spec` | 传之。 如果您按顺序读取更新对象，可以将`unchanged`返回到第二个进程。 |
| 新进程重复出版 | 读取已保存的条件 | CLI带回了`unchanged`，同版本的229。 增加一次GET审计 | 传之。 |
| 新一代被改变，之后CR被重新创建，名称相同。 | 在这两种情况下，旧的登记都被拒绝。 | 每次发射后，API录制了GET。 2一代仍然拥有`observedGeneration=1`。 新UID没有地位。 | 传之。 |
| 保存后终止的答复 | 第一个过程报告结果不确定，下一个过程检查国家。 | 调解人从API那里得到了HTTP 200，并切断了反应。 第一个CLI收到EOF，返回1，stdout – 0字节。 管理员阅读了233版本。 接下来的CLI带回了`unchanged`和233版本。 审计的一致性-`get 200 → update 200 → get 200` | 通过，一个成功进入这个UID |

在整个目标运行中，API记录了12事件，用于两个测试角色。 出版商有7次阅读，2次成功录入不同的UID s，1次冲突。 读取角色有一个成功的GET和一个写作失败。 所有事件都是指一个CR及其`/status`的路径。 进程期刊 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/targeted.log`) · API 初步审计 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/targeted-audit.jsonl`)

<a id="чувствительность-регрессии"></a>

## 后退敏感度

在一次单独的实验中，操作员离开了原来的密钥和测试角色证书，但表示`CredentialDigest`的预期值不同。 CLI工作人员在提出经认证的请求之前拒绝了。 随后在临时组装中，只关闭了摘要证书比较。 API带着代码200的GET和PUT，测试结果落在了零审查索赔上。 源代码重播再次通过零审计记录。 Go三次发射的代码为0，1和0。 工作树上的原始文件在整个经历中被保留。 复制假想 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/check-credential-control.py`) · 团队、核对和结果 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/sensitivity.json`) · 临时组装审计 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/mutation-api-audit.jsonl`)

<a id="как-повторить"></a>

## 怎样重复

从 Linux 工程的根部与 Docker 运行以下命令。 测试环境将创建一个单独的`tmp/gitops-check-*`目录，组装模块并保存`gate/checks.json`，`gate/secureworkload-envtest.stdout.txt`和`gate/secureworkload-command-audit.jsonl`。 需要从Git本地历史的档案树。

```sh
sh conformance/gitopshealth/run-docker.sh
```

对于在制备容器中直接重复的，设置`APRIME_ENVTEST_ASSETS`，并设置可一次性使用kube-apiserver，etcd和kubectl的路径。 必要时，将`APRIME_STATUS_AUDIT`设置为日记的新路径。 测试从当前来源收集运行中的命令。

```sh
go -C internal/aprime/adapters/secureworkload test -buildvcs=false -mod=readonly -race -tags=envtest -count=1 -timeout=180s -v -run '^TestRegisteredStatusCommandEnvtest$' .
```

<a id="дополнительные-проверки"></a>

## 其他检查

来自README的官方命令以代码0结束。 20从20步骤传来，检查中对应的835输入文件的校验和。 该 Linux/amd64 使用过的 Go 1.26.11，Python 3.13.5，Kubernetes API 1.37.0，etcd 3.7.0 和 Argo CD CLI 3.6.2。 API又记录了12事件。 在竞争中获得了HTTP 200和409，在失去响应和恢复的情况下，获得了1个成功的PUT和随后的GET。 所有17固定示例和9 快照标准测试环境都已经在Argo CD中验证显示。 所有阶段的成果 (本地运行记录 `tmp/gitops-check-bF7WVT/gate/checks.json`) · 版本数 (本地运行记录 `tmp/gitops-check-bF7WVT/versions.txt`) · CLI的意见 (本地运行记录 `tmp/gitops-check-bF7WVT/gate/secureworkload-envtest.stdout.txt`) · 反复进行经验审计 (本地运行记录 `tmp/gitops-check-bF7WVT/gate/secureworkload-command-audit.jsonl`)

来自README的组装和指令在一个一次性的Linux容器中进行了测试。 第一次自主组装的尝试在其缓存中缺少`pgx v5.11.0`。 在从项目已有目录中填入缓存后，根建，出版商的单独建，`aprime-verify --help`调用以0代码结束。 对于新的CLI，`go mod tidy -diff`，`go vet`和`go test -race`，都通过了。 测试检查FIFO替换失败和客户端证书术语，在两条边界的紧接之前和每个边界。 错误的命令有一个2代码和一个空 stdout。 第一次装配运行 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/readme-build.log`) · 重新组装 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/readme-build-final.log`) · CLI 检查 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/validation.log`)

对于新的CLI和带有`-test -tags=envtest`的出版商模块，govulncheck 1.9.0在Go 1.26.11上执行。 基地更新。24 十一月(半天) 2026 每年 15:56 UTC。 这两个配置文件都以0代码和`No vulnerabilities found.`消息结尾。这些报告指的是选定的Go图表和数据库版本。 版本和退出代码 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/scans.log`) · 最终CLI (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/scan-command-final.txt`) · 出版模块 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/scan-publisher.txt`)

在可支配容器内装配、装载工具和进行测试。 对于Kubernetes，当地kube-apiserver和etcd，使用了临时角色和证书。 完成后，两个测试环境标记上都留有零容器。 Go的下载图像从准确的摘要中移除。 清理检查 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/cleanup.json`) · 图像删除日记 (本地运行记录 `tmp/gitops-publish-4vnul4nm/logs/image-removal.txt`)

<a id="формулировка-для-статьи-и-защиты"></a>

## 条款的拟订和辩护

有两个进程，一个已登记认证，导致资源状况发生一次变化。 在失去响应后，客户端通过重新阅读来确定结果。 一次独立的Kubernetes API审计确认了成功记录的数量。 对于有故障的幻灯片，三个值就足够了 – HTTP 200为API，EOF为第一个过程，233为第二个过程的同一版本。

经验包括公布在`AsOf`时已经签署的一项结果。 `Action`和`ResourceVersion`在回执中描述对Kubernetes的答案。 历史结果允许`CurrentTrust=false`。 当前信任评价一个单独的`aprime-pod-outcome-current`命令。 物理集群的主要绑定，UID和生成到一个操作中，是指信任的输入。 从工作的OperationStore中这个绑定的端到端输出以及从Guard到Witness的整个电路的断层耐受性需要单独的测量。 [地位合同](wiki/records/handoff/DRAFT-SECUREWORKLOAD-CONTRACT-2026-09-29.zh-CN.md) · [目前和历史上的消费者](../conformance/podoutcomeverify/README.zh-CN.md)

<a id="воспроизводимая-сборка-для-испытания-издателя"></a>

## 复制装配供出版商测试

26 November 2026为Linux/amd64组装了一组工作木，并在另一个目录中重复构建，并另设一个编译缓存。 第二个构建只使用了来自`go list -deps`图的源文件以及三个本地模块的表单。 存档内容包括85文件Go，3个`go.mod`和3个`go.sum`。 存档大小为148 659字节。 在切断网络之前，在一次性容器中准备了外部依赖性。 团队创始人 (本地运行记录 `tmp/status-rehearsal-0g6ub32u/publisher-sources.tar.gz`) · 文件、软件包和校验和列表 (本地运行记录 `tmp/status-rehearsal-0g6ub32u/logs/build-inputs.json`)

| 他们比较的是什么？ | SHA-256 |
|---|---|
| 输入源归档 | `9234eef3fd4c653031cd410adc3bf1bb253dd49586a0f2d076abf01104e3f640` |
| 每个组件的可执行文件 | `fb1d4bcc88dcccab5a26dc4c58d9c76e0b4fb7b109c0fc67a2528b5f10e7394f` |
| OCI - 每个图像的宣言 | `be652e22df07923dd258d77f0899dd45fded6830f8d83ed0a2533a00a2dd2a7b` |

要在一次性容器内玩游戏，需要Go 1.26.11，umoci 0.5.1，GNU tar 和用 Go 文件保护的模块。 `source_root` 表示此版本工程的已解开的归档或根。 包装时，记录文件的时间，所有者和模式。

```sh
export CGO_ENABLED=0 GOOS=linux GOARCH=amd64 GOENV=off GOWORK=off GOTOOLCHAIN=local GOPROXY=off
bin=aprime-secureworkload-status
work=$(mktemp -d)
layout="$work/oci"
go -C "$source_root/cmd/$bin" build -trimpath -buildvcs=false -mod=readonly -o "$work/$bin" .
chmod 0555 "$work/$bin"
tar --format=ustar --mtime=@0 --owner=0 --group=0 --numeric-owner -C "$work" -cf "$work/layer.tar" "$bin"
umoci init --layout "$layout"
umoci new --image "$layout:status"
umoci raw add-layer --image "$layout:status" --no-history --compress gzip "$work/layer.tar"
umoci config --image "$layout:status" --created 1970-01-01T00:00:00Z --architecture amd64 --os linux \
  --config.user 65532:65532 --config.entrypoint "/$bin" --no-history
umoci gc --layout "$layout"
python3 -I -B -c 'import json, sys; print(json.load(open(sys.argv[1]))["manifests"][0]["digest"])' "$layout/index.json"
```

在两个OCI宣言中，对配置和单层的引用一致。 图层检查检测到一个可执行文件，与预期的SHA-256。 然后，Docker用网络和只读根文件系统断开的`65532:65532`用户运行了这个切入点。 无辩才呼叫返回了2代码和提示。 丢失的剖面资料传输后，队伍将代码1和`SecureWorkload status API profile rejected`还原。 两次都是空的。 校验目标集群的发布需要它的API配置图，并将签名结果与UID资源连接起来。 两项议会宣言 (本地运行记录 `tmp/status-rehearsal-0g6ub32u/logs/oci-builds.json`) · 过程参数和输出代码 (本地运行记录 `tmp/status-rehearsal-0g6ub32u/logs/runtime.json`)
