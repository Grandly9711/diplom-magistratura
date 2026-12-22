# PostgreSQL 作为受保护的操作商店

<details>
<summary>其他语言</summary>

[Русский](POSTGRES-SECURITY.md) · [English](POSTGRES-SECURITY.en.md) · **简体中文**

</details>

<a id="postgresql-как-защищённый-operation-store"></a>

现状：强制性解决办法TARGET-A。 SQLite被排除在目标架构之外。 PostgreSQL存储operation/effect/attempt状态，预算，信任状态，证据元数据和审计线索。

<a id="1-почему-postgresql-теперь-оправдан"></a>

## 1. 为什么PostgreSQL现在有道理

PostgreSQL并不只是为了数据。 它在控制器和决定日志之间创建了单独的信任边界，允许您发布不同的DB角色，集中取消访问，应用mTLS，进行备份 /PITR，并在不提供访问控制器主机的情况下连接只读审计。

PostgreSQL不会将Kubernetes转化为完全的一触即发的效果。 发送后失去反应仍需要`INDETERMINATE → Reconcile`。

<a id="2-размещение-и-сетевая-изоляция"></a>

## 2. 住宿和隔离

首选地形：

- PostgreSQL位于单独的管理安全区，而不是目标Kubernetes集群。
- 私人服务端点，无公共IP，无公共侵入
- a。一个单独的subnet/VLAN或一个单独的namespace/management集群；
- firewall/security组只允许从控制器工作量identity/IP和备份任务中获取TCP。
- 其余的入侵和入侵者默认拒绝；
- 行政准入只能通过单独的bastion/VPN和断镜程序进行。
- DNS - 数据库名称固定在服务器证书中，客户端使用`sslmode=verify-full`；
- 共享复制、备份和管理端点的应用程序访问权。

