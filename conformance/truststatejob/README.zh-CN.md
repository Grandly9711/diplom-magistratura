# 信任状态发布任务

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

outbox 事件在同一事务中为登记流创建任务。工作进程读取标识和版本以准备发布。

**如何解读结果**

核对任务状态和原始版本。创建任务不能证明接收方已读取。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [service.go · Valid](../../internal/aprime/application/truststatejob/service.go#L31)

检查或样例 · [check.py · main](check.py#L270)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

**从仓库根目录复现**

该命令运行本地检查。引用结果前须核对实际执行的用例及跳过记录。

```sh
go test -count=1 ./conformance/truststatejob
```

<a id="record"></a>

<a id="v2-trust-state-publication-jobs"></a>

## V2 信任状态出版任务

安装 [`030`](../../sql/operationstore/030_pod_trust_state_jobs.sql) 之后 `029` 拥有者 OperationStore。 在所有人交易中，注册每个现有的v2流，这些流应该创造就业，并赋予其现有的注册出版商LOGIN 工作能力。

```sql
INSERT INTO pipeline_admission.pod_trust_state_job_streams(snapshot_id)
VALUES (:snapshot_id);
GRANT pipeline_pod_trust_state_job_worker TO scoped_publisher_login;
```

发件箱INSERT在同一SecurityOperator交易中创建了此任务。 注册适用于后来的事件。 修订版，源LOGIN/OID和独家30-second事件窗口来自原不可变的排行。 工作API检查实际LOGIN，OID，流注册以及两个成员在READ，COMMITTED。 它的投影省略了索赔信条。

使用现有的`aprime-pod-trust-state-publish-until/v2`配置。 `status` 仅读取范围化数据库客户端的最近或选定的任务。 `run`需要现有的出版商根，授权和输出目录。

```sh
aprime-pod-trust-state-job status /path/to/publisher.json
aprime-pod-trust-state-job status /path/to/publisher.json 4
aprime-pod-trust-state-job run /path/to/publisher.json 4
```

一个经证实的索赔开始 限量的出版商 对于这个确切的事件。 工作进程在经过核实的文件安装后确认单一报告。 `completed`将报告与公认的信封摘要联系起来。 消费者使用自己的信任和地板，单独获取并核实根号信封。

在答复不确定之后，检查选定的修订。 `claimed`记录了一项永久索赔，但没有确认报告。 一旦事件结束，该工作项目`attention_required`，没有报告时间戳。 一份明确的故障报告还预测了`attention_required`，并带有报告时间戳。 未声明的事件可以变成`superseded`或`expired`。 一份历史的`completed`报告在过期后仍可看到。 任何声称已经要求的修订的新的尝试都失败，包括在工作进程出口之后。 操作员保留选择和启动每次修订的责任。

<a id="author-checks"></a>

### 作者检查

在缓存的Debian Go容器中，Run的Go应用程序和出版商检查。 活跑者将拥有的v2源测试夹具与工作CLI组成，固定的PostgreSQL mTLS，以及一个单独配置的HTTPS消费者。 使用已准备好的缓存图像、工具和未使用的站台子网。

```sh
python3 -I -B conformance/truststatejob/check.py \
  --output /tmp/new-job-run \
  --kind tmp/security-tools/kind --kubectl tmp/security-tools/kubectl \
  --cilium-manifest tmp/security-tools/cilium-owned-api.yaml \
  --oci-directory tmp/security-tools/oci --kind-subnet 172.30.227.0/24
```

跑步者需要成功的清理和稳定的源投入。 其可支配的PostgreSQL tmpfs profile 练习了真实的COMMIT/re-read，包括后端回复的丢失。 物理存储崩溃耐久性属于单独的配置。