如果PostgreSQL被部署在Kubernetes中，NetworkPolicy必须同时隔离进犯和进犯，所使用的CNI必须实际支持NetworkPolicy。 Kubernetes强调政策仅由网络插件支持：[Kubernetes 网络政策](https://kubernetes.io/docs/concepts/services-networking/network-policies/)。

不要将PostgreSQL放置在作为实验对象的同一个故障域中，否则将网络输给目标集群会同时破坏对操作库的访问并扭曲恢复结果。

<a id="3-защита-соединения"></a>

## 3. 保护连接

强制配置：

- `hostssl`和Plaintext `host`规则不可用。
- TLS 带有服务器主机名验证和CA(`sslmode=verify-full`)
- 需要的客户端证书(`clientcert=verify-full`或`cert`认证)
- 为控制器写入器提供单独的短寿命证书；
- CRL/对已损坏的客户端证书进行旋转
- database/user/CIDR在`pg_hba.conf`中，然后是明确的`reject`。
- `listen_addresses`仅限于一个私人接口。
- 连接池有小的固定界限和超时。

PostgreSQL支持TLS和客户证书验证，包括`verify-full`和CRL：[安全 TCP/IP 连接到 SSL](https://www.postgresql.org/docs/current/ssl-tcp.html)。 `pg_hba.conf`规则适用第一巧合原则；如果规则没有匹配，则禁止访问：[pg_hba.conf 文件](https://www.postgresql.org/docs/current/auth-pg-hba-conf.html)。

密码不是主要证书。 如果在紧急情况下使用密码，则只使用SCRAM-SHA-256，单独使用秘密管理器和短旋转。 MD5是被禁止的。

<a id="4-db-роли-и-минимальные-привилегии"></a>

## 4. DB 作用和最低特权

| 作用 | LOGIN | 用途 | 禁止 |
|---|---:|---|---|
| `pipeline_owner` | 无 | schemas/functions/tables的拥有者 | 未在运行时间使用 |
| `pipeline_migrator` | 临时 | 签字的移徙 | 迁移之间已关闭 |
| `pipeline_writer` | 不，是团体角色。 | 运行时间控制器 | 没有主人，没有超级用户，没有DDL/TRUNCATE |
| `pipeline_reader` | 不，是团体角色。 | Status/reporting | 仅允许视图 |
| `pipeline_auditor` | 不，是团体角色。 | audit/evidence的核查 | 只读，一个单独的网络 |
| `pipeline_backup` | 不，是团体角色。 | Backup/PITR | 无运行时间突变 |
| `break_glass_admin` | 通常已禁用 | 紧急恢复 | MFA，核准和全面审计 |

短寿命证书上映的LOGIN主要角色仅被授予所需团体角色的成员资格。 所有角色：`NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`。 应用程序不拥有这些桌子。 `PUBLIC`在database/schema中失去`CREATE`，默认对/functions表格的所有权利。

首选Writer Mode是使用固定的`search_path`的有限存储程序；直接的`UPDATE` audit/security表格不发布。 移徙不是由运行时间过程自动引发的。

初始化命令：创建一个单独的数据库 ~ 由信任的管理员执行核心DDL ~ 执行`postgres-role-bootstrap.sql`，将对象的所有权转移给`pipeline_owner`的作用，并发出点赠款 ~ 必要时应用研究扩展。 `pipeline_writer`只能更新可变的核心projections/lease/budget行和`pipeline_audit.audit_streams`；不可变的意图，会话，计划，回执，证据和决定只能用于读/添加目的。

<a id="5-разделение-schemas"></a>

## 5. 计划分离

- `pipeline_core` - 意图、计划、行动、效果、尝试、预算和预测
- `pipeline_audit` - 仅附录的过渡，回执和证据 元数据
- `pipeline_security` — 信任时代、 签名者身份、 妥协事件和授权
- `pipeline_research` – 可选实验期刊
- `pipeline_api` - runtime/read-only角色的视角和安全界定程序

这种分离并不是针对超级用户的单独保护，而是减少偶然的边界侵犯，并允许给予精确的权利。

<a id="6-шифрование-данных"></a>

## 6. 数据加密

<a id="в-канале"></a>

### 渠内。

所有交通管制员 PostgreSQL用mTLS加密 PostgreSQL指定TLS保护密码，查询和返回数据：[PostgreSQL 加密选项](https://www.postgresql.org/docs/current/encryption-options.html)。

<a id="на-носителе"></a>

### 在承运人身上

- 数据量用单独的KMS-managed密钥加密到block/filesystem级别。
- WAL，快照，基数备份和对象存储档案都是用单独的密钥加密的。
- 备份密钥不存储在DB节点上。
- 只有在孤立的恢复环境中才能恢复。
- 需要密钥轮换和常规的恢复测试。

磁盘加密可以保护被盗/残缺的介质，但不能保护数据免受已经控制了带有挂载文件系统的运行中的DB主机的攻击者。 这条线在威胁模型中有明显的标记。

<a id="в-таблицах"></a>

### 在表格中

私人私钥，Kubernetes证书，DB密码和解密的秘密值不存储在PostgreSQL中。 该数据库仅包含`credential_ref`，public-key/certificate 摘要，键盘ID，证据摘要和状态元数据。

客户端信封加密只有在真正敏感的有效载荷出现时才使用。 解密密钥仍保留在KMS/客户端中。 `pgcrypto`不保护完全损坏的DB主机，因为在一次操作中，服务器上可能存在纯文本和密钥；这在PostgreSQL文档中有明确规定。

<a id="7-транзакции-и-конкурентный-доступ"></a>

## 7. 交易和竞争性准入

关键程序`admit_intent`，`reserve_attempt`，`commit_dispatch_marker`，`record_receipt`，`finalize_verification`，`advance_trust_epoch`都是以交易方式执行的。

对于有争议的总量，应使用下列方法：

- `SELECT ... FOR UPDATE`用于特定的operation/effect/budget/trust-state；
- 版本列和`UPDATE ... WHERE state_version = $expected`中的比较和设置
- 一个未解决的尝试和一个主动约束的部分独特索引
- 在同一笔交易中仅追加一个历史与投影。
- 数据库 constraints/triggers 作为最后一个本地屏障
- 具有独特索引的一能键。

`SERIALIZABLE`可以应用于罕见的trust/lease操作。 无法做到所有 `SERIALIZABLE` 没有重试协议的请求：PostgreSQL 合法返回序列化失败，应用程序必须处理。

<a id="8-writer-coordination"></a>

## 8. 作家协调

PostgreSQL允许多个进程连接到商店，但论文控制器保留了单一的主动突变协调器模型。 数据库用单调生成存储lease/fence令牌；新控制器在行锁下接收。

担保的限度保持不变：

> Lease /fence 令牌将编剧限制在可用的PostgreSQL，但不是一个栅栏令牌。
> Kubernetes API服务器检查每个突变请求。

因此，网络暂停后的旧进程仍然需要在发送前立即重新检查租约，epoc，信任纪元，会话身份和GuardDecision术语。 甚至这个测试也没有产生完全的外部效果。

<a id="9-аудит-и-защита-от-удаления-следов"></a>

## 9. 审计和防范追踪清除

PostgreSQL内部：

- transition/decision/receipt/evidence/compromise 列仅附加；
- 运行时间角色没有UPDATE/DELETE/TRUNCATE。
- 审计链链接`previous_hash → event_hash`事件。
- 修改预测和增加审计活动是在单一交易中发生的。
- 所有安全变化包括演员身份，理由，ticket/evidence和信任纪元。

DB超级用户/妥协主机不受内部触发器保护。 对于最大绝缘，审计事件会同步输出到一个独立的append-only/WORM吸收槽。 出口损失不应阻碍已经开始的当地交易，而应根据一定的滞后预算将系统转移到degraded/attention状态。

<a id="10-backup-recovery-и-наблюдаемость"></a>

## 10. 备份，回收和可观察性

- 加密基础 备份 + 连续的 WAL 归档；
- 固定RPO/RTO；
- 备份 校验和的自动核查；
- 定期恢复钻探；
- 认证失败、特权更改、复制滞后、disk/WAL压力、备份年龄和审计-出口滞后的个别警报；
- 日志不包含有秘密的SQL参数。
- 作用监测只接收衡量标准所需的系统视图。

<a id="11-что-должно-быть-доказано-тестами"></a>

## 11. 需要通过测试来证明什么

1. 从除controller/backup/audit路径之外的任何网络中，一个TCP连接是不可能的。
2. 没有客户端证书或CN/SAN不正确，则禁止访问。
3. Controller不能读取CREATE/ALTER/DROP/TRUNCATE，也不能读取证书材料。
4. 阅读器不能执行突变。
5. Writer 无法更改或删除仅附件的审计行。
6. 失密的客户端证书在没有重新签发服务器身份的情况下被吊销。
7. 预备队、调度标记和回执之间的崩溃在没有盲目重试的情况下得到恢复。
8. 两次竞争性尝试不超过预算，没有产生两次未解决的Attempt。
9. 旧的信任纪元在发送前偏转。
10. 备份是可回收的，恢复的store_uuid是失败的关闭。
11. 已过期的执行器 租约 或替换当前时段不允许您写入信件标记。

<a id="12-научная-формулировка-выбора"></a>

## 12. 选择的科学表达

> PostgreSQL 用作孤立的交易状态和审计存储器
> 回收协议。 网络、角色扮演和数据库加密隔离降低了可能性
> 知识状态并不能消除外部Kubernetes效应的不确定性。
